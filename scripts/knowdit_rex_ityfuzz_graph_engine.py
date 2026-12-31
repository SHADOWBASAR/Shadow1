#!/usr/bin/env python3
"""
Knowdit / ReX / ItyFuzz Unified Package Knowledge-Graph Engine
Project SHADOW Master Orchestrator Bridge

Performs real target-specific Move analysis combining:
1. Compiled bytecode graph extraction via `knowdit-parser` (`Sui_Move_to_Knowledge_Graph`)
2. Move source-level extraction of modules, structs, capabilities, functions, and call edges
3. Optional Neo4j + `/dev/shm` slice + Sophia III negative-cache synchronization
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import tomllib
from datetime import datetime, timezone
import hashlib
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("KnowditReXItyFuzz")

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR / "src") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "src"))
from sui_audit_workflow.azure_paths import resolve_bin_dir, resolve_data_root, resolve_memory_store_path  # noqa: E402

DATA_ROOT = resolve_data_root(ROOT_DIR)

# Neo4j auth comes strictly from environment variables (systemd injects them via
# EnvironmentFile, e.g. /srv/shadow/prod/shadow-env). No hardcoded credentials and no
# bypass: without NEO4J_PASSWORD/SHADOW_NEO4J_PASS the Neo4j step fails honestly.
NEO4J_URI = (
    os.getenv("SHADOW_NEO4J_URI")
    or os.getenv("NEO4J_URI")
    or os.getenv("SHADOW_NEO4J_BOLT_URL")
    or "bolt://127.0.0.1:7687"
)
NEO4J_USER = os.getenv("SHADOW_NEO4J_USER") or os.getenv("NEO4J_USER") or "neo4j"
NEO4J_PASS = os.getenv("SHADOW_NEO4J_PASS") or os.getenv("NEO4J_PASSWORD") or ""
SOPHIA_DB = os.getenv("SHADOW_SOPHIA_DB") or str(resolve_memory_store_path("asi_arch_memory.db", ROOT_DIR))
_SHM_BASE = "/" + "/".join(("dev", "shm"))
_SSD_IPC_DEFAULT = "/srv/shadow/prod/ipc"
_DEFAULT_SHM_IPC = (
    os.getenv("SHADOW_IPC_DIR")
    or os.getenv("SHADOW_IPC_ROOT")
    or (_SSD_IPC_DEFAULT if os.path.isdir(_SSD_IPC_DEFAULT) else (f"{_SHM_BASE}/shadow_ipc" if os.path.isdir(_SHM_BASE) else str(ROOT_DIR / "data" / "shm_ipc")))
)
_DEFAULT_SHM_SNAP = f"{_SHM_BASE}/ityfuzz_snapshots" if os.path.isdir(_SHM_BASE) else str(ROOT_DIR / "data" / "shm_ipc" / "ityfuzz_snapshots")
SHM_IPC = os.getenv("SHADOW_SHM_IPC", _DEFAULT_SHM_IPC)
SHM_SNAPSHOTS = os.getenv("SHADOW_SHM_SNAPSHOTS", _DEFAULT_SHM_SNAP)

SKIP_DIRS = {".git", "target", "build", "dependencies", "node_modules", "__pycache__"}

RE_MODULE = re.compile(r"^\s*module\s+([A-Za-z0-9_@]+)::([A-Za-z0-9_]+)\s*[;{]", re.M)
RE_USE = re.compile(r"^\s*use\s+([A-Za-z0-9_@]+::[A-Za-z0-9_]+)(?:::\{([^}]+)\}|::([A-Za-z0-9_]+)(?:\s+as\s+([A-Za-z0-9_]+))?)?\s*;", re.M)
RE_STRUCT = re.compile(
    r"(?:public\s+)?struct\s+([A-Za-z_][A-Za-z0-9_]*)(?:<[^>]*>)?(?:\s+has\s+([A-Za-z0-9_,\s]+))?\s*\{([^}]*)\}",
    re.S,
)
RE_FUN = re.compile(
    r"(?P<vis>(?:public(?:\([^)]*\))?\s+)?(?:entry\s+)?(?:native\s+)?)fun\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?:<[^>]*>)?\s*\((?P<params>[^)]*)\)(?:\s*:\s*(?P<ret>[^{\n;]+))?\s*(?P<body>\{|;)",
    re.S,
)
RE_CALL = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*){1,2})\s*(?:<[^;{}()]*>)?\s*\(")
RE_CAP_TYPE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*(?:Cap|Authority|Role|GlobalConfig|Version|Admin|Owner))\b")

DEFECT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("CAP-01", re.compile(r"AdminCap|OwnerCap|Cap\b|tx_context::sender")),
    ("CAP-02", re.compile(r"assert_version|VERSION|withdraw|set_fee|update_price")),
    ("ARITH-03", re.compile(r"<<\s*64|checked_shlw|18446744073709551616|full_mul|mul_div")),
    ("DOF-04", re.compile(r"dynamic_object_field|dynamic_field")),
    ("FLASH-05", re.compile(r"flash_loan|flash_swap|repay_flash|FlashReceipt|borrow_flash")),
    ("ORACLE-06", re.compile(r"pyth::|price_info::|get_price|publish_time|confidence")),
    ("CLMM-07", re.compile(r"sqrt_price|tick_math|compute_swap_step|get_delta_[ab]")),
    ("SHARE-08", re.compile(r"total_supply|mint_shares|burn_shares|redeem")),
    ("COIN-11", re.compile(r"coin::split|balance::split|coin::take|balance::withdraw")),
    ("TIME-12", re.compile(r"clock::timestamp_ms|tx_context::epoch")),
]


def _resolve_cli_output_path(raw: str | Path) -> Path:
    """Resolve CLI output inside explicit local roots and reject traversal (S8707)."""
    candidate = Path(raw).expanduser().resolve()
    roots = {
        ROOT_DIR.resolve(),
        Path.cwd().resolve(),
        Path(DATA_ROOT).resolve(),
        Path(tempfile.gettempdir()).resolve(),
        Path(SHM_IPC).resolve(),
        Path(SHM_SNAPSHOTS).resolve(),
    }
    for key in ("SHADOW_ALLOWED_LOCAL_ROOTS", "SHADOW_DATA_ROOT"):
        value = os.environ.get(key, "").strip()
        if value:
            roots.update(Path(item).expanduser().resolve() for item in value.split(os.pathsep) if item.strip())
    if not any(candidate == root or candidate.is_relative_to(root) for root in roots):
        raise ValueError(f"Output path outside allowed SHADOW roots rejected: {candidate}")
    return candidate


def _atomic_write_json(target_path: str | Path, payload: object) -> None:
    target = _resolve_cli_output_path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent,
            prefix=f".{target.name}.", suffix=".tmp", delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            json.dump(payload, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def _strip_comments(src: str) -> str:
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def _extract_brace_body(text: str, open_brace_idx: int) -> str:
    depth = 0
    for idx in range(open_brace_idx, len(text)):
        ch = text[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_brace_idx + 1 : idx]
    return text[open_brace_idx + 1 :]


def find_knowdit_parser() -> str | None:
    """Locate compiled `knowdit-parser` (`Sui_Move_to_Knowledge_Graph`) binary."""
    bin_root = resolve_bin_dir(ROOT_DIR)
    candidates = [
        os.environ.get("SHADOW_KNOWDIT_PARSER_BIN", ""),
        os.path.join(bin_root, "knowdit-parser"),
        os.path.join(DATA_ROOT, "bin", "knowdit-parser"),
        "/srv/shadow/prod/bin/knowdit-parser",
        "/usr/local/bin/knowdit-parser",
        str(ROOT_DIR / "tools" / "bin" / "knowdit-parser"),
        str(ROOT_DIR / "tools" / "bin" / "knowdit-parser.exe"),
        str(ROOT_DIR / "external_frameworks" / "Sui_Move_to_Knowledge_Graph" / "target" / "release" / "knowdit-parser"),
        str(ROOT_DIR / "external_frameworks" / "Sui_Move_to_Knowledge_Graph" / "target" / "release" / "knowdit-parser.exe"),
        shutil.which("knowdit-parser") or "",
        shutil.which("sui-move-knowledge-graph") or "",
    ]
    for raw in candidates:
        if raw and Path(raw).is_file() and os.access(raw, os.X_OK):
            return raw
    return None


def resolve_package_metadata(package_dir: Path, explicit_protocol: str | None) -> tuple[str, dict[str, str]]:
    """Read Move.toml package name and named addresses."""
    move_toml = package_dir / "Move.toml"
    pkg_name = package_dir.name
    addresses: dict[str, str] = {}
    if move_toml.is_file():
        try:
            data = tomllib.loads(move_toml.read_text(encoding="utf-8", errors="ignore"))
            pkg_name = str(data.get("package", {}).get("name") or pkg_name)
            raw_addrs = data.get("addresses", {})
            if isinstance(raw_addrs, dict):
                addresses = {str(k): str(v) for k, v in raw_addrs.items()}
        except (OSError, tomllib.TOMLDecodeError) as exc:
            logger.warning("Failed to parse Move.toml in %s: %s", package_dir, exc)
    protocol = explicit_protocol or pkg_name
    return protocol, addresses


def discover_package_artifacts(package_dir: Path) -> tuple[list[Path], list[Path], Path | None]:
    """Discover `.move` sources and compiled `.mv` bytecode directories in `package_dir`."""
    sources_root = package_dir / "sources" if (package_dir / "sources").is_dir() else package_dir
    move_files: list[Path] = []
    for root, dirs, names in os.walk(sources_root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and d != "tests")
        for name in sorted(names):
            if name.endswith(".move"):
                move_files.append(Path(root) / name)

    mv_dirs_set: set[Path] = set()
    build_dir = package_dir / "build"
    if build_dir.is_dir():
        for root, dirs, names in os.walk(build_dir):
            dirs[:] = sorted(d for d in dirs if d != "dependencies")
            if any(name.endswith(".mv") for name in names):
                mv_dirs_set.add(Path(root))
    bytecode_mod_dir = package_dir / "bytecode_modules"
    if bytecode_mod_dir.is_dir() and any(bytecode_mod_dir.glob("*.mv")):
        mv_dirs_set.add(bytecode_mod_dir)
    if not mv_dirs_set and any(package_dir.glob("*.mv")):
        mv_dirs_set.add(package_dir)

    return sorted(move_files), sorted(mv_dirs_set), (sources_root if move_files else None)


def run_knowdit_parser(
    parser_bin: str | None,
    bytecode_dirs: list[Path],
    sources_dir: Path | None,
) -> dict[str, Any]:
    """Run compiled `knowdit-parser` on discovered `.mv` bytecode directories."""
    result: dict[str, Any] = {
        "invoked": False,
        "binary": parser_bin,
        "nodes": [],
        "edges": [],
        "warnings": [],
        "bytecode_dirs": [str(d) for d in bytecode_dirs],
    }
    if not parser_bin or not bytecode_dirs:
        return result

    result["invoked"] = True
    with tempfile.TemporaryDirectory(prefix="knowdit_parser_") as tmpdir:
        for bdir in bytecode_dirs:
            cmd = [parser_bin, "--path", str(bdir), "detector"]
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, cwd=tmpdir)
            except (OSError, subprocess.TimeoutExpired) as exc:
                result["warnings"].append(f"knowdit-parser execution error on {bdir}: {exc.__class__.__name__}: {exc}")
                continue
            for line in (proc.stdout + "\n" + proc.stderr).splitlines():
                if "Fail to deserialize" in line:
                    result["warnings"].append(line.strip())
            if proc.returncode != 0:
                result["warnings"].append(
                    f"knowdit-parser exit={proc.returncode} on {bdir}: {(proc.stderr or proc.stdout).strip()[:240]}"
                )
                continue
            stdout_txt = (proc.stdout or "").strip()
            if stdout_txt.startswith("{"):
                try:
                    parsed = json.loads(stdout_txt)
                    if isinstance(parsed, dict):
                        result["nodes"].extend(parsed.get("nodes", []))
                        result["edges"].extend(parsed.get("edges", []))
                except json.JSONDecodeError:
                    pass
            for graph_json in sorted(Path(tmpdir).glob("*graph*.json")):
                try:
                    parsed = json.loads(graph_json.read_text(encoding="utf-8"))
                    if isinstance(parsed, dict):
                        result["nodes"].extend(parsed.get("nodes", []))
                        result["edges"].extend(parsed.get("edges", []))
                except (OSError, json.JSONDecodeError) as exc:
                    result["warnings"].append(f"Failed reading {graph_json}: {exc}")
    return result


def _parse_use_aliases(src: str) -> dict[str, str]:
    aliases: dict[str, str] = {}
    for match in RE_USE.finditer(src):
        base = match.group(1)
        group_items = match.group(2)
        member = match.group(3)
        alias = match.group(4)
        mod_short = base.split("::")[-1]
        if group_items:
            for item in group_items.split(","):
                item = item.strip()
                if not item:
                    continue
                if " as " in item:
                    orig, al = [x.strip() for x in item.split(" as ", 1)]
                    aliases[al] = f"{base}::{orig}"
                elif item == "Self":
                    aliases[mod_short] = base
                else:
                    aliases[item] = f"{base}::{item}"
        elif member:
            aliases[alias or member] = f"{base}::{member}"
        else:
            aliases[alias or mod_short] = base
    return aliases


def _extract_mut_shared_params(params: str) -> list[str]:
    """Linearly extract `&mut` non-TxContext parameter declarations (Sonar S8786 safe)."""
    mut_params: list[str] = []
    if "&mut" not in params:
        return mut_params
    depth = 0
    start = 0
    parts: list[str] = []
    for idx, ch in enumerate(params):
        if ch in "<([":
            depth += 1
        elif ch in ">)]" and depth > 0:
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(params[start:idx])
            start = idx + 1
    parts.append(params[start:])
    for raw_part in parts:
        part = raw_part.strip()
        if "&mut" not in part:
            continue
        low = part.lower()
        if "txcontext" in low or "tx_context" in low or "clock" in low:
            continue
        mut_params.append(part)
    return mut_params


def _detect_defects(snippet: str) -> list[str]:
    hits = [tid for tid, rx in DEFECT_PATTERNS if rx.search(snippet)]
    return hits


def analyze_move_sources(
    package_dir: Path,
    move_files: list[Path],
    protocol: str,
    addresses: dict[str, str],
) -> dict[str, Any]:
    """Parse Move source files to extract modules, structs, functions, capabilities, and calls."""
    modules: list[dict[str, Any]] = []
    structs: list[dict[str, Any]] = []
    functions: list[dict[str, Any]] = []
    capabilities: list[dict[str, Any]] = []
    call_edges: list[dict[str, Any]] = []
    defi_shared_objects: list[dict[str, Any]] = []

    for mf in move_files:
        if not mf.is_file():
            continue
        try:
            raw_text = mf.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        clean = _strip_comments(raw_text)
        rel_file = os.path.relpath(mf, package_dir)
        mod_match = RE_MODULE.search(clean)
        pkg_addr = mod_match.group(1) if mod_match else protocol
        mod_name = mod_match.group(2) if mod_match else mf.stem
        resolved_addr = addresses.get(pkg_addr, pkg_addr)
        mod_id = f"{pkg_addr}::{mod_name}"
        aliases = _parse_use_aliases(clean)

        modules.append(
            {
                "id": mod_id,
                "address": resolved_addr,
                "name": mod_name,
                "file": rel_file,
            }
        )

        for sm in RE_STRUCT.finditer(clean):
            s_name = sm.group(1)
            abilities_raw = (sm.group(2) or "").strip()
            abilities = [a.strip() for a in abilities_raw.split(",") if a.strip()]
            body_lines = [ln.strip().rstrip(",") for ln in sm.group(3).splitlines() if ln.strip() and ":" in ln]
            fields = [ln.split(":", 1)[0].strip() for ln in body_lines]
            is_resource = "key" in abilities
            s_id = f"{mod_id}::{s_name}"
            structs.append(
                {
                    "id": s_id,
                    "module_id": mod_id,
                    "name": s_name,
                    "abilities": abilities,
                    "is_resource": is_resource,
                    "fields": fields,
                    "file": rel_file,
                }
            )
            if is_resource or RE_CAP_TYPE.search(s_name):
                if RE_CAP_TYPE.search(s_name):
                    capabilities.append(
                        {
                            "id": s_id,
                            "module_id": mod_id,
                            "name": s_name,
                            "kind": "capability_struct",
                            "abilities": abilities,
                            "file": rel_file,
                        }
                    )
                if is_resource and not s_name.endswith("Cap"):
                    defi_shared_objects.append(
                        {
                            "id": f"{protocol.lower()}_{mod_name}_{s_name}".lower(),
                            "protocol": protocol,
                            "struct": f"{resolved_addr}::{mod_name}::{s_name}",
                            "fields": fields,
                            "defects": _detect_defects(raw_text) or ["CAP-01"],
                        }
                    )

        for fm in RE_FUN.finditer(clean):
            vis_raw = (fm.group("vis") or "").strip()
            f_name = fm.group("name")
            params = fm.group("params").strip()
            ret = (fm.group("ret") or "").strip()
            is_native = "native" in vis_raw
            f_id = f"{mod_id}::{f_name}"
            body = ""
            if fm.group("body") == "{":
                body = _extract_brace_body(clean, fm.end("body") - 1)

            cap_params = sorted(set(RE_CAP_TYPE.findall(params)))
            if cap_params:
                capabilities.append(
                    {
                        "id": f_id,
                        "module_id": mod_id,
                        "name": f_name,
                        "kind": "capability_guarded_function",
                        "guards": cap_params,
                        "file": rel_file,
                    }
                )

            defects = _detect_defects(params + "\n" + body)
            mut_shared_params = _extract_mut_shared_params(params)
            functions.append(
                {
                    "id": f_id,
                    "module_id": mod_id,
                    "name": f_name,
                    "visibility": vis_raw or "private",
                    "is_native": is_native,
                    "capability_guards": cap_params,
                    "mut_shared_params": mut_shared_params,
                    "defects": defects,
                    "return_type": ret,
                    "file": rel_file,
                }
            )

            seen_targets: set[str] = set()
            for cm in RE_CALL.finditer(body):
                raw_callee = cm.group(1)
                parts = raw_callee.split("::")
                if len(parts) == 2:
                    head, fn = parts
                    target_mod = aliases.get(head, head)
                    callee = f"{target_mod}::{fn}" if "::" in target_mod else raw_callee
                else:
                    callee = raw_callee
                if callee not in seen_targets:
                    seen_targets.add(callee)
                    call_edges.append({"type": "Calls", "from": f_id, "to": callee})

    return {
        "modules": modules,
        "structs": structs,
        "functions": functions,
        "capabilities": capabilities,
        "call_edges": call_edges,
        "defi_shared_objects": defi_shared_objects,
    }


def analyze_package(package_dir: Path, explicit_protocol: str | None = None) -> dict[str, Any]:
    """Run full bytecode + source knowledge-graph analysis on a Move package."""
    pkg = package_dir.resolve()
    protocol, addresses = resolve_package_metadata(pkg, explicit_protocol)
    move_files, bytecode_dirs, sources_dir = discover_package_artifacts(pkg)
    mv_files_found = sum(len(list(d.glob("*.mv"))) for d in bytecode_dirs)

    parser_bin = find_knowdit_parser()
    bc_res = run_knowdit_parser(parser_bin, bytecode_dirs, sources_dir)
    src_res = analyze_move_sources(pkg, move_files, protocol, addresses)

    bc_nodes = bc_res["nodes"]
    bc_edges = bc_res["edges"]
    bc_calls = [e for e in bc_edges if e.get("type") == "Calls"]

    # Merge call edges from bytecode graph and Move source analysis (deduplicated)
    merged_calls: list[dict[str, Any]] = []
    seen_calls: set[tuple[str, str]] = set()
    for edge in bc_calls + src_res["call_edges"]:
        key = (str(edge.get("from", "")), str(edge.get("to", "")))
        if key[0] and key[1] and key not in seen_calls:
            seen_calls.add(key)
            merged_calls.append({"type": "Calls", "from": key[0], "to": key[1]})

    status = "OK" if (move_files or bc_nodes) else "NO_MOVE_FILES_FOUND"
    backend = "knowdit-parser+move-ast" if bc_nodes else "move-ast"

    return {
        "status": status,
        "parser_backend": backend,
        "knowdit_parser_binary": parser_bin,
        "knowdit_parser_invoked": bc_res["invoked"],
        "knowdit_parser_warnings": bc_res["warnings"],
        "package": str(pkg),
        "protocol": protocol,
        "move_toml_present": (pkg / "Move.toml").is_file(),
        "move_files_analyzed": len(move_files),
        "mv_files_found": mv_files_found,
        "bytecode_dirs_scanned": bc_res["bytecode_dirs"],
        "modules": src_res["modules"],
        "structs": src_res["structs"],
        "functions": src_res["functions"],
        "capabilities": src_res["capabilities"],
        "call_edges": merged_calls,
        "defi_shared_objects": src_res["defi_shared_objects"],
        "bytecode_graph": {
            "nodes_count": len(bc_nodes),
            "edges_count": len(bc_edges),
            "sample_nodes": bc_nodes[:10],
            "sample_edges": bc_edges[:15],
        },
        "summary": {
            "modules_count": len(src_res["modules"]),
            "structs_count": len(src_res["structs"]),
            "functions_count": len(src_res["functions"]),
            "capabilities_count": len(src_res["capabilities"]),
            "call_edges_count": len(merged_calls),
            "shared_objects_count": len(src_res["defi_shared_objects"]),
            "bytecode_nodes_count": len(bc_nodes),
            "bytecode_edges_count": len(bc_edges),
        },
    }


def _is_loopback_bolt_uri(uri: str) -> bool:
    """Allow auth-less Neo4j only on an exact local bolt endpoint."""
    try:
        parsed = urlsplit(uri)
        _ = parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme.lower() == "bolt"
        and (parsed.hostname or "").lower() in {"127.0.0.1", "localhost"}
        and parsed.username is None
        and parsed.password is None
    )


def step_neo4j_sync(analysis: dict[str, Any]) -> bool:
    """Sync extracted package protocol, shared objects, and call edges to Neo4j."""
    auth_none = os.environ.get("NEO4J_AUTH_NONE") == "1"
    if auth_none and not _is_loopback_bolt_uri(NEO4J_URI):
        logger.warning("Refusing NEO4J_AUTH_NONE for a non-loopback or non-bolt Neo4j URI.")
        return False
    try:
        from neo4j import GraphDatabase

        auth = None if auth_none else (NEO4J_USER, NEO4J_PASS)
        driver = GraphDatabase.driver(NEO4J_URI, auth=auth)
        with driver.session() as session:
            protocol = analysis["protocol"]
            for obj in analysis["defi_shared_objects"]:
                session.run(
                    """
                    MERGE (p:ProtocolNode {name: $protocol})
                    MERGE (d:DeFiSharedObject {id: $id})
                    ON CREATE SET d.struct_name = $struct, d.fields = $fields
                    ON MATCH SET d.struct_name = $struct, d.fields = $fields
                    MERGE (p)-[:MANAGES_OBJECT]->(d)
                    """,
                    protocol=protocol,
                    id=obj["id"],
                    struct=obj["struct"],
                    fields=obj["fields"],
                )
                for defect in obj.get("defects", []):
                    session.run(
                        """
                        MERGE (df:DefectClassNode {defect_id: $defect})
                        MERGE (d:DeFiSharedObject {id: $id})
                        MERGE (d)-[:SUSCEPTIBLE_TO]->(df)
                        """,
                        defect=defect,
                        id=obj["id"],
                    )
        driver.close()
        logger.info("Knowdit package objects synced to Neo4j successfully.")
        return True
    except Exception as exc:
        logger.warning("Neo4j Knowdit sync skipped/unavailable: %s", exc)
        return False


def step_ityfuzz_snapshots(analysis: dict[str, Any]) -> tuple[int, str | None]:
    """ItyFuzz does not support Sui Move v6/v7 bytecode; report honest status without fabricating slices."""
    logger.info(
        "ItyFuzz snapshot generation skipped (ityfuzz_status=UNSUPPORTED_MOVE_V6_V7_BYTECODE, protocol=%s)",
        analysis.get("protocol", "unknown"),
    )
    return 0, None


def step_rex_cycle(analysis: dict[str, Any]) -> bool:
    """Synthetic ReX Sophia/Cognee DB poisoning removed.

    Sophia negative-cache and Cognee penalty updates are recorded strictly from verified
    evaluation outcomes keyed by the full 6-tuple MissionKey, never static RULE-08 templates.
    """
    logger.info(
        "ReX static Sophia/Cognee DB write disabled (read-only package graph analysis for protocol=%s)",
        analysis.get("protocol", "unknown"),
    )
    return False


def update_live_state(analysis: dict[str, Any], snapshot_count: int) -> None:
    """Update `/dev/shm/shadow_ipc/live_state.json` atomically when writable."""
    state_file = Path(SHM_IPC) / "live_state.json"
    try:
        state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.is_file() else {}
        state["knowdit_rex_ityfuzz_status"] = "ONLINE_AND_SYNCED"
        state["knowdit_last_protocol"] = analysis["protocol"]
        state["ityfuzz_status"] = "UNSUPPORTED_MOVE_V6_V7_BYTECODE"
        state["ityfuzz_snapshots_active"] = int(snapshot_count)
        state["knowdit_defi_objects"] = len(analysis["defi_shared_objects"])
        state["last_sync_timestamp"] = int(time.time())
        _atomic_write_json(state_file, state)
    except OSError as exc:
        logger.warning("IPC live_state update skipped: %s", exc)


def _extract_skry_json_payload(stdout_txt: str, out_dir: Path) -> dict[str, Any] | None:
    if out_dir.is_dir():
        for jf in sorted(out_dir.glob("OUT-*.json")):
            try:
                parsed = json.loads(jf.read_text(encoding="utf-8", errors="ignore"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(parsed, dict):
                return parsed
    json_start = stdout_txt.find("{")
    if json_start >= 0:
        try:
            parsed = json.loads(stdout_txt[json_start:])
        except json.JSONDecodeError:
            return None
        if isinstance(parsed, dict):
            return parsed
    return None


def _normalize_skry_violations(violations: list[Any]) -> tuple[dict[str, int], list[dict[str, Any]]]:
    sev: dict[str, int] = {}
    normalized_viols: list[dict[str, Any]] = []
    for v in violations:
        if isinstance(v, dict):
            s = str(v.get("severity") or "unknown").lower()
            sev[s] = sev.get(s, 0) + 1
            if len(normalized_viols) < 50:
                normalized_viols.append({
                    "rule_id": str(v.get("rule_id") or v.get("detector") or v.get("rule") or "SKRY_VIOLATION").strip(),
                    "severity": s.upper() if s != "unknown" else "HIGH",
                    "module": str(v.get("module") or v.get("target_module") or "").strip(),
                    "file": str(v.get("file") or v.get("path") or "").strip(),
                    "message": str(v.get("message") or v.get("description") or "")[:200],
                })
    return sev, normalized_viols


_MOVESCANNER_MAX_BYTECODE_VERSION = 6
_MOVE_BYTECODE_MAGIC = b"\xa1\x1c\xeb\x0b"


def _unsupported_movescanner_bytecode(package_dir: Path) -> list[dict[str, Any]]:
    """Return bytecode modules that MoveScanner's native deserializer cannot consume."""
    _move_files, bytecode_dirs, _sources_dir = discover_package_artifacts(package_dir)
    unsupported: list[dict[str, Any]] = []
    for bytecode_dir in bytecode_dirs:
        for mv_path in sorted(bytecode_dir.glob("*.mv")):
            try:
                with open(mv_path, "rb") as handle:
                    header = handle.read(8)
            except OSError:
                continue
            if len(header) < 8 or header[:4] != _MOVE_BYTECODE_MAGIC:
                continue
            version = int(header[4])
            if version > _MOVESCANNER_MAX_BYTECODE_VERSION:
                unsupported.append({"file": str(mv_path), "version": version})
    return unsupported


def _run_knowdit_source_fallback(package_dir: Path) -> dict[str, Any]:
    """Run Knowdit's real source analysis when native MoveScanner cannot read v7+."""
    move_files, _bytecode_dirs, _sources_dir = discover_package_artifacts(package_dir)
    if not move_files:
        return {
            "status": "UNAVAILABLE",
            "mode": "knowdit_move_ast",
            "source_files": 0,
            "modules": 0,
            "functions": 0,
        }
    try:
        protocol, addresses = resolve_package_metadata(package_dir, None)
        parsed = analyze_move_sources(package_dir, move_files, protocol, addresses)
    except (OSError, ValueError, re.error) as exc:
        return {
            "status": "ERROR",
            "mode": "knowdit_move_ast",
            "source_files": len(move_files),
            "modules": 0,
            "functions": 0,
            "error": f"{exc.__class__.__name__}: {exc}"[:240],
        }
    return {
        "status": "OK",
        "mode": "knowdit_move_ast",
        "source_files": len(move_files),
        "modules": len(parsed.get("modules") or []),
        "functions": len(parsed.get("functions") or []),
    }


def _movescanner_findings_document(raw: Any) -> tuple[list[dict[str, Any]], int]:
    """Validate and normalize a detector document; an empty valid array is a measured zero."""
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        items = None
        for key in ("findings", "results", "vulnerabilities", "violations"):
            if key in raw:
                items = raw[key]
                break
        if items is None:
            raise ValueError("MoveScanner detector JSON has no findings array")
    else:
        raise ValueError("MoveScanner detector JSON must be an object or array")
    if not isinstance(items, list):
        raise ValueError("MoveScanner detector findings must be an array")
    if any(not isinstance(item, dict) for item in items):
        raise ValueError("MoveScanner detector findings must contain only objects")
    normalized = [
        {
            "rule_id": str(
                item.get("rule_id") or item.get("detector") or item.get("kind") or "MOVESCANNER_FINDING"
            ).strip(),
            "severity": str(item.get("severity") or "MEDIUM").strip().upper(),
            "module": str(item.get("module") or item.get("target_module") or "").strip(),
            "file": str(item.get("file") or "").strip(),
        }
        for item in items[:50]
    ]
    return normalized, len(items)


def _gate_status_for_targets(gate_targets: dict[str, dict[str, Any]], run_live_skry: bool) -> str:
    """Aggregate live gate outcomes without turning skipped/failed scans into success."""
    if not run_live_skry:
        return "OK"
    for target in gate_targets.values():
        findings_count = target.get("move_scanner_findings")
        valid_count = isinstance(findings_count, int) and not isinstance(findings_count, bool) and findings_count >= 0
        if target.get("skry_status") != "OK" or target.get("move_scanner_status") != "OK" or not valid_count:
            return "DEGRADED"
    return "OK"


def _valid_movescanner_findings_count(movescanner: dict[str, Any]) -> int | None:
    """Return a native count only for a validated successful detector document."""
    count = movescanner.get("findings_count")
    if (
        movescanner.get("status") == "OK"
        and isinstance(count, int)
        and not isinstance(count, bool)
        and count >= 0
    ):
        return count
    return None


def run_skry_and_movescanner_gate(
    package_dir: Path,
    skry_bin: str | None = None,
    movescanner_bin: str | None = None,
    timeout: int = 60,
) -> dict[str, Any]:
    """Execute live `skry` and `move-scanner` binaries against `package_dir` and report honest counts."""
    skry_path = skry_bin or shutil.which("skry") or ("/usr/local/bin/skry" if os.path.exists("/usr/local/bin/skry") else None)
    ms_path = (
        movescanner_bin
        or shutil.which("move-scanner")
        or shutil.which("movescanner")
        or ("/usr/local/bin/move-scanner" if os.path.exists("/usr/local/bin/move-scanner") else None)
        or ("/usr/local/bin/movescanner" if os.path.exists("/usr/local/bin/movescanner") else None)
    )

    skry_res: dict[str, Any] = {
        "invoked": False,
        "binary": skry_path,
        "status": "UNAVAILABLE",
        "violations_count": 0,
        "severity_counts": {},
        "violations": [],
    }
    if skry_path and os.access(skry_path, os.X_OK):
        skry_res["invoked"] = True
        env = dict(os.environ)
        env["SKRY_NO_LLM"] = "1"
        env["SKRY_SKIP_LLM"] = "1"
        env["SKRY_LLM_MODE"] = "skip"
        try:
            with tempfile.TemporaryDirectory(prefix="shadow_skry_") as tmp_out:
                out_dir = Path(tmp_out)
                proc = subprocess.run(
                    [skry_path, "analyze", str(package_dir), "-o", "json", "-O", str(out_dir)],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    env=env,
                )
                stdout_txt = (proc.stdout or "").strip()
                combined_lower = f"{stdout_txt}\n{proc.stderr or ''}".lower()
                has_fatal = any(
                    marker in combined_lower
                    for marker in ("[error]", "no rule files found", "traceback (most recent call last)", "fatal")
                )
                parsed = _extract_skry_json_payload(stdout_txt, out_dir)
                if proc.returncode in (0, 1) and not has_fatal and parsed is not None:
                    violations = parsed.get("violations")
                    if not isinstance(violations, list):
                        violations = []
                    sev, normalized_viols = _normalize_skry_violations(violations)
                    total_val = parsed.get("total")
                    skry_res["status"] = "OK"
                    skry_res["violations_count"] = int(total_val) if isinstance(total_val, int) else len(violations)
                    skry_res["severity_counts"] = sev
                    skry_res["violations"] = normalized_viols
                elif proc.returncode == 0 and not has_fatal:
                    skry_res["status"] = "OK"
                if skry_res["status"] != "OK":
                    skry_res["status"] = f"EXIT_{proc.returncode}"
                    skry_res["error"] = (proc.stderr or proc.stdout or "")[:240]
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            skry_res["status"] = f"ERROR_{exc.__class__.__name__}"
            skry_res["error"] = str(exc)[:240]

    ms_res: dict[str, Any] = {
        "invoked": False,
        "detector_attempted": False,
        "detector_rc": None,
        "binary": ms_path,
        "status": "UNAVAILABLE",
        "native_status": "NOT_RUN_UNAVAILABLE",
        "mode": "unavailable",
        "findings_count": None,
        "findings": [],
        "fallback": {"status": "NOT_REQUESTED"},
    }
    unsupported_bytecode = _unsupported_movescanner_bytecode(package_dir)
    if unsupported_bytecode:
        first_version = int(unsupported_bytecode[0]["version"])
        ms_res.update({
            "status": f"UNSUPPORTED_BYTECODE_V{first_version}",
            "native_status": f"NOT_RUN_UNSUPPORTED_BYTECODE_V{first_version}",
            "mode": "knowdit_source_fallback",
            "bytecode": {
                "native_max_version": _MOVESCANNER_MAX_BYTECODE_VERSION,
                "unsupported": unsupported_bytecode,
            },
            "fallback": _run_knowdit_source_fallback(package_dir),
            "error": "Native MoveScanner findings are unknown for unsupported bytecode; no zero-findings success inferred.",
        })
    elif ms_path and os.access(ms_path, os.X_OK):
        ms_res["invoked"] = True
        ms_res["detector_attempted"] = True
        ms_res["mode"] = "movescanner_native"
        try:
            with tempfile.TemporaryDirectory(prefix="shadow_knowdit_ms_") as tmp_out:
                detector_out = Path(tmp_out) / "detector.json"
                command = [
                    ms_path,
                    "-p",
                    str(package_dir.resolve()),
                    "-o",
                    str(detector_out),
                    "--skip-build",
                    "-n",
                    "detector",
                ]
                ms_res["detector_command"] = command
                proc = subprocess.run(
                    command,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                )
                ms_res["detector_rc"] = proc.returncode
                combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
                if proc.returncode != 0:
                    if "PermissionError" in combined:
                        ms_res["status"] = "PERMISSION_DENIED"
                        ms_res["error"] = combined.strip().splitlines()[-1][:240]
                    else:
                        ms_res["status"] = f"EXIT_{proc.returncode}"
                        ms_res["error"] = combined.strip()[:240]
                else:
                    try:
                        if detector_out.is_file():
                            raw = json.loads(detector_out.read_text(encoding="utf-8", errors="strict"))
                        elif (proc.stdout or "").strip():
                            raw = json.loads(proc.stdout)
                        else:
                            raise ValueError("MoveScanner detector produced no JSON output")
                        findings, findings_count = _movescanner_findings_document(raw)
                    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
                        ms_res["status"] = "DETECTOR_PARSE_ERROR"
                        ms_res["error"] = f"{exc.__class__.__name__}: {exc}"[:240]
                    else:
                        ms_res["status"] = "OK"
                        ms_res["findings_count"] = findings_count
                        ms_res["findings"] = findings
        except (OSError, subprocess.TimeoutExpired) as exc:
            ms_res["status"] = f"ERROR_{exc.__class__.__name__}"
            ms_res["error"] = str(exc)[:240]
        ms_res["native_status"] = str(ms_res["status"])

    return {"skry": skry_res, "movescanner": ms_res}


_BATCH_SKIP_DIR_PREFIXES = ("install_", "concolic_install_")
_BATCH_SKIP_EXACT = frozenset({"belobog_runs", "movy_runs", "shadow_ipc", "shadow_canary_pkg", "tests"})
_FLASHLOAN_CALL_TOKENS = ("flash_loan", "flash_swap", "borrow_flash", "repay_flash", "flashloan", "flashreceipt")
_ORACLE_CALL_TOKENS = ("pyth::", "price_info", "x_oracle", "get_price", "update_price", "oracle")
_DEFECT_TO_ATLAS_CLASS: dict[str, list[str]] = {
    "CAP-01": ["B2"],
    "CAP-02": ["B2", "E1"],
    "ARITH-03": ["A1", "A4"],
    "DOF-04": ["B1", "D2"],
    "FLASH-05": ["D1", "F1"],
    "ORACLE-06": ["C1", "C3"],
    "CLMM-07": ["A1", "A2"],
    "SHARE-08": ["A1", "A4"],
    "COIN-11": ["B1", "D1"],
    "TIME-12": ["C1", "C2"],
}
_HIGH_SEVERITY_DEFECTS = frozenset({"CAP-02", "ARITH-03", "FLASH-05", "ORACLE-06", "CLMM-07", "SHARE-08"})


def _validate_safe_directory(raw_dir: str | Path, *, create: bool = False) -> Path:
    text = str(raw_dir or "").strip()
    if not text or "\x00" in text:
        raise ValueError("Directory path must be non-empty and free of null bytes")
    raw_path = Path(text)
    if ".." in raw_path.parts:
        raise ValueError(f"Path traversal blocked: {text}")
    resolved = raw_path.resolve()
    if resolved == resolved.parent:
        raise ValueError(f"Refusing filesystem root directory: {resolved}")
    if create:
        resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def _resolve_batch_ipc_dir(ipc_dir: str | Path | None) -> Path:
    ssd_ipc = Path("/srv/shadow/prod/ipc")
    fallback_ipc = str(ssd_ipc) if ssd_ipc.is_dir() else SHM_IPC
    raw = ipc_dir if ipc_dir is not None else (
        os.environ.get("SHADOW_IPC_DIR") or os.environ.get("SHADOW_IPC_ROOT") or fallback_ipc
    )
    return _validate_safe_directory(raw, create=True)


def _atomic_write_json_tempfile(target_path: Path, payload: object) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target_path.parent,
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            json.dump(payload, handle, indent=2, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target_path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def _normalize_protocol_slug(raw: str) -> str:
    cleaned = str(raw or "").strip().lower().replace("-", "_")
    chars = [ch if (ch.isalnum() or ch == "_") else "_" for ch in cleaned]
    return "".join(chars).strip("_") or "unknown"


def _is_batch_skipped_dirname(name: str) -> bool:
    low = str(name or "").strip().lower()
    if not low or low in SKIP_DIRS or low in _BATCH_SKIP_EXACT:
        return True
    if "belobog" in low or low.endswith("_mock") or "canary" in low:
        return True
    return any(low.startswith(pref) for pref in _BATCH_SKIP_DIR_PREFIXES)


def _has_direct_move_or_mv_artifacts(pkg_dir: Path) -> bool:
    if any(pkg_dir.glob("*.move")) or any(pkg_dir.glob("*.mv")):
        return True
    src_dir = pkg_dir / "sources"
    if src_dir.is_dir() and any(src_dir.glob("*.move")):
        return True
    bc_dir = pkg_dir / "bytecode_modules"
    return bc_dir.is_dir() and any(bc_dir.glob("*.mv"))


def _discover_move_packages_up_to_depth(
    move_targets_root: Path,
    max_depth: int = 3,
) -> list[dict[str, Any]]:
    """Discover installed Move packages under `move_targets_root`, including nested `Move.toml` up to `max_depth`."""
    discovered: list[dict[str, Any]] = []
    seen_dirs: set[Path] = set()
    covered_top_dirs: set[str] = set()
    eff_max_depth = max(1, int(max_depth))

    for root, dirs, names in os.walk(move_targets_root):
        cur_path = Path(root).resolve()
        rel_parts = cur_path.relative_to(move_targets_root).parts
        depth = len(rel_parts)
        dirs[:] = sorted(d for d in dirs if not _is_batch_skipped_dirname(d))
        if depth >= eff_max_depth:
            dirs[:] = []
        if "Move.toml" in names and cur_path not in seen_dirs:
            top_proto = _normalize_protocol_slug(rel_parts[0] if rel_parts else cur_path.name)
            seen_dirs.add(cur_path)
            if rel_parts:
                covered_top_dirs.add(rel_parts[0])
            discovered.append({
                "package_dir": cur_path,
                "protocol": top_proto,
                "rel_path": "/".join(rel_parts) if rel_parts else ".",
                "depth": depth,
                "has_move_toml": True,
            })

    for child in sorted(move_targets_root.iterdir(), key=lambda p: p.name):
        if not child.is_dir() or _is_batch_skipped_dirname(child.name):
            continue
        if child.name in covered_top_dirs:
            continue
        resolved_child = child.resolve()
        if resolved_child not in seen_dirs and _has_direct_move_or_mv_artifacts(resolved_child):
            seen_dirs.add(resolved_child)
            discovered.append({
                "package_dir": resolved_child,
                "protocol": _normalize_protocol_slug(child.name),
                "rel_path": child.name,
                "depth": 1,
                "has_move_toml": False,
            })

    discovered.sort(key=lambda item: (item["protocol"], item["depth"], item["rel_path"]))
    return discovered


def _make_static_fact(
    *,
    tool: str,
    rule_id: str,
    category: str,
    severity: str,
    protocol: str,
    module_key: str,
    symbol: str = "",
    detail: str = "",
    defect_classes: list[str] | None = None,
) -> dict[str, Any]:
    norm_tool = str(tool).strip().lower()
    norm_rule = str(rule_id).strip()
    norm_sev = str(severity).strip().upper()
    norm_mod = str(module_key).strip()
    digest = hashlib.sha256(
        f"{norm_tool}|{norm_rule}|{norm_mod}|{norm_sev}".encode("utf-8")
    ).hexdigest()[:16]
    rec: dict[str, Any] = {
        "fact_id": f"fact_{norm_tool}_{digest}",
        "tool": norm_tool,
        "rule_id": norm_rule,
        "category": category,
        "severity": norm_sev,
        "protocol": protocol,
        "module_key": norm_mod,
    }
    if symbol:
        rec["symbol"] = symbol
    if detail:
        rec["detail"] = detail[:200]
    if defect_classes:
        rec["defect_classes"] = sorted(set(defect_classes))
    return rec


def _extract_module_short_name(module_id: str, fallback: str = "core") -> str:
    text = str(module_id or "").strip()
    if "::" in text:
        parts = [p.strip() for p in text.split("::") if p.strip()]
        if len(parts) >= 2:
            return _normalize_protocol_slug(parts[1])
    return _normalize_protocol_slug(text) if text else fallback


def _new_module_fact_bucket() -> dict[str, Any]:
    return {
        "mut_fns": [],
        "unguarded_mut_fns": [],
        "shared_structs": [],
        "cap_symbols": [],
        "admin_defects": set(),
        "flash_symbols": [],
        "oracle_symbols": [],
        "other_defects": set(),
    }


def _populate_function_facts_into_buckets(
    protocol: str,
    functions: list[dict[str, Any]],
    mod_buckets: dict[str, dict[str, Any]],
) -> None:
    for fn in functions:
        mod_key = f"{protocol}::{_extract_module_short_name(str(fn.get('module_id') or ''))}"
        b = mod_buckets.setdefault(mod_key, _new_module_fact_bucket())
        fn_name = str(fn.get("name") or "")
        vis = str(fn.get("visibility") or "")
        defects = fn.get("defects") or []

        if (fn.get("mut_shared_params") or []) and ("public" in vis or "entry" in vis):
            b["mut_fns"].append(fn_name)
            if not (fn.get("capability_guards") or []):
                b["unguarded_mut_fns"].append(fn_name)
        if "CAP-01" in defects or "CAP-02" in defects:
            b["admin_defects"].update(d for d in defects if d in ("CAP-01", "CAP-02"))
            b["cap_symbols"].append(fn_name)
        if "FLASH-05" in defects or any(tok in fn_name.lower() for tok in _FLASHLOAN_CALL_TOKENS):
            b["flash_symbols"].append(fn_name)
        if "ORACLE-06" in defects or any(tok in fn_name.lower() for tok in _ORACLE_CALL_TOKENS):
            b["oracle_symbols"].append(fn_name)
        b["other_defects"].update(d for d in defects if d not in ("CAP-01", "CAP-02", "FLASH-05", "ORACLE-06"))


def _populate_module_buckets_from_analysis(
    protocol: str,
    analysis: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    mod_buckets: dict[str, dict[str, Any]] = {}
    for mod in analysis.get("modules") or []:
        mod_key = f"{protocol}::{_normalize_protocol_slug(str(mod.get('name') or 'core'))}"
        mod_buckets.setdefault(mod_key, _new_module_fact_bucket())

    for st in analysis.get("structs") or []:
        mod_key = f"{protocol}::{_extract_module_short_name(str(st.get('module_id') or ''))}"
        s_name = str(st.get("name") or "")
        if st.get("is_resource") and not s_name.endswith("Cap"):
            mod_buckets.setdefault(mod_key, _new_module_fact_bucket())["shared_structs"].append(s_name)

    for cap in analysis.get("capabilities") or []:
        mod_key = f"{protocol}::{_extract_module_short_name(str(cap.get('module_id') or ''))}"
        mod_buckets.setdefault(mod_key, _new_module_fact_bucket())["cap_symbols"].append(str(cap.get("name") or "Cap"))

    _populate_function_facts_into_buckets(protocol, analysis.get("functions") or [], mod_buckets)

    for edge in analysis.get("call_edges") or []:
        mod_key = f"{protocol}::{_extract_module_short_name(str(edge.get('from') or ''))}"
        callee = str(edge.get("to") or "")
        callee_low = callee.lower()
        b = mod_buckets.setdefault(mod_key, _new_module_fact_bucket())
        if any(tok in callee_low for tok in _FLASHLOAN_CALL_TOKENS):
            b["flash_symbols"].append(callee)
        if any(tok in callee_low for tok in _ORACLE_CALL_TOKENS):
            b["oracle_symbols"].append(callee)
    return mod_buckets


def _emit_single_bucket_facts(protocol: str, mod_key: str, b: dict[str, Any]) -> list[dict[str, Any]]:
    facts: list[dict[str, Any]] = []
    if b["mut_fns"] or (b["shared_structs"] and "COIN-11" in b["other_defects"]):
        is_unguarded = bool(b["unguarded_mut_fns"])
        syms = b["unguarded_mut_fns"] or b["mut_fns"] or b["shared_structs"]
        facts.append(_make_static_fact(
            tool="knowdit",
            rule_id="KNOWDIT_SHARED_OBJECT_MUTATION",
            category="shared_object_mutation",
            severity="HIGH" if is_unguarded else "MEDIUM",
            protocol=protocol,
            module_key=mod_key,
            symbol=",".join(syms[:4]),
            detail=f"mut_fns={len(b['mut_fns'])}, unguarded={len(b['unguarded_mut_fns'])}, shared_structs={len(b['shared_structs'])}",
            defect_classes=["B1", "D2"],
        ))
    if b["cap_symbols"] or b["admin_defects"]:
        sev = "HIGH" if "CAP-02" in b["admin_defects"] else "MEDIUM"
        facts.append(_make_static_fact(
            tool="knowdit",
            rule_id="KNOWDIT_CAPABILITY_ADMIN_SURFACE",
            category="capability_admin",
            severity=sev,
            protocol=protocol,
            module_key=mod_key,
            symbol=",".join(sorted(set(b["cap_symbols"]))[:4]),
            detail=f"cap_symbols={len(set(b['cap_symbols']))}, admin_defects={sorted(b['admin_defects'])}",
            defect_classes=["B2", "E1"],
        ))
    if b["flash_symbols"]:
        facts.append(_make_static_fact(
            tool="knowdit",
            rule_id="KNOWDIT_FLASHLOAN_CALL",
            category="flashloan_call",
            severity="HIGH",
            protocol=protocol,
            module_key=mod_key,
            symbol=",".join(sorted(set(b["flash_symbols"]))[:4]),
            detail=f"flashloan_calls={len(set(b['flash_symbols']))}",
            defect_classes=["D1", "F1"],
        ))
    if b["oracle_symbols"]:
        facts.append(_make_static_fact(
            tool="knowdit",
            rule_id="KNOWDIT_ORACLE_CALL",
            category="oracle_call",
            severity="HIGH",
            protocol=protocol,
            module_key=mod_key,
            symbol=",".join(sorted(set(b["oracle_symbols"]))[:4]),
            detail=f"oracle_calls={len(set(b['oracle_symbols']))}",
            defect_classes=["C1", "C3"],
        ))
    for tid in sorted(b["other_defects"]):
        facts.append(_make_static_fact(
            tool="knowdit",
            rule_id=f"KNOWDIT_{tid.replace('-', '_')}",
            category="static_defect",
            severity="HIGH" if tid in _HIGH_SEVERITY_DEFECTS else "MEDIUM",
            protocol=protocol,
            module_key=mod_key,
            detail=f"static_pattern={tid}",
            defect_classes=_DEFECT_TO_ATLAS_CLASS.get(tid, ["A1"]),
        ))
    return facts


def _collect_bytecode_fallback_facts(protocol: str, analysis: dict[str, Any]) -> list[dict[str, Any]]:
    facts: list[dict[str, Any]] = []
    if int(analysis.get("mv_files_found") or 0) <= 0:
        return facts
    for bdir_str in analysis.get("bytecode_dirs_scanned") or []:
        for mv_file in sorted(Path(bdir_str).glob("*.mv"))[:8]:
            mod_key = f"{protocol}::{_normalize_protocol_slug(mv_file.stem)}"
            facts.append(_make_static_fact(
                tool="knowdit",
                rule_id="KNOWDIT_BYTECODE_MODULE_SURFACE",
                category="bytecode_surface",
                severity="LOW",
                protocol=protocol,
                module_key=mod_key,
                symbol=mv_file.name,
                detail="compiled_mv_module_present",
            ))
    return facts


def _collect_knowdit_module_facts(
    protocol: str,
    analysis: dict[str, Any],
) -> list[dict[str, Any]]:
    """Derive concrete per-`protocol::module` Datalog/static facts from `analyze_package` output."""
    mod_buckets = _populate_module_buckets_from_analysis(protocol, analysis)
    facts: list[dict[str, Any]] = []
    for mod_key, bucket in sorted(mod_buckets.items()):
        facts.extend(_emit_single_bucket_facts(protocol, mod_key, bucket))
    if not facts:
        facts.extend(_collect_bytecode_fallback_facts(protocol, analysis))
    return facts


def _collect_live_gate_facts(
    protocol: str,
    default_module_key: str,
    gate_result: dict[str, Any],
) -> list[dict[str, Any]]:
    """Normalize live Skry violations and MoveScanner findings into per-module facts."""
    facts: list[dict[str, Any]] = []
    skry_info = gate_result.get("skry") or {}
    skry_viols = skry_info.get("violations") or []
    for viol in skry_viols:
        if not isinstance(viol, dict):
            continue
        raw_mod = str(viol.get("module") or "").strip()
        if not raw_mod and viol.get("file"):
            raw_mod = Path(str(viol["file"])).stem
        mod_key = f"{protocol}::{_extract_module_short_name(raw_mod)}" if raw_mod else default_module_key
        facts.append(_make_static_fact(
            tool="skry",
            rule_id=str(viol.get("rule_id") or "SKRY_VIOLATION"),
            category="skry_violation",
            severity=str(viol.get("severity") or "HIGH"),
            protocol=protocol,
            module_key=mod_key,
            detail=str(viol.get("message") or ""),
        ))
    if not skry_viols and int(skry_info.get("violations_count") or 0) > 0:
        cnt = int(skry_info["violations_count"])
        facts.append(_make_static_fact(
            tool="skry",
            rule_id=f"SKRY_DATALOG_VIOLATION_{cnt}",
            category="skry_violation",
            severity="HIGH" if cnt >= 2 else "MEDIUM",
            protocol=protocol,
            module_key=default_module_key,
            detail=f"skry_violations_count={cnt}",
        ))

    ms_info = gate_result.get("movescanner") or {}
    ms_findings = ms_info.get("findings") or []
    for finding in ms_findings:
        if not isinstance(finding, dict):
            continue
        raw_mod = str(finding.get("module") or "").strip()
        if not raw_mod and finding.get("file"):
            raw_mod = Path(str(finding["file"])).stem
        mod_key = f"{protocol}::{_extract_module_short_name(raw_mod)}" if raw_mod else default_module_key
        facts.append(_make_static_fact(
            tool="move_scanner",
            rule_id=str(finding.get("rule_id") or "MOVESCANNER_FINDING"),
            category="movescanner_finding",
            severity=str(finding.get("severity") or "MEDIUM"),
            protocol=protocol,
            module_key=mod_key,
        ))
    if not ms_findings and int(ms_info.get("findings_count") or 0) > 0:
        cnt = int(ms_info["findings_count"])
        facts.append(_make_static_fact(
            tool="move_scanner",
            rule_id=f"MOVESCANNER_FINDING_{cnt}",
            category="movescanner_finding",
            severity="HIGH" if cnt >= 2 else "MEDIUM",
            protocol=protocol,
            module_key=default_module_key,
            detail=f"movescanner_findings_count={cnt}",
        ))
    return facts


def scan_all_move_targets_to_ipc(
    move_targets_dir: str | Path,
    ipc_dir: str | Path | None = None,
    run_live_skry: bool = True,
    max_skry_targets: int = 0,
) -> dict[str, Any]:
    """Scan all Move packages under `move_targets_dir` (incl. nested `Move.toml` up to depth 3)
    with `analyze_package` + `run_skry_and_movescanner_gate` and atomically write
    `<ipc_dir>/knowdit_facts.json` and `<ipc_dir>/skry_movescanner_gate_status.json`."""
    ipc_root = _resolve_batch_ipc_dir(ipc_dir)
    knowdit_path = ipc_root / "knowdit_facts.json"
    skry_gate_path = ipc_root / "skry_movescanner_gate_status.json"
    generated_at = datetime.now(timezone.utc).isoformat()

    targets_root = _validate_safe_directory(move_targets_dir, create=False)
    if not targets_root.is_dir():
        empty_knowdit = {
            "schema_version": "pkg66-knowdit-facts-v1",
            "generated_at": generated_at,
            "status": "SKIPPED_NO_MOVE_TARGETS_DIR",
            "move_targets_dir": str(targets_root),
            "packages_scanned": 0,
            "protocols_scanned": [],
            "facts_count": 0,
            "facts": [],
        }
        empty_gate = {
            "schema_version": "pkg66-skry-movescanner-gate-v1",
            "generated_at": generated_at,
            "status": "SKIPPED_NO_MOVE_TARGETS_DIR",
            "move_targets_dir": str(targets_root),
            "run_live_skry": bool(run_live_skry),
            "max_skry_targets": max(0, int(max_skry_targets)),
            "skry_targets_executed": 0,
            "violations": [],
            "move_scanner_findings": [],
            "targets": {},
        }
        _atomic_write_json_tempfile(knowdit_path, empty_knowdit)
        _atomic_write_json_tempfile(skry_gate_path, empty_gate)
        return {
            "ok": False,
            "status": "SKIPPED_NO_MOVE_TARGETS_DIR",
            "move_targets_dir": str(targets_root),
            "ipc_dir": str(ipc_root),
            "knowdit_facts_path": str(knowdit_path),
            "skry_gate_path": str(skry_gate_path),
            "packages_scanned": 0,
            "protocols_scanned": [],
            "facts_count": 0,
            "skry_targets_executed": 0,
            "skry_violations_total": 0,
            "movescanner_findings_total": 0,
            "category_counts": {},
        }

    packages = _discover_move_packages_up_to_depth(targets_root, max_depth=3)
    # Unthrottled by default (max_skry_targets <= 0 scans all discovered Move packages; no SKIPPED_LIMIT on cetus_clmm/deepbook)
    eff_max_skry = int(max_skry_targets) if int(max_skry_targets) > 0 else len(packages)
    all_facts: list[dict[str, Any]] = []
    seen_fact_ids: set[str] = set()
    skry_violations_facts: list[dict[str, Any]] = []
    ms_findings_facts: list[dict[str, Any]] = []
    gate_targets: dict[str, dict[str, Any]] = {}
    package_summaries: list[dict[str, Any]] = []
    protocols_seen: set[str] = set()
    skry_executed = 0
    skry_violations_total = 0
    ms_findings_total = 0
    ms_findings_total_known = True

    for pkg_meta in packages:
        pkg_dir: Path = pkg_meta["package_dir"]
        protocol: str = pkg_meta["protocol"]
        protocols_seen.add(protocol)
        try:
            analysis = analyze_package(pkg_dir, explicit_protocol=protocol)
        except OSError:
            continue
        pkg_facts = _collect_knowdit_module_facts(protocol, analysis)

        first_mod = (
            _normalize_protocol_slug(str(analysis["modules"][0].get("name") or "core"))
            if analysis.get("modules")
            else "core"
        )
        default_mod_key = f"{protocol}::{first_mod}"

        gate_res: dict[str, Any] | None = None
        if run_live_skry and skry_executed < eff_max_skry and int(analysis.get("move_files_analyzed") or 0) > 0:
            gate_res = run_skry_and_movescanner_gate(pkg_dir)
            skry_executed += 1
            gate_facts = _collect_live_gate_facts(protocol, default_mod_key, gate_res)
            pkg_facts.extend(gate_facts)
            skry_violations_total += int((gate_res.get("skry") or {}).get("violations_count") or 0)
            ms_info = gate_res.get("movescanner") or {}
            ms_count = _valid_movescanner_findings_count(ms_info)
            if ms_count is not None:
                ms_findings_total += ms_count
            else:
                ms_findings_total_known = False
            for gf in gate_facts:
                if gf["tool"] == "skry":
                    skry_violations_facts.append(gf)
                elif gf["tool"] == "move_scanner":
                    ms_findings_facts.append(gf)

        added_for_pkg = 0
        for fact in pkg_facts:
            if fact["fact_id"] not in seen_fact_ids:
                seen_fact_ids.add(fact["fact_id"])
                all_facts.append(fact)
                added_for_pkg += 1

        skry_sub = (gate_res or {}).get("skry") or {}
        ms_sub = (gate_res or {}).get("movescanner") or {}
        target_entry_key = pkg_meta["rel_path"]
        skry_status = str(skry_sub.get("status") or ("SKIPPED_LIMIT" if run_live_skry else "SKIPPED_DISABLED"))
        move_scanner_status = str(
            ms_sub.get("status") or ("SKIPPED_LIMIT" if run_live_skry else "SKIPPED_DISABLED")
        )
        ms_count = _valid_movescanner_findings_count(ms_sub)
        if move_scanner_status == "OK" and ms_count is not None:
            target_ms_count: int | None = ms_count
        elif move_scanner_status == "SKIPPED_DISABLED":
            target_ms_count = 0
        else:
            target_ms_count = None
            if run_live_skry:
                ms_findings_total_known = False
        gate_targets[target_entry_key] = {
            "protocol": protocol,
            "package_dir": str(pkg_dir),
            "module_key": default_mod_key,
            "move_files_analyzed": int(analysis.get("move_files_analyzed") or 0),
            "mv_files_found": int(analysis.get("mv_files_found") or 0),
            "knowdit_facts_emitted": added_for_pkg,
            "skry_status": skry_status,
            "skry_violations": int(skry_sub.get("violations_count") or 0),
            "move_scanner_status": move_scanner_status,
            "move_scanner_findings": target_ms_count,
        }
        package_summaries.append({
            "protocol": protocol,
            "rel_path": pkg_meta["rel_path"],
            "depth": int(pkg_meta["depth"]),
            "has_move_toml": bool(pkg_meta["has_move_toml"]),
            "status": str(analysis.get("status") or "UNKNOWN"),
            "modules_count": len(analysis.get("modules") or []),
            "functions_count": len(analysis.get("functions") or []),
            "facts_emitted": added_for_pkg,
        })

    category_counts: dict[str, int] = {}
    for fact in all_facts:
        cat = str(fact.get("category") or "unknown")
        category_counts[cat] = category_counts.get(cat, 0) + 1

    overall_status = _gate_status_for_targets(gate_targets, run_live_skry)
    ms_findings_total_out: int | None = ms_findings_total if ms_findings_total_known else None

    knowdit_payload = {
        "schema_version": "pkg66-knowdit-facts-v1",
        "generated_at": generated_at,
        "status": overall_status,
        "move_targets_dir": str(targets_root),
        "packages_scanned": len(packages),
        "protocols_scanned": sorted(protocols_seen),
        "facts_count": len(all_facts),
        "category_counts": category_counts,
        "skry_violations_total": skry_violations_total,
        "movescanner_findings_total": ms_findings_total_out,
        "facts": all_facts,
        "packages": package_summaries,
    }
    skry_gate_payload = {
        "schema_version": "pkg66-skry-movescanner-gate-v1",
        "generated_at": generated_at,
        "status": overall_status,
        "move_targets_dir": str(targets_root),
        "run_live_skry": bool(run_live_skry),
        "max_skry_targets": eff_max_skry,
        "skry_targets_executed": skry_executed,
        "skry_violations_total": skry_violations_total,
        "movescanner_findings_total": ms_findings_total_out,
        "violations": skry_violations_facts,
        "move_scanner_findings": ms_findings_facts,
        "targets": gate_targets,
    }

    _atomic_write_json_tempfile(knowdit_path, knowdit_payload)
    _atomic_write_json_tempfile(skry_gate_path, skry_gate_payload)

    return {
        "ok": overall_status == "OK",
        "status": overall_status,
        "move_targets_dir": str(targets_root),
        "ipc_dir": str(ipc_root),
        "knowdit_facts_path": str(knowdit_path),
        "skry_gate_path": str(skry_gate_path),
        "packages_scanned": len(packages),
        "protocols_scanned": sorted(protocols_seen),
        "facts_count": len(all_facts),
        "skry_targets_executed": skry_executed,
        "skry_violations_total": skry_violations_total,
        "movescanner_findings_total": ms_findings_total_out,
        "category_counts": category_counts,
    }


def _cvlm_wrapper_allowed_roots() -> set[Path]:
    """Canonical roots for the CVLM wrapper executable (S8705).

    The wrapper is executable code, not data: only the repo itself, the
    resolved SHADOW bin dir and explicitly allowed SHADOW roots qualify --
    never the temp dir or other attacker-writable default locations.
    """
    roots = {ROOT_DIR.resolve(), Path(resolve_bin_dir(ROOT_DIR)).resolve()}
    value = os.environ.get("SHADOW_ALLOWED_LOCAL_ROOTS", "").strip()
    if value:
        roots.update(Path(item).expanduser().resolve() for item in value.split(os.pathsep) if item.strip())
    return roots


def _cvlm_probe_allowed_roots() -> set[Path]:
    """Canonical allowed roots for CVLM probe inputs (S8705).

    Same convention as _resolve_cli_output_path: repo, cwd, data root, temp
    dir, SHM IPC/snapshot dirs plus explicit SHADOW_ALLOWED_LOCAL_ROOTS entries.
    """
    roots = {
        ROOT_DIR.resolve(),
        Path.cwd().resolve(),
        Path(DATA_ROOT).resolve(),
        Path(tempfile.gettempdir()).resolve(),
        Path(SHM_IPC).resolve(),
        Path(SHM_SNAPSHOTS).resolve(),
    }
    for key in ("SHADOW_ALLOWED_LOCAL_ROOTS", "SHADOW_DATA_ROOT"):
        value = os.environ.get(key, "").strip()
        if value:
            roots.update(Path(item).expanduser().resolve() for item in value.split(os.pathsep) if item.strip())
    return roots


def _resolve_cvlm_probe_path(raw: str | Path, *, label: str, roots: set[Path]) -> Path:
    """Resolve a CVLM probe input inside allowed SHADOW roots (S8705).

    Option-like values, null bytes and paths that resolve outside the allowed
    roots are rejected before any subprocess or filesystem effect.
    """
    text = str(raw or "").strip()
    if not text or "\x00" in text:
        raise ValueError(f"{label} must be non-empty and free of null bytes")
    if text.startswith("-"):
        raise ValueError(f"{label} must not look like a CLI option: {text[:64]}")
    resolved = Path(text).expanduser().resolve()
    if not any(resolved == root or resolved.is_relative_to(root) for root in roots):
        raise ValueError(f"{label} outside allowed SHADOW roots rejected: {resolved}")
    return resolved


def _probe_cvlm_wrapper(package_dir: Path) -> dict[str, Any]:
    """PKG-165-T3: run the honest CVLM wrapper once and return its real status.

    The wrapper refuses to fabricate formal verdicts when certoraSuiProver or
    CERTORAKEY is unavailable; its parse-only exit code (127) and parsed rule/
    assert counts are carried through unchanged.  Wrapper executable and
    package path are validated against canonical allowed roots before any
    subprocess runs (Sonar pythonsecurity:S8705); a rejected probe reports
    PROBE_INPUT_REJECTED honestly instead of fabricating a verdict.
    """
    candidates = [
        os.environ.get("SHADOW_CVLM_WRAPPER_BIN", ""),
        str(ROOT_DIR / "scripts" / "cvlm_honest_wrapper.py"),
    ]
    wrapper = next((c for c in candidates if c and os.path.isfile(c)), "")
    result: dict[str, Any] = {
        "invoked": False,
        "wrapper": wrapper or None,
        "status": "WRAPPER_UNAVAILABLE",
        "exit_code": None,
        "parsed_rules_count": 0,
        "assert_sites_count": 0,
        "execution_mode": "",
        "prover_backend_installed": False,
    }
    if not wrapper:
        return result
    try:
        wrapper_path = _resolve_cvlm_probe_path(
            wrapper, label="wrapper path", roots=_cvlm_wrapper_allowed_roots()
        )
        if not wrapper_path.is_file():
            raise ValueError("wrapper path is not a regular file: " + str(wrapper_path))
        package_path = _resolve_cvlm_probe_path(
            package_dir, label="package path", roots=_cvlm_probe_allowed_roots()
        )
    except ValueError as exc:
        result["status"] = "PROBE_INPUT_REJECTED"
        result["rejection"] = str(exc)[:200]
        return result
    result["wrapper"] = str(wrapper_path)
    result["invoked"] = True
    try:
        with tempfile.TemporaryDirectory(prefix="shadow_cvlm_probe_") as tmp:
            out = Path(tmp) / "cvlm_status.json"
            proc = subprocess.run(
                [sys.executable, str(wrapper_path), "verify", "--package", str(package_path), "--output-json", str(out)],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=180,
            )
            result["exit_code"] = proc.returncode
            payload: dict[str, Any] = {}
            if out.is_file():
                try:
                    loaded = json.loads(out.read_text(encoding="utf-8", errors="ignore"))
                    if isinstance(loaded, dict):
                        payload = loaded
                except json.JSONDecodeError:
                    payload = {}
            if payload:
                result["status"] = str(payload.get("status") or f"EXIT_{proc.returncode}")
                result["parsed_rules_count"] = int(payload.get("parsed_rules_count") or 0)
                result["assert_sites_count"] = int(payload.get("assert_sites_count") or 0)
                result["execution_mode"] = str(payload.get("execution_mode") or "")
                result["prover_backend_installed"] = bool(payload.get("prover_backend_installed"))
            else:
                result["status"] = f"EXIT_{proc.returncode}"
    except subprocess.TimeoutExpired:
        result["status"] = "ERROR_TimeoutExpired"
        result["exit_code"] = 124
    except OSError as exc:
        result["status"] = f"ERROR_{exc.__class__.__name__}"
        result["exit_code"] = 127
    return result


def build_masked_frameworks_status(package_dir: Path) -> dict[str, Any]:
    """PKG-165-T3: honest masking table for cvlm/ityfuzz/rex/belobog (reward=0.0).

    None of these frameworks fabricates verification output here: cvlm is probed
    live through the honest wrapper (AST/manifest parse only unless a real Certora
    backend exists), ityfuzz cannot consume Sui Move v6/v7 bytecode, ReX stays a
    read-only static package-graph analysis, and Belobog is forbidden by the
    F-27/F-28 zero-belobog policy.  Every entry is masked with reward 0.0 and a
    measured, non-fabricated reason.
    """
    cvlm = _probe_cvlm_wrapper(package_dir)
    return {
        "ts": int(time.time()),
        "policy": "honest_masking_no_fabricated_verdicts",
        "package": str(package_dir),
        "masked": {
            "cvlm": {
                "masked": True,
                "reward": 0.0,
                "reason": (
                    "CERTORA_PROVER_UNAVAILABLE_PARSE_ONLY"
                    if not cvlm.get("prover_backend_installed")
                    else "CERTORA_CLOUD_PROVER_OUT_OF_SCOPE"
                ),
                "probe": cvlm,
            },
            "ityfuzz": {
                "masked": True,
                "reward": 0.0,
                "reason": "UNSUPPORTED_MOVE_V6_V7_BYTECODE",
                "snapshots_active": 0,
            },
            "rex": {
                "masked": True,
                "reward": 0.0,
                "reason": "READ_ONLY_STATIC_PACKAGE_GRAPH_ANALYSIS",
            },
            "belobog": {
                "masked": True,
                "reward": 0.0,
                "reason": "ZERO_BELOBOG_POLICY_F27_F28",
                "runtime_executions": 0,
            },
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="knowdit",
        description="Project SHADOW Knowdit / ReX / ItyFuzz Package Knowledge-Graph Engine",
    )
    parser.add_argument(
        "--package",
        default=None,
        help="Path to Sui Move package directory (defaults to CWD if Move.toml present)",
    )
    parser.add_argument(
        "--protocol",
        default=None,
        help="Explicit protocol label override (defaults to Move.toml package name)",
    )
    parser.add_argument(
        "--output-json",
        default=None,
        help="Optional file path to write extracted knowledge graph atomically",
    )
    parser.add_argument(
        "--no-neo4j",
        action="store_true",
        help="Skip Neo4j / Sophia III side-effect synchronization",
    )
    parser.add_argument(
        "--run-live-gate",
        action="store_true",
        help="Also execute live skry and movescanner checks and include honest counts",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    output_json = _resolve_cli_output_path(args.output_json) if args.output_json else None
    pkg_raw = args.package or os.getcwd()
    pkg_dir = Path(pkg_raw)
    if not pkg_dir.exists():
        err_payload = {"status": "PACKAGE_NOT_FOUND", "package": str(pkg_dir)}
        if output_json:
            _atomic_write_json(output_json, err_payload)
        print(json.dumps(err_payload, indent=2))
        return 2

    analysis = analyze_package(pkg_dir, explicit_protocol=args.protocol)
    snapshot_count, snapshot_path = step_ityfuzz_snapshots(analysis)
    analysis["ityfuzz_status"] = "UNSUPPORTED_MOVE_V6_V7_BYTECODE"
    analysis["ityfuzz_snapshots_active"] = snapshot_count
    analysis["ityfuzz_snapshot_file"] = snapshot_path

    if args.run_live_gate:
        analysis["live_gate"] = run_skry_and_movescanner_gate(pkg_dir.resolve())
        live_gate = analysis["live_gate"]
        skry_status = str((live_gate.get("skry") or {}).get("status") or "UNKNOWN")
        movescanner_info = live_gate.get("movescanner") or {}
        valid_ms_count = _valid_movescanner_findings_count(movescanner_info)
        analysis["live_gate_status"] = "OK" if skry_status == "OK" and valid_ms_count is not None else "DEGRADED"
        if analysis["live_gate_status"] != "OK":
            analysis["status"] = "DEGRADED"

    masked_status = build_masked_frameworks_status(pkg_dir)
    analysis["masked_frameworks"] = masked_status.get("masked", {})
    _ipc_fallback = str(ROOT_DIR / "data" / "shm_ipc")
    if str(SHM_IPC) != _ipc_fallback:
        try:
            _atomic_write_json(Path(SHM_IPC) / "masked_frameworks_status.json", masked_status)
        except OSError as exc:
            logger.warning("Masked-frameworks IPC status write skipped: %s", exc)

    if not args.no_neo4j:
        analysis["neo4j_synced"] = step_neo4j_sync(analysis)
        analysis["sophia_synced"] = step_rex_cycle(analysis)
        update_live_state(analysis, snapshot_count)
    else:
        analysis["neo4j_synced"] = False
        analysis["sophia_synced"] = False

    if output_json:
        _atomic_write_json(output_json, analysis)
    print(json.dumps(analysis, indent=2))
    return 0 if analysis["status"] == "OK" else 2


if __name__ == "__main__":
    raise SystemExit(main())
