#!/usr/bin/env python3
"""SHADOW v26.0 Continuous Static & Decompile Loop (VM2 / PKG-132).

- Validates Move bytecode magic header (0xA11CEB0B little-endian: b"\\xa1\\x1c\\xeb\\x0b")
  and reads the bytecode version byte (v6 vs v7).
- Batch-decompiles Move v6 .mv modules with `revela --bytecode` into BOTH
  `<target>/revela_decompiled/` and `/srv/shadow/prod/ipc/revela_decompiled/<target>/`.
- Disassembles Move v7 (and any `revela` UNKNOWN_VERSION/failure) .mv modules natively
  by copying the standalone `.mv` to an isolated temp directory (no parent Move.toml)
  so `sui move disassemble` takes the standalone `CompiledModule::deserialize_with_defaults`
  + `Disassembler::from_module` path, writing `/srv/shadow/prod/ipc/disassembled_v7/<target>/<mod>.mv.asm`
  (and mirroring to `<target>/disassembled_v7/`).
- Computes V1->V2 W2_VERSION_SKEW upgrade diffs across bytecode/decompiled outputs.
- Runs `skry` (37 rules, SKRY_NO_LLM=1, -o json) over BOTH target `sources/` AND
  `/srv/shadow/prod/ipc/revela_decompiled/<target>/`, robustly stripping non-JSON
  preambles (e.g. AST dumps), handling non-zero return codes (rc=1 when violations exist),
  and parsing all Skry schemas (`violations`, `findings`, `results`, `issues`, `diagnostics`,
  or top-level JSON list).
- Runs `move-scanner` (detector + all 6 IRs: sb, cm, cfg, du, fs, cg), reading both
  `detector.json` and `detector_graph.json`.
- Persists structured static graph facts into `/srv/shadow/prod/ipc/static_kuzu_facts.jsonl`
  (atomic, append-dedup; `shadow_multi_graph_feedback_daemon.py` is the single writer
  that merges `static_kuzu_facts.jsonl` into `kuzu_l2_w1_w10.arrow`), and enqueues
  HIGH/CRITICAL findings idempotently into `shadow_ipc_bus.sqlite3` (`ipc_validation_queue`)
  with strict SQLite CHECK-constraint compliance.
- Invokes knowdit (`import_to_neo4j.py`) when 127.0.0.1:7687 and either NEO4J_PASSWORD
  or explicit loopback-only NEO4J_AUTH_NONE=1 are available.
"""
from __future__ import annotations

import gc
import hashlib
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

# systemd does not consistently inherit PYTHONPATH.  Bootstrap both installed
# layouts and this checkout before any lazy edge_memory import is attempted.
REPO_ROOT = Path(__file__).resolve().parents[2]
for _bootstrap_path in (
    REPO_ROOT,
    "/opt/shadow/current",
    "/opt/shadow/current/src",
):
    _bootstrap_text = str(_bootstrap_path)
    if _bootstrap_text not in sys.path:
        sys.path.insert(0, _bootstrap_text)

from scripts.ops.monotonic_bus_and_lbug_sync import private_flock  # noqa: E402

STATUS_PATH = Path("/srv/shadow/prod/ipc/static_decompile_status.json")
HEARTBEAT_PATH = Path("/srv/shadow/prod/ipc/static_decompile_heartbeat.json")
GATE_STATUS_PATH = Path("/srv/shadow/prod/ipc/skry_movescanner_gate_status.json")
KNOWDIT_FACTS_PATH = Path("/srv/shadow/prod/ipc/knowdit_facts.json")
SKEW_REPORT_PATH = Path("/srv/shadow/prod/ipc/w2_version_skew_report.json")
STATIC_KUZU_FACTS_PATH = Path("/srv/shadow/prod/ipc/static_kuzu_facts.jsonl")
IPC_REVELA_DIR = Path("/srv/shadow/prod/ipc/revela_decompiled")
IPC_DISASM_V7_DIR = Path("/srv/shadow/prod/ipc/disassembled_v7")
IPC_DISASM_SOURCE_DIR = Path("/srv/shadow/prod/ipc/disassembled_sources")
IPC_DB_PATH = Path("/srv/shadow/prod/ipc/shadow_ipc_bus.sqlite3")
TARGETS_DIR = Path("/srv/shadow/ref/move_targets")
KNOWDIT_SCRIPT = Path("/opt/shadow/current/external_frameworks/knowdit/import_to_neo4j.py")
IR_WORK_DIR = Path("/srv/shadow/prod/ipc/movescanner_irs")

REVELA_BIN = "/usr/local/bin/revela"
SUI_BIN = "/usr/local/bin/sui"
SKRY_BIN = "/usr/local/bin/skry"
MOVESCANNER_BIN = "/usr/local/bin/move-scanner"

MOVE_MAGIC_BYTES = b"\xa1\x1c\xeb\x0b"
IR_TYPES = ["sb", "cm", "cfg", "du", "fs", "cg"]
PUB_FN_RE = re.compile(r"\bpublic\s+(?:entry\s+)?fun\s+([A-Za-z0-9_]+)")
SKRY_LIST_KEYS = ("violations", "findings", "results", "issues", "diagnostics")
# These are the eight [LLM] rules in the deployed 45-rule Skry inventory.
# Live --list-rules metadata extends this set; the fallback also protects
# direct/older wrappers whose listing omits metadata.
SKRY_LLM_RULE_NAMES = frozenset({
    "admin-drain-risk",
    "cross-user-asset-theft",
    "missing-authorization",
    "missing-transfer",
    "sensitive-internal-public-exposure",
    "test-only-missing",
    "unauth-sensitive-setter",
    "user-asset-write-without-ownership",
})
_SKRY_RULE_INVENTORY: dict[str, Any] = {"llm_rules": [], "skip_tests_supported": True}
_STATIC_IO_LOCK = threading.RLock()


def _is_llm_rule_name(name: str, metadata: str = "") -> bool:
    normalized = name.strip().lower()
    details = metadata.strip().lower()
    return (
        normalized in SKRY_LLM_RULE_NAMES
        or "[llm]" in details
        or "paste json response" in details
        or "manual mode" in details
        or "manual-prompt" in normalized
        or "manual_prompt" in normalized
        or bool(re.search(r"(?:^|[-_])(?:llm|gpt|openai|deepseek|anthropic)(?:[-_]|$)", normalized))
    )


def _inventory_flag(value: Any, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() not in {"0", "false", "no", "off", "unsupported"}
    return bool(value)
HIGH_KEYWORDS = (
    "generic-type-mismatch",
    "version_skew",
    "capability",
    "cap-leak",
    "leak",
    "overflow",
    "unchecked",
    "arbitrary",
    "reentrancy",
    "oracle",
    "flash",
    "drain",
    "theft",
    "unauth",
    "access",
    "missing-auth",
    "shared",
    "precision",
    "rounding",
    "div-zero",
    "abort",
    "dos",
    "unused-return",
    "price",
    "stale",
    "hot-potato",
    "borrow",
    "liquidat",
)

ARROW_CORE_COLS = (
    "target",
    "module",
    "protocol",
    "defect_class",
    "w_predicate",
    "pattern_id",
    "category",
    "title",
    "relation_hint",
)


def inspect_mv_header(mv_path: Path) -> tuple[bool, int]:
    """Validate 0xA11CEB0B Move bytecode magic header and return (is_valid, version)."""
    data = mv_path.read_bytes()
    if len(data) < 8 or data[:4] != MOVE_MAGIC_BYTES:
        return False, -1
    return True, int(data[4])


def is_valid_disasm_text(text: str) -> bool:
    """Return True only if stdout is genuine Move bytecode disassembly."""
    s = text.strip()
    if len(s) < 40:
        return False
    bad_markers = (
        "Unable to find module or script",
        "Bad path to .mv file",
        "panicked at ",
        "UNKNOWN_VERSION",
    )
    if any(m in s for m in bad_markers):
        return False
    return ("// Move bytecode" in s) or ("module " in s and "{" in s)


def run_safe(
    cmd: list[str],
    timeout: int = 45,
    env: dict[str, str] | None = None,
    cwd: str | None = None,
) -> dict[str, Any]:
    noninteractive_env = dict(os.environ)
    if env:
        noninteractive_env.update(env)
    noninteractive_env.update({
        "PAGER": "cat",
        "GIT_PAGER": "cat",
        "GIT_TERMINAL_PROMPT": "0",
        "CI": "true",
        "AZURE_CORE_OUTPUT": "json",
    })
    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=noninteractive_env,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
        raw_stderr = p.stderr or ""
        # Redact the complete diagnostic stream, then derive only the display
        # tail.  revela's rev_ok() must still see early error markers.
        stderr = _bounded_skry_error(raw_stderr, limit=len(raw_stderr))
        return {
            "rc": p.returncode,
            "stdout": p.stdout or "",
            "stderr": stderr,
            "out_len": len(p.stdout or ""),
            "err_tail": stderr[-300:],
        }
    except subprocess.TimeoutExpired:
        return {"rc": -1, "stdout": "", "stderr": "TIMEOUT", "out_len": 0, "err_tail": "TIMEOUT"}
    except Exception as e:
        return {"rc": -2, "stdout": "", "stderr": str(e), "out_len": 0, "err_tail": str(e)}


def disassemble_standalone_mv(mv_path: Path, timeout: int = 20) -> dict[str, Any]:
    """Disassemble a standalone .mv file (including Move v7) via isolated temp dir.

    Sui's `crates/sui-move/src/disassemble.rs` calls `base::reroot_path` first; when
    the `.mv` path is inside a Move package directory with a `Move.toml`, it tries to
    look up the module name inside `build/<pkg>/bytecode_modules/` and fails for
    pre-fetched on-chain bytecode. Copying the `.mv` to a clean temp dir without any
    ancestor `Move.toml` forces the standalone `CompiledModule::deserialize_with_defaults`
    + `Disassembler::from_module` branch, which handles both v6 and v7 bytecode.
    """
    valid, ver = inspect_mv_header(mv_path)
    if not valid:
        return {"ok": False, "rc": -4, "stdout": "", "version": ver, "err": "INVALID_MAGIC"}
    tmp_dir = tempfile.mkdtemp(prefix="shadow_dis_")
    try:
        tmp_mv = Path(tmp_dir) / mv_path.name
        shutil.copy2(mv_path, tmp_mv)
        res = run_safe([SUI_BIN, "move", "disassemble", str(tmp_mv)], timeout=timeout, cwd=tmp_dir)
        ok = res["rc"] == 0 and is_valid_disasm_text(res["stdout"])
        return {
            "ok": ok,
            "rc": res["rc"],
            "stdout": res["stdout"] if ok else "",
            "version": ver,
            "err": "" if ok else (res["err_tail"] or res["stdout"][:200]),
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def disassembly_to_move_stub(asm_text: str, fallback_module: str) -> str | None:
    """Convert bytecode disassembly declarations to parseable, semantics-free Move stubs.

    The generated bodies are deliberately ``abort 0``: they carry no inferred
    bytecode behavior, calls, CFG or taint.  Their only purpose is to let Skry
    inspect source-level declarations when Revela cannot decompile Move v7.
    """
    if re.search(r"\bmodule\s+[A-Za-z0-9_]+(?:::[A-Za-z0-9_]+)+\s*\{", asm_text) and re.search(r"\bfun\s+", asm_text):
        return (
            "// SHADOW_BYTECODE_DISASSEMBLY_INTERFACE_ONLY\n"
            "// Existing parseable disassembly; no semantics inferred by this fallback.\n"
            + asm_text
        )
    module_match = re.search(
        r"\bmodule\s+([A-Za-z0-9_]+)(?:::|\.)([A-Za-z0-9_]+)\s*\{",
        asm_text,
    )
    if module_match is None:
        return None
    address, module_name = module_match.group(1), module_match.group(2)
    function_pattern = re.compile(
        r"(?m)^\s*(public\s+)?(entry\s+)?([A-Za-z_][A-Za-z0-9_]*)"
        r"(\s*<[^\n{]+>)?\s*(\([^\n{]*\))\s*(?::\s*([^\n{]+))?\{"
    )
    declarations: list[str] = []
    for match in function_pattern.finditer(asm_text):
        visibility = "public " if match.group(1) else ""
        entry = "entry " if match.group(2) else ""
        name = match.group(3)
        generics = match.group(4) or ""
        args = match.group(5)
        returns = f": {match.group(6).strip()}" if match.group(6) else ""
        declarations.append(
            f"    {visibility}{entry}fun {name}{generics}{args}{returns} {{ abort 0 }}"
        )
    if not declarations:
        declarations.append("    // No function declaration was present in the disassembly.")
    return (
        "// SHADOW_BYTECODE_DISASSEMBLY_INTERFACE_ONLY\n"
        "// abort 0 bodies are placeholders; bytecode semantics/CFG/calls/taint are UNAVAILABLE.\n"
        f"module {address}::{module_name} {{\n" + "\n".join(declarations) + "\n}\n"
    )


def materialize_disassembled_sources(
    tdir: Path,
    *,
    ipc_disasm_root: Path | None = None,
    ipc_source_root: Path | None = None,
) -> dict[str, Any]:
    """Materialize .move interface stubs from local/IPC .mv.asm files idempotently."""
    ipc_asm_dir = (ipc_disasm_root or IPC_DISASM_V7_DIR) / tdir.name
    candidates: dict[str, Path] = {}
    for directory in (tdir / "disassembled_v7", ipc_asm_dir):
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.asm")):
            candidates[path.name] = path
    output_dir = (ipc_source_root or IPC_DISASM_SOURCE_DIR) / tdir.name
    written: list[str] = []
    failures: list[dict[str, str]] = []
    for name, asm_path in candidates.items():
        try:
            generated = disassembly_to_move_stub(
                asm_path.read_text(encoding="utf-8", errors="replace"),
                asm_path.name.removesuffix(".mv.asm").removesuffix(".asm"),
            )
            if generated is None:
                failures.append({"file": name, "error": "NO_MODULE_DECLARATION"})
                continue
            output_dir.mkdir(parents=True, exist_ok=True)
            base = name.removesuffix(".mv.asm").removesuffix(".asm")
            destination = output_dir / f"{base}.move"
            if not destination.is_file() or destination.read_text(encoding="utf-8", errors="replace") != generated:
                temporary = destination.with_suffix(".move.tmp")
                temporary.write_text(generated, encoding="utf-8")
                temporary.replace(destination)
            written.append(str(destination))
        except Exception as exc:
            failures.append({"file": name, "error": f"{type(exc).__name__}:{str(exc)[:160]}"})
    return {
        "status": "OK" if written else ("NO_DISASSEMBLY" if not candidates else "CONVERSION_FAILED"),
        "source_dir": str(output_dir),
        "files": written,
        "count": len(written),
        "failures": failures,
        "provenance": "BYTECODE_DISASSEMBLY_UNINTERPRETED_INTERFACE_STUBS",
    }


def parse_skry_json_output(raw_stdout: str) -> list[dict[str, Any]]:
    """Parse Skry `-o json` stdout, stripping any non-JSON preamble (e.g. AST dump).

    Supports all Skry output schemas:
    - dict with `violations`, `findings`, `results`, `issues`, or `diagnostics` list
    - top-level JSON list of finding dicts
    """
    if not raw_stdout or not raw_stdout.strip():
        return []

    decoder = json.JSONDecoder()
    candidates: list[int] = []

    # 1) Prefer line-start JSON objects/arrays (handles huge AST preambles cleanly)
    for m in re.finditer(r"(?m)^[\{\[]", raw_stdout):
        candidates.append(m.start())

    # 2) Fallback to first '{' and '[' if none matched at line start
    if not candidates:
        for ch in ("{", "["):
            pos = raw_stdout.find(ch)
            if pos >= 0:
                candidates.append(pos)
        candidates.sort()

    for pos in reversed(candidates):
        try:
            obj, _ = decoder.raw_decode(raw_stdout[pos:])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, list):
            return [x for x in obj if isinstance(x, dict)]
        if isinstance(obj, dict):
            for key in SKRY_LIST_KEYS:
                val = obj.get(key)
                if isinstance(val, list):
                    return [x for x in val if isinstance(x, dict)]
            # Valid Skry JSON wrapper with 0 items
            if "total" in obj:
                return []
    return []


def normalize_finding(raw: dict[str, Any], target_name: str, source_dir_label: str = "") -> dict[str, Any]:
    """Normalize a Skry or MoveScanner finding dict into uniform fields."""
    rule = str(
        raw.get("rule")
        or raw.get("detector")
        or raw.get("name")
        or raw.get("id")
        or "static_finding"
    )
    sev = str(raw.get("severity") or raw.get("level") or "INFO").upper()
    fn_raw = str(raw.get("function") or "unknown")
    mod = str(raw.get("module") or "")
    fn = fn_raw
    if not mod and "::" in fn_raw:
        parts = fn_raw.split("::", 1)
        mod, fn = parts[0], parts[1]
    loc = raw.get("location")
    if isinstance(loc, dict):
        loc_file = str(loc.get("file") or "")
        if not mod and loc_file:
            mod = Path(loc_file).stem
        line = loc.get("line")
    else:
        loc_file = str(loc or "")
        line = raw.get("line")
    return {
        "target": target_name,
        "module": mod or "unknown",
        "function": fn or "unknown",
        "rule": rule,
        "severity": sev,
        "file": loc_file,
        "line": line,
        "message": str(raw.get("message") or raw.get("description") or "")[:240],
        "source_dir": source_dir_label,
    }


def decompile_target_mvs(
    tdir: Path,
    max_per_cycle: int = 40,
    ipc_revela_root: Path | None = None,
    ipc_disasm_root: Path | None = None,
) -> dict[str, Any]:
    bc_dir = tdir / "bytecode_modules"
    mv_files = sorted(bc_dir.glob("*.mv")) if bc_dir.exists() else []
    rev_dir = tdir / "revela_decompiled"
    dis_dir = tdir / "disassembled_v7"
    ipc_rev_dir = (ipc_revela_root or IPC_REVELA_DIR) / tdir.name
    ipc_dis_dir = (ipc_disasm_root or IPC_DISASM_V7_DIR) / tdir.name
    for d in (rev_dir, dis_dir, ipc_rev_dir, ipc_dis_dir):
        d.mkdir(parents=True, exist_ok=True)

    revela_ok = 0
    disasm_v7 = 0
    failed = 0
    invalid_magic = 0
    fns_by_mod: dict[str, set[str]] = {}

    for mv in mv_files[:max_per_cycle]:
        valid, ver = inspect_mv_header(mv)
        if not valid:
            invalid_magic += 1
            failed += 1
            continue

        out_rev = rev_dir / f"{mv.stem}.move"
        ipc_rev = ipc_rev_dir / f"{mv.stem}.move"
        out_dis = dis_dir / f"{mv.stem}.mv.asm"
        ipc_dis = ipc_dis_dir / f"{mv.stem}.mv.asm"

        # Fast-path cached valid Revela output
        if out_rev.exists() and out_rev.stat().st_size > 20:
            txt = out_rev.read_text(encoding="utf-8", errors="ignore")
            if txt.strip():
                if not ipc_rev.exists() or ipc_rev.stat().st_size != out_rev.stat().st_size:
                    shutil.copy2(out_rev, ipc_rev)
                revela_ok += 1
                fns_by_mod[mv.stem] = set(PUB_FN_RE.findall(txt))
                continue

        # Fast-path cached valid disassembly output (reject old error messages!)
        if out_dis.exists() and out_dis.stat().st_size > 40:
            txt = out_dis.read_text(encoding="utf-8", errors="ignore")
            if is_valid_disasm_text(txt):
                if not ipc_dis.exists() or ipc_dis.stat().st_size != out_dis.stat().st_size:
                    shutil.copy2(out_dis, ipc_dis)
                disasm_v7 += 1
                fns_by_mod[mv.stem] = set(PUB_FN_RE.findall(txt))
                continue

        # Move v6 -> try Revela first; Move v7+ -> direct standalone disassembly
        if ver <= 6:
            # Revela receives an absolute existing .mv path, also when tdir is relative.
            r = run_safe([REVELA_BIN, "--bytecode", str(mv.resolve())], timeout=15)
            rev_ok = (
                r["rc"] == 0
                and bool(r["stdout"].strip())
                and r["out_len"] > 20
                and "UNKNOWN_VERSION" not in r["stderr"]
                and "panicked at " not in r["stderr"]
            )
            if rev_ok:
                out_rev.write_text(r["stdout"], encoding="utf-8")
                ipc_rev.write_text(r["stdout"], encoding="utf-8")
                revela_ok += 1
                fns_by_mod[mv.stem] = set(PUB_FN_RE.findall(r["stdout"]))
                continue

        # Fallback (or direct path for Move v7): isolated standalone disassembly
        d = disassemble_standalone_mv(mv, timeout=20)
        if d["ok"]:
            out_dis.write_text(d["stdout"], encoding="utf-8")
            ipc_dis.write_text(d["stdout"], encoding="utf-8")
            disasm_v7 += 1
            fns_by_mod[mv.stem] = set(PUB_FN_RE.findall(d["stdout"]))
        else:
            failed += 1

    return {
        "mv_total": len(mv_files),
        "revela_ok": revela_ok,
        "disasm_v7_fallback": disasm_v7,
        "disasm_v7": disasm_v7,
        "invalid_magic": invalid_magic,
        "failed": failed,
        "modules_indexed": len(fns_by_mod),
        "fns_by_mod": {k: sorted(v)[:50] for k, v in fns_by_mod.items()},
    }


def compute_w2_version_skew(tdir: Path, fns_by_mod: dict[str, list[str]]) -> list[dict[str, Any]]:
    """Compute V1->V2 W2_VERSION_SKEW upgrade diffs against backup/build artifacts."""
    skews: list[dict[str, Any]] = []
    bak_src = tdir / "sources.interface_stubs_bak"
    cur_src = tdir / "sources"
    if cur_src.exists() and bak_src.exists():
        for f in sorted(cur_src.rglob("*.move")):
            bf = bak_src / f.name
            if not bf.exists():
                continue
            cur_fns = set(PUB_FN_RE.findall(f.read_text(encoding="utf-8", errors="ignore")))
            bak_fns = set(PUB_FN_RE.findall(bf.read_text(encoding="utf-8", errors="ignore")))
            added = sorted(cur_fns - bak_fns)
            removed = sorted(bak_fns - cur_fns)
            if added or removed:
                skews.append(
                    {
                        "target": tdir.name,
                        "module": f.stem,
                        "function": (removed or added)[0],
                        "rule": "W2_VERSION_SKEW",
                        "severity": "HIGH" if removed else "MEDIUM",
                        "added_functions": added[:10],
                        "removed_functions": removed[:10],
                    }
                )
    bc_dir = tdir / "bytecode_modules"
    build_dir = tdir / "build"
    if bc_dir.exists() and build_dir.exists():
        build_mvs = {p.stem: p for p in build_dir.rglob("bytecode_modules/*.mv")}
        for mv in sorted(bc_dir.glob("*.mv")):
            bmv = build_mvs.get(mv.stem)
            if bmv and bmv.exists():
                h1 = hashlib.sha256(mv.read_bytes()).hexdigest()[:16]
                h2 = hashlib.sha256(bmv.read_bytes()).hexdigest()[:16]
                if h1 != h2:
                    skews.append(
                        {
                            "target": tdir.name,
                            "module": mv.stem,
                            "function": "module_upgrade",
                            "rule": "W2_VERSION_SKEW",
                            "severity": "HIGH",
                            "onchain_sha16": h1,
                            "build_sha16": h2,
                        }
                    )
    return skews


def run_skry_target(
    tdir: Path,
    ipc_revela_root: Path | None = None,
    timeout: int = 60,
    ipc_disasm_root: Path | None = None,
    ipc_disasm_source_root: Path | None = None,
    rule_inventory: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run Skry on sources/Revela and, when needed, bytecode-derived Move stubs."""
    env = dict(os.environ)
    env["SKRY_NO_LLM"] = "1"
    env["SKRY_SKIP_LLM"] = "1"
    # This Skry release still validates the LLM mode even with NO_LLM set.
    # Manual mode keeps the defensive static scan credential-free.
    env["SKRY_LLM_MODE"] = "manual"
    inventory = rule_inventory if rule_inventory is not None else _SKRY_RULE_INVENTORY
    # A successful live listing is authoritative: do not pass stale/unknown
    # names to wrappers containing only the deterministic rule set.  The
    # known eight-name set is a fallback for an unavailable listing only.
    live_listing = rule_inventory is not None or inventory.get("rules_status") == "OK" or bool(inventory.get("rule_names"))
    suppressed_rules = set() if live_listing else set(SKRY_LLM_RULE_NAMES)
    suppressed_rules.update(str(name) for name in (inventory.get("llm_rules") or []) if str(name))
    skip_tests = _inventory_flag(inventory.get("skip_tests_supported"), True)
    scan_dirs: list[tuple[str, Path]] = []

    src_dir = tdir / "sources"
    if src_dir.exists() and any(src_dir.rglob("*.move")):
        scan_dirs.append(("sources", src_dir))

    rev_dir = (ipc_revela_root or IPC_REVELA_DIR) / tdir.name
    if rev_dir.exists() and any(rev_dir.glob("*.move")):
        scan_dirs.append(("revela_decompiled", rev_dir))

    disassembled: dict[str, Any] = {
        "status": "NOT_REQUESTED", "count": 0, "files": [], "failures": []
    }
    if not any(label == "revela_decompiled" for label, _ in scan_dirs):
        disassembled = materialize_disassembled_sources(
            tdir,
            ipc_disasm_root=ipc_disasm_root,
            ipc_source_root=ipc_disasm_source_root,
        )
        if disassembled["count"] > 0:
            scan_dirs.append(("disassembled_source", Path(disassembled["source_dir"])))

    if not scan_dirs:
        return {
            "rc": -3,
            "findings": [],
            "out_len": 0,
            "err_tail": "NO_MOVE_SOURCES",
            "scanned_dirs": [],
            "fallback_status": "NO_MOVE_SOURCES",
            "disassembled_source": disassembled,
        }

    seen: set[tuple[str, str, str, str]] = set()
    findings: list[dict[str, Any]] = []
    last_rc = 0
    total_out = 0
    err_tails: list[str] = []

    for label, sdir in scan_dirs:
        # Omit -da by default to avoid multi-MB AST dumps, while parser still strips any preamble
        command = [SKRY_BIN, str(sdir), "-o", "json"]
        # The deployed wrapper supports --skip-tests.  Older wrappers can
        # explicitly advertise skip_tests_supported=False in their inventory.
        if skip_tests:
            command.append("--skip-tests")
        for rule_name in sorted(suppressed_rules):
            command.extend(["--suppress-rule", rule_name])
        r = run_safe(command, timeout=timeout, env=env)
        last_rc = r["rc"]
        total_out += r["out_len"]
        error_tail = _bounded_skry_error(r.get("err_tail") or r.get("stderr"))
        if error_tail:
            err_tails.append(f"{label}:{error_tail[:120]}")
        # Parse stdout regardless of non-zero return code (Skry returns rc=1 when violations exist!)
        raw_items = parse_skry_json_output(r["stdout"])
        for item in raw_items:
            norm = normalize_finding(item, tdir.name, label)
            if _is_llm_rule_name(norm["rule"]) or norm["rule"] in suppressed_rules:
                continue
            key = (norm["rule"], norm["module"], norm["function"], str(norm.get("line") or ""))
            if key in seen:
                continue
            seen.add(key)
            findings.append(norm)

    return {
        "rc": last_rc,
        "findings": findings,
        "out_len": total_out,
        "err_tail": _bounded_skry_error(" | ".join(err_tails)),
        "scanned_dirs": [lbl for lbl, _ in scan_dirs],
        "fallback_status": (
            "DISASSEMBLED_SOURCE_FALLBACK"
            if any(label == "disassembled_source" for label, _ in scan_dirs)
            else "SOURCE_OR_REVELA"
        ),
        "disassembled_source": disassembled,
        "suppressed_rules": sorted(suppressed_rules),
        "skip_tests": skip_tests,
    }


def _bounded_skry_error(value: Any, limit: int = 300) -> str:
    """Keep diagnostic tails useful without copying credential-like values."""
    text = str(value or "")
    assignment = re.compile(r"(?i)(?<![A-Za-z0-9_])[\"']?(?:password|token|secret|api[_-]?key)[\"']?\s*[=:]\s*")
    cursor = 0
    while True:
        match = assignment.search(text, cursor)
        if match is None:
            break
        start = match.end()
        if start >= len(text):
            break
        quote = text[start] if text[start] in "\"'" else ""
        if quote:
            end = start + 1
            while end < len(text):
                if text[end] == "\\":
                    end += 2
                    continue
                if text[end] == quote:
                    end += 1
                    break
                end += 1
            replacement = quote + "<redacted>" + quote
        else:
            end = start
            while end < len(text) and text[end] not in " \t\r\n,;&":
                end += 1
            replacement = "<redacted>"
        text = text[:start] + replacement + text[end:]
        cursor = start + len(replacement)
    return text[-limit:]


def load_skry_rule_inventory() -> dict[str, Any]:
    """Read the rule inventory without turning a loader failure into 37 rules."""
    result = run_safe([SKRY_BIN, "--list-rules"], timeout=15)
    rc = int(result.get("rc", -2))
    rule_names: list[str] = []
    llm_rules: list[str] = []
    deterministic_rules: list[str] = []
    for line in str(result.get("stdout", "")).splitlines():
        stripped = line.strip()
        is_rule_line = stripped.startswith("-") or re.match(
            r"^[a-z][a-z0-9_-]*\s+\[[A-Z]+\]", stripped
        )
        if not is_rule_line:
            continue
        name_match = re.search(r"([a-z][a-z0-9_-]*)\s+\[[A-Z]+\]", stripped)
        if name_match is None:
            rule_text = stripped.lstrip("-* ")
            rule_text = re.sub(r"^\[(?:LLM|MANUAL|PROMPT)\]\s*", "", rule_text, flags=re.IGNORECASE)
            name_match = re.match(r"[\"']?([a-z][a-z0-9_-]*)\b", rule_text)
        if name_match is None:
            continue
        name = name_match.group(1)
        rule_names.append(name)
        metadata = stripped.lower()
        if _is_llm_rule_name(name, metadata):
            llm_rules.append(name)
        else:
            deterministic_rules.append(name)
    parsed_count = len(rule_names)
    error = _bounded_skry_error(result.get("err_tail") or result.get("stderr"))
    if rc != 0:
        status = "LOAD_FAILED"
        count = 0
    elif parsed_count == 0:
        status = "EMPTY"
        count = 0
    else:
        status = "OK"
        count = parsed_count
    inventory = {
        "rule_count": count,
        "rule_names": rule_names,
        "deterministic_rules": deterministic_rules,
        "deterministic_rule_count": len(deterministic_rules),
        "llm_rules": sorted(set(llm_rules)),
        "llm_rule_count": len(set(llm_rules)),
        "skip_tests_supported": True,
        "rules_status": status,
        "gate_status": "OK" if status == "OK" else ("RULES_EMPTY" if status == "EMPTY" else "RULES_LOAD_FAILED"),
        "list_rules_rc": rc,
        "rules_error": error if status != "OK" else "",
    }
    global _SKRY_RULE_INVENTORY
    _SKRY_RULE_INVENTORY = inventory
    return inventory


def run_movescanner_6ir(tdir: Path) -> dict[str, Any]:
    bc_dir = tdir / "bytecode_modules"
    if not bc_dir.exists() or not any(bc_dir.glob("*.mv")):
        return {"detector_rc": -3, "irs": {}, "findings": [], "graph_nodes": 0, "graph_edges": 0}
    out_dir = IR_WORK_DIR / tdir.name
    out_dir.mkdir(parents=True, exist_ok=True)
    det_out = out_dir / "detector.json"
    det_graph_out = out_dir / "detector_graph.json"
    det = run_safe(
        [MOVESCANNER_BIN, "-p", str(bc_dir), "-o", str(det_out), "--skip-build", "-n", "detector"],
        timeout=45,
    )
    findings: list[dict[str, Any]] = []
    if det_out.exists():
        try:
            raw = json.loads(det_out.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(raw, list):
                findings = [normalize_finding(x, tdir.name, "movescanner") for x in raw if isinstance(x, dict)]
            elif isinstance(raw, dict):
                arr = (
                    raw.get("findings")
                    or raw.get("results")
                    or raw.get("vulnerabilities")
                    or raw.get("violations")
                    or []
                )
                findings = [normalize_finding(x, tdir.name, "movescanner") for x in arr if isinstance(x, dict)]
        except Exception:
            pass

    graph_nodes = 0
    graph_edges = 0
    if det_graph_out.exists():
        try:
            g = json.loads(det_graph_out.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(g, dict):
                graph_nodes = len(g.get("nodes") or [])
                graph_edges = len(g.get("edges") or [])
        except Exception:
            pass

    irs: dict[str, dict[str, Any]] = {}
    for ir in IR_TYPES:
        rr = run_safe(
            [MOVESCANNER_BIN, "-p", str(bc_dir), "--skip-build", "-n", "-i", ir, "printer"],
            timeout=30,
            cwd=str(out_dir),
        )
        ir_dir = out_dir / "printer" / ir
        ir_files = list(ir_dir.glob("*")) if ir_dir.exists() else []
        irs[ir] = {
            "rc": rr["rc"],
            "files": len(ir_files),
            "bytes": sum(f.stat().st_size for f in ir_files if f.is_file()),
        }
    return {
        "detector_rc": det["rc"],
        "findings": findings,
        "irs": irs,
        "graph_nodes": graph_nodes,
        "graph_edges": graph_edges,
    }


def is_enqueueable_finding(item: dict[str, Any]) -> bool:
    rule = str(item.get("rule") or item.get("detector") or item.get("name") or item.get("id") or "")
    sev = str(item.get("severity") or item.get("level") or "").upper()
    if sev in ("HIGH", "CRITICAL"):
        return True
    rl = rule.lower()
    return any(k in rl for k in HIGH_KEYWORDS)


def enqueue_high_findings(
    target_name: str,
    items: list[dict[str, Any]],
    source_tool: str,
    db_path: Path | None = None,
) -> int:
    """Idempotently enqueue HIGH/CRITICAL static findings into ipc_validation_queue.

    Strictly respects every SQLite CHECK constraint on `ipc_validation_queue`:
    - `status = 'PENDING'`
    - `evidence_tier = 'E1'`
    - `patched_control = 'NOT_RUN'`
    - `patched_control_executed = 0`
    - `non_vacuous_verified = 0`
    - `verifier_signoff = 0`
    - `witness_families_mask = 1`
    - `bayes_confidence = 0.5`
    - `net_delta_usd = 0.0`
    """
    target_db = db_path or IPC_DB_PATH
    if not items or not target_db.exists():
        return 0
    now_ms = int(time.time() * 1000)
    inserted = 0
    try:
        con = sqlite3.connect(str(target_db), timeout=10.0)
        for it in items[:50]:
            if not is_enqueueable_finding(it):
                continue
            rule = str(it.get("rule") or it.get("detector") or it.get("name") or it.get("id") or "static_finding")
            mod = str(it.get("module") or "unknown")
            fn = str(it.get("function") or "unknown")
            job_id = f"STATIC-{source_tool}-{target_name}-{mod}-{fn}-{rule}"[:120]
            digest = hashlib.sha256(job_id.encode("utf-8")).hexdigest()[:12]
            cur = con.execute(
                """
                INSERT OR IGNORE INTO ipc_validation_queue (
                    job_id, property_id, target_protocol, target_module, target_function,
                    package_digest, checkpoint, primary_tool, primary_family,
                    witness_families_mask, non_vacuous_verified, status,
                    patched_control_executed, patched_control, evidence_tier,
                    net_delta_usd, bayes_confidence, verifier_signoff,
                    created_at_ms, updated_at_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, 'PENDING', 0, 'NOT_RUN', 'E1', 0.0, 0.5, 0, ?, ?)
                """,
                (
                    job_id,
                    f"PROP_STATIC_{rule.upper().replace('-', '_')[:40]}",
                    target_name,
                    mod,
                    fn,
                    f"0x{digest}",
                    341905794,
                    source_tool,
                    "static",
                    now_ms,
                    now_ms,
                ),
            )
            inserted += cur.rowcount
        con.commit()
        con.close()
    except Exception as e:
        print(f"[static_decompile_loop] enqueue error: {e}", flush=True)
    return inserted


def map_rule_to_w_predicate(rule: str) -> str:
    rl = rule.lower()
    if "version_skew" in rl or "skew" in rl:
        return "W2_VERSION_SKEW"
    if "flash" in rl:
        return "W4_FLASH_LOAN_ARBITRAGE"
    if "oracle" in rl or "price" in rl or "stale" in rl:
        return "W6_ORACLE_MANIPULATION"
    if "cap" in rl or "auth" in rl or "access" in rl or "admin" in rl or "owner" in rl:
        return "W1_CAPABILITY_ACCESS"
    if "overflow" in rl or "precision" in rl or "round" in rl or "div" in rl:
        return "W3_ARITHMETIC_PRECISION"
    if "reentran" in rl:
        return "W5_REENTRANCY_HOT_POTATO"
    if "shared" in rl:
        return "W7_SHARED_OBJECT_CONTENTION"
    return "W8_STATIC_INVARIANT"


def write_static_kuzu_facts(
    target_name: str,
    skry_findings: list[dict[str, Any]],
    ms_res: dict[str, Any],
    skews: list[dict[str, Any]],
    facts_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Persist deduplicated structured static facts to JSONL."""
    out_path = facts_path or STATIC_KUZU_FACTS_PATH
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    new_records: list[dict[str, Any]] = []
    for f in skry_findings:
        rule = str(f.get("rule") or "skry_finding")
        mod = str(f.get("module") or "unknown")
        fn = str(f.get("function") or "unknown")
        sev = str(f.get("severity") or "INFO").upper()
        pid = f"PAT_SKRY_{target_name.upper()}_{mod.upper()}_{rule.upper().replace('-', '_')}"[:120]
        new_records.append(
            {
                "ts": ts,
                "source_tool": "Skry",
                "target": f"{target_name}::{mod}",
                "module": mod,
                "function": fn,
                "protocol": target_name,
                "defect_class": f"SKRY_{rule.upper().replace('-', '_')}",
                "w_predicate": map_rule_to_w_predicate(rule),
                "pattern_id": pid,
                "category": f"STATIC_SKRY_{sev}",
                "title": f"{target_name}::{mod}::{fn} ({rule}/{sev})",
                "relation_hint": f"SKRY_RULE->{rule},SEVERITY->{sev}",
            }
        )
    for sk in skews:
        mod = str(sk.get("module") or "unknown")
        pid = f"PAT_SKEW_{target_name.upper()}_{mod.upper()}"[:120]
        new_records.append(
            {
                "ts": ts,
                "source_tool": "W2VersionSkew",
                "target": f"{target_name}::{mod}",
                "module": mod,
                "function": str(sk.get("function") or "module_upgrade"),
                "protocol": target_name,
                "defect_class": "W2_VERSION_SKEW",
                "w_predicate": "W2_VERSION_SKEW",
                "pattern_id": pid,
                "category": "STATIC_UPGRADE_SKEW",
                "title": f"{target_name}::{mod} (W2_VERSION_SKEW)",
                "relation_hint": "UPGRADES->V2,DIFFS->Bytecode",
            }
        )
    if ms_res.get("graph_edges", 0) > 0:
        pid = f"PAT_MSGRAPH_{target_name.upper()}"[:120]
        new_records.append(
            {
                "ts": ts,
                "source_tool": "MoveScanner",
                "target": f"{target_name}::graph",
                "module": "bytecode_graph",
                "function": "all",
                "protocol": target_name,
                "defect_class": "STATIC_BYTECODE_GRAPH",
                "w_predicate": "W8_STATIC_INVARIANT",
                "pattern_id": pid,
                "category": "STATIC_MOVESCANNER_GRAPH",
                "title": f"{target_name} MoveScanner graph (nodes={ms_res['graph_nodes']}, edges={ms_res['graph_edges']})",
                "relation_hint": f"NODES->{ms_res['graph_nodes']},EDGES->{ms_res['graph_edges']}",
            }
        )

    existing_by_id: dict[str, dict[str, Any]] = {}
    if out_path.exists():
        for line in out_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                pid = str(rec.get("pattern_id") or "")
                if pid:
                    existing_by_id[pid] = rec
            except Exception:
                continue

    for rec in new_records:
        existing_by_id[rec["pattern_id"]] = rec

    tmp = out_path.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for rec in existing_by_id.values():
            fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
    tmp.replace(out_path)
    return list(existing_by_id.values())


def count_skry_edges(static_records: list[dict[str, Any]]) -> int:
    """Count Skry-sourced static graph facts in the persisted JSONL set."""
    return sum(1 for rec in static_records if rec.get("source_tool") == "Skry")


def _is_loopback_bolt_uri(uri: str) -> bool:
    """Allow auth-less Neo4j only on an exact local bolt endpoint."""
    try:
        parsed = urlsplit(uri)
        # Accessing port also rejects malformed endpoint ports.
        _ = parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme.lower() == "bolt"
        and (parsed.hostname or "").lower() in {"127.0.0.1", "localhost"}
        and parsed.username is None
        and parsed.password is None
    )


def maybe_run_knowdit_neo4j(tdir: Path) -> str:
    neo_uri = os.environ.get("NEO4J_URI", "bolt://127.0.0.1:7687")
    auth_none = os.environ.get("NEO4J_AUTH_NONE") == "1"
    if auth_none and not _is_loopback_bolt_uri(neo_uri):
        return "REJECTED_NEO4J_AUTH_NONE_NON_LOOPBACK"
    knowdit_script = KNOWDIT_SCRIPT
    if not knowdit_script.exists():
        fallback_script = REPO_ROOT / "external_frameworks" / "knowdit" / "import_to_neo4j.py"
        if fallback_script.is_file():
            knowdit_script = fallback_script
        else:
            return "MISSING_SCRIPT"
    neo_user = os.environ.get("NEO4J_USER", "neo4j")
    neo_pass = os.environ.get("NEO4J_PASSWORD", "")
    if not auth_none and not neo_pass:
        return "SKIPPED_NO_NEO4J_PASSWORD"
    try:
        with socket.create_connection(("127.0.0.1", 7687), timeout=2.0):
            pass
    except Exception:
        return "SKIPPED_PORT_7687_UNREACHABLE"
    env = dict(os.environ)
    env["NEO4J_URI"] = neo_uri
    env["NEO4J_USER"] = neo_user
    cmd = [
        sys.executable,
        str(knowdit_script),
        "--project-name",
        tdir.name,
        "--neo4j-uri",
        neo_uri,
        "--neo4j-user",
        neo_user,
    ]
    if auth_none:
        env["NEO4J_AUTH_NONE"] = "1"
        for key in ("NEO4J_PASSWORD", "NEO4J_PASS", "SHADOW_NEO4J_PASSWORD", "SHADOW_NEO4J_PASS"):
            env.pop(key, None)
    else:
        env["NEO4J_PASSWORD"] = neo_pass
        cmd.extend(["--neo4j-pass", neo_pass])
    cmd.extend([
        "--output-dir",
        str(IR_WORK_DIR / tdir.name),
        str(tdir),
    ])
    r = run_safe(
        cmd,
        timeout=45,
        env=env,
        cwd=str(knowdit_script.parent),
    )
    return "OK" if r["rc"] == 0 else f"RC_{r['rc']}"


def run_tree_sitter_ingest_cycle(tdir: Path) -> dict[str, Any]:
    """Ingest every available source representation for this target into Ladybug."""
    source_roots = [
        ("sources", tdir / "sources"),
        ("revela_decompiled", IPC_REVELA_DIR / tdir.name),
        ("disassembled_source", IPC_DISASM_SOURCE_DIR / tdir.name),
    ]
    database = Path(
        os.environ.get("SHADOW_LADYBUG_CPG_DB_PATH")
        or os.environ.get("SHADOW_LADYBUG_DB_PATH")
        or "/srv/shadow/prod/data/memory/ladybug_cpg_v27.lbug"
    )
    results: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    max_files = max(1, int(os.environ.get("SHADOW_TREE_SITTER_INGEST_MAX_FILES", "40")))
    from edge_memory.tree_sitter_move_ingest import ingest_move_sources

    # Lock only each short write batch. Decompilation, parsing and sleep intervals
    # never retain an RW Ladybug handle or the process lock.
    for label, root in source_roots:
        if not root.is_dir() or not any(root.rglob("*.move")):
            continue
        try:
            # ingest_move_sources owns the canonical short write-batch lock.
            # No RW handle or advisory lock is held across decompile/sleep work.
            result = ingest_move_sources(
                root,
                database,
                ipc_root=STATUS_PATH.parent,
                target=tdir.name,
                max_files=max_files,
                source_tool="TreeSitterMove",
            )
            result["source_label"] = label
            results.append(result)
            gc.collect()
        except Exception as exc:
            errors.append({
                "source_label": label,
                "error": f"{type(exc).__name__}:{' '.join(str(exc).split())[:240]}",
            })
    if not results and not errors:
        return {"status": "SKIPPED_NO_MOVE_SOURCES", "results": [], "errors": []}
    return {
        "status": "ERROR" if errors else "OK",
        "results": results,
        "errors": errors,
        "db_path": str(database),
        "syntax_only_no_fabricated_semantics": True,
    }


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    temporary.replace(path)


def emit_json_event(
    event: str,
    status: str,
    *,
    heartbeat_path: Path | None = None,
    **fields: Any,
) -> dict[str, Any]:
    """Write one clean heartbeat JSON object and emit one JSONL cycle event."""
    payload = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "node": "vm2-azure_heavy_verifier",
        "pid": os.getpid(),
        "event": str(event),
        "status": str(status),
        **fields,
    }
    _atomic_write_json(heartbeat_path or HEARTBEAT_PATH, payload)
    print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
    return payload


def _static_worker_count() -> int:
    """Return a small, valid worker bound for static target processing."""
    try:
        configured = int(os.environ.get("SHADOW_STATIC_WORKERS", "4"))
    except (TypeError, ValueError):
        configured = 4
    return max(1, min(32, configured))


def process_target(tdir: Path) -> dict[str, Any]:
    """Run all static tools for one target; only Ladybug is file-locked."""
    dec = decompile_target_mvs(tdir, max_per_cycle=40)
    skews = compute_w2_version_skew(tdir, dec.pop("fns_by_mod", {}))
    skry_res = run_skry_target(tdir)
    tree_sitter_res = run_tree_sitter_ingest_cycle(tdir)
    ms_res = run_movescanner_6ir(tdir)
    with _STATIC_IO_LOCK:
        enq_skry = enqueue_high_findings(tdir.name, skry_res.get("findings", []), "Skry")
        enq_ms = enqueue_high_findings(tdir.name, ms_res.get("findings", []), "MoveScanner")
        enq_skew = enqueue_high_findings(tdir.name, skews, "W2VersionSkew")
        static_facts = write_static_kuzu_facts(tdir.name, skry_res.get("findings", []), ms_res, skews)
    enq_total = enq_skry + enq_ms + enq_skew
    skry_edges_count = count_skry_edges(static_facts)
    knowdit_st = maybe_run_knowdit_neo4j(tdir)
    inventory = _SKRY_RULE_INVENTORY
    return {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "node": "vm2-azure_heavy_verifier",
        "version": "v26.0",
        "cycle": 0,
        "target": tdir.name,
        "decompile": dec,
        "revela_ok": dec["revela_ok"],
        "disasm_v7": dec["disasm_v7"],
        "tree_sitter_ingest": tree_sitter_res,
        "w2_version_skew_count": len(skews),
        "skry_findings": len(skry_res.get("findings", [])),
        "skry": {
            "rc": skry_res["rc"],
            "rule_count": inventory.get("rule_count", 0),
            "rules_status": inventory.get("rules_status", "UNKNOWN"),
            "list_rules_rc": inventory.get("list_rules_rc", -2),
            "rules_error": inventory.get("rules_error", ""),
            "findings_count": len(skry_res.get("findings", [])),
            "enqueued_high": enq_skry,
            "scanned_dirs": skry_res.get("scanned_dirs", []),
            "err_tail": _bounded_skry_error(skry_res.get("err_tail")),
            "suppressed_rules": skry_res.get("suppressed_rules", []),
        },
        "move_scanner": {
            "detector_rc": ms_res["detector_rc"],
            "findings_count": len(ms_res.get("findings", [])),
            "enqueued_high": enq_ms,
            "graph_nodes": ms_res.get("graph_nodes", 0),
            "graph_edges": ms_res.get("graph_edges", 0),
            "irs": ms_res["irs"],
        },
        "enqueued_skew": enq_skew,
        "enqueued_total": enq_total,
        "static_kuzu_facts_count": len(static_facts),
        "skry_edges_count": skry_edges_count,
        "arrow_writer": "delegated_to_shadow_multi_graph_feedback_daemon",
        "knowdit_neo4j": knowdit_st,
        "_skews": skews,
    }


def run_parallel_targets(targets: list[Path], max_workers: int | None = None) -> list[dict[str, Any]]:
    """Process targets concurrently with bounded workers and stable result order."""
    ordered_targets = list(targets)
    if not ordered_targets:
        return []
    workers = _static_worker_count() if max_workers is None else max(1, min(32, int(max_workers)))
    results: list[dict[str, Any] | None] = [None] * len(ordered_targets)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(process_target, tdir): index for index, tdir in enumerate(ordered_targets)}
        for future in as_completed(futures):
            results[futures[future]] = future.result()
    return [result for result in results if result is not None]


def _main_impl() -> None:
    once = "--once" in sys.argv
    targets = sorted([d for d in TARGETS_DIR.iterdir() if d.is_dir()]) if TARGETS_DIR.exists() else []
    idx = 0
    total_skews: list[dict[str, Any]] = []
    skry_inventory = load_skry_rule_inventory()
    global _SKRY_RULE_INVENTORY
    _SKRY_RULE_INVENTORY = skry_inventory
    skry_rule_count = skry_inventory["rule_count"]
    emit_json_event("heartbeat", "STARTING", cycle=0, targets=len(targets))

    while True:
        if not targets:
            emit_json_event("heartbeat", "WAITING_FOR_TARGETS", cycle=idx)
            if once:
                break
            time.sleep(30)
            continue

        # Revela/disassembly, Skry and MoveScanner run concurrently across
        # targets.  Only the short Ladybug portion takes the writer lock.
        batch = run_parallel_targets(targets)
        for offset, res in enumerate(batch):
            idx += 1
            tdir = targets[offset]
            skews = res.pop("_skews", [])
            total_skews = (skews + total_skews)[:200]
            res["cycle"] = idx
            dec = res["decompile"]
            tree_sitter_res = res["tree_sitter_ingest"]
            ms_res = res["move_scanner"]
            tmp = STATUS_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps(res, indent=2), encoding="utf-8")
            tmp.replace(STATUS_PATH)

            tmp_s = SKEW_REPORT_PATH.with_suffix(".tmp")
            tmp_s.write_text(
                json.dumps({"ts": res["ts"], "count": len(total_skews), "skews": total_skews}, indent=2),
                encoding="utf-8",
            )
            tmp_s.replace(SKEW_REPORT_PATH)

            tmp_g = GATE_STATUS_PATH.with_suffix(".tmp")
            tmp_g.write_text(
                json.dumps(
                    {
                        "ts": res["ts"],
                        "last_target": tdir.name,
                        "skry_rule_count": skry_rule_count,
                        "skry_rules_status": skry_inventory["rules_status"],
                        "skry_list_rules_rc": skry_inventory["list_rules_rc"],
                        "skry_rules_error": skry_inventory["rules_error"],
                        "skry_status": skry_inventory["gate_status"],
                        "skry_findings": res["skry_findings"],
                        "skry_edges_count": res["skry_edges_count"],
                        "skry_err_tail": res["skry"]["err_tail"],
                        "movescanner_findings": res["move_scanner"]["findings_count"],
                        "movescanner_irs_ok": sum(1 for v in ms_res["irs"].values() if v.get("rc") == 0),
                        "enqueued_total": res["enqueued_total"],
                        "revela_ok": dec["revela_ok"],
                        "disasm_v7": dec["disasm_v7"],
                        "tree_sitter_status": tree_sitter_res["status"],
                        "knowdit_neo4j": res["knowdit_neo4j"],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            tmp_g.replace(GATE_STATUS_PATH)

            emit_json_event(
                "cycle",
                "OK" if tree_sitter_res["status"] != "ERROR" else "DEGRADED",
                cycle=idx,
                target=tdir.name,
                rev=dec["revela_ok"],
                dis=dec["disasm_v7"],
                tree_sitter=tree_sitter_res["status"],
                skry_f=res["skry_findings"],
                skry_edges=res["skry_edges_count"],
                skry_rules=skry_rule_count,
                skry_rules_status=skry_inventory["rules_status"],
                skry_list_rc=skry_inventory["list_rules_rc"],
                skry_err=skry_inventory["rules_error"] or res["skry"]["err_tail"],
                ms_f=res["move_scanner"]["findings_count"],
                enq=res["enqueued_total"],
                knowdit=res["knowdit_neo4j"],
            )

        if once:
            break
        time.sleep(20)

def main() -> None:
    try:
        _main_impl()
    except Exception as exc:
        emit_json_event(
            "cycle",
            "ERROR",
            error_type=type(exc).__name__,
            error=_bounded_skry_error(" ".join(str(exc).split())[:300]),
        )
        raise


if __name__ == "__main__":
    main()
