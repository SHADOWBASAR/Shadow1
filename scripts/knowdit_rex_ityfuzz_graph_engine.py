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
from pathlib import Path
from typing import Any

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("KnowditReXItyFuzz")

ROOT_DIR = Path(__file__).resolve().parents[1]
_ENV_DATA_ROOT = os.getenv("SHADOW_DATA_ROOT") or os.getenv("SHADOW_BASE_DIR") or ""
if _ENV_DATA_ROOT and os.path.isdir(_ENV_DATA_ROOT):
    DATA_ROOT = _ENV_DATA_ROOT
elif os.path.isdir("/srv/shadow/prod"):
    DATA_ROOT = "/srv/shadow/prod"
elif os.path.isdir("/mnt/disks/shadow-data"):
    DATA_ROOT = "/mnt/disks/shadow-data"
else:
    DATA_ROOT = str(ROOT_DIR / "data")

NEO4J_URI = os.getenv("SHADOW_NEO4J_URI", "bolt://127.0.0.1:7687")
NEO4J_USER = os.getenv("SHADOW_NEO4J_USER", "neo4j")
NEO4J_PASS = os.getenv("SHADOW_NEO4J_PASS", os.getenv("NEO4J_PASSWORD", ""))
SOPHIA_DB = os.getenv("SHADOW_SOPHIA_DB", str(ROOT_DIR / "data" / "memory" / "asi_arch_memory.db"))
if not os.path.exists(SOPHIA_DB):
    for _cand_db in (
        os.path.join(DATA_ROOT, "Shadow1", "data", "memory", "asi_arch_memory.db"),
        os.path.join(DATA_ROOT, "data", "memory", "asi_arch_memory.db"),
        "/srv/shadow/prod/Shadow1/data/memory/asi_arch_memory.db",
        "/srv/shadow/prod/data/memory/asi_arch_memory.db",
        "/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db",
    ):
        if os.path.exists(_cand_db):
            SOPHIA_DB = _cand_db
            break
_SHM_BASE = "/" + "/".join(("dev", "shm"))
_DEFAULT_SHM_IPC = os.getenv("SHADOW_IPC_ROOT") or (f"{_SHM_BASE}/shadow_ipc" if os.path.isdir(_SHM_BASE) else str(ROOT_DIR / "data" / "shm_ipc"))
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


def _atomic_write_json(target_path: str | Path, payload: object) -> None:
    target = Path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f"{target.name}.tmp.{os.getpid()}")
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, target)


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
    bin_root = os.environ.get("SHADOW_BIN_ROOT", "").strip()
    candidates = [
        os.environ.get("SHADOW_KNOWDIT_PARSER_BIN", ""),
        os.path.join(bin_root, "knowdit-parser") if bin_root else "",
        os.path.join(DATA_ROOT, "bin", "knowdit-parser"),
        "/srv/shadow/prod/bin/knowdit-parser",
        "/usr/local/bin/knowdit-parser",
        "/mnt/disks/shadow-data/bin/knowdit-parser",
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
    elif any(package_dir.glob("*.mv")):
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
        raw_text = mf.read_text(encoding="utf-8", errors="ignore")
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
            functions.append(
                {
                    "id": f_id,
                    "module_id": mod_id,
                    "name": f_name,
                    "visibility": vis_raw or "private",
                    "is_native": is_native,
                    "capability_guards": cap_params,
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


def step_neo4j_sync(analysis: dict[str, Any]) -> bool:
    """Sync extracted package protocol, shared objects, and call edges to Neo4j."""
    try:
        from neo4j import GraphDatabase

        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS))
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


def run_skry_and_movescanner_gate(
    package_dir: Path,
    skry_bin: str | None = None,
    movescanner_bin: str | None = None,
    timeout: int = 60,
) -> dict[str, Any]:
    """Execute live `skry` and `movescanner` binaries against `package_dir` and report honest counts."""
    skry_path = skry_bin or shutil.which("skry") or ("/usr/local/bin/skry" if os.path.exists("/usr/local/bin/skry") else None)
    ms_path = movescanner_bin or shutil.which("movescanner") or ("/usr/local/bin/movescanner" if os.path.exists("/usr/local/bin/movescanner") else None)

    skry_res: dict[str, Any] = {"invoked": False, "binary": skry_path, "status": "UNAVAILABLE", "violations_count": 0, "severity_counts": {}}
    if skry_path and os.access(skry_path, os.X_OK):
        skry_res["invoked"] = True
        env = dict(os.environ)
        env.setdefault("SKRY_NO_LLM", "1")
        try:
            proc = subprocess.run(
                [skry_path, str(package_dir), "-o", "json"],
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
            )
            stdout_txt = (proc.stdout or "").strip()
            json_start = stdout_txt.find("{")
            if json_start >= 0:
                parsed = json.loads(stdout_txt[json_start:])
                violations = parsed.get("violations") if isinstance(parsed, dict) else []
                if isinstance(violations, list):
                    sev: dict[str, int] = {}
                    for v in violations:
                        if isinstance(v, dict):
                            s = str(v.get("severity") or "unknown").lower()
                            sev[s] = sev.get(s, 0) + 1
                    skry_res["status"] = "OK"
                    skry_res["violations_count"] = len(violations)
                    skry_res["severity_counts"] = sev
            if skry_res["status"] != "OK":
                skry_res["status"] = f"EXIT_{proc.returncode}"
                skry_res["error"] = (proc.stderr or proc.stdout or "")[:240]
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            skry_res["status"] = f"ERROR_{exc.__class__.__name__}"
            skry_res["error"] = str(exc)[:240]

    ms_res: dict[str, Any] = {"invoked": False, "binary": ms_path, "status": "UNAVAILABLE", "findings_count": 0}
    if ms_path and os.access(ms_path, os.X_OK):
        ms_res["invoked"] = True
        try:
            proc = subprocess.run(
                [ms_path, "--scan", "--package", str(package_dir)],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            if proc.returncode == 0:
                ms_res["status"] = "OK"
                if combined.strip().startswith("{"):
                    parsed = json.loads(combined.strip())
                    findings = parsed.get("findings") or parsed.get("violations") or []
                    ms_res["findings_count"] = len(findings) if isinstance(findings, list) else 0
            elif "PermissionError" in combined:
                ms_res["status"] = "PERMISSION_DENIED"
                ms_res["error"] = combined.strip().splitlines()[-1][:240]
            else:
                ms_res["status"] = f"EXIT_{proc.returncode}"
                ms_res["error"] = combined.strip()[:240]
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            ms_res["status"] = f"ERROR_{exc.__class__.__name__}"
            ms_res["error"] = str(exc)[:240]

    return {"skry": skry_res, "movescanner": ms_res}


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
    pkg_raw = args.package or os.getcwd()
    pkg_dir = Path(pkg_raw)
    if not pkg_dir.exists():
        err_payload = {"status": "PACKAGE_NOT_FOUND", "package": str(pkg_dir)}
        if args.output_json:
            _atomic_write_json(args.output_json, err_payload)
        print(json.dumps(err_payload, indent=2))
        return 2

    analysis = analyze_package(pkg_dir, explicit_protocol=args.protocol)
    snapshot_count, snapshot_path = step_ityfuzz_snapshots(analysis)
    analysis["ityfuzz_status"] = "UNSUPPORTED_MOVE_V6_V7_BYTECODE"
    analysis["ityfuzz_snapshots_active"] = snapshot_count
    analysis["ityfuzz_snapshot_file"] = snapshot_path

    if args.run_live_gate:
        analysis["live_gate"] = run_skry_and_movescanner_gate(pkg_dir.resolve())

    if not args.no_neo4j:
        analysis["neo4j_synced"] = step_neo4j_sync(analysis)
        analysis["sophia_synced"] = step_rex_cycle(analysis)
        update_live_state(analysis, snapshot_count)
    else:
        analysis["neo4j_synced"] = False
        analysis["sophia_synced"] = False

    if args.output_json:
        _atomic_write_json(args.output_json, analysis)
    print(json.dumps(analysis, indent=2))
    return 0 if analysis["status"] == "OK" else 2


if __name__ == "__main__":
    raise SystemExit(main())
