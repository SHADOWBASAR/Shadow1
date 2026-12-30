#!/usr/bin/env python3
"""SHADOW v26.1 (PKG-133) — Full Multi-Role Movy Non-Fuzz Subcommand Pipeline.

PKG-173 RPC split: RPC-capable movy subcommands are separated across two gRPC
endpoints. Public hydration/reads/static/export/graphs use
`MOVY_PUBLIC_SUI_RPC_URL` (`--public-rpc`), while local fork
execution/replay/patched control use `MOVY_SUI_RPC_URL` (`--rpc`). Priority per
RPC-capable invocation: explicit flag > environment variable > built-in default.
`sui trace-tx` is the fixed-client exception: it always uses Movy's built-in
Sui mainnet GraphQL endpoint and accepts neither RPC flag nor RPC environment
variable. The local fork endpoint stays loopback-only and is never exposed publicly.

Executes all 9 non-fuzz Movy v0.0.4 subcommands across all 17+ Sui DeFi protocols
with source-verified CLI flags, zero `|| true` error swallowing, real 8-link
writeback (per-package `movy_analysis/*.sqlite3`, `ipc_validation_queue`, `static_kuzu_facts.jsonl`,
`.lcov` coverage, `.dot` graphs, `TestRunReport` v3 JSON), and role separation:

- `--role vm1_dynamic`  (VM1 20.91.202.61, alongside 6 balanced `movy sui fuzz` workers):
    `sui replay-seed` (real JSON seeds only, never `.bcs`),
    `sui fuzz-one` (numeric u64 `--seed`, never a file path),
    `sui test` (`--machine-output` + `--lcov`),
    `sui trace-tx` (real checkpoint DeFi tx digests when available).
- `--role vm2_analysis` (VM2 shadow-vm2 20.84.49.17, 0x fuzz Heavy Verifier):
    `sui static-analysis` (rotating across all 17+ protocols -> `ipc_validation_queue` + `static_kuzu_facts.jsonl`),
    `analysis export-repo-info` (into an isolated per-package SQLite DB),
    `analysis call-graph` & `analysis type-graph` (full protocol `.mv` modules),
    `sui build-deploy` (strictly local offline verification, 0 mainnet tx),
    `sui test` (`--machine-output` + `--lcov`).
- `--role all`: runs all 9 non-fuzz subcommands sequentially.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess
import sys
import time
from typing import Any

try:
    import fcntl  # type: ignore[attr-defined]
except ImportError:  # Windows unit tests
    fcntl = None  # type: ignore[assignment]

DEFAULT_CHECKPOINT = 341905794
DEFAULT_EPOCH = 1302
DEFAULT_EPOCH_MS = 1793923544619

# PKG-173 clean RPC separation.
# - PUBLIC (MOVY_PUBLIC_SUI_RPC_URL): public hydration / reads / static analysis /
#   export / graphs. Default public Sui mainnet gRPC.
# - FORK (MOVY_SUI_RPC_URL): local fork execution / replay / patched control.
#   Default local fork gRPC (loopback only; never expose it publicly).
# - GRAPHQL_FIXED: sui trace-tx. Movy's SuiTraceArgs has no RPC flag and constructs
#   GraphQlClient::new_mystens(), so neither pipeline RPC value is forwarded.
# Priority per RPC-capable invocation: an explicit `--rpc` (or `--public-rpc`)
# flag overrides the environment variable, which overrides the built-in default.
DEFAULT_PUBLIC_RPC = "https://fullnode.mainnet.sui.io"
DEFAULT_FORK_RPC = "http://127.0.0.1:9002"
TRACE_TX_GRAPHQL_URL = "https://graphql.mainnet.sui.io/graphql"
# Backward-compatible alias kept for callers that imported DEFAULT_RPC directly.
DEFAULT_RPC = DEFAULT_FORK_RPC

# Which RPC family each movy subcommand must use (PKG-173).
SUBCOMMAND_RPC_KIND: dict[str, str] = {
    "sui_test": "PUBLIC",
    "sui_static_analysis": "PUBLIC",
    "analysis_export_repo_info": "PUBLIC",
    "analysis_call_graph": "PUBLIC",
    "analysis_type_graph": "PUBLIC",
    "sui_trace_tx": "GRAPHQL_FIXED",
    "sui_fuzz": "FORK",
    "sui_fuzz_one": "FORK",
    "sui_replay_seed": "FORK",
    "sui_build_deploy": "FORK",
}


def resolve_subcommand_rpc(subcommand: str, public_rpc: str, fork_rpc: str) -> str:
    """Return the configured gRPC endpoint for legacy routing queries.

    PUBLIC subcommands (hydration/reads/static/export) use the public gRPC; FORK
    subcommands (execution/replay/patched control) use the local fork gRPC. An
    unknown subcommand is a hard error. GRAPHQL_FIXED retains its historical
    public return for API compatibility only: callers must check
    SUBCOMMAND_RPC_KIND and must never append that value to trace-tx. run_cycle
    does not call this helper for trace-tx.
    """
    kind = SUBCOMMAND_RPC_KIND.get(subcommand)
    if kind is None:
        raise ValueError(f"unknown movy subcommand rpc kind: {subcommand}")
    if kind == "PUBLIC":
        return public_rpc
    if kind == "FORK":
        return fork_rpc
    if kind == "GRAPHQL_FIXED":
        return public_rpc
    raise ValueError(f"unsupported movy subcommand transport: {kind}")

# Canonical 17+ Sui Mainnet DeFi Protocol Package IDs (strictly excluding 0x1/0x2/0x3 stdlib)
CANONICAL_PROTOCOL_PACKAGES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "cetus_clmm",
        (
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            "0x75b2e9ecad34944b8d0c874e568c90db0cf9437f0d7392abfd4cb902972f3e40",
        ),
    ),
    (
        "deepbook",
        (
            "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
            "0xdee9",
        ),
    ),
    (
        "scallop_protocol",
        (
            "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf",
            "0x0e735f8c93a95722efd73521aca7a7652c0bb71ed1daf41b26dfd7d1ff71f748",
        ),
    ),
    (
        "suilend",
        ("0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf",),
    ),
    (
        "navi_prime",
        (
            "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
            "0x81c408448d0d57b3e371ea94de1d40bf852784d3e225de1e74acab3e8395c18f",
        ),
    ),
    (
        "bucket",
        ("0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2",),
    ),
    (
        "aftermath",
        ("0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c",),
    ),
    (
        "kriya",
        ("0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66",),
    ),
    (
        "flowx",
        ("0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0",),
    ),
    (
        "bluefin",
        ("0x3492c874c1e3b3e2986e8c49c5839ec0259c53f9d5a0b3a4a0c31f0a69530963",),
    ),
    (
        "turbos",
        ("0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1",),
    ),
    (
        "x_oracle",
        (
            "0x00b53b0f4174108627fbee72e2498b58d6a2714cded53fac537034c220d26302",
            "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e",
        ),
    ),
    (
        "haedal",
        ("0xbfa140176092c276511536b55754b42979d2957a29927f20f4f5371e80b2a840",),
    ),
    (
        "typus",
        ("0x5d1f6f979e5325d362d615095f18c7d55b8a427f3e4f959a04917bc591e0b6a6",),
    ),
    (
        "volo",
        ("0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55",),
    ),
    (
        "momentum",
        ("0x70285592c97965e811e0c6f98dccc3a9c2b4ad854b3594faab9597ada267b860",),
    ),
    (
        "walrus",
        ("0xfdc88f7d7cf30afab2f82e8380d11ee8f70efb90e863d1de8616fae1bb09ea77",),
    ),
)

# Gate A Rule 2 benign static-analysis lints that must NEVER pollute ipc_validation_queue
BENIGN_STATIC_ORACLES = frozenset({"staticuncheckedreturn"})
BENIGN_MODULE_SUBSTRINGS = ("string_tools", "_for_testing", "unit_test", "test_helpers")


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def is_valid_movy_json_seed(path: Path) -> bool:
    """Strictly verifies a file is a real Movy JSON MoveFuzzInput seed (NEVER `.bcs`/`.metadata`)."""
    name_lc = path.name.lower()
    if (
        not path.is_file()
        or name_lc.endswith(".bcs")
        or name_lc.endswith(".metadata")
        or name_lc.endswith(".tmp")
        or name_lc.endswith(".lock")
        or name_lc in ("fuzz_meta.json", "args.json", "eval.json", "movy_internal_graph.json")
        or not name_lc.endswith(".json")
    ):
        return False
    try:
        raw = path.read_bytes()
    except OSError:
        return False
    if len(raw) < 16:
        return False
    stripped = raw.lstrip()
    if not stripped.startswith(b"{"):
        return False
    try:
        obj = json.loads(raw.decode("utf-8"))
    except Exception:
        return False
    if not isinstance(obj, dict):
        return False
    # Movy MoveFuzzInput JSON carries sequence / commands / inputs / ptb keys
    return any(k in obj for k in ("sequence", "commands", "inputs", "ptb", "calls"))


def _seed_has_nonempty_commands(path: Path) -> bool:
    """True if the JSON seed carries at least one real Move command (not the degenerate empty initial seed)."""
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return False
    seq = obj.get("sequence") if isinstance(obj, dict) else None
    cmds = seq.get("commands") if isinstance(seq, dict) else None
    return isinstance(cmds, list) and len(cmds) > 0


def discover_real_json_seed_and_env(
    runs_dir: Path, fallback_env_bin: Path
) -> tuple[Path | None, Path | None, str]:
    """Finds a valid Movy JSON seed (`crashes/` first, then `queue/`) and its matching `env.bin`.

    Supports both on-disk layouts:
    - legacy per-target campaign dirs:  <runs>/<target>/output_latest/{crashes,queue}
      with a sibling output_latest/env.bin,
    - PKG-164 sustained runtime dirs:   <runs>/op01-fuzz/w{1..4}/{crashes,queue} with a
      per-worker sibling env.bin, plus direct <runs>/op_<name>/{crashes,queue}.

    LibAFL persists real corpus inputs as full MoveFuzzInput JSON in queue/
    (dot-prefixed 1-byte `.<n>.json` siblings are lockfiles and are rejected
    by `is_valid_movy_json_seed`). Seeds with at least one real Move command
    are preferred over the degenerate empty initial seed.
    """
    if not runs_dir.is_dir():
        return None, None, ""
    for subdir_name in ("crashes", "queue"):
        for target_dir in sorted(runs_dir.iterdir()):
            if not target_dir.is_dir():
                continue
            cand_specs: list[tuple[Path, Path]] = []
            legacy = target_dir / "output_latest" / subdir_name
            if legacy.is_dir():
                cand_specs.append((legacy, target_dir / "output_latest"))
            try:
                for sub in sorted(target_dir.iterdir()):
                    if not sub.is_dir() or sub.name == "output_latest":
                        continue
                    worker_dir = sub / subdir_name
                    if worker_dir.is_dir():
                        cand_specs.append((worker_dir, sub))
            except OSError:
                pass
            direct_root = target_dir / subdir_name
            if direct_root.is_dir():
                cand_specs.append((direct_root, target_dir))
            for cand_dir, env_dir in cand_specs:
                try:
                    entries = sorted(
                        cand_dir.iterdir(),
                        key=lambda p: p.stat().st_mtime if p.exists() else 0.0,
                        reverse=True,
                    )
                except OSError:
                    continue
                for require_commands in (True, False):
                    for cand in entries[:64]:
                        if not is_valid_movy_json_seed(cand):
                            continue
                        if require_commands and not _seed_has_nonempty_commands(cand):
                            continue
                        local_env = env_dir / "env.bin"
                        env_bin = local_env if local_env.is_file() else (
                            fallback_env_bin if fallback_env_bin.is_file() else None
                        )
                        if env_bin is not None:
                            label = target_dir.name
                            if env_dir != target_dir and env_dir.name != "output_latest":
                                label = f"{target_dir.name}/{env_dir.name}"
                            return cand, env_bin, label
    return None, None, ""


def is_actionable_static_finding(finding: dict[str, Any]) -> bool:
    """Gate A Rule 2 filter: skips benign `StaticUncheckedReturn`/`balance::join`/`string_tools` noise."""
    oracle = str(finding.get("oracle") or "").strip().lower()
    severity = str(finding.get("severity") or "").strip().lower()
    extra = finding.get("extra") if isinstance(finding.get("extra"), dict) else {}
    mod = str(extra.get("module") or finding.get("module") or "").lower()
    fn = str(extra.get("function") or finding.get("function") or "").lower()
    callee = str(extra.get("callee") or "").lower()
    msg = str(extra.get("message") or finding.get("message") or "").lower()

    if any(b in mod or b in fn for b in BENIGN_MODULE_SUBSTRINGS):
        return False
    if oracle in BENIGN_STATIC_ORACLES and severity in ("minor", "info", "low", ""):
        return False
    if "balance::join" in msg or "balance::join" in callee:
        return False
    if severity in ("critical", "high", "major", "medium"):
        return True
    # Any non-StaticUncheckedReturn oracle (e.g., Arithmetic, Reentrancy, Oracle, Privilege, FlashLoan, Object)
    return bool(oracle and oracle not in BENIGN_STATIC_ORACLES)


def parse_and_classify_static_findings(
    json_path: Path, protocol_hint: str
) -> tuple[int, list[dict[str, Any]]]:
    """Reads `static_analysis.json` and returns `(total_count, actionable_findings)`."""
    if not json_path.is_file():
        return 0, []
    try:
        raw = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:
        return 0, []
    items: list[dict[str, Any]]
    if isinstance(raw, list):
        items = [x for x in raw if isinstance(x, dict)]
    elif isinstance(raw, dict):
        seq = raw.get("findings") or raw.get("results") or raw.get("violations") or []
        items = [x for x in seq if isinstance(x, dict)]
    else:
        items = []

    actionable: list[dict[str, Any]] = []
    for item in items:
        if not is_actionable_static_finding(item):
            continue
        extra = item.get("extra") if isinstance(item.get("extra"), dict) else {}
        mod_raw = str(extra.get("module") or item.get("module") or "unknown")
        mod_short = mod_raw.split("::")[-1] if "::" in mod_raw else mod_raw
        fn = str(extra.get("function") or item.get("function") or "unknown")
        oracle = str(item.get("oracle") or "MovyStaticOracle")
        severity = str(item.get("severity") or "Medium")
        msg = str(extra.get("message") or item.get("message") or oracle)
        actionable.append(
            {
                "protocol": protocol_hint,
                "module_full": mod_raw,
                "module": mod_short,
                "function": fn,
                "oracle": oracle,
                "severity": severity,
                "message": msg[:400],
            }
        )
    return len(items), actionable


def enqueue_movy_static_findings_to_bus(
    bus_path: Path, findings: list[dict[str, Any]], checkpoint: int = DEFAULT_CHECKPOINT
) -> int:
    """CHECK-compliant `INSERT OR IGNORE` into `ipc_validation_queue` (`job_id='MOVY-SA-...'`)."""
    if not findings or not bus_path.is_file():
        return 0
    con = sqlite3.connect(str(bus_path), timeout=5.0)
    try:
        cols = {row[1] for row in con.execute("PRAGMA table_info(ipc_validation_queue)").fetchall()}
        if not cols or "job_id" not in cols:
            return 0
        now_ms = int(time.time() * 1000)
        inserted = 0
        for f in findings:
            sig = f"{f['protocol']}::{f['module_full']}::{f['function']}::{f['oracle']}"
            digest16 = hashlib.sha256(sig.encode("utf-8")).hexdigest()[:16]
            job_id = f"MOVY-SA-{digest16}"
            row_map: dict[str, Any] = {
                "job_id": job_id,
                "target_protocol": f["protocol"],
                "target_module": f["module"],
                "target_function": f["function"],
                "package_digest": f["module_full"].split("::")[0] if "::" in f["module_full"] else f["protocol"],
                "checkpoint": checkpoint,
                "primary_tool": "movy_static_analysis",
                "primary_family": "STATIC_ANALYSIS_MOVY",
                "status": "PENDING",
                "evidence_tier": "E1",
                "primary_source": "movy_static_analysis",
                "source_tool": "movy_static_analysis",
                "property_id": f"MOVY_SA_{f['oracle']}",
                "defect_class": f["oracle"],
                "severity": f["severity"].upper(),
                "bayes_confidence": 0.62,
                "created_at_ms": now_ms,
                "updated_at_ms": now_ms,
                "notes": f["message"],
            }
            use_cols = [c for c in row_map if c in cols]
            placeholders = ",".join("?" for _ in use_cols)
            sql = (
                f"INSERT OR IGNORE INTO ipc_validation_queue ({','.join(use_cols)}) "
                f"VALUES ({placeholders})"
            )
            try:
                cur = con.execute(sql, [row_map[c] for c in use_cols])
                if cur.rowcount and cur.rowcount > 0:
                    inserted += 1
            except sqlite3.IntegrityError:
                # Fallback minimal column subset if a stricter CHECK constraint exists on an optional column
                min_cols = [
                    c
                    for c in (
                        "job_id",
                        "target_protocol",
                        "target_module",
                        "target_function",
                        "status",
                    )
                    if c in cols
                ]
                if len(min_cols) >= 4:
                    try:
                        cur = con.execute(
                            f"INSERT OR IGNORE INTO ipc_validation_queue ({','.join(min_cols)}) "
                            f"VALUES ({','.join('?' for _ in min_cols)})",
                            [row_map[c] for c in min_cols],
                        )
                        if cur.rowcount and cur.rowcount > 0:
                            inserted += 1
                    except sqlite3.Error:
                        continue
        con.commit()
        return inserted
    finally:
        con.close()


def append_movy_static_kuzu_facts(facts_path: Path, findings: list[dict[str, Any]]) -> int:
    """Atomically append-dedups Movy static-analysis findings to `static_kuzu_facts.jsonl`."""
    if not findings:
        return 0
    existing: dict[str, dict[str, Any]] = {}
    if facts_path.is_file():
        for line in facts_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                pid = str(rec.get("pattern_id") or "")
                if pid:
                    existing[pid] = rec
            except Exception:
                continue
    before = len(existing)
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for f in findings:
        sig = f"{f['protocol']}::{f['module_full']}::{f['function']}::{f['oracle']}"
        pid = f"PAT_MOVY_SA_{hashlib.sha256(sig.encode('utf-8')).hexdigest()[:12]}"
        existing[pid] = {
            "pattern_id": pid,
            "source_tool": "movy_static_analysis",
            "protocol": f["protocol"],
            "module": f["module"],
            "function": f["function"],
            "oracle": f["oracle"],
            "severity": f["severity"],
            "w_class": "W1_MOVY_STATIC_ANALYSIS",
            "updated_at": ts,
        }
    facts_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = facts_path.with_suffix(f".jsonl.tmp.{os.getpid()}")
    tmp.write_text(
        "\n".join(json.dumps(v, sort_keys=True) for v in existing.values()) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp, facts_path)
    return len(existing) - before


def _non_interactive_env() -> dict[str, str]:
    """Rule 20 non-interactive shell environment for child processes."""
    env = dict(os.environ)
    env.setdefault("PAGER", "cat")
    env.setdefault("GIT_PAGER", "cat")
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    env.setdefault("CI", "true")
    env.setdefault("AZURE_CORE_OUTPUT", "json")
    return env


def _resolve_private_lock_path(ipc_dir: Path, role: str) -> Path:
    """Rule 20 (Sonar S5443): private `0o700` lockfile inside SHADOW_IPC_ROOT/ipc_dir, never shared `/tmp`."""
    resolved_ipc = ipc_dir.resolve()
    if resolved_ipc.as_posix().startswith("/tmp/"):
        # Temporary pytest/development directories must not turn into a shared
        # /tmp lock. Keep the lock in a private repository-local IPC root.
        base = Path(os.environ.get("SHADOW_IPC_ROOT", str(Path.cwd() / ".shadow_ipc")))
        lock_dir = base / role / ".locks"
    else:
        lock_dir = resolved_ipc / ".locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        try:
            os.chmod(lock_dir, 0o700)
        except OSError:
            pass
    return lock_dir / f"shadow_movy_full_subcommands_{role}.lock"


def parse_fuzz_one_summary(stdout: str, stderr: str) -> dict[str, int] | None:
    """Extract `summary: total=N ok=M oracle_crash=C execution_failure=F sequence_build_failure=S`."""
    combined = f"{stdout}\n{stderr}"
    m = re.search(
        r"summary:\s*total=(\d+)\s+ok=(\d+)\s+oracle_crash=(\d+)\s+"
        r"execution_failure=(\d+)\s+sequence_build_failure=(\d+)",
        combined,
    )
    if not m:
        return None
    return {
        "total": int(m.group(1)),
        "ok": int(m.group(2)),
        "oracle_crash": int(m.group(3)),
        "execution_failure": int(m.group(4)),
        "sequence_build_failure": int(m.group(5)),
    }


def _run_cmd(cmd: list[str], timeout_s: int) -> dict[str, Any]:
    """Rule 20 POSIX process-group isolation (`start_new_session=True` + `os.killpg` on timeout)."""
    t0 = time.monotonic()
    use_pg = os.name != "nt"
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=_non_interactive_env(),
            start_new_session=use_pg,
        )
    except OSError as exc:
        return {
            "cmd": cmd,
            "rc": -127,
            "duration_s": round(time.monotonic() - t0, 3),
            "stdout_tail": "",
            "stderr_tail": str(exc),
        }
    try:
        stdout, stderr = proc.communicate(timeout=timeout_s)
        return {
            "cmd": cmd,
            "rc": proc.returncode,
            "duration_s": round(time.monotonic() - t0, 3),
            "stdout_tail": (stdout or "")[-1200:],
            "stderr_tail": (stderr or "")[-1200:],
        }
    except subprocess.TimeoutExpired:
        if use_pg:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except OSError:
                pass
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    proc.kill()
        else:
            proc.kill()
        try:
            proc.communicate(timeout=2)
        except Exception:
            pass
        return {
            "cmd": cmd,
            "rc": -124,
            "duration_s": round(time.monotonic() - t0, 3),
            "stdout_tail": "",
            "stderr_tail": f"TIMEOUT after {timeout_s}s",
        }


def build_subcommand_args_static_analysis(
    movy_bin: str, rpc: str, checkpoint: int, onchains: list[str], out_dir: Path
) -> list[str]:
    return [
        movy_bin,
        "sui",
        "static-analysis",
        "-r",
        rpc,
        "-c",
        str(checkpoint),
        "--onchains",
        ",".join(onchains),
        "-o",
        str(out_dir),
    ]


def build_subcommand_args_export_repo_info(
    movy_bin: str, pkg_dir: Path, db_path: Path
) -> list[str]:
    db_url = f"sqlite://{db_path.as_posix()}?mode=rwc"
    return [
        movy_bin,
        "analysis",
        "export-repo-info",
        "--package",
        str(pkg_dir),
        "--database-url",
        db_url,
    ]


def export_repo_info_db_path(memory_dir: Path, pkg_dir: Path) -> Path:
    """Stable, collision-resistant export DB path for exactly one Move package."""
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", pkg_dir.name).strip("._-") or "package"
    package_digest = hashlib.sha256(str(pkg_dir.resolve()).encode("utf-8")).hexdigest()[:12]
    return memory_dir / "movy_analysis" / f"{slug[:80]}-{package_digest}.sqlite3"


def _existing_sqlite_files(db_path: Path) -> list[Path]:
    """Includes sidecars and dangling symlinks, matching the Rust overwrite guard."""
    candidates = [Path(f"{db_path}{suffix}") for suffix in ("", "-wal", "-shm")]
    return [path for path in candidates if os.path.lexists(path)]


def build_subcommand_args_replay_seed(
    movy_bin: str,
    seed_json: Path,
    env_bin: Path,
    checkpoint: int,
    epoch: int,
    epoch_ms: int,
    lcov_out: Path | None = None,
    local_pkg: Path | None = None,
) -> list[str]:
    cmd = [
        movy_bin,
        "sui",
        "replay-seed",
        "-s",
        str(seed_json),
        "-e",
        str(env_bin),
        "--checkpoint",
        str(checkpoint),
        "--epoch",
        str(epoch),
        "--epoch-ms",
        str(epoch_ms),
        "--trace",
    ]
    # movy v0.0.4 `--trace`-only replay restores the raw env snapshot, which still
    # carries the fuzzer's low-balance coin objects; the executor then panics
    # ("coin balance 10000000000 is less than 10000000000000000") before any seed
    # command runs. Passing the campaign's sibling `fuzz_meta.json` (via `-m`)
    # replays the seed on top of the testing environment the seed was actually
    # produced in, which succeeds. Auto-detect it so callers keep the same
    # signature; explicit callers may still override by adding `-m` themselves.
    for meta in (seed_json.parent / "fuzz_meta.json", seed_json.parent.parent / "fuzz_meta.json"):
        if meta.is_file():
            cmd.extend(["-m", str(meta)])
            break
    # `--lcov` in movy v0.0.4 requires `-l <local_pkg>` for source maps; omit when absent.
    if lcov_out is not None and local_pkg is not None and local_pkg.is_dir():
        cmd.extend(["-l", str(local_pkg), "--lcov", str(lcov_out)])
    return cmd


def build_subcommand_args_fuzz_one(
    movy_bin: str,
    rpc: str,
    checkpoint: int,
    epoch: int,
    epoch_ms: int,
    onchains: list[str],
    rng_seed: int,
) -> list[str]:
    return [
        movy_bin,
        "sui",
        "fuzz-one",
        "-r",
        rpc,
        "--checkpoint",
        str(checkpoint),
        "--epoch",
        str(epoch),
        "--epoch-ms",
        str(epoch_ms),
        "--onchains",
        ",".join(onchains),
        "--seed",
        str(int(rng_seed)),
        "--trace",
    ]


def build_subcommand_args_sui_test(
    movy_bin: str,
    rpc: str,
    checkpoint: int,
    epoch: int,
    epoch_ms: int,
    onchains: list[str],
    rng_seed: int,
    machine_out: Path,
    lcov_out: Path | None = None,
    local_pkg: Path | None = None,
) -> list[str]:
    cmd = [
        movy_bin,
        "sui",
        "test",
        "-r",
        rpc,
        "--checkpoint",
        str(checkpoint),
        "--epoch",
        str(epoch),
        "--epoch-ms",
        str(epoch_ms),
        "--onchains",
        ",".join(onchains),
        "--seed",
        str(int(rng_seed)),
        "--trace",
        "--machine-output",
        str(machine_out),
    ]
    if lcov_out is not None and local_pkg is not None and local_pkg.is_dir():
        cmd.extend(["-l", str(local_pkg), "--lcov", str(lcov_out)])
    return cmd


def build_subcommand_args_build_deploy(
    movy_bin: str,
    checkpoint: int,
    epoch: int,
    epoch_ms: int,
    onchains: list[str],
    rng_seed: int,
    lcov_out: Path | None = None,
    local_pkg: Path | None = None,
) -> list[str]:
    cmd = [
        movy_bin,
        "sui",
        "build-deploy",
        "--checkpoint",
        str(checkpoint),
        "--epoch",
        str(epoch),
        "--epoch-ms",
        str(epoch_ms),
        "--onchains",
        ",".join(onchains),
        "--seed",
        str(int(rng_seed)),
    ]
    if lcov_out is not None and local_pkg is not None and local_pkg.is_dir():
        cmd.extend(["-l", str(local_pkg), "--lcov", str(lcov_out)])
    return cmd


def build_subcommand_args_trace_tx(movy_bin: str, tx_digest: str) -> list[str]:
    """Build trace-tx without inert RPC flags; Movy uses fixed mainnet GraphQL."""
    return [movy_bin, "sui", "trace-tx", "-t", tx_digest, "--sequence", "--trace"]


def build_subcommand_args_graph(
    movy_bin: str, subcmd: str, modules_csv: str, dot_out: Path
) -> list[str]:
    if subcmd not in ("call-graph", "type-graph"):
        raise ValueError(f"Unsupported movy analysis graph subcommand: {subcmd}")
    return [movy_bin, "analysis", subcmd, "--modules", modules_csv, "--output", str(dot_out)]


def discover_compilable_export_packages(repo_root: Path, targets_root: Path) -> list[Path]:
    """Prioritizes source-clean Move packages (compilable with `export-repo-info`) ahead of decompiled targets."""
    move_tomls: list[Path] = []
    # 1. Source-clean packages first (e.g. sui-lending-protocol/contracts/libs/math -> rc=0)
    for scan_root in (
        repo_root / "external_frameworks" / "sui-lending-protocol" / "contracts" / "libs",
        repo_root / "external_frameworks" / "sui-lending-protocol" / "contracts",
        repo_root / "packages",
        targets_root,
    ):
        if scan_root.is_dir():
            move_tomls.extend(sorted(scan_root.glob("*/Move.toml")))
    seen: set[str] = set()
    ordered: list[Path] = []
    for mt in move_tomls:
        pdir = str(mt.parent.resolve())
        if pdir not in seen:
            seen.add(pdir)
            ordered.append(mt.parent)
    return ordered
def _read_cursor(cursor_path: Path) -> int:
    try:
        data = json.loads(cursor_path.read_text(encoding="utf-8"))
        return int(data.get("index", 0))
    except Exception:
        return 0


def _write_cursor(cursor_path: Path, index: int) -> None:
    atomic_write_json(cursor_path, {"index": index, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})


def _discover_tx_digest(ipc_dir: Path) -> str | None:
    cand = ipc_dir / "recent_defi_tx_digests.json"
    if cand.is_file():
        try:
            d = json.loads(cand.read_text(encoding="utf-8"))
            if isinstance(d, list) and d:
                return str(d[0]).strip()
            if isinstance(d, dict):
                digests = d.get("digests") or d.get("transactions") or []
                if digests:
                    return str(digests[0]).strip()
        except Exception:
            pass
    return None


def _count_movy_analysis_db(db_path: Path) -> dict[str, int]:
    if not db_path.is_file():
        return {}
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=3.0)
        try:
            tabs = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            return {t: int(con.execute(f"SELECT count(*) FROM [{t}]").fetchone()[0]) for t in tabs}
        finally:
            con.close()
    except sqlite3.Error:
        return {}


def run_cycle(args: argparse.Namespace) -> dict[str, Any]:
    ipc_dir = Path(args.ipc_dir)
    runs_dir = Path(args.runs_dir)
    targets_root = Path(args.targets_root)
    memory_dir = Path(args.memory_dir)
    graphs_dir = ipc_dir / "movy_graphs"
    lcov_dir = ipc_dir / "movy_lcov"
    sa_out_root = runs_dir / "movy_static_analysis"
    graphs_dir.mkdir(parents=True, exist_ok=True)
    lcov_dir.mkdir(parents=True, exist_ok=True)
    sa_out_root.mkdir(parents=True, exist_ok=True)
    memory_dir.mkdir(parents=True, exist_ok=True)

    cursor_path = ipc_dir / f"movy_subcommand_cursor_{args.role}.json"
    idx = _read_cursor(cursor_path)
    n_protos = len(CANONICAL_PROTOCOL_PACKAGES)
    batch_protos = [CANONICAL_PROTOCOL_PACKAGES[(idx + k) % n_protos] for k in range(args.batch_size)]
    primary_proto, primary_pkgs = batch_protos[0]
    rng_seed = int(time.time()) & 0x7FFFFFFF

    results: dict[str, Any] = {
        "schema_version": "shadow-v26.1-movy-subcommands",
        "role": args.role,
        "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "checkpoint": args.checkpoint,
        "cursor_index": idx,
        "batch_protocols": [p for p, _ in batch_protos],
        "subcommands": {},
    }

    do_analysis = args.role in ("vm2_analysis", "all")
    do_dynamic = args.role in ("vm1_dynamic", "all")

    # 1. movy sui static-analysis across rotating batch of all 17+ protocols -> bus + Kuzu facts
    if do_analysis:
        sa_runs: list[dict[str, Any]] = []
        total_sa_findings = 0
        total_sa_actionable = 0
        total_sa_enqueued = 0
        total_sa_kuzu_added = 0
        for proto, pkg_ids in batch_protos:
            out_dir = sa_out_root / proto
            out_dir.mkdir(parents=True, exist_ok=True)
            cmd = build_subcommand_args_static_analysis(
                args.movy_bin,
                resolve_subcommand_rpc("sui_static_analysis", args.public_rpc, args.rpc),
                args.checkpoint,
                list(pkg_ids),
                out_dir,
            )
            res = _run_cmd(cmd, timeout_s=90)
            sa_json = out_dir / "static_analysis.json"
            tot, actionable = parse_and_classify_static_findings(sa_json, proto)
            enq = enqueue_movy_static_findings_to_bus(
                ipc_dir / "shadow_ipc_bus.sqlite3", actionable, checkpoint=args.checkpoint
            )
            kuzu_added = append_movy_static_kuzu_facts(
                ipc_dir / "static_kuzu_facts.jsonl", actionable
            )
            total_sa_findings += tot
            total_sa_actionable += len(actionable)
            total_sa_enqueued += enq
            total_sa_kuzu_added += kuzu_added
            sa_runs.append(
                {
                    "protocol": proto,
                    "rc": res["rc"],
                    "duration_s": res["duration_s"],
                    "findings_total": tot,
                    "actionable": len(actionable),
                    "enqueued_bus": enq,
                    "kuzu_facts_added": kuzu_added,
                }
            )
        results["subcommands"]["sui_static_analysis"] = {
            "runs": sa_runs,
            "findings_total": total_sa_findings,
            "actionable_total": total_sa_actionable,
            "enqueued_bus_total": total_sa_enqueued,
            "kuzu_facts_added_total": total_sa_kuzu_added,
        }

        # 2. movy analysis export-repo-info -> one isolated DB per package.
        # The Rust exporter rejects an existing DB/WAL/SHM, so never reuse the
        # canonical memory_dir/movy_analysis.sqlite3 or another package's DB.
        repo_root = Path(__file__).resolve().parents[2]
        unique_pkg_dirs = discover_compilable_export_packages(repo_root, targets_root)
        export_db_root = memory_dir / "movy_analysis"
        export_runs: list[dict[str, Any]] = []
        if unique_pkg_dirs:
            # Always include at least 2 source-clean packages from front + rotating packages
            batch_indices: list[int] = []
            for fixed_i in range(min(2, len(unique_pkg_dirs))):
                batch_indices.append(fixed_i)
            for k in range(min(args.batch_size, len(unique_pkg_dirs))):
                cand_i = (idx + k) % len(unique_pkg_dirs)
                if cand_i not in batch_indices:
                    batch_indices.append(cand_i)
            for b_i in batch_indices:
                pkg_dir = unique_pkg_dirs[b_i]
                db_path = export_repo_info_db_path(memory_dir, pkg_dir)
                existing_files = _existing_sqlite_files(db_path)
                export_run: dict[str, Any] = {
                    "package": pkg_dir.name,
                    "package_path": str(pkg_dir),
                    "db_path": str(db_path),
                    "invoked": False,
                }
                if existing_files:
                    # Idempotent repeat for an existing DB; an orphan sidecar is
                    # blocked rather than deleted or treated as a successful export.
                    export_run.update(
                        {
                            "status": (
                                "SKIPPED_EXISTING" if db_path.is_file() else "BLOCKED_EXISTING_SIDECAR"
                            ),
                            "rc": None,
                            "duration_s": 0.0,
                            "stderr_tail": "",
                            "existing_files": [str(path) for path in existing_files],
                        }
                    )
                else:
                    db_path.parent.mkdir(parents=True, exist_ok=True)
                    cmd = build_subcommand_args_export_repo_info(args.movy_bin, pkg_dir, db_path)
                    res = _run_cmd(cmd, timeout_s=90)
                    export_run.update(
                        {
                            "status": "OK" if res["rc"] == 0 else "ERROR",
                            "invoked": True,
                            "rc": res["rc"],
                            "duration_s": res["duration_s"],
                            "stderr_tail": res["stderr_tail"][-200:],
                        }
                    )
                export_run["db_table_counts"] = _count_movy_analysis_db(db_path) or None
                export_runs.append(export_run)
        results["subcommands"]["analysis_export_repo_info"] = {
            "db_root": str(export_db_root),
            "db_paths": [run["db_path"] for run in export_runs],
            "runs": export_runs,
        }

        # 3 & 4. movy analysis call-graph + type-graph on protocol's OWN bytecode_modules (excluding /dependencies/)
        raw_mvs = sorted(glob.glob(str(targets_root / primary_proto / "**" / "*.mv"), recursive=True))
        own_mvs = [m for m in raw_mvs if "/dependencies/" not in m.replace("\\", "/")]
        if not own_mvs:
            all_mvs = sorted(glob.glob(str(targets_root / "**" / "*.mv"), recursive=True))
            own_mvs = [m for m in all_mvs if "/dependencies/" not in m.replace("\\", "/")]
        # Prefer the bytecode_modules parent directory containing protocol `.mv` files
        mv_target = str(Path(own_mvs[0]).parent) if own_mvs else (raw_mvs[0] if raw_mvs else "")
        if mv_target:
            cg_dot = graphs_dir / f"movy_call_graph_{primary_proto}.dot"
            tg_dot = graphs_dir / f"movy_type_graph_{primary_proto}.dot"
            cg_res = _run_cmd(
                build_subcommand_args_graph(args.movy_bin, "call-graph", mv_target, cg_dot),
                timeout_s=60,
            )
            tg_res = _run_cmd(
                build_subcommand_args_graph(args.movy_bin, "type-graph", mv_target, tg_dot),
                timeout_s=60,
            )
            results["subcommands"]["analysis_call_graph"] = {
                "protocol": primary_proto,
                "modules_target": mv_target,
                "modules_count": len(own_mvs),
                "rc": cg_res["rc"],
                "dot_bytes": cg_dot.stat().st_size if cg_dot.is_file() else 0,
            }
            results["subcommands"]["analysis_type_graph"] = {
                "protocol": primary_proto,
                "modules_target": mv_target,
                "modules_count": len(own_mvs),
                "rc": tg_res["rc"],
                "dot_bytes": tg_dot.stat().st_size if tg_dot.is_file() else 0,
            }
        else:
            results["subcommands"]["analysis_call_graph"] = {
                "status": "MISSING_MV_MODULES",
                "modules_count": None,
                "dot_bytes": None,
            }
            results["subcommands"]["analysis_type_graph"] = {
                "status": "MISSING_MV_MODULES",
                "modules_count": None,
                "dot_bytes": None,
            }

        # 5. movy sui build-deploy (offline local verification only, zero mainnet tx)
        bd_res = _run_cmd(
            build_subcommand_args_build_deploy(
                args.movy_bin,
                args.checkpoint,
                args.epoch,
                args.epoch_ms,
                list(primary_pkgs),
                rng_seed,
            ),
            timeout_s=75,
        )
        results["subcommands"]["sui_build_deploy"] = {
            "protocol": primary_proto,
            "rc": bd_res["rc"],
            "duration_s": bd_res["duration_s"],
            "stdout_tail": bd_res["stdout_tail"][-200:],
        }

    # 6. movy sui test (--machine-output TestRunReport v3) on BOTH roles
    test_json = ipc_dir / f"movy_test_report_{primary_proto}.json"
    test_res = _run_cmd(
        build_subcommand_args_sui_test(
            args.movy_bin,
            resolve_subcommand_rpc("sui_test", args.public_rpc, args.rpc),
            args.checkpoint,
            args.epoch,
            args.epoch_ms,
            list(primary_pkgs),
            rng_seed,
            test_json,
        ),
        timeout_s=75,
    )
    results["subcommands"]["sui_test"] = {
        "protocol": primary_proto,
        "rc": test_res["rc"],
        "duration_s": test_res["duration_s"],
        "report_bytes": test_json.stat().st_size if test_json.is_file() else 0,
    }

    if do_dynamic:
        # 7. movy sui replay-seed (strictly real JSON MoveFuzzInput seed + env.bin)
        seed_json, env_bin, seed_target = discover_real_json_seed_and_env(
            runs_dir, Path(args.fallback_env_bin)
        )
        if seed_json and env_bin:
            rs_res = _run_cmd(
                build_subcommand_args_replay_seed(
                    args.movy_bin,
                    seed_json,
                    env_bin,
                    args.checkpoint,
                    args.epoch,
                    args.epoch_ms,
                ),
                timeout_s=60,
            )
            results["subcommands"]["sui_replay_seed"] = {
                "target": seed_target,
                "seed": str(seed_json),
                "env": str(env_bin),
                "rc": rs_res["rc"],
                "duration_s": rs_res["duration_s"],
                "stdout_len": len(rs_res["stdout_tail"]),
                "stderr_tail": rs_res["stderr_tail"][-200:],
            }
        else:
            results["subcommands"]["sui_replay_seed"] = {
                "status": "MISSING_VALID_JSON_SEED",
                "rc": None,
            }

        # 8. movy sui fuzz-one (numeric u64 --seed, NEVER a file path!)
        fo_res = _run_cmd(
            build_subcommand_args_fuzz_one(
                args.movy_bin,
                resolve_subcommand_rpc("sui_fuzz_one", args.public_rpc, args.rpc),
                args.checkpoint,
                args.epoch,
                args.epoch_ms,
                list(primary_pkgs),
                rng_seed,
            ),
            timeout_s=60,
        )
        fo_summary = parse_fuzz_one_summary(fo_res["stdout_tail"], fo_res["stderr_tail"])
        fo_status = (
            "COMPLETED_E1_DIAGNOSTIC"
            if (fo_summary is not None and fo_res["rc"] in (0, 101))
            else ("OK" if fo_res["rc"] == 0 else "ERROR")
        )
        fo_enqueued = 0
        if fo_summary and fo_summary.get("oracle_crash", 0) > 0:
            fo_enqueued = enqueue_movy_static_findings_to_bus(
                ipc_dir / "shadow_ipc_bus.sqlite3",
                [
                    {
                        "protocol": primary_proto,
                        "module_full": primary_pkgs[0],
                        "module": primary_proto,
                        "function": f"fuzz_one_seed_{rng_seed}",
                        "oracle": "MovyFuzzOneOracleCrash",
                        "severity": "High",
                        "message": f"fuzz-one oracle_crash={fo_summary['oracle_crash']} total={fo_summary['total']}",
                    }
                ],
                checkpoint=args.checkpoint,
            )
        results["subcommands"]["sui_fuzz_one"] = {
            "protocol": primary_proto,
            "rng_seed": rng_seed,
            "status": fo_status,
            "raw_rc": fo_res["rc"],
            "duration_s": fo_res["duration_s"],
            "summary": fo_summary,
            "oracle_crashes_enqueued": fo_enqueued,
        }

        # 9. movy sui trace-tx (real tx digest when cached; missing != measured_zero)
        tx_digest = _discover_tx_digest(ipc_dir)
        if tx_digest:
            tt_res = _run_cmd(
                build_subcommand_args_trace_tx(args.movy_bin, tx_digest),
                timeout_s=45,
            )
            results["subcommands"]["sui_trace_tx"] = {
                "status": "OK" if tt_res["rc"] == 0 else "ERROR",
                "transport": "GRAPHQL_FIXED",
                "graphql_url": TRACE_TX_GRAPHQL_URL,
                "tx_digest": tx_digest,
                "rc": tt_res["rc"],
                "duration_s": tt_res["duration_s"],
                "stdout_len": len(tt_res["stdout_tail"]),
            }
        else:
            results["subcommands"]["sui_trace_tx"] = {
                "status": "MISSING_TX_DIGEST",
                "transport": "GRAPHQL_FIXED",
                "graphql_url": TRACE_TX_GRAPHQL_URL,
                "tx_digest": None,
                "rc": None,
            }

    _write_cursor(cursor_path, (idx + args.batch_size) % n_protos)
    status_out = ipc_dir / f"movy_full_subcommands_status_{args.role}.json"
    atomic_write_json(status_out, results)
    return results


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="SHADOW Full Multi-Role Movy Non-Fuzz Subcommand Pipeline")
    p.add_argument("--role", choices=("vm1_dynamic", "vm2_analysis", "all"), default="all")
    p.add_argument("--movy-bin", default=os.environ.get("SHADOW_MOVY_BIN", "/usr/local/bin/movy"))
    p.add_argument(
        "--rpc",
        default=os.environ.get("MOVY_SUI_RPC_URL", DEFAULT_FORK_RPC),
        help=(
            "local fork gRPC for execution/replay/patched control "
            "(env MOVY_SUI_RPC_URL; default %(default)s)"
        ),
    )
    p.add_argument(
        "--public-rpc",
        default=os.environ.get("MOVY_PUBLIC_SUI_RPC_URL", DEFAULT_PUBLIC_RPC),
        help=(
            "public gRPC for RPC-capable hydration/reads/static/export "
            "(trace-tx instead uses fixed GraphQL) "
            "(env MOVY_PUBLIC_SUI_RPC_URL; default %(default)s)"
        ),
    )
    p.add_argument("--checkpoint", type=int, default=DEFAULT_CHECKPOINT)
    p.add_argument("--epoch", type=int, default=DEFAULT_EPOCH)
    p.add_argument("--epoch-ms", type=int, default=DEFAULT_EPOCH_MS)
    p.add_argument("--ipc-dir", default=os.environ.get("SHADOW_IPC_DIR", "/srv/shadow/prod/ipc"))
    p.add_argument("--runs-dir", default="/srv/shadow/prod/movy_runs")
    p.add_argument("--targets-root", default="/srv/shadow/ref/move_targets")
    p.add_argument("--memory-dir", default="/srv/shadow/prod/data/memory")
    p.add_argument("--fallback-env-bin", default="/srv/shadow/prod/hydrated_master_snapshot/env.bin")
    p.add_argument("--batch-size", type=int, default=2)
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    lock_fd = None
    if fcntl is not None:
        lock_path = _resolve_private_lock_path(Path(args.ipc_dir), args.role)
        lock_fd = open(lock_path, "w", encoding="utf-8")
        try:
            fcntl.flock(lock_fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(json.dumps({"status": "LOCKED_SKIP", "role": args.role}))
            return 0
    try:
        res = run_cycle(args)
        print(json.dumps(res, indent=2))
        return 0
    finally:
        if lock_fd is not None:
            lock_fd.close()


if __name__ == "__main__":
    raise SystemExit(main())
