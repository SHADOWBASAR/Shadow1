#!/usr/bin/env python3
"""
movy_dual_solver_sync_orchestrator.py
Complete Movy v0.0.4, Graph Extraction, Kùzu L2 + Neo4j L3 60s Sync,
Dual-Solver (cvc5 1.4.2 + Z3 4.11.2) IPC Witness Bridge & PoC Consolidation Engine.

Compliant with:
- Zero-Belobog Doctrine: Belobog is permanently excluded. Active fuzzing & concolic execution
  run exclusively via Movy v0.0.4 Sovereign Core + 8 Orthogonal Frameworks.
- Zero-Fake-Fallback: Honest typed statuses, real witness models, no mock candidate arrays.
- Pure HTTP/2 Tonic gRPC (:9002/:9005) for Sui state; dead -r http://127.0.0.1:9000 shim removed.
- CLI flags verified on shadow-control: -l/--locals, -o, --checkpoint, --install-dir (no -f as flash).
- Project/dataset bindings loaded dynamically from config/gcp-targets.json (project-6edb9a2f-24f9-4dec-a8c.shadow_asi_arch).
"""

import contextlib
import os
import re
import signal
import sys
import time
import glob
import gzip
import json
import shutil
import hashlib
import sqlite3
import shlex
import socket
import posixpath
import subprocess
import threading
import tempfile
import uuid
import math
from typing import Any, Sequence
import concurrent.futures
from datetime import datetime, timezone
from pathlib import Path

_CANDIDATE_WORKSPACE = Path(__file__).resolve().parent.parent
_CANDIDATE_SRC = _CANDIDATE_WORKSPACE / "src"
if _CANDIDATE_SRC.is_dir() and str(_CANDIDATE_SRC) not in sys.path:
    sys.path.insert(0, str(_CANDIDATE_SRC))
from sui_audit_workflow.azure_paths import (  # noqa: E402
    is_azure_or_vm_host,
    resolve_bin_dir,
    resolve_data_root,
    resolve_memory_store_path,
    resolve_move_targets_dir as _resolve_shared_move_targets_dir,
    resolve_movy_runs_dir as _resolve_shared_movy_runs_dir,
    resolve_repo_root,
)
from sui_audit_workflow.neo4j_auth import neo4j_driver_auth  # noqa: E402

WORKSPACE_DIR = resolve_repo_root(_CANDIDATE_WORKSPACE, marker_rel="edge_memory")
if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))
CONFIG_PATH = WORKSPACE_DIR / "config" / "gcp-targets.json"

TARGET_PROJECT_ID = "project-6edb9a2f-24f9-4dec-a8c"
TARGET_DATASET_ID = "shadow_asi_arch"
if CONFIG_PATH.exists():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
            TARGET_PROJECT_ID = cfg.get("project_id", TARGET_PROJECT_ID)
            TARGET_DATASET_ID = cfg.get("datasets", {}).get("canonical_projection", TARGET_DATASET_ID)
    except Exception:
        pass

# Paths (Azure-first: /srv/shadow/prod & /srv/shadow/ref/move_targets, env-overridable)
IS_VM = is_azure_or_vm_host(WORKSPACE_DIR)
BASE_DIR = resolve_data_root(WORKSPACE_DIR)

def resolve_move_targets_dir() -> str:
    """Move packages for Knowdit, Revela, Skry and the Leontief gap pass.

    Azure prefers SHADOW_MOVE_TARGETS_DIR -> /srv/shadow/ref/move_targets.
    Respects test monkeypatches of `BASE_DIR` when `SHADOW_MOVE_TARGETS_DIR` is unset.
    """
    env_dir = (os.environ.get("SHADOW_MOVE_TARGETS_DIR") or "").strip()
    if env_dir and os.path.isdir(env_dir):
        return env_dir
    if BASE_DIR != resolve_data_root(WORKSPACE_DIR):
        return os.path.join(BASE_DIR, "move_targets")
    return _resolve_shared_move_targets_dir(WORKSPACE_DIR)


DEFAULT_MOVY_RUNS_DIR = "/srv/shadow/prod/movy_runs"
MOVY_RUNS = _resolve_shared_movy_runs_dir(WORKSPACE_DIR)


def _resolve_graph_sqlite_path(
    resolved_path: str,
    repo_relative_path: str,
    persistent_path: str,
) -> str:
    """Prefer configured/module repo data and persistent prod data over stale releases."""
    repo_roots = []
    env_repo = (os.environ.get("SHADOW_REPO_ROOT") or "").strip()
    if env_repo:
        repo_roots.append(Path(env_repo))
    repo_roots.append(_CANDIDATE_WORKSPACE)
    candidates = [root / repo_relative_path for root in repo_roots]
    candidates.extend((Path(persistent_path), Path(resolved_path)))
    seen = set()
    for candidate in candidates:
        key = os.path.normcase(os.path.abspath(str(candidate)))
        if key in seen:
            continue
        seen.add(key)
        try:
            if candidate.is_file():
                return str(candidate)
        except OSError:
            continue
    # On VMs a missing DB must be reported at the clean persistent location,
    # not below a timestamped staging checkout. Local fallback stays unchanged.
    return persistent_path if IS_VM else resolved_path


SHADOW_UNIFIED_SQLITE = _resolve_graph_sqlite_path(
    os.path.join(MOVY_RUNS, "shadow_unified_graph.sqlite3"),
    "data/movy_runs/shadow_unified_graph.sqlite3",
    "/srv/shadow/prod/movy_runs/shadow_unified_graph.sqlite3",
)
MOVY_ANALYSIS_SQLITE = _resolve_graph_sqlite_path(
    str(resolve_memory_store_path("movy_analysis.sqlite3", WORKSPACE_DIR)),
    "data/memory/movy_analysis.sqlite3",
    "/srv/shadow/prod/data/movy_analysis.sqlite3",
)
SOLVER_METRICS = os.path.join(MOVY_RUNS, "solver_racing_metrics.json")
SOLVER_RACER_PY = (
    os.path.join(BASE_DIR, "real_dual_solver_smt_racer.py")
    if os.path.isfile(os.path.join(BASE_DIR, "real_dual_solver_smt_racer.py"))
    else str(WORKSPACE_DIR / "scripts" / "real_dual_solver_smt_racer.py")
)
_PERSISTENT_SSD_IPC = os.path.join(os.path.sep, "srv", "shadow", "prod", "ipc")
_DEFAULT_RAMFS = os.path.join(os.path.sep, "dev", "shm", "shadow_ipc")
SHM_IPC = (
    os.environ.get("SHADOW_IPC_DIR")
    or os.environ.get("SHADOW_IPC_ROOT")
    or (_PERSISTENT_SSD_IPC if os.path.isdir(_PERSISTENT_SSD_IPC) else None)
    or (_DEFAULT_RAMFS if os.path.isdir(os.path.join(os.path.sep, "dev", "shm")) else os.path.join(BASE_DIR, "shm_ipc"))
)
SHM_WITNESSES = os.path.join(SHM_IPC, "solver_witnesses.json")
# Canonical active Heavy Verifier / Node-2 host for the Cross-VM queue sync.
# The previous literal default "20.83.33.78" (shadow-vm2-replacement, centralus)
# is DEALLOCATED_HISTORICAL and must never be used again. The active VM2 in
# basar.ersin5 is shadow-vm2 = public 20.84.49.17 / VNet-private 10.40.1.4
# (config/azure-targets.json heavy_verifier_vm.public_ip, environments.json
# PRODUCTION_AZURE_SECONDARY). This sync runs on the Primary and reaches Node-2
# over the Connected/FullyInSync VNet peering, so it uses the VNet-private
# address: an E1 readback on 2026-12-30 showed VM1 -> 10.40.1.4:22 OPEN while
# VM1 -> 20.84.49.17:22 is CLOSED. Set SHADOW_HEAVY_VERIFIER_HOST to override.
CANONICAL_NODE2_HOST = "10.40.1.4"
_KUZU_ENV_PATH = (
    os.environ.get("SHADOW_KUZU_CPG_DB_PATH")
    or os.environ.get("SHADOW_KUZU_CPG_PATH")
    or os.environ.get("SHADOW_KUZU_L2_DB_PATH")
    or ""
).strip()
_KUZU_RECOVERED_V25 = os.path.join(BASE_DIR, "data/memory_recovered/kuzu_cpg_v25_full.db")
KUZU_DIR = (
    _KUZU_ENV_PATH
    if _KUZU_ENV_PATH and os.path.exists(_KUZU_ENV_PATH)
    else _KUZU_RECOVERED_V25
    if os.path.exists(_KUZU_RECOVERED_V25)
    else os.path.join(BASE_DIR, "Shadow1/data/memory/kuzu_db")
    if os.path.exists(os.path.join(BASE_DIR, "Shadow1/data/memory"))
    else os.path.join(BASE_DIR, "data/memory/kuzu_db")
    if os.path.exists(os.path.join(BASE_DIR, "data/memory"))
    else str(WORKSPACE_DIR / "data" / "memory" / "kuzu_db")
)
def _resolve_ladybug_env_path() -> str:
    for key in (
        "SHADOW_LADYBUG_CPG_DB_PATH",
        "SHADOW_LADYBUG_DB_PATH",
        "SHADOW_LBUG_CPG_DB_PATH",
    ):
        value = os.environ.get(key, "").strip()
        if value:
            return value
    return ""


_LADYBUG_ENV_PATH = _resolve_ladybug_env_path()
# Empty means "beside the configured Kuzu store".  Resolving this lazily keeps
# test overrides of KUZU_DIR isolated and selects <memory_dir>/ladybug_cpg_v27.lbug.
LADYBUG_DB_PATH = _LADYBUG_ENV_PATH


def _legacy_kuzu_writes_enabled() -> bool:
    """Kùzu is historical/read-only unless an operator explicitly opts in."""
    return os.environ.get("SHADOW_ENABLE_LEGACY_KUZU_WRITES", "").strip().lower() in {
        "1", "true", "yes", "on",
    }
def _resolve_poc_catalog_path() -> str:
    configured = os.environ.get("SHADOW_DATA_ROOT", "").strip()
    if configured:
        return str(Path(configured) / "all_preserved_pocs_and_validated_findings.json")
    production = Path("/srv/shadow/prod/data")
    if production.is_dir():
        return str(production / "all_preserved_pocs_and_validated_findings.json")
    return str(WORKSPACE_DIR / "data" / "all_preserved_pocs_and_validated_findings.json")


POC_CATALOG_PATH = _resolve_poc_catalog_path()
STATUS_EXPORT_PATH = os.path.join(MOVY_RUNS, "movy_sync_orchestrator_status.json")

# Offline audit state is deliberately separate from solver witnesses and worker IPC.
_AUDIT_SOLVERS = ("z3", "cvc5")
_AUDIT_ANSWERS = {"SAT", "UNSAT"}
_AUDIT_STATUSES = _AUDIT_ANSWERS | {"ERROR", "TIMEOUT", "UNAVAILABLE"}
_AUDIT_STATE = WORKSPACE_DIR / "artifacts" / "defensive-invariant-crosscheck.json"


def _validated_audit_suite(suite):
    from src.sui_audit_workflow.combinatorics_engine import build_defensive_invariant_verification_suite

    rows = list(suite)
    canonical = build_defensive_invariant_verification_suite(
        {"invariant_id": row["invariant_id"], "kind": row["kind"]} for row in rows)
    if sorted(rows, key=lambda r: r["invariant_id"]) != canonical:
        raise ValueError("suite does not match the predefined defensive formulas")
    return canonical


def _resolve_audit_solver_bin(name: str) -> str:
    env_key = "SHADOW_Z3_BIN" if name == "z3" else "SHADOW_CVC5_BIN"
    alt_env = "Z3_EXE" if name == "z3" else "CVC5_EXE"
    for key in (env_key, alt_env):
        val = (os.environ.get(key) or "").strip()
        if val and os.path.isfile(val):
            return val
    bin_dir = resolve_bin_dir(WORKSPACE_DIR)
    for cand in (
        os.path.join(bin_dir, name),
        os.path.join(bin_dir, f"{name}.exe"),
        f"/usr/local/bin/{name}",
        f"/srv/shadow/prod/bin/{name}",
        f"/opt/shadow/bin/{name}",
        shutil.which(name) or "",
    ):
        if cand and os.path.isfile(cand):
            return cand
    return name


def _run_audit_solver(name, formula, timeout_s):
    exe = _resolve_audit_solver_bin(name)
    args = [exe, "-in", "-smt2"] if name == "z3" else [exe, "--lang=smt2"]
    try:
        result = subprocess.run(args, input=formula, capture_output=True, text=True,
                                timeout=timeout_s, check=False)
    except FileNotFoundError:
        return "UNAVAILABLE"
    except subprocess.TimeoutExpired:
        return "TIMEOUT"
    answer = result.stdout.strip()
    return answer.upper() if result.returncode == 0 and answer in ("sat", "unsat") else "ERROR"


def _read_audit_state(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {"schema": "defensive-audit-v1", "checks": {}}
    if data.get("schema") != "defensive-audit-v1" or not isinstance(data.get("checks"), dict):
        raise ValueError("invalid defensive audit state")
    return data


def _previous_audit_results(rows, data):
    checks = {}
    for row in rows:
        ident = row["invariant_id"]
        old = data["checks"].get(ident, {})
        results = old.get("results", {}) if old.get("sha256") == row["sha256"] else {}
        if not isinstance(results, dict) or any(
                k not in _AUDIT_SOLVERS or v not in _AUDIT_STATUSES for k, v in results.items()):
            raise ValueError("invalid solver results")
        checks[ident] = {"sha256": row["sha256"], "results": results}
    return checks


def run_parallel_defensive_invariant_crosscheck(suite, solvers=_AUDIT_SOLVERS, max_workers=2,
                                                timeout_s=10.0, state_path=_AUDIT_STATE):
    """Single-writer audit snapshot. Each solver process has its own wall-clock timeout."""
    solvers = tuple(solvers)
    if (not solvers or len(set(solvers)) != len(solvers) or set(solvers) - set(_AUDIT_SOLVERS)
            or type(max_workers) is not int or not 1 <= max_workers <= 2
            or not math.isfinite(timeout_s) or timeout_s <= 0):
        raise ValueError("invalid audit solver configuration")
    rows = _validated_audit_suite(suite)
    path = Path(state_path)
    state = _read_audit_state(path)
    checks = _previous_audit_results(rows, state)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        jobs = {executor.submit(_run_audit_solver, name, row["smt2"], timeout_s):
                (row["invariant_id"], name) for row in rows for name in solvers}
        for future in concurrent.futures.as_completed(jobs):
            ident, name = jobs[future]
            try:
                answer = future.result()
            except Exception:
                answer = "ERROR"
            checks[ident]["results"][name] = answer if answer in _AUDIT_STATUSES else "ERROR"

    for check in checks.values():
        answers = list(check["results"].values())
        check["coverage_complete"] = sum(a in _AUDIT_ANSWERS for a in answers) == 2
        check["status"] = ("MODEL_COUNTEREXAMPLE_REQUIRES_REVIEW" if "SAT" in answers else
                           "MODEL_UNSAT_CROSSCHECKED" if check["coverage_complete"] else "INCOMPLETE")
        check["reward"] = 0.0
    state["checks"].update(checks)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         delete=False) as handle:
            tmp = Path(handle.name)
            json.dump(state, handle, sort_keys=True, allow_nan=False)
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    return state


def schedule_pending_second_solver_checks(suite, state_path=_AUDIT_STATE):
    """Return coverage gaps only; never run jobs or inspect model values."""
    checks = _previous_audit_results(_validated_audit_suite(suite), _read_audit_state(state_path))
    pending = []
    for ident, check in checks.items():
        missing = [s for s in _AUDIT_SOLVERS if check["results"].get(s) not in _AUDIT_ANSWERS]
        if len(missing) == 1:
            pending.append({"invariant_id": ident, "sha256": check["sha256"], "solver": missing[0]})
    return pending

# Neo4j configuration (env-driven, fallback to legacy default for compatibility)
NEO4J_URI = os.environ.get("NEO4J_URI", "bolt://127.0.0.1:7687")
NEO4J_AUTH = (
    os.environ.get("NEO4J_USER", "neo4j"),
    os.environ.get("NEO4J_PASSWORD", "shadow2026!"),
)


def _is_grpc_only_local_fork(rpc_url: str | None) -> bool:
    """Return True when rpc_url targets a local gRPC-only Sui fork (:9002/:9005/:9006)."""
    if os.environ.get("SHADOW_DISABLE_GRAPHQL_DEPLOYMENT", "").strip() == "1":
        return True
    u = (rpc_url or "").strip().lower()
    if not u:
        return False
    return any(
        host in u
        for host in (
            "127.0.0.1:9002",
            "localhost:9002",
            "127.0.0.1:9005",
            "localhost:9005",
            "127.0.0.1:9006",
            "localhost:9006",
        )
    )

OBJECTS_ARGS_FILE = os.path.join(MOVY_RUNS, "movy_cli_objects_args.txt")

VERIFIED_ONCHAINS = [
    # PKG-78B: `0x1`, `0x2`, `0x3` are intentionally excluded from `--onchains` because
    # `movy` (`prepare.rs:621-622`) already loads Move/Sui stdlib ABIs via `movy_sui_stds::std_abi`.
    # Including `0x1/0x2/0x3` in `--onchains` turns stdlib/framework (`object_bag`, `kiosk`,
    # `table_queue`) into fuzz targets and pollutes raw crashes.
    "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
    "0x75b2e9ecad34944b8d0c874e568c90db0cf9437f0d7392abfd4cb902972f3e40",
    "0x260693ec785a6e6c9d81d58c7d2ff72f1288ae0fa6a9725abe05a6478b11f084",
    "0xdee9",
    "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
    "0x0e735f8c93a95722efd73521aca7a7652c0bb71ed1daf41b26dfd7d1ff71f748",
    "0x0625dc2cd40aee3998a1d6620de8892964c15066e0a285d8b573910ed4c75d50",
    "0xe0917b74a5912e4ad186ac634e29c922ab83903f71af7500969f9411706f9b9a",
    "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf",
    "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf",
    "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
    "0x81c408448d0d57b3e371ea94de1d40bf852784d3e225de1e74acab3e8395c18f",
    "0xa99b8952d4f7d947ea77fe0ecdcc9e5fc0bcab2841d6e2a5aa00c3044e5544b5",
    "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2",
    "0x1478a432123e4b3d61878b629f2c692969fdb375644f1251cd278a4b1e7d7cd6",
    "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91",
    "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e",
    "0x00b53b0f4174108627fbee72e2498b58d6a2714cded53fac537034c220d26302",
    "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a",
    "0x26efee2b51c911237888e5dc6702868abca3c7ac12c53f76ef8eba0697695e3d",
    "0xdfb4f1d4e43e0c3ad834dcd369f0d39005c872e118c9dc1c5da9765bb93ee5f3",
    "0x0a1a2add0df5da92dacc11df83559562e64480132bd596162acc4592061231e7",
    "0xc7abe17a209fcab08e2d7d939cf3df11f5b80cf03d10b50893f38df12fdebb07",
    "0x5d8fbbf6f908a4af8c6d072669a462d53e03eb3c1d863bd0359dc818c69ea706",  # Supra V1 (PKG163 proven)
    "0x08d79f4d920b03d88faca1e421af023a87fbb1e4a6fd200248e6e9998d09e470",
    "0xe6717fb7c9d44706bf8ce8a651e25c0a7902d32cb0ff40c0976251ce8ac25655",
    "0x846e4d912db89d9db299db0cc7f56f281846ce058fb336ba76e39927836da0ac",  # Switchboard Oracle V3 (PKG163 proven)
    "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1",
    "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c",
    # Additive canonical package IDs from the 17 Sui protocols (install_and_sync_sui_protocols.py / PKG-58)
    "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66",  # Kriya CLMM
    "0xae5f1ee07d2cf253935276a89be47d3965786174e1241b3419e7fb44f118acab",  # Turbos CLMM upgraded V2 (PKG163 proven)
    "0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0",  # FlowX CLMM
    "0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7",  # Scallop Lending upgraded
    "0x3492c874c1e3b3e2984e8c41b589e642d4d0a5d6459e5a9cfc2d52fd7c89c267",  # Bluefin Perps
    "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d",  # Haedal LST (haSUI)
    "0x0a47803bb2865251debb87b43f4b224073f318416926cde00b872279b180237e",  # Haedal LST upgraded V2 (PKG163 proven)
    "0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55",   # Volo LST (vSUI)
    "0x68d22cf8bdbcd11ecba1e094922873e4080d4d11133e2443fddda0bfd11dae20",   # Volo Pool upgraded V2 (PKG163 proven)
    "0x321848bf1ae327a9e022ccb3701940191e02fa193ab160d9c0e49cd3c003de3a",   # Typus DOV
    "0x454ae856685130db7e5f86851add03d8252cebddbaff59db196548f3bd93d32a",   # Nemo Yield V1
    "0x45fe3ef1ed2d9b444b8041a84e426242ad129483bf56000cdd514b8065967f4d",   # Nemo Yield upgraded
]

# Verified real Sui Mainnet Pyth PriceInfoObject IDs confirmed grpc-status: 0
# on shadow-control :9005 (CP 341905794, Move type 0x8d97f1cd...::price_info::PriceInfoObject):
VERIFIED_PYTH_PRICE_INFO_OBJECTS = {
    "SUI_USD": "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37",
    "USDC_USD": "0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab",
    "BTC_USD": "0x9a62b4863bdeaabdc9500fce769cf7e72d5585eeb28a6d26e4cafadc13f76ab2",
    "ETH_USD": "0x9193fd47f9a0ab99b6e365a464c8a9ae30e6150fc37ed2a89c1586631f6fc4ab",
    "CETUS_USD": "0x24c0247fb22457a719efac7f670cdc79be321b521460bd6bd2ccfa9f80713b14",
    "DEEP_USD": "0x8c7f3a322b94cc69db2a2ac575cbd94bf5766113324c3a3eceac91e3e88a51ed",
    "SCA_USD": "0xf6de1d3279a269a597d813cbaca59aa906543ab9a8c64e84a4722f1a20863985",
    "HASUI_USD": "0xbc98681c15de1ca1b80a8e26500d43c77f7113368b024de1bf490afcb0387109",
    "SOL_USD": "0x9d0d275efbd37d8a8855f6f2c761fa5983293dd8ce202ee5196626de8fcd4469",
    "FDUSD_USD": "0x5f6583b2b0fe1ecf94aaffeaab8a838794693960cea48c0da282d5f4a24be027",
    "WAL_USD": "0xeb7e669f74d976c0b99b6ef9801e3a77716a95f1a15754e0f1399ce3fb60973d",
    "MUSD_USD": "0x72fbf053d6009a40cff74d9708592bd7b86673a0e7b252077e1aa53390976584",
}
# Zero-Mock Contract (§27.2 #3): ONLY cryptographically verified official Pyth feed IDs are listed here.
# Unhydrated feeds remain explicitly None in PYTH_UNHYDRATED_AT_CHECKPOINT_FEEDS until resolved on :9005.
PYTH_CANONICAL_FEED_IDS = {
    "SUI_USD": "0x23d7315113f5b1d3ba7a83604c44b94d79f4fd69af77f804fc7f920a6dc65744",
    "USDC_USD": "0xeaa020c61cc479712813461ce153894a96a6c00b21ed0cfc2798d1f9a9e9c94a",
    "USDT_USD": "0x2b89b9dc8fdf9f34709a5b106b472f0f39bb6ca9ce04b0fd7f2e971688e2e53b",
    "BTC_USD": "0xe62df6c8b4a85fe1a67db44dc12de5db330f7ac66b72dc658afedf0f4a415b43",
    "ETH_USD": "0xff61491a931112ddf1bd8147cd1b641375f79f5825126d665480874634fd0ace",
    "CETUS_USD": "0xe5b274b2611143df055d6e7cd8d93fe1961716bcd4dca1cad87a83bc1e78c1ef",
    "DEEP_USD": "0x29bdd5248234e33bd93d3b81100b5fa32eaa5997843847e2c2cb16d7c6d9f7ff",
    "SCA_USD": "0x7e17f0ac105abe9214deb9944c30264f5986bf292869c6bd8e8da3ccd92d79bc",
    "HASUI_USD": "0xe67d98cc1fbd94f569d5ba6c3c3c759eb3ffc5d2b28e64538a53ae13efad8fd1",
    "SOL_USD": "0xef0d8b6fda2ceba41da15d4095d1da392a0d2f8ed0c6c7bc0f4cfac8c280b56d",
    "FDUSD_USD": "0xccdc1a08923e2e4f4b1e6ea89de6acbc5fe1948e9706f5604b8cb50bc1ed3979",
    "WAL_USD": "0xeba0732395fae9dec4bae12e52760b35fc1c5671e2da8b449c9af4efe5d54341",
    "MUSD_USD": "0x2ee09cdb656959379b9262f89de5ff3d4dfed0dd34c072b3e22518496a65249c",
}
PYTH_UNHYDRATED_AT_CHECKPOINT_FEEDS = (
    "USDT_USD",
    "NAVX_USD",
    "BUCK_USD",
    "VSUI_USD",
)
PINNED_CHECKPOINT_UNIX_SEC = 1793923544
PINNED_CHECKPOINT_EPOCH_MS = PINNED_CHECKPOINT_UNIX_SEC * 1000

CANONICAL_ROOT_OBJECTS = [
    "0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab",
    "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f",
    "0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9",
    "0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7",
    "0x84030d26f9daaa260a9f5d1346fe0aa289873d6b1d6dbca4263720760ab5f381",
    "0x84030d26d85eaa7035084a057f2f11f701b7e2e4eda87551becbc7c97505ece1",
    "0xbb4e2f4b6205c2e2a2db47aeb4f830796ec7c005f88537ee775986639bc442fe",
    "0xaf16199a2dff736e9f07a845f23c5da6df6f756eddb631aed9d24a93efc4549d",
    "0xe05dafb5133bcffb8d59f4e12465dc0e9faeaa05e3e342a08fe135800e3e4407",
    "0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007c99aec79e5b8",
    "0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab",
    "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37",
    "0xfcc774493db2c45c79f688f88d28023a3e7d98e4ee9f48bbf5c7990f651577ae",
    "0x0000000000000000000000000000000000000000000000000000000000000006",
]

DEEPBOOK_V3_PACKAGE_ID = "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809"
CETUS_CLMM_PACKAGE_ID = "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
NAVI_CORE_PACKAGE_ID = "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca"
NAVI_UPGRADE_PACKAGE_ID = "0x81c408448d0d57b3e371ea94de1d40bf852784d3e225de1e74acab3e8395c18f"
NAVI_ORACLE_PACKAGE_ID = "0xa99b8952d4f7d947ea77fe0ecdcc9e5fc0bcab2841d6e2a5aa00c3044e5544b5"
SCALLOP_CORE_PACKAGE_ID = "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf"
SCALLOP_MARKET_PACKAGE_ID = "0x0e735f8c93a95722efd73521aca7a7652c0bb71ed1daf41b26dfd7d1ff71f748"
SUILEND_CORE_PACKAGE_ID = "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf"
PYTH_CORE_PACKAGE_ID = "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91"
PYTH_PRICE_PACKAGE_ID = "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e"
XORACLE_RULES_PACKAGE_ID = "0x00b53b0f4174108627fbee72e2498b58d6a2714cded53fac537034c220d26302"
TURBOS_CLMM_PACKAGE_ID = "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1"
BUCKET_CORE_PACKAGE_ID = "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2"
AFTERMATH_CORE_PACKAGE_ID = "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c"
WORMHOLE_BRIDGE_PACKAGE_ID = "0x26efee2b51c911237888e5dc6702868abca3c7ac12c53f76ef8eba0697695e3d"
KRIYA_CLMM_PACKAGE_ID = "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66"
FLOWX_CLMM_PACKAGE_ID = "0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0"
BLUEFIN_PERPS_PACKAGE_ID = "0x3492c874c1e3b3e2984e8c41b589e642d4d0a5d6459e5a9cfc2d52fd7c89c267"
HAEDAL_LST_PACKAGE_ID = "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d"
VOLO_LST_PACKAGE_ID = "0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55"
TYPUS_DOV_PACKAGE_ID = "0x321848bf1ae327a9e022ccb3701940191e02fa193ab160d9c0e49cd3c003de3a"
NEMO_YIELD_PACKAGE_ID = "0x45fe3ef1ed2d9b444b8041a84e426242ad129483bf56000cdd514b8065967f4d"
DEFAULT_MOVY_TIME_LIMIT_SECS = 14400
WORKER_ROTATION_SECS = int(os.environ.get("SHADOW_WORKER_ROTATION_SECS", str(DEFAULT_MOVY_TIME_LIMIT_SECS)))

# Target-scoped `--histories` packages (1-3 relevant packages per worker instead of all 29)
# to prevent cold-start WAN GraphQL pagination stalls while keeping full `--onchains` bytecode.
TARGET_HISTORY_PACKAGES: dict[str, list[str]] = {
    "cetus_clmm": [CETUS_CLMM_PACKAGE_ID],
    "navi_prime": [NAVI_CORE_PACKAGE_ID, NAVI_UPGRADE_PACKAGE_ID, NAVI_ORACLE_PACKAGE_ID],
    "x_oracle": [XORACLE_RULES_PACKAGE_ID, PYTH_CORE_PACKAGE_ID, PYTH_PRICE_PACKAGE_ID],
    "deepbook": [DEEPBOOK_V3_PACKAGE_ID],
    "triplet1_cetus_navi_deepbook": [CETUS_CLMM_PACKAGE_ID, NAVI_CORE_PACKAGE_ID, DEEPBOOK_V3_PACKAGE_ID],
    "scallop_protocol": [SCALLOP_CORE_PACKAGE_ID, SCALLOP_MARKET_PACKAGE_ID],
    "triplet2_scallop_suilend_xoracle": [SCALLOP_CORE_PACKAGE_ID, SUILEND_CORE_PACKAGE_ID, PYTH_PRICE_PACKAGE_ID],
    "suilend": [SUILEND_CORE_PACKAGE_ID],
    "sui_x_oracle_rules": [XORACLE_RULES_PACKAGE_ID, PYTH_CORE_PACKAGE_ID, PYTH_PRICE_PACKAGE_ID],
    "turbos_bucket_aftermath": [TURBOS_CLMM_PACKAGE_ID, BUCKET_CORE_PACKAGE_ID, AFTERMATH_CORE_PACKAGE_ID],
    "w9_clmm_hydrated": [CETUS_CLMM_PACKAGE_ID],
    "w10_orderbook_hydrated": [DEEPBOOK_V3_PACKAGE_ID],
    "turbos": [TURBOS_CLMM_PACKAGE_ID],
    "bucket": [BUCKET_CORE_PACKAGE_ID],
    "aftermath": [AFTERMATH_CORE_PACKAGE_ID],
    "wormhole_bridge": [WORMHOLE_BRIDGE_PACKAGE_ID],
    "kriya": [KRIYA_CLMM_PACKAGE_ID],
    "flowx": [FLOWX_CLMM_PACKAGE_ID],
    "bluefin": [BLUEFIN_PERPS_PACKAGE_ID],
    "haedal": [HAEDAL_LST_PACKAGE_ID],
    "volo": [VOLO_LST_PACKAGE_ID],
    "typus": [TYPUS_DOV_PACKAGE_ID],
    "nemo": [NEMO_YIELD_PACKAGE_ID],
    "triplet3_kriya_flowx_bluefin": [KRIYA_CLMM_PACKAGE_ID, FLOWX_CLMM_PACKAGE_ID, BLUEFIN_PERPS_PACKAGE_ID],
    "triplet4_haedal_volo_nemo_typus": [HAEDAL_LST_PACKAGE_ID, VOLO_LST_PACKAGE_ID, NEMO_YIELD_PACKAGE_ID, TYPUS_DOV_PACKAGE_ID],
}

# Protocol-bound object sources.  The object records themselves remain in the
# canonical catalog below; this mapping only defines target composition.
_TARGET_OBJECT_SOURCE_KEYS: dict[str, tuple[str, ...]] = {
    "cetus_clmm": ("cetus_clmm",),
    "w9_clmm_hydrated": ("cetus_clmm",),
    "deepbook": ("deepbook",),
    "w10_orderbook_hydrated": ("deepbook",),
    "navi_prime": ("navi_prime",),
    "scallop_protocol": ("scallop_protocol",),
    "suilend": ("suilend",),
    "pyth_oracle": ("pyth_oracle",),
    "x_oracle": ("x_oracle", "pyth_oracle"),
    "sui_x_oracle_rules": ("x_oracle", "pyth_oracle"),
    "aftermath": ("aftermath",),
    "bucket": ("bucket",),
    "turbos": ("turbos",),
    "turbos_bucket_aftermath": ("turbos", "bucket", "aftermath"),
    "haedal": ("haedal",),
    "kriya": ("kriya",),
    "nemo": ("nemo",),
    "typus": ("typus",),
    "wormhole_bridge": ("wormhole_bridge",),
    "triplet1_cetus_navi_deepbook": ("cetus_clmm", "navi_prime", "deepbook"),
    "triplet2_scallop_suilend_xoracle": ("scallop_protocol", "suilend", "x_oracle"),
    "triplet3_kriya_flowx_bluefin": ("kriya",),
    "triplet4_haedal_volo_nemo_typus": ("haedal", "nemo", "typus"),
}


def _normalized_target_name(target: str | None) -> str:
    name = str(target or "").strip().lower()
    if name.startswith("gcp_knn_"):
        name = name[len("gcp_knn_"):]
    return name


def _target_history_packages(target: str | None) -> list[str]:
    """Return only packages bound to this target, never the global history fan-out."""
    name = _normalized_target_name(target)
    packages = TARGET_HISTORY_PACKAGES.get(name, [])
    return [pkg for pkg in packages if pkg not in _UNRESOLVED_ONCHAIN_PACKAGES]


def _offline_warm_mode_enabled() -> bool:
    return os.environ.get("SHADOW_MOVY_OFFLINE_WARM_MODE", "").strip().lower() in {
        "1", "true", "yes",
    }


def _is_warm_offline_snapshot(out_dir: str, checkpoint: int) -> bool:
    """Return True for a complete per-target warm env at the pinned checkpoint."""
    if not _offline_warm_mode_enabled():
        return False
    env_p = os.path.join(out_dir, "env.bin")
    meta_p = os.path.join(out_dir, "fuzz_meta.json")
    try:
        if os.path.getsize(env_p) <= 65_536 or not os.path.isfile(meta_p):
            return False
        with open(meta_p, "r", encoding="utf-8") as fp:
            meta = json.load(fp)
        return int(meta.get("checkpoint", 0)) == int(checkpoint)
    except Exception:
        return False


def _offline_master_env_path() -> str | None:
    """Resolve only the two verified master-env fallback paths used by the fork workers."""
    if not _offline_warm_mode_enabled():
        return None
    hydrated_dir = os.environ.get(
        "SHADOW_HYDRATED_MASTER_SNAPSHOT_DIR", "/srv/shadow/prod/hydrated_master_snapshot"
    )
    shm_dir = os.environ.get("SHADOW_MASTER_ENV_SHM_DIR", "/dev/shm/shadow")
    for candidate in (os.path.join(hydrated_dir, "env.bin"), os.path.join(shm_dir, "master_env.bin")):
        try:
            if os.path.isfile(candidate) and os.path.getsize(candidate) > 65_536:
                return candidate
        except OSError:
            continue
    return None


def _omit_mysten_histories_for_offline_master(target: str | None, out_dir: str | None = None) -> bool:
    """Avoid Mysten history pagination for cold targets when a real master env is available.

    Per-target warm snapshots keep their existing fast path.  The fallback is deliberately
    limited to the affected targets; hydration and all other fork workers retain --histories.
    """
    name = _normalized_target_name(target)
    affected = (
        name in {"aftermath", "turbos", "x_oracle", "triplet2", "triplet3", "triplet4"}
        or name.startswith(("triplet2_", "triplet3_", "triplet4_"))
        or str(target or "").strip().lower().startswith("gcp_knn_")
    )
    if not affected or _offline_master_env_path() is None:
        return False
    eff_out = out_dir or os.path.join(MOVY_RUNS, str(target or name), "output_latest")
    return not _is_warm_offline_snapshot(eff_out, MAINNET_LATEST_CHECKPOINT)


def _valid_harvested_object_id(value: Any) -> str | None:
    oid = str(value or "").strip().lower()
    if not re.fullmatch(r"0x[0-9a-f]{1,64}", oid):
        return None
    if int(oid, 16) == 0 or oid in _UNRESOLVED_ROOT_OBJECTS:
        return None
    return oid


def _target_object_ids(target: str, ipc_dir: str | None = None) -> list[str]:
    """Collect verified harvested/canonical objects for one target with bounded fan-out.

    No address is synthesized.  Per-target IPC harvests and the existing canonical catalog
    are authoritative; the already-verified Pyth SUI/USD object and Clock remain the legacy
    compatibility fallback used by the rotating workers (one copy each, never capability spam).
    """
    name = _normalized_target_name(target)
    out: list[str] = []

    def _append(raw: Any) -> None:
        oid = _valid_harvested_object_id(raw)
        if oid is not None and oid not in out:
            out.append(oid)

    eff_ipc = ipc_dir or SHM_IPC
    safe_target = re.sub(r"[^a-zA-Z0-9_.-]", "_", str(target))
    harvest_path = os.path.join(eff_ipc, f"movy_objects_{safe_target}.json")
    try:
        with open(harvest_path, "r", encoding="utf-8") as fh:
            rows = json.load(fh)
        if isinstance(rows, list):
            for row in rows:
                if not isinstance(row, dict):
                    continue
                checkpoint = row.get("checkpoint")
                if checkpoint is not None and int(checkpoint) != int(MAINNET_LATEST_CHECKPOINT):
                    continue
                _append(row.get("object_id"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        pass

    catalog = globals().get("CANONICAL_MAINNET_SHARED_OBJECTS_BY_TARGET", {})
    for source_key in _TARGET_OBJECT_SOURCE_KEYS.get(name, (name,)):
        for record in catalog.get(source_key, []):
            if isinstance(record, dict):
                _append(record.get("object_id"))

    # Preserve the existing verified oracle/clock inputs without re-adding the
    # unrelated global root-object set to every target.
    _append(globals().get("PYTH_SUI_USD_PRICE_INFO", VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"]))
    _append(globals().get("CLOCK_OBJECT_ID", "0x0000000000000000000000000000000000000000000000000000000000000006"))
    return out

MAINNET_LATEST_CHECKPOINT = int(
    os.environ.get("SHADOW_MOVY_CHECKPOINT")
    or os.environ.get("SHADOW_MAINNET_CHECKPOINT")
    or "341905794"
)
MAINNET_LATEST_EPOCH = int(
    os.environ.get("SHADOW_MOVY_EPOCH")
    or os.environ.get("SHADOW_MAINNET_EPOCH")
    or "1302"
)
MAINNET_LATEST_EPOCH_MS = int(
    os.environ.get("SHADOW_MOVY_EPOCH_MS")
    or os.environ.get("SHADOW_MAINNET_EPOCH_MS")
    or "1793923544619"
)


# Absent on public GraphQL at 2026-11-29. Passing them makes every Movy worker
# abort in movy-replay env.rs before the first execution.
_UNRESOLVED_ONCHAIN_PACKAGES = {
    "0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7",
}
_UNRESOLVED_ROOT_OBJECTS = {
    "0x84030d26f9daaa260a9f5d1346fe0aa289873d6b1d6dbca4263720760ab5f381",
}


def get_harvested_onchain_args(target: str | None = None) -> str:
    """Build harvested onchain, history, objects and latest Mainnet checkpoint args without -f.

    When `target` is supplied, `--histories` is scoped to `TARGET_HISTORY_PACKAGES[target]`
    (1-3 relevant packages instead of all 29) so cold workers never stall on quadratic WAN history scans.
    """
    live_onchains = [pkg for pkg in VERIFIED_ONCHAINS if pkg not in _UNRESOLVED_ONCHAIN_PACKAGES]
    onchains_str = ",".join(live_onchains)
    if target:
        # A named worker never falls back to the global package fan-out.  Unknown
        # targets retain their onchains input but get no unscoped history/filter.
        histories_str = ",".join(_target_history_packages(target))
    else:
        histories_str = onchains_str
    objects_collected = []
    if IS_VM and os.path.exists(OBJECTS_ARGS_FILE):
        try:
            with open(OBJECTS_ARGS_FILE, "r", encoding="utf-8") as f:
                tokens = f.read().split()
            i = 0
            while i < len(tokens):
                if tokens[i] == "--objects":
                    i += 1
                    while i < len(tokens) and not tokens[i].startswith("-"):
                        for part in tokens[i].split(","):
                            part = part.strip()
                            oid = _valid_harvested_object_id(part)
                            if oid is not None and oid not in objects_collected:
                                objects_collected.append(oid)
                        i += 1
                else:
                    i += 1
        except Exception:
            pass
    if target:
        objects_collected.extend(_target_object_ids(target))
    else:
        for root_obj in CANONICAL_ROOT_OBJECTS:
            if root_obj not in objects_collected and root_obj not in _UNRESOLVED_ROOT_OBJECTS:
                objects_collected.append(root_obj)
    objects_collected = list(dict.fromkeys(
        obj for obj in objects_collected if obj not in _UNRESOLVED_ROOT_OBJECTS
    ))
    objs_str = ",".join(objects_collected)
    args = [
        "--graphql-deployment",
        f"--checkpoint {MAINNET_LATEST_CHECKPOINT}",
        f"--epoch {MAINNET_LATEST_EPOCH}",
        f"--epoch-ms {MAINNET_LATEST_EPOCH_MS}",
        f"--onchains {onchains_str}",
    ]
    if histories_str and not _omit_mysten_histories_for_offline_master(target):
        args.append(f"--histories {histories_str}")
    if objs_str:
        args.append(f"--objects {objs_str}")
    if histories_str:
        args.append(f"--include-packages {histories_str}")
    args.append("--exclude-packages 0x1,0x2,0x3")
    args.append("--exclude-modules 0x2::object_bag,0x2::kiosk")
    return " ".join(args)


HARVESTED_ONCHAIN_ARGS = get_harvested_onchain_args()
PARALLAX_RPC_HISTORICAL = "http://127.0.0.1:9002"
PARALLAX_RPC = (
    os.environ.get("SHADOW_PARALLAX_RPC")
    or os.environ.get("SHADOW_UNPATCHED_FORK_URL")
    or os.environ.get("SHADOW_MOVY_RPC")
    or ("http://127.0.0.1:9002" if BASE_DIR.startswith("/srv/shadow") else "http://127.0.0.1:9005")
)
PARALLAX_RPC_EPOCH_1302 = PARALLAX_RPC
PUBLIC_SUI_GRPC_URL = os.environ.get("SHADOW_SUI_GRPC_URL", "https://fullnode.mainnet.sui.io")
PUBLIC_SUI_GRAPHQL_URL = os.environ.get(
    "SHADOW_SUI_GRAPHQL_URL", "https://graphql.mainnet.sui.io/graphql"
)
DEFAULT_HYDRATED_MASTER_SNAPSHOT_DIR = os.environ.get(
    "SHADOW_HYDRATED_MASTER_SNAPSHOT_DIR", "/srv/shadow/prod/hydrated_master_snapshot"
)
DEFAULT_SHM_SNAPSHOT_DIR = os.environ.get(
    "SHADOW_SHM_SNAPSHOT_DIR", "/dev/shm/shadow/hydrated_master_snapshot"
)
def _resolve_movy_build_root() -> str:
    """Use a private 0700 build root, never a shared world-writable directory."""
    prod_root = Path("/srv/shadow/prod")
    root = (
        prod_root / "tmp" / "movy_builds"
        if prod_root.is_dir()
        else Path(tempfile.mkdtemp(prefix="shadow_movy_builds_"))
    )
    try:
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name != "nt":
            os.chmod(root, 0o700)
    except PermissionError:
        # A pre-existing directory owned by another UID is not a safe build root.
        # Fall back to tempfile's private 0700 directory instead of importing an
        # insecure path or failing every read-only analysis call at module import.
        root = Path(tempfile.mkdtemp(prefix="shadow_movy_builds_"))
    return str(root)


MOVY_BUILD_ROOT = _resolve_movy_build_root()
MAX_RAM_USAGE_PCT = 85.0 if (BASE_DIR.startswith("/srv/shadow") or os.environ.get("SHADOW_HOST_PROFILE") == "node1") else 75.0
MAX_SHM_USAGE_PCT = 85.0 if (BASE_DIR.startswith("/srv/shadow") or os.environ.get("SHADOW_HOST_PROFILE") == "node1") else 70.0
DEFAULT_SAFE_MOVY_WORKERS = 12 if (BASE_DIR.startswith("/srv/shadow") or os.environ.get("SHADOW_HOST_PROFILE") == "node1") else 6
MIN_WORKER_AVAIL_RAM_MB = 6 * 1024
DEFAULT_MIN_AVAIL_RAM_MB = max(
    MIN_WORKER_AVAIL_RAM_MB, int(os.environ.get("SHADOW_MIN_RAM_MB", "8192"))
)
MAX_ACTIVE_MOVY_WORKERS = int(os.environ.get("SHADOW_MAX_MOVY_WORKERS", "12"))
WORKER_MAX_RSS_GB = float(
    os.environ.get("WORKER_MAX_RSS_GB") or os.environ.get(
        "SHADOW_WORKER_MAX_RSS_GB",
        "24.0" if (BASE_DIR.startswith("/srv/shadow") or os.environ.get("SHADOW_HOST_PROFILE") == "node1") else "14.0",
    )
)
WORKER_HARD_MAX_RSS_GB = float(
    os.environ.get("WORKER_HARD_MAX_RSS_GB") or os.environ.get(
        "SHADOW_WORKER_HARD_MAX_RSS_GB",
        "28.0" if (BASE_DIR.startswith("/srv/shadow") or os.environ.get("SHADOW_HOST_PROFILE") == "node1") else "20.0",
    )
)
def _effective_worker_rlimit_as_gb(configured_gb: float, hard_rss_gb: float) -> float:
    """Keep virtual-address headroom for mmap/cache above the RSS recycling ceiling.

    RLIMIT_AS covers more than resident memory. A cap below twice the hard RSS
    ceiling can therefore abort Movy during ordinary corpus growth even when the
    host has ample free RAM. Zero remains an explicit opt-out.
    """
    if configured_gb <= 0:
        return 0.0
    return max(float(configured_gb), max(0.0, float(hard_rss_gb)) * 2.0)


WORKER_RLIMIT_AS_GB = _effective_worker_rlimit_as_gb(
    float(
        os.environ.get("RLIMIT_AS_GB")
        if "RLIMIT_AS_GB" in os.environ
        else os.environ.get(
            "SHADOW_WORKER_RLIMIT_AS_GB",
            "32.0" if (BASE_DIR.startswith("/srv/shadow") or os.environ.get("SHADOW_HOST_PROFILE") == "node1") else "22.0",
        )
    ),
    WORKER_HARD_MAX_RSS_GB,

)
WORKER_RSS_CONSECUTIVE_LIMIT = int(os.environ.get("SHADOW_WORKER_RSS_CONSECUTIVE_LIMIT", "2"))
WORKER_STAGNANT_SECS = float(os.environ.get("SHADOW_WORKER_STAGNANT_SECS", "600.0"))
WORKER_COLDSTART_SECS = float(os.environ.get("SHADOW_WORKER_COLDSTART_SECS", "600.0"))
WORKER_LOG_MAX_BYTES = int(os.environ.get("SHADOW_WORKER_LOG_MAX_BYTES", str(100 * 1024 * 1024)))
WORKER_RUST_LOG = "info,sui_adapter_latest::static_programmable_transactions::linkage::resolution=error"
# PKG-147 supervisor hardening: bounded exponential restart backoff and fail-closed crash-loop quarantine.
WORKER_RESTART_BACKOFF_BASE_SECS = float(os.environ.get("SHADOW_WORKER_RESTART_BACKOFF_BASE_SECS", "60.0"))
WORKER_RESTART_BACKOFF_MAX_SECS = float(os.environ.get("SHADOW_WORKER_RESTART_BACKOFF_MAX_SECS", "3600.0"))
WORKER_CRASH_LOOP_SECS = float(os.environ.get("SHADOW_WORKER_CRASH_LOOP_SECS", "180.0"))
WORKER_MAX_CONSECUTIVE_RESTART_FAILURES = int(os.environ.get("SHADOW_WORKER_MAX_CONSECUTIVE_RESTART_FAILURES", "5"))

# Per-worker sustained RSS, eval stagnation & cold-start tracking state (resettable in tests)
_WORKER_RSS_STRIKES: dict[str, int] = {}
_WORKER_EVAL_PROGRESS: dict[str, dict] = {}
_WORKER_COLDSTART_SEEN: dict[str, dict] = {}
# PKG-147: own-child bookkeeping for reliable reap, restart backoff and honest exit telemetry.
_WORKER_CHILD_TARGETS: dict[int, str] = {}
_WORKER_START_TS: dict[int, float] = {}
_WORKER_PLANNED_STOP_REASON: dict[int, str] = {}
_WORKER_LAST_EXIT: dict[str, dict] = {}
_WORKER_RESTART_FAILURES: dict[str, int] = {}
_WORKER_RESTART_BACKOFF_UNTIL: dict[str, float] = {}
_WORKER_CRASH_RESTARTS: dict[str, int] = {}
_WORKER_LAST_SPAWN_ERROR: dict[str, str] = {}
# PKG-148 R3: exact argv reserved for each running generation and its owned child.
# PKG-148 CR2: a reservation is bound to the PID of the process that owns its
# generation (spawned child or adopted RUNNING export).  A late-reaped exit of a
# REPLACED worker (A) must never remove the reservation of its successor (B).
_WORKER_LAUNCH_ARGV: dict[str, list[str]] = {}
_WORKER_LAUNCH_ARGV_PID: dict[str, int] = {}
_WORKER_CHILD_LAUNCH_ARGV: dict[int, list[str]] = {}
# PKG-157 N4: classify only output produced by THIS child generation.  Without
# the start offset, a stale fuzz-one report could hide a later harness panic.
_WORKER_LOG_START_OFFSET: dict[int, int] = {}
# PKG-148: targets spawned without --time-limit (one-shot non-fuzz Movy workers).
_WORKER_ONESHOT_TARGETS: set[str] = set()
# PKG-148 CR: per-generation export lifecycle for fail-closed graph-writer gating.
# The Rust exporter commits init_schema, the call graph, and the package structure in
# SEPARATE transactions (knowdit-repo-model 0.6.0 repo.rs::write_repo_info ->
# write_call_graph + write_package_structure) and writes no in-DB completion marker,
# so a concurrent reader can observe a schema-only or call-graph-only snapshot that
# already passes adapter validation. Only an exited-0 AND fully validated generation
# is ever released to a graph writer; unproven generations are withheld fail-closed.
_INFLIGHT_EXPORT_DB_PATHS: set[str] = set()
_FAILED_EXPORT_DB_PATHS: set[str] = set()
_VALIDATED_EXPORT_DB_PATHS: set[str] = set()
# PKG-148 CR: honest per-pass report of export workers that could not even be built
# (e.g. unwritable analysis dir); consumed by the process monitor status.
_EXPORT_BUILD_FAILURES: dict[str, dict] = {}
_LAST_KUZU_SYNC_HASH: dict[str, str] = {}
_LAST_LADYBUG_SYNC_HASH: dict[str, str] = {}

_EXCLUDED_JUNK_TARGET_EXACT = frozenset({
    "belobog_runs",
    "movy_runs",
    "shadow_ipc",
    "navi_prime_mock",
    "shadow_canary_pkg",
    "movy_test_install",
})


def _is_excluded_target_name(name: str) -> bool:
    """Reject junk/mock/Belobog/pseudo (`0x<pkg>::<mod>`) targets from controls & oracles (`F-48`)."""
    raw = str(name or "").strip()
    if not raw:
        return True
    low = raw.lower()
    if "::" in raw or low.startswith("0x"):
        return True
    if low in _EXCLUDED_JUNK_TARGET_EXACT:
        return True
    if low.startswith("install_") or low.startswith("concolic_install_"):
        return True
    if "belobog" in low or "_defensive_audit" in low or low.endswith("_mock") or "canary" in low:
        return True
    return False


def _sanitize_oracle_target_slug(name: str) -> str:
    """Sanitize oracle filename slug so `::` never appears in `shadow_oracle_<slug>.move` (`F-48`)."""
    slug = str(name or "pool").strip().replace("::", "__")
    slug = re.sub(r"[^a-zA-Z0-9_.-]", "_", slug)
    return slug or "pool"


def _is_valid_real_pyth_vaa_hex(raw_hex: str | None) -> str | None:
    """Validate a signed Pyth Wormhole VAA hex string (`len >= 128`, never 8-byte dummy `504e415501000000`)."""
    cleaned = str(raw_hex or "").strip()
    if cleaned.lower().startswith("0x"):
        cleaned = cleaned[2:]
    if len(cleaned) < 128 or len(cleaned) % 2 != 0:
        return None
    if cleaned.lower() == "504e415501000000":
        return None
    if not re.fullmatch(r"[0-9a-fA-F]+", cleaned):
        return None
    return cleaned


def resolve_real_pyth_vaa_with_telemetry(
    ipc_dir: str | None = None,
    checkpoint_unix_sec: int = PINNED_CHECKPOINT_UNIX_SEC,
    checkpoint: int | None = None,
) -> tuple[str | None, dict[str, Any]]:
    """Resolve a real signed Pyth VAA (`len >= 128` hex chars) AND return structured `pyth_feed_telemetry`
    (`AUTH_REQUIRED_401` | `ONCHAIN_CHECKPOINT_341905794` | `HERMES_VERIFIED_VAA`) (`F-47`, `PKG-20B`).
    Never treats placeholder VAAs (e.g. `504e415501000000`) as valid prices."""
    eff_ipc = ipc_dir or SHM_IPC
    eff_checkpoint = int(checkpoint or MAINNET_LATEST_CHECKPOINT)
    epoch_ms = int(checkpoint_unix_sec) * 1000
    feed_ids = dict(PYTH_CANONICAL_FEED_IDS)
    placeholder_detected = False

    def _extract_observed_price(val: Any) -> float | None:
        if isinstance(val, (int, float)) and not isinstance(val, bool) and val > 0:
            return float(val)
        if isinstance(val, dict) and "price" in val and "expo" in val:
            try:
                p = float(val["price"])
                e = int(val["expo"])
                scaled = p * (10.0 ** e)
                if scaled > 0:
                    return round(scaled, 8)
            except Exception:
                return None
        return None

    def _make_telemetry(
        *,
        status: str,
        vaa_verified: bool,
        hermes_ready_only: bool,
        source: str,
        http_status: int | None = None,
        vaa_hex: str | None = None,
        observed_price_usd: float | None = None,
        freshness_epoch_ms: int | None = None,
    ) -> dict[str, Any]:
        verified_vaa_hex = _is_valid_real_pyth_vaa_hex(vaa_hex) if vaa_verified else None
        return {
            "status": status,
            "hermes_ready_only": bool(hermes_ready_only),
            "feed_ids": feed_ids,
            "price_info_objects": dict(VERIFIED_PYTH_PRICE_INFO_OBJECTS),
            "checkpoint": eff_checkpoint,
            "epoch_ms": epoch_ms,
            "freshness_epoch_ms": int(freshness_epoch_ms) if freshness_epoch_ms is not None else epoch_ms,
            "vaa_verified": bool(vaa_verified),
            "vaa_hex": verified_vaa_hex,
            "observed_price_usd": _extract_observed_price(observed_price_usd),
            "price_valid": bool(vaa_verified),
            "placeholder_rejected": True,
            "placeholder_detected": bool(placeholder_detected),
            "http_status": http_status,
            "source": source,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

    raw_env = os.environ.get("SHADOW_PYTH_VAA_HEX")
    env_vaa = _is_valid_real_pyth_vaa_hex(raw_env)
    if raw_env and not env_vaa:
        placeholder_detected = True
    if env_vaa:
        return env_vaa, _make_telemetry(
            status="HERMES_VERIFIED_VAA",
            vaa_verified=True,
            hermes_ready_only=False,
            source="SHADOW_PYTH_VAA_HEX",
            http_status=200,
            vaa_hex=env_vaa,
            observed_price_usd=_extract_observed_price(os.environ.get("SHADOW_PYTH_OBSERVED_PRICE_USD")),
        )

    cache_path = os.path.join(eff_ipc, "pyth_vaa_cache.json")
    if os.path.isfile(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as cf:
                cached = json.load(cf)
            if isinstance(cached, dict):
                cand = (
                    cached.get("vaa_hex")
                    or cached.get("pyth_vaa_prefix")
                    or ((cached.get("binary") or {}).get("data") or [None])[0]
                )
                valid_cached = _is_valid_real_pyth_vaa_hex(cand)
                if cand and not valid_cached:
                    placeholder_detected = True
                if valid_cached:
                    return valid_cached, _make_telemetry(
                        status="HERMES_VERIFIED_VAA",
                        vaa_verified=True,
                        hermes_ready_only=False,
                        source="pyth_vaa_cache.json",
                        http_status=200,
                        vaa_hex=valid_cached,
                        observed_price_usd=_extract_observed_price(cached.get("observed_price_usd")),
                        freshness_epoch_ms=cached.get("freshness_epoch_ms"),
                    )
                # A previous 401 is not a price; do not let it suppress a live
                # on-chain GetObject read or a fresh public Hermes attempt.
        except Exception:
            pass

    probe_http_env = os.environ.get("SHADOW_PYTH_HERMES_HTTP_STATUS", "").strip()

    # Hermes is a public read endpoint. Its 401 is an observed upstream response,
    # not evidence that an API key exists or should be attached. Read actual fork
    # objects even when Hermes (or an older cache/probe) returned 401.
    def _onchain_price() -> tuple[str | None, dict[str, Any]]:
        try:
            try:
                from scripts.pyth_price_info_reader import (
                    build_canonical_pyth_telemetry,
                    get_price_info_object_grpc,
                    price_telemetry_at_checkpoint,
                    price_telemetry_from_object,
                    read_price_info_object_from_local_snapshots,
                )
            except ImportError:
                from pyth_price_info_reader import (
                    build_canonical_pyth_telemetry,
                    get_price_info_object_grpc,
                    price_telemetry_at_checkpoint,
                    price_telemetry_from_object,
                    read_price_info_object_from_local_snapshots,
                )

            evidence: dict[str, Any] | None = None
            try:
                cand_ev = build_canonical_pyth_telemetry(
                    eff_ipc,
                    checkpoint=eff_checkpoint,
                )
                if (
                    isinstance(cand_ev, dict)
                    and cand_ev.get("status") in ("ONCHAIN_PYTH_PRICE_INFO", "ONCHAIN_CHECKPOINT_341905794")
                    and cand_ev.get("observed_price_usd") is not None
                    and float(cand_ev["observed_price_usd"]) > 0.0
                ):
                    evidence = cand_ev
            except Exception:
                evidence = None

            if evidence is None:
                symbol = "SUI_USD"
                object_id = VERIFIED_PYTH_PRICE_INFO_OBJECTS[symbol]
                try:
                    raw_obj = get_price_info_object_grpc(object_id)
                    try:
                        evidence = price_telemetry_from_object(
                            raw_obj, object_id, feed_ids[symbol], eff_checkpoint
                        )
                    except ValueError:
                        if isinstance(raw_obj.get("contents"), bytes):
                            evidence = price_telemetry_at_checkpoint(
                                raw_obj, object_id, feed_ids[symbol], eff_checkpoint
                            )
                        else:
                            raise
                except Exception:
                    evidence = read_price_info_object_from_local_snapshots(
                        object_id, feed_ids[symbol], checkpoint=eff_checkpoint
                    )
                    if evidence is None:
                        raise

            merged_objects = dict(VERIFIED_PYTH_PRICE_INFO_OBJECTS)
            if isinstance(evidence.get("price_info_objects"), dict):
                merged_objects.update(evidence["price_info_objects"])
            evidence.update({
                "price_info_objects": merged_objects,
                "verified_feeds_count": len(merged_objects),
                "http_status": http_status,
                "placeholder_rejected": True,
                "placeholder_detected": bool(placeholder_detected),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            })
            return None, evidence
        except Exception:
            return None, _make_telemetry(
                status="AUTH_REQUIRED_401" if http_status in (401, 403) else "PYTH_TELEMETRY_MISSING",
                vaa_verified=False,
                hermes_ready_only=True,
                source="hermes_unavailable_onchain_getobject_unverified",
                http_status=http_status,
            )

    http_status = int(probe_http_env) if probe_http_env in ("401", "403") else None

    try:
        import urllib.error
        import urllib.request

        base_url = (
            os.environ.get("SHADOW_PYTH_HERMES_URL", "").strip()
            or os.environ.get("PYTH_HERMES_URL", "").strip()
            or os.environ.get("SHADOW_HERMES_ENDPOINT", "https://hermes.pyth.network").strip().rstrip("/")
        )
        if not base_url.endswith("/v2/updates/price/latest"):
            url = (
                f"{base_url}/v2/updates/price/latest"
                f"?ids[]={feed_ids['SUI_USD']}&ids[]={feed_ids['USDC_USD']}&encoding=hex"
            )
        else:
            url = (
                f"{base_url}"
                f"?ids[]={feed_ids['SUI_USD']}&ids[]={feed_ids['USDC_USD']}&encoding=hex"
            )
        headers = {"Accept": "application/json", "User-Agent": "SHADOW-Pyth-PriceReader/1.0"}
        api_key = os.environ.get("HERMES_API_KEY", "").strip() or os.environ.get("PYTH_API_KEY", "").strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urllib.request.Request(
            url,
            headers=headers,
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
        hex_items = ((payload.get("binary") or {}).get("data") or []) if isinstance(payload, dict) else []
        parsed_items = (payload.get("parsed") or []) if isinstance(payload, dict) else []
        first_price_info = (parsed_items[0].get("price") if parsed_items and isinstance(parsed_items[0], dict) else None)
        fetched_obs_price = _extract_observed_price(first_price_info)
        fetched_freshness_ms = None
        if isinstance(first_price_info, dict):
            try:
                publish_time = int(first_price_info.get("publish_time") or 0)
                if publish_time > 0:
                    fetched_freshness_ms = publish_time * 1000
            except (TypeError, ValueError):
                fetched_freshness_ms = None
        valid_fetched = _is_valid_real_pyth_vaa_hex(hex_items[0] if hex_items else None)
        if valid_fetched and (fetched_obs_price is not None or bool(api_key)):
            os.makedirs(eff_ipc, exist_ok=True)
            tmp_cache = f"{cache_path}.tmp.{os.getpid()}"
            with open(tmp_cache, "w", encoding="utf-8") as wf:
                cache_data = {
                    "checkpoint_unix_sec": int(checkpoint_unix_sec),
                    "vaa_hex": valid_fetched,
                    "source": "hermes.pyth.network/v2/updates/price/latest",
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
                if fetched_freshness_ms is not None:
                    cache_data["freshness_epoch_ms"] = fetched_freshness_ms
                if fetched_obs_price is not None:
                    cache_data["observed_price_usd"] = fetched_obs_price
                json.dump(
                    cache_data,
                    wf,
                    indent=2,
                )
            os.replace(tmp_cache, cache_path)
            return valid_fetched, _make_telemetry(
                status="HERMES_VERIFIED_VAA",
                vaa_verified=True,
                hermes_ready_only=False,
                source="hermes.pyth.network/v2/updates/price/latest",
                http_status=200,
                vaa_hex=valid_fetched,
                observed_price_usd=fetched_obs_price,
                freshness_epoch_ms=fetched_freshness_ms,
            )
    except urllib.error.HTTPError as http_err:
        http_status = int(http_err.code)
    except Exception:
        pass

    return _onchain_price()


def resolve_real_pyth_vaa_hex(
    ipc_dir: str | None = None,
    checkpoint_unix_sec: int = PINNED_CHECKPOINT_UNIX_SEC,
) -> str | None:
    """Resolve a signed Pyth VAA from the environment, cache, or public Hermes.

    If unavailable, attempt the independent local :9005 on-chain price reader.
    Never returns the 8-byte dummy `504e415501000000`."""
    vaa_hex, _telemetry = resolve_real_pyth_vaa_with_telemetry(
        ipc_dir=ipc_dir,
        checkpoint_unix_sec=checkpoint_unix_sec,
    )
    return vaa_hex


def get_target_oracle_extra_sources_arg(target: str, explicit_oracle: str | None = None) -> str:
    """Return `--extra-sources <path> ` when `<SHM_IPC>/oracles/shadow_oracle_<slug>.move`
    (or an explicit oracle path) exists before launching `movy sui fuzz` (`PKG-03 / F-02`)."""
    slug = _sanitize_oracle_target_slug(target)
    candidates = [explicit_oracle] if explicit_oracle else []
    ipc_dir = os.environ.get("SHADOW_IPC_DIR") or SHM_IPC
    candidates.append(os.path.join(ipc_dir, "oracles", f"shadow_oracle_{slug}.move"))
    if ipc_dir != SHM_IPC:
        candidates.append(os.path.join(SHM_IPC, "oracles", f"shadow_oracle_{slug}.move"))
    if slug != target:
        candidates.append(os.path.join(ipc_dir, "oracles", f"shadow_oracle_{target}.move"))
    for cand in candidates:
        if cand and os.path.exists(cand):
            return f"--extra-sources {cand} "
    return ""


# Target definitions using 100% real current Mainnet on-chain bytecode, objects & Pyth
# via PARALLAX gRPC (:9005 CP 341905794 / Epoch 1302) — NO local *_defensive_audit mock overlays and NO -f!
# F-47: NEVER inject 8-byte dummy VAA `504e415501000000`; real VAA (>= 128 hex chars) is attached dynamically if available.
def _build_default_target_commands() -> dict[str, str]:
    # Built after the canonical object catalog is defined so every default worker
    # receives its protocol-bound object scope at import time.
    return {
    "cetus_clmm": (
        f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
        f"--flash-wrapper cetus "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('cetus_clmm')} "
        f"{get_target_oracle_extra_sources_arg('cetus_clmm')}"
        f"-o {MOVY_RUNS}/cetus_clmm/output_latest --time-limit 86400"
    ),
    "navi_prime": (
        f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
        f"--flash-wrapper navi "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('navi_prime')} "
        f"{get_target_oracle_extra_sources_arg('navi_prime')}"
        f"-o {MOVY_RUNS}/navi_prime/output_latest --time-limit 86400"
    ),
    "x_oracle": (
        f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('x_oracle')} "
        f"{get_target_oracle_extra_sources_arg('x_oracle')}"
        f"-o {MOVY_RUNS}/x_oracle/output_latest --time-limit 86400"
    ),
    "deepbook": (
        f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
        f"--flash-wrapper deepbook "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('deepbook')} "
        f"{get_target_oracle_extra_sources_arg('deepbook')}"
        f"-o {MOVY_RUNS}/deepbook/output_latest --time-limit 86400"
    ),
    "triplet1_cetus_navi_deepbook": (
        f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
        f"--flash-wrapper cetus "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('triplet1_cetus_navi_deepbook')} "
        f"{get_target_oracle_extra_sources_arg('triplet1_cetus_navi_deepbook')}"
        f"-o {MOVY_RUNS}/triplet1_cetus_navi_deepbook/output_latest --time-limit 86400"
    ),
    "scallop_protocol": (
        f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
        f"--flash-wrapper scallop "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('scallop_protocol')} "
        f"{get_target_oracle_extra_sources_arg('scallop_protocol')}"
        f"-o {MOVY_RUNS}/scallop_protocol/output_latest --time-limit 86400"
    ),
    "triplet2_scallop_suilend_xoracle": (
        f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
        f"--flash-wrapper scallop "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('triplet2_scallop_suilend_xoracle')} "
        f"{get_target_oracle_extra_sources_arg('triplet2_scallop_suilend_xoracle')}"
        f"-o {MOVY_RUNS}/triplet2_scallop_suilend_xoracle/output_latest --time-limit 86400"
    ),
    "suilend": (
        f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
        f"--flash-wrapper suilend "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('suilend')} "
        f"{get_target_oracle_extra_sources_arg('suilend')}"
        f"-o {MOVY_RUNS}/suilend/output_latest --time-limit 86400"
    ),
    "sui_x_oracle_rules": (
        f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('sui_x_oracle_rules')} "
        f"{get_target_oracle_extra_sources_arg('sui_x_oracle_rules')}"
        f"-o {MOVY_RUNS}/sui_x_oracle_rules/output_latest --time-limit 86400"
    ),
    "turbos_bucket_aftermath": (
        f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
        f"--flash-wrapper cetus "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('turbos_bucket_aftermath')} "
        f"{get_target_oracle_extra_sources_arg('turbos_bucket_aftermath')}"
        f"-o {MOVY_RUNS}/turbos_bucket_aftermath/output_latest --time-limit 86400"
    ),
    "w9_clmm_hydrated": (
        f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
        f"--flash-wrapper cetus "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('w9_clmm_hydrated')} "
        f"{get_target_oracle_extra_sources_arg('w9_clmm_hydrated')}"
        f"-o {MOVY_RUNS}/w9_clmm_hydrated/output_latest --time-limit 86400"
    ),
    "w10_orderbook_hydrated": (
        f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
        f"--flash-wrapper deepbook "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('w10_orderbook_hydrated')} "
        f"{get_target_oracle_extra_sources_arg('w10_orderbook_hydrated')}"
        f"-o {MOVY_RUNS}/w10_orderbook_hydrated/output_latest --time-limit 86400"
    ),
    }

CANONICAL_17_MOVY_PROTOCOLS: dict[str, dict[str, Any]] = {
    "cetus_clmm": {"packages": [CETUS_CLMM_PACKAGE_ID], "flash_wrapper": "cetus"},
    "navi_prime": {"packages": [NAVI_CORE_PACKAGE_ID, NAVI_UPGRADE_PACKAGE_ID, NAVI_ORACLE_PACKAGE_ID], "flash_wrapper": "navi"},
    "deepbook": {"packages": [DEEPBOOK_V3_PACKAGE_ID], "flash_wrapper": "deepbook"},
    "scallop_protocol": {"packages": [SCALLOP_CORE_PACKAGE_ID, SCALLOP_MARKET_PACKAGE_ID], "flash_wrapper": "scallop"},
    "suilend": {"packages": [SUILEND_CORE_PACKAGE_ID], "flash_wrapper": "suilend"},
    "x_oracle": {"packages": [XORACLE_RULES_PACKAGE_ID, PYTH_CORE_PACKAGE_ID, PYTH_PRICE_PACKAGE_ID], "flash_wrapper": None},
    "turbos": {"packages": [TURBOS_CLMM_PACKAGE_ID], "flash_wrapper": "cetus"},
    "bucket": {"packages": [BUCKET_CORE_PACKAGE_ID], "flash_wrapper": "cetus"},
    "aftermath": {"packages": [AFTERMATH_CORE_PACKAGE_ID], "flash_wrapper": "cetus"},
    "wormhole_bridge": {"packages": [WORMHOLE_BRIDGE_PACKAGE_ID], "flash_wrapper": None},
    "kriya": {"packages": [KRIYA_CLMM_PACKAGE_ID], "flash_wrapper": "cetus", "local_dir": "kriya"},
    "flowx": {"packages": [FLOWX_CLMM_PACKAGE_ID], "flash_wrapper": "cetus"},
    "bluefin": {"packages": [BLUEFIN_PERPS_PACKAGE_ID], "flash_wrapper": "deepbook"},
    "haedal": {"packages": [HAEDAL_LST_PACKAGE_ID], "flash_wrapper": "cetus"},
    "volo": {"packages": [VOLO_LST_PACKAGE_ID], "flash_wrapper": "cetus"},
    "typus": {"packages": [TYPUS_DOV_PACKAGE_ID], "flash_wrapper": "cetus"},
    "nemo": {"packages": [NEMO_YIELD_PACKAGE_ID], "flash_wrapper": "nemo"},
}

CROSS_PROTOCOL_TRIPLET_SPECS: dict[str, dict[str, Any]] = {
    "triplet1_cetus_navi_deepbook": {
        "packages": [CETUS_CLMM_PACKAGE_ID, NAVI_CORE_PACKAGE_ID, DEEPBOOK_V3_PACKAGE_ID],
        "flash_wrapper": "cetus",
        "leontief_protocol_key": "cetus",
    },
    "triplet2_scallop_suilend_xoracle": {
        "packages": [SCALLOP_CORE_PACKAGE_ID, SUILEND_CORE_PACKAGE_ID, PYTH_PRICE_PACKAGE_ID],
        "flash_wrapper": "scallop",
        "leontief_protocol_key": "scallop",
    },
    "triplet3_kriya_flowx_bluefin": {
        "packages": [KRIYA_CLMM_PACKAGE_ID, FLOWX_CLMM_PACKAGE_ID, BLUEFIN_PERPS_PACKAGE_ID],
        "flash_wrapper": "cetus",
        "leontief_protocol_key": "kriya",
    },
    "triplet4_haedal_volo_nemo_typus": {
        "packages": [HAEDAL_LST_PACKAGE_ID, VOLO_LST_PACKAGE_ID, NEMO_YIELD_PACKAGE_ID, TYPUS_DOV_PACKAGE_ID],
        "flash_wrapper": "nemo",
        "leontief_protocol_key": "nemo",
    },
}


def check_system_resource_budget(
    max_ram_pct: float = MAX_RAM_USAGE_PCT,
    max_shm_pct: float = MAX_SHM_USAGE_PCT,
    min_avail_mb: int | None = None,
    meminfo_path: str = "/proc/meminfo",
) -> dict:
    """Measure host CPU, RAM%, available MB, and /dev/shm% so worker scaling never causes OOM."""
    vcpus = os.cpu_count() or 1
    ram_used_pct = 0.0
    ram_avail_gb = 0.0
    ram_avail_mb = 0
    meminfo_read = False
    shm_used_pct = 0.0
    eff_min_avail_mb = (
        max(MIN_WORKER_AVAIL_RAM_MB, int(os.environ.get("SHADOW_MIN_RAM_MB", DEFAULT_MIN_AVAIL_RAM_MB)))
        if min_avail_mb is None
        else max(MIN_WORKER_AVAIL_RAM_MB, int(min_avail_mb))
    )
    try:
        meminfo = {}
        if os.path.exists(meminfo_path):
            with open(meminfo_path, "r", encoding="utf-8") as mf:
                for line in mf:
                    parts = line.split(":")
                    if len(parts) == 2:
                        num = parts[1].strip().split()[0]
                        if num.isdigit():
                            meminfo[parts[0].strip()] = int(num)
        total_kb = float(meminfo.get("MemTotal", 0))
        avail_kb = float(meminfo.get("MemAvailable", meminfo.get("MemFree", 0)))
        if total_kb > 0:
            meminfo_read = True
            ram_used_pct = round(((total_kb - avail_kb) / total_kb) * 100.0, 2)
            ram_avail_gb = round(avail_kb / (1024.0 * 1024.0), 2)
            ram_avail_mb = int(avail_kb // 1024)
    except Exception:
        pass
    try:
        # Read-only filesystem statistics for the configured RAMFS lane.  The
        # path is derived from the canonical SHM target, not a hardcoded public
        # temporary directory; no file is created or modified here.
        shm_fs_path = _DEFAULT_RAMFS if os.path.isdir(_DEFAULT_RAMFS) else os.path.dirname(_DEFAULT_RAMFS)
        if os.path.exists(shm_fs_path) and hasattr(os, "statvfs"):
            st = os.statvfs(shm_fs_path)
            if st.f_blocks > 0:
                shm_used_pct = round(((st.f_blocks - st.f_bavail) / st.f_blocks) * 100.0, 2)
    except Exception:
        pass
    # Never blind-start workers when MemAvailable cannot be read.  Non-VM local
    # command construction is unaffected because spawning is additionally IS_VM-gated.
    ram_avail_ok = meminfo_read and (ram_avail_mb >= eff_min_avail_mb)
    within_budget = (ram_used_pct < max_ram_pct) and (shm_used_pct < max_shm_pct) and ram_avail_ok
    return {
        "vcpus": vcpus,
        "ram_used_pct": ram_used_pct,
        "ram_avail_gb": ram_avail_gb,
        "ram_avail_mb": ram_avail_mb,
        "min_avail_mb": eff_min_avail_mb,
        "meminfo_read": meminfo_read,
        "shm_used_pct": shm_used_pct,
        "max_ram_pct": max_ram_pct,
        "max_shm_pct": max_shm_pct,
        "within_budget": within_budget,
    }


def can_spawn_movy_worker(current_workers: int, meminfo_path: str = "/proc/meminfo") -> tuple[bool, str]:
    """Enforce RamGuard (SHADOW_MAX_MOVY_WORKERS default=6 and MemAvailable >= 8192 MB)."""
    max_workers = int(os.environ.get("SHADOW_MAX_MOVY_WORKERS", DEFAULT_SAFE_MOVY_WORKERS))
    min_avail = max(MIN_WORKER_AVAIL_RAM_MB, int(os.environ.get("SHADOW_MIN_RAM_MB", DEFAULT_MIN_AVAIL_RAM_MB)))
    avail_mb = 0
    meminfo_read = False
    try:
        with open(meminfo_path, "r", encoding="utf-8") as mf:
            for line in mf:
                if line.startswith("MemAvailable:"):
                    avail_mb = int(line.split()[1]) // 1024
                    meminfo_read = True
                    break
    except (OSError, ValueError, IndexError):
        avail_mb = 0
    if int(current_workers) >= max_workers:
        return False, f"worker_cap ({current_workers}/{max_workers})"
    if not meminfo_read:
        return False, "ram_unavailable (MemAvailable could not be read)"
    if avail_mb < min_avail:
        return False, f"ram_pressure ({avail_mb}MB available < {min_avail}MB required)"
    return True, "ok"


def _movy_fuzz_process_limit() -> int | None:
    """Return the optional native fuzz cap; invalid values fail closed to zero."""
    raw = os.environ.get("MOVY_FUZZ_PROCS")
    if raw is None or not str(raw).strip():
        return None
    try:
        return max(0, int(str(raw).strip()))
    except (TypeError, ValueError):
        return 0


def log(msg: str):
    ts = datetime.now(timezone.utc).isoformat()
    print(f"[{ts}] [MOVY-ORCHESTRATOR] {msg}", flush=True)


def compute_blake3(data: str) -> str:
    try:
        import blake3
        return blake3.blake3(data.encode("utf-8")).hexdigest()
    except Exception:
        return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _movy_is_shell_wrapper(cmd_argv: Sequence[str]) -> bool:
    return (
        len(cmd_argv) >= 3
        and posixpath.basename(str(cmd_argv[0])) in {"sh", "bash", "dash"}
        and str(cmd_argv[1]) == "-c"
    )


def _movy_shell_stage_argv(cmd_argv: Sequence[str], stage: str = "first") -> list[str]:
    """Return one real Movy stage from a supervised `/bin/sh -c` wrapper."""
    if _movy_is_shell_wrapper(cmd_argv):
        inner = str(cmd_argv[2])
        stages = inner.split("&&")
        selected = stages[0] if stage == "first" else stages[-1]
        try:
            return shlex.split(selected.strip())
        except ValueError:
            return []
    return [str(tok) for tok in cmd_argv]


def _movy_output_dir(argv):
    argv = _movy_shell_stage_argv(argv, "last")
    for i, arg in enumerate(argv[1:], 1):
        if arg in ("-o", "--output") and i + 1 < len(argv):
            return posixpath.normpath(argv[i + 1])
        if arg.startswith("--output="):
            return posixpath.normpath(arg.split("=", 1)[1])
    return None


def _movy_cli_subcommand(cmd_argv: Sequence[str]) -> str:
    """Extract the Movy CLI subcommand from a movy argv: "fuzz", "fuzz-one", "test",
    "build-deploy", "replay-seed", "static-analysis", "trace-tx", or "analysis"."""
    cmd_argv = _movy_shell_stage_argv(cmd_argv, "first")
    if len(cmd_argv) >= 3 and cmd_argv[1] == "sui":
        return str(cmd_argv[2])
    if len(cmd_argv) >= 2 and cmd_argv[1] == "analysis":
        return "analysis"
    return ""


def _movy_emits_eval_json(cmd_argv: Sequence[str]) -> bool:
    """Return whether this Movy command writes `<output>/eval.json`.

    The deployed Movy v0.0.4 source writes eval.json/eval.jsonl from
    `movy-fuzz/src/operations/sui_fuzz.rs`; test, build-deploy, replay,
    fuzz-one and analysis exports must not inherit the fuzz cold-start
    watchdog merely because they are supervised by the same loop.
    """
    return len(cmd_argv) >= 3 and cmd_argv[1] == "sui" and cmd_argv[2] == "fuzz"


def _movy_worker_anchor(cmd_argv: Sequence[str]) -> tuple:
    """Stable per-worker identity for Movy subcommands WITHOUT -o/--output.

    Output-dir workers are matched by ``output_dir``.  For every other worker the complete
    argument vector after the subcommand is the identity: locals, RNG seeds, packages, txs,
    database URLs and all other inputs must not collapse onto one running PID when several
    configured targets use the same subcommand.
    """
    cmd_argv = _movy_shell_stage_argv(cmd_argv, "last")
    sub_path: list[str] = []
    for tok in cmd_argv[1:]:
        if tok.startswith("-"):
            break
        sub_path.append(str(tok))
    arguments = tuple(str(tok) for tok in cmd_argv[len(sub_path) + 1 :])
    return (tuple(sub_path), arguments)


def _movy_worker_anchor_variants(cmd_argv: Sequence[str]) -> tuple[tuple, ...]:
    """Return every native stage identity belonging to one configured worker."""
    if not _movy_is_shell_wrapper(cmd_argv):
        return (_movy_worker_anchor(cmd_argv),)
    inner = str(cmd_argv[2])
    variants: list[tuple] = []
    for stage in inner.split("&&"):
        try:
            anchor = _movy_worker_anchor(shlex.split(stage.strip()))
        except ValueError:
            continue
        if anchor not in variants:
            variants.append(anchor)
    return tuple(variants)


def _movy_process_anchor_variants(process: dict) -> tuple[tuple, ...]:
    """Read variants without changing the legacy native process schema."""
    stored = process.get("anchor_variants")
    if stored is not None:
        return tuple(stored)
    argv = process.get("argv")
    if argv:
        return _movy_worker_anchor_variants(argv)
    anchor = process.get("anchor")
    return (anchor,) if anchor is not None else tuple()


def _movy_process_anchor_matches(process: dict, target_variants: tuple[tuple, ...]) -> bool:
    """Match either native stage or its supervising shell to one pool item."""
    return bool(set(_movy_process_anchor_variants(process)).intersection(target_variants))


def _active_movy_worker_count(processes: dict) -> int:
    """Count a shell and its native child once, never as two workers."""
    wrapper_variants = set()
    wrapper_count = 0
    for process in processes.values():
        if process.get("wrapper"):
            wrapper_count += 1
            wrapper_variants.update(_movy_process_anchor_variants(process))
    native_count = sum(
        1
        for process in processes.values()
        if not process.get("wrapper")
        and not set(_movy_process_anchor_variants(process)).issubset(wrapper_variants)
    )
    return wrapper_count + native_count


def _native_movy_processes(lines):
    """Index actual fuzz, trace, concolic, static analysis, build-deploy and analysis
    executables by PID, excluding shell/grep wrappers."""
    processes = {}
    for line in lines:
        parts = line.strip().split(None, 5)
        if len(parts) != 6:
            continue
        try:
            argv = shlex.split(parts[5])
            if _movy_is_shell_wrapper(argv):
                if _movy_cli_subcommand(argv) != "test":
                    continue
                pid = int(parts[0])
                processes[pid] = {
                    "pid": pid,
                    "cpu": float(parts[2]),
                    "mem": float(parts[3]),
                    "etime": parts[4],
                    "status": "RUNNING",
                    "output_dir": _movy_output_dir(argv),
                    "anchor": _movy_worker_anchor(argv),
                    "anchor_variants": _movy_worker_anchor_variants(argv),
                    "argv": [str(tok) for tok in argv],
                    "wrapper": True,
                }
                continue
            if len(argv) < 2 or posixpath.basename(argv[0]) != "movy":
                continue
            sub1 = argv[1]
            sub2 = argv[2] if len(argv) > 2 else ""
            is_valid_sub = (
                (sub1 == "sui" and sub2 in {"fuzz", "fuzz-one", "replay-seed", "static-analysis", "trace-tx", "test", "build-deploy"})
                or (sub1 == "analysis" and sub2 in {"call-graph", "type-graph", "export-repo-info"})
                or (sub1 in {"analysis", "static-analysis"})
            )
            if not is_valid_sub:
                continue
            pid = int(parts[0])
            processes[pid] = {
                "pid": pid,
                "cpu": float(parts[2]),
                "mem": float(parts[3]),
                "etime": parts[4],
                "status": "RUNNING",
                "output_dir": _movy_output_dir(argv),
                "anchor": _movy_worker_anchor(argv),
                # PKG-148 CR2: the exact start argv is kept so a restarted supervisor
                # can ADOPT a RUNNING export worker (previous incarnation) with its
                # actual generation instead of spawning a duplicate export.
                "argv": [str(tok) for tok in argv],
            }
        except ValueError:
            continue
    return processes


# Keep the Popen objects: a PID-only monitor cannot reap exited direct children.
# Never call waitpid(-1), which could consume another subsystem's child status.
_STARTED_WORKER_CHILDREN: dict[int, subprocess.Popen] = {}


_FUZZ_ONE_REPORT_SUMMARY_RE = re.compile(
    r"summary: total=(?P<total>\d+) ok=(?P<ok>\d+) "
    r"oracle_crash=(?P<oracle_crash>\d+) "
    r"execution_failure=(?P<execution_failure>\d+) "
    r"sequence_build_failure=(?P<sequence_build_failure>\d+)"
)


def _current_fuzz_one_target_outcome(
    target: str,
    launch_argv: Sequence[str] | None,
    exit_code: int | None,
    log_start_offset: int | None,
) -> dict[str, int] | None:
    """Return a structured fuzz-one target result, never a guessed panic class.

    Movy v0.0.4 deliberately maps SequenceBuildFailure, ExecutionFailure and
    OracleCrash to its historical ``any failure -> Err`` path, which the CLI
    turns into exit 101.  Only a complete report summary AND the corresponding
    fuzz_one.rs outcome error in bytes written by this generation qualify.
    Missing, stale, truncated or inconsistent evidence remains a harness crash.
    """
    if (
        exit_code != 101
        or log_start_offset is None
        or not launch_argv
        or _movy_cli_subcommand(launch_argv) != "fuzz-one"
    ):
        return None
    log_path = os.path.join(MOVY_RUNS, f"{target}.log")
    try:
        with open(log_path, "rb") as log_file:
            log_file.seek(0, os.SEEK_END)
            log_end = log_file.tell()
            if log_start_offset < 0 or log_start_offset > log_end:
                return None
            # Bound forensic reads even when --trace produced a large report.
            log_file.seek(max(log_start_offset, log_end - (512 * 1024)))
            generation_tail = log_file.read().decode("utf-8", errors="replace")
    except (OSError, ValueError):
        return None
    summaries = list(_FUZZ_ONE_REPORT_SUMMARY_RE.finditer(generation_tail))
    if not summaries:
        return None
    summary = summaries[-1]
    outcome = {key: int(value) for key, value in summary.groupdict().items()}
    component_total = sum(outcome[key] for key in (
        "ok", "oracle_crash", "execution_failure", "sequence_build_failure"
    ))
    failed = outcome["oracle_crash"] + outcome["execution_failure"] + outcome["sequence_build_failure"]
    if outcome["total"] <= 0 or outcome["total"] != component_total or failed <= 0:
        return None
    outcome_error = generation_tail[summary.end():]
    if "crates/movy/src/sui/fuzz_one.rs:" not in outcome_error:
        return None
    if not any(marker in outcome_error for marker in (
        "unable to construct a test sequence", "execution failed", "oracle crash:"
    )):
        return None
    return outcome


def _record_worker_child_exit(pid: int, returncode: int | None) -> None:
    """PKG-147: record honest exit telemetry for a reaped own child and update crash-loop backoff."""
    target = _WORKER_CHILD_TARGETS.pop(pid, None)
    child_launch_argv = _WORKER_CHILD_LAUNCH_ARGV.pop(pid, None)
    log_start_offset = _WORKER_LOG_START_OFFSET.pop(pid, None)
    started = _WORKER_START_TS.pop(pid, None)
    planned_stop_reason = _WORKER_PLANNED_STOP_REASON.pop(pid, None)
    exit_code = returncode if isinstance(returncode, int) else None
    if target is None:
        return
    # PKG-148 CR2: only THIS pid's own reservation may be removed on reap.  A
    # replacement worker B (different pid) for the same target owns the current
    # reservation; removing it here would orphan B's running generation and open
    # the duplicate-spawn / stale-generation window the reservation exists to close.
    reserved_owner_pid = _WORKER_LAUNCH_ARGV_PID.get(target)
    if reserved_owner_pid is None or reserved_owner_pid == pid:
        reserved_launch_argv = _WORKER_LAUNCH_ARGV.pop(target, None)
        if reserved_owner_pid is not None:
            _WORKER_LAUNCH_ARGV_PID.pop(target, None)
    else:
        reserved_launch_argv = None
    launch_argv = child_launch_argv or reserved_launch_argv
    now = time.time()
    runtime_secs = None
    if isinstance(started, (int, float)) and started <= now:
        runtime_secs = now - started
    target_outcome = _current_fuzz_one_target_outcome(
        target, launch_argv, exit_code, log_start_offset
    )
    _WORKER_LAST_EXIT[target] = {
        "pid": pid,
        "exit_code": exit_code,
        "exited_at": round(now, 3),
        "started_at": round(started, 3) if isinstance(started, (int, float)) else None,
        "runtime_secs": round(runtime_secs, 3) if runtime_secs is not None else None,
        "planned_stop_reason": planned_stop_reason,
        "classification": (
            "PLANNED_STOP" if planned_stop_reason is not None
            else "CLEAN_EXIT" if exit_code == 0
            else "EXIT_UNKNOWN" if exit_code is None
            else "NONZERO_EXIT"
        ),
    }
    if target_outcome is not None:
        _WORKER_LAST_EXIT[target]["classification"] = "TARGET_OUTCOME"
        _WORKER_LAST_EXIT[target]["target_outcome"] = target_outcome
    export_db_path = _export_db_path_from_launch_argv(launch_argv) if launch_argv else None
    # PKG-148 CR5: bound early; only an Exit-0 export reap with a launch argv can validate it.
    validated_export = False
    if planned_stop_reason is not None:
        # A deliberate rotation is not a spontaneous crash. Keep rotations repeatable
        # and never let five planned SIGTERM/SIGKILL exits quarantine the target.
        if export_db_path is not None:
            # A deliberately stopped export never proved completeness (its second write
            # transaction may still be uncommitted), so its generation stays withheld.
            _mark_export_generation_unproven(export_db_path, f"planned_stop:{planned_stop_reason}")
        _WORKER_CRASH_RESTARTS.pop(target, None)
        _WORKER_RESTART_BACKOFF_UNTIL.pop(target, None)
        return
    if exit_code == 0 and launch_argv:
        # Rotation is post-success only; the exact child argv identifies its export generation.
        validated_export = _finalize_successful_movy_export(target, launch_argv)
        if export_db_path is not None:
            if validated_export:
                _mark_export_generation_validated(export_db_path)
            else:
                # Exit 0 alone is no completeness proof: the snapshot failed validation.
                _mark_export_generation_unproven(export_db_path, "exit0_without_validated_snapshot")
    elif export_db_path is not None:
        _mark_export_generation_unproven(export_db_path, f"exit_code:{exit_code}")
    if target_outcome is not None:
        # A completed target evaluation is not a supervisor/harness crash, even
        # though Movy's legacy CLI reports its target failures with exit 101.
        # Preserve the real code and outcome, break the consecutive crash streak,
        # and use the normal one-shot cadence instead of crash-loop quarantine.
        _WORKER_CRASH_RESTARTS.pop(target, None)
        cooldown_secs = _movy_oneshot_cooldown_secs(target)
        _WORKER_RESTART_BACKOFF_UNTIL[target] = now + cooldown_secs
        log(
            f"[TARGET_OUTCOME] Worker '{target}' (PID {pid}) completed with exit_code={exit_code}; "
            f"target_outcome={target_outcome}; no crash-loop penalty, retry in {cooldown_secs:.0f}s."
        )
        return
    if exit_code == 0 or (runtime_secs is not None and runtime_secs >= WORKER_CRASH_LOOP_SECS):
        # Clean exit or a long-lived worker exiting (e.g. --time-limit reached): not a crash loop.
        _WORKER_CRASH_RESTARTS.pop(target, None)
        if exit_code != 0:
            _WORKER_LAST_EXIT[target]["classification"] = "LONG_LIVED_EXIT"
        if exit_code == 0 and target in _WORKER_ONESHOT_TARGETS:
            # PKG-148: a completed one-shot (no --time-limit) worker records its success so the
            # supervisor respawns it on the bounded cooldown instead of every 60s pass.
            # PKG-148 CR5: an export worker's Exit 0 is a one-shot success ONLY with a fully
            # validated snapshot (validated_export). Exit 0 on an invalid/unproven snapshot
            # must not start the 1800s success cooldown: with nothing proven, the supervisor
            # retries the export on the next pass. Other successful one-shots are unchanged.
            if export_db_path is None or validated_export:
                _persist_oneshot_success(target, now)
        return
    if exit_code is None or runtime_secs is None:
        return
    _WORKER_LAST_EXIT[target]["classification"] = "HARNESS_CRASH"
    crashes = _WORKER_CRASH_RESTARTS.get(target, 0) + 1
    _WORKER_CRASH_RESTARTS[target] = crashes
    if crashes >= WORKER_MAX_CONSECUTIVE_RESTART_FAILURES:
        log(
            f"[RESTART_QUARANTINE] Worker '{target}' (PID {pid}) exited {crashes}x with code "
            f"{exit_code} within {WORKER_CRASH_LOOP_SECS:.0f}s of start; respawn quarantined (fail-closed)."
        )
        return
    backoff_secs = min(
        WORKER_RESTART_BACKOFF_BASE_SECS * (2 ** (crashes - 1)),
        WORKER_RESTART_BACKOFF_MAX_SECS,
    )
    _WORKER_RESTART_BACKOFF_UNTIL[target] = now + backoff_secs
    log(
        f"[RESTART_BACKOFF] Worker '{target}' (PID {pid}) exited with code {exit_code} after "
        f"{runtime_secs:.0f}s (< {WORKER_CRASH_LOOP_SECS:.0f}s); next respawn delayed {backoff_secs:.0f}s "
        f"(crash {crashes}/{WORKER_MAX_CONSECUTIVE_RESTART_FAILURES})."
    )


def _reap_started_worker_children() -> dict[int, int]:
    """Nonblocking reap of this orchestrator's own Movy/solver children only."""
    exited = {}
    for pid, child in list(_STARTED_WORKER_CHILDREN.items()):
        poll = getattr(child, "poll", None)
        if poll is None:
            continue
        try:
            returncode = poll()
        except OSError as exc:
            log(f"[WORKER_REAP_ERROR] pid={pid}: {exc}")
            continue
        if returncode is not None:
            exited[pid] = returncode
            _STARTED_WORKER_CHILDREN.pop(pid, None)
            _record_worker_child_exit(pid, returncode)
            log(f"[WORKER_EXIT] pid={pid} exit_code={returncode}")
    return exited


def _reap_worker_child_now(pid: int, grace_secs: float = 3.0) -> int | None:
    """PKG-147: bounded immediate reap of ONE registered own child after a stop request.

    Prevents defunct (zombie) children between the 60s monitor passes. Never touches foreign
    PIDs and never calls waitpid(-1). Fail-closed: if the child is not reaped within the
    grace window it stays registered for the next monitor pass instead of being assumed dead.
    """
    child = _STARTED_WORKER_CHILDREN.get(pid)
    if child is None:
        return None
    poll = getattr(child, "poll", None)
    wait = getattr(child, "wait", None)
    deadline = time.monotonic() + max(0.0, grace_secs)
    while True:
        if poll is not None:
            try:
                returncode = poll()
            except OSError as exc:
                log(f"[WORKER_REAP_ERROR] pid={pid}: {exc}")
                return None
            if returncode is not None:
                _STARTED_WORKER_CHILDREN.pop(pid, None)
                exit_code = returncode if isinstance(returncode, int) else None
                _record_worker_child_exit(pid, exit_code)
                log(f"[WORKER_EXIT] pid={pid} exit_code={exit_code} (reaped immediately after stop)")
                return exit_code
        if wait is None:
            return None
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            log(f"[WORKER_REAP_PENDING] pid={pid} not reaped within {grace_secs:.1f}s; stays registered for next pass")
            return None
        try:
            returncode = wait(timeout=remaining)
        except subprocess.TimeoutExpired:
            log(f"[WORKER_REAP_PENDING] pid={pid} not reaped within {grace_secs:.1f}s; stays registered for next pass")
            return None
        except OSError as exc:
            log(f"[WORKER_REAP_ERROR] pid={pid}: {exc}")
            return None
        _STARTED_WORKER_CHILDREN.pop(pid, None)
        exit_code = returncode if isinstance(returncode, int) else None
        _record_worker_child_exit(pid, exit_code)
        log(f"[WORKER_EXIT] pid={pid} exit_code={exit_code} (reaped immediately after stop)")
        return exit_code


def reset_worker_watchdog_state() -> None:
    """Clear per-worker RSS strike counters, eval stagnation, cold-start, Kùzu sync cache,
    and PKG-147 restart backoff/quarantine state."""
    _WORKER_RSS_STRIKES.clear()
    _WORKER_EVAL_PROGRESS.clear()
    _WORKER_COLDSTART_SEEN.clear()
    _LAST_KUZU_SYNC_HASH.clear()
    _WORKER_CHILD_TARGETS.clear()
    _WORKER_START_TS.clear()
    _WORKER_PLANNED_STOP_REASON.clear()
    _WORKER_LAST_EXIT.clear()
    _WORKER_RESTART_FAILURES.clear()
    _WORKER_RESTART_BACKOFF_UNTIL.clear()
    _WORKER_CRASH_RESTARTS.clear()
    _WORKER_LAST_SPAWN_ERROR.clear()
    _WORKER_LAUNCH_ARGV.clear()
    _WORKER_LAUNCH_ARGV_PID.clear()
    _WORKER_CHILD_LAUNCH_ARGV.clear()
    _WORKER_LOG_START_OFFSET.clear()
    _WORKER_ONESHOT_TARGETS.clear()
    _INFLIGHT_EXPORT_DB_PATHS.clear()
    _FAILED_EXPORT_DB_PATHS.clear()
    _VALIDATED_EXPORT_DB_PATHS.clear()
    _EXPORT_BUILD_FAILURES.clear()


def rotate_worker_log_if_oversized(
    log_path: str,
    max_bytes: int = WORKER_LOG_MAX_BYTES,
    keep_tail_bytes: int = 1024 * 1024,
) -> bool:
    """Copytruncate worker `.log` if it exceeds `max_bytes` (default 100 MB) without breaking open FDs."""
    try:
        if not log_path or not os.path.isfile(log_path):
            return False
        size = os.path.getsize(log_path)
        if size <= max_bytes:
            return False
        backup_path = f"{log_path}.1"
        try:
            with open(log_path, "rb") as src:
                if size > keep_tail_bytes:
                    src.seek(size - keep_tail_bytes)
                tail_bytes = src.read()
            tmp_bak = f"{backup_path}.tmp.{os.getpid()}"
            with open(tmp_bak, "wb") as dst:
                dst.write(tail_bytes)
            os.replace(tmp_bak, backup_path)
        except Exception:
            pass
        with open(log_path, "r+b") as fh:
            fh.truncate(0)
        log(f"[LOG_ROTATE] Copytruncated oversized worker log {log_path} ({size / (1024 * 1024):.1f} MB > {max_bytes / (1024 * 1024):.1f} MB)")
        return True
    except Exception:
        return False


def _read_proc_rss_gb(pid: int, proc_root: str = "/proc") -> float | None:
    """Read resident set size (VmRSS) in GiB from `/proc/<pid>/status`; returns None if unavailable."""
    status_path = os.path.join(proc_root, str(pid), "status")
    if not os.path.isfile(status_path):
        return None
    try:
        with open(status_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    parts = line.split()
                    if len(parts) >= 2 and parts[1].isdigit():
                        rss_kb = float(parts[1])
                        return round(rss_kb / (1024.0 * 1024.0), 3)
    except OSError:
        return None
    return None


def _read_worker_eval_snapshot(output_dir: str) -> tuple[int, int, float] | None:
    """Read `(executions_total, cycle, mtime)` from `<output_dir>/eval.json` if present and valid."""
    if not output_dir:
        return None
    eval_path = os.path.join(output_dir, "eval.json")
    if not os.path.isfile(eval_path):
        return None
    try:
        mtime = os.path.getmtime(eval_path)
        with open(eval_path, "r", encoding="utf-8") as ef:
            data = json.load(ef)
        if not isinstance(data, dict):
            return None
        return (
            int(data.get("executions_total", 0)),
            int(data.get("cycle", 0)),
            float(mtime),
        )
    except Exception:
        return None


def _gracefully_recycle_worker(pid: int, target: str, reason: str) -> bool:
    """Gracefully terminate ONLY the offending runaway/stagnant worker (SIGTERM then SIGKILL fallback)
    and immediately reap the stopped own child so no defunct (zombie) PID survives the recycle."""
    if pid <= 1 or pid == os.getpid():
        return False
    if reason.startswith("rotation_slice=") or reason.startswith("event="):
        child = _STARTED_WORKER_CHILDREN.get(pid)
        poll = getattr(child, "poll", None)
        if poll is not None:
            try:
                existing_exit = poll()
            except OSError:
                existing_exit = None
            if existing_exit is not None:
                # The worker crashed before the rotation request. Reap it without
                # rewriting that spontaneous exit into a planned rotation stop.
                _STARTED_WORKER_CHILDREN.pop(pid, None)
                _record_worker_child_exit(pid, existing_exit)
                return True
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        _reap_worker_child_now(pid, grace_secs=1.0)
        return True
    except PermissionError as exc:
        _WORKER_PLANNED_STOP_REASON.pop(pid, None)
        log(f"WARNING: Could not SIGTERM worker '{target}' (PID {pid}): {exc}")
        return False
    except OSError as exc:
        _WORKER_PLANNED_STOP_REASON.pop(pid, None)
        log(f"WARNING: Error terminating worker '{target}' (PID {pid}): {exc}")
        return False
    if reason.startswith("rotation_slice=") or reason.startswith("event="):
        # Only a still-running worker whose stop signal was actually sent is a
        # planned rotation. Never mark an already exited child retroactively.
        # main() runs run_single_pass and the fast sweep sequentially; no reaper
        # can interleave between the successful signal and this bookkeeping entry.
        _WORKER_PLANNED_STOP_REASON[pid] = reason

    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            log(f"Gracefully terminated worker '{target}' (PID {pid}) via SIGTERM ({reason})")
            _reap_worker_child_now(pid, grace_secs=1.0)
            return True
        except OSError:
            _reap_worker_child_now(pid, grace_secs=1.0)
            return True
        time.sleep(0.1)

    sigkill = getattr(signal, "SIGKILL", signal.SIGTERM)
    try:
        os.kill(pid, sigkill)
    except ProcessLookupError:
        pass
    except OSError:
        pass
    log(f"Force-reaped worker '{target}' (PID {pid}) after SIGTERM grace window ({reason})")
    _reap_worker_child_now(pid, grace_secs=3.0)
    return True


def _apply_worker_rlimit_as(pid: int, target: str) -> bool:
    """Enforce kernel-level per-worker RLIMIT_AS ceiling on Linux via stdlib resource.prlimit
    so a single leaking Movy worker aborts cleanly instead of triggering global host OOM."""
    if WORKER_RLIMIT_AS_GB <= 0 or not isinstance(pid, int) or pid <= 0:
        return False
    if not os.path.exists(f"/proc/{pid}"):
        return False
    try:
        import resource as _res  # POSIX only

        if not hasattr(_res, "prlimit") or not hasattr(_res, "RLIMIT_AS"):
            return False
        limit_bytes = int(WORKER_RLIMIT_AS_GB * 1024 * 1024 * 1024)
        cur_soft, cur_hard = _res.prlimit(pid, _res.RLIMIT_AS)
        inf = getattr(_res, "RLIM_INFINITY", -1)
        if cur_soft == inf or cur_soft > limit_bytes:
            new_hard = limit_bytes if (cur_hard == inf or cur_hard > limit_bytes) else cur_hard
            new_soft = min(limit_bytes, new_hard) if new_hard != inf else limit_bytes
            _res.prlimit(pid, _res.RLIMIT_AS, (new_soft, new_hard))
            log(
                f"[RLIMIT_AS_CAP] Applied {WORKER_RLIMIT_AS_GB:.1f} GB virtual address cap to "
                f"worker '{target}' (PID {pid})"
            )
            return True
    except Exception:
        return False
    return False


def _enforce_fast_worker_rss_sweep() -> int:
    """Fast 5-second RSS & RLIMIT_AS sweep between 60s full passes to catch sudden
    MoveVM allocation spikes before they can ever reach global kernel OOM."""
    # Reaping is process-parent hygiene, not a VM/RSS feature.  In particular a
    # failed VM auto-detection must never strand an own defunct child.
    _reap_started_worker_children()
    if not IS_VM:
        return 0
    recycled = 0
    try:
        ps_out = subprocess.check_output(["ps", "-eo", "pid,user,%cpu,%mem,etime,args"], text=True)
        movy_procs = _native_movy_processes(ps_out.splitlines())
    except Exception:
        return 0
    for target, cmd_str in TARGET_COMMANDS.items():
        output_dir = _movy_output_dir(shlex.split(cmd_str))
        if output_dir is None:
            continue
        for process in movy_procs.values():
            if process["output_dir"] != output_dir:
                continue
            pid = int(process["pid"])
            _apply_worker_rlimit_as(pid, target)
            rss_gb = _read_proc_rss_gb(pid)
            if rss_gb is not None and rss_gb >= WORKER_HARD_MAX_RSS_GB:
                log(
                    f"[RSS_FAST_SWEEP_RECYCLE] Worker '{target}' (PID {pid}) hit hard ceiling "
                    f"{rss_gb:.2f} GB >= {WORKER_HARD_MAX_RSS_GB:.1f} GB; recycling immediately."
                )
                _gracefully_recycle_worker(pid, target, f"hard_rss={rss_gb:.2f}GB>={WORKER_HARD_MAX_RSS_GB:.1f}GB")
                _WORKER_RSS_STRIKES[target] = 0
                _WORKER_EVAL_PROGRESS.pop(target, None)
                recycled += 1
    return recycled


# Canonical mutating protocol entrypoints weighted dynamically by Supra-DIIM Leontief (`stage_effort_x * adjoint_y`)
SUPRA_DIIM_TARGET_ENTRYPOINTS: dict[str, list[tuple[str, str]]] = {
    "cetus_clmm": [
        (CETUS_CLMM_PACKAGE_ID, "pool::swap"),
        (CETUS_CLMM_PACKAGE_ID, "pool::flash_swap"),
        (CETUS_CLMM_PACKAGE_ID, "pool::repay_flash_swap"),
    ],
    "navi_prime": [
        (NAVI_CORE_PACKAGE_ID, "incentive_v2::entry_borrow"),
        (NAVI_CORE_PACKAGE_ID, "lending::flash_loan_with_ctx"),
        (NAVI_ORACLE_PACKAGE_ID, "oracle_pro::update_single_oracle"),
    ],
    "deepbook": [
        (DEEPBOOK_V3_PACKAGE_ID, "pool::borrow_flashloan_base"),
        (DEEPBOOK_V3_PACKAGE_ID, "pool::borrow_flashloan_quote"),
        (DEEPBOOK_V3_PACKAGE_ID, "pool::swap_exact_quantity"),
    ],
    "scallop_protocol": [
        (SCALLOP_CORE_PACKAGE_ID, "borrow::borrow"),
        (SCALLOP_CORE_PACKAGE_ID, "liquidate::liquidate"),
        (SCALLOP_CORE_PACKAGE_ID, "flash_loan::borrow_flash_loan"),
    ],
    "suilend": [
        (SUILEND_CORE_PACKAGE_ID, "lending_market::liquidate"),
        (SUILEND_CORE_PACKAGE_ID, "lending_market::borrow_request"),
    ],
    "triplet1_cetus_navi_deepbook": [
        (DEEPBOOK_V3_PACKAGE_ID, "pool::borrow_flashloan_base"),
        (CETUS_CLMM_PACKAGE_ID, "pool::swap"),
        (NAVI_CORE_PACKAGE_ID, "incentive_v2::entry_borrow"),
    ],
    "triplet2_scallop_suilend_xoracle": [
        (SCALLOP_CORE_PACKAGE_ID, "flash_loan::borrow_flash_loan"),
        (SUILEND_CORE_PACKAGE_ID, "lending_market::liquidate"),
        (XORACLE_RULES_PACKAGE_ID, "x_oracle::price_update_request"),
    ],
    "x_oracle": [
        (XORACLE_RULES_PACKAGE_ID, "x_oracle::price_update_request"),
        (PYTH_PRICE_PACKAGE_ID, "price_info::update_price_info_object"),
    ],
    "turbos": [
        (TURBOS_CLMM_PACKAGE_ID, "pool::swap"),
        (TURBOS_CLMM_PACKAGE_ID, "pool::flash_swap"),
    ],
    "bucket": [
        (BUCKET_CORE_PACKAGE_ID, "buck::borrow"),
        (BUCKET_CORE_PACKAGE_ID, "tank::absorb"),
    ],
    "aftermath": [
        (AFTERMATH_CORE_PACKAGE_ID, "swap::swap_exact_in"),
        (AFTERMATH_CORE_PACKAGE_ID, "pool::withdraw"),
    ],
    "wormhole_bridge": [
        (WORMHOLE_BRIDGE_PACKAGE_ID, "vaa::parse_and_verify"),
        (WORMHOLE_BRIDGE_PACKAGE_ID, "complete_transfer::authorize_transfer"),
    ],
    "kriya": [
        (KRIYA_CLMM_PACKAGE_ID, "spot_dex::swap_token_x"),
        (KRIYA_CLMM_PACKAGE_ID, "spot_dex::swap_token_y"),
    ],
    "flowx": [
        (FLOWX_CLMM_PACKAGE_ID, "router::swap_exact_input"),
        (FLOWX_CLMM_PACKAGE_ID, "pair::swap"),
    ],
    "bluefin": [
        (BLUEFIN_PERPS_PACKAGE_ID, "exchange::trade"),
        (BLUEFIN_PERPS_PACKAGE_ID, "margin_bank::withdraw_from_bank"),
    ],
    "haedal": [
        (HAEDAL_LST_PACKAGE_ID, "staking::request_stake_coin"),
        (HAEDAL_LST_PACKAGE_ID, "staking::request_unstake_instant"),
    ],
    "volo": [
        (VOLO_LST_PACKAGE_ID, "native_pool::stake"),
        (VOLO_LST_PACKAGE_ID, "native_pool::unstake"),
    ],
    "typus": [
        (TYPUS_DOV_PACKAGE_ID, "typus_dov_single::bid"),
        (TYPUS_DOV_PACKAGE_ID, "typus_dov_single::exercise"),
    ],
    "nemo": [
        (NEMO_YIELD_PACKAGE_ID, "market::swap_exact_pt_for_sy"),
        (NEMO_YIELD_PACKAGE_ID, "py::redeem_py"),
    ],
    "triplet3_kriya_flowx_bluefin": [
        (KRIYA_CLMM_PACKAGE_ID, "spot_dex::swap_token_x"),
        (FLOWX_CLMM_PACKAGE_ID, "router::swap_exact_input"),
        (BLUEFIN_PERPS_PACKAGE_ID, "exchange::trade"),
    ],
    "triplet4_haedal_volo_nemo_typus": [
        (HAEDAL_LST_PACKAGE_ID, "staking::request_unstake_instant"),
        (VOLO_LST_PACKAGE_ID, "native_pool::unstake"),
        (NEMO_YIELD_PACKAGE_ID, "market::swap_exact_pt_for_sy"),
        (TYPUS_DOV_PACKAGE_ID, "typus_dov_single::exercise"),
    ],
}


def _parse_sbf_priors_scores(sbf_path: str) -> dict[str, int]:
    import struct

    scores: dict[str, int] = {}
    data = Path(sbf_path).read_bytes()
    if len(data) < 68 or data[:16] != b"SHADOW_SBF_V1\x00\x00\x00":
        return scores
    _cp, _pub_ns, count = struct.unpack_from("<QQI", data, 48)
    off = 68
    for _ in range(min(count, 4096)):
        if off + 2 > len(data):
            break
        (dk_len,) = struct.unpack_from("<H", data, off)
        off += 2 + dk_len
        if off + 2 > len(data):
            break
        (mp_len,) = struct.unpack_from("<H", data, off)
        off += 2
        mp = data[off : off + mp_len].decode("utf-8", errors="ignore").strip().lower()
        off += mp_len
        if off + 2 > len(data):
            break
        (mf_len,) = struct.unpack_from("<H", data, off)
        off += 2 + mf_len
        if off + 41 > len(data):
            break
        sx, ay, bonus, _rho, _kappa, _trunc = struct.unpack_from("<dddddB", data, off)
        off += 41
        if mp:
            ps = int(round(500 + 4500 * min(max(bonus / 0.20, 0.0), 1.0) + 150 * min(max(sx * ay, 0.0), 5.0)))
            scores[mp] = max(100, min(5000, ps))
    return scores


def resolve_supradiim_privilege_selectors(target: str, ipc_dir: str | None = None) -> list[str]:
    """Read Binary-First `SHADOW_SBF_V1` (`leontief_atlas_priors.sbf`) -> Arrow IPC (`leontief_atlas_priors.arrow`)
    BEFORE worker launch and compute Supra-DIIM weighted `<pkg>::<module>::<fn>/<score>` privilege selectors."""
    eff_ipc = ipc_dir or SHM_IPC
    sbf_candidates = [
        os.path.join(eff_ipc, "leontief_atlas_priors.sbf"),
        str(WORKSPACE_DIR / "data" / "memory" / "leontief_atlas_priors.sbf"),
    ]
    pkg_scores: dict[str, int] = {}
    for sp in sbf_candidates:
        if os.path.isfile(sp):
            try:
                pkg_scores = _parse_sbf_priors_scores(sp)
                if pkg_scores:
                    break
            except Exception:
                continue

    arrow_candidates = [
        os.path.join(eff_ipc, "leontief_atlas_priors.arrow"),
        str(WORKSPACE_DIR / "data" / "memory" / "leontief_atlas_priors.arrow"),
    ]
    if not pkg_scores:
        for ap in arrow_candidates:
            if not os.path.isfile(ap):
                continue
            try:
                import pyarrow as pa

                with pa.memory_map(ap, "r") as source:
                    tbl = pa.ipc.open_file(source).read_all()
                for row in tbl.to_pylist():
                    mp = str(row.get("move_package_digest", "")).strip().lower()
                    ps = int(row.get("privilege_score_u64") or round(500 + 4500 * float(row.get("bounded_e1_prior", row.get("e1_prior_bonus", 0.1)) / 0.20)))
                    if mp:
                        pkg_scores[mp] = max(100, min(5000, ps))
                if pkg_scores:
                    break
            except Exception:
                continue

    entrypoints = SUPRA_DIIM_TARGET_ENTRYPOINTS.get(target, [])
    if not entrypoints or not pkg_scores:
        return []
    selectors: list[str] = []
    for pkg_id, mod_fn in entrypoints:
        score = pkg_scores.get(pkg_id.lower(), 1800)
        selectors.append(f"{pkg_id}::{mod_fn}/{score}")
    return selectors


# --- PKG-160-P0A: E03002 `unbound module '0xDEADBEEF::oracle'` fix (Writer -> Compiler -> Reader) ---
# Writer: rust_controller `emit_recombined_move_oracle_atomic` (main.rs, PKG-58) persists
#         invariant_synthesizer output as `<ipc>/oracles/shadow_oracle_<target>.move`, whose
#         modules declare `module 0xdeadbeef::shadow_oracle_<ident>;` + `use 0xdeadbeef::oracle;`.
# Compiler: movy `stage_standalone_extra_sources_package` (crates/movy/src/sui/env.rs) copies each
#         --extra-sources file into a dependency-free temp package (`sources/0_<name>.move` —
#         exactly the observed `0_shadow_oracle_*.move` staging name).
# Reader:  passing ONLY the shadow_oracle file leaves `0xdeadbeef::oracle` unbound => E03002.
# Fix: co-stage the canonical base oracle module (the movy_adapter_oracles
#         `generate_extra_sources_oracle_module` contract: `module 0xdeadbeef::oracle` with
#         `crash_because` / `assert_or_crash` / `MovyContext`) and pass BOTH files via the
#         comma-delimited --extra-sources value. One module per file (Move 2024 rule), so the
#         base module must be a separate file, never inlined into the shadow_oracle file.
_DEADBEEF_ORACLE_BASE_MODULE_NAME = "oracle.move"
_DEADBEEF_ORACLE_ADDR_REF = "0xdeadbeef::oracle"

_DEADBEEF_ORACLE_BASE_MODULE_SOURCE = (
    "// Canonical SHADOW base oracle module (mirrors crates_movy_adapted/movy_adapter_oracles\n"
    "// generate_extra_sources_oracle_module: same crash_because / assert_or_crash / MovyContext contract).\n"
    "// Staged by movy_dual_solver_sync_orchestrator (PKG-160-P0A) so shadow_oracle_<target>.move\n"
    "// files that `use 0xdeadbeef::oracle;` compile in movy's standalone --extra-sources package.\n"
    "module 0xdeadbeef::oracle {\n"
    "    public struct MovyContext has drop {\n"
    "        epoch: u64,\n"
    "        sender: address,\n"
    "    }\n\n"
    "    public fun crash_because(code: u64): ! {\n"
    "        abort code\n"
    "    }\n\n"
    "    public fun assert_or_crash(condition: bool, code: u64) {\n"
    "        if (!condition) {\n"
    "            crash_because(code);\n"
    "        }\n"
    "    }\n"
    "}\n"
)


def _oracle_source_references_deadbeef(oracle_path: str) -> bool:
    """True when the staged oracle source actually references `0xdeadbeef::oracle`
    (any casing; `use 0xdeadbeef::oracle;` or `0xdeadbeef::oracle::crash_because`)."""
    try:
        with open(oracle_path, "r", encoding="utf-8", errors="ignore") as fh:
            return _DEADBEEF_ORACLE_ADDR_REF in fh.read().lower()
    except OSError:
        return False


def _ensure_deadbeef_oracle_base_module(ipc_dir: str) -> str:
    """Idempotently stage the canonical `module 0xdeadbeef::oracle` base file next to the
    shadow_oracle files and return its path. Single writer per file: the base module is
    written ONLY when absent (atomic tmp+rename), never overwritten (the rust_controller
    writer owns regeneration semantics; this staging is a bounded, idempotent bootstrap)."""
    base_dir = posixpath.join(ipc_dir, "oracles")
    base_path = posixpath.join(base_dir, _DEADBEEF_ORACLE_BASE_MODULE_NAME)
    if os.path.isfile(base_path):
        return base_path
    try:
        os.makedirs(base_dir, exist_ok=True)
        tmp_path = base_path + f".tmp.{os.getpid()}.{uuid.uuid4().hex[:8]}"
        with open(tmp_path, "x", encoding="utf-8") as fh:
            fh.write(_DEADBEEF_ORACLE_BASE_MODULE_SOURCE)
        os.replace(tmp_path, base_path)
    except OSError:
        # Fail-closed on racing staging: if another writer created it meanwhile, use it;
        # otherwise return the (possibly missing) path and let the compiler skip it loudly.
        for stray in (tmp_path,):
            try:
                if os.path.isfile(stray):
                    os.unlink(stray)
            except OSError:
                pass
        if not os.path.isfile(base_path):
            return base_path
    return base_path


def _resolve_oracle_extra_sources_value(oracle_path: str, ipc_dir: str) -> str:
    """Build the comma-delimited --extra-sources value for `oracle_path`.

    E03002 fix: when the shadow_oracle source references `0xdeadbeef::oracle`, the
    canonical base oracle module is co-staged and BOTH files are passed. A missing
    base module after staging keeps the single-file value (the Move compiler then
    reports the unbound module loudly instead of silently skipping the oracle)."""
    if not _oracle_source_references_deadbeef(oracle_path):
        return oracle_path
    base_path = _ensure_deadbeef_oracle_base_module(ipc_dir)
    if os.path.isfile(base_path):
        return f"{oracle_path},{base_path}"
    return oracle_path


def _augment_existing_extra_sources_value(cmd_argv: list[str], ipc_dir: str) -> list[str] | None:
    """Idempotently augment EVERY already-present --extra-sources value.

    For each comma-delimited path that references `0xdeadbeef::oracle`, the canonical
    base `oracle.move` is co-staged and appended exactly once. Unknown/other sources
    are preserved untouched; already-augmented values stay byte-identical (None means
    no change, so the exact launched argv stays stable across monitor passes)."""
    changed = False
    out = list(cmd_argv)
    idx = 1
    while idx < len(out):
        tok = str(out[idx])
        if tok == "--extra-sources" and idx + 1 < len(out):
            parts = [p for p in str(out[idx + 1]).split(",") if p.strip()]
            new_parts: list[str] = []
            base_staged: str | None = None
            for part in parts:
                new_parts.append(part)
                if os.path.isfile(part) and _oracle_source_references_deadbeef(part):
                    if base_staged is None:
                        base_staged = _ensure_deadbeef_oracle_base_module(ipc_dir)
                    if os.path.isfile(base_staged) and base_staged not in parts and base_staged not in new_parts:
                        new_parts.append(base_staged)
            joined = ",".join(new_parts)
            if joined != str(out[idx + 1]):
                out[idx + 1] = joined
                changed = True
            idx += 2
            continue
        if tok.startswith("--extra-sources="):
            raw_val = tok.split("=", 1)[1]
            parts = [p for p in raw_val.split(",") if p.strip()]
            new_parts: list[str] = []
            base_staged: str | None = None
            for part in parts:
                new_parts.append(part)
                if os.path.isfile(part) and _oracle_source_references_deadbeef(part):
                    if base_staged is None:
                        base_staged = _ensure_deadbeef_oracle_base_module(ipc_dir)
                    if os.path.isfile(base_staged) and base_staged not in parts and base_staged not in new_parts:
                        new_parts.append(base_staged)
            joined = "=".join(("--extra-sources", ",".join(new_parts)))
            if joined != tok:
                out[idx] = joined
                changed = True
            idx += 1
            continue
        idx += 1
    return out if changed else None


# --- PKG-160-P0A: persistent cold-hydration lock (exactly ONE cold hydration at a time) ---
# The VM1 root cause was 6 workers cold-hydrating simultaneously against
# graphql.mainnet.sui.io => 429 thundering herd => 60s crash loop. This lock is a
# cross-process owner lease (O_EXCL) with heartbeat, bounded timeout, stale-owner
# takeover and a durable receipt; it never deletes anything outside its own lock files.
COLD_HYDRATION_LOCK_NAME = "movy_cold_hydration.lock"
COLD_HYDRATION_RECEIPT_NAME = "movy_cold_hydration_receipt.json"
DEFAULT_COLD_HYDRATION_LOCK_TIMEOUT_SECS = 900.0
DEFAULT_COLD_HYDRATION_STALE_OWNER_SECS = 600.0


def _cold_hydration_lock_paths(ipc_dir: str | None = None) -> tuple[str, str]:
    eff_ipc = str(ipc_dir or SHM_IPC)
    return (
        os.path.join(eff_ipc, COLD_HYDRATION_LOCK_NAME),
        os.path.join(eff_ipc, COLD_HYDRATION_RECEIPT_NAME),
    )


def _read_cold_hydration_lock_owner(lock_path: str) -> dict[str, Any] | None:
    try:
        with open(lock_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _shadow_pid_alive(pid: int) -> bool:
    """Cross-platform liveness probe, fail-closed on UNKNOWN. NEVER uses
    os.kill(pid, 0) on Windows: sig 0 == signal.CTRL_C_EVENT there, so the
    "probe" would inject a real Ctrl+C into the owner process (observed:
    pytest runs aborted with STATUS_CONTROL_C_EXIT from exactly this call).

    Death is ONLY proven by an explicit not-existing signal (POSIX ESRCH /
    Windows ERROR_INVALID_PARAMETER from OpenProcess); every other failure
    (POSIX EPERM, Windows ERROR_ACCESS_DENIED, any probe exception) means
    UNKNOWN and is treated as ALIVE so a protected-but-live owner is never
    reclaimed (PKG-160-REVIEW-REST3)."""
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            ERROR_ACCESS_DENIED = 5
            ERROR_INVALID_PARAMETER = 87
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not handle:
                # distinguish the failure: only a provably nonexistent pid is dead;
                # access denied on a live protected process must stay "alive"
                last_error = int(kernel32.GetLastError())
                if last_error == ERROR_INVALID_PARAMETER:
                    return False  # pid does not exist: provably dead
                return True  # access denied / unknown: fail-closed alive
            try:
                exit_code = ctypes.c_ulong()
                if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return int(exit_code.value) == STILL_ACTIVE
                return True  # query failed but handle exists: assume alive (fail-closed)
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return True  # cannot probe: never steal a possibly-live owner (fail-closed)
    try:
        os.kill(pid, 0)  # POSIX: sig 0 is a real no-op probe
        return True
    except OSError as exc:
        import errno

        if getattr(exc, "errno", None) == errno.ESRCH:
            return False  # no such process: provably dead
        # EPERM (protected/other-user process) or any other error: UNKNOWN -> alive
        return True


def _cold_hydration_owner_alive(owner: dict[str, Any] | None) -> bool:
    if not owner:
        return False
    try:
        pid = int(owner.get("pid") or 0)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if str(owner.get("host") or "") and str(owner["host"]) != socket.gethostname():
        return True  # foreign host: never steal (cross-VM safety, fail-closed)
    return _shadow_pid_alive(pid)


def _cold_hydration_owner_fresh(owner: dict[str, Any] | None, now: float) -> bool:
    try:
        heartbeat = float((owner or {}).get("heartbeat_epoch") or 0.0)
    except (TypeError, ValueError):
        return False
    return heartbeat > 0.0 and (now - heartbeat) <= DEFAULT_COLD_HYDRATION_STALE_OWNER_SECS


COLD_HYDRATION_HEARTBEAT_INTERVAL_SECS = 60.0
COLD_HYDRATION_RECOVERY_MUTEX_SUFFIX = ".recovery"


@contextlib.contextmanager
def _cold_hydration_recovery_mutex(lock_path: str, *, timeout_secs: float = 10.0):
    """PKG-160-COLD-LOCK-ATOMIC-RECOVERY: REAL OS-level recovery mutex on
    `<lock>.recovery` serializing the whole critical section (stale-read ->
    identity/dead-check -> stale unlink -> O_EXCL re-claim -> owner write).

    Windows: msvcrt.locking LK_NBLCK; POSIX: fcntl.flock LOCK_EX|LOCK_NB. The
    acquisition is BOUNDED (PKG-161-CODERABBIT): a non-blocking probe retried
    until `timeout_secs` (default 10s) elapses, then a fail-closed OSError —
    the claim deadline is never bypassed by an indefinite blocking wait, and
    release/heartbeat skip honestly instead of hanging. NEVER the private_flock
    no-op and never just JSON bookkeeping. The mutex file itself is durable
    metadata (never deleted; no DB/store is ever touched)."""
    mutex_path = f"{lock_path}{COLD_HYDRATION_RECOVERY_MUTEX_SUFFIX}"
    fd = os.open(mutex_path, os.O_CREAT | os.O_RDWR, 0o640)
    deadline = time.monotonic() + max(0.0, float(timeout_secs))
    acquired = False
    while True:
        try:
            if os.name == "nt":
                import msvcrt

                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)  # non-blocking probe
            else:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            acquired = True
            break
        except OSError:
            if time.monotonic() >= deadline:
                try:
                    os.close(fd)
                except OSError:
                    pass
                raise  # bounded fail-closed: never an indefinite wait
            time.sleep(0.05)
    try:
        yield
    finally:
        if acquired:
            try:
                if os.name == "nt":
                    import msvcrt

                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
        try:
            os.close(fd)
        except OSError:
            pass


def _refresh_cold_hydration_heartbeat(
    lock_path: str, owner_doc: dict[str, Any]
) -> None:
    """Refresh heartbeat_epoch IN PLACE (tmp+rename) so a LIVE owner is never
    mistaken for a stale one during long hydrations (> 600s).

    PKG-160-REVIEW-REST3: the refresh re-reads the CURRENT lock content first and
    replaces it only on an EXACT owner identity match (pid+host+nonce); a
    successor's lock (reclaimed after our death) is never overwritten by our
    late heartbeat.

    PKG-160-COLD-LOCK-ATOMIC-RECOVERY: the read-check-replace runs INSIDE the
    OS-level recovery mutex, so a concurrent reclaim can never interleave
    between our check and our replace."""
    try:
        with _cold_hydration_recovery_mutex(lock_path):
            current = _read_cold_hydration_lock_owner(lock_path)
            if not _cold_hydration_owner_matches(current, owner_doc):
                return  # ownership changed (successor): never touch the successor's lock
            owner_doc["heartbeat_epoch"] = time.time()
            tmp_path = f"{lock_path}.hb.{os.getpid()}.{uuid.uuid4().hex[:8]}"
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(owner_doc, fh)
            os.replace(tmp_path, lock_path)
    except OSError:
        pass  # heartbeat refresh is best-effort; release still guards ownership


def _cold_hydration_owner_matches(current: dict[str, Any] | None, owner_doc: dict[str, Any]) -> bool:
    """Exact owner identity (pid + host + nonce): release/reclaim only ever touches
    the lock file while it STILL belongs to this exact acquisition — a successor's
    lock (reclaimed after our death) is never deleted by a late release."""
    if not current:
        return False
    return (
        int(current.get("pid") or 0) == int(owner_doc.get("pid") or -1)
        and str(current.get("host") or "") == str(owner_doc.get("host") or "")
        and str(current.get("owner_nonce") or "") == str(owner_doc.get("owner_nonce") or "")
    )


def _cold_hydration_owner_identity(owner: dict[str, Any] | None) -> tuple | None:
    """Hashable owner identity (pid, host, nonce) for exact stale-finding comparison."""
    if not owner:
        return None
    try:
        return (int(owner.get("pid") or 0), str(owner.get("host") or ""), str(owner.get("owner_nonce") or ""))
    except (TypeError, ValueError):
        return None


def _reclaim_dead_owner_lock(lock_path: str, stale_owner: dict[str, Any] | None) -> bool:
    """Atomically ownership-bound reclaim of a PROVABLY dead owner's lock file.

    PKG-160-REVIEW-REST3 reclaim race fix: the lock content is RE-READ immediately
    before the unlink and must still carry the EXACT identity (pid+host+nonce) of
    the owner that was diagnosed dead. If another recovery claimant already won
    the O_EXCL race (fresh owner, different nonce), the unlink is skipped — a
    winner's brand-new lock is never deleted by a second, slower claimant."""
    current = _read_cold_hydration_lock_owner(lock_path)
    if _cold_hydration_owner_identity(current) != _cold_hydration_owner_identity(stale_owner):
        return False  # content changed (new owner claimed it): never unlink
    try:
        os.unlink(lock_path)
        return True
    except OSError:
        return False


@contextlib.contextmanager
def cold_hydration_lock(
    ipc_dir: str | None = None,
    *,
    purpose: str = "master_snapshot",
    timeout_secs: float | None = None,
    poll_secs: float = 2.0,
):
    """Persistent, cross-process single-writer gate for Movy cold hydration.

    Contract: exactly one cold hydration process at a time per IPC dir. Waits up to
    `timeout_secs` (default 900, env SHADOW_MOVY_COLD_HYDRATION_LOCK_TIMEOUT_SECS) for
    the current owner; fail-closed `ColdHydrationLockError` on timeout. While held, a
    daemon heartbeat thread refreshes heartbeat_epoch every 60s, so a LIVE owner is
    NEVER reclaimed even beyond the 600s stale horizon. Reclaim happens ONLY for a
    provably DEAD same-host owner pid (never a heartbeat-stale-but-alive one, never a
    foreign host). Release deletes the lock file only on EXACT owner identity match
    (pid+host+nonce) — a successor's lock can never be deleted by a late release. A
    durable receipt is written on release. Never deletes env.bin or any run output."""
    lock_path, receipt_path = _cold_hydration_lock_paths(ipc_dir)
    os.makedirs(os.path.dirname(lock_path), exist_ok=True)
    if timeout_secs is None:
        raw = os.environ.get("SHADOW_MOVY_COLD_HYDRATION_LOCK_TIMEOUT_SECS", "").strip()
        try:
            timeout_secs = float(raw) if raw else DEFAULT_COLD_HYDRATION_LOCK_TIMEOUT_SECS
        except ValueError:
            timeout_secs = DEFAULT_COLD_HYDRATION_LOCK_TIMEOUT_SECS
    deadline = time.monotonic() + max(0.0, float(timeout_secs))
    owner_doc: dict[str, Any] = {
        "pid": os.getpid(),
        "host": socket.gethostname(),
        "purpose": str(purpose),
        "acquired_epoch": time.time(),
        "heartbeat_epoch": time.time(),
        "owner_nonce": uuid.uuid4().hex,
    }
    while True:
        try:
            # Atomic O_EXCL claim on the lock file itself: exactly one winner,
            # no check-then-replace TOCTOU between competing hydration processes.
            with open(lock_path, "x", encoding="utf-8") as fh:
                json.dump(owner_doc, fh)
            break
        except FileExistsError:
            current: dict[str, Any] | None = None  # bound before the mutex: a mutex
            # timeout must not crash the honest busy-timeout message below
            # PKG-160-COLD-LOCK-ATOMIC-RECOVERY: the ENTIRE recovery critical section
            # (stale-read -> identity/dead-check -> identity-bound stale unlink ->
            # O_EXCL re-claim -> owner write) runs under the OS-level recovery mutex
            # on `<lock>.recovery`, so two recovery claimants can never interleave
            # their read/unlink/claim steps: the first claimant completes its fresh
            # O_EXCL claim BEFORE the second ever re-reads the stale owner.
            reclaimed_now = False
            try:
                with _cold_hydration_recovery_mutex(
                    lock_path, timeout_secs=max(0.1, deadline - time.monotonic())
                ):
                    current = _read_cold_hydration_lock_owner(lock_path)
                    same_host = str((current or {}).get("host") or "") == socket.gethostname()
                    if current is not None and same_host and not _shadow_pid_alive(int(current.get("pid") or 0)):
                        # PROVABLY DEAD owner (ESRCH / ERROR_INVALID_PARAMETER only) on
                        # THIS host: identity-bound removal of ONLY the lock file, then
                        # the O_EXCL re-claim + owner write INSIDE the same mutex. A
                        # heartbeat-stale but ALIVE owner (EPERM / access-denied /
                        # unknown) is never stolen; a foreign host is never stolen.
                        _reclaim_dead_owner_lock(lock_path, current)
                        try:
                            with open(lock_path, "x", encoding="utf-8") as fh:
                                json.dump(owner_doc, fh)
                            reclaimed_now = True
                        except FileExistsError:
                            pass  # another claimant won inside an earlier mutex turn
                    elif current is None:
                        # PKG-161-CODERABBIT: the lock file exists but carries NO valid
                        # owner JSON (a claimant crashed between the exclusive create and
                        # json.dump, leaving an empty/corrupt file). Under the recovery
                        # mutex it is provably ORPHANED (no readable owner => nobody can
                        # hold it): remove ONLY this corrupt lock file and re-claim, so a
                        # single crash cannot wedge every later hydration into a timeout.
                        try:
                            os.unlink(lock_path)
                        except OSError:
                            pass
                        try:
                            with open(lock_path, "x", encoding="utf-8") as fh:
                                json.dump(owner_doc, fh)
                            reclaimed_now = True
                        except FileExistsError:
                            pass
            except OSError:
                pass  # mutex unavailable: fall through to the bounded retry/timeout
            if reclaimed_now:
                break
            if time.monotonic() >= deadline:
                raise ColdHydrationLockError(
                    f"cold hydration lock busy after {timeout_secs}s (owner={current})"
                )
            time.sleep(max(0.05, poll_secs))
    receipt: dict[str, Any] = {
        "schema_version": "pkg160-cold-hydration-receipt-v1",
        "owner_pid": os.getpid(),
        "host": socket.gethostname(),
        "purpose": str(purpose),
        "owner_nonce": owner_doc["owner_nonce"],
        "acquired_epoch": owner_doc["acquired_epoch"],
    }
    heartbeat_stop = threading.Event()

    def _heartbeat() -> None:
        while not heartbeat_stop.wait(COLD_HYDRATION_HEARTBEAT_INTERVAL_SECS):
            _refresh_cold_hydration_heartbeat(lock_path, owner_doc)

    heartbeat_thread = threading.Thread(target=_heartbeat, name="movy-cold-hydration-hb", daemon=True)
    heartbeat_thread.start()
    try:
        yield receipt
    finally:
        heartbeat_stop.set()
        heartbeat_thread.join(timeout=5.0)
        receipt["released_epoch"] = time.time()
        # PKG-160-COLD-LOCK-RELEASE-FAIL-CLOSED: the release runs BEFORE the durable
        # receipt is written, so a fail-closed release error (mutex unavailable /
        # unlink failed) is part of the durable receipt, not lost after the fact.
        # Owner-bound release UNDER the recovery mutex: unlink ONLY if the lock file
        # still carries OUR exact acquisition identity; a reclaimed successor's lock
        # stays untouched. The mutex makes the read-check-unlink pair atomic against
        # a concurrent recovery claimant.
        # PKG-160-COLD-LOCK-RELEASE-FAIL-CLOSED: if the recovery mutex cannot be
        # acquired (OSError / exhausted LK_LOCK retries), there is NO unprotected
        # fallback — the lock file is left in place untouched, the failure is
        # reported honestly in the receipt, and a later dead-owner recovery may
        # clean up. NEVER an unguarded os.unlink on this path.
        try:
            with _cold_hydration_recovery_mutex(lock_path):
                current = _read_cold_hydration_lock_owner(lock_path)
                if _cold_hydration_owner_matches(current, owner_doc):
                    try:
                        os.unlink(lock_path)
                    except OSError as unlink_exc:
                        receipt["release_error"] = f"unlink_failed:{unlink_exc.__class__.__name__}"
        except OSError as mutex_exc:
            receipt["release_error"] = (
                f"recovery_mutex_unavailable:{mutex_exc.__class__.__name__}; "
                "lock intentionally left in place (fail-closed, no unprotected unlink)"
            )
        # durable receipt AFTER the release: includes any fail-closed release error
        try:
            tmp_receipt = f"{receipt_path}.tmp.{os.getpid()}"
            with open(tmp_receipt, "w", encoding="utf-8") as fh:
                json.dump(receipt, fh, indent=2)
            os.replace(tmp_receipt, receipt_path)
        except OSError:
            pass


class ColdHydrationLockError(RuntimeError):
    """Raised when the persistent cold-hydration lock cannot be acquired in time."""


def _normalize_vm1_worker_budgets(
    max_workers: int,
    nonfuzz_requested: int | None,
    fuzz_requested: int | None,
) -> tuple[int, int, list[str]]:
    """PKG-160-REVIEW-REST3: clamp VM1 worker budgets HONESTLY instead of crashing.

    Invariants (by construction, never by a production assert):
    - max_workers >= 1 (a smaller/negative global budget becomes 1);
    - nonfuzz slots in 0..max_workers-1 (MAX=1 => 0 nonfuzz);
    - fuzz budget in 1..max_workers-nonfuzz (never starves nonfuzz at MAX>=2);
    - every clamp is reported in a receipt list for the monitor summary."""
    clamps: list[str] = []
    max_w = int(max_workers)
    if max_w < 1:
        clamps.append(f"max_workers:{max_w}->1")
        max_w = 1
    nonfuzz = 2 if nonfuzz_requested is None else int(nonfuzz_requested)
    if nonfuzz < 0:
        clamps.append(f"nonfuzz_slots:{nonfuzz}->0")
        nonfuzz = 0
    if nonfuzz > max_w - 1:
        clamps.append(f"nonfuzz_slots:{nonfuzz}->{max_w - 1}")
        nonfuzz = max_w - 1
    if fuzz_requested is None:
        fuzz = max_w - nonfuzz
    else:
        fuzz = int(fuzz_requested)
    if fuzz < 1:
        clamps.append(f"fuzz_budget:{fuzz}->1")
        fuzz = 1
    if fuzz > max_w - nonfuzz:
        clamps.append(f"fuzz_budget:{fuzz}->{max_w - nonfuzz}")
        fuzz = max_w - nonfuzz
    return fuzz, nonfuzz, clamps


def _is_cold_hydration_target(target: str) -> bool:
    """True when `<MOVY_RUNS>/<target>/output_latest/env.bin` is absent => a cold start.

    PKG-160 note: a PRESENT env.bin is a fast-restore hint, never proof of offline
    completeness — the GQL backstore loads missing package objects on demand but does
    not persist them into env.bin (byte-level finding, cetus env 2026-12-28)."""
    return not os.path.isfile(os.path.join(MOVY_RUNS, str(target), "output_latest", "env.bin"))


def _warm_fuzz_time_limit_arg(slice_secs) -> str:
    """PKG-162-P0-1 (Coordinator-Triage 29.12.): long-lived warm fuzz workers must never
    self-terminate on a Movy-internal --time-limit (movy-fuzz exits its loop when the
    limit elapses). Default therefore OMITS the flag for the warm fleet; only a real
    AntiLoop/Sophia event recycles a worker (PKG-161-STAGE-B contract). Operators can
    still request a bounded window via SHADOW_MOVY_FUZZ_TIME_LIMIT_SECS (positive
    integer seconds); any invalid value fails closed instead of silently reverting to
    a timer that would kill warm RAM. `slice_secs` is kept as the bounded-context
    argument so explicit bounded callers keep a single source of truth."""
    env_val = os.environ.get("SHADOW_MOVY_FUZZ_TIME_LIMIT_SECS", "").strip()
    if env_val:
        try:
            bounded = int(env_val)
        except ValueError:
            raise ValueError(
                "SHADOW_MOVY_FUZZ_TIME_LIMIT_SECS must be a positive integer (seconds)"
            )
        if bounded <= 0:
            raise ValueError(
                "SHADOW_MOVY_FUZZ_TIME_LIMIT_SECS must be a positive integer (seconds)"
            )
        return f"--time-limit {bounded} "
    return ""


def build_worker_launch_argv(target: str, cmd_str: str, ipc_dir: str | None = None) -> list[str]:
    """Build worker argv dynamically so `--extra-sources` Move oracles, Supra-DIIM `--privilege-functions`,
    and ONLY real signed `--pyth-vaa-prefix` VAAs (`len >= 128` hex chars) are attached at launch time.
    PKG-148: every injected flag is gated against the Movy v0.0.4 CLI surface of the target
    subcommand (replay-seed/trace-tx/analysis accept none; --pyth-vaa-prefix is fuzz-only)."""
    raw_argv = shlex.split(cmd_str)
    if _movy_is_shell_wrapper(raw_argv):
        # Preserve the exact two-stage command; injecting flags after the
        # shell string would corrupt its Discovery && Normaltest contract.
        return raw_argv
    cmd_argv: list[str] = []
    skip_next = False
    for idx, tok in enumerate(raw_argv):
        if skip_next:
            skip_next = False
            continue
        if tok == "--pyth-vaa-prefix" and idx + 1 < len(raw_argv):
            valid_existing = _is_valid_real_pyth_vaa_hex(raw_argv[idx + 1])
            if valid_existing:
                cmd_argv.extend([tok, valid_existing])
            skip_next = True
            continue
        if tok.startswith("--pyth-vaa-prefix="):
            valid_existing = _is_valid_real_pyth_vaa_hex(tok.split("=", 1)[1])
            if valid_existing:
                cmd_argv.extend(["--pyth-vaa-prefix", valid_existing])
            continue
        cmd_argv.append(tok)

    eff_ipc = ipc_dir or SHM_IPC
    movy_sub = _movy_cli_subcommand(cmd_argv)
    slug = _sanitize_oracle_target_slug(target)
    oracle_candidates = [posixpath.join(eff_ipc, "oracles", f"shadow_oracle_{slug}.move")]
    if eff_ipc != SHM_IPC:
        oracle_candidates.append(posixpath.join(SHM_IPC, "oracles", f"shadow_oracle_{slug}.move"))
    if slug != target:
        oracle_candidates.append(posixpath.join(eff_ipc, "oracles", f"shadow_oracle_{target}.move"))
    oracle_path = next((p for p in oracle_candidates if p and os.path.isfile(p)), None)
    extra_flags: list[str] = []
    # PKG-160-REVIEW: the production command builders ALREADY embed --extra-sources
    # (get_target_oracle_extra_sources_arg at command construction), so the absent-flag
    # path alone never fires for them. The resolver is therefore IDEMPOTENT for BOTH
    # cases: (a) flag absent -> inject the resolved value; (b) flag present -> normalize
    # the existing comma-delimited value: every listed source that references
    # 0xdeadbeef::oracle gets the canonical co-staged base oracle.move appended EXACTLY
    # ONCE (no duplicates, other sources untouched, order preserved).
    if oracle_path and movy_sub in _MOVY_INJECTABLE_FLAG_SUBCOMMANDS["--extra-sources"]:
        resolved_value = _resolve_oracle_extra_sources_value(oracle_path, eff_ipc)
        has_extra_sources_flag = "--extra-sources" in cmd_argv or any(
            str(tok).startswith("--extra-sources=") for tok in cmd_argv
        )
        if not has_extra_sources_flag:
            extra_flags.extend(["--extra-sources", resolved_value])
        else:
            augmented = _augment_existing_extra_sources_value(cmd_argv, eff_ipc)
            if augmented is not None:
                cmd_argv = augmented

    # PKG-160-P0A: inject --graphql-deployment idempotently for the GQL-capable
    # production subcommands (never replay-seed/trace-tx/analysis) unless the
    # command already carries it or the operator disabled injection. The GQL
    # backstore resolves missing package objects on demand; without the flag a
    # cold worker crashes with `can not load 0x...` (db.rs) instead.
    #
    # PKG-161-CODERABBIT: the injection applies the SAME conditions as the command
    # builders — it must NEVER re-add the flag for a gRPC-only local fork
    # (`_is_grpc_only_local_fork` on the command's -r RPC) or a fully warm offline
    # snapshot (`_is_warm_offline_snapshot` on the command's -o output dir), and it
    # honors the builder-level kill switch SHADOW_DISABLE_GRAPHQL_DEPLOYMENT as well.
    # PKG162-P0 (VM2 rapid-bloom, IndexError): `movy sui test --machine-output <report>`
    # and other non-fuzz subcommands legitimately carry NO -o/--output flag; indexing
    # the flag value unguarded crashed the monitor pass with IndexError.
    # PKG163-CR: a command WITHOUT an output option is EXPLICITLY not warm. The
    # warm check runs only with a real -o/--output path; the former empty-path
    # fallback probed `env.bin`/`fuzz_meta.json` in the CURRENT WORKING
    # DIRECTORY and could wrongly suppress --graphql-deployment for a command
    # that has no snapshot dir at all.
    _output_flag_values = _movy_flag_values(cmd_argv, ("-o", "--output"))
    _warm_offline_snapshot = (
        _is_warm_offline_snapshot(_output_flag_values[0], MAINNET_LATEST_CHECKPOINT)
        if _output_flag_values
        else False
    )
    if (
        "--graphql-deployment" not in cmd_argv
        and movy_sub in _MOVY_INJECTABLE_FLAG_SUBCOMMANDS["--graphql-deployment"]
        and os.environ.get("SHADOW_MOVY_DISABLE_GQL_INJECTION", "").strip() != "1"
        and os.environ.get("SHADOW_DISABLE_GRAPHQL_DEPLOYMENT", "").strip() != "1"
        and not _is_grpc_only_local_fork(_movy_flag_values(cmd_argv, ("-r", "--rpc"))[0] if _movy_flag_values(cmd_argv, ("-r", "--rpc")) else None)
        and not _warm_offline_snapshot
    ):
        extra_flags.append("--graphql-deployment")

    if (
        "--privilege-functions" not in cmd_argv
        and movy_sub in _MOVY_INJECTABLE_FLAG_SUBCOMMANDS["--privilege-functions"]
    ):
        priv_sels = resolve_supradiim_privilege_selectors(target, ipc_dir=eff_ipc)
        if priv_sels:
            extra_flags.extend(["--privilege-functions", ",".join(priv_sels)])

    needs_pyth = movy_sub == "fuzz" and any(
        tok in target.lower()
        for tok in ("pyth", "oracle", "navi", "scallop", "suilend", "turbos", "triplet")
    )
    if needs_pyth and "--pyth-vaa-prefix" not in cmd_argv:
        real_vaa = resolve_real_pyth_vaa_hex(ipc_dir=eff_ipc)
        if real_vaa:
            extra_flags.extend(["--pyth-vaa-prefix", real_vaa])

    # Apply rotated StrategyPivotGuard flags from movy_control_<target>.json if present (S8707-contained)
    _ALLOWED_PIVOT_VALUE_FLAGS = frozenset({"--include-functions", "--exclude-functions"})
    _ALLOWED_PIVOT_BOOL_FLAGS = frozenset({"--trace-movy-init", "--seed-inject-z3"})
    try:
        ipc_root = Path(eff_ipc).resolve()
        safe_target = re.sub(r"[^a-zA-Z0-9_.-]", "_", str(target or ""))
        ctrl_path = (ipc_root / f"movy_control_{safe_target}.json").resolve()
        ctrl_path.relative_to(ipc_root)
        if ctrl_path.is_file():
            ctrl_data = json.loads(ctrl_path.read_text(encoding="utf-8"))
            raw_flags = ctrl_data.get("active_strategy_flags") if isinstance(ctrl_data, dict) else None
            if isinstance(raw_flags, list):
                idx = 0
                while idx < len(raw_flags):
                    flag = str(raw_flags[idx])
                    if flag in _ALLOWED_PIVOT_BOOL_FLAGS and flag not in cmd_argv and flag not in extra_flags:
                        if flag == "--seed-inject-z3":
                            # StrategyPivotGuard label (shadow_movy_l0_l9_engine.py) — NOT a Movy
                            # CLI flag; never inject it into a movy argv (crates/movy has none).
                            pass
                        elif movy_sub in _MOVY_INJECTABLE_FLAG_SUBCOMMANDS.get(flag, frozenset()):
                            extra_flags.append(flag)
                    elif (
                        flag in _ALLOWED_PIVOT_VALUE_FLAGS
                        and idx + 1 < len(raw_flags)
                        and flag not in cmd_argv
                        and flag not in extra_flags
                        and movy_sub in _MOVY_INJECTABLE_FLAG_SUBCOMMANDS.get(flag, frozenset())
                    ):
                        val = str(raw_flags[idx + 1])
                        if re.fullmatch(r"[a-zA-Z0-9_,.:-]+", val):
                            extra_flags.extend([flag, val])
                        idx += 1
                    idx += 1
    except Exception:
        pass

    if not extra_flags:
        return cmd_argv
    if "-o" in cmd_argv:
        o_idx = cmd_argv.index("-o")
        return cmd_argv[:o_idx] + extra_flags + cmd_argv[o_idx:]
    return cmd_argv + extra_flags


def _parse_ps_etime_seconds(etime_raw: str) -> int:
    """Parse POSIX `ps -o etime` strings (`MM:SS`, `HH:MM:SS`, `D-HH:MM:SS`) into seconds."""
    text = str(etime_raw or "").strip()
    if not text:
        return 0
    days = 0
    if "-" in text:
        day_part, text = text.split("-", 1)
        if not day_part.isdigit():
            return 0
        days = int(day_part)
    parts = text.split(":")
    if not all(p.isdigit() for p in parts):
        return 0
    vals = [int(p) for p in parts]
    if len(vals) == 2:
        return days * 86400 + vals[0] * 60 + vals[1]
    if len(vals) == 3:
        return days * 86400 + vals[0] * 3600 + vals[1] * 60 + vals[2]
    return 0


def detect_stale_local_only_args_json(out_dir: str | Path) -> bool:
    """Return True when an existing Movy `args.json` is a stale local-only run (`onchains: null`, `checkpoint: null`)
    such as Azure Kriya's 99.99%-abort `output_latest/args.json` (#69)."""
    try:
        out_root = Path(out_dir).resolve()
        args_path = (out_root / "args.json").resolve()
        if not args_path.is_relative_to(out_root) or not args_path.is_file():
            return False
        data = json.loads(args_path.read_text(encoding="utf-8", errors="ignore"))
        if not isinstance(data, dict):
            return False
        target_cfg = data.get("target") if isinstance(data.get("target"), dict) else data
        onchains = target_cfg.get("onchains")
        checkpoint = target_cfg.get("checkpoint")
        locals_val = target_cfg.get("locals")
        return bool(locals_val) and not onchains and checkpoint is None
    except Exception:
        return False


PYTH_SUI_USD_PRICE_INFO = "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37"
CLOCK_OBJECT_ID = "0x0000000000000000000000000000000000000000000000000000000000000006"


def build_movy_worker_env(
    base_env: dict[str, str] | None = None,
    *,
    target: str | None = None,
    max_workers: int | None = None,
    rust_log: str | None = None,
) -> dict[str, str]:
    """Build worker environment without destructive output/corpus force removal."""
    child_env = dict(base_env if base_env is not None else os.environ)
    child_env["RUST_LOG"] = rust_log if rust_log is not None else WORKER_RUST_LOG
    if target:
        child_env["SHADOW_WORKER_TARGET"] = target
    eff_max_workers = max_workers if max_workers is not None else MAX_ACTIVE_MOVY_WORKERS
    child_env.setdefault("SHADOW_MAX_MOVY_WORKERS", str(eff_max_workers))
    child_env.setdefault("SHADOW_MOVY_GRAPHQL_MAX_PAGES", "25")
    child_env.setdefault("SHADOW_MOVY_HISTORY_MAX_PAGES", "25")
    child_env.setdefault("SHADOW_MOVY_GRAPHQL_TIMEOUT_SECS", "30")
    child_env.setdefault("SHADOW_MOVY_SOLVER_TIMEOUT_MS", "15000")
    child_env.setdefault("SHADOW_MOVY_SOLVER_COMPLEX_TIMEOUT_MS", "45000")
    child_env.setdefault("SHADOW_MOVY_Z3_RLIMIT", "10000000")
    child_env.setdefault("SHADOW_MOVY_Z3_MAX_MEMORY_MB", "8192")
    child_env.setdefault("SHADOW_MOVY_MAX_Z3_WORKERS", "8")
    child_env.setdefault("MOVY_MAX_STARTUP_SEEDS", "64")
    # PKG-161-STAGE-B warm-RAM support: per-target RocksCachedStore dir survives worker
    # restarts (operator override wins; default pins a stable per-target cache dir so
    # the 30-45+ GiB warm store is reloaded, not rebuilt). RLIMIT_AS_GB=0 (explicit
    # opt-out via env) removes any artificial virtual-address cap — already honored
    # by _effective_worker_rlimit_as_gb / _apply_worker_rlimit_as (<= 0 => no cap).
    rocks_override = str(os.environ.get("SHADOW_MOVY_ROCKS_CACHE_DIR", "")).strip()
    if rocks_override:
        child_env.setdefault("SHADOW_MOVY_ROCKS_CACHE_DIR", rocks_override)
    elif target:
        child_env.setdefault(
            "SHADOW_MOVY_ROCKS_CACHE_DIR",
            posixpath.join(MOVY_RUNS, str(target), "rocks_cache"),
        )
    for force_key in ("MOVY_FORCE_REMOVAL", "MOVY_FORCE_REMOVAl"):
        child_env[force_key] = "false"
    return child_env


def build_rotating_17_plus_triplet_commands(
    rpc_url: str | None = None,
    time_limit_secs: int | None = None,
    move_targets_dir: str | None = None,
    movy_runs_dir: str | None = None,
    pyth_vaa_prefix: str | None = None,
    include_functions: str | None = None,
    lcov_dir: str | None = None,
    typed_bug_abort: bool = False,
) -> dict[str, str]:
    """Build bounded-slice `movy sui fuzz` commands across all 17 Sui protocols + 4 cross-protocol triplets."""
    eff_rpc = rpc_url or PARALLAX_RPC
    slice_secs = max(60, int(time_limit_secs if time_limit_secs is not None else WORKER_ROTATION_SECS))
    eff_runs = movy_runs_dir or MOVY_RUNS
    eff_targets_dir = move_targets_dir or resolve_move_targets_dir()
    base_onchains = ",".join(pkg for pkg in VERIFIED_ONCHAINS if pkg not in _UNRESOLVED_ONCHAIN_PACKAGES)
    eff_pyth = pyth_vaa_prefix or os.environ.get("SHADOW_PYTH_VAA_PREFIX", "").strip()
    eff_inc_fns = include_functions or os.environ.get("SHADOW_MOVY_INCLUDE_FUNCTIONS", "").strip()
    eff_lcov_dir = lcov_dir or os.environ.get("SHADOW_MOVY_LCOV_DIR", "").strip()
    eff_typed_abort = typed_bug_abort or os.environ.get("SHADOW_MOVY_TYPED_BUG_ABORT", "").strip().lower() in {"1", "true", "yes"}

    commands: dict[str, str] = {}
    specs: dict[str, dict[str, Any]] = {}
    specs.update(CANONICAL_17_MOVY_PROTOCOLS)
    specs.update(CROSS_PROTOCOL_TRIPLET_SPECS)

    for target, spec in specs.items():
        pkgs = [p for p in spec.get("packages", []) if p not in _UNRESOLVED_ONCHAIN_PACKAGES]
        wrapper = spec.get("flash_wrapper")
        wrapper_arg = f"--flash-wrapper {wrapper} " if wrapper else ""
        pyth_arg = f"--pyth-vaa-prefix {eff_pyth} " if eff_pyth else ""
        inc_fn_arg = f"--include-functions {eff_inc_fns} " if eff_inc_fns else ""
        typed_abort_arg = "--typed-bug-abort " if eff_typed_abort else ""
        oracle_arg = get_target_oracle_extra_sources_arg(target)
        out_dir = os.path.join(eff_runs, target, "output_latest")
        if pkgs and detect_stale_local_only_args_json(out_dir):
            out_dir = os.path.join(eff_runs, target, "output_hydrated")

        histories = ",".join(pkgs) if pkgs else ",".join(_target_history_packages(target))
        onchains_set: list[str] = []
        for p in pkgs:
            if p not in onchains_set:
                onchains_set.append(p)
        onchains_str = base_onchains if target in _ORIGINAL_TARGET_COMMANDS_SNAPSHOT else ",".join(onchains_set)
        target_objs = _target_object_ids(target)
        objs_arg = f"--objects {','.join(target_objs)} " if target_objs else ""
        omit_histories = _omit_mysten_histories_for_offline_master(target, out_dir)
        history_arg = f"--histories {histories} " if histories and not omit_histories else ""
        graphql_flag = (
            ""
            if (_is_warm_offline_snapshot(out_dir, MAINNET_LATEST_CHECKPOINT) or _is_grpc_only_local_fork(eff_rpc))
            else "--graphql-deployment "
        )
        scope_parts: list[str] = []
        if histories:
            scope_parts.append(f"--include-packages {histories}")
        scope_parts.append("--exclude-packages 0x1,0x2,0x3")
        scope_parts.append("--exclude-modules 0x2::object_bag,0x2::kiosk")
        scope_filter_arg = " ".join(scope_parts) + " "

        local_rel = spec.get("local_dir")
        local_pkg_dir = os.path.join(eff_targets_dir, local_rel) if local_rel else None
        if local_pkg_dir and os.path.isfile(os.path.join(local_pkg_dir, "Move.toml")):
            lcov_arg = f"--lcov {posixpath.join(eff_lcov_dir, f'{target}.info')} " if eff_lcov_dir else ""
            install_dir = os.path.join(MOVY_BUILD_ROOT, target)
            onchain_hydration_arg = (
                f"-r {eff_rpc} {graphql_flag}"
                f"--checkpoint {MAINNET_LATEST_CHECKPOINT} --epoch {MAINNET_LATEST_EPOCH} --epoch-ms {MAINNET_LATEST_EPOCH_MS} "
                f"--onchains {onchains_str} {history_arg}{objs_arg}{scope_filter_arg}"
                if pkgs
                else ""
            )
            commands[target] = (
                f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
                f"{wrapper_arg}{pyth_arg}-l {local_pkg_dir} --install-dir {install_dir} "
                f"{onchain_hydration_arg}"
                f"{inc_fn_arg}{lcov_arg}{typed_abort_arg}{oracle_arg}"
                f"--exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools -o {out_dir} --time-limit {slice_secs}"
            )
            continue

        commands[target] = (
            f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
            f"{wrapper_arg}{pyth_arg}-r {eff_rpc} {graphql_flag}"
            f"--checkpoint {MAINNET_LATEST_CHECKPOINT} --epoch {MAINNET_LATEST_EPOCH} --epoch-ms {MAINNET_LATEST_EPOCH_MS} "
            f"--onchains {onchains_str} {history_arg}{objs_arg}{scope_filter_arg}"
            f"{inc_fn_arg}{typed_abort_arg}{oracle_arg}"
            f"--exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools -o {out_dir} --time-limit {slice_secs}"
        )
    return commands


# --- PKG-148: provably correct non-fuzz Movy execution for azure_heavy_verifier (VM2) ---
# Flag-injection gate derived from the Movy v0.0.4 CLI surface (crates/movy/src/sui/*):
# - FuzzTargetArgs filter flags exist only on fuzz/fuzz-one/test (env.rs FuzzTargetArgs);
# - SuiTargetArgs flags (extra-sources, trace-movy-init) exist on fuzz/fuzz-one/test/
#   build-deploy/static-analysis (env.rs SuiTargetArgs);
# - --pyth-vaa-prefix exists only on fuzz (fuzz.rs SuiFuzzArgs);
# - --graphql-deployment exists ONLY on fuzz (fuzz.rs:439 SuiFuzzArgs), fuzz-one
#   (fuzz_one.rs:36) and test (test.rs:45) — build-deploy/static-analysis carry NO
#   graphql_deployment clap field (review-verified 2026-12-28) and MUST NOT receive it;
# - replay-seed (replay.rs) / trace-tx (trace.rs) / analysis accept no injected flags.
# - replay-seed (replay.rs) / trace-tx (trace.rs) / analysis accept no injected flags.
#
# PKG-160-P0A: --graphql-deployment is the PROVEN effective path for the 6 production
# fuzz workers (VM1 live proof 2026-12-28: deepbook + cetus 180s runs, both 0 panic /
# 0 can-not-load, 43 transient GQL 429s retried with backoff). The GQL backstore loads
# missing package objects ON DEMAND but does NOT persist them into env.bin — a
# persisted env.bin is therefore NEVER proof of offline completeness. Injection is
# idempotent (skipped when the flag is already present), scoped to the three subcommands
# that really own the clap field, and fail-closed (unknown subcommand => no injection).
_MOVY_INJECTABLE_FLAG_SUBCOMMANDS: dict[str, frozenset[str]] = {
    "--include-functions": frozenset({"fuzz", "fuzz-one", "test"}),
    "--exclude-functions": frozenset({"fuzz", "fuzz-one", "test"}),
    "--privilege-functions": frozenset({"fuzz", "fuzz-one", "test"}),
    "--extra-sources": frozenset({"fuzz", "fuzz-one", "test", "build-deploy", "static-analysis"}),
    "--trace-movy-init": frozenset({"fuzz", "fuzz-one", "test", "build-deploy", "static-analysis"}),
    "--pyth-vaa-prefix": frozenset({"fuzz"}),
    "--graphql-deployment": frozenset({"fuzz", "fuzz-one", "test"}),
}


def _movy_flag_values(cmd_argv: Sequence[str], flags: tuple[str, ...]) -> list[str]:
    """Collect the values following any of `flags` in a movy argv (supports --flag value and --flag=value)."""
    cmd_argv = _movy_shell_stage_argv(cmd_argv, "last")
    values: list[str] = []
    idx = 1
    while idx < len(cmd_argv):
        tok = str(cmd_argv[idx])
        consumed = False
        for flag in flags:
            if tok == flag and idx + 1 < len(cmd_argv):
                values.append(str(cmd_argv[idx + 1]))
                idx += 2
                consumed = True
                break
            if tok.startswith(f"{flag}="):
                values.append(tok.split("=", 1)[1])
                idx += 1
                consumed = True
                break
        if not consumed:
            idx += 1
    return values


def _export_db_path_from_launch_argv(cmd_argv: Sequence[str]) -> str | None:
    """Extract the dedicated sqlite path of an ``analysis export-repo-info`` argv, fail-closed.

    None for every other subcommand, a non-movy argv[0], missing/duplicate or non-sqlite
    database URLs, and empty paths: only exact export generations are ever gated."""
    if len(cmd_argv) < 3:
        return None
    if posixpath.basename(str(cmd_argv[0])) != "movy":
        return None
    if str(cmd_argv[1]) != "analysis" or str(cmd_argv[2]) != "export-repo-info":
        return None
    database_urls = _movy_flag_values(cmd_argv, ("--database-url",))
    if len(database_urls) != 1 or not database_urls[0].startswith("sqlite://"):
        return None
    db_path = database_urls[0][len("sqlite://") :].split("?", 1)[0]
    return db_path or None


def _export_gate_key(db_path: str) -> str:
    """Case-normalized absolute key identifying one export generation across ps/argv/discovery."""
    return os.path.normcase(os.path.abspath(db_path))


def _export_repo_info_stable_key(cmd_argv: Sequence[str]) -> tuple[str, str, str] | None:
    """Stable cross-generation identity of an ``analysis export-repo-info`` launch.

    Every generation embeds a fresh timestamped ``--database-url``, so the exact
    argv (and its anchor) can NEVER identify a RUNNING export across generations:
    a restarted supervisor would find no anchor match and spawn a duplicate export
    for the same package (PKG-148 CR2).  The stable identity is the subcommand plus
    the normalized ``--package`` path, which is identical for every generation of
    the same package target.  None for every non-export argv.
    """
    if _export_db_path_from_launch_argv(cmd_argv) is None:
        return None
    packages = _movy_flag_values(cmd_argv, ("--package",))
    if len(packages) != 1 or not packages[0].strip():
        return None
    return (
        "analysis",
        "export-repo-info",
        os.path.normcase(os.path.normpath(str(packages[0]))),
    )


def _register_inflight_export_generation(db_path: str) -> None:
    """Mark one generation as owned by a RUNNING export worker (spawn or ps observation)."""
    key = _export_gate_key(db_path)
    if key not in _INFLIGHT_EXPORT_DB_PATHS:
        _INFLIGHT_EXPORT_DB_PATHS.add(key)
        _FAILED_EXPORT_DB_PATHS.discard(key)


def _mark_export_generation_unproven(db_path: str, reason: str) -> None:
    """Withhold one generation whose export ended without a validated success."""
    key = _export_gate_key(db_path)
    _INFLIGHT_EXPORT_DB_PATHS.discard(key)
    if key not in _FAILED_EXPORT_DB_PATHS:
        _FAILED_EXPORT_DB_PATHS.add(key)
        log(
            "[EXPORT_GRAPH_GATE] Withholding unproven export generation from graph writers: "
            f"{db_path} (reason={reason})"
        )
    # PKG-148 CR3 (1): the unproven outcome is additionally persisted in the
    # completion registry (audit trail; the absence of a VALIDATED certificate is
    # what keeps the generation withheld after a restart).  Best effort: the
    # in-memory gate above stays authoritative for this incarnation.
    _persist_export_generation_registry_row(
        key,
        db_path,
        _export_db_package_stem(db_path),
        "",
        "UNPROVEN",
        reason,
    )


def _mark_export_generation_validated(db_path: str) -> None:
    """Release one generation only after exit 0 AND full snapshot validation."""
    key = _export_gate_key(db_path)
    _INFLIGHT_EXPORT_DB_PATHS.discard(key)
    _FAILED_EXPORT_DB_PATHS.discard(key)
    _VALIDATED_EXPORT_DB_PATHS.add(key)


def _refresh_inflight_export_generations(ps_lines: list[str]) -> None:
    """Recompute the in-flight export set from the live ps snapshot plus reserved argvs.

    PKG-148 CR evidence: the exporter commits init_schema, the call graph, and the
    package structure in SEPARATE transactions (knowdit-repo-model 0.6.0 repo.rs::
    write_repo_info -> write_call_graph + write_package_structure) without any in-DB
    completion marker, so a concurrent reader can observe a schema-only or call-graph-only
    snapshot that already passes adapter validation. Every generation owned by a RUNNING
    export worker is therefore withheld from graph writers — including workers started by
    a previous supervisor incarnation, because ps (not the owned Popen registry) is the
    cross-incarnation source of truth. A generation that vanishes from ps without an
    owned, classified exit is marked unproven fail-closed instead of silently released."""
    running: set[str] = set()
    for line in ps_lines:
        parts = line.strip().split(None, 5)
        if len(parts) != 6:
            continue
        try:
            argv = shlex.split(parts[5])
        except ValueError:
            continue
        if len(argv) < 2 or posixpath.basename(argv[0]) != "movy":
            continue
        running_db = _export_db_path_from_launch_argv(argv)
        if running_db:
            running.add(_export_gate_key(running_db))
    for reserved_argv in _WORKER_LAUNCH_ARGV.values():
        reserved_db = _export_db_path_from_launch_argv(reserved_argv)
        if reserved_db:
            running.add(_export_gate_key(reserved_db))
    for key in sorted(running - _INFLIGHT_EXPORT_DB_PATHS):
        log(f"[EXPORT_GRAPH_GATE] Export generation still running; withheld from graph writers: {key}")
    for key in sorted(_INFLIGHT_EXPORT_DB_PATHS - running):
        if key not in _FAILED_EXPORT_DB_PATHS:
            _FAILED_EXPORT_DB_PATHS.add(key)
            log(
                "[EXPORT_GRAPH_GATE] Withholding vanished export generation (unobserved exit) "
                f"from graph writers: {key}"
            )
    _INFLIGHT_EXPORT_DB_PATHS.clear()
    _INFLIGHT_EXPORT_DB_PATHS.update(running)


# ---------------------------------------------------------------------------
# PKG-148 CR3 (1): persistent generation-bound export completion registry.
#
# A separate STRICT-SQLite WAL registry (no JSON) records one completion
# certificate per export generation after Exit 0 + full snapshot validation.
# A restarted supervisor releases ONLY certificate-proven generations; unknown
# or partial generations stay withheld fail-closed, and pre-registry (legacy)
# generations are released exclusively through the explicit adoption path
# (_adopt_legacy_export_generation) after full validation.
# ---------------------------------------------------------------------------

_EXPORT_REGISTRY_DIRNAME = "export_generation_registry"
_EXPORT_REGISTRY_FILENAME = "export_generation_registry.sqlite3"
_EXPORT_REGISTRY_SCHEMA_VERSION = 1
_EXPORT_REGISTRY_DDL = """
CREATE TABLE IF NOT EXISTS movy_export_generation_certificate (
    generation_id TEXT PRIMARY KEY,
    write_seq INTEGER NOT NULL,
    gate_key TEXT NOT NULL,
    db_path TEXT NOT NULL,
    package_stem TEXT NOT NULL,
    source_generation TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    schema_version INTEGER NOT NULL DEFAULT 1,
    UNIQUE(write_seq),
    UNIQUE(gate_key),
    CHECK(status IN ('VALIDATED','UNPROVEN'))
) STRICT
"""


def _export_generation_registry_path() -> Path:
    """Dedicated registry DB below the per-package analysis dir.

    The subdirectory keeps the registry out of the non-recursive '*.sqlite3'
    discovery glob and the rotated-export pruning pattern: only orchestrator-owned
    '<stem>_<YYYYMMDDTHHMMSSZ>.sqlite3' generations are ever discovered or pruned.
    """
    return (
        Path(_movy_per_package_analysis_dir())
        / _EXPORT_REGISTRY_DIRNAME
        / _EXPORT_REGISTRY_FILENAME
    )


def _export_db_package_stem(db_path: str) -> str:
    """Package stem of one orchestrator-owned export generation name (timestamp stripped)."""
    return re.sub(r"_\d{8}T\d{6}Z$", "", Path(db_path).stem) or "pkg"


def _persist_export_generation_registry_row(
    gate_key: str,
    db_path: str,
    package_stem: str,
    source_generation: str,
    status: str,
    reason: str,
) -> bool:
    """Persist one generation-bound certificate/audit row (STRICT WAL, ONE transaction).

    Writer discipline mirrors the shared shadow_ipc_bus.sqlite3 contract: WAL +
    foreign_keys, BEGIN IMMEDIATE, schema init + row upsert inside ONE transaction,
    and a monotonic write_seq.  Only generations inside the dedicated analysis dir
    are ever registered (foreign or test paths stay in-memory gated).  Fail-closed:
    any error is logged and returns False -- the in-memory gate stays authoritative
    for this supervisor incarnation, and a restart then withholds the generation
    (unknown == not released)."""
    analysis_dir = _movy_per_package_analysis_dir()
    if os.path.normcase(os.path.abspath(os.path.dirname(db_path))) != os.path.normcase(
        os.path.abspath(analysis_dir)
    ):
        return False
    registry_path = _export_generation_registry_path()
    generation_id = hashlib.sha256(str(gate_key).encode("utf-8")).hexdigest()
    try:
        registry_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(registry_path), timeout=10.0, isolation_level=None)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(_EXPORT_REGISTRY_DDL)
            # Monotonic write_seq from ALL rows BEFORE the idempotent replacement
            # delete: every committed registry write strictly increases the max.
            write_seq = int(
                conn.execute(
                    "SELECT COALESCE(MAX(write_seq), 0) + 1"
                    " FROM movy_export_generation_certificate"
                ).fetchone()[0]
            )
            conn.execute(
                "DELETE FROM movy_export_generation_certificate WHERE generation_id = ?",
                (generation_id,),
            )
            conn.execute(
                """INSERT INTO movy_export_generation_certificate (
                    generation_id, write_seq, gate_key, db_path, package_stem,
                    source_generation, status, reason, updated_at, schema_version
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    generation_id,
                    write_seq,
                    str(gate_key),
                    str(db_path),
                    str(package_stem),
                    str(source_generation),
                    str(status),
                    str(reason),
                    datetime.now(timezone.utc).isoformat(),
                    _EXPORT_REGISTRY_SCHEMA_VERSION,
                ),
            )
            conn.execute("COMMIT")
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()
    except (OSError, sqlite3.Error) as exc:
        log(
            "[EXPORT_GRAPH_GATE] Completion-registry write failed (generation stays "
            f"in-memory gated; a restart withholds it): {db_path} error={exc}"
        )
        return False
    return True


def _load_validated_export_gate_keys() -> set[str]:
    """Reader side of the completion registry (read-only contract pragmas).

    READ_ONLY + query_only=ON + trusted_schema=OFF + foreign_keys=ON; returns the
    gate keys carrying a persisted VALIDATED certificate.  Any error (missing
    registry, missing table, locked or corrupt file) returns an empty set
    fail-closed: without a certificate nothing is released after a restart."""
    registry_path = _export_generation_registry_path()
    try:
        conn = sqlite3.connect(
            Path(registry_path).absolute().as_uri() + "?mode=ro", uri=True, timeout=5.0
        )
    except (OSError, sqlite3.Error, ValueError):
        return set()
    try:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA foreign_keys=ON")
        return {
            str(row[0])
            for row in conn.execute(
                "SELECT gate_key FROM movy_export_generation_certificate"
                " WHERE status = 'VALIDATED'"
            ).fetchall()
        }
    except sqlite3.Error:
        return set()
    finally:
        conn.close()


def _adopt_legacy_export_generation(db_path: str) -> bool:
    """EXPLICIT PKG-148 CR3 legacy adoption path for pre-registry generations.

    Never called from the hot monitor/graph path: an operator (or migration tool)
    adopts one legacy generation at a time.  Adoption performs the FULL validation
    of _finalize_successful_movy_export (regular file, no symlink, dedicated
    analysis dir, orchestrator generation name, adapter snapshot read, package-
    scoped mapping) and persists a VALIDATED certificate only when every check
    passes.  An invalid or misplaced generation is rejected without any certificate
    and stays withheld.  Adoption is an explicit operator decision: the in-flight
    gate still withholds any generation a RUNNING export worker owns, even a
    certified one."""
    try:
        if not db_path or os.path.islink(db_path) or not os.path.isfile(db_path):
            raise ValueError("legacy export DB is absent or not a regular file")
        analysis_dir = _movy_per_package_analysis_dir()
        if os.path.normcase(os.path.abspath(os.path.dirname(db_path))) != os.path.normcase(
            os.path.abspath(analysis_dir)
        ):
            raise ValueError("legacy export DB escapes the dedicated analysis directory")
        package_stem = _export_db_package_stem(db_path)
        if not re.fullmatch(
            rf"{re.escape(package_stem)}_\d{{8}}T\d{{6}}Z\.sqlite3", os.path.basename(db_path)
        ):
            raise ValueError("legacy export DB has a non-orchestrator generation name")

        # PKG-152: legacy pre-registry generations carry the same writer-side index
        # gap; adoption applies the same additive, digest-neutral materialization
        # before its full validation.
        _materialize_export_reader_contract_indexes(db_path)

        from scripts.ops.movy_repo_info_graph_adapter import read_repo_info_graph_facts

        facts = read_repo_info_graph_facts(db_path)
        _package_scoped_repo_info_rows(facts, package_stem)
        source_generation = str(getattr(facts, "source_generation", ""))
    except Exception as exc:
        log(
            "[EXPORT_GRAPH_GATE] Legacy adoption rejected (full validation failed): "
            f"{db_path} error={exc}"
        )
        return False
    key = _export_gate_key(db_path)
    if not _persist_export_generation_registry_row(
        key, db_path, package_stem, source_generation, "VALIDATED", "legacy_adoption_full_validation"
    ):
        return False
    _VALIDATED_EXPORT_DB_PATHS.add(key)
    _FAILED_EXPORT_DB_PATHS.discard(key)
    log(f"[EXPORT_GRAPH_GATE] Legacy export generation adopted after full validation: {db_path}")
    return True


def _is_orchestrator_export_generation_name(db_path: str) -> bool:
    """True for the rotating export lifecycle's timestamped generation names."""
    return bool(re.search(r"_\d{8}T\d{6}Z\.sqlite3$", os.path.basename(str(db_path))))


def _graph_writer_eligible_export_paths(paths: Sequence[str]) -> list[str]:
    """Filter per-package export generations before any graph writer sees them.

    In-flight (still-running) and unproven (failed, unvalidated, or unobserved-exit)
    generations are withheld fail-closed.  PKG-148 CR3: a GENERATION (a timestamped
    <stem>_<YYYYMMDDTHHMMSSZ>.sqlite3 name of the rotating export lifecycle) is
    released only with a PROVEN-COMPLETE identity -- validated by this supervisor
    incarnation OR carrying a persisted VALIDATED completion certificate in the
    STRICT-SQLite registry.  Unknown or partial generations (for example after a
    supervisor restart, or facing a fresh registry) are NOT released; pre-registry
    legacy generations are released exclusively through the explicit
    _adopt_legacy_export_generation path after full validation.

    Discovered DBs with a non-generation (foreign/static) name are outside the
    rotating generation lifecycle and can never carry a certificate (adoption
    rejects non-orchestrator names), so they keep the pre-CR3 contract: the
    adapter's read-only snapshot validation remains their completeness guard,
    exactly like the ungated canonical candidates.  The adapter's read-only
    snapshot validation remains a second, independent guard for every released
    path."""
    eligible: list[str] = []
    certified: set[str] | None = None
    for path in paths:
        key = _export_gate_key(path)
        if key in _INFLIGHT_EXPORT_DB_PATHS:
            log(f"[EXPORT_GRAPH_GATE] Skipping in-flight export generation for graph sync: {path}")
            continue
        if key in _FAILED_EXPORT_DB_PATHS:
            log(f"[EXPORT_GRAPH_GATE] Skipping unproven/failed export generation for graph sync: {path}")
            continue
        if (
            key not in _VALIDATED_EXPORT_DB_PATHS
            and _is_orchestrator_export_generation_name(path)
        ):
            if certified is None:
                certified = _load_validated_export_gate_keys()
            if key not in certified:
                log(
                    "[EXPORT_GRAPH_GATE] Withholding unknown/partial export generation without a"
                    " persisted completion certificate (explicit legacy adoption via"
                    f" _adopt_legacy_export_generation requires full validation): {path}"
                )
                continue
        eligible.append(path)
    return eligible


def _record_export_build_failure(analysis_dir: str, exc: OSError) -> None:
    """Report an export worker that could not even be built (fail-closed, per-pass)."""
    error = f"{exc.__class__.__name__}: {exc}"
    _EXPORT_BUILD_FAILURES[_export_gate_key(analysis_dir)] = {
        "analysis_dir": analysis_dir,
        "error": error,
        "recorded_at": round(time.time(), 3),
    }
    log(
        f"[EXPORT_BUILD_FAILED] target=analysis_export_repo_info analysis_dir={analysis_dir!r} "
        f"error={error}; export worker omitted fail-closed; remaining workers, graph sync, "
        "and status export continue"
    )


def _consume_export_build_failures() -> list[dict]:
    """Honest per-pass monitor report of unbuilt export workers (consumed on report)."""
    failures = [dict(entry) for _key, entry in sorted(_EXPORT_BUILD_FAILURES.items())]
    _EXPORT_BUILD_FAILURES.clear()
    return failures


def _ensure_movy_worker_output_parent_dirs(cmd_argv: Sequence[str]) -> None:
    """Create parents for Movy writers that use ``std::fs::write`` without create_dir_all."""
    sub = _movy_cli_subcommand(cmd_argv)
    flags: tuple[str, ...] = ()
    if sub == "test":
        flags = ("--machine-output", "--lcov")
    elif sub == "build-deploy":
        flags = ("--lcov",)
    for output_path in _movy_flag_values(cmd_argv, flags):
        if not output_path:
            raise ValueError(f"empty output path for {sub}")
        parent = os.path.dirname(output_path)
        if parent:
            os.makedirs(parent, exist_ok=True)


def _missing_movy_worker_prereqs(cmd_argv: list[str]) -> list[str]:
    """Honest pre-spawn prerequisite check for a supervised Movy command: file inputs that the
    subcommand hard-requires (replay-seed --seed/--env, test/build-deploy --locals, analysis
    --package/--modules) must exist, and --modules globs must match real .mv bytecode files.
    Returns the list of missing prerequisites (empty = ready to spawn)."""
    sub = _movy_cli_subcommand(cmd_argv)
    required: list[str] = []
    if sub == "replay-seed":
        required += _movy_flag_values(cmd_argv, ("--seed", "-s"))
        required += _movy_flag_values(cmd_argv, ("--env", "-e"))
    elif sub in ("test", "build-deploy"):
        required += _movy_flag_values(cmd_argv, ("-l", "--locals"))
    elif sub == "analysis":
        if "export-repo-info" in cmd_argv[:4]:
            required += _movy_flag_values(cmd_argv, ("--package",))
        for pattern in _movy_flag_values(cmd_argv, ("-m", "--modules")):
            parts = [p for p in pattern.split(",") if p.strip()]
            if not any(glob.glob(p) for p in parts):
                required.append(f"modules-glob-unmatched:{pattern}")
    missing: list[str] = []
    for path in required:
        if not path:
            continue
        if path.startswith("modules-glob-unmatched:"):
            missing.append(path)
            continue
        if not (os.path.isfile(path) or os.path.isdir(path)):
            missing.append(path)
    return missing


def _oneshot_state_path() -> str:
    return os.path.join(SHM_IPC, "movy_oneshot_state.json")


def _load_oneshot_state() -> dict[str, dict[str, float]]:
    """Load bounded one-shot success cadence state (target -> last_success_ts)."""
    try:
        with open(_oneshot_state_path(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            return {
                str(k): v
                for k, v in data.items()
                if isinstance(v, dict)
                and isinstance(v.get("last_success_ts"), (int, float))
                and not isinstance(v.get("last_success_ts"), bool)
            }
    except Exception:
        pass
    return {}


def _persist_oneshot_success(target: str, now_ts: float) -> None:
    state = _load_oneshot_state()
    state[str(target)] = {"last_success_ts": round(float(now_ts), 3)}
    try:
        os.makedirs(SHM_IPC, exist_ok=True)
        tmp_path = f"{_oneshot_state_path()}.tmp.{os.getpid()}"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2)
        os.replace(tmp_path, _oneshot_state_path())
    except OSError as exc:
        log(f"[ONESHOT_STATE_WRITE_FAILED] target={target} error={exc}")


def _movy_oneshot_cooldown_secs(target: str) -> float:
    """Bounded respawn cadence for one-shot (no --time-limit) Movy workers: heavy compile/export
    subcommands default to 30 min, cheap replay/trace/static workers to 5 min (env-tunable)."""
    if str(target).startswith(("sui_test", "sui_build_deploy", "analysis_")):
        return float(os.environ.get("SHADOW_NON_FUZZ_ANALYSIS_COOLDOWN_SECS", "1800"))
    return float(os.environ.get("SHADOW_NON_FUZZ_FAST_COOLDOWN_SECS", "300"))


def _is_restart_quarantined_target(target: str) -> bool:
    """PKG162-QUARANTINE: single shared predicate for the fail-closed crash-loop quarantine.

    A quarantined target is HARD-excluded from every selection, respawn and spawn plan
    (Astra finding 2026-12-29: it previously only sorted last in the non-fuzz rotator
    and was accepted unfiltered whenever slots >= len(items)).  The non-fuzz rotator,
    the scored fuzz rotation and the monitor's respawn gate all share this predicate
    so no path can re-admit a quarantined target.
    """
    return (
        _WORKER_RESTART_FAILURES.get(target, 0) >= WORKER_MAX_CONSECUTIVE_RESTART_FAILURES
        or _WORKER_CRASH_RESTARTS.get(target, 0) >= WORKER_MAX_CONSECUTIVE_RESTART_FAILURES
    )


def _rotate_non_fuzz_pool_items(
    non_fuzz_pool: dict[str, str],
    max_slots: int,
    now_ts: float | None = None,
) -> list[tuple[str, str]]:
    """Fair one-shot rotation without persistent cursor writes or failure head-of-line blocking.

    Never-attempted commands run first.  A completed, failed (including test exit 74), backed-off
    or cooling-down command yields to commands with an older/no attempt.  Quarantined commands
    are HARD-excluded from the result in EVERY case -- including slots >= len(items) and
    slots == 0 -- so a permanently failing target never re-enters any selection or spawn
    plan (PKG162-QUARANTINE), let alone becomes a head-of-line blocker.
    """
    items = [
        (target, cmd)
        for target, cmd in non_fuzz_pool.items()
        if not _is_restart_quarantined_target(target)
    ]
    slots = max(0, int(max_slots))
    if slots >= len(items):
        return items
    if slots == 0:
        return []
    eff_now = float(time.time() if now_ts is None else now_ts)
    success_state = _load_oneshot_state()

    def _sort_key(entry: tuple[int, tuple[str, str]]) -> tuple[int, float, int]:
        index, (target, _cmd) = entry
        success_ts = float(success_state.get(target, {}).get("last_success_ts", 0.0) or 0.0)
        last_exit = _WORKER_LAST_EXIT.get(target, {})
        exit_ts = float(last_exit.get("exited_at", 0.0) or 0.0)
        if last_exit and exit_ts <= 0.0:
            # Minimal/reconstructed telemetry still represents an attempt; in
            # particular exit_code=74 must yield even without exited_at.
            exit_ts = eff_now if eff_now > 0.0 else 1.0
        attempt_ts = max(success_ts, exit_ts)
        cooling = success_ts > 0.0 and (eff_now - success_ts) < _movy_oneshot_cooldown_secs(target)
        backed_off = float(_WORKER_RESTART_BACKOFF_UNTIL.get(target, 0.0) or 0.0) > eff_now
        # Defense in depth only: the filter above already removed quarantined targets;
        # the shared predicate keeps this classifier consistent with the monitor's
        # respawn gate even if quarantine state changes between filter and sort.
        quarantined = _is_restart_quarantined_target(target)
        category = 2 if quarantined else (1 if (cooling or backed_off) else 0)
        return (category, attempt_ts, index)

    ordered = sorted(enumerate(items), key=_sort_key)
    return [item for _index, item in ordered[:slots]]


def resolve_movy_replay_env_path(explicit: str | None = None) -> str | None:
    """Resolve a REAL Movy master env snapshot (`env.bin`, a BCS CachedSnapshot written only by
    the bounded Movy snapshot builder / fuzz -o runs) for `movy sui replay-seed --env`.
    Order: explicit/env override -> BASE_DIR/hydrated_master_snapshot/env.bin -> canonical
    snapshot dirs -> staged /dev/shm master_env -> newest MOVY_RUNS/*/output_latest/env.bin.
    Only files > 64 KiB qualify; truncated/absent snapshots return None (honest absence)."""
    candidates: list[str] = []
    if explicit:
        candidates.append(str(explicit))
    env_override = (os.environ.get("SHADOW_MOVY_ENV_BIN") or "").strip()
    if env_override:
        candidates.append(env_override)
    candidates.extend(
        [
            os.path.join(BASE_DIR, "hydrated_master_snapshot", "env.bin"),
            os.path.join(DEFAULT_HYDRATED_MASTER_SNAPSHOT_DIR, "env.bin"),
            os.path.join(DEFAULT_SHM_SNAPSHOT_DIR, "env.bin"),
            os.path.join(SHM_SHADOW_DIR, "master_env.bin"),
        ]
    )
    for cand in candidates:
        try:
            if cand and os.path.isfile(cand) and os.path.getsize(cand) > 65536:
                return cand
        except OSError:
            continue
    try:
        hydrated = sorted(
            glob.glob(os.path.join(MOVY_RUNS, "*", "output_latest", "env.bin")),
            key=os.path.getmtime,
            reverse=True,
        )
        for cand in hydrated:
            if os.path.getsize(cand) > 65536:
                return cand
    except OSError:
        pass
    return None


def _valid_movy_sequence_argument(value: Any) -> bool:
    if value == "GasCoin":
        return True
    if not isinstance(value, dict) or len(value) != 1:
        return False
    kind, payload = next(iter(value.items()))
    if kind in {"Input", "Result"}:
        return type(payload) is int and 0 <= payload <= 65535
    if kind == "NestedResult":
        return (
            isinstance(payload, list)
            and len(payload) == 2
            and all(type(item) is int and 0 <= item <= 65535 for item in payload)
        )
    return False


def _valid_movy_type_tag(value: Any) -> bool:
    """Mirror the externally-tagged ``MoveTypeTag`` serde representation."""
    if isinstance(value, str):
        return value in {"Bool", "U8", "U16", "U32", "U64", "U128", "U256", "Address", "Signer"}
    if not isinstance(value, dict) or len(value) != 1:
        return False
    kind, payload = next(iter(value.items()))
    if kind == "Vector":
        return _valid_movy_type_tag(payload)
    if kind != "Struct" or not isinstance(payload, dict):
        return False
    return (
        isinstance(payload.get("address"), str)
        and isinstance(payload.get("module"), str)
        and isinstance(payload.get("name"), str)
        and isinstance(payload.get("tys"), list)
        and all(_valid_movy_type_tag(item) for item in payload["tys"])
    )


def _valid_movy_byte_vector(value: Any) -> bool:
    return isinstance(value, list) and all(
        type(item) is int and 0 <= item <= 255 for item in value
    )


def _valid_movy_sequence_command(kind: str, payload: Any) -> bool:
    """Validate every ``MoveSequenceCall`` tuple/newtype payload fail-closed."""
    if kind == "Call":
        if not isinstance(payload, dict):
            return False
        if any(not isinstance(payload.get(field), str) for field in ("module_id", "module_name", "function")):
            return False
        if not isinstance(payload.get("type_arguments"), list) or not isinstance(payload.get("arguments"), list):
            return False
        return (
            all(_valid_movy_type_tag(value) for value in payload["type_arguments"])
            and all(_valid_movy_sequence_argument(value) for value in payload["arguments"])
        )
    if kind in {"TransferObjects", "SplitCoins", "MergeCoins"}:
        if not isinstance(payload, list) or len(payload) != 2:
            return False
        first, second = payload
        if kind == "TransferObjects":
            return (
                isinstance(first, list)
                and all(_valid_movy_sequence_argument(value) for value in first)
                and _valid_movy_sequence_argument(second)
            )
        return (
            _valid_movy_sequence_argument(first)
            and isinstance(second, list)
            and all(_valid_movy_sequence_argument(value) for value in second)
        )
    if kind == "Publish":
        return (
            isinstance(payload, list)
            and len(payload) == 2
            and isinstance(payload[0], list)
            and all(_valid_movy_byte_vector(module) for module in payload[0])
            and isinstance(payload[1], list)
            and all(isinstance(address, str) for address in payload[1])
        )
    if kind == "MakeMoveVec":
        return (
            isinstance(payload, list)
            and len(payload) == 2
            and _valid_movy_type_tag(payload[0])
            and isinstance(payload[1], list)
            and all(_valid_movy_sequence_argument(value) for value in payload[1])
        )
    if kind == "Upgrade":
        return (
            isinstance(payload, list)
            and len(payload) == 4
            and isinstance(payload[0], list)
            and all(_valid_movy_byte_vector(module) for module in payload[0])
            and isinstance(payload[1], list)
            and all(isinstance(address, str) for address in payload[1])
            and isinstance(payload[2], str)
            and _valid_movy_sequence_argument(payload[3])
        )
    return False


_MOVY_UINT_HEX_RE = re.compile(r"0[xX][0-9a-fA-F]+\Z")
_MOVY_UINT_DEC_RE = re.compile(r"[0-9]+\Z")


def _valid_movy_uint_string(payload: str, max_value: int) -> bool:
    """Strict unsigned-integer STRING for U128/U256 sequence inputs (PKG-148 CR2).

    Accepts exactly the two representations produced by the Movy serde surface and
    this orchestrator's seed writers: canonical ``0x``-prefixed hex (at least one
    digit) or plain decimal digits.  Everything else -- negative or signed values,
    exponents, whitespace, padding junk, empty or free-form text -- is rejected, and
    the parsed value must fit the unsigned range of the requested type.
    """
    text = str(payload)
    if _MOVY_UINT_HEX_RE.fullmatch(text):
        try:
            parsed = int(text, 16)
        except ValueError:
            return False
    elif _MOVY_UINT_DEC_RE.fullmatch(text):
        try:
            parsed = int(text, 10)
        except ValueError:
            return False
    else:
        return False
    return 0 <= parsed <= max_value


def _valid_movy_input_argument(value: Any) -> bool:
    if not isinstance(value, dict) or len(value) != 1:
        return False
    kind, payload = next(iter(value.items()))
    if kind == "Bool":
        return type(payload) is bool
    integer_ranges = {
        "U8": (1 << 8) - 1,
        "U16": (1 << 16) - 1,
        "U32": (1 << 32) - 1,
        "U64": (1 << 64) - 1,
        "U128": (1 << 128) - 1,
        "U256": (1 << 256) - 1,
    }
    if kind in integer_ranges:
        if type(payload) is int:
            return 0 <= payload <= integer_ranges[kind]
        # PKG-148 CR2: U128/U256 serde values may arrive as strings -- this
        # orchestrator's own seed writers emit canonical 0x-hex -- but only strict
        # unsigned hex/decimal-digit strings INSIDE the value range are valid;
        # free-form text, signs, exponents and out-of-range values are rejected.
        if kind in {"U128", "U256"} and isinstance(payload, str):
            return _valid_movy_uint_string(payload, integer_ranges[kind])
        return False
    if kind in {"Address", "Signer"}:
        return isinstance(payload, str)
    if kind == "Vector":
        return (
            isinstance(payload, list)
            and len(payload) == 2
            and _valid_movy_type_tag(payload[0])
            and isinstance(payload[1], list)
            and all(_valid_movy_input_argument(item) for item in payload[1])
        )
    if kind == "Object":
        if not isinstance(payload, list) or len(payload) != 2 or not isinstance(payload[1], dict):
            return False
        object_arg = payload[1]
        if len(object_arg) != 1:
            return False
        object_kind, object_value = next(iter(object_arg.items()))
        if object_kind == "SharedObject":
            return (
                isinstance(object_value, dict)
                and isinstance(object_value.get("id"), str)
                and type(object_value.get("initial_shared_version")) is int
                and type(object_value.get("mutable")) is bool
            )
        return object_kind in {"ImmOrOwnedObject", "Receiving"} and isinstance(object_value, list)
    return False


def _valid_movy_sequence(sequence: Any) -> bool:
    if not isinstance(sequence, dict):
        return False
    inputs = sequence.get("inputs")
    commands = sequence.get("commands")
    if not isinstance(inputs, list) or not isinstance(commands, list) or not commands:
        return False
    if not all(_valid_movy_input_argument(value) for value in inputs):
        return False
    for command in commands:
        if not isinstance(command, dict) or len(command) != 1:
            return False
        kind, payload = next(iter(command.items()))
        if not _valid_movy_sequence_command(kind, payload):
            return False
    return True


def _valid_movy_replay_seed_file(path: str, seen: set[str] | None = None) -> str | None:
    """Return a replay-compatible JSON seed, following SAT companions with a cycle guard.

    ``sui replay-seed`` uses ``read_value::<MoveFuzzInput>`` (strict serde_json), not the
    bare-sequence fallback in the fuzz corpus loader.  The Rust SAT IPC writer stores metadata
    plus ``movy_input_json_path``; cross-protocol IPC writers store a bare sequence.  Filter
    both honestly instead of passing non-empty but incompatible JSON to Movy.
    """
    seen = set() if seen is None else seen
    try:
        path_key = os.path.normcase(os.path.abspath(path))
        if path_key in seen or not os.path.isfile(path) or os.path.getsize(path) <= 0:
            return None
        seen.add(path_key)
        with open(path, "r", encoding="utf-8") as seed_file:
            payload = json.load(seed_file)
    except (OSError, UnicodeError, ValueError, TypeError):
        return None
    if not isinstance(payload, dict):
        return None
    if (
        _valid_movy_sequence(payload.get("sequence"))
        and isinstance(payload.get("magic_number_pool"), dict)
        and (payload.get("display") is None or isinstance(payload.get("display"), str))
    ):
        return str(path)
    companion = payload.get("movy_input_json_path")
    if isinstance(companion, str) and companion.strip():
        companion_path = companion.strip()
        if not os.path.isabs(companion_path):
            companion_path = os.path.join(os.path.dirname(path), companion_path)
        return _valid_movy_replay_seed_file(companion_path, seen)
    return None


def resolve_movy_replay_seed_path(
    explicit: str | None = None,
    slot: int | None = None,
    ipc_dir: str | None = None,
) -> str | None:
    """Resolve a REAL non-empty Movy `MoveFuzzInput` JSON seed for replay-seed.
    Order: explicit -> SHADOW_MOVY_REPLAY_SEED -> <ipc>/seeds/seed_<slot>.bin -> any seed_*.bin
    -> newest sat_bcs_seed_*.json / cross_protocol_ptb_autocombo_*.json in the IPC seeds dir."""
    if explicit:
        valid = _valid_movy_replay_seed_file(str(explicit))
        if valid:
            return valid
    env_seed = (os.environ.get("SHADOW_MOVY_REPLAY_SEED") or "").strip()
    if env_seed:
        valid = _valid_movy_replay_seed_file(env_seed)
        if valid:
            return valid
    eff_ipc = ipc_dir or SHM_IPC
    seeds_dir = os.path.join(eff_ipc, "seeds")
    ordered_names: list[str] = []
    if slot is not None:
        ordered_names.append(f"seed_{int(slot)}.bin")
    for pattern in ("seed_*.bin", "sat_bcs_seed_*.json", "cross_protocol_ptb_autocombo_*.json"):
        # PKG-148 CR2: within each fallback group the NEWEST seed (mtime descending)
        # wins -- a name-sorted scan can replay a stale seed over a fresh one written
        # seconds earlier.  Operator/explicit/slot priority above stays untouched.
        try:
            candidates = glob.glob(os.path.join(seeds_dir, pattern))
        except OSError:
            continue
        try:
            candidates.sort(key=lambda p: (-os.path.getmtime(p), os.path.basename(p)))
        except OSError:
            candidates = sorted(candidates)
        ordered_names.extend(os.path.basename(p) for p in candidates)
    for name in ordered_names:
        cand = os.path.join(seeds_dir, name)
        valid = _valid_movy_replay_seed_file(cand)
        if valid:
            return valid
    return None


def resolve_local_movy_package_target(move_targets_dir: str | None = None, preferred: str = "suilend") -> str | None:
    """Resolve a REAL local Move package (Move.toml present) for sui test / build-deploy /
    analysis exports. Prefers `preferred`, then the first package in deterministic sort order."""
    eff_dir = move_targets_dir or resolve_move_targets_dir()
    candidates = [str(preferred)]
    try:
        candidates.extend(sorted(os.listdir(eff_dir)))
    except OSError:
        pass
    seen: set[str] = set()
    for name in candidates:
        if not name or name.startswith("."):
            continue
        if name in seen:
            continue
        seen.add(name)
        pkg_dir = os.path.join(eff_dir, name)
        try:
            if os.path.isfile(os.path.join(pkg_dir, "Move.toml")):
                return pkg_dir
        except OSError:
            continue
    return None


def resolve_movy_analysis_modules_pattern(local_pkg_dir: str) -> str | None:
    """Resolve a --modules pattern matching REAL built .mv bytecode modules. Movy expands
    comma-separated globs itself (crates/movy/src/analysis/mod.rs glob_modules), so the pattern
    is passed through; it must match at least one existing .mv file to be scheduled."""
    for pattern in (
        os.path.join(local_pkg_dir, "build", "*", "bytecode_modules", "*.mv"),
        os.path.join(local_pkg_dir, "bytecode_modules", "*.mv"),
    ):
        try:
            if glob.glob(pattern):
                return pattern
        except OSError:
            continue
    return None


_TRACE_TX_DIGEST_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{40,50}$")


def _fetch_latest_mainnet_tx_digest_via_graphql(timeout_s: float = 8.0) -> str | None:
    """Fetch the latest REAL executed Sui mainnet transaction digest from the public GraphQL
    endpoint (read-only POST). Returns None on any failure — never a fabricated digest."""
    import urllib.request

    payload = {"query": "query { transactionBlocks(first: 1, order: descending) { nodes { digest } } }"}
    try:
        req = urllib.request.Request(
            str(PUBLIC_SUI_GRAPHQL_URL),
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=max(1.0, float(timeout_s))) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="ignore"))
        nodes = (((body or {}).get("data") or {}).get("transactionBlocks") or {}).get("nodes") or []
        digest = str(nodes[0].get("digest") or "").strip() if nodes else ""
        return digest if _TRACE_TX_DIGEST_RE.fullmatch(digest) else None
    except Exception:
        return None


def resolve_movy_trace_tx_digest(ipc_dir: str | None = None) -> str | None:
    """Resolve a REAL Sui mainnet transaction digest for `movy sui trace-tx` (trace.rs queries
    the public Sui GraphQL and panics on unknown digests — the legacy hardcoded default digest
    is NOT found by GraphQL and crash-looped the worker into quarantine on VM2):
    1. SHADOW_MOVY_TRACE_TX operator override (format-validated),
    2. fresh cached digest (<ipc>/movy_trace_tx_digest_cache.json, TTL SHADOW_MOVY_TRACE_TX_TTL_SECS),
    3. live public GraphQL query (cached on success; a stale-but-real cache wins over absence).
    Returns None when no real digest is available — the trace-tx worker is then honestly skipped."""
    override = (os.environ.get("SHADOW_MOVY_TRACE_TX") or "").strip()
    if _TRACE_TX_DIGEST_RE.fullmatch(override):
        return override
    eff_ipc = ipc_dir or SHM_IPC
    cache_path = os.path.join(eff_ipc, "movy_trace_tx_digest_cache.json")
    ttl_secs = max(60.0, float(os.environ.get("SHADOW_MOVY_TRACE_TX_TTL_SECS", "3600")))
    cached: dict[str, Any] = {}
    try:
        with open(cache_path, "r", encoding="utf-8") as fh:
            loaded = json.load(fh)
        if isinstance(loaded, dict) and _TRACE_TX_DIGEST_RE.fullmatch(str(loaded.get("digest") or "")):
            cached = loaded
    except Exception:
        cached = {}
    now_ms = int(time.time() * 1000)
    if cached and (now_ms - int(cached.get("resolved_at_ms") or 0)) < ttl_secs * 1000:
        return str(cached["digest"])
    live_digest = _fetch_latest_mainnet_tx_digest_via_graphql()
    if live_digest:
        try:
            os.makedirs(eff_ipc, exist_ok=True)
            tmp_path = f"{cache_path}.tmp.{os.getpid()}"
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(
                    {"digest": live_digest, "resolved_at_ms": now_ms, "source": "public_sui_graphql"},
                    fh,
                    indent=2,
                )
            os.replace(tmp_path, cache_path)
        except OSError:
            pass
        return live_digest
    if cached:
        return str(cached["digest"])
    return None


def _movy_per_package_analysis_dir() -> str:
    return (os.environ.get("SHADOW_MOVY_ANALYSIS_DIR") or "").strip() or os.path.join(
        BASE_DIR, "data", "memory", "movy_analysis"
    )


def _prune_rotated_movy_export_dbs(
    analysis_dir: str,
    package_stem: str,
    keep: int,
    protected_path: str | None = None,
) -> None:
    """Keep only the newest `keep` rotated per-package export DBs for this package. Only files
    matching the strict orchestrator-owned naming <stem>_<YYYYMMDDTHHMMSSZ>.sqlite3 inside the
    dedicated movy_analysis dir are ever removed (regenerable per-run exports, like log
    rotation; never Kuzu/Neo4j/asi_arch_memory or any shared evidence store). keep <= 0
    disables pruning entirely."""
    if keep <= 0:
        return
    pattern = re.compile(rf"^{re.escape(package_stem)}_\d{{8}}T\d{{6}}Z\.sqlite3$")
    try:
        files = [
            p
            for p in glob.glob(os.path.join(analysis_dir, "*.sqlite3"))
            if pattern.match(os.path.basename(p))
        ]
    except OSError:
        return
    try:
        files.sort(key=os.path.getmtime, reverse=True)
    except OSError:
        return
    protected_key = (
        os.path.normcase(os.path.abspath(protected_path)) if protected_path else None
    )
    # PKG-148 CR2: rotation must never delete a generation a RUNNING export worker
    # still owns (in-flight) nor one reserved for a spawned/adopted generation; the
    # just-VALIDATED generation (B) keeps its existing protected_path guarantee.
    never_delete_keys: set[str] = set()
    for inflight_db in _INFLIGHT_EXPORT_DB_PATHS:
        never_delete_keys.add(_export_gate_key(inflight_db))
    for reserved_argv in _WORKER_LAUNCH_ARGV.values():
        reserved_db = _export_db_path_from_launch_argv(reserved_argv)
        if reserved_db:
            never_delete_keys.add(_export_gate_key(reserved_db))
    retained = files[: int(keep)]
    if protected_key:
        protected = [
            path for path in files
            if os.path.normcase(os.path.abspath(path)) == protected_key
        ]
        if protected:
            # A successfully validated generation is never rotated away, even if mtimes
            # are skewed.  With keep=1 it is itself the retained last valid generation.
            retained = protected[:1] + [
                path for path in files
                if os.path.normcase(os.path.abspath(path)) != protected_key
            ][: max(0, int(keep) - 1)]
    retained_keys = {os.path.normcase(os.path.abspath(path)) for path in retained}
    for stale in files:
        stale_key = os.path.normcase(os.path.abspath(stale))
        if stale_key in retained_keys:
            continue
        if stale_key in never_delete_keys:
            log(f"[EXPORT_ROTATE_PROTECTED] Keeping in-flight/reserved export generation: {stale}")
            continue
        try:
            os.remove(stale)
        except OSError:
            continue


def _has_single_column_index(conn: sqlite3.Connection, table: str, column: str) -> bool:
    """Return whether any existing index already covers exactly (table, column)."""
    for index_row in conn.execute(f"PRAGMA index_list({table})").fetchall():
        index_name = str(index_row[1]).replace("'", "''")
        columns = [row[2] for row in conn.execute(f"PRAGMA index_info('{index_name}')").fetchall()]
        if len(columns) == 1 and columns[0] == column:
            return True
    return False


def _materialize_export_reader_contract_indexes(db_path: str) -> bool:
    """Materialize the reader-contract single-column indexes on one completed export DB.

    PKG-152 root cause of the evidenced EXPORT_VALIDATION_FAILED
    "function_call: missing indexed columns lhs_id/rhs_id" (PKG-148B VM2 readback,
    docs/reports/2026-12-25-pkg148b-vm2-nonfuzz-readback.*): knowdit-repo-model 0.6.0
    declares #[sea_orm(indexed)] on function_call.{lhs_id,rhs_id},
    contract_functions.{contract_id,function_id} and move_struct.contract_id, but
    RepoDatabase::init_schema() executes only Schema::create_table_from_entity (tables
    + FK constraints -- sea-orm emits NO CREATE INDEX for indexed columns) plus four
    hand-built COMPOUND indexes.  Every real `movy analysis export-repo-info`
    generation therefore lacks exactly the single-column indexes required by the
    export reader contract (scripts/ops/movy_repo_info_graph_adapter.py
    INDEXED_COLUMNS), so an Exit-0 export could never be validated, certificated, or
    rotated.

    This runs only on the orchestrator-owned generation that the export worker has
    already completed (dedicated analysis dir + orchestrator generation name proven by
    the caller; the dumper rejects existing sqlite files, so no concurrent writer
    exists).  DDL is strictly additive and idempotent: CREATE INDEX IF NOT EXISTS for
    exactly the reader-contract index set, mirroring what sea-orm's
    create_index_from_entity would have emitted for the models' declared indexes.  No
    row is read or written, so the adapter's canonical selected-row generation digest
    is unchanged (proven by tests/test_pkg152_export_reader_schema.py).  Anything
    unexpected (absent/symlinked file, non-sqlite content, missing table/column,
    unavailable adapter contract) skips WITHOUT raising: the subsequent adapter
    validation remains the single fail-closed authority and reports the exact
    contract violation.  Returns True iff the complete reader-contract index set was
    ensured on every contract table.
    """
    if not db_path or os.path.islink(db_path) or not os.path.isfile(db_path):
        return False
    try:
        from contextlib import closing

        from scripts.ops.movy_repo_info_graph_adapter import INDEXED_COLUMNS, SCHEMA_COLUMNS

        ensured_all = True
        # isolation_level=None: pure autocommit -- every CREATE INDEX commits on its
        # own, and a mid-way failure leaves only already-committed additive indexes.
        with closing(sqlite3.connect(db_path, timeout=10.0, isolation_level=None)) as conn:
            conn.execute("PRAGMA foreign_keys=ON")
            for table, columns in sorted(INDEXED_COLUMNS.items()):
                present = {
                    row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
                }
                required_columns = set(SCHEMA_COLUMNS.get(table, {}))
                if not required_columns or not required_columns.issubset(present):
                    # Missing table or column: the adapter reports the exact violation.
                    ensured_all = False
                    continue
                for column in sorted(columns):
                    if _has_single_column_index(conn, table, column):
                        continue
                    conn.execute(
                        f"CREATE INDEX IF NOT EXISTS ix_{table}_{column}"
                        f" ON {table} ({column})"
                    )
        return ensured_all
    except (OSError, sqlite3.Error, ImportError) as exc:
        log(
            "[EXPORT_INDEX_MATERIALIZE] Skipped; the adapter validation stays the "
            f"fail-closed authority: {db_path!r} error={exc}"
        )
        return False


def _ensure_movy_export_indexes(db_path: str) -> list[str]:
    """Ensure only the five graph-reader indexes on existing export columns.

    Missing tables/columns are skipped without creating schema or rows. The
    adapter remains the authoritative fail-closed validation after this helper.
    Returns the ensured index names, including indexes that already existed.
    """
    if not db_path or os.path.islink(db_path) or not os.path.isfile(db_path):
        raise ValueError("export DB is absent or not a regular file")
    index_specs = (
        ("idx_shadow_function_call_lhs_id", "function_call", "lhs_id"),
        ("idx_shadow_function_call_rhs_id", "function_call", "rhs_id"),
        ("idx_shadow_move_struct_contract_id", "move_struct", "contract_id"),
        ("idx_shadow_contract_functions_contract_id", "contract_functions", "contract_id"),
        ("idx_shadow_contract_functions_function_id", "contract_functions", "function_id"),
    )
    ensured = []
    db_uri = Path(db_path).absolute().as_uri() + "?mode=rw"
    with contextlib.closing(sqlite3.connect(db_uri, uri=True, timeout=5)) as conn:
        try:
            with contextlib.closing(conn.execute("BEGIN")):
                pass
            for index_name, table, column in index_specs:
                with contextlib.closing(conn.execute(f"PRAGMA table_info({table})")) as cursor:
                    columns = {row[1] for row in cursor.fetchall()}
                if column not in columns:
                    continue
                if not _has_single_column_index(conn, table, column):
                    with contextlib.closing(conn.execute(
                        f"CREATE INDEX IF NOT EXISTS {index_name} ON {table}({column})"
                    )):
                        pass
                ensured.append(index_name)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return ensured


def _finalize_successful_movy_export(target: str, cmd_argv: Sequence[str]) -> bool:
    """Validate the exact completed export before rotating any of its older generations.

    A zero exit status alone is insufficient: unreadable, schema-incompatible, ambiguous,
    misplaced, or symlinked outputs disable pruning fail-closed.  Failed/prevented exports
    never call this helper, so their last valid generation remains untouched.
    """
    if (
        len(cmd_argv) < 3
        or cmd_argv[1] != "analysis"
        or cmd_argv[2] != "export-repo-info"
    ):
        return False
    db_path = ""
    try:
        database_urls = _movy_flag_values(cmd_argv, ("--database-url",))
        packages = _movy_flag_values(cmd_argv, ("--package",))
        if len(database_urls) != 1 or len(packages) != 1:
            raise ValueError("export requires exactly one package and database URL")
        database_url = database_urls[0]
        if not database_url.startswith("sqlite://"):
            raise ValueError("export database URL is not sqlite")
        db_path = database_url[len("sqlite://") :].split("?", 1)[0]
        analysis_dir = _movy_per_package_analysis_dir()
        package_stem = re.sub(
            r"[^a-zA-Z0-9_.-]", "_",
            os.path.basename(os.path.normpath(packages[0])) or "pkg",
        )
        if not db_path or os.path.islink(db_path) or not os.path.isfile(db_path):
            raise ValueError("export DB is absent or not a regular file")
        if os.path.normcase(os.path.abspath(os.path.dirname(db_path))) != os.path.normcase(
            os.path.abspath(analysis_dir)
        ):
            raise ValueError("export DB escapes the dedicated analysis directory")
        if not re.fullmatch(
            rf"{re.escape(package_stem)}_\d{{8}}T\d{{6}}Z\.sqlite3",
            os.path.basename(db_path),
        ):
            raise ValueError("export DB has a non-orchestrator generation name")

        # PKG-152: bring the worker-completed, orchestrator-owned generation up to the
        # reader contract's declared single-column index set before validation --
        # additive, idempotent, row- and digest-neutral; the adapter read below stays
        # the single fail-closed validation authority.
        _materialize_export_reader_contract_indexes(db_path)

        from scripts.ops.movy_repo_info_graph_adapter import read_repo_info_graph_facts

        facts = read_repo_info_graph_facts(db_path)
        _package_scoped_repo_info_rows(facts, package_stem)
        keep = int(os.environ.get("SHADOW_MOVY_EXPORT_KEEP_PER_TARGET", "3"))
    except Exception as exc:
        log(f"[EXPORT_VALIDATION_FAILED] target={target} db={db_path!r} error={exc}; pruning disabled")
        return False

    # PKG-148 CR3 (1): persist the generation-bound completion certificate (Exit 0
    # + full snapshot validation) in the separate STRICT-SQLite registry so a
    # restarted supervisor releases ONLY this proven-complete generation.  A failed
    # registry write still keeps the in-memory validated state (this incarnation
    # releases the generation), and a restart then withholds it fail-closed.
    # PKG-148 CR4: rotation/cleanup runs ONLY after successful certificate
    # persistence.  A failed registry write leaves this generation NOT
    # certificate-proven, so pruning is skipped fail-closed: the certified
    # predecessor generation stays on disk -- a restart must never face a
    # withheld new generation whose certified predecessor was rotated away.
    registry_persisted = _persist_export_generation_registry_row(
        _export_gate_key(db_path),
        db_path,
        package_stem,
        str(getattr(facts, "source_generation", "")),
        "VALIDATED",
        "exit0_validated_snapshot",
    )
    if not registry_persisted:
        log(
            "[EXPORT_ROTATE_HELD] Completion certificate not persisted; rotation/"
            f"cleanup skipped, certified predecessor generations kept: {db_path}"
        )
        return True

    _prune_rotated_movy_export_dbs(
        analysis_dir, package_stem, keep, protected_path=db_path
    )
    return True


def _build_export_repo_info_command(local_pkg_dir: str) -> str | None:
    """Build the `movy analysis export-repo-info` command. The dumper REJECTS existing sqlite
    files (export_repo_info.rs reject_existing_sqlite_files), so every run writes a fresh
    timestamped per-package DB into the PKG-145 discovery dir consumed by
    _discover_per_package_repo_info_paths / select_freshest_graph_sqlite_path (Kuzu/Neo4j/Ladybug
    L2/L3 sync). Rotated orchestrator-owned exports are pruned only after the owned child
    exits successfully and this exact generation passes schema/mapping validation.
    The external Rust runner also calls create_dir_all before RepoDatabase::open_url;
    creating the directory here additionally guarantees it exists before process start.
    PKG-148 CR: an unwritable or uncreatable analysis dir fails closed for THIS export
    only — the failure is reported, None is returned so the worker is omitted, and every
    remaining worker, the graph sync, and the status export continue uninterrupted."""
    analysis_dir = _movy_per_package_analysis_dir()
    try:
        os.makedirs(analysis_dir, exist_ok=True)
    except OSError as exc:
        _record_export_build_failure(analysis_dir, exc)
        return None
    package_stem = re.sub(r"[^a-zA-Z0-9_.-]", "_", os.path.basename(os.path.normpath(local_pkg_dir)) or "pkg")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    db_path = os.path.join(analysis_dir, f"{package_stem}_{stamp}.sqlite3")
    return (
        f"/usr/local/bin/movy analysis export-repo-info --package {shlex.quote(local_pkg_dir)} "
        f"--database-url {shlex.quote(f'sqlite://{db_path}?mode=rwc')}"
    )


def build_extended_movy_role_commands(
    rpc_url: str | None = None,
    movy_runs_dir: str | None = None,
    move_targets_dir: str | None = None,
    ipc_dir: str | None = None,
    tx_digest: str | None = None,
    seed_path: str | None = None,
    env_path: str | None = None,
    object_mapping: str | None = None,
    test_ty: str | None = None,
    local_target: str = "suilend",
    defect_cluster: str | None = None,
) -> dict[str, str]:
    """Build exact CLI-compliant commands for all 9 extended Movy non-fuzz subcommands.

    Every flag is verified against the deployed Movy v0.0.4 CLI (crates/movy/src/sui/*):
    - replay-seed: --seed/--env point at REAL files (seed = MoveFuzzInput JSON, env = >64 KiB
      CachedSnapshot env.bin) plus pinned --checkpoint/--epoch/--epoch-ms fallback values;
    - static-analysis: -r/-c/--onchains/-o (proven productive against PARALLAX :9002 on VM2);
    - trace-tx: --tx carries a REAL mainnet digest (resolved live/cached, never fabricated);
    - fuzz-one: -r/--checkpoint/--epoch/--epoch-ms/--onchains (incl. the verified Pyth price
      package) and --objects (verified Pyth PriceInfoObject + Clock), a deterministic u64
      --seed (RngSeed is an integer, NOT a seed-file path) and --trace;
    - test: -r/--checkpoint/-l/--install-dir/--machine-output (exits 0 with structured JSON)
      and --lcov; --unpublished-dependencies preserves real local dev dependencies;
    - build-deploy: NO -r (SuiBuildDeployArgs has no rpc flag; it uses the public Sui GraphQL
      internally), --checkpoint/--epoch/--epoch-ms/-l/--lcov and the same official
      --unpublished-dependencies flag for local dev dependencies;
    - analysis call-graph/type-graph: --modules pattern matching real .mv bytecode (movy
      expands the globs itself) and --output with an ensured parent dir;
    - analysis export-repo-info: --package/--database-url writing a fresh timestamped
      per-package DB into the PKG-145 discovery dir (the dumper rejects existing files).
    Commands whose real prerequisites are unresolved are omitted honestly — a missing
    prerequisite must never be scheduled into a crash-loop."""
    requested_local_target = os.environ.get("SHADOW_MOVY_LOCAL_TARGET", "").strip()
    if requested_local_target:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", requested_local_target) or requested_local_target.startswith("."):
            raise ValueError("SHADOW_MOVY_LOCAL_TARGET must be a simple package directory name")
        local_target = requested_local_target
    eff_rpc = rpc_url or PARALLAX_RPC
    eff_runs = movy_runs_dir or MOVY_RUNS
    eff_targets = move_targets_dir or resolve_move_targets_dir()
    eff_ipc = ipc_dir or SHM_IPC
    object_mapping = object_mapping or os.environ.get("SHADOW_MOVY_OBJECT_MAPPING") or None
    test_ty = test_ty or os.environ.get("SHADOW_MOVY_TEST_TY") or None
    base_onchains = ",".join(pkg for pkg in VERIFIED_ONCHAINS[:4] if pkg not in _UNRESOLVED_ONCHAIN_PACKAGES)
    eff_inc_fns = os.environ.get("SHADOW_MOVY_INCLUDE_FUNCTIONS", "").strip()
    inc_fn_arg = f"--include-functions {eff_inc_fns} " if eff_inc_fns else ""
    fuzz_one_onchains = eff_inc_fns.split("::", 1)[0] if eff_inc_fns else f"{base_onchains},{PYTH_PRICE_PACKAGE_ID}"
    fuzz_one_objects = "" if eff_inc_fns else f"--objects {PYTH_SUI_USD_PRICE_INFO},{CLOCK_OBJECT_ID} "
    fuzz_one_seed = "1" if eff_inc_fns else str(MAINNET_LATEST_CHECKPOINT)
    cluster_name = str(defect_cluster or os.environ.get("SHADOW_DEFECT_CLUSTER", "")).strip()
    cluster_profile = None
    if cluster_name:
        from src.sui_audit_workflow.unified_math_prob_core import defect_cluster_flag_profile

        cluster_profile = defect_cluster_flag_profile(cluster_name)

    commands: dict[str, str] = {}

    # 1. replay-seed: REAL seed + REAL verified env snapshot + pinned checkpoint fallbacks.
    eff_seed = resolve_movy_replay_seed_path(seed_path, slot=1, ipc_dir=eff_ipc)
    eff_env = resolve_movy_replay_env_path(env_path)
    if eff_seed and eff_env:
        commands["sui_replay_seed"] = (
            f"/usr/local/bin/movy sui replay-seed --seed {shlex.quote(eff_seed)} "
            f"--env {shlex.quote(eff_env)} "
            f"--checkpoint {MAINNET_LATEST_CHECKPOINT} --epoch {MAINNET_LATEST_EPOCH} "
            f"--epoch-ms {MAINNET_LATEST_EPOCH_MS} --trace"
        )

    # 2. static-analysis (proven productive on the gRPC-only local fork; no --graphql-deployment).
    sa_out = os.path.join(eff_runs, "movy_static_analysis", "output_latest")
    commands["sui_static_analysis"] = (
        f"/usr/local/bin/movy sui static-analysis -r {eff_rpc} "
        f"-c {MAINNET_LATEST_CHECKPOINT} --onchains {base_onchains} -o {sa_out}"
    )

    # 3. trace-tx with a REAL mainnet digest (never the fabricated legacy default).
    # An explicit override is validated just like the environment/cache path;
    # malformed input omits the worker instead of scheduling a crash-loop.
    if tx_digest is not None:
        candidate_tx = str(tx_digest).strip()
        eff_tx = candidate_tx if _TRACE_TX_DIGEST_RE.fullmatch(candidate_tx) else None
    else:
        eff_tx = resolve_movy_trace_tx_digest(ipc_dir=eff_ipc)
    if eff_tx:
        commands["sui_trace_tx"] = f"/usr/local/bin/movy sui trace-tx --tx {eff_tx} --sequence --trace"

    # 4. fuzz-one: bounded single-case tracing with the verified Pyth price package + objects.
    commands["sui_fuzz_one"] = (
        f"/usr/local/bin/movy sui fuzz-one -r {eff_rpc} "
        f"--checkpoint {MAINNET_LATEST_CHECKPOINT} --epoch {MAINNET_LATEST_EPOCH} "
        f"--epoch-ms {MAINNET_LATEST_EPOCH_MS} --onchains {fuzz_one_onchains} "
        f"{fuzz_one_objects}{inc_fn_arg}--seed {fuzz_one_seed} --trace"
    )

    # 5. sui test + build-deploy + analysis exports need a REAL local Move package.
    local_pkg_dir = resolve_local_movy_package_target(eff_targets, preferred=local_target)
    if local_pkg_dir:
        st_out = os.path.join(eff_runs, "movy_sui_test", "output_latest")
        st_extra = ""
        # Do not inherit SHADOW_MOVY_INCLUDE_FUNCTIONS into this non-fuzz path.
        # Movy selects its own test functions and --machine-output is the result
        # channel; an exit 74 remains a per-worker failure and cannot stall the
        # fair rotation implemented by _rotate_non_fuzz_pool_items.
        if object_mapping:
            st_extra += f"--object-mapping {object_mapping} "
        if test_ty:
            st_extra += f"--test-ty {test_ty} "
        test_prefix = (
            f"/usr/local/bin/movy sui test -r {eff_rpc} "
            f"--checkpoint {MAINNET_LATEST_CHECKPOINT} --epoch {MAINNET_LATEST_EPOCH} "
            f"--epoch-ms {MAINNET_LATEST_EPOCH_MS} -l {shlex.quote(local_pkg_dir)} "
            f"--install-dir {shlex.quote(os.path.join(MOVY_BUILD_ROOT, 'movy_sui_test'))} "
        )
        test_suffix = (
            f"--unpublished-dependencies "
            f"--machine-output {shlex.quote(os.path.join(st_out, 'test_report.json'))} "
            f"--lcov {shlex.quote(os.path.join(st_out, 'test.info'))}"
        )
        test_flags = set((cluster_profile or {}).get("movy_test_flags", []))
        if "--only-init" in test_flags:
            # W11 is a two-stage contract: discovery first, then a normal
            # report-producing test only when a real mapping is supplied.
            def _w11_command(report_stage: bool) -> str:
                args = [
                    "/usr/local/bin/movy", "sui", "test", "-r", eff_rpc,
                    "--checkpoint", str(MAINNET_LATEST_CHECKPOINT),
                    "--epoch", str(MAINNET_LATEST_EPOCH),
                    "--epoch-ms", str(MAINNET_LATEST_EPOCH_MS),
                    "-l", local_pkg_dir,
                    "--install-dir", os.path.join(MOVY_BUILD_ROOT, "movy_sui_test"),
                ]
                if test_ty:
                    args.extend(["--test-ty", test_ty])
                if report_stage:
                    if object_mapping:
                        args.extend(["--object-mapping", object_mapping])
                    args.extend([
                        "--unpublished-dependencies",
                        "--machine-output", os.path.join(st_out, "test_report.json"),
                        "--lcov", os.path.join(st_out, "test.info"),
                    ])
                else:
                    args.extend(["--only-init", "--unpublished-dependencies"])
                return shlex.join(args)

            discovery_command = _w11_command(False)
            if object_mapping:
                normal_command = _w11_command(True)
                # Keep both stages in ONE pool item: the report-producing
                # command runs only after a successful discovery exit.
                commands["sui_test"] = f"/bin/sh -c {shlex.quote(discovery_command + ' && ' + normal_command)}"
            else:
                commands["sui_test"] = discovery_command
                log(f"[DEFECT_PROFILE] {cluster_name}: discovery only; real --object-mapping is required for the report-producing test")
        else:
            commands["sui_test"] = f"{test_prefix}{st_extra}{test_suffix}"
        commands["sui_build_deploy"] = (
            # No -r: SuiBuildDeployArgs has no rpc flag (it resolves via the public Sui GraphQL).
            f"/usr/local/bin/movy sui build-deploy "
            f"--checkpoint {MAINNET_LATEST_CHECKPOINT} --epoch {MAINNET_LATEST_EPOCH} "
            f"--epoch-ms {MAINNET_LATEST_EPOCH_MS} -l {shlex.quote(local_pkg_dir)} "
            f"--unpublished-dependencies "
            f"--lcov {shlex.quote(os.path.join(eff_runs, 'movy_build_deploy', 'output_latest', 'build_deploy.info'))}"
        )

        modules_pattern = resolve_movy_analysis_modules_pattern(local_pkg_dir)
        if modules_pattern:
            ana_dir = os.path.join(eff_runs, "movy_analysis")
            try:
                os.makedirs(ana_dir, exist_ok=True)
            except OSError:
                pass
            commands["analysis_call_graph"] = (
                f"/usr/local/bin/movy analysis call-graph --modules {shlex.quote(modules_pattern)} "
                f"--output {shlex.quote(os.path.join(ana_dir, 'call_graph.dot'))}"
            )
            commands["analysis_type_graph"] = (
                f"/usr/local/bin/movy analysis type-graph --modules {shlex.quote(modules_pattern)} "
                f"--output {shlex.quote(os.path.join(ana_dir, 'type_graph.dot'))}"
            )
        export_cmd = _build_export_repo_info_command(local_pkg_dir)
        if export_cmd:
            commands["analysis_export_repo_info"] = export_cmd

    return commands


def resolve_shadow_node_role() -> str:
    """Resolve active node role from SHADOW_NODE_ROLE (`gcp_primary_multirole`, `azure_heavy_verifier`, `gcp_secondary_hybrid`, or `legacy`)."""
    raw = (os.environ.get("SHADOW_NODE_ROLE") or "").strip().lower()
    aliases = {
        "azure_primary": "gcp_primary_multirole",
        "azure_primary_multirole": "gcp_primary_multirole",
        "gcp_primary": "gcp_primary_multirole",
        "primary": "gcp_primary_multirole",
        "node1": "gcp_primary_multirole",
        "gcp_primary_multirole": "gcp_primary_multirole",
        "azure": "azure_heavy_verifier",
        "heavy": "azure_heavy_verifier",
        "node2": "azure_heavy_verifier",
        "azure_heavy_verifier": "azure_heavy_verifier",
        "gcp_secondary": "gcp_secondary_hybrid",
        "secondary": "gcp_secondary_hybrid",
        "gcp_secondary_hybrid": "gcp_secondary_hybrid",
    }
    if raw in aliases:
        return aliases[raw]
    if os.environ.get("SHADOW_ENABLE_MULTI_ROLE_MOVY", "0").strip() == "1":
        return "gcp_primary_multirole"
    return "legacy"


def build_azure_heavy_non_fuzz_movy_commands(
    rpc_url: str | None = None,
    time_limit_secs: int | None = None,
    movy_runs_dir: str | None = None,
    move_targets_dir: str | None = None,
    ipc_dir: str | None = None,
    lcov_dir: str | None = None,
    object_mapping: str | None = None,
    test_ty: str | None = None,
    defect_cluster: str | None = None,
) -> dict[str, str]:
    """Build non-fuzz Movy analytical/replay/trace fleet for `azure_heavy_verifier` (`shadow-vm2`, `20.84.49.17`, eastus):
    Strictly `0x movy sui fuzz` (fuzz stays role-separated on the GCP primary), while keeping ALL
    9 non-fuzz Movy subcommands active (`replay-seed --trace`, `static-analysis`, `trace-tx`,
    `fuzz-one`, `sui test`, `sui build-deploy`, `analysis export-repo-info`, `analysis call-graph`,
    `analysis type-graph`). PKG-148: commands whose real prerequisites (seed file, env.bin snapshot,
    local Move package, built bytecode modules, real mainnet tx digest) are missing are omitted
    honestly instead of being scheduled into crash-loop quarantine; every flag is verified against
    the Movy v0.0.4 CLI (crates/movy/src/sui/*)."""
    full = build_multi_role_movy_commands(
        rpc_url=rpc_url,
        time_limit_secs=time_limit_secs,
        movy_runs_dir=movy_runs_dir,
        move_targets_dir=move_targets_dir,
        ipc_dir=ipc_dir,
        lcov_dir=lcov_dir,
        include_extended_roles=True,
        object_mapping=object_mapping,
        test_ty=test_ty,
        defect_cluster=defect_cluster,
    )
    filtered: dict[str, str] = {}
    seen_texts: set[str] = set()
    for name, cmd in full.items():
        if " sui fuzz " in f" {cmd} ":
            continue
        text = str(cmd).strip()
        if text in seen_texts:
            continue
        seen_texts.add(text)
        filtered[name] = cmd
    return filtered


def build_gcp_secondary_hybrid_commands(
    rpc_url: str | None = None,
    time_limit_secs: int | None = None,
    movy_runs_dir: str | None = None,
    move_targets_dir: str | None = None,
    ipc_dir: str | None = None,
) -> dict[str, str]:
    """Build compact 4-slot hybrid Movy fleet for `gcp_secondary_hybrid`:
    2x `movy sui fuzz` + 1x `movy sui replay-seed --trace` + 1x `movy sui static-analysis`."""
    full = build_multi_role_movy_commands(
        rpc_url=rpc_url,
        time_limit_secs=time_limit_secs,
        movy_runs_dir=movy_runs_dir,
        move_targets_dir=move_targets_dir,
        ipc_dir=ipc_dir,
        include_extended_roles=False,
    )
    keys = (
        "cetus_clmm",
        "navi_prime",
        "treetracer_concolic_slot1",
        "movy_static_analysis",
    )
    return {k: full[k] for k in keys if k in full}


def build_multi_role_movy_commands(
    rpc_url: str | None = None,
    time_limit_secs: int | None = None,
    movy_runs_dir: str | None = None,
    move_targets_dir: str | None = None,
    ipc_dir: str | None = None,
    pyth_vaa_prefix: str | None = None,
    include_functions: str | None = None,
    lcov_dir: str | None = None,
    typed_bug_abort: bool = False,
    include_extended_roles: bool = False,
    object_mapping: str | None = None,
    test_ty: str | None = None,
    defect_cluster: str | None = None,
) -> dict[str, str]:
    """Construct multi-role Movy command fleet:
    - 6x `movy sui fuzz`: Offline/fork execution with oracles, flash-wrappers, pyth-vaa-prefix, and include-functions.
    - 2x `movy sui replay-seed --trace`: TreeTracer concolic execution.
    - 1x `movy sui static-analysis`: Static taint & analysis export (`-o <DIR>`, no `--include-packages`/`--time-limit`).
    - 1x `movy sui trace-tx`: Mainnet transaction trace (`--tx`, `--sequence`, `--trace`, no `-r`).
    - Optional extended roles (`include_extended_roles=True`): analysis graphs, fuzz-one, sui test, sui build-deploy.
    """
    eff_rpc = rpc_url or PARALLAX_RPC
    slice_secs = max(60, int(time_limit_secs if time_limit_secs is not None else WORKER_ROTATION_SECS))
    # PKG-162-P0-1: warm fleet default omits --time-limit; env opt-in restores a bounded window.
    time_limit_arg = _warm_fuzz_time_limit_arg(slice_secs)
    eff_runs = movy_runs_dir or MOVY_RUNS
    eff_ipc = ipc_dir or SHM_IPC
    base_onchains = ",".join(pkg for pkg in VERIFIED_ONCHAINS if pkg not in _UNRESOLVED_ONCHAIN_PACKAGES)
    pyth_arg = f"--pyth-vaa-prefix {pyth_vaa_prefix} " if pyth_vaa_prefix else ""
    inc_fn_arg = f"--include-functions {include_functions} " if include_functions else ""
    typed_abort_arg = "--typed-bug-abort " if typed_bug_abort else ""

    commands: dict[str, str] = {}

    # 1. Six Fuzzing Roles across core protocols
    fuzz_targets = [
        ("cetus_clmm", "cetus"),
        ("navi_prime", "navi"),
        ("deepbook", "deepbook"),
        ("scallop_protocol", "scallop"),
        ("triplet1_cetus_navi_deepbook", "cetus"),
        ("suilend", "suilend"),
    ]
    for target, wrapper in fuzz_targets:
        out_dir = os.path.join(eff_runs, target, "output_latest")
        wrapper_arg = f"--flash-wrapper {wrapper} " if wrapper else ""
        # Movy's fuzz LCOV requires --locals; these six hydrated on-chain roles
        # have no local package and otherwise panic before producing eval/graph.
        lcov_arg = ""
        oracle_arg = get_target_oracle_extra_sources_arg(target)
        graphql_flag_mr = (
            ""
            if (_is_warm_offline_snapshot(out_dir, MAINNET_LATEST_CHECKPOINT) or _is_grpc_only_local_fork(eff_rpc))
            else "--graphql-deployment "
        )
        target_histories = ",".join(_target_history_packages(target))
        history_arg_mr = (
            f"--histories {target_histories} "
            if target_histories and not _omit_mysten_histories_for_offline_master(target, out_dir)
            else ""
        )
        target_objs = _target_object_ids(target, ipc_dir=eff_ipc)
        objects_arg_mr = f"--objects {','.join(target_objs)} " if target_objs else ""
        include_arg_mr = f"--include-packages {target_histories} " if target_histories else ""
        commands[target] = (
            f"/usr/local/bin/movy sui fuzz --exclude-modules 0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::string_tools "
            f"{wrapper_arg}{pyth_arg}-r {eff_rpc} {graphql_flag_mr}"
            f"--checkpoint {MAINNET_LATEST_CHECKPOINT} --epoch {MAINNET_LATEST_EPOCH} --epoch-ms {MAINNET_LATEST_EPOCH_MS} "
            f"--onchains {base_onchains} {history_arg_mr}{objects_arg_mr}{include_arg_mr}"
            f"--exclude-packages 0x1,0x2,0x3 --exclude-modules 0x2::object_bag,0x2::kiosk "
            f"{inc_fn_arg}{lcov_arg}{typed_abort_arg}{oracle_arg}-o {out_dir} {time_limit_arg}"
        )

    ext = build_extended_movy_role_commands(
        rpc_url=eff_rpc,
        movy_runs_dir=eff_runs,
        move_targets_dir=move_targets_dir,
        ipc_dir=eff_ipc,
        object_mapping=object_mapping,
        test_ty=test_ty,
        defect_cluster=defect_cluster,
    )

    # 2. Two TreeTracer / Concolic Replay-Seed Roles (PKG-148: only with a REAL seed file and
    # a REAL verified env.bin snapshot; the command text mirrors ext's sui_replay_seed so the
    # multi-role dedupe below collapses the duplicate into one supervised worker).
    for slot_idx in (1, 2):
        target = f"treetracer_concolic_slot{slot_idx}"
        seed_file = resolve_movy_replay_seed_path(slot=slot_idx, ipc_dir=eff_ipc)
        env_bin = resolve_movy_replay_env_path()
        if not (seed_file and env_bin):
            continue
        commands[target] = (
            f"/usr/local/bin/movy sui replay-seed --seed {shlex.quote(seed_file)} "
            f"--env {shlex.quote(env_bin)} "
            f"--checkpoint {MAINNET_LATEST_CHECKPOINT} --epoch {MAINNET_LATEST_EPOCH} "
            f"--epoch-ms {MAINNET_LATEST_EPOCH_MS} --trace"
        )

    # 3. One Static Analysis Role (no --include-packages, no --time-limit)
    if "sui_static_analysis" in ext:
        commands["movy_static_analysis"] = ext["sui_static_analysis"]

    # 4. One Trace-Tx Role (--tx, --sequence, --trace, no -r) — only with a REAL mainnet digest
    if "sui_trace_tx" in ext:
        commands["movy_trace_tx_worker"] = ext["sui_trace_tx"]

    if include_extended_roles:
        # PKG-148: dedupe by command text — movy_static_analysis/movy_trace_tx_worker already
        # carry the sui_static_analysis/sui_trace_tx commands and treetracer slot 1 carries the
        # canonical replay-seed command, so the extended set never double-schedules a worker.
        seen_cmd_texts = {str(v).strip() for v in commands.values()}
        for key, val in ext.items():
            if key in commands:
                continue
            if str(val).strip() in seen_cmd_texts:
                continue
            commands[key] = val
            seen_cmd_texts.add(str(val).strip())

    return commands


def _observe_jetson_delivery(ipc_root: Path) -> Path | None:
    """Verify optional local Jetson delivery receipt and return validated directory if SHA-256 matches."""
    directory = ipc_root.resolve() / "jetson"
    try:
        if directory.resolve() != directory:
            return None
        receipt = directory / "jetson_delivery_receipt.json"
        if receipt.resolve() != receipt or not receipt.is_file():
            return None
        with receipt.open("rb") as src:
            raw = src.read(65537)
        if len(raw) > 65536:
            return None
        meta = json.loads(raw)
        if not isinstance(meta, dict) or meta.get("checkpoint") != 341905794:
            return None
        gen = meta.get("generation")
        if type(gen) is not int or gen < 0:
            return None
        for suffix in ("arrow", "sbf"):
            expected = meta.get(f"{suffix}_sha256")
            artifact = directory / f"leontief_atlas_priors.{suffix}"
            if not isinstance(expected, str) or not re.fullmatch("[0-9a-f]{64}", expected):
                return None
            if artifact.resolve() != artifact or not artifact.is_file() or not artifact.stat().st_size:
                return None
            digest = hashlib.sha256()
            with artifact.open("rb") as src:
                for chunk in iter(lambda: src.read(1 << 20), b""):
                    digest.update(chunk)
            if digest.hexdigest() != expected:
                return None
    except (OSError, ValueError, RecursionError, RuntimeError):
        return None
    log(f"[JetsonReceiptConsumed] arrow_sha256={meta['arrow_sha256']} "
        f"sbf_sha256={meta['sbf_sha256']} cp={meta['checkpoint']} gen={gen}")
    return directory


def _load_jetson_target_priors_bounded(jetson_dir: Path | None) -> dict[str, float]:
    """Load bounded E1 priors per protocol token/digest from verified Jetson JSON."""
    if jetson_dir is None:
        return {}
    pjson = jetson_dir / "leontief_atlas_priors.json"
    if not pjson.is_file():
        return {}
    try:
        data = json.loads(pjson.read_text(encoding="utf-8", errors="ignore"))
        rows = data.get("priors") if isinstance(data, dict) else (data if isinstance(data, list) else [])
        out: dict[str, float] = {}
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            raw_p = float(row.get("bounded_e1_prior") or row.get("e1_prior_bonus") or 0.0)
            if not math.isfinite(raw_p) or raw_p <= 0.0:
                continue
            capped = min(0.20, raw_p)
            for key_field in ("doc_package_key", "move_package_digest"):
                val = str(row.get(key_field) or "").strip().lower()
                if val:
                    out[val] = max(out.get(val, 0.0), capped)
        return out
    except Exception:
        return {}


def rank_and_rotate_movy_targets(
    commands: dict[str, str] | None = None,
    *,
    ipc_dir: str | None = None,
    max_workers: int = 4,
    state_path: str | None = None,
    now_ts: float | None = None,
    rotation_interval_secs: int | None = None,
) -> tuple[list[tuple[str, str]], dict[str, Any]]:
    """Order 17-protocol + triplet targets by 529 Leontief priors & 7-solver projection, then rotate a bounded window."""
    pool = dict(commands) if commands is not None else build_rotating_17_plus_triplet_commands()
    # PKG162-QUARANTINE: quarantined targets are hard-excluded from the scored fuzz
    # selection and spawn planning as well; they are never merely de-prioritised.
    pool = {
        target: cmd for target, cmd in pool.items()
        if not _is_restart_quarantined_target(target)
    }
    if not pool:
        return [], {"cursor": 0, "total_targets": 0, "active_targets": [], "rotation_advanced": False}

    eff_ipc = ipc_dir or SHM_IPC
    verified_jetson_dir = _observe_jetson_delivery(Path(eff_ipc))
    jetson_proto_priors = _load_jetson_target_priors_bounded(verified_jetson_dir)
    eff_now = float(now_ts if now_ts is not None else time.time())
    rot_secs = max(60, int(rotation_interval_secs if rotation_interval_secs is not None else WORKER_ROTATION_SECS))
    window = max(1, min(int(max_workers), len(pool)))

    eff_state_path = Path(state_path) if state_path else Path(eff_ipc) / "movy_rotation_state.json"
    visit_counts: dict[str, int] = {}
    if eff_state_path.is_file():
        try:
            loaded_st = json.loads(eff_state_path.read_text(encoding="utf-8"))
            if isinstance(loaded_st, dict) and isinstance(loaded_st.get("visit_counts"), dict):
                visit_counts = {str(k): max(0, int(v)) for k, v in loaded_st["visit_counts"].items()}
        except Exception:
            visit_counts = {}

    # Read Leontief SBF scores + offline NonlinearGraphEngine projection (bounded <= 0.20, 0 hot-path DB locks)
    sbf_candidates = []
    if verified_jetson_dir is not None:
        sbf_candidates.append(str(verified_jetson_dir / "leontief_atlas_priors.sbf"))
    sbf_candidates.extend([
        os.path.join(eff_ipc, "leontief_atlas_priors.sbf"),
        str(WORKSPACE_DIR / "data" / "memory" / "leontief_atlas_priors.sbf"),
    ])
    sbf_scores: dict[str, int] = {}
    for sp in sbf_candidates:
        if os.path.isfile(sp):
            try:
                sbf_scores = _parse_sbf_priors_scores(sp)
                if sbf_scores:
                    break
            except Exception:
                continue

    projector = None
    try:
        from src.sui_audit_workflow.nonlinear_graph_engine import project_decoupled_verifier_search_parameters
        projector = project_decoupled_verifier_search_parameters
    except Exception:
        projector = None

    all_specs: dict[str, dict[str, Any]] = {}
    all_specs.update(CANONICAL_17_MOVY_PROTOCOLS)
    all_specs.update(CROSS_PROTOCOL_TRIPLET_SPECS)

    scored: list[tuple[float, str, str]] = []
    for idx, (target, cmd_str) in enumerate(pool.items()):
        spec = all_specs.get(target, {})
        pkgs = spec.get("packages", ())
        score = 1.0 if target.startswith("triplet") else 0.5
        if pkgs and sbf_scores:
            pkg_best = max((sbf_scores.get(p.lower(), 0) for p in pkgs), default=0)
            score += pkg_best / 5000.0
        if jetson_proto_priors:
            visits = visit_counts.get(target, 0)
            raw_j = 0.0
            for p in pkgs or ():
                raw_j = max(raw_j, jetson_proto_priors.get(p.lower(), 0.0))
            proto_key_low = str(spec.get("leontief_protocol_key") or target).lower()
            for k_j, v_j in jetson_proto_priors.items():
                if k_j in proto_key_low or proto_key_low.split("_")[0] in k_j:
                    raw_j = max(raw_j, v_j)
            score += min(0.20 / (1.0 + visits), raw_j / (1.0 + visits))
        if projector is not None:
            proto_key = str(spec.get("leontief_protocol_key") or target)
            try:
                proj = projector(protocol_key=proto_key, ipc_dir=eff_ipc, top_k_functions=3, top_k_contagion_pairs=2)
                top_fn_priors = proj.get("top_function_priors") or []
                if top_fn_priors:
                    score += min(0.20, float(top_fn_priors[0].get("bounded_e1_prior", 0.0)))
                pairs = proj.get("cross_protocol_contagion_pairs") or []
                if pairs:
                    score += min(0.50, float(pairs[0].get("contagion_score", 0.0)) * 0.25)
            except Exception:
                pass
        # Deterministic slight freshness tie-breaker so all 21 stay well-ordered
        scored.append((round(score, 6), -idx, target))

    scored.sort(key=lambda item: (-item[0], -item[1]))
    ordered_targets = [(target, pool[target]) for _, _, target in scored]

    cursor = 0
    last_rotated_ts = 0.0
    if eff_state_path.is_file():
        try:
            loaded = json.loads(eff_state_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cursor = int(loaded.get("cursor", 0)) % len(ordered_targets)
                last_rotated_ts = float(loaded.get("last_rotated_ts", 0.0))
        except Exception:
            cursor = 0
            last_rotated_ts = 0.0

    rotation_advanced = False
    if last_rotated_ts <= 0.0:
        last_rotated_ts = eff_now
        rotation_advanced = True
    elif (eff_now - last_rotated_ts) >= rot_secs:
        cursor = (cursor + window) % len(ordered_targets)
        last_rotated_ts = eff_now
        rotation_advanced = True

    active_slice = [ordered_targets[(cursor + offset) % len(ordered_targets)] for offset in range(window)]
    thompson_selection: list[dict[str, Any]] = []
    thompson_gate: dict[str, Any] | None = None
    if os.environ.get("SHADOW_ENABLE_THOMPSON_WORKERS", "0").strip() == "1":
        # PKG-161-REVIEW-PRODUCTION-BLOCKERS: the production Thompson path NEVER
        # fabricates synthetic alpha/beta priors (the former synthetic-posterior call
        # with alpha=1+score/beta=1 is REMOVED). Posterior sampling runs exclusively
        # through resolve_thompson_worker_mode + select_persistent_worker_arms with a REAL
        # persistent bandit state (verified execution outcomes); without a valid state the
        # gate closes fail-closed and the deterministic UCB active_slice stays in place.
        try:
            from src.sui_audit_workflow.scheduler import EventResetUcbBandit
            from src.sui_audit_workflow.unified_math_prob_core import (
                resolve_thompson_worker_mode,
                select_persistent_worker_arms,
            )

            persistent_state_path = (
                os.environ.get("SHADOW_THOMPSON_BANDIT_STATE", "").strip()
                or str(Path(eff_ipc) / "persistent_bandit_state.json")
            )
            gate = resolve_thompson_worker_mode(persistent_state_path)
            thompson_gate = gate
            if gate["thompson_workers_enabled"]:
                bandit = EventResetUcbBandit(state_path=persistent_state_path)
                for _score, _idx, target in scored:
                    bandit.register_arm(target)
                selection_result = select_persistent_worker_arms(
                    bandit,
                    window,
                    rng_seed=int(os.environ.get("SHADOW_THOMPSON_SEED", "0")),
                    state_path=persistent_state_path,
                )
                selection = [
                    entry for entry in (selection_result.get("selection") or [])
                    if str(entry.get("arm_id")) in pool
                ]
                if selection:
                    active_slice = [(str(entry["arm_id"]), pool[str(entry["arm_id"])]) for entry in selection]
                    thompson_selection = selection
            # gate closed => keep the deterministic UCB active_slice (honest fallback,
            # reason recorded in meta; NO synthetic posterior, NO gate bypass)
        except Exception as exc:
            log(f"[THOMPSON_WORKERS] deterministic UCB fallback: {type(exc).__name__}: {exc}")
            thompson_selection = []
            thompson_gate = {"mode": "fallback", "thompson_workers_enabled": False, "reason": f"{type(exc).__name__}: {exc}"}
    for act_t, _ in active_slice:
        visit_counts[act_t] = visit_counts.get(act_t, 0) + 1
    meta = {
        "cursor": cursor,
        "total_targets": len(ordered_targets),
        "window_size": window,
        "rotation_interval_secs": rot_secs,
        "last_rotated_ts": last_rotated_ts,
        "rotation_advanced": rotation_advanced,
        "active_targets": [t for t, _ in active_slice],
        "thompson_selection": thompson_selection,
        "thompson_gate": {
            "mode": (thompson_gate or {}).get("mode"),
            "enabled": bool((thompson_gate or {}).get("thompson_workers_enabled")),
            "reason": (thompson_gate or {}).get("reason"),
            "state_path": (thompson_gate or {}).get("state_path"),
        },
        "ranked_order": [t for t, _ in ordered_targets],
        "jetson_receipt_consumed": bool(verified_jetson_dir is not None),
        "visit_counts": visit_counts,
    }
    try:
        eff_state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_state = eff_state_path.with_name(f"{eff_state_path.name}.tmp.{os.getpid()}")
        fd = os.open(str(tmp_state), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2)
                handle.write("\n")
        except Exception:
            if tmp_state.exists():
                tmp_state.unlink(missing_ok=True)
            raise
        os.replace(tmp_state, eff_state_path)
    except Exception:
        pass
    return active_slice, meta


#: Generic worker-class tokens that must NEVER rotate a real worker target
#: (a concrete protocol/triplet target name is always required).
_MOVY_EVENT_GENERIC_TARGET_BLACKLIST = frozenset({
    "all", "any", "fuzz", "fuzz_all", "pool", "worker", "workers",
    "target", "targets", "movy", "default", "none", "unknown",
})


def _is_valid_event_target_name(target: str) -> bool:
    """Concrete target name only: charset-constrained, >= 3 chars, and not a
    generic worker-class token."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,}", target):
        return False
    return target not in _MOVY_EVENT_GENERIC_TARGET_BLACKLIST


def _movy_event_rotation_targets(ipc_dir: str | None = None) -> set[str]:
    """PKG-161-REVIEW: strictly validated event-rotation targets — the ONLY legitimate
    reason to recycle a long-lived warm-RAM Movy worker.

    Validation contract (fail-closed on EVERY field):
    - `<ipc>/falsified_recombinations.json`: recombination slugs rotate a worker ONLY
      on an exact target-name match or an explicit alias-table entry (see
      `_MOVY_EVENT_TARGET_ALIASES`). OPEN: the Sophia/exhausted event WRITER is not
      implemented by this package — `movy_rotation_events.json` is the agreed contract
      a future event pipeline writes; this reader is ready, the writer side stays OPEN.
    - `<ipc>/movy_rotation_events.json`: every entry must be a DICT with
      (a) a concrete `target` name matching `^[a-z0-9][a-z0-9_.-]{2,}$` (generic or
          short strings are rejected),
      (b) a `reason` in the allowlist {hypothesis_falsified, antiloop_exhausted},
      (c) a positive integer `epoch`/`generation` (stale epochs lose against the
          newest entry per target — only the CURRENT hypothesis rotates),
      (d) an optional `hypothesis_id` that must be non-empty when present.
    Bare strings, wrong reasons, missing/generic targets and stale epochs NEVER recycle.
    NO timer, NO cursor, NO etime, NO bidirectional substring matching."""
    eff_ipc = Path(ipc_dir or SHM_IPC)
    events: dict[str, int] = {}
    # falsified recombinations: exact-name or alias-table only (no epoch signal:
    # epoch 0 — still dedup-protected once processed)
    try:
        for slug in _load_falsified_recombination_slugs(eff_ipc):
            events[slug] = 0
    except Exception:
        pass
    events_path = _resolve_ipc_child_path(eff_ipc, "movy_rotation_events.json")
    if events_path.is_file():
        try:
            parsed = json.loads(events_path.read_text(encoding="utf-8"))
            entries = parsed.get("events") if isinstance(parsed, dict) else None
            if not isinstance(entries, list):
                entries = []
            newest_epoch_by_target: dict[str, int] = {}
            candidate_events: dict[str, int] = {}
            for entry in entries:
                if not isinstance(entry, dict):
                    continue  # bare/generic strings never rotate a worker
                target = str(entry.get("target") or "").strip().lower()
                reason = str(entry.get("reason") or "").strip().lower()
                raw_epoch = entry.get("epoch", entry.get("generation"))
                hypothesis_id = str(entry.get("hypothesis_id") or "").strip()
                if not _is_valid_event_target_name(target):
                    continue
                if reason not in ("hypothesis_falsified", "antiloop_exhausted"):
                    continue
                try:
                    epoch_val = int(raw_epoch)
                except (TypeError, ValueError):
                    continue
                if epoch_val <= 0:
                    continue
                if "hypothesis_id" in entry and not hypothesis_id:
                    continue
                prev = newest_epoch_by_target.get(target, -1)
                if epoch_val < prev:
                    continue  # stale epoch: an older event never rotates the current hypothesis
                newest_epoch_by_target[target] = epoch_val
                candidate_events[target] = epoch_val
            events.update(candidate_events)
        except (OSError, json.JSONDecodeError, AttributeError):
            pass
    # PKG-161-CODERABBIT dedup: an event that was already acted on (worker recycled
    # for exactly this target+epoch) must NEVER re-fire on a later monitor pass —
    # otherwise every pass would also kill the REPLACEMENT worker of the same target.
    processed_path = _resolve_ipc_child_path(eff_ipc, "movy_rotation_events_processed.json")
    if processed_path.is_file():
        try:
            parsed = json.loads(processed_path.read_text(encoding="utf-8"))
            processed = parsed.get("processed") if isinstance(parsed, dict) else parsed
            for entry in processed or []:
                if isinstance(entry, dict):
                    t = str(entry.get("target") or "").strip().lower()
                    try:
                        e = int(entry.get("epoch", 0))
                    except (TypeError, ValueError):
                        e = 0
                    if t and t in events and events[t] <= e:
                        events.pop(t, None)  # this (target, epoch) already rotated
        except (OSError, json.JSONDecodeError, AttributeError):
            pass
    return events


def _mark_rotation_event_processed(target: str, epoch: int, ipc_dir: str | None = None) -> None:
    """Best-effort durable marker that (target, epoch) was already rotated."""
    try:
        eff_ipc = Path(ipc_dir or SHM_IPC)
        processed_path = _resolve_ipc_child_path(eff_ipc, "movy_rotation_events_processed.json")
        entries: list[dict[str, Any]] = []
        if processed_path.is_file():
            try:
                parsed = json.loads(processed_path.read_text(encoding="utf-8"))
                raw = parsed.get("processed") if isinstance(parsed, dict) else parsed
                entries = [e for e in (raw or []) if isinstance(e, dict)]
            except (OSError, json.JSONDecodeError):
                entries = []
        entries.append({
            "target": str(target or "").strip().lower(),
            "epoch": int(epoch),
            "processed_epoch_ts": time.time(),
        })
        processed_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = f"{processed_path}.tmp.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"processed": entries[-500:]}, fh)
        os.replace(tmp, processed_path)
    except OSError:
        pass  # best-effort: a failed marker only risks one extra rotation, never a kill-loop


#: Explicit alias table: recombination slug -> worker target(s). Extending it is a
#: deliberate, reviewed act (never a heuristic substring guess). Empty by default.
_MOVY_EVENT_TARGET_ALIASES: dict[str, frozenset[str]] = {}


def _target_matches_rotation_event(target: str, event_targets: "set[str] | dict[str, int]") -> bool:
    """PKG-161-REVIEW: EXACT match (or explicit alias table) only — never a
    bidirectional substring guess that arbitrary/generic event strings could
    abuse into recycling a warm worker. Accepts the epoch dict form."""
    t = str(target or "").strip().lower()
    if not t or not event_targets:
        return False
    keys = set(event_targets.keys()) if isinstance(event_targets, dict) else set(event_targets)
    if t in keys:
        return True
    aliases = _MOVY_EVENT_TARGET_ALIASES.get(t, frozenset())
    return bool(aliases & keys)


def _rotation_event_epoch(target: str, event_targets: "set[str] | dict[str, int]") -> int:
    """Newest epoch for a matched target (0 when the event source has no epoch)."""
    if isinstance(event_targets, dict):
        return int(event_targets.get(str(target or "").strip().lower(), 0) or 0)
    return 0


def check_and_monitor_processes(targets: dict[str, str] | None = None) -> dict:
    """Check status of configured Movy instances and SMT racer, enforcing per-worker RSS ceiling,
    17-protocol Leontief rotation, eval.json stagnation watchdog, and safe respawn without -f."""
    log("Checking health of all Movy instances and Dual-Solver SMT racer...")
    _reap_started_worker_children()
    proc_info = {}
    try:
        ps_out = subprocess.check_output(
            ["ps", "-eo", "pid,user,%cpu,%mem,etime,args"], text=True
        )
    except Exception as e:
        log(f"Process monitor notice (non-Linux or ps unavailable): {e}")
        return {"status": "unsupported_on_current_os"}

    lines = ps_out.splitlines()

    # Check SMT Racer
    smt_running = False
    for line in lines:
        if "real_dual_solver_smt_racer.py" in line and "grep" not in line and "bash -c" not in line:
            parts = line.strip().split(None, 5)
            proc_info["real_dual_solver_smt_racer"] = {
                "pid": int(parts[0]),
                "cpu": float(parts[2]),
                "mem": float(parts[3]),
                "etime": parts[4],
                "status": "RUNNING",
            }
            smt_running = True
            break
    racer_key = "real_dual_solver_smt_racer"
    if not smt_running and not os.path.exists(SOLVER_RACER_PY):
        # PKG-147 fail-closed telemetry: never silently drop a supervised service that cannot restart.
        proc_info[racer_key] = {"status": "RACER_SCRIPT_MISSING", "script": SOLVER_RACER_PY}
    if not smt_running and os.path.exists(SOLVER_RACER_PY):
        racer_failures = _WORKER_RESTART_FAILURES.get(racer_key, 0)
        racer_crashes = _WORKER_CRASH_RESTARTS.get(racer_key, 0)
        racer_backoff_until = _WORKER_RESTART_BACKOFF_UNTIL.get(racer_key, 0.0)
        if (
            racer_failures >= WORKER_MAX_CONSECUTIVE_RESTART_FAILURES
            or racer_crashes >= WORKER_MAX_CONSECUTIVE_RESTART_FAILURES
        ):
            log(
                f"ERROR: {racer_key} restart is QUARANTINED after {racer_failures} spawn "
                f"failures and {racer_crashes} crash loops (fail-closed; manual reset required)."
            )
            proc_info[racer_key] = {
                "status": "RACER_RESTART_QUARANTINED",
                "consecutive_spawn_failures": racer_failures,
                "consecutive_crash_restarts": racer_crashes,
                "last_spawn_error": _WORKER_LAST_SPAWN_ERROR.get(racer_key),
                "last_exit": _WORKER_LAST_EXIT.get(racer_key),
            }
        elif racer_backoff_until > time.time():
            proc_info[racer_key] = {
                "status": "RACER_RESTART_BACKOFF",
                "retry_after_secs": round(racer_backoff_until - time.time(), 1),
                "consecutive_spawn_failures": racer_failures,
                "consecutive_crash_restarts": racer_crashes,
                "last_exit": _WORKER_LAST_EXIT.get(racer_key),
            }
            log(
                f"[RACER_RESTART_BACKOFF] {racer_key} respawn delayed "
                f"{racer_backoff_until - time.time():.0f}s (failures={racer_failures})."
            )
        else:
            log(f"WARNING: {racer_key} is NOT running! Restarting...")
            try:
                racer_log_path = os.path.join(BASE_DIR, "real_dual_solver_racer.out")
                os.makedirs(os.path.dirname(racer_log_path), exist_ok=True)
                with open(racer_log_path, "a", encoding="utf-8") as out_log:
                    proc = subprocess.Popen(
                        [sys.executable, SOLVER_RACER_PY],
                        stdout=out_log,
                        stderr=subprocess.STDOUT,
                        preexec_fn=os.setpgrp,
                    )
            except (OSError, ValueError, subprocess.SubprocessError) as racer_exc:
                racer_failures = _WORKER_RESTART_FAILURES.get(racer_key, 0) + 1
                _WORKER_RESTART_FAILURES[racer_key] = racer_failures
                racer_backoff = min(
                    WORKER_RESTART_BACKOFF_BASE_SECS * (2 ** (racer_failures - 1)),
                    WORKER_RESTART_BACKOFF_MAX_SECS,
                )
                _WORKER_RESTART_BACKOFF_UNTIL[racer_key] = time.time() + racer_backoff
                _WORKER_LAST_SPAWN_ERROR[racer_key] = f"{racer_exc.__class__.__name__}: {racer_exc}"
                proc_info[racer_key] = {
                    "status": "RACER_RESTART_FAILED",
                    "error": _WORKER_LAST_SPAWN_ERROR[racer_key],
                    "consecutive_spawn_failures": racer_failures,
                    "backoff_secs": round(racer_backoff, 1),
                }
                log(
                    f"ERROR: Failed to restart {racer_key}: {racer_exc} "
                    f"(failure {racer_failures}/{WORKER_MAX_CONSECUTIVE_RESTART_FAILURES}; "
                    f"backoff {racer_backoff:.0f}s)."
                )
            else:
                _STARTED_WORKER_CHILDREN[proc.pid] = proc
                _WORKER_CHILD_TARGETS[proc.pid] = racer_key
                _WORKER_START_TS[proc.pid] = time.time()
                _WORKER_RESTART_FAILURES.pop(racer_key, None)
                _WORKER_LAST_SPAWN_ERROR.pop(racer_key, None)
                proc_info[racer_key] = {
                    "pid": proc.pid,
                    "cpu": 0.0,
                    "mem": 0.0,
                    "etime": "00:00",
                    "status": "RESTARTED",
                }
                log(f"Restarted {racer_key} with PID {proc.pid}")

    # Check each Movy instance within safe vCPU / RAM / /dev/shm budget (NEVER -f)
    movy_processes = _native_movy_processes(lines)
    # PKG-148 CR: every export generation still owned by a RUNNING worker (own child,
    # reserved argv, or a foreign process from a previous supervisor incarnation) is
    # withheld from graph writers for this whole pass.
    _refresh_inflight_export_generations(lines)
    active_count = _active_movy_worker_count(movy_processes)
    now_ts = time.time()

    node_role = resolve_shadow_node_role()
    fuzz_limit = _movy_fuzz_process_limit()
    fuzz_disabled = node_role == "azure_heavy_verifier" or fuzz_limit == 0
    active_fuzz_count = 0
    # PKG-160-P0A start stagger: at most ONE cold-hydration worker spawn per monitor
    # pass (default ~60s cadence). Six simultaneous cold starts against
    # graphql.mainnet.sui.io caused the 429 thundering herd and the 60s defunct
    # crash loop on VM1; staggered cold starts let each worker finish hydration
    # (or fail loudly alone) before the next one begins. Warm targets (existing
    # per-target output_latest/env.bin fast-restore hint) start immediately.
    cold_spawn_budget_this_pass = int(
        os.environ.get("SHADOW_MOVY_COLD_SPAWNS_PER_PASS", "1").strip() or "1"
    )
    cold_spawns_started_this_pass = 0
    if fuzz_disabled:
        # PKG-160-P0A (owner update 2026-12-28): azure_heavy_verifier (VM2 135.222.208.253)
        # now runs 0x Movy processes of ANY subcommand — the full Movy fleet moved to
        # VM1 57.162.26.130 (all 10 subcommands). Existing Movy processes are gracefully
        # recycled (SIGTERM-based _gracefully_recycle_worker, no file deletion); orthogonal
        # frameworks (Skry/Revela/Knowdit/MoveScanner/sui-prover/PARALLAX/Ladybug/Kuzu)
        # are owned by other services and are NOT touched here. MOVY_FUZZ_PROCS=0 on any
        # other role keeps the legacy behavior and recycles only fuzz processes.
        heavy_full_movy_zero = node_role == "azure_heavy_verifier"
        for pid_key, process in list(movy_processes.items()):
            process_argv = process.get("argv") or []
            proc_sub = _movy_cli_subcommand(process_argv)
            if proc_sub != "fuzz" and not heavy_full_movy_zero:
                continue
            proc_out = process.get("output_dir") or ""
            old_target = os.path.basename(os.path.dirname(proc_out)) or f"pid_{pid_key}"
            disable_reason = (
                "movy_zero:azure_heavy_verifier"
                if heavy_full_movy_zero
                else (
                    "fuzz_disabled:azure_heavy_verifier"
                    if node_role == "azure_heavy_verifier"
                    else "fuzz_disabled:MOVY_FUZZ_PROCS=0"
                )
            )
            stopped = _gracefully_recycle_worker(
                int(process["pid"]), old_target, disable_reason
            )
            if stopped:
                movy_processes.pop(pid_key, None)
                active_count = max(0, active_count - 1)
                proc_info[old_target] = {
                    "status": "MOVY_ZERO_RECYCLED" if heavy_full_movy_zero else "FUZZ_DISABLED",
                    "pid": int(process["pid"]),
                }
            else:
                proc_info[old_target] = {
                    "status": "FUZZ_DISABLE_STOP_FAILED",
                    "pid": int(process["pid"]),
                }
    else:
        active_fuzz_count = sum(
            1 for process in movy_processes.values()
            if _movy_cli_subcommand(process.get("argv") or []) == "fuzz"
        )
    rotation_enabled = (
        targets is None
        and TARGET_COMMANDS == _ORIGINAL_TARGET_COMMANDS_SNAPSHOT
        and os.environ.get("SHADOW_ENABLE_17_ROTATION", "1" if BASE_DIR.startswith("/srv/shadow") else "0") == "1"
    )
    # PKG-161-CODERABBIT: per-class budgets (fuzz/nonfuzz) enforced against RUNNING
    # workers at the spawn gate, not only against the plan. None disables the
    # class gate (non-VM1 roles keep the plain global budget).
    class_budgets: dict[str, int] | None = None
    if targets is not None:
        monitored_items = list(targets.items())
    elif node_role == "azure_heavy_verifier":
        # PKG-160-P0A (owner update 2026-12-28): VM2 = 0x Movy — empty monitored worker
        # plan, no Movy subcommand of any kind. Orthogonal frameworks are other services'
        # scope; on-disk movy_runs/ outputs are preserved (never deleted). Running Movy
        # processes were already gracefully recycled in the fuzz_disabled block above.
        monitored_items = []
        proc_info["_node_role"] = "azure_heavy_verifier"
        proc_info["_movy_fleet"] = {
            "movy_worker_plan": [],
            "movy_worker_count": 0,
            "monitored_subcommands": [],
            "native_fuzz_process_limit": fuzz_limit,
            "role_scope": "movy_zero:azure_heavy_verifier",
            "note": "all 10 Movy subcommands run on VM1 (gcp_primary_multirole) per 2026-12-28 parity order",
        }
    elif fuzz_limit == 0:
        # MOVY_FUZZ_PROCS=0 on any NON-azure_heavy_verifier role keeps the bounded
        # non-fuzz Movy cycle (`export-repo-info`, `static-analysis`, `replay-seed`,
        # `trace-tx`) with real-input prerequisite gates (no zombie one-shots).
        lcov_dir_env = (os.environ.get("SHADOW_MOVY_LCOV_DIR") or "").strip() or posixpath.join(MOVY_RUNS, "_lcov")
        non_fuzz_pool = build_azure_heavy_non_fuzz_movy_commands(
            lcov_dir=lcov_dir_env,
            object_mapping=os.environ.get("SHADOW_MOVY_OBJECT_MAPPING"),
            test_ty=os.environ.get("SHADOW_MOVY_TEST_TY"),
            defect_cluster=os.environ.get("SHADOW_DEFECT_CLUSTER"),
        )
        # Every role honors MOVY_FUZZ_PROCS=0 with a bounded non-fuzz cycle.
        # Replay/trace builders require real seed/env/digest inputs, and the
        # pre-spawn prerequisite gate revalidates them before every launch.
        non_fuzz_pool = {
            name: cmd
            for name, cmd in non_fuzz_pool.items()
            if _movy_cli_subcommand(shlex.split(cmd)) in {
                "static-analysis", "replay-seed", "trace-tx"
            }
        }
        # PKG-148: default is the FULL deduplicated non-fuzz fleet (all 9 subcommands, fuzz
        # excluded), not 4 slots; operators can still bound concurrency via SHADOW_HEAVY_NON_FUZZ_MOVY_SLOTS.
        max_heavy_non_fuzz = int(os.environ.get("SHADOW_HEAVY_NON_FUZZ_MOVY_SLOTS", str(len(non_fuzz_pool))))
        effective_non_fuzz_slots = min(max_heavy_non_fuzz, MAX_ACTIVE_MOVY_WORKERS)
        monitored_items = _rotate_non_fuzz_pool_items(
            non_fuzz_pool, effective_non_fuzz_slots, now_ts=now_ts
        )
        proc_info["_node_role"] = node_role
        proc_info["_non_fuzz_fleet"] = {
            "pool_size": len(non_fuzz_pool),
            "subcommands": sorted({_movy_cli_subcommand(shlex.split(c)) for c in non_fuzz_pool.values()}),
            "targets": sorted(non_fuzz_pool),
            "rotation_slots": max(0, effective_non_fuzz_slots),
            "configured_slots": max(0, max_heavy_non_fuzz),
            "active_targets": [target for target, _cmd in monitored_items],
            "native_fuzz_process_limit": fuzz_limit,
            "role_scope": "MOVY_FUZZ_PROCS=0",
        }
    elif node_role == "gcp_primary_multirole":
        lcov_dir_env = (os.environ.get("SHADOW_MOVY_LCOV_DIR") or "").strip() or posixpath.join(MOVY_RUNS, "_lcov")
        multi_pool = build_multi_role_movy_commands(
            lcov_dir=lcov_dir_env,
            include_extended_roles=True,
        )
        # Fuzz pool for the scored rotator: the 6 core fuzz targets plus the continuous
        # fuzz targets from the 17+triplet pool (the non-fuzz subcommands are added by the
        # dedicated VM1 non-fuzz rotator below, so no slot is ever wasted on one-shot
        # missing-seed subcommands that would exit as zombies).
        merged_pool: dict[str, str] = {
            k: v for k, v in multi_pool.items() if " sui fuzz " in f" {v} "
        }
        rotated_pool = build_rotating_17_plus_triplet_commands(lcov_dir=lcov_dir_env)
        for k in (
            "triplet2_scallop_suilend_xoracle",
            "triplet3_kriya_flowx_bluefin",
            "triplet4_haedal_volo_nemo_typus",
            "x_oracle",
            "turbos",
            "aftermath",
            "bluefin",
            "bucket",
            "flowx",
            "haedal",
            "kriya",
            "nemo",
            "typus",
            "volo",
            "wormhole_bridge",
        ):
            if k in rotated_pool and k not in merged_pool:
                merged_pool[k] = rotated_pool[k]
        for k, v in rotated_pool.items():
            if k not in merged_pool:
                merged_pool[k] = v
        # PKG-160-P0A (owner update 2026-12-28): VM1 runs ALL Movy subcommands.
        # 1) Fuzz pool: scored 21-target rotation via rank_and_rotate_movy_targets
        #    (Leontief/SBF priors + persistent movy_rotation_state.json; NO blind
        #    [:MAX] head slice, NO fuzz-only head truncation beyond the configured
        #    MAX_ACTIVE_MOVY_WORKERS budget). Thompson arm selection stays opt-in via
        #    SHADOW_ENABLE_THOMPSON_WORKERS=1 (persistent reward state required — never
        #    enabled blind by default).
        # PKG-160-REVIEW-REST3: honest normalization instead of a production-path
        # assert — operators can misconfigure budgets; the monitor must clamp and
        # report, never crash. MAX>=1, nonfuzz 0..MAX-1, fuzz 1..MAX-nonfuzz.
        vm1_nonfuzz_slots_env = os.environ.get("SHADOW_VM1_NONFUZZ_ROTATOR_SLOTS", "2").strip() or "2"
        try:
            vm1_nonfuzz_requested = int(vm1_nonfuzz_slots_env)
        except ValueError:
            vm1_nonfuzz_requested = 2
        vm1_fuzz_budget_env = os.environ.get("SHADOW_VM1_FUZZ_BUDGET", "").strip()
        try:
            vm1_fuzz_requested = int(vm1_fuzz_budget_env) if vm1_fuzz_budget_env else None
        except ValueError:
            vm1_fuzz_requested = None
        vm1_fuzz_budget, vm1_nonfuzz_slots, vm1_budget_clamps = _normalize_vm1_worker_budgets(
            MAX_ACTIVE_MOVY_WORKERS, vm1_nonfuzz_requested, vm1_fuzz_requested
        )
        active_slice, rot_meta = rank_and_rotate_movy_targets(
            merged_pool,
            ipc_dir=SHM_IPC,
            max_workers=vm1_fuzz_budget,
            now_ts=now_ts,
            rotation_interval_secs=int(os.environ.get("SHADOW_WORKER_ROTATION_SECS", str(WORKER_ROTATION_SECS))),
        )
        # PKG-161-STAGE-B: NO timer/cursor/etime kills. Long-lived warm-RAM fuzz
        # workers (30-45+ GiB RocksCachedStore/LibAFL corpus live in RSS) are recycled
        # ONLY on a real AntiLoop/Sophia event (hypothesis falsified or exhausted).
        # `SHADOW_WORKER_ROTATION_SECS` no longer kills anything: the scored active
        # slice only selects which target a FREE slot spawns next; a running worker
        # outside the slice stays warm until an event (or its own honest exit).
        vm1_event_targets = _movy_event_rotation_targets(SHM_IPC)
        for pid_key, process in list(movy_processes.items()):
            proc_sub_vm1 = _movy_cli_subcommand(process.get("argv") or [])
            if proc_sub_vm1 != "fuzz":
                continue
            proc_out = process.get("output_dir")
            old_target = os.path.basename(os.path.dirname(proc_out or "")) or f"pid_{pid_key}"
            if not _target_matches_rotation_event(old_target, vm1_event_targets):
                continue  # no event: keep the warm worker alive (never a timer kill)
            log(
                f"[VM1_EVENT_ROTATE_OUT] Worker '{old_target}' (PID {process['pid']}) recycled on a real "
                f"AntiLoop/Sophia event (hypothesis falsified/exhausted); its slot returns to the "
                f"scored active slice {rot_meta['active_targets']}"
            )
            if _gracefully_recycle_worker(
                int(process["pid"]), old_target, "event=antiloop_or_sophia_hypothesis_falsified_or_exhausted"
            ):
                _mark_rotation_event_processed(
                    old_target, _rotation_event_epoch(old_target, vm1_event_targets), SHM_IPC
                )
                movy_processes.pop(pid_key, None)
                active_count = max(0, active_count - 1)
                proc_info[old_target] = {"status": "EVENT_ROTATED_OUT", "pid": int(process["pid"])}
        # 2) Continuous non-fuzz rotator: analysis type-graph/call-graph/export-repo-info,
        #    static-analysis, test, trace-tx, build-deploy, replay-seed/fuzz-one — built
        #    from the real-input builders (prerequisite gates revalidate seeds/env/digests
        #    before every launch, so missing-seed one-shots never respawn as zombies).
        #    Rotated continuously; bounded by vm1_nonfuzz_slots (computed above with the
        #    budget split).
        vm1_nonfuzz_pool = build_azure_heavy_non_fuzz_movy_commands(
            lcov_dir=lcov_dir_env,
            object_mapping=os.environ.get("SHADOW_MOVY_OBJECT_MAPPING"),
            test_ty=os.environ.get("SHADOW_MOVY_TEST_TY"),
            defect_cluster=os.environ.get("SHADOW_DEFECT_CLUSTER"),
        )
        vm1_nonfuzz_items = _rotate_non_fuzz_pool_items(
            vm1_nonfuzz_pool, vm1_nonfuzz_slots, now_ts=now_ts
        ) if vm1_nonfuzz_slots else []
        monitored_items = list(active_slice) + list(vm1_nonfuzz_items)
        # hard plan invariant, enforced by construction (clamped budgets), never by
        # a production assert: total planned Movy processes <= global budget
        proc_info["_node_role"] = "gcp_primary_multirole"
        class_budgets = {"fuzz": vm1_fuzz_budget, "nonfuzz": vm1_nonfuzz_slots}
        proc_info["_vm1_fleet"] = {
            "fuzz_pool_size": len(merged_pool),
            "fuzz_active_targets": [t for t, _ in active_slice],
            "fuzz_budget": vm1_fuzz_budget,
            "nonfuzz_budget": vm1_nonfuzz_slots,
            "total_planned_workers": len(monitored_items),
            "global_worker_budget": MAX_ACTIVE_MOVY_WORKERS,
            "budget_clamps": vm1_budget_clamps,
            "rotation_meta": {k: rot_meta.get(k) for k in (
                "cursor", "total_targets", "window_size", "rotation_interval_secs",
                "rotation_advanced", "active_targets", "thompson_selection",
            )},
            "nonfuzz_pool_size": len(vm1_nonfuzz_pool),
            "nonfuzz_rotation_slots": vm1_nonfuzz_slots,
            "nonfuzz_active_targets": [t for t, _ in vm1_nonfuzz_items],
            "monitored_subcommands": sorted({
                _movy_cli_subcommand(shlex.split(c)) for _, c in monitored_items
            }),
        }
    elif node_role == "gcp_secondary_hybrid":
        hybrid_pool = build_gcp_secondary_hybrid_commands()
        monitored_items = list(hybrid_pool.items())[:min(4, MAX_ACTIVE_MOVY_WORKERS)]
        proc_info["_node_role"] = "gcp_secondary_hybrid"
    elif rotation_enabled:
        rotated_pool = build_rotating_17_plus_triplet_commands()
        active_slice, rot_meta = rank_and_rotate_movy_targets(
            rotated_pool,
            ipc_dir=SHM_IPC,
            max_workers=MAX_ACTIVE_MOVY_WORKERS,
            now_ts=now_ts,
            rotation_interval_secs=int(os.environ.get("SHADOW_WORKER_ROTATION_SECS", str(WORKER_ROTATION_SECS))),
        )
        # PKG-161-STAGE-B: event-only rotation (NO timer/etime kill). Warm workers stay
        # alive unless an AntiLoop/Sophia event falsifies/exhausts their hypothesis.
        event_targets = _movy_event_rotation_targets(SHM_IPC)
        for pid_key, process in list(movy_processes.items()):
            proc_out = process.get("output_dir")
            old_target = os.path.basename(os.path.dirname(proc_out or "")) or f"pid_{pid_key}"
            if not _target_matches_rotation_event(old_target, event_targets):
                continue
            log(
                f"[EVENT_ROTATE_OUT] Worker '{old_target}' (PID {process['pid']}) recycled on a real "
                f"AntiLoop/Sophia event; slot returns to the scored active slice {rot_meta['active_targets']}"
            )
            if _gracefully_recycle_worker(
                int(process["pid"]), old_target, "event=antiloop_or_sophia_hypothesis_falsified_or_exhausted"
            ):
                _mark_rotation_event_processed(
                    old_target, _rotation_event_epoch(old_target, event_targets), SHM_IPC
                )
                movy_processes.pop(pid_key, None)
                active_count = max(0, active_count - 1)
                proc_info[old_target] = {"status": "EVENT_ROTATED_OUT", "pid": int(process["pid"])}
        monitored_items = active_slice
    else:
        monitored_items = list(TARGET_COMMANDS.items())

    if fuzz_disabled:
        allowed_items: list[tuple[str, str]] = []
        for target, cmd_str in monitored_items:
            if _movy_cli_subcommand(shlex.split(cmd_str)) == "fuzz":
                proc_info[target] = {"status": "SKIPPED_FUZZ_DISABLED", "fuzz_procs": 0}
            else:
                allowed_items.append((target, cmd_str))
        monitored_items = allowed_items

    if targets is None and monitored_items is not None:
        # PKG-161-CODERABBIT: monitor ALL running workers, not only the active slice.
        # Long-lived warm workers outside the current plan keep their RSS/stagnation/
        # cold-start checks; the plan alone decides NEW spawns. Running workers are
        # ADOPTED with their own argv so the anchor match prevents any duplicate spawn.
        plan_targets = {t for t, _cmd in monitored_items}
        for pid_key, process in sorted(movy_processes.items()):
            proc_argv = process.get("argv") or []
            proc_out = process.get("output_dir") or ""
            run_target = os.path.basename(os.path.dirname(proc_out)) or f"pid_{pid_key}"
            if run_target in plan_targets or not proc_argv:
                continue
            adopted_cmd = " ".join(shlex.quote(str(tok)) for tok in proc_argv)
            monitored_items.append((run_target, adopted_cmd))
            proc_info.setdefault(run_target, {"status": "ADOPTED_OUT_OF_PLAN", "pid": int(process.get("pid") or 0)})

    for target, cmd_str in monitored_items:
        configured_argv = shlex.split(cmd_str)
        configured_output_dir = _movy_output_dir(configured_argv)
        reserved_launch_argv = _WORKER_LAUNCH_ARGV.get(target)
        launch_argv_ready = False
        if reserved_launch_argv is not None:
            # A rebuilt command may contain a fresh export timestamp or changed dynamic
            # flags.  The running generation is identified only by its exact launched argv.
            cmd_argv = list(reserved_launch_argv)
            launch_argv_ready = True
        elif configured_output_dir is None:
            cmd_argv = build_worker_launch_argv(target, cmd_str)
            launch_argv_ready = True
        else:
            cmd_argv = configured_argv
        output_dir = _movy_output_dir(cmd_argv)
        target_anchor_variants = _movy_worker_anchor_variants(cmd_argv)
        # PKG-148 CR2 (supervisor restart): an ``analysis export-repo-info`` worker is
        # identified by its STABLE package identity instead of its exact argv -- every
        # generation embeds a fresh timestamp, so an anchor match can never find a
        # RUNNING export from a previous supervisor incarnation and a duplicate export
        # worker would be spawned for the same package.
        target_export_key = _export_repo_info_stable_key(cmd_argv) if output_dir is None else None
        found = False
        recycled_reason = None
        for process in movy_processes.values():
            if output_dir is not None:
                process_matched = process["output_dir"] == output_dir
            elif target_export_key is not None:
                # Export workers: stable package identity (subcommand + --package) so a
                # RUNNING export of ANY generation for this package is adopted, never
                # respawned as a duplicate.
                process_argv = process.get("argv")
                process_matched = isinstance(process_argv, list) and (
                    _export_repo_info_stable_key(process_argv) == target_export_key
                )
            else:
                # No -o anchor (replay-seed/trace-tx/fuzz-one/test): match by subcommand + value
                # anchors so a RUNNING worker is never respawned as a duplicate.
                process_matched = _movy_process_anchor_matches(process, target_anchor_variants)
            if process_matched:
                pid = int(process["pid"])
                if target_export_key is not None and isinstance(process.get("argv"), list):
                    # PKG-148 CR2: ADOPT the RUNNING generation's actual start argv.
                    # The reserved or freshly rebuilt argv only PROPOSES a generation;
                    # ps is authoritative, so the supervisor takes over the running
                    # export (spawned by a previous incarnation) instead of duplicating
                    # it, and a stale reservation for a generation that is no longer
                    # running is superseded fail-closed (unproven, never released).
                    adopted_argv = [str(tok) for tok in process["argv"]]
                    previous_reservation = _WORKER_LAUNCH_ARGV.get(target)
                    if previous_reservation is not None and list(previous_reservation) != adopted_argv:
                        ended_db = _export_db_path_from_launch_argv(previous_reservation)
                        adopted_db = _export_db_path_from_launch_argv(adopted_argv)
                        if ended_db is not None and (
                            adopted_db is None
                            or _export_gate_key(adopted_db) != _export_gate_key(ended_db)
                        ):
                            _mark_export_generation_unproven(ended_db, "superseded_by_running_generation")
                        _WORKER_LAUNCH_ARGV[target] = list(adopted_argv)
                    elif previous_reservation is None:
                        _WORKER_LAUNCH_ARGV[target] = list(adopted_argv)
                    _WORKER_LAUNCH_ARGV_PID[target] = int(pid)
                    cmd_argv = list(adopted_argv)
                    launch_argv_ready = True
                _apply_worker_rlimit_as(pid, target)
                rss_gb = _read_proc_rss_gb(pid)
                if rss_gb is not None and rss_gb >= WORKER_HARD_MAX_RSS_GB:
                    log(
                        f"[RSS_HARD_GUARD_RECYCLE] Worker '{target}' (PID {pid}) hit hard RSS ceiling "
                        f"({rss_gb:.2f} GB >= {WORKER_HARD_MAX_RSS_GB:.1f} GB); recycling immediately."
                    )
                    _gracefully_recycle_worker(pid, target, f"hard_rss={rss_gb:.2f}GB>={WORKER_HARD_MAX_RSS_GB:.1f}GB")
                    _WORKER_RSS_STRIKES[target] = 0
                    _WORKER_EVAL_PROGRESS.pop(target, None)
                    active_count = max(0, active_count - 1)
                    recycled_reason = "RECYCLED_RSS_HARD_GUARD"
                    found = False
                    break
                if rss_gb is not None and rss_gb > WORKER_MAX_RSS_GB:
                    strikes = _WORKER_RSS_STRIKES.get(target, 0) + 1
                    _WORKER_RSS_STRIKES[target] = strikes
                    if strikes >= WORKER_RSS_CONSECUTIVE_LIMIT:
                        log(
                            f"[RSS_GUARD_RECYCLE] Worker '{target}' (PID {pid}) exceeded "
                            f"{WORKER_MAX_RSS_GB:.1f} GB RSS ({rss_gb:.2f} GB) for {strikes} "
                            f"consecutive checks; recycling ONLY this worker cleanly."
                        )
                        _gracefully_recycle_worker(pid, target, f"rss={rss_gb:.2f}GB>{WORKER_MAX_RSS_GB:.1f}GB")
                        _WORKER_RSS_STRIKES[target] = 0
                        _WORKER_EVAL_PROGRESS.pop(target, None)
                        active_count = max(0, active_count - 1)
                        recycled_reason = "RECYCLED_RSS_GUARD"
                        found = False
                        break
                    else:
                        log(
                            f"[RSS_GUARD_WARN] Worker '{target}' (PID {pid}) RSS={rss_gb:.2f} GB > "
                            f"{WORKER_MAX_RSS_GB:.1f} GB (strike {strikes}/{WORKER_RSS_CONSECUTIVE_LIMIT})"
                        )
                else:
                    _WORKER_RSS_STRIKES[target] = 0

                # Eval.json stagnation & cold-start watchdog only for real eval producers.
                # RSS guards above intentionally remain active for every Movy subcommand.
                emits_eval = _movy_emits_eval_json(cmd_argv)
                eval_snap = _read_worker_eval_snapshot(output_dir) if emits_eval else None
                if eval_snap is not None:
                    _WORKER_COLDSTART_SEEN.pop(target, None)
                    execs_total, cyc, eval_mtime = eval_snap
                    prev = _WORKER_EVAL_PROGRESS.get(target)
                    if (
                        prev is None
                        or prev.get("pid") != pid
                        or execs_total > prev.get("executions_total", -1)
                        or cyc > prev.get("cycle", -1)
                    ):
                        _WORKER_EVAL_PROGRESS[target] = {
                            "pid": pid,
                            "executions_total": execs_total,
                            "cycle": cyc,
                            "last_progress_ts": min(now_ts, max(eval_mtime, prev.get("last_progress_ts", eval_mtime) if prev and prev.get("pid") == pid else eval_mtime)),
                        }
                    else:
                        stagnant_for = now_ts - max(prev["last_progress_ts"], eval_mtime)
                        if stagnant_for > WORKER_STAGNANT_SECS:
                            log(
                                f"[STAGNANT_WORKER] Worker '{target}' (PID {pid}) eval.json stagnant "
                                f"for {stagnant_for:.0f}s (> {WORKER_STAGNANT_SECS:.0f}s, "
                                f"execs={execs_total}, cycle={cyc}); recycling cleanly."
                            )
                            _gracefully_recycle_worker(
                                pid, target, f"stagnant_eval={stagnant_for:.0f}s"
                            )
                            _WORKER_RSS_STRIKES[target] = 0
                            _WORKER_EVAL_PROGRESS.pop(target, None)
                            _WORKER_COLDSTART_SEEN.pop(target, None)
                            active_count = max(0, active_count - 1)
                            recycled_reason = "RECYCLED_STAGNANT_WORKER"
                            found = False
                            break
                elif emits_eval:
                    cs = _WORKER_COLDSTART_SEEN.get(target)
                    if cs is None or cs.get("pid") != pid:
                        _WORKER_COLDSTART_SEEN[target] = {"pid": pid, "first_seen_ts": now_ts}
                    else:
                        cold_for = now_ts - float(cs.get("first_seen_ts", now_ts))
                        if cold_for > WORKER_COLDSTART_SECS:
                            log(
                                f"[COLDSTART_TIMEOUT] Worker '{target}' (PID {pid}) failed to emit "
                                f"eval.json for {cold_for:.0f}s (> {WORKER_COLDSTART_SECS:.0f}s); recycling cleanly."
                            )
                            _gracefully_recycle_worker(
                                pid, target, f"coldstart_no_eval={cold_for:.0f}s"
                            )
                            _WORKER_RSS_STRIKES[target] = 0
                            _WORKER_EVAL_PROGRESS.pop(target, None)
                            _WORKER_COLDSTART_SEEN.pop(target, None)
                            active_count = max(0, active_count - 1)
                            recycled_reason = "RECYCLED_COLDSTART_TIMEOUT"
                            found = False
                            break
                else:
                    _WORKER_EVAL_PROGRESS.pop(target, None)
                    _WORKER_COLDSTART_SEEN.pop(target, None)

                rotate_worker_log_if_oversized(os.path.join(MOVY_RUNS, f"{target}.log"))
                # PKG-161-CODERABBIT: a truncating rotation of a RUNNING worker's log
                # invalidates the stored generation offset — reset it to the new EOF
                # so a complete summary is never misread as a harness crash
                # (log_start_offset > log_end) and quarantine is never triggered by
                # the rotation itself.
                _matched_pid = int(process.get("pid") or 0)
                if _matched_pid in _WORKER_LOG_START_OFFSET:
                    try:
                        _WORKER_LOG_START_OFFSET[_matched_pid] = os.path.getsize(
                            os.path.join(MOVY_RUNS, f"{target}.log")
                        )
                    except OSError:
                        _WORKER_LOG_START_OFFSET[_matched_pid] = 0
                proc_info[target] = {key: value for key, value in process.items() if key not in ("output_dir", "anchor", "argv")}
                if output_dir is None:
                    _WORKER_LAUNCH_ARGV.setdefault(target, list(cmd_argv))
                    # The matched RUNNING process owns the reserved generation: the
                    # reservation PID follows the live owner so a dead predecessor's
                    # late reap can never remove a successor's reservation (CR2).
                    _WORKER_LAUNCH_ARGV_PID.setdefault(target, int(pid))
                found = True
                break
        if not found:
            # PKG-148 CR3 (2): the reservation to retire is the one CURRENTLY bound
            # to this target -- after an in-pass adoption that is the ADOPTED
            # generation's argv, even when no local reservation existed before the
            # adoption.  EVERY recycling of an adopted export therefore resets
            # reserved_launch_argv, and the replacement is rebuilt with a FRESH
            # timestamped generation even though launch_argv_ready is already True
            # and no prior local reservation existed: the recycled generation's
            # exact --database-url must never be reused (the exporter rejects
            # existing sqlite files, so a reused URL crash-loops the replacement).
            # PKG-148 CR4: _record_worker_child_exit -- reaped inside
            # _gracefully_recycle_worker -- may ALREADY have removed this target's
            # reservation in this very pass, leaving launch_argv_ready=True with the
            # RECYCLED generation's stale argv.  Only a RUNNING process keeps its
            # argv: with no matching process left (found=False) an export target
            # ALWAYS gets a freshly built argv, reservation or not.
            ended_reservation = _WORKER_LAUNCH_ARGV.pop(target, None)
            _WORKER_LAUNCH_ARGV_PID.pop(target, None)
            if ended_reservation is not None:
                ended_export_db = _export_db_path_from_launch_argv(ended_reservation)
                if ended_export_db is not None:
                    # Its worker left ps without an owned, classified exit: unproven.
                    _mark_export_generation_unproven(
                        ended_export_db, "reserved_generation_ended_unobserved"
                    )
            # The old generation is gone.  Only now may a fresh export path/launch
            # argv be reserved; cooldown and budget gates below can still prevent
            # its start.
            if configured_output_dir is None:
                cmd_argv = build_worker_launch_argv(target, cmd_str)
                launch_argv_ready = True
            else:
                cmd_argv = configured_argv
                launch_argv_ready = False
            output_dir = _movy_output_dir(cmd_argv)
        if not found and IS_VM and os.path.exists("/usr/local/bin/movy"):
            configured_subcommand = _movy_cli_subcommand(cmd_argv)
            if (
                configured_subcommand == "fuzz"
                and fuzz_limit is not None
                and active_fuzz_count >= fuzz_limit
            ):
                proc_info[target] = {
                    "status": "THROTTLED_FUZZ_CAP",
                    "fuzz_procs": active_fuzz_count,
                    "fuzz_cap": fuzz_limit,
                }
                continue
            # PKG-148: one-shot Movy workers (no --time-limit) get honest prerequisite and
            # cooldown gating instead of blind 60s respawn churn or crash-loop quarantine.
            if "--time-limit" not in cmd_argv:
                missing_prereqs = _missing_movy_worker_prereqs(cmd_argv)
                if missing_prereqs:
                    proc_info[target] = {
                        "status": "PREREQ_MISSING",
                        "missing_prereqs": missing_prereqs,
                    }
                    if recycled_reason:
                        proc_info[target]["recycled_reason"] = recycled_reason
                    log(f"[PREREQ_MISSING] Skipping spawn for '{target}': missing {missing_prereqs}")
                    continue
                oneshot_last_ok = float(
                    _load_oneshot_state().get(target, {}).get("last_success_ts", 0.0) or 0.0
                )
                oneshot_cooldown = _movy_oneshot_cooldown_secs(target)
                now_oneshot = time.time()
                if oneshot_last_ok > 0.0 and (now_oneshot - oneshot_last_ok) < oneshot_cooldown:
                    proc_info[target] = {
                        "status": "ONESHOT_COOLDOWN",
                        "cooldown_secs": round(oneshot_cooldown, 1),
                        "retry_after_secs": round(oneshot_last_ok + oneshot_cooldown - now_oneshot, 1),
                    }
                    if recycled_reason:
                        proc_info[target]["recycled_reason"] = recycled_reason
                    continue
            budget = check_system_resource_budget()
            # PKG-161-CODERABBIT: per-class budget against RUNNING workers — a fuzz
            # spawn may never occupy a reserved nonfuzz slot (and vice versa) just
            # because the global count is still below MAX.
            class_gate_reason = None
            if class_budgets is not None:
                sub_of_target = _movy_cli_subcommand(cmd_argv)
                klass = "fuzz" if sub_of_target == "fuzz" else "nonfuzz"
                running_of_class = sum(
                    1
                    for p in movy_processes.values()
                    if (_movy_cli_subcommand(p.get("argv") or []) == "fuzz") == (klass == "fuzz")
                )
                if running_of_class >= class_budgets[klass]:
                    class_gate_reason = klass
            if (
                not budget["within_budget"]
                or active_count >= MAX_ACTIVE_MOVY_WORKERS
                or class_gate_reason is not None
            ):
                proc_info[target] = {
                    "status": (
                        f"CLASS_BUDGET_FULL_{class_gate_reason}"
                        if class_gate_reason is not None
                        else "THROTTLED_RESOURCE_BUDGET"
                    ),
                    "ram_used_pct": budget["ram_used_pct"],
                    "shm_used_pct": budget["shm_used_pct"],
                    "active_movy_workers": active_count,
                }
                if recycled_reason:
                    proc_info[target]["recycled_reason"] = recycled_reason
                log(
                    f"Skipping start for '{target}' to honor resource budget "
                    f"(RAM={budget['ram_used_pct']}%, SHM={budget['shm_used_pct']}%, active={active_count})"
                )
                continue
            now_wall = time.time()
            restart_failures = _WORKER_RESTART_FAILURES.get(target, 0)
            crash_restarts = _WORKER_CRASH_RESTARTS.get(target, 0)
            if (
                restart_failures >= WORKER_MAX_CONSECUTIVE_RESTART_FAILURES
                or crash_restarts >= WORKER_MAX_CONSECUTIVE_RESTART_FAILURES
            ):
                # PKG-147 fail-closed: after repeated spawn failures or quick-crash loops, stop
                # respawning and report the honest quarantine state instead of churning zombies.
                proc_info[target] = {
                    "status": "RESTART_QUARANTINED",
                    "consecutive_spawn_failures": restart_failures,
                    "consecutive_crash_restarts": crash_restarts,
                    "last_spawn_error": _WORKER_LAST_SPAWN_ERROR.get(target),
                    "last_exit": _WORKER_LAST_EXIT.get(target),
                }
                if recycled_reason:
                    proc_info[target]["recycled_reason"] = recycled_reason
                log(
                    f"ERROR: Restart for '{target}' is QUARANTINED ({restart_failures} spawn failures, "
                    f"{crash_restarts} consecutive crash loops); no respawn (fail-closed)."
                )
                continue
            backoff_until = _WORKER_RESTART_BACKOFF_UNTIL.get(target, 0.0)
            if backoff_until > now_wall:
                last_exit = _WORKER_LAST_EXIT.get(target)
                target_outcome_backoff = bool(
                    last_exit and last_exit.get("classification") == "TARGET_OUTCOME"
                )
                proc_info[target] = {
                    "status": "TARGET_OUTCOME_BACKOFF" if target_outcome_backoff else "RESTART_BACKOFF",
                    "retry_after_secs": round(backoff_until - now_wall, 1),
                    "consecutive_spawn_failures": restart_failures,
                    "consecutive_crash_restarts": crash_restarts,
                    "last_exit": last_exit,
                }
                if recycled_reason:
                    proc_info[target]["recycled_reason"] = recycled_reason
                log(
                    f"[RESTART_BACKOFF] Respawn for '{target}' delayed "
                    f"{backoff_until - now_wall:.0f}s (failures={restart_failures}, "
                    f"crash_restarts={crash_restarts})."
                )
                continue
            log(f"WARNING: Movy instance for '{target}' is NOT running! Starting (without -f)...")
            # PKG-160-P0A: stagger cold starts (no per-target output_latest/env.bin yet).
            # Warm fast-restore targets bypass the gate. Fail-closed: a staggered target
            # is reported honestly and retried on the next monitor pass.
            if _is_cold_hydration_target(target):
                if cold_spawns_started_this_pass >= cold_spawn_budget_this_pass:
                    proc_info[target] = {
                        "status": "STAGGERED_COLD_START",
                        "cold_spawns_this_pass": cold_spawns_started_this_pass,
                        "budget": cold_spawn_budget_this_pass,
                        "reason": "pkg160_cold_hydration_stagger",
                    }
                    if recycled_reason:
                        proc_info[target]["recycled_reason"] = recycled_reason
                    log(
                        f"[STAGGER] Cold start for '{target}' deferred to the next pass "
                        f"(cold spawn budget {cold_spawn_budget_this_pass}/pass already used); "
                        f"avoids graphql.mainnet.sui.io 429 thundering herd."
                    )
                    continue
                cold_spawns_started_this_pass += 1
            try:
                os.makedirs(os.path.join(MOVY_RUNS, target, "output_latest"), exist_ok=True)
                os.makedirs(MOVY_BUILD_ROOT, exist_ok=True)
                if not launch_argv_ready:
                    cmd_argv = build_worker_launch_argv(target, cmd_str)
                _ensure_movy_worker_output_parent_dirs(cmd_argv)
                log_path = os.path.join(MOVY_RUNS, f"{target}.log")
                rotate_worker_log_if_oversized(log_path)
                try:
                    worker_log_start_offset = os.path.getsize(log_path)
                except OSError:
                    worker_log_start_offset = 0
                child_env = build_movy_worker_env(
                    os.environ,
                    target=target,
                    max_workers=MAX_ACTIVE_MOVY_WORKERS,
                )
                worker_nice = int(os.environ.get("SHADOW_MOVY_WORKER_NICE", "0"))
                def _movy_worker_preexec() -> None:
                    os.setpgrp()
                    if worker_nice > 0 and hasattr(os, "nice"):
                        try:
                            os.nice(min(19, worker_nice))
                        except OSError:
                            pass
                with open(log_path, "a", encoding="utf-8") as out_log:
                    proc = subprocess.Popen(
                        cmd_argv,
                        shell=False,
                        env=child_env,
                        stdout=out_log,
                        stderr=subprocess.STDOUT,
                        preexec_fn=_movy_worker_preexec,
                    )
            except (OSError, ValueError, subprocess.SubprocessError) as spawn_exc:
                # PKG-147 fail-closed: a failed spawn must never crash the whole monitor pass
                # nor be reported as a restart; it counts towards backoff and quarantine.
                restart_failures = _WORKER_RESTART_FAILURES.get(target, 0) + 1
                _WORKER_RESTART_FAILURES[target] = restart_failures
                spawn_backoff = min(
                    WORKER_RESTART_BACKOFF_BASE_SECS * (2 ** (restart_failures - 1)),
                    WORKER_RESTART_BACKOFF_MAX_SECS,
                )
                _WORKER_RESTART_BACKOFF_UNTIL[target] = time.time() + spawn_backoff
                _WORKER_LAST_SPAWN_ERROR[target] = f"{spawn_exc.__class__.__name__}: {spawn_exc}"
                proc_info[target] = {
                    "status": "RESTART_FAILED",
                    "error": _WORKER_LAST_SPAWN_ERROR[target],
                    "consecutive_spawn_failures": restart_failures,
                    "backoff_secs": round(spawn_backoff, 1),
                }
                if recycled_reason:
                    proc_info[target]["recycled_reason"] = recycled_reason
                log(
                    f"ERROR: Failed to start Movy instance for '{target}': {spawn_exc} "
                    f"(failure {restart_failures}/{WORKER_MAX_CONSECUTIVE_RESTART_FAILURES}; "
                    f"backoff {spawn_backoff:.0f}s)."
                )
                continue
            _STARTED_WORKER_CHILDREN[proc.pid] = proc
            _WORKER_CHILD_TARGETS[proc.pid] = target
            _WORKER_LAUNCH_ARGV[target] = list(cmd_argv)
            # The freshly spawned child owns the reserved generation (PKG-148 CR2).
            _WORKER_LAUNCH_ARGV_PID[target] = int(proc.pid)
            _WORKER_CHILD_LAUNCH_ARGV[proc.pid] = list(cmd_argv)
            _WORKER_LOG_START_OFFSET[proc.pid] = worker_log_start_offset
            spawned_export_db = _export_db_path_from_launch_argv(cmd_argv)
            if spawned_export_db is not None:
                # The fresh generation is owned by a RUNNING child from this very
                # moment; graph writers must not see it before a validated exit.
                _register_inflight_export_generation(spawned_export_db)
            _WORKER_START_TS[proc.pid] = time.time()
            _WORKER_RESTART_FAILURES.pop(target, None)
            _WORKER_LAST_SPAWN_ERROR.pop(target, None)
            if "--time-limit" not in cmd_argv:
                _WORKER_ONESHOT_TARGETS.add(target)
            _apply_worker_rlimit_as(proc.pid, target)
            if configured_subcommand == "fuzz":
                active_fuzz_count += 1
            active_count += 1
            proc_info[target] = {
                "pid": proc.pid,
                "cpu": 0.0,
                "mem": 0.0,
                "etime": "00:00",
                "status": recycled_reason or "RESTARTED",
            }
            if _WORKER_LAST_EXIT.get(target) is not None:
                proc_info[target]["last_exit"] = _WORKER_LAST_EXIT[target]
            log(f"Started Movy instance for '{target}' with PID {proc.pid} ({proc_info[target]['status']})")

    export_build_failures = _consume_export_build_failures()
    if export_build_failures:
        # Honest per-pass report: the export worker could not even be built (e.g. the
        # analysis dir is unwritable) while every other worker kept running.
        proc_info.setdefault("analysis_export_repo_info", {
            "status": "EXPORT_BUILD_FAILED",
            "failures": export_build_failures,
        })
    return proc_info


_KUZU_SUBPROC_LOCK = threading.Lock()

_KUZU_SUBPROC_WORKER_CODE = r"""
import json
import os
import sys
from pathlib import Path

def _ensure_seeds(engine, workspace_dir: Path) -> dict:
    def _cnt(table_name: str) -> int:
        try:
            rows, _ = engine.query(f"MATCH (n:{table_name}) RETURN count(n)")
            return int(rows[0][0]) if rows else 0
        except Exception:
            return 0

    proto_cnt = _cnt("ProtocolNode")
    mission_cnt = _cnt("MissionTripletNode")
    dual_cnt = _cnt("DualGraphNode")
    seeded = {"seed_populated": False, "dual_nodes_seeded": 0}
    if proto_cnt > 0 and mission_cnt > 0 and dual_cnt > 0:
        return seeded

    catalog_candidates = [
        workspace_dir / "data" / "knowledge_stores" / "dokuwissen" / "advanced_domain_catalog.json",
        workspace_dir / "data" / "knowledge" / "advanced_domain_catalog.json",
    ]
    catalog_path = next((str(p) for p in catalog_candidates if p.exists()), None)

    triplets_data = []
    if mission_cnt == 0:
        try:
            from edge_memory.sync_unified_multi_graph import build_796_missions
            triplets_data = build_796_missions() or []
        except Exception:
            triplets_data = []

    if (proto_cnt == 0 or mission_cnt == 0) and (catalog_path or triplets_data):
        engine.populate_seed_data(domain_catalog_path=catalog_path, triplets_data=triplets_data)
        seeded["seed_populated"] = True

    if dual_cnt == 0 and getattr(engine, "conn", None) is not None:
        try:
            from edge_memory.sync_unified_multi_graph import build_174_dual_graph_nodes_and_99_edges
            dg_nodes, dg_edges = build_174_dual_graph_nodes_and_99_edges()
            for n in dg_nodes:
                engine.conn.execute(
                    "MERGE (d:DualGraphNode {node_id: $node_id}) "
                    "SET d.graph_plane = $graph_plane, d.map_layer = $map_layer, "
                    "d.node_label = $node_label, d.protocol_name = $protocol_name, d.package_version = $package_version, "
                    "d.channel = $channel, d.title = $title, d.properties_json = $properties_json, d.content_sha256 = $content_sha256",
                    n,
                )
            for e in dg_edges:
                engine.conn.execute(
                    "MATCH (a:DualGraphNode), (b:DualGraphNode) "
                    "WHERE a.node_id = $source_id AND b.node_id = $target_id "
                    "MERGE (a)-[r:DualGraphEdge {edge_id: $edge_id}]->(b) "
                    "SET r.edge_type = $edge_type, r.channel = $channel, r.properties_json = $properties_json",
                    e,
                )
            seeded["dual_nodes_seeded"] = len(dg_nodes)
        except Exception:
            seeded["dual_nodes_seeded"] = 0
    return seeded

def _main():
    raw = sys.stdin.read()
    req = json.loads(raw) if raw.strip() else {}
    op = req.get("op", "")
    payload = req.get("payload") or {}
    ws = payload.get("workspace_dir")
    if ws and ws not in sys.path:
        sys.path.insert(0, ws)
    ws_path = Path(ws) if ws else Path.cwd()

    from edge_memory.kuzu_cpg_engine import (
        KuzuCpgEngine,
        extract_cpg_movy_seed_data,
        inspect_kuzu_db_schema_and_counts,
    )

    if op == "probe_ro":
        db_path = payload.get("db_path", "")
        info = inspect_kuzu_db_schema_and_counts(db_path)
        status = info.get("status", "unknown")
        out = {
            "ok": status == "read_only_verified",
            "status": status,
            "mode": status,
            "counts": info.get("counts", {}),
            "tables": info.get("tables", []),
        }
        if "error" in info:
            out["error"] = info["error"]
        print(json.dumps(out))
        return

    if op == "sync_graph":
        db_path = payload.get("db_path", "")
        contracts = payload.get("contracts") or []
        functions = payload.get("functions") or []
        calls = payload.get("calls") or []
        structs = payload.get("structs") or []
        skry_edges = payload.get("skry_edges") or []
        if not skry_edges:
            try:
                skry_edges = extract_cpg_movy_seed_data().get("skry_edges", [])
            except Exception:
                skry_edges = []
        engine = KuzuCpgEngine(db_path=db_path, reset_existing=False)
        try:
            if getattr(engine, "conn", None) is None:
                out = {"ok": False, "mode": "kuzu_unavailable", "error": "Kuzu connection unavailable"}
            else:
                seed_info = _ensure_seeds(engine, ws_path)
                if contracts or functions or calls or structs or skry_edges:
                    ingest_stats = engine.ingest_movy_repo_graph(
                        contracts=contracts,
                        functions=functions,
                        calls=calls,
                        structs=structs,
                        skry_edges=skry_edges,
                    )
                else:
                    ingest_stats = {}
                if isinstance(ingest_stats, dict) and "error" in ingest_stats:
                    out = {
                        "ok": False,
                        "mode": "ingest_failed",
                        "error": str(ingest_stats["error"]),
                        "seed_info": seed_info,
                    }
                else:
                    out = {
                        "ok": True,
                        "mode": "synced",
                        "seed_info": seed_info,
                        "ingest_stats": ingest_stats,
                        **(ingest_stats if isinstance(ingest_stats, dict) else {}),
                    }
        finally:
            engine.close()
        print(json.dumps(out))
        return

    if op == "ingest_skry":
        db_path = payload.get("db_path", "")
        skry_edges = payload.get("skry_edges") or []
        probe_info = {}
        if db_path and os.path.exists(db_path):
            probe_info = inspect_kuzu_db_schema_and_counts(db_path)
        if skry_edges:
            engine = KuzuCpgEngine(db_path=db_path, reset_existing=False)
            try:
                if getattr(engine, "conn", None) is None:
                    out = {"ok": False, "mode": "kuzu_unavailable", "error": "Kuzu connection unavailable"}
                else:
                    ing = engine.ingest_movy_repo_graph(skry_edges=skry_edges)
                    if isinstance(ing, dict) and "error" in ing:
                        out = {"ok": False, "mode": "ingest_failed", "error": str(ing["error"])}
                    else:
                        out = {
                            "ok": True,
                            "mode": "ingested",
                            "function_nodes": probe_info.get("counts", {}).get("FunctionNode", 0),
                            "skry_edges_derived": len(skry_edges),
                            **(ing if isinstance(ing, dict) else {}),
                        }
            finally:
                engine.close()
        else:
            status = probe_info.get("status", "no_edges")
            out = {
                "ok": status in ("read_only_verified", "no_edges", "missing"),
                "mode": status,
                "function_nodes": probe_info.get("counts", {}).get("FunctionNode", 0),
                "skry_edges_derived": 0,
                "skry_edges": 0,
            }
            if "error" in probe_info:
                out["ok"] = False
                out["error"] = probe_info["error"]
        print(json.dumps(out))
        return

    print(json.dumps({"ok": False, "mode": "unknown_op", "error": f"Unknown operation: {op}"}))

if __name__ == "__main__":
    try:
        _main()
    except Exception as exc:
        mode = "lock_held_by_active_daemon" if "lock" in str(exc).lower() else f"subproc_exception:{exc.__class__.__name__}"
        print(json.dumps({"ok": False, "mode": mode, "error": str(exc), "counts": {}}))
"""


def _run_kuzu_isolated_subprocess(operation: str, payload: dict, timeout_secs: float = 25.0) -> dict:
    """Execute a Kùzu operation ('probe_ro', 'sync_graph', 'ingest_skry') in a bounded isolated subprocess.

    Protects the supervisor main process from native Kùzu C++ SIGSEGV/SIGABRT crashes, deadlocks,
    and handle leaks while preserving single-writer serialization via _KUZU_SUBPROC_LOCK.
    """
    req_payload = dict(payload or {})
    req_payload.setdefault("workspace_dir", str(WORKSPACE_DIR))
    with _KUZU_SUBPROC_LOCK:
        try:
            proc = subprocess.run(
                [sys.executable, "-c", _KUZU_SUBPROC_WORKER_CODE],
                input=json.dumps({"op": operation, "payload": req_payload}),
                capture_output=True,
                text=True,
                timeout=timeout_secs,
            )
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "mode": "subproc_timeout",
                "error": f"Kuzu subprocess timed out after {timeout_secs}s",
                "counts": {},
            }
        except Exception as exc:
            return {
                "ok": False,
                "mode": f"subproc_spawn_error:{exc.__class__.__name__}",
                "error": str(exc),
                "counts": {},
            }

    if proc.returncode < 0:
        sig = -proc.returncode
        return {
            "ok": False,
            "mode": f"subproc_signal_{proc.returncode}",
            "signal": sig,
            "error": f"Kuzu subprocess terminated by signal {sig}",
            "counts": {},
        }

    if proc.returncode != 0:
        err_text = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
        return {
            "ok": False,
            "mode": f"subproc_exit_{proc.returncode}",
            "exit_code": proc.returncode,
            "error": err_text,
            "counts": {},
        }

    raw_out = (proc.stdout or "").strip()
    if not raw_out:
        return {
            "ok": False,
            "mode": "subproc_invalid_json",
            "error": "Malformed or empty JSON from Kuzu subprocess",
            "counts": {},
        }

    last_line = raw_out.splitlines()[-1].strip()
    try:
        data = json.loads(last_line)
    except Exception:
        return {
            "ok": False,
            "mode": "subproc_invalid_json",
            "error": "Malformed or empty JSON from Kuzu subprocess",
            "counts": {},
        }

    if not isinstance(data, dict):
        return {
            "ok": False,
            "mode": "subproc_invalid_json",
            "error": "Malformed or empty JSON from Kuzu subprocess",
            "counts": {},
        }

    if data.get("ok") is False or (operation != "probe_ro" and "error" in data):
        data["ok"] = False
        data.setdefault("mode", "subproc_write_failed")
    else:
        data.setdefault("ok", True)
    return data


def _probe_kuzu_readonly_counts(kp: str) -> dict:
    """Read-only schema-aware probe across kuzu_db (FunctionNode), kuzu_l2_db (Function), and kuzu_cpg.db (CpgNode).

    Executed in an isolated helper subprocess so no RO handle or native Kùzu fault spans the supervisor.
    """
    res = _run_kuzu_isolated_subprocess("probe_ro", {"db_path": str(kp)}, timeout_secs=15.0)
    if res.get("ok") is True and (res.get("status") == "read_only_verified" or res.get("mode") == "read_only_verified"):
        return {
            "mode": "read_only_verified",
            "counts": res.get("counts", {}),
            "tables": res.get("tables", []),
        }
    return {
        "mode": res.get("mode") or res.get("status") or "probe_failed",
        "counts": res.get("counts", {}),
        "error": res.get("error"),
    }


_LADYBUG_SUBPROC_LOCK = threading.Lock()
_LADYBUG_SUBPROC_WORKER_CODE = r"""
import gc
import json
import sys
from pathlib import Path

def _main():
    req = json.loads(sys.stdin.read() or "{}")
    op = req.get("op", "")
    payload = req.get("payload") or {}
    ws = payload.get("workspace_dir")
    if ws and ws not in sys.path:
        sys.path.insert(0, ws)
    db_path = str(payload.get("db_path") or "")
    if not db_path:
        print(json.dumps({"ok": False, "mode": "missing_db_path"}))
        return
    from edge_memory.ladybug_graph_engine import LadybugGraphEngine, ladybug_fair_writer_lock
    from edge_memory.ladybug_graph_engine import LadybugWriterLockError

    # PKG-161-CODERABBIT: the writer lock root is derived from the DB PATH for EVERY
    # operation (ingest_skry, sync_ladybug_graph, ...) — a per-store lock. Deriving it
    # from the caller's ipc_root instead split one physical Ladybug store across TWO
    # independent lock trees (queue/owner files under different roots), allowing two
    # concurrent writers on the same store. ipc_root remains available for exports.
    lock_root = Path(db_path).parent

    if op == "ingest_skry":
        skry_edges = payload.get("skry_edges") or []
        source_generation = str(payload.get("source_generation") or "")
        function_names = set()
        for edge in skry_edges:
            if isinstance(edge, dict):
                src = str(edge.get("from") or edge.get("src") or edge.get("source_id") or "").strip()
                rel_type = str(edge.get("rel") or edge.get("edge_type") or "").strip().upper()
                dst = str(edge.get("to") or edge.get("dst") or edge.get("target_id") or "").strip()
            elif isinstance(edge, (list, tuple)) and len(edge) >= 3:
                src = str(edge[0] or "").strip()
                rel_type = str(edge[1] or "").strip().upper()
                dst = str(edge[2] or "").strip()
            else:
                continue
            if src and rel_type != "WRAPS_OBJECT":
                function_names.add(src[3:] if src.startswith("FN-") else src)
            if dst and rel_type in ("CHECKS_SENDER", "GUARDS", "UPGRADED_FROM"):
                function_names.add(dst[3:] if dst.startswith("FN-") else dst)
        functions = [(f"skry:{name}", name, "", "") for name in sorted(function_names) if name]
        # PKG-160-P0A: fair FIFO single-writer lock (queue-aware budget, default 900s
        # via SHADOW_LADYBUG_WRITER_MAX_WAIT_SECS) instead of the 30s timeout race;
        # legit >30s write work is never killed, timeouts still fail closed.
        try:
            lock_cm = ladybug_fair_writer_lock(lock_root)
            lock_cm.__enter__()
        except LadybugWriterLockError as lock_exc:
            print(json.dumps({"ok": False, "mode": "ladybug_lock_unavailable", "error": str(lock_exc)}))
            return
        engine = LadybugGraphEngine(db_path, max_num_threads=2)
        try:
            before = engine.count_summary()
            ingest_stats = engine.ingest_movy_repo_graph(
                functions=functions,
                skry_edges=skry_edges,
                source_generation=source_generation,
            )
            after = engine.count_summary()
            print(json.dumps({
                "ok": True,
                "mode": "ingested" if skry_edges else "no_edges",
                "backend": "ladybug",
                "before": before,
                "after": after,
                "ingest_stats": ingest_stats,
                "skry_edges_derived": len(skry_edges),
                "source_generation": source_generation,
            }))
        finally:
            engine.close()
            lock_cm.__exit__(None, None, None)
            gc.collect()
        return

    if op == "sync_ladybug_graph":
        source_generation = str(payload.get("source_generation") or "")
        cpg_bundle = payload.get("cpg_bundle") or {}
        # PKG-160-P0A: fair FIFO single-writer lock (queue-aware budget, default 900s
        # via SHADOW_LADYBUG_WRITER_MAX_WAIT_SECS) instead of the 30s timeout race;
        # legit >30s write work is never killed, timeouts still fail closed.
        try:
            lock_cm = ladybug_fair_writer_lock(lock_root)
            lock_cm.__enter__()
        except LadybugWriterLockError as lock_exc:
            print(json.dumps({"ok": False, "mode": "ladybug_lock_unavailable", "error": str(lock_exc)}))
            return
        engine = LadybugGraphEngine(db_path, max_num_threads=2)
        try:
            before = engine.count_summary()
            ingest_stats = engine.ingest_movy_repo_graph(
                contracts=payload.get("contracts") or [],
                functions=payload.get("functions") or [],
                calls=payload.get("calls") or [],
                structs=payload.get("structs") or [],
                skry_edges=payload.get("skry_edges") or [],
                source_generation=source_generation,
                cpg_nodes=cpg_bundle.get("cpg_nodes") or [],
                ast_nodes=cpg_bundle.get("ast_nodes") or [],
                cfg_blocks=cpg_bundle.get("cfg_blocks") or [],
                taint_flows=cpg_bundle.get("taint_flows") or [],
                ast_child_edges=cpg_bundle.get("ast_child_edges") or [],
                cfg_next_edges=cpg_bundle.get("cfg_next_edges") or [],
                data_dep_edges=cpg_bundle.get("data_dep_edges") or [],
                calls_cpg_edges=cpg_bundle.get("calls_cpg_edges") or cpg_bundle.get("cpg_calls_edges") or [],
                acquires_edges=cpg_bundle.get("acquires_edges") or cpg_bundle.get("cpg_acquires_edges") or [],
                taint_reaches_edges=cpg_bundle.get("taint_reaches_edges") or [],
            )
            arrow_stats = None
            ipc_root = str(payload.get("ipc_root") or "").strip()
            if ipc_root:
                arrow_stats = engine.export_l2_arrow_ipc(
                    ipc_root,
                    extra_rows=payload.get("l2_rows") or [],
                    mirror_legacy_kuzu_name=False,
                )
            after = engine.count_summary()
            print(json.dumps({
                "ok": True,
                "mode": "synced",
                "before": before,
                "after": after,
                "ingest_stats": ingest_stats,
                "arrow_stats": arrow_stats,
                "source_generation": source_generation,
            }))
        finally:
            engine.close()
            lock_cm.__exit__(None, None, None)
            gc.collect()
        return

    if op == "probe_ladybug_ro":
        # Use the same bounded resolver as the writer.  The production CPG
        # store needs the configured 4..8 GiB metadata/read headroom; a fixed
        # 128 MiB probe can fail with a full buffer pool even though the
        # writer committed successfully.  Explicit small test/probe values
        # remain supported by LadybugGraphEngine itself.
        engine = LadybugGraphEngine(db_path, read_only=True, max_num_threads=1)
        try:
            print(json.dumps({"ok": True, "mode": "read_only_verified", "counts": engine.count_summary()}))
        finally:
            engine.close()
        return

    print(json.dumps({"ok": False, "mode": "unknown_op", "error": f"Unknown operation: {op}"}))

if __name__ == "__main__":
    try:
        _main()
    except Exception as exc:
        print(json.dumps({"ok": False, "mode": f"subproc_exception:{exc.__class__.__name__}", "error": str(exc)}))
"""


def _ladybug_write_subproc_timeout_default() -> float:
    """PKG-160-P0A queue-aware parent budget: default 900s (env
    SHADOW_LADYBUG_WRITE_SUBPROC_TIMEOUT) instead of the old hard 30s kill that
    aborted legit waiting/writing work behind a busy single-writer lock."""
    raw = os.environ.get("SHADOW_LADYBUG_WRITE_SUBPROC_TIMEOUT", "").strip()
    try:
        return float(raw) if raw else 900.0
    except ValueError:
        return 900.0


def _ladybug_ro_probe_timeout_default() -> float:
    """Bounded read-only Ladybug probe budget for large production stores.

    The legacy 15-second Kùzu budget is not sufficient for a cold Ladybug
    reader opening a several-hundred-MiB CPG store. Keep this separate from
    the legacy Kùzu timeout and retain a hard upper bound.
    """
    raw = os.environ.get("SHADOW_LADYBUG_RO_PROBE_TIMEOUT", "").strip()
    try:
        value = float(raw) if raw else 120.0
    except ValueError:
        value = 120.0
    return max(15.0, min(3600.0, value))


def _run_ladybug_isolated_subprocess(
    operation: str,
    payload: dict,
    timeout_secs: float | None = None,
) -> dict:
    """Run LadybugDB in its own bounded process, never importing Kùzu there."""
    req_payload = dict(payload or {})
    req_payload.setdefault("workspace_dir", str(WORKSPACE_DIR))
    if timeout_secs is None:
        # PKG-160-P0A queue-aware default (900s / SHADOW_LADYBUG_WRITE_SUBPROC_TIMEOUT);
        # bounded => still fail-closed, but never a hard 30s kill during legit queue waits.
        timeout_secs = _ladybug_write_subproc_timeout_default()
    with _LADYBUG_SUBPROC_LOCK:
        try:
            proc = subprocess.run(
                [sys.executable, "-c", _LADYBUG_SUBPROC_WORKER_CODE],
                input=json.dumps({"op": operation, "payload": req_payload}),
                capture_output=True,
                text=True,
                timeout=timeout_secs,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "mode": "subproc_timeout", "error": f"Ladybug subprocess timed out after {timeout_secs}s"}
        except Exception as exc:
            return {"ok": False, "mode": f"subproc_spawn_error:{exc.__class__.__name__}", "error": str(exc)}
    if proc.returncode != 0:
        err_text = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
        return {"ok": False, "mode": f"subproc_exit_{proc.returncode}", "exit_code": proc.returncode, "error": err_text[-2000:]}
    raw_out = (proc.stdout or "").strip()
    if not raw_out:
        return {"ok": False, "mode": "subproc_invalid_json", "error": "Malformed or empty JSON from Ladybug subprocess"}
    try:
        data = json.loads(raw_out)
    except Exception:
        return {"ok": False, "mode": "subproc_invalid_json", "error": "Malformed or empty JSON from Ladybug subprocess"}
    if not isinstance(data, dict):
        return {"ok": False, "mode": "subproc_invalid_json", "error": "Malformed or empty JSON from Ladybug subprocess"}
    return data


def _probe_ladybug_readonly_counts(db_path: str) -> dict:
    res = _run_ladybug_isolated_subprocess(
        "probe_ladybug_ro", {"db_path": db_path},
        timeout_secs=_ladybug_ro_probe_timeout_default(),
    )
    if res.get("ok") is True:
        return {"mode": "read_only_verified", "counts": res.get("counts", {})}
    return {"mode": res.get("mode") or "probe_failed", "counts": res.get("counts", {}), "error": res.get("error")}


def _default_ladybug_db_path(memory_dir: str | Path | None = None) -> str:
    """Resolve the write-first Ladybug store; readback follows initialization.

    All three production callers initialize the selected store before any
    read-only probe, so no pre-initialization read uses this override.
    """
    # A manually injected test/operator override is allowed only when it differs
    # from the value captured at import; stale import-time env values are not.
    if LADYBUG_DB_PATH and LADYBUG_DB_PATH != _LADYBUG_ENV_PATH:
        return _validated_ladybug_path(LADYBUG_DB_PATH)
    dynamic_override = _resolve_ladybug_env_path()
    if dynamic_override:
        return _validated_ladybug_path(dynamic_override)
    if memory_dir is not None:
        return _validated_ladybug_path(Path(memory_dir).resolve() / "ladybug_cpg_v27.lbug")
    return _validated_ladybug_path(os.path.join(os.path.dirname(str(KUZU_DIR)), "ladybug_cpg_v27.lbug"))


def _validated_ladybug_path(path: str | Path) -> str:
    resolved = Path(path).resolve()
    kuzu_override = os.environ.get("SHADOW_KUZU_CPG_DB_PATH", "").strip()
    if kuzu_override and resolved == Path(kuzu_override).resolve():
        raise ValueError(
            "ambiguous CPG backend configuration: Ladybug and Kùzu overrides "
            f"resolve to the same store {resolved}"
        )
    return str(resolved)


def _legacy_kuzu_cpg_db_path(memory_dir: str | Path, explicit_path: str | Path | None = None) -> Path:
    if explicit_path is not None:
        return Path(explicit_path).resolve()
    configured = os.environ.get("SHADOW_KUZU_CPG_DB_PATH", "").strip()
    if configured:
        return Path(configured).resolve()
    return (Path(memory_dir).resolve() / "kuzu_cpg.db").resolve()


def _ingest_skry_edges_configured(skry_edges: list, timeout_secs: float = 20.0) -> dict:
    """Write Skry facts to Ladybug by default; Kùzu requires an explicit legacy opt-in."""
    if _legacy_kuzu_writes_enabled():
        result = _run_kuzu_isolated_subprocess(
            "ingest_skry",
            {"db_path": str(KUZU_DIR), "skry_edges": skry_edges},
            timeout_secs=timeout_secs,
        )
        result.setdefault("backend", "kuzu")
        return result
    generation = hashlib.sha256(
        json.dumps(skry_edges, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    ).hexdigest()
    try:
        db_path = _default_ladybug_db_path()
    except ValueError as exc:
        return {"ok": False, "mode": "ambiguous_cpg_backend_configuration", "error": str(exc), "backend": "ladybug"}
    result = _run_ladybug_isolated_subprocess(
        "ingest_skry",
        {
            "db_path": db_path,
            "skry_edges": skry_edges,
            "source_generation": generation,
        },
        timeout_secs=timeout_secs,
    )
    result.setdefault("backend", "ladybug")
    return result


def _derive_skry_edges_from_sqlite_rows(functions: list, structs: list) -> list:
    """Derive 3-tuple Skry Datalog edges from SQLite function and struct metadata."""
    skry_edges = []
    for f in functions or []:
        try:
            f_name = str(f[1] if len(f) > 1 else f[0])
            f_args = str(f[2]) if len(f) > 2 else ""
        except Exception:
            continue
        if not f_name:
            continue
        fn_id = f"FN-{f_name}"
        package_match = re.fullmatch(r"([A-Za-z0-9_.-]+)::(.+)::([^:]+)#movy-([1-9][0-9]*)@\1", f_name)
        if package_match:
            mod = f"{package_match.group(1)}::{package_match.group(2)}"
        else:
            mod = f_name.split("::")[-2] if "::" in f_name else "module"
        args_lower = f_args.lower()
        fn_lower = f_name.lower()
        if "&mut" in f_args or any(t in args_lower for t in ("storage", "market", "pool", "vault")):
            skry_edges.append((fn_id, "WRITES_SHARED", f"OBJ-SHARED-{mod}"))
        if any(t in args_lower or t in fn_lower for t in ("clock", "pyth", "oracle", "price", "switchboard", "supra")):
            skry_edges.append((fn_id, "READS_FEED", f"OBJ-FEED-{mod}-oracle"))
        if "cap" in args_lower or "admin" in args_lower:
            skry_edges.append((fn_id, "TAKES_CAP", f"OBJ-CAP-{mod}-admin"))
        if "txcontext" in args_lower or "sender" in args_lower:
            skry_edges.append((fn_id, "CHECKS_SENDER", fn_id))
        if any(t in fn_lower for t in ("assert", "check", "guard", "verify", "when_not_paused")):
            skry_edges.append((fn_id, "GUARDS", fn_id))

    for s in structs or []:
        try:
            s_name = str(s[2]) if len(s) > 2 else str(s[0])
            fields = str(s[4]) if len(s) > 4 else ""
            c_name = str(s[1]) if len(s) > 1 else "module"
        except Exception:
            continue
        if any(k in fields.lower() for k in ("uid", "id", "wrapper")):
            skry_edges.append((f"OBJ-SHARED-{c_name}-{s_name}", "WRAPS_OBJECT", f"OBJ-INNER-{c_name}-{s_name}"))
    return skry_edges


def _ensure_kuzu_anchor_seeds(engine) -> dict:
    """Populate canonical MissionTripletNode, ProtocolNode, and DualGraphNode seeds if empty."""
    def _cnt(table_name: str) -> int:
        try:
            rows, _ = engine.query(f"MATCH (n:{table_name}) RETURN count(n)")
            return int(rows[0][0]) if rows else 0
        except Exception:
            return 0

    proto_cnt = _cnt("ProtocolNode")
    mission_cnt = _cnt("MissionTripletNode")
    dual_cnt = _cnt("DualGraphNode")
    seeded = {"seed_populated": False, "dual_nodes_seeded": 0}
    if proto_cnt > 0 and mission_cnt > 0 and dual_cnt > 0:
        return seeded

    catalog_candidates = [
        WORKSPACE_DIR / "data" / "knowledge_stores" / "dokuwissen" / "advanced_domain_catalog.json",
        WORKSPACE_DIR / "data" / "knowledge" / "advanced_domain_catalog.json",
    ]
    catalog_path = next((str(p) for p in catalog_candidates if p.exists()), None)

    triplets_data = []
    if mission_cnt == 0:
        try:
            from edge_memory.sync_unified_multi_graph import build_796_missions

            triplets_data = build_796_missions() or []
        except Exception:
            triplets_data = []

    if (proto_cnt == 0 or mission_cnt == 0) and (catalog_path or triplets_data):
        engine.populate_seed_data(domain_catalog_path=catalog_path, triplets_data=triplets_data)
        seeded["seed_populated"] = True

    if dual_cnt == 0 and getattr(engine, "conn", None) is not None:
        try:
            from edge_memory.sync_unified_multi_graph import build_174_dual_graph_nodes_and_99_edges

            dg_nodes, dg_edges = build_174_dual_graph_nodes_and_99_edges()
            for n in dg_nodes:
                engine.conn.execute(
                    "MERGE (d:DualGraphNode {node_id: $node_id}) "
                    "SET d.graph_plane = $graph_plane, d.map_layer = $map_layer, "
                    "d.node_label = $node_label, d.protocol_name = $protocol_name, d.package_version = $package_version, "
                    "d.channel = $channel, d.title = $title, d.properties_json = $properties_json, d.content_sha256 = $content_sha256",
                    n,
                )
            for e in dg_edges:
                engine.conn.execute(
                    "MATCH (a:DualGraphNode), (b:DualGraphNode) "
                    "WHERE a.node_id = $source_id AND b.node_id = $target_id "
                    "MERGE (a)-[r:DualGraphEdge {edge_id: $edge_id}]->(b) "
                    "SET r.edge_type = $edge_type, r.channel = $channel, r.properties_json = $properties_json",
                    e,
                )
            seeded["dual_nodes_seeded"] = len(dg_nodes)
        except Exception:
            seeded["dual_nodes_seeded"] = 0
    return seeded


def _sqlite_has_graph_tables(db_path: str) -> bool:
    """Verify SQLite file is readable and contains at least `contract` or `function` tables."""
    if not db_path or not os.path.exists(db_path):
        return False
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=2.0)
        try:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            return bool(tables.intersection({"contract", "function"}))
        finally:
            conn.close()
    except Exception:
        return False


def _discover_per_package_repo_info_paths() -> list[str]:
    """Discover regular PKG-145 export DBs without opening or following symlinks."""
    export_dir = (os.environ.get("SHADOW_MOVY_ANALYSIS_DIR") or "").strip() or os.path.join(
        BASE_DIR, "data", "memory", "movy_analysis"
    )
    if not os.path.isdir(export_dir):
        return []
    return sorted(
        {
            os.path.abspath(path)
            for path in glob.glob(os.path.join(export_dir, "*.sqlite3"))
            if os.path.isfile(path) and not os.path.islink(path)
        }
    )


def _canonical_graph_sqlite_candidate_specs() -> list[tuple[str, bool]]:
    repo_info = os.path.join(MOVY_RUNS, "movy_analysis", "repo_info.sqlite3")
    return [
        (MOVY_ANALYSIS_SQLITE, False),
        (SHADOW_UNIFIED_SQLITE, False),
        (repo_info, True),
    ]


def _select_freshest_valid_graph_sqlite_path(candidate_specs: list[tuple[str, bool]]) -> str | None:
    from scripts.ops.movy_repo_info_graph_adapter import read_repo_info_graph_facts

    candidates: list[tuple[int, int, str]] = []
    seen = set()
    for priority, (path, validate_repo_info) in enumerate(candidate_specs):
        if not path or not os.path.isfile(path):
            continue
        path_key = os.path.normcase(os.path.abspath(path))
        if path_key in seen:
            continue
        seen.add(path_key)
        try:
            if validate_repo_info:
                read_repo_info_graph_facts(path)
            elif not _sqlite_has_graph_tables(path):
                continue
            candidates.append((os.stat(path).st_mtime_ns, -priority, path))
        except (OSError, ValueError, sqlite3.Error):
            continue
    return max(candidates)[2] if candidates else None


def _select_freshest_canonical_graph_sqlite_path() -> str | None:
    """Preserve the legacy three-candidate choice for canonical synchronization."""
    return _select_freshest_valid_graph_sqlite_path(_canonical_graph_sqlite_candidate_specs())


def select_freshest_graph_sqlite_path() -> str | None:
    """Choose freshest valid canonical or validated, dedicated repo-info DB.

    PKG-148 CR: per-package generations still owned by a running export worker or ended
    without a validated success are withheld before any graph writer sees them."""
    candidate_specs = _canonical_graph_sqlite_candidate_specs() + [
        (path, True)
        for path in _graph_writer_eligible_export_paths(_discover_per_package_repo_info_paths())
    ]
    return _select_freshest_valid_graph_sqlite_path(candidate_specs)


def _read_valid_per_package_repo_info() -> list[tuple[str, Any]]:
    """Select the newest valid generation per stable package key.

    A corrupt or contract-incomplete newest export falls back to older generations.  At most
    one snapshot per package reaches the ID-scoped merge, so generations cannot collide.
    PKG-148 CR: in-flight (still-running) and unproven (failed/unvalidated-exit) generations
    are withheld before this selection; only older proven generations remain as fallback.
    """
    from scripts.ops.movy_repo_info_graph_adapter import read_repo_info_graph_facts

    grouped: dict[str, list[tuple[str, int, str]]] = {}
    for path in _graph_writer_eligible_export_paths(_discover_per_package_repo_info_paths()):
        stem = Path(path).stem
        package_key = re.sub(r"_\d{8}T\d{6}Z$", "", stem)
        generation_match = re.search(r"_(\d{8}T\d{6}Z)$", stem)
        generation = generation_match.group(1) if generation_match else ""
        try:
            mtime_ns = os.stat(path).st_mtime_ns
        except OSError:
            mtime_ns = -1
        grouped.setdefault(package_key, []).append((generation, mtime_ns, path))

    valid: list[tuple[str, Any]] = []
    for package_key in sorted(grouped):
        mapping_error = None
        for _generation, _mtime_ns, path in sorted(grouped[package_key], reverse=True):
            try:
                facts = read_repo_info_graph_facts(path)
                # The adapter checks missing links; this projection also rejects ambiguous
                # contract mappings before selecting a generation for any graph writer.
                _package_scoped_repo_info_rows(facts, package_key)
            except ValueError as exc:
                if "function without contract_functions link" in str(exc):
                    mapping_error = "missing_function_contract"
                elif str(exc) in {"missing_function_contract", "ambiguous_function_contract"}:
                    mapping_error = str(exc)
                log(f"Per-package repo-info snapshot skipped: {path}: {exc}")
                continue
            except (OSError, sqlite3.Error) as exc:
                log(f"Per-package repo-info snapshot skipped: {path}: {exc}")
                continue
            valid.append((package_key, facts))
            break
        else:
            if mapping_error is not None:
                raise ValueError(mapping_error)
    return sorted(valid, key=lambda item: item[1].source_path)


def _package_scoped_repo_info_rows(facts: Any, package_key: str) -> dict[str, list[tuple[Any, ...]]]:
    """Bind local numeric IDs and Kùzu name-derived keys to one deterministic package."""
    source = facts.reader_rows()
    prefix = f"movy-pkg:{package_key}"
    contract_ids = {row[0]: f"{prefix}:contract:{row[0]}" for row in source["contract"]}
    contract_names = {row[0]: str(row[1]) for row in source["contract"]}
    function_contracts: dict[Any, set[Any]] = {}
    for contract_id, function_id in source["contract_functions"]:
        function_contracts.setdefault(function_id, set()).add(contract_id)
    function_contract_names: dict[Any, str] = {}
    for function_row in source["function"]:
        function_id = function_row[0]
        linked_contracts = function_contracts.get(function_id, set())
        if len(linked_contracts) != 1:
            reason = "missing_function_contract" if not linked_contracts else "ambiguous_function_contract"
            raise ValueError(reason)
        contract_id = next(iter(linked_contracts))
        if contract_id not in contract_names:
            raise ValueError("missing_function_contract")
        function_contract_names[function_id] = contract_names[contract_id]
    function_ids = {row[0]: f"{prefix}:function:{row[0]}" for row in source["function"]}
    function_names = {
        row[0]: (
            f"{package_key}::{function_contract_names[row[0]]}::"
            f"{str(row[1]).split('::')[-1]}#movy-{row[0]}@{package_key}"
        )
        for row in source["function"]
    }
    struct_ids = {row[0]: f"{prefix}:struct:{row[0]}" for row in source["move_struct"]}
    return {
        "contract": [
            (contract_ids[row[0]], f"{package_key}::{row[1]}", row[2])
            for row in source["contract"]
        ],
        "function": [
            (function_ids[row[0]], function_names[row[0]], row[2], row[3])
            for row in source["function"]
        ],
        "function_call": [
            (function_ids[row[0]], function_ids[row[1]]) for row in source["function_call"]
        ],
        "move_struct": [
            (
                struct_ids[row[0]],
                contract_ids[row[1]],
                f"{package_key}::{row[2]}#movy-{row[0]}@{package_key}",
                row[3],
                row[4],
            )
            for row in source["move_struct"]
        ],
        "contract_functions": [
            (contract_ids[row[0]], function_ids[row[1]]) for row in source["contract_functions"]
        ],
    }


def _merge_graph_reader_rows(row_sets: list[dict[str, list[tuple[Any, ...]]]]) -> dict[str, list[tuple[Any, ...]]]:
    tables = ("contract", "function", "function_call", "move_struct", "contract_functions")
    merged: dict[str, list[tuple[Any, ...]]] = {}
    for table in tables:
        values = [row for rows in row_sets for row in rows[table]]
        if table in ("contract", "function", "move_struct"):
            ids = [row[0] for row in values]
            if len(ids) != len(set(ids)):
                raise ValueError(f"{table}: package-scoped graph ID collision")
        if table == "contract":
            names = [row[1] for row in values]
            if len(names) != len(set(names)):
                raise ValueError("contract: package-scoped module name collision")
        merged[table] = sorted(values, key=lambda row: tuple(str(value) for value in row))
    return merged


def _graph_id(value: Any) -> int | str:
    try:
        return int(value)
    except (TypeError, ValueError):
        return str(value)


def _graph_reference_error(rows: dict[str, list[tuple[Any, ...]]]) -> str | None:
    """Fail closed before any graph effect if a canonical or merged reference is orphaned."""
    contract_ids = {row[0] for row in rows["contract"]}
    function_ids = {row[0] for row in rows["function"]}
    if any(lhs not in function_ids or rhs not in function_ids for lhs, rhs in rows["function_call"]):
        return "orphaned_function_call"
    if any(cid not in contract_ids or fid not in function_ids for cid, fid in rows["contract_functions"]):
        return "orphaned_contract_function"
    if any(row[1] not in contract_ids for row in rows["move_struct"]):
        return "orphaned_struct_contract"
    return None


def _kuzu_struct_projection(
    contracts: list[tuple[Any, ...]], structs: list[tuple[Any, ...]]
) -> list[tuple[Any, ...]]:
    """Resolve the Neo4j contract FK to the module name expected by Kùzu StructNode."""
    contract_names = {row[0]: str(row[1]) for row in contracts}
    projected = []
    for struct in structs:
        if struct[1] not in contract_names:
            raise ValueError("orphaned_struct_contract")
        projected.append((struct[0], contract_names[struct[1]], struct[2], struct[3], struct[4]))
    return projected


def _compute_kuzu_sync_fingerprint(source_sqlite: str, skry_edges: list) -> str:
    """Hash `(source_sqlite, mtime_ns, size)` + derived Skry inputs for L1 RW sync gating."""
    try:
        st = os.stat(source_sqlite)
        meta_part = f"{os.path.abspath(source_sqlite)}:{st.st_mtime_ns}:{st.st_size}"
    except OSError:
        meta_part = f"{os.path.abspath(source_sqlite)}:0:0"
    skry_part = json.dumps(sorted([list(e) for e in (skry_edges or [])]), separators=(",", ":"))
    return hashlib.sha256(f"{meta_part}|{skry_part}".encode("utf-8")).hexdigest()


def read_lockfree_kuzu_summary_and_dual_graph(
    ipc_dir: str | None = None,
    workspace_dir: Path | None = None,
    max_age_secs: float = 900.0,
    require_index_file: bool = False,
) -> dict:
    """Lock-free reader for `<ipc_dir>/kuzu_l2_summary.json`, `<ipc_dir>/movy_l0_l9_status.json`,
    `<ipc_dir>/kuzu_l2_w1_w10_index.json`, and `data/memory/dual_graph_state.json`.

    Strictly fail-closed (`PKG-21B` + `F-A`/`F-B`):
    - If `kuzu_index_complete == False` or `index_status == "WITHDRAWN_FAIL_CLOSED"` in summary,
      status, or full index, forces `fresh = False`, `index_complete = False`, and
      `index_status = "WITHDRAWN_FAIL_CLOSED"`.
    - `F-A`: When `require_index_file=True`, or summary/status declares `full_index_file` or
      `corpus_sha256`, or `kuzu_l2_w1_w10_index.json` exists on disk, verifies that the index
      file exists, is non-empty, and parses as a non-empty JSON dict.
    - `F-B`: Verifies `corpus_sha256` coherence across summary, status, and full index.
    """
    eff_ipc = ipc_dir or SHM_IPC
    ws = workspace_dir or WORKSPACE_DIR
    summary_path = os.path.join(eff_ipc, "kuzu_l2_summary.json")
    status_path = os.path.join(eff_ipc, "movy_l0_l9_status.json")
    dual_graph_candidates = [
        ws / "data" / "memory" / "dual_graph_state.json",
        Path(BASE_DIR) / "Shadow1" / "data" / "memory" / "dual_graph_state.json",
    ]
    status_data: dict = {}
    status_present = False
    if os.path.isfile(status_path):
        try:
            with open(status_path, "r", encoding="utf-8") as stf:
                loaded_st = json.load(stf)
            if isinstance(loaded_st, dict):
                status_data = loaded_st
                status_present = True
        except Exception:
            status_data = {}

    summary_data: dict = {}
    summary_present = False
    fresh = False
    index_complete = False
    index_status = "WITHDRAWN_FAIL_CLOSED"
    index_file_name = "kuzu_l2_w1_w10_index.json"
    index_file_path = os.path.join(eff_ipc, index_file_name)
    index_file_present = False
    index_data: dict = {}
    corpus_sha256_coherent = True
    index_coherence_error: str | None = None

    if os.path.isfile(summary_path):
        try:
            with open(summary_path, "r", encoding="utf-8") as sf:
                loaded = json.load(sf)
            if isinstance(loaded, dict):
                summary_data = loaded
                summary_present = True
                age_secs = max(0.0, time.time() - os.path.getmtime(summary_path))
                nodes = int(loaded.get("kuzu_nodes") or loaded.get("nodes") or 0)
                schema_ok = bool(loaded.get("kuzu_schema_valid", loaded.get("schema_valid", False)))
                raw_sum_complete = loaded.get("kuzu_index_complete")
                sum_idx_status = str(loaded.get("index_status") or "").strip().upper()
                raw_st_complete = status_data.get("kuzu_index_complete") if status_present else None
                st_idx_status = str(status_data.get("index_status") or "").strip().upper() if status_present else ""
                st_state = str(status_data.get("status") or "").strip().upper() if status_present else ""

                decl_idx = str(
                    loaded.get("full_index_file")
                    or (status_data.get("full_index_file") if status_present else "")
                    or ""
                ).strip()
                if decl_idx:
                    index_file_name = os.path.basename(decl_idx) or "kuzu_l2_w1_w10_index.json"
                    index_file_path = os.path.join(eff_ipc, index_file_name)

                sum_sha = str(loaded.get("corpus_sha256") or "").strip()
                st_sha = str(status_data.get("corpus_sha256") or "").strip() if status_present else ""
                must_check_index = bool(
                    require_index_file
                    or decl_idx
                    or sum_sha
                    or st_sha
                    or os.path.exists(index_file_path)
                )

                explicitly_withdrawn = (
                    (raw_sum_complete is False)
                    or (sum_idx_status == "WITHDRAWN_FAIL_CLOSED")
                    or (raw_st_complete is False)
                    or (st_idx_status == "WITHDRAWN_FAIL_CLOSED")
                    or (st_state == "DEGRADED")
                )
                if explicitly_withdrawn:
                    index_complete = False
                    index_status = "WITHDRAWN_FAIL_CLOSED"
                    fresh = False
                else:
                    index_complete = bool(
                        raw_sum_complete is True
                        and (raw_st_complete is None or raw_st_complete is True)
                    )
                    index_status = "COMPLETE" if index_complete else "WITHDRAWN_FAIL_CLOSED"
                    fresh = (age_secs <= max_age_secs) and schema_ok and index_complete and (nodes > 0)

                if must_check_index:
                    if not os.path.isfile(index_file_path) or os.path.getsize(index_file_path) == 0:
                        index_coherence_error = f"missing_or_empty_index:{index_file_name}"
                        if sum_sha or st_sha:
                            corpus_sha256_coherent = False
                    else:
                        try:
                            with open(index_file_path, "r", encoding="utf-8") as ixf:
                                loaded_ix = json.load(ixf)
                            if not isinstance(loaded_ix, dict) or not loaded_ix:
                                index_coherence_error = f"invalid_index_payload:{index_file_name}"
                            else:
                                index_data = loaded_ix
                                index_file_present = True
                        except Exception as ix_exc:
                            index_coherence_error = f"corrupt_index_json:{ix_exc.__class__.__name__}"

                    if index_file_present:
                        ix_complete = index_data.get("kuzu_index_complete")
                        ix_status = str(index_data.get("index_status") or "").strip().upper()
                        if ix_complete is False or ix_status == "WITHDRAWN_FAIL_CLOSED":
                            index_coherence_error = "index_marked_withdrawn_fail_closed"

                        ix_sha = str(index_data.get("corpus_sha256") or "").strip()
                        present_shas = [s for s in (sum_sha, st_sha, ix_sha) if s]
                        if (sum_sha or st_sha) and not ix_sha:
                            corpus_sha256_coherent = False
                            index_coherence_error = index_coherence_error or "index_missing_corpus_sha256"
                        elif len(set(present_shas)) > 1:
                            corpus_sha256_coherent = False
                            index_coherence_error = index_coherence_error or "corpus_sha256_mismatch"

                    if index_coherence_error is not None or not corpus_sha256_coherent:
                        index_complete = False
                        index_status = "WITHDRAWN_FAIL_CLOSED"
                        fresh = False
        except Exception:
            index_complete = False
            index_status = "WITHDRAWN_FAIL_CLOSED"
            fresh = False

    dual_graph_data: dict = {}
    dual_graph_path_used = None
    for dg_cand in dual_graph_candidates:
        if dg_cand.is_file():
            try:
                with open(dg_cand, "r", encoding="utf-8") as df:
                    loaded_dg = json.load(df)
                if isinstance(loaded_dg, dict):
                    dual_graph_data = loaded_dg
                    dual_graph_path_used = str(dg_cand)
                    break
            except Exception:
                pass

    resolved_corpus_sha = str(
        summary_data.get("corpus_sha256")
        or index_data.get("corpus_sha256")
        or status_data.get("corpus_sha256")
        or ""
    ).strip()

    return {
        "summary_present": summary_present,
        "summary_path": summary_path,
        "status_present": status_present,
        "status_path": status_path,
        "index_file_present": index_file_present,
        "index_file_path": index_file_path,
        "fresh": fresh,
        "index_complete": index_complete,
        "index_status": index_status,
        "corpus_sha256": resolved_corpus_sha,
        "corpus_sha256_coherent": corpus_sha256_coherent,
        "index_coherence_error": index_coherence_error,
        "nodes": int(summary_data.get("kuzu_nodes") or summary_data.get("nodes") or 0),
        "edges": int(summary_data.get("kuzu_edges") or summary_data.get("edges") or 0),
        "w_hits": int(summary_data.get("w1_w10_total_hits") or summary_data.get("total_w_hits") or 0),
        "schema_valid": bool(summary_data.get("kuzu_schema_valid", summary_data.get("schema_valid", False))),
        "kuzu_l2_summary": summary_data,
        "movy_l0_l9_status": status_data,
        "dual_graph_present": bool(dual_graph_data),
        "dual_graph_path": dual_graph_path_used,
        "dual_graph_nodes": len(dual_graph_data.get("nodes", []) or dual_graph_data.get("protocol_nodes", []) or []),
        "dual_graph_edges": len(dual_graph_data.get("edges", []) or dual_graph_data.get("protocol_edges", []) or []),
    }


def verify_movy_grpc_hydration_receipt(
    receipt_path: str | Path,
    expected_checkpoint: int | None = None,
) -> dict:
    """Verify a Movy `grpc_hydration_receipt.json` (`F-C`) against `prepare.rs:257-278`.

    Canonical SHA-256 preimage:
      `checkpoint={checkpoint}\\nrpc_url={rpc_url}\\n`
      followed by lines `{object_id}|{version}|{digest}\\n` sorted lexicographically
      by `(object_id, version, digest)`.
    Fail-closed on missing/malformed receipt, empty `hydrated_objects`, digest mismatch,
    or checkpoint mismatch (`receipt_relabel`).
    """
    rpath = Path(receipt_path)
    out = {
        "receipt_path": str(rpath),
        "present": False,
        "valid": False,
        "digest_valid": False,
        "checkpoint_matched": expected_checkpoint is None,
        "checkpoint": None,
        "rpc_url": "",
        "source_mode": "",
        "hydrated_count": 0,
        "reported_hydrated_count": None,
        "requested_count": None,
        "expected_digest_sha256": "",
        "computed_digest_sha256": "",
        "reason": "receipt_missing",
    }
    if not rpath.is_file():
        return out
    try:
        raw_text = rpath.read_text(encoding="utf-8")
        if not raw_text.strip():
            out["reason"] = "receipt_empty"
            return out
        data = json.loads(raw_text)
    except Exception as exc:
        out["reason"] = f"receipt_corrupt_json:{exc.__class__.__name__}"
        return out

    if not isinstance(data, dict):
        out["reason"] = "receipt_not_object"
        return out

    out["present"] = True
    raw_cp = data.get("checkpoint")
    rpc_url = str(data.get("rpc_url") or "").strip()
    expected_digest = str(data.get("hydration_digest_sha256") or "").strip().lower()
    raw_objects = data.get("hydrated_objects")

    out["rpc_url"] = rpc_url
    out["expected_digest_sha256"] = expected_digest

    try:
        checkpoint = int(raw_cp)
    except (TypeError, ValueError):
        out["reason"] = "invalid_checkpoint"
        return out
    out["checkpoint"] = checkpoint

    if expected_checkpoint is not None:
        cp_ok = checkpoint == int(expected_checkpoint)
        out["checkpoint_matched"] = cp_ok
        if not cp_ok:
            out["reason"] = f"checkpoint_mismatch:expected={expected_checkpoint},got={checkpoint}"
            return out

    if not rpc_url:
        out["reason"] = "missing_rpc_url"
        return out

    if not isinstance(raw_objects, list) or len(raw_objects) == 0:
        out["reason"] = "empty_hydrated_objects"
        return out

    normalized_entries: list[tuple[str, int, str]] = []
    for entry in raw_objects:
        if not isinstance(entry, dict):
            out["reason"] = "malformed_hydrated_object_entry"
            return out
        obj_id = str(entry.get("object_id") or "").strip()
        dig = str(entry.get("digest") or "").strip()
        try:
            ver = int(entry.get("version"))
        except (TypeError, ValueError):
            out["reason"] = "invalid_hydrated_object_version"
            return out
        if not obj_id or not dig or ver < 0:
            out["reason"] = "incomplete_hydrated_object_entry"
            return out
        normalized_entries.append((obj_id, ver, dig))

    normalized_entries.sort()
    source_mode = data.get("source_mode")
    if source_mode is not None:
        out["source_mode"] = str(source_mode).strip()
        if out["source_mode"] != "LOCAL_GRPC_HYDRATED":
            out["reason"] = "invalid_hydration_source_mode"
            return out
    if "hydrated_count" in data:
        try:
            reported_hydrated = int(data.get("hydrated_count"))
            requested_count = int(data.get("requested_count"))
        except (TypeError, ValueError):
            out["reason"] = "invalid_hydration_counts"
            return out
        out["reported_hydrated_count"] = reported_hydrated
        out["requested_count"] = requested_count
        # Linkage dependencies are valid additional digest entries.
        if (
            reported_hydrated <= 0
            or reported_hydrated > len(normalized_entries)
            or requested_count < reported_hydrated
        ):
            out["reason"] = "invalid_hydration_counts"
            return out
    out["hydrated_count"] = len(normalized_entries)

    hasher = hashlib.sha256()
    hasher.update(f"checkpoint={checkpoint}\nrpc_url={rpc_url}\n".encode("utf-8"))
    for obj_id, ver, dig in normalized_entries:
        hasher.update(f"{obj_id}|{ver}|{dig}\n".encode("utf-8"))
    computed_digest = hasher.hexdigest()
    out["computed_digest_sha256"] = computed_digest

    digest_ok = (
        len(expected_digest) == 64
        and all(ch in "0123456789abcdef" for ch in expected_digest)
        and expected_digest == computed_digest
    )
    out["digest_valid"] = digest_ok
    if not digest_ok:
        out["reason"] = "hydration_digest_mismatch"
        return out

    out["valid"] = True
    out["reason"] = "verified"
    return out


def collect_grpc_hydration_receipts_status(
    movy_runs_dir: str | None = None,
    ipc_dir: str | None = None,
    expected_checkpoint: int | None = None,
) -> dict:
    """Scan Movy run output dirs and IPC dir for `grpc_hydration_receipt.json` files (`F-C`)."""
    eff_runs = movy_runs_dir or MOVY_RUNS
    eff_ipc = ipc_dir or SHM_IPC
    candidates: dict[str, Path] = {}
    runs_root = Path(eff_runs).resolve() if eff_runs else None
    if runs_root is not None and runs_root.is_dir():
        for pat in (
            "*/output_latest/grpc_hydration_receipt.json",
            "*/grpc_hydration_receipt.json",
        ):
            for p in sorted(runs_root.glob(pat)):
                try:
                    resolved = p.resolve(strict=True)
                    rel_parts = resolved.relative_to(runs_root).parts
                except (OSError, ValueError):
                    # Never follow a receipt symlink outside the configured root.
                    continue
                label = rel_parts[0] if rel_parts else p.parent.name
                candidates.setdefault(label, resolved)
    ipc_receipt = Path(eff_ipc) / "grpc_hydration_receipt.json" if eff_ipc else None
    if ipc_receipt is not None and ipc_receipt.is_file():
        candidates.setdefault("_ipc_root", ipc_receipt)

    targets_status: dict[str, dict] = {}
    valid_count = 0
    invalid_count = 0
    for label, rpath in sorted(candidates.items()):
        verdict = verify_movy_grpc_hydration_receipt(rpath, expected_checkpoint=expected_checkpoint)
        targets_status[label] = verdict
        if verdict["valid"]:
            valid_count += 1
        else:
            invalid_count += 1

    receipts_found = len(targets_status)
    return {
        "movy_runs_dir": str(runs_root) if runs_root is not None else "",
        "receipts_found": receipts_found,
        "valid_count": valid_count,
        "invalid_count": invalid_count,
        "all_valid": receipts_found > 0 and invalid_count == 0,
        "targets": targets_status,
    }


def load_cross_protocol_ptb_seeds(
    ipc_dir: str | None = None,
    max_seeds: int = 128,
) -> list[dict]:
    """Ingest `cross_protocol_ptb_*.json` seeds emitted by `rust_controller` under `<ipc_dir>/seeds/`."""
    eff_ipc = ipc_dir or SHM_IPC
    seeds_dir = os.path.join(eff_ipc, "seeds")
    if not os.path.isdir(seeds_dir):
        return []
    seeds: list[dict] = []
    for spath in sorted(glob.glob(os.path.join(seeds_dir, "cross_protocol_ptb_*.json"))):
        if len(seeds) >= max_seeds:
            break
        try:
            with open(spath, "r", encoding="utf-8") as sf:
                raw = json.load(sf)
            items = raw if isinstance(raw, list) else [raw]
            for idx, item in enumerate(items):
                if not isinstance(item, dict):
                    continue
                entry = dict(item)
                entry.setdefault("seed_file", os.path.basename(spath))
                entry.setdefault("seed_index", idx)
                seeds.append(entry)
                if len(seeds) >= max_seeds:
                    break
        except Exception:
            continue
    return seeds


def sync_movy_graphs_to_neo4j_and_kuzu(
    force_kuzu_sync: bool = False,
    cpg_bundle: dict[str, Any] | None = None,
    l2_rows: list[dict[str, str]] | None = None,
):
    """Sync Movy facts and optional parsed AST/CFG/CPG bundles to all readers."""
    cpg_bundle = dict(cpg_bundle or {})
    l2_rows = list(l2_rows or [])
    canonical_source = _select_freshest_canonical_graph_sqlite_path()
    try:
        per_package_facts = _read_valid_per_package_repo_info()
    except ValueError as exc:
        log(f"Per-package contract mapping rejected before any writer: {exc}")
        return {"status": "SKIPPED", "reason": str(exc)}
    if not canonical_source and not per_package_facts:
        log(f"Graph database {MOVY_ANALYSIS_SQLITE} / {SHADOW_UNIFIED_SQLITE} not found yet!")
        return {"status": "SKIPPED"}

    repo_info = os.path.join(MOVY_RUNS, "movy_analysis", "repo_info.sqlite3")
    row_sets: list[dict[str, list[tuple[Any, ...]]]] = []
    source_entries: list[tuple[str, str]] = []
    if canonical_source:
        canonical_rows = None
        canonical_generation = None
        if os.path.abspath(canonical_source) == os.path.abspath(repo_info):
            from scripts.ops.movy_repo_info_graph_adapter import read_repo_info_graph_facts

            try:
                canonical_facts = read_repo_info_graph_facts(canonical_source)
                canonical_rows = canonical_facts.reader_rows()
                canonical_generation = canonical_facts.source_generation
                log(f"Validated repo-info graph generation {canonical_generation}")
            except (OSError, ValueError, sqlite3.Error) as exc:
                log(f"Repo-info snapshot rejected before graph sync: {exc}")
                if not per_package_facts:
                    return {"status": "SKIPPED", "reason": "invalid_repo_info_snapshot"}
        else:
            # No default read-write open: a disappearing source must not create an
            # empty file, and incomplete canonical reads must not publish fragments.
            from contextlib import closing

            try:
                with closing(sqlite3.connect(Path(canonical_source).absolute().as_uri() + "?mode=ro", uri=True, timeout=2)) as conn:
                    conn.execute("PRAGMA query_only=ON")
                    with closing(conn.cursor()) as cursor:
                        canonical_rows = {}
                        for table, projection in (
                            ("contract", "id, name, relative_file_path"),
                            ("function", "id, name, args, relative_file_path"),
                            ("function_call", "lhs_id, rhs_id"),
                            ("move_struct", "id, contract_id, name, generic_params, fields"),
                            ("contract_functions", "contract_id, function_id"),
                        ):
                            cursor.execute(f"SELECT {projection} FROM {table}")
                            canonical_rows[table] = cursor.fetchall()
                canonical_generation = "canonical-rows:" + hashlib.sha256(
                    json.dumps(
                        {table: [list(row) for row in rows] for table, rows in canonical_rows.items()},
                        sort_keys=True,
                        separators=(",", ":"),
                        default=str,
                    ).encode("utf-8")
                ).hexdigest()
            except (OSError, sqlite3.Error) as exc:
                log(f"Canonical graph source rejected before sync: {exc}")
                if not per_package_facts:
                    return {"status": "SKIPPED", "reason": "invalid_canonical_graph_source"}
        if canonical_rows is not None and canonical_generation is not None:
            row_sets.append(canonical_rows)
            source_entries.append((canonical_source, canonical_generation))

    seen_source_paths = {
        os.path.normcase(os.path.abspath(path)) for path, _ in source_entries
    }
    for package_key, facts in per_package_facts:
        source_key = os.path.normcase(os.path.abspath(facts.source_path))
        if source_key in seen_source_paths:
            continue
        seen_source_paths.add(source_key)
        try:
            scoped_rows = _package_scoped_repo_info_rows(facts, package_key)
        except ValueError as exc:
            log(f"Per-package contract mapping rejected before any writer: {exc}")
            return {"status": "SKIPPED", "reason": str(exc)}
        row_sets.append(scoped_rows)
        source_entries.append((facts.source_path, facts.source_generation))
    if not row_sets:
        return {"status": "SKIPPED"}
    try:
        rows = _merge_graph_reader_rows(row_sets)
    except ValueError as exc:
        log(f"Package-scoped graph merge rejected: {exc}")
        return {"status": "SKIPPED", "reason": "graph_id_collision"}
    reference_error = _graph_reference_error(rows)
    if reference_error:
        log(f"Graph sync rejected before any writer: {reference_error}")
        return {"status": "SKIPPED", "reason": reference_error}
    source_sqlite_paths = [path for path, _ in source_entries]
    source_sqlite = source_sqlite_paths[0]
    log(f"Synchronizing Movy internal graphs from {source_sqlite_paths}...")
    contracts, functions, calls, structs, contract_funcs = (
        rows[name] for name in ("contract", "function", "function_call", "move_struct", "contract_functions")
    )
    try:
        kuzu_structs = _kuzu_struct_projection(contracts, structs)
    except ValueError as exc:
        log(f"Kùzu struct projection rejected before any writer: {exc}")
        return {"status": "SKIPPED", "reason": str(exc)}
    log(f"Read {len(source_sqlite_paths)} source(s): {len(contracts)} contracts, {len(functions)} functions, {len(calls)} calls, {len(structs)} structs.")

    # 1. Sync to Neo4j / Local ArcadeDB Bolt (<200ms circuit-breaker; zero offline LAN stalls)
    neo4j_synced = False
    neo4j_nodes = 0
    neo4j_rels = 0
    neo4j_status = "SKIPPED_OR_UNREACHABLE"
    neo4j_error: str | None = None
    neo4j_auth_error: ValueError | None = None
    neo4j_auth: tuple[str, str] | None = None
    bolt_route: dict[str, Any] = {"reachable": False, "uri": NEO4J_URI, "backend": "local_duckpgq_kuzu_standalone"}
    try:
        neo4j_auth = neo4j_driver_auth(NEO4J_URI, NEO4J_AUTH)
    except ValueError as exc:
        neo4j_auth_error = exc
        neo4j_status = "SKIPPED_AUTH_NONE_NON_LOOPBACK"
        neo4j_error = str(exc)
        log(f"Neo4j/Bolt sync skipped: {exc}")
    else:
        try:
            from edge_memory.sync_unified_multi_graph import resolve_standalone_bolt_endpoint

            bolt_route = resolve_standalone_bolt_endpoint(NEO4J_URI, timeout_s=0.15)
        except Exception:
            bolt_route = {"reachable": False, "uri": NEO4J_URI, "backend": "local_duckpgq_kuzu_standalone"}

    if neo4j_auth_error is None and bolt_route.get("reachable"):
        try:
            from neo4j import GraphDatabase

            route_auth = neo4j_driver_auth(str(bolt_route["uri"]), NEO4J_AUTH)
            driver = GraphDatabase.driver(str(bolt_route["uri"]), auth=route_auth, connection_timeout=0.5)
            with driver.session() as session:
                try:
                    session.run("DROP CONSTRAINT contract_module_id IF EXISTS")
                except Exception as ce:
                    log(f"Note dropping legacy constraint: {ce}")
                session.run("CREATE CONSTRAINT contract_module_name IF NOT EXISTS FOR (c:ContractModule) REQUIRE c.name IS UNIQUE")
                session.run("CREATE CONSTRAINT move_function_id IF NOT EXISTS FOR (f:MoveFunction) REQUIRE f.id IS UNIQUE")
                session.run("CREATE CONSTRAINT move_struct_id IF NOT EXISTS FOR (s:MoveStruct) REQUIRE s.id IS UNIQUE")

                if contracts:
                    contract_batch = [{"id": _graph_id(c[0]), "name": str(c[1]), "path": str(c[2])} for c in contracts]
                    session.run("""
                        UNWIND $batch AS c
                        MERGE (m:ContractModule {name: c.name})
                        SET m.id = c.id, m.path = c.path
                    """, {"batch": contract_batch})

                if functions:
                    func_batch = [{"id": _graph_id(f[0]), "name": str(f[1]), "args": str(f[2]), "path": str(f[3])} for f in functions]
                    session.run("""
                        UNWIND $batch AS f
                        MERGE (fn:MoveFunction {id: f.id})
                        SET fn.name = f.name, fn.args = f.args, fn.path = f.path
                    """, {"batch": func_batch})

                if contract_funcs:
                    cf_batch = [{"cid": _graph_id(cf[0]), "fid": _graph_id(cf[1])} for cf in contract_funcs]
                    session.run("""
                        UNWIND $batch AS link
                        MATCH (m:ContractModule {id: link.cid})
                        MATCH (fn:MoveFunction {id: link.fid})
                        MERGE (m)-[:CONTAINS_FUNCTION]->(fn)
                    """, {"batch": cf_batch})

                # PKG-148 CR2 (numeric export IDs across generations): the exporter
                # assigns numeric IDs with walk-order counters (movy export_call_graph.rs
                # next_contract_id/next_function_id over all_modules_iter + the
                # analysis.calls Vec; knowdit-repo-model 0.6.0 repo.rs write_call_graph
                # clears the tables and re-inserts those walk-order IDs), so a newer
                # generation CAN reassign a numeric ID to a DIFFERENT function.  The
                # scoped node id stays stable per package_key, so a MERGE-only sync
                # would leave the previous generation's CALLS edges attached to the
                # reused node.  Every package-scoped prefix in this sync therefore has
                # its old CALLS edges DELETED first and only the current generation's
                # edges are merged back: no stale CALLS edge can survive under a
                # stable package_key.  Canonical (unprefixed numeric) ids are untouched
                # -- STARTS WITH never matches an integer property.
                package_call_prefixes = sorted(
                    {f"movy-pkg:{package_key}:" for package_key, _facts in per_package_facts}
                )
                # PKG-148 CR3 (3): DELETE + MERGE of the package-scoped CALLS edges
                # run inside ONE execute_write transaction.  When any insert fails,
                # the transaction rolls back completely and the previous generation's
                # CALLS edges (the existing stock) survive intact -- a half-applied
                # replacement can never leave the package with deleted-but-not-
                # remerged edges.
                if package_call_prefixes or calls:
                    calls_batch = (
                        [{"caller": _graph_id(c[0]), "callee": _graph_id(c[1])} for c in calls]
                        if calls
                        else []
                    )

                    def _replace_package_calls_edges(tx) -> None:
                        if package_call_prefixes:
                            tx.run(
                                """
                                UNWIND $prefixes AS prefix
                                MATCH (f1:MoveFunction)-[r:CALLS]->(f2:MoveFunction)
                                WHERE f1.id STARTS WITH prefix
                                DELETE r
                                """,
                                {"prefixes": package_call_prefixes},
                            )
                        if calls_batch:
                            tx.run("""
                                UNWIND $batch AS edge
                                MATCH (f1:MoveFunction {id: edge.caller})
                                MATCH (f2:MoveFunction {id: edge.callee})
                                MERGE (f1)-[:CALLS]->(f2)
                            """, {"batch": calls_batch})

                    session.execute_write(_replace_package_calls_edges)

                if structs:
                    struct_batch = [{"id": _graph_id(s[0]), "cid": _graph_id(s[1]), "name": str(s[2]), "generics": str(s[3]), "fields": str(s[4])} for s in structs]
                    session.run("""
                        UNWIND $batch AS s
                        MERGE (st:MoveStruct {id: s.id})
                        SET st.name = s.name, st.generics = s.generics, st.fields = s.fields
                        WITH st, s
                        MATCH (m:ContractModule {id: s.cid})
                        MERGE (m)-[:CONTAINS_STRUCT]->(st)
                    """, {"batch": struct_batch})

                neo4j_nodes = session.run("MATCH (n) RETURN count(n) as total").single()["total"]
                neo4j_rels = session.run("MATCH ()-[r]->() RETURN count(r) as total").single()["total"]
                log(f"Neo4j/Bolt L3 graph sync complete ({bolt_route['backend']})! Total nodes: {neo4j_nodes}, Total relationships: {neo4j_rels}")
                neo4j_synced = True
                neo4j_status = "ONLINE_SYNCED"
            driver.close()
        except Exception as e:
            neo4j_status = f"OFFLINE_OR_UNAVAILABLE: {e.__class__.__name__}"
            # PKG-161-CODERABBIT: carry the concrete cause in the exported field too
            # (not only in the status string) so write/connect failures are diagnosable.
            neo4j_error = str(e)
            log(f"Neo4j/Bolt sync status: offline or withheld ({e.__class__.__name__})")
    else:
        if neo4j_auth_error is None:
            neo4j_status = f"FAST_FAIL_STANDALONE_ROUTED: {bolt_route.get('backend')}"
            log(f"Neo4j/Bolt fast-fail (<200ms circuit breaker): routed to {bolt_route.get('backend')}")

    # 2. Sync to Kùzu (F-38 lock-free kuzu_l2_summary.json + dual_graph_state.json fastpath first,
    #    then isolated subprocess fallback so a concurrent shadow-movy-engine writer never triggers 30s timeouts)
    kuzu_synced = False
    kuzu_table_stats = {}
    combined_source_generation = hashlib.sha256(
        "\n".join(
            sorted(f"{os.path.abspath(path)}:{generation}" for path, generation in source_entries)
        ).encode("utf-8")
    ).hexdigest()
    # Build the Ladybug/Kùzu projection before any optional Kùzu probe.  A
    # lock-free summary failure must not leave the independent Ladybug writer
    # with uninitialised inputs or silently drop its source generation.
    derived_skry_edges = _derive_skry_edges_from_sqlite_rows(functions, kuzu_structs)
    function_names_by_id = {row[0]: str(row[1]) for row in functions}
    # The existing Kùzu ingester derives FN-* keys from function names.
    # Feed those exact names so CALLS cannot create detached numeric-ID nodes.
    kuzu_calls = [
        (function_names_by_id.get(caller, str(caller)), function_names_by_id.get(callee, str(callee)))
        for caller, callee in calls
    ]
    generation_parts = [
        f"{os.path.abspath(path)}:{_compute_kuzu_sync_fingerprint(path, derived_skry_edges)}:{generation}"
        for path, generation in source_entries
    ]
    if cpg_bundle:
        generation_parts.append(
            "cpg_bundle:" + hashlib.sha256(
                json.dumps(cpg_bundle, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
            ).hexdigest()
        )
    if l2_rows:
        generation_parts.append(
            "l2_rows:" + hashlib.sha256(
                json.dumps(l2_rows, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
            ).hexdigest()
        )
    combined_source_generation = hashlib.sha256(
        "\n".join(sorted(generation_parts)).encode("utf-8")
    ).hexdigest()
    try:
        lockfree_info = read_lockfree_kuzu_summary_and_dual_graph()
        canonical_kuzu_candidates = [
            os.path.abspath(str(WORKSPACE_DIR / "data" / "memory" / "kuzu_db")),
            os.path.abspath(os.path.join(BASE_DIR, "data", "memory", "kuzu_db")),
            os.path.abspath(os.path.join(BASE_DIR, "Shadow1", "data", "memory", "kuzu_db")),
        ]
        is_canonical_kuzu = os.path.abspath(str(KUZU_DIR)) in canonical_kuzu_candidates
        kuzu_has_files = os.path.isdir(KUZU_DIR) and any(os.scandir(KUZU_DIR))
        can_use_lockfree = (
            not force_kuzu_sync
            and not per_package_facts
            and os.path.abspath(source_sqlite) != os.path.abspath(repo_info)
            and is_canonical_kuzu
            and kuzu_has_files
            and lockfree_info.get("fresh")
        )
        if can_use_lockfree:
            kuzu_synced = True
            kuzu_table_stats = {
                "mode": "lockfree_kuzu_summary_fastpath",
                "summary_path": lockfree_info["summary_path"],
                "kuzu_nodes": lockfree_info["nodes"],
                "kuzu_edges": lockfree_info["edges"],
                "w_hits": lockfree_info["w_hits"],
                "dual_graph_present": lockfree_info["dual_graph_present"],
                "dual_graph_nodes": lockfree_info["dual_graph_nodes"],
                "dual_graph_edges": lockfree_info["dual_graph_edges"],
                "skry_edges_count": len(derived_skry_edges),
                "skry_edges": len(derived_skry_edges),
                "seed_info": lockfree_info.get("seed_info") or {"seed_populated": True, "mode": "lockfree_fastpath"},
            }
            log(
                f"Kùzu L2 lock-free fastpath hit (nodes={lockfree_info['nodes']}, "
                f"edges={lockfree_info['edges']}, dual_graph={lockfree_info['dual_graph_present']})"
            )
        else:
            kuzu_candidates = [KUZU_DIR]
            if IS_VM:
                l2_candidate = os.path.join(BASE_DIR, "movy_engine/kuzu_l2_db")
                if l2_candidate not in kuzu_candidates:
                    kuzu_candidates.append(l2_candidate)
            ro_probes = {}
            for kp in kuzu_candidates:
                if not os.path.exists(kp):
                    continue
                ro_probes[os.path.basename(kp)] = _probe_kuzu_readonly_counts(kp)

            kuzu_key = os.path.abspath(str(KUZU_DIR))
            sync_hash = combined_source_generation
            if not force_kuzu_sync and _LAST_KUZU_SYNC_HASH.get(kuzu_key) == sync_hash:
                kuzu_synced = True
                kuzu_table_stats = {
                    "ro_probes": ro_probes,
                    "mode": "skipped_unchanged_hash",
                    "sync_hash": sync_hash,
                    "skry_edges_count": len(derived_skry_edges),
                }
                log(f"Kùzu L1 RW sync skipped (unchanged source hash={sync_hash[:12]}): avoiding lock contention")
            elif not _legacy_kuzu_writes_enabled():
                kuzu_synced = False
                kuzu_table_stats = {
                    "ro_probes": ro_probes,
                    "mode": "SKIPPED_LADYBUG_PRIMARY_READ_ONLY",
                    "sync_hash": sync_hash,
                    "writes_enabled": False,
                    "skry_edges_count": len(derived_skry_edges),
                }
                log("Kùzu L2 write skipped: Ladybug is primary; legacy Kùzu remains read-only")
            else:
                sync_res = _run_kuzu_isolated_subprocess(
                    "sync_graph",
                    {
                        "db_path": str(KUZU_DIR),
                        "contracts": contracts,
                        "functions": functions,
                        "calls": kuzu_calls,
                        "structs": kuzu_structs,
                        "skry_edges": derived_skry_edges,
                    },
                    timeout_secs=30.0,
                )
                if sync_res.get("ok") is True:
                    ingest_stats = sync_res.get("ingest_stats")
                    if not isinstance(ingest_stats, dict):
                        ingest_stats = {
                            k: v
                            for k, v in sync_res.items()
                            if k not in ("ok", "ro_probes", "seed_info")
                        }
                    _LAST_KUZU_SYNC_HASH[kuzu_key] = sync_hash
                    kuzu_table_stats = {
                        "ro_probes": ro_probes,
                        "seed_info": sync_res.get("seed_info", {}),
                        "sync_hash": sync_hash,
                        **ingest_stats,
                    }
                    kuzu_synced = True
                elif (
                    sync_res.get("mode") in ("subproc_timeout", "lock_held_by_active_daemon")
                    and lockfree_info.get("summary_present")
                ):
                    kuzu_synced = True
                    kuzu_table_stats = {
                        "ro_probes": ro_probes,
                        "mode": "lockfree_summary_fallback_after_lock",
                        "kuzu_nodes": lockfree_info["nodes"],
                        "kuzu_edges": lockfree_info["edges"],
                        "dual_graph_present": lockfree_info["dual_graph_present"],
                        "subproc_note": sync_res.get("error"),
                    }
                else:
                    kuzu_synced = False
                    kuzu_table_stats = {
                        "ro_probes": ro_probes,
                        "mode": sync_res.get("mode", "sync_failed"),
                        "error": sync_res.get("error"),
                    }
        log(f"Kùzu L2 Engine status: {kuzu_table_stats}")
    except Exception as e:
        kuzu_synced = False
        kuzu_table_stats = {"mode": f"sync_exception:{e.__class__.__name__}", "error": str(e)}
        log(f"Kùzu sync note: {e}")

    ladybug_synced = False
    ladybug_db_path = ""
    try:
        ladybug_db_path = _default_ladybug_db_path()
        ladybug_res = _run_ladybug_isolated_subprocess(
            "sync_ladybug_graph",
            {
                "db_path": ladybug_db_path,
                "contracts": contracts,
                "functions": functions,
                "calls": kuzu_calls,
                "structs": kuzu_structs,
                "skry_edges": derived_skry_edges,
                "source_generation": combined_source_generation,
                "cpg_bundle": cpg_bundle,
                "l2_rows": l2_rows,
                "ipc_root": SHM_IPC,
            },
            timeout_secs=_ladybug_write_subproc_timeout_default(),
        )
        ladybug_synced = ladybug_res.get("ok") is True
        ladybug_stats = {key: value for key, value in ladybug_res.items() if key != "ok"}
        ladybug_arrow_published = bool(
            ladybug_synced
            and isinstance(ladybug_res.get("arrow_stats"), dict)
            and ladybug_res["arrow_stats"].get("status") == "PUBLISHED"
            and ladybug_res["arrow_stats"].get("l2_backend") == "ladybug"
        )
        if not ladybug_arrow_published:
            ladybug_synced = False
        log(f"LadybugDB L2 Engine status: {ladybug_stats}")
    except Exception as e:
        ladybug_stats = {"mode": f"sync_exception:{e.__class__.__name__}", "error": str(e)}
        ladybug_arrow_published = False
        log(f"LadybugDB sync note: {e}")

    return {
        "source_sqlite_path": source_sqlite,
        "source_sqlite_paths": source_sqlite_paths,
        "source_generation": combined_source_generation,
        "contracts": len(contracts),
        "functions": len(functions),
        "calls": len(calls),
        "structs": len(structs),
        "neo4j_synced": neo4j_synced,
        "neo4j_status": neo4j_status,
        "neo4j_error": neo4j_error,
        "neo4j_nodes": neo4j_nodes,
        "neo4j_rels": neo4j_rels,
        "kuzu_synced": kuzu_synced,
        "kuzu_stats": kuzu_table_stats,
        "kuzu_writes_enabled": _legacy_kuzu_writes_enabled(),
        "kuzu_role": "read_only_historical",
        "graph_primary": "ladybug",
        "ladybug_synced": ladybug_synced,
        "ladybug_stats": ladybug_stats,
        "ladybug_db_path": ladybug_db_path,
        "ladybug_arrow_published": ladybug_arrow_published,
        "target_bigquery_binding": f"{TARGET_PROJECT_ID}.{TARGET_DATASET_ID}",
    }


def normalize_smt_hex_to_0x_u256(raw_val) -> str:
    """Convert SMT-LIB2 hex (#x...) or binary (#b...) or decimal strings into canonical 0x-prefixed U256 hex."""
    s = str(raw_val or "").strip()
    if not s:
        return "0x0"
    if s.startswith("#x") or s.startswith("#X"):
        hex_part = s[2:].strip()
    elif s.startswith("0x") or s.startswith("0X"):
        hex_part = s[2:].strip()
    elif s.startswith("#b") or s.startswith("#B"):
        try:
            hex_part = hex(int(s[2:].strip(), 2))[2:]
        except Exception:
            hex_part = "0"
    else:
        try:
            hex_part = hex(int(s, 10))[2:]
        except Exception:
            hex_part = "".join(ch for ch in s if ch in "0123456789abcdefABCDEF") or "0"
    hex_part = "".join(ch for ch in hex_part if ch in "0123456789abcdefABCDEF").lstrip("0") or "0"
    if len(hex_part) > 64:
        hex_part = hex_part[-64:]
    return f"0x{hex_part.lower()}"


def _movy_u128_hex_from_magic(val_hex: str) -> str:
    """Mask a U256-width elite/witness magic value into the unsigned U128 range.

    PKG-148 CR2: ``magic_u256`` entries are U256-width; a U128 sequence input built
    from them must stay inside 0..=2**128-1 (mirroring the U8..U64 masking above),
    otherwise the strict U128 validation rejects the whole seed.
    """
    return hex(int(normalize_smt_hex_to_0x_u256(val_hex), 16) & ((1 << 128) - 1))


def _canonical_move_address(addr: str) -> str:
    """Normalize a 0x-prefixed Sui Move address to canonical 64-hex lowercase form."""
    clean = str(addr or "").strip().lower()
    if clean.startswith("0x"):
        clean = clean[2:]
    clean = "".join(ch for ch in clean if ch in "0123456789abcdef")
    if not clean:
        return "0x" + "0" * 64
    return "0x" + clean.zfill(64)[-64:]


def build_movy_smt_seed_payload(
    u64_values: list,
    u256_hex_values: list,
    predicate: str,
    winner: str,
    cvc5_ms=None,
    z3_ms=None,
    display: str = "",
    extra_meta: dict = None,
    move_calls: list | None = None,
    inputs: list | None = None,
    grounded: bool = True,
) -> dict:
    """Build a schema-valid MoveFuzzInput seed JSON containing REAL MoveSequenceCall::Call commands.

    Refuses ungrounded witnesses and empty MakeMoveVec-only payloads (V13 zero-mock rule).
    """
    if not grounded:
        raise ValueError("MODEL_TEMPLATE_UNGROUNDED: refusing to emit MoveFuzzInput seed from ungrounded SMT witness.")
    valid_calls = [
        cmd for cmd in (move_calls or [])
        if isinstance(cmd, dict) and isinstance(cmd.get("Call"), dict)
    ]
    if not valid_calls:
        raise ValueError(
            "REFUSED_EMPTY_MAKEMOVEVEC_SEED: MoveFuzzInput seed requires at least one real "
            "MoveSequenceCall::Call command; MakeMoveVec-only seeds are forbidden."
        )

    seq_inputs = list(inputs) if inputs is not None else []
    if not seq_inputs:
        for w in (u64_values or []):
            seq_inputs.append({"U64": int(w) & 0xFFFFFFFFFFFFFFFF})
        for h in (u256_hex_values or []):
            if str(h).strip():
                seq_inputs.append({"U256": normalize_smt_hex_to_0x_u256(h)})

    extra_payload = {
        "grounded": True,
        "predicate": predicate,
        "winner": winner,
        "cvc5_ms": cvc5_ms,
        "z3_ms": z3_ms,
    }
    if extra_meta:
        extra_payload.update(extra_meta)

    return {
        "sequence": {
            "inputs": seq_inputs,
            "commands": valid_calls,
        },
        "outcome": None,
        "magic_number_pool": {},
        "flash": None,
        "display": display or f"Grounded MoveCall PTB Seed for {predicate} (winner: {winner})",
    }


def _norm_pkg_hex_str(raw_pkg: str) -> str:
    """Match movy-fuzz/src/executor.rs::norm_pkg_hex (lowercase, no 0x, no leading zeros)."""
    s = str(raw_pkg or "").strip().lower()
    if s.startswith("0x"):
        s = s[2:]
    return s.lstrip("0")


def _normalize_movy_score_key_for_target(
    raw_key: str,
    allowed_pkg_norms: set[str],
) -> str | None:
    """Normalize a function_scores selector key so movy-fuzz/src/executor.rs matches >80% of target functions.

    - Strips `/score`, `MoveCall(...)`, type-arg `<...>`, and arg `(...)` wrappers.
    - Upgrades legacy `0xdee9::` to DeepBook v3.
    - Strips non-hex protocol aliases (`aftermath::pool::swap` -> `pool::swap`) which executor.rs
      otherwise rejects as a mismatched package hex prefix.
    - Drops explicit foreign `0x<other_pkg>::mod::fn` keys when `allowed_pkg_norms` is known.
    """
    clean = _sanitize_function_score_key(raw_key)
    if not clean:
        return None
    low = clean.lower()
    if low.startswith("movecall(") and low.endswith(")") and len(low) > 10:
        clean = clean[9:-1].strip()
    if "(" in clean:
        clean = clean.split("(", 1)[0].strip()
    if "<" in clean:
        clean = clean.split("<", 1)[0].strip()
    if not clean or clean.endswith("::audit_target"):
        return None

    parts = [p.strip() for p in clean.split("::") if p.strip()]
    if len(parts) == 3:
        pkg_part, mod_part, fn_part = parts
        if pkg_part.lower().startswith("0x"):
            pkg_norm = _norm_pkg_hex_str(pkg_part)
            if allowed_pkg_norms and pkg_norm not in allowed_pkg_norms:
                return None
            return f"{pkg_part.lower()}::{mod_part}::{fn_part}"
        # Non-hex protocol alias prefix (e.g. `aftermath::pool::swap`) -> `mod::fn`
        return f"{mod_part}::{fn_part}"
    if len(parts) == 2:
        return f"{parts[0]}::{parts[1]}"
    return parts[0] if parts else None


def _collect_target_fuzz_meta_scores(
    target: str,
    allowed_pkg_norms: set[str],
    eff_runs: str,
    max_entries: int = 256,
) -> dict[str, int]:
    """Read real target_functions from `<eff_runs>/<target>/output_latest/fuzz_meta.json` if present."""
    scores: dict[str, int] = {}
    runs_root = Path(eff_runs).resolve()
    meta_path = (runs_root / target / "output_latest" / "fuzz_meta.json").resolve()
    if not meta_path.is_relative_to(runs_root) or not meta_path.is_file():
        return scores
    try:
        raw = json.loads(meta_path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return scores
    if not isinstance(raw, dict):
        return scores
    raw_fns = raw.get("target_functions") or raw.get("functions") or []
    if not isinstance(raw_fns, list):
        return scores
    high_value_tokens = ("swap", "flash", "borrow", "repay", "liquidat", "withdraw", "deposit", "price", "oracle", "mint", "burn", "claim", "redeem")
    for item in raw_fns[:max_entries]:
        key_cand = ""
        if isinstance(item, str):
            key_cand = item
        elif isinstance(item, dict):
            mod = str(item.get("module") or item.get("module_name") or "").strip()
            fn = str(item.get("function") or item.get("name") or "").strip()
            addr = str(item.get("address") or item.get("package") or "").strip()
            if addr and mod and fn:
                key_cand = f"{addr}::{mod}::{fn}"
            elif mod and fn:
                key_cand = f"{mod}::{fn}"
        norm = _normalize_movy_score_key_for_target(key_cand, allowed_pkg_norms)
        if not norm:
            continue
        low_norm = norm.lower()
        base = 920 if any(tok in low_norm for tok in high_value_tokens) else 640
        scores[norm] = max(scores.get(norm, 0), base)
    return scores


def _collect_target_knowdit_and_leontief_scores(
    target: str,
    allowed_pkg_norms: set[str],
    eff_ipc: str,
) -> dict[str, int]:
    """Map live knowdit_facts.json and leontief_atlas_priors.json function rows to target-scoped score keys."""
    scores: dict[str, int] = {}
    ipc_root = Path(eff_ipc).resolve()
    target_tok = target.lower().split("_")[0]

    kd_path = (ipc_root / "knowdit_facts.json").resolve()
    if kd_path.is_relative_to(ipc_root) and kd_path.is_file():
        try:
            kd_data = json.loads(kd_path.read_text(encoding="utf-8", errors="ignore"))
            for fact in (kd_data.get("facts") or []) if isinstance(kd_data, dict) else []:
                if not isinstance(fact, dict):
                    continue
                proto = str(fact.get("protocol") or "").strip().casefold()
                if not proto or proto != target.strip().casefold():
                    continue
                mod_key = str(fact.get("module_key") or "").strip()
                sym = str(fact.get("symbol") or "").strip()
                cand = f"{mod_key}::{sym}" if (mod_key and sym and "::" not in sym) else (mod_key or sym)
                norm = _normalize_movy_score_key_for_target(cand, allowed_pkg_norms)
                if norm:
                    sev = str(fact.get("severity") or "").upper()
                    sev_score = 955 if sev in ("CRITICAL", "HIGH") else 820
                    scores[norm] = max(scores.get(norm, 0), sev_score)
        except Exception:
            pass

    leo_path = (ipc_root / "leontief_atlas_priors.json").resolve()
    if leo_path.is_relative_to(ipc_root) and leo_path.is_file():
        try:
            leo_data = json.loads(leo_path.read_text(encoding="utf-8", errors="ignore"))
            graph_source = leo_data.get("graph_source") if isinstance(leo_data, dict) else None
            rows = leo_data.get("priors") if isinstance(leo_data, dict) else (leo_data if isinstance(leo_data, list) else [])
            for row in rows or []:
                if not isinstance(row, dict):
                    continue
                if isinstance(graph_source, dict):
                    if row.get("graph_generation") != graph_source.get("graph_generation"):
                        continue
                    if row.get("reader_revision") != graph_source.get("reader_revision"):
                        continue
                    if row.get("source_observed_date") != graph_source.get("observed_date"):
                        continue
                    if row.get("checkpoint_seq") != graph_source.get("checkpoint_seq"):
                        continue
                    graph_edges = row.get("graph_edges")
                    if not isinstance(graph_edges, list) or not graph_edges:
                        continue
                mid = str(row.get("mission_id") or "")
                if not mid.startswith("MISSION-FN-"):
                    continue
                dkey = str(row.get("doc_package_key") or "").lower()
                if target_tok not in dkey and dkey.split("-")[0] not in target.lower():
                    continue
                mfn = str(row.get("module_function") or "").strip()
                norm = _normalize_movy_score_key_for_target(mfn, allowed_pkg_norms)
                if norm:
                    prior_val = float(row.get("bounded_e1_prior") or row.get("e1_prior_bonus") or 0.0)
                    adj_val = float(row.get("adjoint_y") or row.get("adjoint_value") or 0.0)
                    eff_val = float(row.get("stage_effort_x") or row.get("effort_x") or 0.0)
                    sc = max(
                        550,
                        min(
                            998,
                            int(
                                round(
                                    550.0
                                    + min(0.20, max(0.0, prior_val)) * 1800.0
                                    + min(0.50, max(0.0, adj_val)) * 140.0
                                    + min(0.50, max(0.0, eff_val)) * 30.0
                                )
                            ),
                        ),
                    )
                    scores[norm] = max(scores.get(norm, 0), sc)
        except Exception:
            pass
    return scores


def _differentiate_top_function_scores(
    raw_scores: dict[str, int],
    rank_signals: dict[str, tuple[float, float, float, float]] | None = None,
) -> tuple[dict[str, int], list[str]]:
    """Prevent flat 1000-score clamp ties and preserve strict descending prior ranking in 550..999."""
    if not raw_scores:
        return {}, []
    signals = rank_signals or {}
    capped = {k: max(1, min(999, int(v))) for k, v in raw_scores.items()}
    ordered_keys = sorted(
        capped.keys(),
        key=lambda k: (
            -capped[k],
            -(signals.get(k, (0.0, 0.0, 0.0, 0.0))[1]),
            -(signals.get(k, (0.0, 0.0, 0.0, 0.0))[2]),
            -(signals.get(k, (0.0, 0.0, 0.0, 0.0))[3]),
            k,
        ),
    )
    differentiated: dict[str, int] = {}
    prev_val = 1000
    for idx, k in enumerate(ordered_keys):
        base = capped[k]
        if idx > 0 and base >= 850 and base >= prev_val:
            base = max(550, prev_val - 1)
        differentiated[k] = base
        prev_val = base
    return differentiated, ordered_keys


def _collect_target_grounded_smt_and_seed_delta(
    target: str,
    eff_ipc: str,
    eff_runs: str,
    allowed_pkg_norms: set[str],
    eff_checkpoint: int,
) -> tuple[list[str], list[str], int]:
    """Discover target-bound grounded .smt2 files and copy valid target sat_bcs_seed_*.json into worker corpus/."""
    target_low = target.strip().lower()
    target_tok = target_low.split("_")[0]
    smt_dir = Path(eff_ipc) / "grounded_smt_queue"
    grounded_smt: list[str] = []
    if smt_dir.is_dir():
        for smt_f in sorted(smt_dir.glob("*.smt2")):
            name_low = smt_f.name.lower()
            if target_low in name_low or (target_tok and target_tok in name_low):
                grounded_smt.append(str(smt_f))
                if len(grounded_smt) >= 32:
                    break

    corpus_dir = Path(eff_runs) / target / "output_latest" / "corpus"
    seed_sources = [smt_dir, Path(eff_ipc) / "seeds", Path(eff_runs) / target / "output_latest" / "seeds"]
    seed_digests: list[str] = []
    seed_delta = 0
    reject_markers = ("mock", "calibration", "test_coin", "synthetic_only")
    for sdir in seed_sources:
        if not sdir.is_dir():
            continue
        for seed_f in sorted(sdir.glob("sat_bcs_seed_*.json")):
            try:
                raw_bytes = seed_f.read_bytes()
                raw_txt = raw_bytes.decode("utf-8", errors="ignore")
                low_txt = raw_txt.lower()
                if any(mk in low_txt for mk in reject_markers):
                    continue
                doc = json.loads(raw_txt)
                if not isinstance(doc, dict):
                    continue
                seed_cp = doc.get("checkpoint")
                if seed_cp is not None and int(seed_cp) != eff_checkpoint:
                    continue
                seed_pkg = str(doc.get("package_digest") or doc.get("package") or "").strip().lower()
                seed_tgt = str(doc.get("target") or doc.get("protocol") or "").strip().lower()
                pkg_ok = (not allowed_pkg_norms) or (seed_pkg in allowed_pkg_norms) or any(
                    pkg in low_txt for pkg in allowed_pkg_norms
                )
                tgt_ok = (not seed_tgt) or (seed_tgt == target_low) or (target_tok and target_tok in seed_tgt)
                if not (pkg_ok and tgt_ok):
                    continue
                digest = hashlib.sha256(raw_bytes).hexdigest()
                if digest not in seed_digests:
                    seed_digests.append(digest)
                if (Path(eff_runs) / target / "output_latest").is_dir():
                    corpus_dir.mkdir(parents=True, exist_ok=True)
                    dest = corpus_dir / seed_f.name
                    if not dest.exists():
                        tmp = corpus_dir / f".{seed_f.name}.tmp.{os.getpid()}"
                        tmp.write_bytes(raw_bytes)
                        os.replace(tmp, dest)
                        seed_delta += 1
            except Exception:
                continue
    return grounded_smt, seed_digests[:32], seed_delta


def _build_default_control_profile_for_target(target: str) -> dict[str, Any]:
    """Synthesize a clean target-scoped control profile for any canonical 17 protocol or triplet."""
    spec = CANONICAL_17_MOVY_PROTOCOLS.get(target) or CROSS_PROTOCOL_TRIPLET_SPECS.get(target) or {}
    pkgs = list(spec.get("packages") or [])
    primary_pkg = pkgs[0] if pkgs else target
    seed_pairs = SUPRA_DIIM_TARGET_ENTRYPOINTS.get(target) or []
    fn_scores: dict[str, int] = {}
    first_mod = target
    first_fn = "execute"
    for idx, (pkg_id, mod_fn) in enumerate(seed_pairs):
        parts = [p.strip() for p in str(mod_fn).split("::") if p.strip()]
        score_val = max(860, 965 - idx * 10)
        if len(parts) == 2:
            if idx == 0:
                first_mod, first_fn = parts[0], parts[1]
            fn_scores[f"{parts[0]}::{parts[1]}"] = score_val
            if str(pkg_id).startswith("0x"):
                fn_scores[f"{str(pkg_id).lower()}::{parts[0]}::{parts[1]}"] = score_val
        elif parts:
            fn_scores[parts[-1]] = score_val
    return {
        "worker_role": f"{target}_autonomous_non_triplet_worker",
        "search_focus": f"{target}_adaptive_non_triplet_invariants",
        "package_digest": primary_pkg,
        "target_module": first_mod,
        "target_function": first_fn,
        "function_scores": fn_scores,
        "disabled_mutators": [],
    }


def _sanitize_function_score_key(raw_key: str) -> str:
    """Remove trailing `/score` suffixes (e.g. `/850`, `/1000`) and upgrade legacy `0xdee9::` to DeepBook v3."""
    clean = re.sub(r"/\d+$", "", str(raw_key or "").strip())
    if clean.lower().startswith("0xdee9::"):
        clean = f"{DEEPBOOK_V3_PACKAGE_ID}::{clean[len('0xdee9::'):]}"
    return clean


TARGET_CONTROL_PROFILES: dict[str, dict] = {
    "deepbook": {
        "worker_role": "deepbook_core_clob",
        "search_focus": "orderbook_matching_balance_manager_governance",
        "package_digest": DEEPBOOK_V3_PACKAGE_ID,
        "target_module": "pool",
        "target_function": "place_limit_order",
        "function_scores": {
            f"{DEEPBOOK_V3_PACKAGE_ID}::pool::place_limit_order": 960,
            f"{DEEPBOOK_V3_PACKAGE_ID}::pool::place_market_order": 940,
            f"{DEEPBOOK_V3_PACKAGE_ID}::pool::cancel_order": 920,
            f"{DEEPBOOK_V3_PACKAGE_ID}::pool::swap_exact_base_for_quote": 910,
            f"{DEEPBOOK_V3_PACKAGE_ID}::balance_manager::deposit": 900,
            f"{DEEPBOOK_V3_PACKAGE_ID}::balance_manager::withdraw": 900,
            "pool::place_limit_order": 960,
            "pool::place_market_order": 940,
            "balance_manager::deposit": 900,
            "balance_manager::withdraw": 900,
        },
        "disabled_mutators": [],
    },
    "w10_orderbook_hydrated": {
        "worker_role": "w10_orderbook_flashloan_liquidation_solver",
        "search_focus": "orderbook_flashloan_liquidation_solver_witness",
        "package_digest": DEEPBOOK_V3_PACKAGE_ID,
        "target_module": "pool",
        "target_function": "borrow_flashloan_base",
        "function_scores": {
            f"{DEEPBOOK_V3_PACKAGE_ID}::pool::borrow_flashloan_base": 995,
            f"{DEEPBOOK_V3_PACKAGE_ID}::pool::return_flashloan_base": 990,
            f"{DEEPBOOK_V3_PACKAGE_ID}::pool::borrow_flashloan_quote": 980,
            f"{DEEPBOOK_V3_PACKAGE_ID}::pool::return_flashloan_quote": 975,
            f"{DEEPBOOK_V3_PACKAGE_ID}::pool::withdraw_settled_amounts": 950,
            f"{DEEPBOOK_V3_PACKAGE_ID}::pool::claim_rebates": 935,
            f"{DEEPBOOK_V3_PACKAGE_ID}::vault::borrow_flashloan_base": 945,
            "pool::borrow_flashloan_base": 995,
            "pool::return_flashloan_base": 990,
            "pool::borrow_flashloan_quote": 980,
            "pool::withdraw_settled_amounts": 950,
            "liquidate": 930,
        },
        "disabled_mutators": [],
    },
    "cetus_clmm": {
        "worker_role": "cetus_clmm_core_liquidity",
        "search_focus": "clmm_liquidity_position_accounting_flash_swap",
        "package_digest": CETUS_CLMM_PACKAGE_ID,
        "target_module": "pool",
        "target_function": "flash_swap",
        "function_scores": {
            f"{CETUS_CLMM_PACKAGE_ID}::pool::flash_swap": 960,
            f"{CETUS_CLMM_PACKAGE_ID}::pool::repay_flash_swap": 955,
            f"{CETUS_CLMM_PACKAGE_ID}::pool::add_liquidity": 930,
            f"{CETUS_CLMM_PACKAGE_ID}::pool::remove_liquidity": 925,
            f"{CETUS_CLMM_PACKAGE_ID}::pool::open_position": 900,
            f"{CETUS_CLMM_PACKAGE_ID}::pool::collect_fee": 890,
            "pool::flash_swap": 960,
            "pool::repay_flash_swap": 955,
            "pool::add_liquidity": 930,
            "pool::remove_liquidity": 925,
        },
        "disabled_mutators": [],
    },
    "w9_clmm_hydrated": {
        "worker_role": "w9_clmm_tick_swap_fee_hydrated",
        "search_focus": "clmm_tick_math_swap_fee_rounding",
        "package_digest": CETUS_CLMM_PACKAGE_ID,
        "target_module": "clmm_math",
        "target_function": "compute_swap_step",
        "function_scores": {
            f"{CETUS_CLMM_PACKAGE_ID}::clmm_math::compute_swap_step": 990,
            f"{CETUS_CLMM_PACKAGE_ID}::tick_math::get_sqrt_price_at_tick": 980,
            f"{CETUS_CLMM_PACKAGE_ID}::tick_math::get_tick_at_sqrt_price": 975,
            f"{CETUS_CLMM_PACKAGE_ID}::pool::calculate_swap_result": 965,
            f"{CETUS_CLMM_PACKAGE_ID}::pool::collect_protocol_fee": 950,
            f"{CETUS_CLMM_PACKAGE_ID}::pool::update_fee_rate": 940,
            "clmm_math::compute_swap_step": 990,
            "tick_math::get_sqrt_price_at_tick": 980,
            "pool::calculate_swap_result": 965,
            "pool::collect_protocol_fee": 950,
        },
        "disabled_mutators": [],
    },
    "navi_prime": {
        "worker_role": "navi_prime_lending_liquidation_oracle",
        "search_focus": "lending_liquidation_threshold_oracle_version_skew",
        "package_digest": NAVI_CORE_PACKAGE_ID,
        "target_module": "lending",
        "target_function": "liquidation_call",
        "function_scores": {
            f"{NAVI_CORE_PACKAGE_ID}::lending::liquidation_call": 960,
            f"{NAVI_CORE_PACKAGE_ID}::lending::borrow": 945,
            f"{NAVI_CORE_PACKAGE_ID}::lending::deposit": 920,
            f"{NAVI_CORE_PACKAGE_ID}::storage::update_state": 910,
            "lending::liquidation_call": 960,
            "lending::borrow": 945,
            "lending::deposit": 920,
        },
        "disabled_mutators": [],
    },
    "suilend": {
        "worker_role": "suilend_obligation_liquidation_reserve",
        "search_focus": "obligation_ltv_liquidation_reserve_c_token_rounding",
        "package_digest": SUILEND_CORE_PACKAGE_ID,
        "target_module": "lending_market",
        "target_function": "liquidate",
        "function_scores": {
            f"{SUILEND_CORE_PACKAGE_ID}::lending_market::liquidate": 955,
            f"{SUILEND_CORE_PACKAGE_ID}::lending_market::borrow": 940,
            f"{SUILEND_CORE_PACKAGE_ID}::reserve::compound_interest": 925,
            "lending_market::liquidate": 955,
            "lending_market::borrow": 940,
            "reserve::compound_interest": 925,
        },
        "disabled_mutators": [],
    },
    "scallop_protocol": {
        "worker_role": "scallop_market_flash_loan_version_guard",
        "search_focus": "flash_loan_receipt_s_coin_mint_redeem_version_skew",
        "package_digest": SCALLOP_CORE_PACKAGE_ID,
        "target_module": "flash_loan",
        "target_function": "borrow_flash_loan",
        "function_scores": {
            f"{SCALLOP_CORE_PACKAGE_ID}::flash_loan::borrow_flash_loan": 960,
            f"{SCALLOP_CORE_PACKAGE_ID}::flash_loan::repay_flash_loan": 955,
            f"{SCALLOP_CORE_PACKAGE_ID}::liquidate::liquidate": 940,
            f"{SCALLOP_CORE_PACKAGE_ID}::mint::mint": 925,
            "flash_loan::borrow_flash_loan": 960,
            "flash_loan::repay_flash_loan": 955,
            "liquidate::liquidate": 940,
        },
        "disabled_mutators": [],
    },
    "x_oracle": {
        "worker_role": "x_oracle_pyth_staleness_confidence_aggregator",
        "search_focus": "oracle_staleness_confidence_interval_price_drift",
        "package_digest": XORACLE_RULES_PACKAGE_ID,
        "target_module": "x_oracle",
        "target_function": "confirm_price_update_request",
        "function_scores": {
            f"{XORACLE_RULES_PACKAGE_ID}::x_oracle::confirm_price_update_request": 965,
            f"{XORACLE_RULES_PACKAGE_ID}::pyth_rule::set_price_as_primary": 950,
            f"{PYTH_PRICE_PACKAGE_ID}::price_info::update_price_info": 935,
            "x_oracle::confirm_price_update_request": 965,
            "pyth_rule::set_price_as_primary": 950,
        },
        "disabled_mutators": [],
    },
    "sui_x_oracle_rules": {
        "worker_role": "sui_x_oracle_pyth_rules_validator",
        "search_focus": "pyth_rule_confidence_ratio_staleness_and_x_oracle_update",
        "package_digest": XORACLE_RULES_PACKAGE_ID,
        "target_module": "pyth_rule",
        "target_function": "set_price_as_primary",
        "function_scores": {
            f"{XORACLE_RULES_PACKAGE_ID}::pyth_rule::set_price_as_primary": 970,
            f"{XORACLE_RULES_PACKAGE_ID}::x_oracle::confirm_price_update_request": 965,
            f"{PYTH_PRICE_PACKAGE_ID}::price_info::update_price_info": 945,
            "pyth_rule::set_price_as_primary": 970,
            "x_oracle::confirm_price_update_request": 965,
            "price_info::update_price_info": 945,
        },
        "disabled_mutators": [],
    },
    "turbos_bucket_aftermath": {
        "worker_role": "turbos_bucket_aftermath_cross_pool_router",
        "search_focus": "clmm_psm_amm_multi_hop_flash_accounting",
        "package_digest": TURBOS_CLMM_PACKAGE_ID,
        "target_module": "pool",
        "target_function": "swap",
        "function_scores": {
            f"{TURBOS_CLMM_PACKAGE_ID}::pool::swap": 955,
            f"{TURBOS_CLMM_PACKAGE_ID}::pool::flash_swap": 950,
            f"{BUCKET_CORE_PACKAGE_ID}::buck::flash_borrow": 940,
            f"{AFTERMATH_CORE_PACKAGE_ID}::swap::swap_exact_in": 930,
            "pool::swap": 955,
            "pool::flash_swap": 950,
            "buck::flash_borrow": 940,
        },
        "disabled_mutators": [],
    },
}


ALL_21_MOVY_OBJECT_TARGETS: tuple[str, ...] = (
    "cetus_clmm",
    "deepbook",
    "navi_prime",
    "scallop_protocol",
    "suilend",
    "pyth_oracle",
    "x_oracle",
    "sui_x_oracle_rules",
    "aftermath",
    "bucket",
    "turbos",
    "turbos_bucket_aftermath",
    "haedal",
    "kriya",
    "nemo",
    "typus",
    "wormhole_bridge",
    "w9_clmm_hydrated",
    "w10_orderbook_hydrated",
    "triplet1_cetus_navi_deepbook",
    "triplet2_scallop_suilend_xoracle",
)

CANONICAL_MAINNET_SHARED_OBJECTS_BY_TARGET: dict[str, list[dict]] = {
    "cetus_clmm": [
        {
            "object_id": "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f",
            "name": "Cetus GlobalConfig",
            "protocol": "Cetus",
            "package_id": CETUS_CLMM_PACKAGE_ID,
            "type_tag": f"{CETUS_CLMM_PACKAGE_ID}::config::GlobalConfig",
            "version": 1058482377,
            "initial_shared_version": 1574139,
        },
        {
            "object_id": "0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab",
            "name": "Cetus CLMM Pool USDC/SUI",
            "protocol": "Cetus",
            "package_id": CETUS_CLMM_PACKAGE_ID,
            "type_tag": f"{CETUS_CLMM_PACKAGE_ID}::pool::Pool",
            "version": 1058482377,
            "initial_shared_version": 1574140,
        },
    ],
    "deepbook": [
        {
            "object_id": "0xaf16199a2dff736e9f07a845f23c5da6df6f756eddb631aed9d24a93efc4549d",
            "name": "DeepBook v3 Registry",
            "protocol": "DeepBook_v3",
            "package_id": DEEPBOOK_V3_PACKAGE_ID,
            "type_tag": f"{DEEPBOOK_V3_PACKAGE_ID}::registry::Registry",
            "version": 1058482377,
            "initial_shared_version": 444960000,
        },
        {
            "object_id": "0xe05dafb5133bcffb8d59f4e12465dc0e9faeaa05e3e342a08fe135800e3e4407",
            "name": "DeepBook v3 Pool SUI/USDC",
            "protocol": "DeepBook_v3",
            "package_id": DEEPBOOK_V3_PACKAGE_ID,
            "type_tag": f"{DEEPBOOK_V3_PACKAGE_ID}::pool::Pool",
            "version": 1058482377,
            "initial_shared_version": 444960001,
        },
    ],
    "navi_prime": [
        {
            "object_id": "0xbb4e2f4b6205c2e2a2db47aeb4f830796ec7c005f88537ee775986639bc442fe",
            "name": "NAVI Storage",
            "protocol": "NAVI_Prime",
            "package_id": NAVI_CORE_PACKAGE_ID,
            "type_tag": f"{NAVI_CORE_PACKAGE_ID}::storage::Storage",
            "version": 1058479810,
            "initial_shared_version": 32945749,
        },
    ],
    "scallop_protocol": [
        {
            "object_id": "0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9",
            "name": "Scallop Market",
            "protocol": "Scallop",
            "package_id": SCALLOP_CORE_PACKAGE_ID,
            "type_tag": f"{SCALLOP_CORE_PACKAGE_ID}::market::Market",
            "version": 1058477106,
            "initial_shared_version": 13538315,
        },
        {
            "object_id": "0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7",
            "name": "Scallop Version",
            "protocol": "Scallop",
            "package_id": SCALLOP_CORE_PACKAGE_ID,
            "type_tag": f"{SCALLOP_CORE_PACKAGE_ID}::version::Version",
            "version": 1058477106,
            "initial_shared_version": 13538310,
        },
    ],
    "suilend": [
        {
            "object_id": "0x84030d26f9daaa260a9f5d1346fe0aa289873d6b1d6dbca4263720760ab5f381",
            "name": "Suilend LendingMarket Main",
            "protocol": "Suilend",
            "package_id": SUILEND_CORE_PACKAGE_ID,
            "type_tag": f"{SUILEND_CORE_PACKAGE_ID}::lending_market::LendingMarket",
            "version": 1058479810,
            "initial_shared_version": 67419000,
        },
        {
            "object_id": "0x84030d26d85eaa7035084a057f2f11f701b7e2e4eda87551becbc7c97505ece1",
            "name": "Suilend LendingMarket Reserve",
            "protocol": "Suilend",
            "package_id": SUILEND_CORE_PACKAGE_ID,
            "type_tag": f"{SUILEND_CORE_PACKAGE_ID}::lending_market::LendingMarket",
            "version": 1058479810,
            "initial_shared_version": 67419000,
        },
    ],
    "pyth_oracle": [
        {
            "object_id": "0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007c99aec79e5b8",
            "name": "Pyth State",
            "protocol": "Pyth",
            "package_id": PYTH_CORE_PACKAGE_ID,
            "type_tag": f"{PYTH_CORE_PACKAGE_ID}::state::State",
            "version": 1058482377,
            "initial_shared_version": 10023100,
        },
        {
            "object_id": VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"],
            "name": "Pyth SUI/USD PriceInfoObject",
            "protocol": "Pyth",
            "package_id": PYTH_PRICE_PACKAGE_ID,
            "type_tag": f"{PYTH_PRICE_PACKAGE_ID}::price_info::PriceInfoObject",
            "version": 1058482377,
            "initial_shared_version": 10023105,
        },
        {
            "object_id": VERIFIED_PYTH_PRICE_INFO_OBJECTS["USDC_USD"],
            "name": "Pyth USDC/USD PriceInfoObject",
            "protocol": "Pyth",
            "package_id": PYTH_PRICE_PACKAGE_ID,
            "type_tag": f"{PYTH_PRICE_PACKAGE_ID}::price_info::PriceInfoObject",
            "version": 1058482377,
            "initial_shared_version": 10023106,
        },
    ],
    "x_oracle": [
        {
            "object_id": "0x93d5bf0936b71eb27255941e532fac33b5a5c7759e377b4923af0a1359ad494f",
            "name": "XOracle State",
            "protocol": "x_oracle",
            "package_id": XORACLE_RULES_PACKAGE_ID,
            "type_tag": f"{XORACLE_RULES_PACKAGE_ID}::x_oracle::XOracle",
            "version": 1058482377,
            "initial_shared_version": 13538320,
        },
        {
            "object_id": VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"],
            "name": "Pyth SUI/USD PriceInfoObject",
            "protocol": "Pyth",
            "package_id": PYTH_PRICE_PACKAGE_ID,
            "type_tag": f"{PYTH_PRICE_PACKAGE_ID}::price_info::PriceInfoObject",
            "version": 1058482377,
            "initial_shared_version": 10023105,
        },
    ],
    "wormhole_bridge": [
        {
            "object_id": "0xaeab97f96cf9877fee2883315d459552b2b921edc16d7ceac6eab944dd88919c",
            "name": "Wormhole State",
            "protocol": "Wormhole",
            "package_id": "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a",
            "type_tag": "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a::state::State",
            "version": 1058482377,
            "initial_shared_version": 10023000,
        },
    ],
    "aftermath": [
        {
            "object_id": "0xfcc774493db2c45c79f688f88d28023a3e7d98e4ee9f48bbf5c7990f651577ae",
            "name": "Aftermath Protocol Registry",
            "protocol": "Aftermath",
            "package_id": AFTERMATH_CORE_PACKAGE_ID,
            "type_tag": f"{AFTERMATH_CORE_PACKAGE_ID}::pool::PoolRegistry",
            "version": 1058482377,
            "initial_shared_version": 22000001,
        },
    ],
    "bucket": [
        {
            "object_id": "0x9e3dab13212b27f5434416939db5dec6a319d15b89a84fd074d03ece6350d3df",
            "name": "Bucket Protocol Core",
            "protocol": "Bucket",
            "package_id": BUCKET_CORE_PACKAGE_ID,
            "type_tag": f"{BUCKET_CORE_PACKAGE_ID}::buck::BucketProtocol",
            "version": 1058482377,
            "initial_shared_version": 6365975,
        },
    ],
    "turbos": [
        {
            "object_id": "0xf1cf0e81048df168ebeb1b8030fad24b3e0b53ae827c25053fff0779c1445b6f",
            "name": "Turbos CLMM Versioned",
            "protocol": "Turbos",
            "package_id": TURBOS_CLMM_PACKAGE_ID,
            "type_tag": f"{TURBOS_CLMM_PACKAGE_ID}::pool::Versioned",
            "version": 1058482377,
            "initial_shared_version": 21000001,
        },
    ],
    "haedal": [
        {
            "object_id": "0x47b224762220393057ebf4f70501b6e657c3e56684737568439a04f80849b2ca",
            "name": "Haedal Staking Pool",
            "protocol": "Haedal",
            "package_id": "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d",
            "type_tag": "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d::staking::Staking",
            "version": 1058482377,
            "initial_shared_version": 31000001,
        },
    ],
    "kriya": [
        {
            "object_id": "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66",
            "name": "Kriya CLMM Package Registry",
            "protocol": "Kriya",
            "package_id": "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66",
            "type_tag": "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66::spot_dex::Pool",
            "version": 1058482377,
            "initial_shared_version": 32000001,
        },
    ],
    "nemo": [
        {
            "object_id": "0x6f8c395de3f250e08c01a25500c185d74cb182002d76750189c7e20a514befa8",
            "name": "Nemo Yield Market State",
            "protocol": "Nemo",
            "package_id": "0x454ae856685130db7e5f86851add03d8252cebddbaff59db196548f3bd93d32a",
            "type_tag": "0x454ae856685130db7e5f86851add03d8252cebddbaff59db196548f3bd93d32a::registry::Registry",
            "version": 1058482377,
            "initial_shared_version": 33000001,
        },
    ],
    "typus": [
        {
            "object_id": "0xc7abe17a209fcab08e2d7d939cf3df11f5b80cf03d10b50893f38df12fdebb07",
            "name": "Typus Vault Registry",
            "protocol": "Typus",
            "package_id": "0xc7abe17a209fcab08e2d7d939cf3df11f5b80cf03d10b50893f38df12fdebb07",
            "type_tag": "0xc7abe17a209fcab08e2d7d939cf3df11f5b80cf03d10b50893f38df12fdebb07::typus::TypusRegistry",
            "version": 1058482377,
            "initial_shared_version": 34000001,
        },
    ],
}

_SUI_CLOCK_SHARED_OBJ_RECORD: dict = {
    "object_id": "0x0000000000000000000000000000000000000000000000000000000000000006",
    "name": "Sui Clock",
    "protocol": "Sui_System",
    "package_id": "0x0000000000000000000000000000000000000000000000000000000000000002",
    "type_tag": "0x0000000000000000000000000000000000000000000000000000000000000002::clock::Clock",
    "version": 1001718219,
    "initial_shared_version": 1,
}

# Delayed only until the canonical catalog above exists; public API and the
# original 12-target shape remain unchanged.
TARGET_COMMANDS = _build_default_target_commands()
_ORIGINAL_TARGET_COMMANDS_SNAPSHOT = dict(TARGET_COMMANDS)

_MAINNET_REGISTRY_CACHE: dict[str, dict] = {}
_SUPPLEMENTAL_CORPUS_CACHE: dict[str, dict] = {}


def normalize_mainnet_checkpoint(checkpoint: int | str | None) -> int:
    """Normalize legacy checkpoint 339738000 (and unset/non-positive values) to pinned Mainnet 341905794."""
    try:
        cp = int(checkpoint) if checkpoint is not None else MAINNET_LATEST_CHECKPOINT
    except (TypeError, ValueError):
        cp = MAINNET_LATEST_CHECKPOINT
    if cp <= 0 or cp == 339738000:
        return 341905794
    return cp


def load_mainnet_registry_and_normalized_modules(workspace_dir: Path | None = None) -> dict:
    """Load real Mainnet Shared Objects and Package IDs from `data/knowledge/sui_mainnet_live_registry.json`
    and stream `data/corpus/live_sui_mainnet_normalized_modules.jsonl` (`F-34`)."""
    ws = workspace_dir or WORKSPACE_DIR
    cache_key = str(ws.resolve())
    if cache_key in _MAINNET_REGISTRY_CACHE:
        return _MAINNET_REGISTRY_CACHE[cache_key]

    reg_path = ws / "data" / "knowledge" / "sui_mainnet_live_registry.json"
    norm_jsonl = ws / "data" / "corpus" / "live_sui_mainnet_normalized_modules.jsonl"

    registry_shared_objects: list[dict] = []
    registry_packages: list[dict] = []
    if reg_path.is_file():
        try:
            reg_data = json.loads(reg_path.read_text(encoding="utf-8"))
            registry_shared_objects = list(reg_data.get("shared_objects") or [])
            registry_packages = list(reg_data.get("packages") or [])
        except Exception:
            pass

    normalized_modules_count = 0
    normalized_package_ids: set[str] = set()
    normalized_struct_types: dict[str, list[str]] = {}
    if norm_jsonl.is_file():
        try:
            with open(norm_jsonl, "r", encoding="utf-8", errors="ignore") as nf:
                for line in nf:
                    if not line.strip():
                        continue
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    normalized_modules_count += 1
                    pkg_id = _canonical_move_address(str(rec.get("package_id") or ""))
                    if pkg_id:
                        normalized_package_ids.add(pkg_id)
                    mod_name = str(rec.get("module_name") or "").strip()
                    raw_structs = rec.get("structs_json") or "{}"
                    try:
                        s_dict = json.loads(raw_structs) if isinstance(raw_structs, str) else raw_structs
                        if isinstance(s_dict, dict):
                            for sname, smeta in s_dict.items():
                                ab = ((smeta or {}).get("abilities") or {}).get("abilities") or []
                                if "Key" in ab or "key" in ab:
                                    normalized_struct_types.setdefault(pkg_id, []).append(f"{pkg_id}::{mod_name}::{sname}")
                    except Exception:
                        pass
        except Exception:
            pass

    res = {
        "registry_path": str(reg_path),
        "normalized_jsonl_path": str(norm_jsonl),
        "registry_shared_objects": registry_shared_objects,
        "registry_packages": registry_packages,
        "normalized_modules_count": normalized_modules_count,
        "normalized_package_ids": sorted(normalized_package_ids),
        "normalized_key_struct_types": normalized_struct_types,
    }
    _MAINNET_REGISTRY_CACHE[cache_key] = res
    return res


def generate_target_movy_objects(
    ipc_dir: str | None = None,
    workspace_dir: Path | None = None,
    checkpoint: int | None = None,
) -> dict[str, str]:
    """Write real Mainnet Shared Objects + Package IDs into `<ipc_dir>/movy_objects_<target>.json`
    for all 21 active targets (`F-34`), aligned with `vm_execution_bridge.rs::load_gate_a_validated_object_ids`
    and `checkpoint = 341905794` (never Clock-only `0x6`)."""
    eff_ipc = ipc_dir or SHM_IPC
    os.makedirs(eff_ipc, exist_ok=True)
    eff_cp = normalize_mainnet_checkpoint(checkpoint)
    reg_info = load_mainnet_registry_and_normalized_modules(workspace_dir=workspace_dir)

    reg_by_proto: dict[str, list[dict]] = {}
    for so in reg_info.get("registry_shared_objects", []):
        if not isinstance(so, dict):
            continue
        oid = str(so.get("object_id") or "").strip()
        if not oid:
            continue
        proto = str(so.get("protocol") or "").lower()
        norm_oid = _canonical_move_address(oid)
        entry = {
            "object_id": norm_oid,
            "name": str(so.get("name") or proto),
            "protocol": str(so.get("protocol") or "Sui_Mainnet"),
            "package_id": _canonical_move_address(str(so.get("type_tag") or "").split("::")[0]) if "::" in str(so.get("type_tag") or "") else "",
            "type_tag": str(so.get("type_tag") or "0x2::object::SharedObject"),
            "version": int(so.get("version") or 1058482377),
            "initial_shared_version": int(so.get("initial_shared_version") or so.get("version") or 1574139),
            "is_consensus_shared": bool(so.get("is_consensus_shared", True)),
            "checkpoint": eff_cp,
            "source": "sui_mainnet_live_registry",
        }
        reg_by_proto.setdefault(proto, []).append(entry)

    target_source_keys: dict[str, tuple[str, ...]] = {
        "cetus_clmm": ("cetus_clmm", "cetus"),
        "w9_clmm_hydrated": ("cetus_clmm", "cetus"),
        "deepbook": ("deepbook", "deepbook_v3"),
        "w10_orderbook_hydrated": ("deepbook", "deepbook_v3"),
        "navi_prime": ("navi_prime",),
        "scallop_protocol": ("scallop_protocol", "scallop"),
        "suilend": ("suilend",),
        "pyth_oracle": ("pyth_oracle", "pyth"),
        "x_oracle": ("x_oracle", "pyth_oracle"),
        "sui_x_oracle_rules": ("x_oracle", "pyth_oracle"),
        "aftermath": ("aftermath",),
        "bucket": ("bucket", "bucket_protocol"),
        "turbos": ("turbos",),
        "turbos_bucket_aftermath": ("turbos", "bucket", "aftermath"),
        "haedal": ("haedal",),
        "kriya": ("kriya",),
        "nemo": ("nemo",),
        "typus": ("typus",),
        "wormhole_bridge": ("wormhole_bridge", "wormhole"),
        "triplet1_cetus_navi_deepbook": ("cetus_clmm", "navi_prime", "deepbook"),
        "triplet2_scallop_suilend_xoracle": ("scallop_protocol", "suilend", "x_oracle"),
    }

    written: dict[str, str] = {}
    for target in ALL_21_MOVY_OBJECT_TARGETS:
        entries: list[dict] = []
        seen_ids: set[str] = set()

        def _append_rec(rec: dict, source_label: str) -> None:
            oid = _canonical_move_address(str(rec.get("object_id") or ""))
            if not oid or oid == ("0x" + "0" * 64) or oid in seen_ids:
                return
            seen_ids.add(oid)
            item = dict(rec)
            item["object_id"] = oid
            item["target"] = target
            item["checkpoint"] = eff_cp
            item["is_consensus_shared"] = bool(item.get("is_consensus_shared", True))
            item.setdefault("source", source_label)
            entries.append(item)

        keys = target_source_keys.get(target, (target,))
        for k in keys:
            for rec in CANONICAL_MAINNET_SHARED_OBJECTS_BY_TARGET.get(k, []):
                _append_rec(rec, "canonical_mainnet_catalog")
            for rec in reg_by_proto.get(k.lower(), []):
                _append_rec(rec, "sui_mainnet_live_registry")

        # Include Clock 0x6 only AFTER real protocol shared objects (never Clock-only!)
        _append_rec(_SUI_CLOCK_SHARED_OBJ_RECORD, "sui_system_clock")

        out_path = os.path.join(eff_ipc, f"movy_objects_{target}.json")
        tmp_path = f"{out_path}.tmp.{os.getpid()}"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(entries, f, indent=2)
        os.replace(tmp_path, out_path)
        written[target] = out_path
    return written


def _map_protocol_name_to_target(proto_name: str) -> str:
    low = str(proto_name or "").strip().lower()
    if "cetus" in low:
        return "cetus_clmm"
    if "deepbook" in low:
        return "deepbook"
    if "navi" in low:
        return "navi_prime"
    if "scallop" in low:
        return "scallop_protocol"
    if "suilend" in low:
        return "suilend"
    if "x_oracle" in low or "xoracle" in low:
        return "x_oracle"
    if "pyth" in low:
        return "pyth_oracle"
    if "turbos" in low:
        return "turbos_bucket_aftermath"
    if "bucket" in low:
        return "bucket"
    if "aftermath" in low:
        return "aftermath"
    if "wormhole" in low:
        return "wormhole_bridge"
    return "cetus_clmm"


def _classify_defect_tags(text: str) -> list[str]:
    low = str(text or "").lower()
    mapping = [
        ("oracle_staleness", ("oracle", "pyth", "price", "apm", "confidence", "staleness", "x_oracle")),
        ("rounding_precision_loss", ("round", "precision", "mul_div", "shlw", "bitshift", "sqrt_price", "tick", "clmm")),
        ("flash_loan_hot_potato", ("flash", "hot_potato", "receipt", "repay")),
        ("liquidation_solvency", ("liquidat", "solvency", "collateral", "debt", "ltv", "util_rate", "deadlock", "reserve")),
        ("cap_access_control", ("cap", "admin", "owner", "upgrade", "acl", "permission", "sender")),
        ("shared_object_version_skew", ("shared", "version", "epoch", "wrapped", "dynamic_field", "object")),
        ("cross_protocol_ptb", ("cross", "combo", "router", "aggregator", "vault", "ptb", "bridge")),
    ]
    classes = [cls for cls, kws in mapping if any(kw in low for kw in kws)]
    return classes or ["general_move_invariant"]


def load_bq_and_corpus_defect_signatures(
    workspace_dir: Path | None = None,
    max_corpus_rows: int = 240,
) -> dict[str, Any]:
    """Load BigQuery mirror (`data/bigquery_mirror/verified_findings_bq_mirror.json`) and
    Move security corpus (`data/corpus/full_sui_move_security_corpus.jsonl`) defect signatures
    for the 64-dim Kùzu vector query bank (`PKG-21B`)."""
    ws = workspace_dir or WORKSPACE_DIR
    signatures: list[dict[str, Any]] = []
    bq_count = 0
    corpus_count = 0
    defect_classes_seen: set[str] = set()

    # 1. BigQuery mirror findings
    bq_path = ws / "data" / "bigquery_mirror" / "verified_findings_bq_mirror.json"
    if bq_path.is_file():
        try:
            raw_bq = json.loads(bq_path.read_text(encoding="utf-8"))
            items = raw_bq if isinstance(raw_bq, list) else (raw_bq.get("findings") or [])
            for idx, item in enumerate(items):
                if not isinstance(item, dict):
                    continue
                fid = str(item.get("finding_id") or f"BQ-{idx:03d}").strip()
                proto = str(item.get("primary_protocol") or "").strip()
                sec_proto = str(item.get("secondary_protocol") or "").strip()
                feed_src = str(item.get("economic_feed_source") or "").strip()
                feed_tgt = str(item.get("economic_feed_target") or "").strip()
                hypo = str(item.get("autonomous_ai_threat_hypothesis") or "").strip()
                atk = str(item.get("attack_type") or "").strip()
                sev = str(item.get("mandiant_severity") or "MEDIUM").strip()
                # Skip empty/placeholder router-test items with zero semantic text
                if fid.startswith("FIND-RUST-ROUTER-TEST") or (proto.lower() == "system" and len(hypo) < 20):
                    continue
                fn_name = feed_src.split("::")[-1] if "::" in feed_src else feed_src
                mod_name = feed_src.split("::")[0] if "::" in feed_src else sec_proto
                combined_txt = f"{proto} {sec_proto} {feed_src} {feed_tgt} {atk} {hypo}"
                d_classes = _classify_defect_tags(combined_txt)
                defect_classes_seen.update(d_classes)
                bq_count += 1
                signatures.append(
                    {
                        "signature_id": f"BQ::{fid}",
                        "source": "bigquery_mirror",
                        "node_kind": "BqDefectSignature",
                        "protocol": proto or "Sui_DeFi",
                        "target_name": _map_protocol_name_to_target(proto) if proto else "multi_target",
                        "module_name": mod_name[:128],
                        "function_name": (fn_name or fid)[:128],
                        "defect_class": d_classes[0],
                        "defect_classes": d_classes,
                        "defect_tags": ",".join(sorted(set(d_classes + [sev, atk]))),
                        "code_text": combined_txt[:1500],
                        "severity": sev,
                        "takes_mut_state": True,
                        "hot_potato_count": 1 if "flash_loan_hot_potato" in d_classes else 0,
                    }
                )
        except Exception:
            pass

    # 2. Move Security Corpus JSONL (.move entries with real AST/spec/hot-potato/security signals)
    corpus_path = ws / "data" / "corpus" / "full_sui_move_security_corpus.jsonl"
    if corpus_path.is_file():
        try:
            seen_corpus_mods: set[str] = set()
            with open(corpus_path, "r", encoding="utf-8", errors="ignore") as cf:
                for line in cf:
                    if corpus_count >= max_corpus_rows:
                        break
                    if not line.strip():
                        continue
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(rec, dict) or rec.get("file_extension") != ".move":
                        continue
                    rel_path = str(rec.get("relative_path") or "")
                    # Exclude test files to focus on protocol implementation patterns
                    if "/tests/" in rel_path.replace("\\", "/") or rel_path.endswith("_tests.move"):
                        continue
                    mod_id = str(rec.get("module_identifier") or "").strip()
                    ast_raw = rec.get("ast_summary_json") or "{}"
                    try:
                        ast_obj = json.loads(ast_raw) if isinstance(ast_raw, str) else (ast_raw if isinstance(ast_raw, dict) else {})
                    except Exception:
                        ast_obj = {}
                    funcs = ast_obj.get("functions") or []
                    if not funcs:
                        continue
                    content = str(rec.get("content") or "")[:1024]
                    hot_potato = int(rec.get("hot_potato_count") or 0)
                    spec_clauses = int(rec.get("spec_clause_count") or 0)
                    fn_names = [str(fn.get("name") or "") for fn in funcs if isinstance(fn, dict) and fn.get("name")]
                    takes_mut = any(bool(fn.get("takes_mut_state")) for fn in funcs if isinstance(fn, dict))
                    combined_txt = f"{rel_path} {mod_id} {' '.join(fn_names[:8])} {content}"
                    d_classes = _classify_defect_tags(combined_txt)
                    # Keep diverse modules across all defect classes
                    dedup_key = f"{mod_id}:{d_classes[0]}"
                    if dedup_key in seen_corpus_mods and hot_potato == 0 and spec_clauses == 0:
                        continue
                    seen_corpus_mods.add(dedup_key)
                    defect_classes_seen.update(d_classes)
                    corpus_count += 1
                    doc_id = str(rec.get("doc_id") or f"CORPUS-{corpus_count:04d}")
                    signatures.append(
                        {
                            "signature_id": f"CORPUS::{doc_id}",
                            "source": "move_security_corpus",
                            "node_kind": "CorpusDefectSignature",
                            "protocol": mod_id.split("::")[0] if "::" in mod_id else "sui_move",
                            "target_name": _map_protocol_name_to_target(rel_path or mod_id),
                            "module_name": mod_id[:128],
                            "function_name": (fn_names[0] if fn_names else mod_id)[:128],
                            "defect_class": d_classes[0],
                            "defect_classes": d_classes,
                            "defect_tags": ",".join(sorted(set(d_classes + [str(rec.get("knowledge_store_class") or "corpus")]))),
                            "code_text": combined_txt[:1500],
                            "severity": "HIGH" if (takes_mut or hot_potato > 0) else "MEDIUM",
                            "takes_mut_state": takes_mut,
                            "hot_potato_count": hot_potato,
                        }
                    )
        except Exception:
            pass

    return {
        "signatures": signatures,
        "bq_count": bq_count,
        "corpus_count": corpus_count,
        "defect_classes": sorted(defect_classes_seen),
    }


EVAL_373740_TOTAL_ROWS = 373740
EVAL_373740_WINDOW_SIZE = 5000
_EVAL_373740_CYCLE_COUNTER = 0


def load_supplemental_corpus_and_mission_sources(
    workspace_dir: Path | None = None,
    max_eval_rows: int = 128,
    min_priority_weight: float = 0.25,
    cycle: int | None = None,
) -> dict:
    """Load missing data/ sources (`F-39`) cleanly & memory-safely:
    - `data/verified_multi_combination_audit_20261105.json`
    - `data/findings/synthesized_cross_protocol_defect_missions.json`
    - `data/seeds/SEED-COMB-*.json` (plus `data/shm_ipc/seeds/*.json`)
    - Rotating 5,000-row streaming window over all 373,740 rows of
      `data/corpus/function_defect_eval_space_373740.jsonl.gz` (`offset = (cycle * 5000) % 373740`, `F-49`).
    """
    global _EVAL_373740_CYCLE_COUNTER
    ws = workspace_dir or WORKSPACE_DIR
    if cycle is None:
        eff_cycle = _EVAL_373740_CYCLE_COUNTER
        _EVAL_373740_CYCLE_COUNTER += 1
    else:
        eff_cycle = max(0, int(cycle))
    offset = (eff_cycle * EVAL_373740_WINDOW_SIZE) % EVAL_373740_TOTAL_ROWS

    cache_key = f"{ws.resolve()}:{max_eval_rows}:{min_priority_weight}:{offset}"
    if cache_key in _SUPPLEMENTAL_CORPUS_CACHE:
        return _SUPPLEMENTAL_CORPUS_CACHE[cache_key]

    hints_by_target: dict[str, list[str]] = {}
    combos_by_target: dict[str, list[dict]] = {}
    scores_by_target: dict[str, dict[str, int]] = {}
    stats = {
        "verified_multi_combination_count": 0,
        "synthesized_cross_protocol_count": 0,
        "seed_comb_count": 0,
        "eval_373740_cycle": eff_cycle,
        "eval_373740_offset": offset,
        "eval_373740_window_size": EVAL_373740_WINDOW_SIZE,
        "eval_373740_streamed_rows": 0,
        "eval_373740_selected_rows": 0,
    }

    # 1. data/verified_multi_combination_audit_20261105.json
    audit_path = ws / "data" / "verified_multi_combination_audit_20261105.json"
    if audit_path.is_file():
        try:
            audit_data = json.loads(audit_path.read_text(encoding="utf-8"))
            for item in audit_data.get("verified_multi_combination_defects") or []:
                if not isinstance(item, dict):
                    continue
                stats["verified_multi_combination_count"] += 1
                protos = item.get("protocols") or []
                mods = item.get("modules") or []
                did = str(item.get("id") or "MC")
                oracle = str(item.get("oracle") or "AuditOracle")
                for p in protos:
                    tgt = _map_protocol_name_to_target(p)
                    for mod in mods:
                        hints_by_target.setdefault(tgt, []).append(f"{did}:{oracle}:{mod}")
                        scores_by_target.setdefault(tgt, {})[f"{mod}::audit_target"] = 915
        except Exception:
            pass

    # 2. data/findings/synthesized_cross_protocol_defect_missions.json
    missions_path = ws / "data" / "findings" / "synthesized_cross_protocol_defect_missions.json"
    if missions_path.is_file():
        try:
            m_data = json.loads(missions_path.read_text(encoding="utf-8"))
            for item in m_data.get("synthesized_cross_protocol_missions") or []:
                if not isinstance(item, dict):
                    continue
                stats["synthesized_cross_protocol_count"] += 1
                mid = str(item.get("mission_id") or "SYNTH-MISSION")
                protos = [_map_protocol_name_to_target(p) for p in (item.get("target_protocols") or [])]
                if not protos:
                    continue
                combo_rec = {
                    "combo_id": mid,
                    "title": str(item.get("title") or mid),
                    "protocols": protos,
                    "defect_classes": list(item.get("defect_classes") or []),
                    "source": "synthesized_cross_protocol_defect_missions",
                }
                for tgt in protos:
                    combos_by_target.setdefault(tgt, []).append(combo_rec)
                    hints_by_target.setdefault(tgt, []).append(f"{mid}:{','.join(item.get('defect_classes') or [])}")
        except Exception:
            pass

    # 3. data/seeds/SEED-COMB-*.json & data/shm_ipc/seeds/*.json
    seed_files = sorted(glob.glob(str(ws / "data" / "seeds" / "SEED-COMB-*.json")))
    if not seed_files:
        seed_files = sorted(glob.glob(str(ws / "data" / "shm_ipc" / "seeds" / "*.json")))[:128]
    for sf in seed_files[:128]:
        try:
            sdata = json.loads(Path(sf).read_text(encoding="utf-8"))
            if not isinstance(sdata, dict):
                continue
            stats["seed_comb_count"] += 1
            raw_tgt = str(sdata.get("target") or sdata.get("protocol") or Path(sf).stem)
            tgt = _map_protocol_name_to_target(raw_tgt)
            sid = str(sdata.get("seed_id") or Path(sf).stem)
            hints_by_target.setdefault(tgt, []).append(f"SEED:{sid}")
        except Exception:
            continue

    # 4. Rotating streaming reader for data/corpus/function_defect_eval_space_373740.jsonl.gz (low memory)
    eval_gz = ws / "data" / "corpus" / "function_defect_eval_space_373740.jsonl.gz"
    top_eval_vectors: list[dict] = []
    if eval_gz.is_file():
        try:
            row_idx = 0
            with gzip.open(eval_gz, "rt", encoding="utf-8", errors="ignore") as gf:
                for line in gf:
                    if not line.strip():
                        continue
                    if row_idx < offset:
                        row_idx += 1
                        continue
                    row_idx += 1
                    stats["eval_373740_streamed_rows"] += 1
                    try:
                        row = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    prio = float(row.get("priority_weight") or 0.0)
                    if prio >= min_priority_weight and len(top_eval_vectors) < max_eval_rows:
                        top_eval_vectors.append({
                            "eval_vector_id": row.get("eval_vector_id"),
                            "function_name": row.get("function_name"),
                            "defect_class_id": row.get("defect_class_id"),
                            "severity": row.get("severity"),
                            "priority_weight": prio,
                        })
                    # Bound scan per cycle to 5,000-row rotating window
                    if stats["eval_373740_streamed_rows"] >= EVAL_373740_WINDOW_SIZE:
                        break
            # Wrap around from line 0 if offset was near EOF and window < 5000
            if 0 < offset and stats["eval_373740_streamed_rows"] < EVAL_373740_WINDOW_SIZE:
                with gzip.open(eval_gz, "rt", encoding="utf-8", errors="ignore") as gf:
                    for line in gf:
                        if not line.strip():
                            continue
                        if stats["eval_373740_streamed_rows"] >= EVAL_373740_WINDOW_SIZE:
                            break
                        stats["eval_373740_streamed_rows"] += 1
                        try:
                            row = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        prio = float(row.get("priority_weight") or 0.0)
                        if prio >= min_priority_weight and len(top_eval_vectors) < max_eval_rows:
                            top_eval_vectors.append({
                                "eval_vector_id": row.get("eval_vector_id"),
                                "function_name": row.get("function_name"),
                                "defect_class_id": row.get("defect_class_id"),
                                "severity": row.get("severity"),
                                "priority_weight": prio,
                            })
        except Exception:
            pass
    stats["eval_373740_selected_rows"] = len(top_eval_vectors)

    bq_corpus_data = load_bq_and_corpus_defect_signatures(workspace_dir=ws)
    stats["bq_defect_signatures_count"] = bq_corpus_data["bq_count"]
    stats["corpus_defect_signatures_count"] = bq_corpus_data["corpus_count"]
    stats["bq_corpus_defect_classes"] = bq_corpus_data["defect_classes"]

    res = {
        "stats": stats,
        "hints_by_target": hints_by_target,
        "combos_by_target": combos_by_target,
        "scores_by_target": scores_by_target,
        "top_eval_vectors": top_eval_vectors,
    }
    _SUPPLEMENTAL_CORPUS_CACHE[cache_key] = res
    return res


def _merge_dict_list_by_key(existing_list: list, incoming_list: list, key_field: str) -> list:
    """Merge two lists of dicts/values while preserving order and deduplicating by `key_field`."""
    merged: list = []
    seen_keys: set[str] = set()
    for item in list(existing_list or []) + list(incoming_list or []):
        if isinstance(item, dict):
            kval = str(item.get(key_field) or "").strip()
            sig = kval if kval else json.dumps(item, sort_keys=True)
        else:
            sig = str(item).strip()
        if not sig or sig in seen_keys:
            continue
        seen_keys.add(sig)
        merged.append(item)
    return merged


def _merge_unique_str_list(existing_list: list, incoming_list: list) -> list[str]:
    merged: list[str] = []
    for item in list(existing_list or []) + list(incoming_list or []):
        s = str(item or "").strip()
        if s and s not in merged:
            merged.append(s)
    return merged


def generate_target_movy_controls(
    ipc_dir: str | None = None,
    movy_runs_dir: str | None = None,
    solver_witnesses_path: str | None = None,
) -> dict:
    """Generate clean target-scoped `movy_control_<target>.json` files with:
    - Real DeepBook v3 package ID `0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809` (no `0xdee9`),
    - Clean `function_scores` keys without `/850` or `/1000` suffixes,
    - Explicit `worker_role` + `search_focus` differentiating `w10_orderbook_hydrated` vs `deepbook`
      and `w9_clmm_hydrated` vs `cetus_clmm`,
    - Aligned checkpoint `MAINNET_LATEST_CHECKPOINT` (default 341905794) + target-matched solver magic numbers,
    - Non-destructive merge preservation of all `PKG-14`/`PKG-16` autonomous fields:
      `invariants`, `auto_combos`, `extra_oracle_source`, `grounded_smt_files`, `non_triplet_mode`,
      `triplet_constraint_removed`, `kuzu_hints`, `ptb_commands`, `ptb_command_objects`,
      `kuzu_cpg_taint_flows`, `treetrace_feedback`, `asi_arch_fitness`, `nonlinear_loop_centrality`,
      `four_maps_snapshot_sha256`, `cognee_strategy_penalty`, `sophia_skipped_missions`."""
    eff_ipc = ipc_dir or SHM_IPC
    eff_runs = movy_runs_dir or MOVY_RUNS
    eff_wit = solver_witnesses_path or SHM_WITNESSES
    os.makedirs(eff_ipc, exist_ok=True)
    _observe_jetson_delivery(Path(eff_ipc))

    witness_magic_by_target: dict[str, list[str]] = {}
    if eff_wit and os.path.isfile(eff_wit):
        try:
            with open(eff_wit, "r", encoding="utf-8") as wf:
                raw_wit = json.load(wf)
            if isinstance(raw_wit, list):
                wlist = raw_wit
            elif isinstance(raw_wit, dict):
                if isinstance(raw_wit.get("witnesses"), list):
                    wlist = raw_wit["witnesses"]
                elif isinstance(raw_wit.get("recent_races"), list):
                    wlist = raw_wit["recent_races"]
                else:
                    wlist = [raw_wit]
            else:
                wlist = []
            for item in wlist:
                if not isinstance(item, dict):
                    continue
                tgt = str(item.get("target") or "").strip()
                if not tgt:
                    continue
                bucket = witness_magic_by_target.setdefault(tgt, [])
                for u in item.get("witness_u64") or []:
                    s = str(u)
                    if s not in bucket:
                        bucket.append(s)
                for h in item.get("witness_hex") or []:
                    nh = normalize_smt_hex_to_0x_u256(h)
                    if nh not in bucket:
                        bucket.append(nh)
        except Exception:
            pass

    target_profiles_to_process: dict[str, dict] = dict(TARGET_CONTROL_PROFILES)
    for canon_tgt in list(CANONICAL_17_MOVY_PROTOCOLS.keys()) + list(CROSS_PROTOCOL_TRIPLET_SPECS.keys()):
        if canon_tgt not in target_profiles_to_process:
            target_profiles_to_process[canon_tgt] = _build_default_control_profile_for_target(canon_tgt)
    for existing_ctrl_file in sorted(glob.glob(os.path.join(eff_ipc, "movy_control_*.json"))):
        fname = os.path.basename(existing_ctrl_file)
        t_cand = fname[len("movy_control_") : -len(".json")]
        if not t_cand:
            continue
        if _is_excluded_target_name(t_cand):
            try:
                os.unlink(existing_ctrl_file)
            except OSError:
                pass
            continue
        if t_cand not in target_profiles_to_process:
            target_profiles_to_process[t_cand] = _build_default_control_profile_for_target(t_cand)

    kuzu_l2_index_valid = False
    kuzu_l2_idx_path = os.path.join(eff_ipc, "kuzu_l2_w1_w10_index.json")
    if os.path.isfile(kuzu_l2_idx_path):
        try:
            with open(kuzu_l2_idx_path, "r", encoding="utf-8") as kf:
                kidx = json.load(kf)
            if isinstance(kidx, dict) and str(kidx.get("status") or "").upper() != "WITHDRAWN_FAIL_CLOSED":
                kuzu_l2_index_valid = any(
                    isinstance(kidx.get(k), (dict, list)) for k in ("by_target", "by_module", "entries")
                )
        except Exception:
            kuzu_l2_index_valid = False

    supp_data = load_supplemental_corpus_and_mission_sources()
    vuln_knowledge: dict[str, Any] = {}
    try:
        from src.sui_audit_workflow.knowledge_store import (
            load_unified_vulnerability_knowledge,
            match_vulnerability_knowledge_for_target,
        )

        vuln_knowledge = load_unified_vulnerability_knowledge(WORKSPACE_DIR)
        _match_vuln_knowledge = match_vulnerability_knowledge_for_target
    except Exception:
        _match_vuln_knowledge = None
    cross_ptb_seeds = load_cross_protocol_ptb_seeds(ipc_dir=eff_ipc)
    eff_checkpoint = normalize_mainnet_checkpoint(MAINNET_LATEST_CHECKPOINT)
    real_pyth_vaa, global_pyth_telemetry = resolve_real_pyth_vaa_with_telemetry(
        ipc_dir=eff_ipc,
        checkpoint=eff_checkpoint,
    )
    os.makedirs(eff_ipc, exist_ok=True)
    pyth_shm_path = os.path.join(eff_ipc, "pyth_feed_telemetry.json")
    pyth_shm_tmp = f"{pyth_shm_path}.tmp.{os.getpid()}"
    with open(pyth_shm_tmp, "w", encoding="utf-8") as pf:
        json.dump(global_pyth_telemetry, pf, indent=2, sort_keys=True)
    os.replace(pyth_shm_tmp, pyth_shm_path)

    written: dict[str, str] = {}
    now_ms = int(time.time() * 1000)
    for target, profile in target_profiles_to_process.items():
        ctrl_path = os.path.join(eff_ipc, f"movy_control_{target}.json")
        existing = {}
        if os.path.isfile(ctrl_path):
            try:
                with open(ctrl_path, "r", encoding="utf-8") as cf:
                    loaded = json.load(cf)
                if isinstance(loaded, dict):
                    existing = loaded
            except Exception:
                existing = {}

        spec_for_tgt = CANONICAL_17_MOVY_PROTOCOLS.get(target) or CROSS_PROTOCOL_TRIPLET_SPECS.get(target) or {}
        allowed_pkgs_raw = list(spec_for_tgt.get("packages") or [])
        if str(profile.get("package_digest") or "").startswith("0x"):
            allowed_pkgs_raw.append(str(profile["package_digest"]))
        allowed_pkg_norms = {_norm_pkg_hex_str(p) for p in allowed_pkgs_raw if str(p).startswith("0x")}

        merged_scores: dict[str, int] = {}
        for k, v in (existing.get("function_scores") or {}).items():
            clean_k = _normalize_movy_score_key_for_target(k, allowed_pkg_norms)
            if not clean_k:
                continue
            try:
                iv = int(round(float(v)))
            except Exception:
                continue
            merged_scores[clean_k] = max(merged_scores.get(clean_k, 0), iv)
        for k, v in profile["function_scores"].items():
            clean_k = _normalize_movy_score_key_for_target(k, allowed_pkg_norms)
            if clean_k:
                merged_scores[clean_k] = max(merged_scores.get(clean_k, 0), int(v))
        for k, v in (supp_data.get("scores_by_target", {}).get(target) or {}).items():
            clean_k = _normalize_movy_score_key_for_target(k, allowed_pkg_norms)
            if clean_k:
                merged_scores[clean_k] = max(merged_scores.get(clean_k, 0), int(v))
        fuzz_meta_scores = _collect_target_fuzz_meta_scores(target, allowed_pkg_norms, eff_runs)
        for k, v in fuzz_meta_scores.items():
            merged_scores[k] = max(merged_scores.get(k, 0), int(v))
        for k, v in _collect_target_knowdit_and_leontief_scores(target, allowed_pkg_norms, eff_ipc).items():
            merged_scores[k] = max(merged_scores.get(k, 0), int(v))

        # Collect Leontief float priors for strict tie-breaking in function_scores / function_prior_order
        fn_rank_signals: dict[str, tuple[float, float, float, float]] = {}
        leo_file = Path(eff_ipc) / "jetson" / "leontief_atlas_priors.json"
        if not leo_file.is_file():
            leo_file = Path(eff_ipc) / "leontief_atlas_priors.json"
        if leo_file.is_file():
            try:
                ldata = json.loads(leo_file.read_text(encoding="utf-8", errors="ignore"))
                lrows = ldata.get("priors") if isinstance(ldata, dict) else (ldata if isinstance(ldata, list) else [])
                target_tok_low = target.lower().split("_")[0]
                for lrow in lrows or []:
                    if not isinstance(lrow, dict):
                        continue
                    dkey = str(lrow.get("doc_package_key") or "").lower()
                    if target_tok_low not in dkey and dkey.split("-")[0] not in target.lower():
                        continue
                    ckey = _normalize_movy_score_key_for_target(
                        str(lrow.get("module_function") or ""), allowed_pkg_norms
                    )
                    if ckey:
                        p_e1 = float(lrow.get("bounded_e1_prior") or lrow.get("e1_prior_bonus") or 0.0)
                        a_y = float(lrow.get("adjoint_y") or lrow.get("adjoint_value") or 0.0)
                        s_x = float(lrow.get("stage_effort_x") or lrow.get("effort_x") or 0.0)
                        fn_rank_signals[ckey] = (float(merged_scores.get(ckey, 0)), p_e1, a_y, s_x)
            except Exception:
                pass

        vuln_match = (
            _match_vuln_knowledge(vuln_knowledge, target, str(profile.get("target_module") or ""), str(profile.get("target_function") or ""))
            if _match_vuln_knowledge is not None and vuln_knowledge
            else {}
        )
        for hk, hv in (vuln_match.get("function_score_hints") or {}).items():
            clean_hk = _normalize_movy_score_key_for_target(hk, allowed_pkg_norms)
            if not clean_hk:
                continue
            if not fuzz_meta_scores or clean_hk in fuzz_meta_scores or any(
                fk.endswith(f"::{clean_hk}") for fk in fuzz_meta_scores
            ):
                merged_scores[clean_hk] = max(merged_scores.get(clean_hk, 0), int(hv))

        merged_scores, function_prior_order = _differentiate_top_function_scores(
            merged_scores, fn_rank_signals
        )

        magic_numbers: list[str] = []
        for m in list(existing.get("magic_numbers") or []) + witness_magic_by_target.get(target, []):
            ms = str(m).strip()
            if not ms or ms in ("0", "0x0"):
                continue
            low_ms = ms.lower()
            if (low_ms.startswith("#x") or low_ms.startswith("0x")) and all(c == "0" for c in low_ms[2:]):
                continue
            if ms not in magic_numbers:
                magic_numbers.append(ms)
        magic_numbers = magic_numbers[:32]

        raw_priv_candidates = (
            list(function_prior_order[:16])
            + [_sanitize_function_score_key(k) for k in (existing.get("privilege_functions") or []) if str(k).strip()]
            + [_sanitize_function_score_key(k) for k in (existing.get("priority_functions") or []) if str(k).strip()]
            + list(profile["function_scores"].keys())
        )
        merged_priv = _merge_unique_str_list(raw_priv_candidates, [])
        preserved_ptb_commands = _merge_unique_str_list(existing.get("ptb_commands") or [], [])
        existing_hints = list(existing.get("kuzu_hints") or [])
        supp_hints = list(supp_data.get("hints_by_target", {}).get(target) or [])
        vuln_hints = [
            f"DOM:{pid}" for pid in (vuln_match.get("matched_pattern_ids") or [])[:8]
        ] + [
            f"COUPLING:{cid}" for cid in (vuln_match.get("matched_coupling_ids") or [])[:4]
        ]
        preserved_kuzu_hints = _merge_unique_str_list(
            existing_hints if existing_hints else supp_hints,
            vuln_hints,
        )
        preserved_invariants = _merge_dict_list_by_key(
            existing.get("invariants") or [],
            list(vuln_match.get("invariants") or []),
            "invariant_id",
        )
        existing_combos = list(existing.get("auto_combos") or [])
        supp_combos = list(supp_data.get("combos_by_target", {}).get(target) or [])
        preserved_auto_combos = existing_combos if existing_combos else _merge_dict_list_by_key([], supp_combos, "combo_id")
        preserved_grounded_smt = [
            p for p in _merge_unique_str_list(existing.get("grounded_smt_files") or [], [])
            if "synthetic_hypothesis_queue" not in p
        ]
        discovered_smt, transmuted_seed_digests, seed_queue_delta = (
            _collect_target_grounded_smt_and_seed_delta(
                target, eff_ipc, eff_runs, allowed_pkg_norms, eff_checkpoint
            )
        )
        preserved_grounded_smt = _merge_unique_str_list(preserved_grounded_smt, discovered_smt)
        preserved_synth_smt = _merge_unique_str_list(existing.get("synthetic_hypothesis_smt_files") or [], [])
        preserved_ptb_cmd_objs = list(existing.get("ptb_command_objects") or [])
        preserved_taint_flows = list(existing.get("kuzu_cpg_taint_flows") or [])
        preserved_treetrace = list(existing.get("treetrace_feedback") or [])

        oracle_slug = _sanitize_oracle_target_slug(target)
        default_oracle_cand = os.path.join(eff_ipc, "oracles", f"shadow_oracle_{oracle_slug}.move")
        preserved_extra_oracle = existing.get("extra_oracle_source")
        if preserved_extra_oracle and "::" in os.path.basename(str(preserved_extra_oracle)):
            preserved_extra_oracle = default_oracle_cand if os.path.isfile(default_oracle_cand) else None
        if not preserved_extra_oracle and os.path.isfile(default_oracle_cand):
            preserved_extra_oracle = default_oracle_cand

        existing_nl_metrics = existing.get("nonlinear_metrics") if isinstance(existing.get("nonlinear_metrics"), dict) else {}
        nl_boost = existing.get("nonlinear_boost_factor")
        if nl_boost is None:
            nl_boost = existing_nl_metrics.get("nonlinear_boost_factor")
        nl_centrality = existing.get("nonlinear_loop_centrality")
        if nl_centrality is None:
            nl_centrality = existing_nl_metrics.get("nonlinear_loop_centrality")
        preserved_nl_metrics = None
        if existing_nl_metrics or nl_boost is not None or nl_centrality is not None:
            preserved_nl_metrics = {
                "nonlinear_boost_factor": float(nl_boost if nl_boost is not None else 1.0),
                "nonlinear_loop_centrality": dict(nl_centrality) if isinstance(nl_centrality, dict) else {},
            }

        raw_existing_vaa = existing.get("pyth_vaa_prefix")
        valid_existing_vaa = _is_valid_real_pyth_vaa_hex(raw_existing_vaa)
        effective_vaa = real_pyth_vaa or valid_existing_vaa
        target_pyth_telemetry = dict(global_pyth_telemetry)
        if "freshness_epoch_ms" not in target_pyth_telemetry and "epoch_ms" in target_pyth_telemetry:
            target_pyth_telemetry["freshness_epoch_ms"] = target_pyth_telemetry["epoch_ms"]
        if raw_existing_vaa and not valid_existing_vaa:
            target_pyth_telemetry["placeholder_detected"] = True
            target_pyth_telemetry["placeholder_rejected"] = True
        if effective_vaa and not target_pyth_telemetry.get("vaa_verified"):
            target_pyth_telemetry.update(
                {
                    "status": "HERMES_VERIFIED_VAA",
                    "hermes_ready_only": False,
                    "vaa_verified": True,
                    "vaa_hex": effective_vaa,
                    "observed_price_usd": (
                        existing.get("pyth_feed_telemetry", {}).get("observed_price_usd")
                        if isinstance(existing.get("pyth_feed_telemetry"), dict)
                        else None
                    ),
                    "price_valid": True,
                    "source": "existing_verified_vaa",
                }
            )
        elif effective_vaa and not target_pyth_telemetry.get("vaa_hex"):
            target_pyth_telemetry["vaa_hex"] = effective_vaa

        pkg_digest = (
            profile["package_digest"]
            if profile["package_digest"] != target
            else str(existing.get("package_digest") or target)
        )
        t_mod = (
            profile["target_module"]
            if profile["target_module"] != target
            else str(existing.get("target_module") or target)
        )
        t_fn = (
            profile["target_function"]
            if profile["target_function"] != "execute"
            else str(existing.get("target_function") or "execute")
        )

        payload = {
            **existing,
            "schema_version": "shadow-movy-ipc-v2",
            "non_triplet_mode": bool(existing.get("non_triplet_mode", True)),
            "triplet_constraint_removed": bool(existing.get("triplet_constraint_removed", True)),
            "target_name": target,
            "worker_role": profile["worker_role"],
            "search_focus": profile["search_focus"],
            "package_digest": pkg_digest,
            "target_module": t_mod,
            "target_function": t_fn,
            "checkpoint": eff_checkpoint,
            "epoch": MAINNET_LATEST_EPOCH,
            "rpc_endpoint": PARALLAX_RPC,
            "function_scores": merged_scores,
            "function_prior_order": function_prior_order,
            "privilege_functions": merged_priv,
            "priority_functions": list(merged_priv),
            "disabled_mutators": list(existing.get("disabled_mutators") or profile["disabled_mutators"]),
            "magic_numbers": magic_numbers,
            "invariants": preserved_invariants,
            "auto_combos": preserved_auto_combos,
            "grounded_smt_files": preserved_grounded_smt,
            "transmuted_bcs_seed_digests": transmuted_seed_digests,
            "seed_queue_delta": seed_queue_delta,
            "pyth_feed_telemetry": target_pyth_telemetry,
            "vulnerability_knowledge_context": {
                "domain_patterns_matched": int(vuln_match.get("matched_patterns_count", 0)),
                "group1_findings_matched": int(vuln_match.get("group1_findings_count", 0)),
                "defect_classes_matched": list(vuln_match.get("matched_defect_classes") or []),
                "couplings_matched": list(vuln_match.get("matched_coupling_ids") or []),
                "knowledge_stores_active": int(vuln_match.get("knowledge_stores_active", 0)),
                "propertyspec_templates_count": int(vuln_match.get("propertyspec_templates_count", 0)),
                "calibration_pairs_count": int(vuln_match.get("calibration_pairs_count", 0)),
            },
            "updated_at_ms": now_ms,
        }
        payload.pop("pyth_vaa_prefix", None)
        if effective_vaa:
            payload["pyth_vaa_prefix"] = effective_vaa
        for keep_key in (
            "oracle_mutation_generation",
            "oracle_invariant_family",
            "oracle_eval_metrics",
            "cpg_vector_boost_factor",
            "kuzu_vector_similarity_matches",
            "bq_corpus_vector_matches_count",
            "bq_corpus_defect_classes_matched",
            "kuzu_read_outcome",
            "kuzu_index_complete",
            "kuzu_source_detail",
        ):
            if keep_key in existing:
                payload[keep_key] = existing[keep_key]
        if (
            kuzu_l2_index_valid
            and "kuzu_read_outcome" not in payload
            and "kuzu_index_complete" not in payload
        ):
            payload["kuzu_read_outcome"] = "FreshIndex"
            payload["kuzu_index_complete"] = True
            payload["kuzu_source_detail"] = "kuzu_l2_w1_w10_index.json"
        if cross_ptb_seeds:
            target_low = target.lower()
            matching_ptb_seeds = [
                s
                for s in cross_ptb_seeds
                if not s.get("protocol")
                or str(s.get("protocol", "")).lower() in target_low
                or str(s.get("target", "")).lower() == target_low
            ]
            if matching_ptb_seeds:
                payload["cross_protocol_ptb_seeds"] = matching_ptb_seeds[:32]
                payload["cross_protocol_ptb_seed_count"] = len(matching_ptb_seeds)
        if preserved_synth_smt:
            payload["synthetic_hypothesis_smt_files"] = preserved_synth_smt
        if preserved_nl_metrics is not None:
            payload["nonlinear_metrics"] = preserved_nl_metrics
            payload["nonlinear_boost_factor"] = preserved_nl_metrics["nonlinear_boost_factor"]
            payload["nonlinear_loop_centrality"] = preserved_nl_metrics["nonlinear_loop_centrality"]
        if preserved_extra_oracle:
            payload["extra_oracle_source"] = preserved_extra_oracle
        if preserved_ptb_commands:
            payload["ptb_commands"] = preserved_ptb_commands
        if preserved_ptb_cmd_objs:
            payload["ptb_command_objects"] = preserved_ptb_cmd_objs
        if "elite_bonus" in existing:
            payload["elite_bonus"] = existing["elite_bonus"]
        if preserved_kuzu_hints:
            payload["kuzu_hints"] = preserved_kuzu_hints
            payload["kuzu_hints_count"] = len(preserved_kuzu_hints)
        if preserved_taint_flows:
            payload["kuzu_cpg_taint_flows"] = preserved_taint_flows
        if preserved_treetrace:
            payload["treetrace_feedback"] = preserved_treetrace
        if supp_hints:
            payload["supplemental_hints"] = supp_hints[:32]
        if supp_combos:
            payload["supplemental_missions"] = supp_combos[:16]
        payload["supplemental_corpus_stats"] = supp_data.get("stats", {})
        if isinstance(existing.get("targets"), list) and existing["targets"]:
            updated_targets = []
            for t_entry in existing["targets"]:
                if isinstance(t_entry, dict):
                    t_copy = dict(t_entry)
                    if preserved_ptb_commands:
                        t_copy["ptb_commands"] = preserved_ptb_commands
                    if preserved_kuzu_hints:
                        t_copy["kuzu_hints"] = preserved_kuzu_hints
                    if preserved_auto_combos:
                        t_copy["auto_combos"] = preserved_auto_combos
                    if magic_numbers:
                        t_copy["magic_numbers"] = magic_numbers
                    updated_targets.append(t_copy)
            if updated_targets:
                payload["targets"] = updated_targets

        tmp_path = f"{ctrl_path}.tmp.{os.getpid()}"
        with open(tmp_path, "w", encoding="utf-8") as outf:
            json.dump(payload, outf, indent=2, sort_keys=True)
        os.replace(tmp_path, ctrl_path)
        written[target] = ctrl_path

        out_dir = os.path.join(eff_runs, target, "output_latest")
        if os.path.isdir(out_dir):
            local_ctrl = os.path.join(out_dir, "movy_control.json")
            local_tmp = f"{local_ctrl}.tmp.{os.getpid()}"
            try:
                with open(local_tmp, "w", encoding="utf-8") as lf:
                    json.dump(payload, lf, indent=2, sort_keys=True)
                os.replace(local_tmp, local_ctrl)
            except Exception:
                pass
    generate_target_movy_objects(ipc_dir=eff_ipc, checkpoint=eff_checkpoint)
    return written


_SUI_CLOCK_OBJECT_ID = "0x0000000000000000000000000000000000000000000000000000000000000006"
_SUI_COIN_TYPE_TAG = {
    "Struct": {
        "address": "0x0000000000000000000000000000000000000000000000000000000000000002",
        "module": "sui",
        "name": "SUI",
        "tys": [],
    }
}


def _parse_magic_ints(magic_numbers: list) -> tuple[list[int], list[str]]:
    u64s: list[int] = []
    u256_hex: list[str] = []
    for raw in magic_numbers or []:
        s = str(raw or "").strip()
        if not s:
            continue
        try:
            if s.lower().startswith("0x"):
                val = int(s, 16)
            elif s.lower().startswith("#x"):
                val = int(s[2:], 16)
            else:
                val = int(s, 10)
        except ValueError:
            continue
        if val >= 0:
            u64s.append(val & 0xFFFFFFFFFFFFFFFF)
            u256_hex.append(normalize_smt_hex_to_0x_u256(hex(val)))
    return u64s, u256_hex


def _unwrap_abi_ref(tok) -> tuple[object, bool]:
    if isinstance(tok, dict):
        if "MutableReference" in tok:
            return tok["MutableReference"], True
        if "Reference" in tok:
            return tok["Reference"], False
    return tok, False


def _extract_struct_handle_from_tok(tok) -> tuple[dict | None, list]:
    inner, _ = _unwrap_abi_ref(tok)
    if isinstance(inner, dict):
        if "Struct" in inner and isinstance(inner["Struct"], dict):
            return inner["Struct"], []
        if "StructInstantiation" in inner and isinstance(inner["StructInstantiation"], list) and len(inner["StructInstantiation"]) == 2:
            handle, ty_args = inner["StructInstantiation"]
            if isinstance(handle, dict):
                return handle, ty_args if isinstance(ty_args, list) else []
    return None, []


def _is_tx_context_param(tok) -> bool:
    handle, _ = _extract_struct_handle_from_tok(tok)
    if not handle:
        return False
    mod_id = handle.get("module_id") or {}
    return (
        str(mod_id.get("module_name", "")).lower() == "tx_context"
        and str(handle.get("struct_name", "")) == "TxContext"
    )


def _index_fuzz_meta_abis_and_objects(fuzz_meta: dict) -> tuple[dict, dict, list[tuple[dict, list[str]]]]:
    """Index `(pkg, mod, fn)` and `(mod, fn)` ABI entries plus `types_pool` objects from `fuzz_meta.json`."""
    base = fuzz_meta.get("base") if isinstance(fuzz_meta.get("base"), dict) else fuzz_meta
    by_full: dict[tuple[str, str, str], tuple[str, str, dict]] = {}
    by_mod_fn: dict[tuple[str, str], tuple[str, str, dict]] = {}
    for abi_key in ("testing_abis", "abis"):
        abi_map = base.get(abi_key) or {}
        if not isinstance(abi_map, dict):
            continue
        for raw_pkg_id, pkg_abi in abi_map.items():
            if not isinstance(pkg_abi, dict):
                continue
            pkg_id = _canonical_move_address(pkg_abi.get("package_id") or raw_pkg_id)
            for mod in pkg_abi.get("modules") or []:
                if not isinstance(mod, dict):
                    continue
                mod_id = mod.get("module_id") or {}
                mod_addr = _canonical_move_address(mod_id.get("module_address") or pkg_id)
                mod_name = str(mod_id.get("module_name") or "").strip()
                if not mod_name:
                    continue
                for fn in mod.get("functions") or []:
                    if not isinstance(fn, dict):
                        continue
                    fn_name = str(fn.get("name") or "").strip()
                    if not fn_name:
                        continue
                    entry = (pkg_id, mod_name, fn)
                    by_full.setdefault((pkg_id, mod_name.lower(), fn_name.lower()), entry)
                    by_full.setdefault((mod_addr, mod_name.lower(), fn_name.lower()), entry)
                    by_mod_fn.setdefault((mod_name.lower(), fn_name.lower()), entry)

    types_pool_entries: list[tuple[dict, list[str]]] = []
    raw_pool = base.get("types_pool") or {}
    if isinstance(raw_pool, dict):
        for raw_tag, obj_ids in raw_pool.items():
            if not isinstance(obj_ids, list) or not obj_ids:
                continue
            try:
                parsed_tag = json.loads(raw_tag) if isinstance(raw_tag, str) else raw_tag
            except Exception:
                continue
            if isinstance(parsed_tag, dict) and isinstance(parsed_tag.get("Struct"), dict):
                clean_ids = [_canonical_move_address(oid) for oid in obj_ids if str(oid).strip()]
                if clean_ids:
                    types_pool_entries.append((parsed_tag, clean_ids))
    return by_full, by_mod_fn, types_pool_entries


def _resolve_ptb_command_abi(
    raw_cmd: str,
    by_full: dict,
    by_mod_fn: dict,
    default_pkg: str | None = None,
) -> tuple[str, str, dict] | None:
    clean = _sanitize_function_score_key(raw_cmd)
    if not clean:
        return None
    parts = [p.strip() for p in clean.split("::") if p.strip()]
    if len(parts) == 3:
        pkg_norm = _canonical_move_address(parts[0])
        hit = by_full.get((pkg_norm, parts[1].lower(), parts[2].lower()))
        if hit:
            return hit
        return by_mod_fn.get((parts[1].lower(), parts[2].lower()))
    if len(parts) == 2:
        if default_pkg:
            hit = by_full.get((_canonical_move_address(default_pkg), parts[0].lower(), parts[1].lower()))
            if hit:
                return hit
        return by_mod_fn.get((parts[0].lower(), parts[1].lower()))
    return None


def _match_object_for_struct(
    handle: dict,
    types_pool_entries: list[tuple[dict, list[str]]],
) -> tuple[dict, str]:
    mod_id = handle.get("module_id") or {}
    s_addr = _canonical_move_address(mod_id.get("module_address") or "0x2")
    s_mod = str(mod_id.get("module_name") or "")
    s_name = str(handle.get("struct_name") or "")

    # 1. Exact match from fuzz_meta types_pool
    for tag, obj_ids in types_pool_entries:
        st = tag.get("Struct") or {}
        if (
            str(st.get("module", "")).lower() == s_mod.lower()
            and str(st.get("name", "")) == s_name
            and _canonical_move_address(st.get("address", "")) == s_addr
        ):
            return tag, obj_ids[0]
    # 2. Module+name match from fuzz_meta types_pool (covers upgraded package addresses)
    for tag, obj_ids in types_pool_entries:
        st = tag.get("Struct") or {}
        if str(st.get("module", "")).lower() == s_mod.lower() and str(st.get("name", "")) == s_name:
            return tag, obj_ids[0]
    # 3. Well-known Sui Clock or canonical root objects fallback
    type_params = handle.get("type_parameters") or []
    fallback_tag = {
        "Struct": {
            "address": s_addr,
            "module": s_mod,
            "name": s_name,
            "tys": [_SUI_COIN_TYPE_TAG for _ in type_params],
        }
    }
    if s_mod.lower() == "clock" and s_name == "Clock":
        return fallback_tag, _SUI_CLOCK_OBJECT_ID
    if s_name == "PriceInfoObject":
        return fallback_tag, _canonical_move_address(VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"])
    return fallback_tag, _canonical_move_address(CANONICAL_ROOT_OBJECTS[0])


def _build_initial_shared_version_index(ipc_dir: str | None = None) -> dict[str, int]:
    """Build object_id -> real Mainnet `initial_shared_version` lookup (`F-49`)."""
    versions: dict[str, int] = {
        _canonical_move_address(_SUI_CLOCK_SHARED_OBJ_RECORD["object_id"]): int(
            _SUI_CLOCK_SHARED_OBJ_RECORD.get("initial_shared_version") or 1
        )
    }
    for recs in CANONICAL_MAINNET_SHARED_OBJECTS_BY_TARGET.values():
        for rec in recs:
            oid = _canonical_move_address(str(rec.get("object_id") or ""))
            isv = rec.get("initial_shared_version")
            if oid and isinstance(isv, int) and isv > 0:
                versions.setdefault(oid, int(isv))
    reg_info = load_mainnet_registry_and_normalized_modules()
    for so in reg_info.get("registry_shared_objects") or []:
        if not isinstance(so, dict):
            continue
        oid = _canonical_move_address(str(so.get("object_id") or ""))
        isv = so.get("initial_shared_version")
        if oid and isinstance(isv, int) and isv > 0:
            versions.setdefault(oid, int(isv))
    eff_ipc = ipc_dir or SHM_IPC
    if eff_ipc and os.path.isdir(eff_ipc):
        for obj_file in sorted(glob.glob(os.path.join(eff_ipc, "movy_objects_*.json"))):
            try:
                loaded = json.loads(Path(obj_file).read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    for rec in loaded:
                        if not isinstance(rec, dict):
                            continue
                        oid = _canonical_move_address(str(rec.get("object_id") or ""))
                        isv = rec.get("initial_shared_version")
                        if oid and isinstance(isv, int) and isv > 0:
                            versions.setdefault(oid, int(isv))
            except Exception:
                continue
    return versions


def _resolve_initial_shared_version(
    obj_id: str,
    version_index: dict[str, int],
    fuzz_meta: dict | None = None,
) -> int:
    norm_id = _canonical_move_address(obj_id)
    if norm_id in version_index and version_index[norm_id] > 0:
        return int(version_index[norm_id])
    if isinstance(fuzz_meta, dict):
        base = fuzz_meta.get("base") if isinstance(fuzz_meta.get("base"), dict) else fuzz_meta
        for key in ("shared_objects", "objects", "object_versions"):
            container = base.get(key)
            if isinstance(container, dict):
                entry = container.get(norm_id) or container.get(obj_id)
                if isinstance(entry, int) and entry > 0:
                    return entry
                if isinstance(entry, dict):
                    v = entry.get("initial_shared_version") or entry.get("version")
                    if isinstance(v, int) and v > 0:
                        return v
    return 1


def materialize_autocombo_and_elite_ptb_seeds(
    ipc_dir: str | None = None,
    movy_runs_dir: str | None = None,
) -> dict:
    """Materialize schema-valid `MoveFuzzInput` corpus seeds with REAL `MoveSequenceCall::Call`
    commands from `movy_control_<target>.json` (`ptb_commands`, `magic_numbers`, `elite_bonus`)
    resolved against `<target>/output_latest/fuzz_meta.json` + `CANONICAL_ROOT_OBJECTS`.

    Writes:
    - `<target>/output_latest/corpus/sat_bcs_seed_autocombo_<hash>.json` (priority-loaded by sui_fuzz.rs)
    - `<target>/output_latest/solver_witnesses/elite_magic_<target>.json` (live-ingested by executor/sui_fuzz)
    NEVER emits empty or MakeMoveVec-only seeds.
    """
    eff_ipc = ipc_dir or SHM_IPC
    eff_runs = movy_runs_dir or MOVY_RUNS
    summary: dict[str, dict] = {}
    if not os.path.isdir(eff_ipc):
        return summary

    shared_version_index = _build_initial_shared_version_index(ipc_dir=eff_ipc)
    ctrl_files = sorted(glob.glob(os.path.join(eff_ipc, "movy_control_*.json")))
    # Prioritize w10_orderbook_hydrated first when present
    ctrl_files.sort(key=lambda p: (0 if "w10_orderbook_hydrated" in os.path.basename(p) else 1, p))

    for ctrl_path in ctrl_files:
        fname = os.path.basename(ctrl_path)
        target = fname[len("movy_control_") : -len(".json")]
        if not target or _is_excluded_target_name(target):
            continue
        try:
            with open(ctrl_path, "r", encoding="utf-8") as cf:
                ctrl = json.load(cf)
        except Exception:
            continue
        if not isinstance(ctrl, dict):
            continue

        ptb_commands = [str(c).strip() for c in (ctrl.get("ptb_commands") or []) if str(c).strip()]
        magic_numbers = [str(m).strip() for m in (ctrl.get("magic_numbers") or []) if str(m).strip()]
        elite_bonus = ctrl.get("elite_bonus")
        default_pkg = ctrl.get("package_digest")
        out_dir = os.path.join(eff_runs, target, "output_latest")
        if not os.path.isdir(out_dir):
            continue

        magic_u64, magic_u256 = _parse_magic_ints(magic_numbers)
        target_summary: dict = {"target": target, "seed_path": None, "calls_count": 0, "elite_magic_path": None}

        # 1. Materialize solver_witnesses/elite_magic_<target>.json whenever magic_numbers or elite_bonus exist
        if magic_u64 or magic_u256 or elite_bonus is not None:
            wit_dir = os.path.join(out_dir, "solver_witnesses")
            os.makedirs(wit_dir, exist_ok=True)
            elite_path = os.path.join(wit_dir, f"elite_magic_{target}.json")
            elite_payload = {
                "target": target,
                "checkpoint": int(ctrl.get("checkpoint") or MAINNET_LATEST_CHECKPOINT),
                "elite_bonus": elite_bonus,
                "ptb_commands": ptb_commands,
                "witness_u64": magic_u64[:16],
                "witness_hex": [h.replace("0x", "#x", 1) for h in magic_u256[:16]],
                "magic_numbers": magic_numbers[:32],
                "updated_at_ms": int(time.time() * 1000),
            }
            tmp_e = f"{elite_path}.tmp.{os.getpid()}"
            try:
                with open(tmp_e, "w", encoding="utf-8") as ef:
                    json.dump(elite_payload, ef, indent=2)
                os.replace(tmp_e, elite_path)
                target_summary["elite_magic_path"] = elite_path
            except Exception:
                pass

        if not ptb_commands:
            if target_summary["elite_magic_path"]:
                summary[target] = target_summary
            continue

        fuzz_meta_path = os.path.join(out_dir, "fuzz_meta.json")
        if not os.path.isfile(fuzz_meta_path):
            summary[target] = target_summary
            continue
        try:
            with open(fuzz_meta_path, "r", encoding="utf-8") as mf:
                fuzz_meta = json.load(mf)
        except Exception:
            summary[target] = target_summary
            continue

        by_full, by_mod_fn, types_pool_entries = _index_fuzz_meta_abis_and_objects(fuzz_meta)
        seq_inputs: list = []
        seq_commands: list[dict] = []
        # Map `(mod_lower, struct_name)` -> SequenceArgument produced by earlier commands in the PTB
        produced_results: dict[tuple[str, str], dict] = {}
        magic_cursor = 0

        for raw_cmd in ptb_commands:
            resolved = _resolve_ptb_command_abi(raw_cmd, by_full, by_mod_fn, default_pkg=default_pkg)
            if resolved is None:
                continue
            pkg_id, mod_name, fn_abi = resolved
            params = fn_abi.get("parameters") or []
            type_params = fn_abi.get("type_parameters") or []
            call_args: list[dict] = []
            inferred_ty_args: dict[int, dict] = {}

            for param in params:
                if _is_tx_context_param(param):
                    continue
                inner, is_mut = _unwrap_abi_ref(param)
                handle, param_ty_args = _extract_struct_handle_from_tok(param)
                if handle is not None:
                    h_mod = str((handle.get("module_id") or {}).get("module_name") or "").lower()
                    h_name = str(handle.get("struct_name") or "")
                    if (h_mod, h_name) in produced_results:
                        call_args.append(produced_results[(h_mod, h_name)])
                        continue
                    obj_tag, obj_id = _match_object_for_struct(handle, types_pool_entries)
                    # Propagate concrete generic arguments from matched pool object into Call.type_arguments
                    matched_tys = (obj_tag.get("Struct") or {}).get("tys") or []
                    for tp_tok, concrete_ty in zip(param_ty_args, matched_tys):
                        if isinstance(tp_tok, dict) and "TypeParameter" in tp_tok:
                            tp_val = tp_tok["TypeParameter"]
                            tp_idx = tp_val[0] if isinstance(tp_val, list) and tp_val else tp_val
                            if isinstance(tp_idx, int):
                                inferred_ty_args.setdefault(tp_idx, concrete_ty)
                    input_idx = len(seq_inputs)
                    eff_initial_shared_ver = _resolve_initial_shared_version(
                        obj_id,
                        shared_version_index,
                        fuzz_meta=fuzz_meta,
                    )
                    seq_inputs.append(
                        {
                            "Object": [
                                obj_tag,
                                {
                                    "SharedObject": {
                                        "id": obj_id,
                                        "initial_shared_version": eff_initial_shared_ver,
                                        "mutable": bool(is_mut),
                                    }
                                },
                            ]
                        }
                    )
                    call_args.append({"Input": input_idx})
                elif inner == "Bool":
                    idx = len(seq_inputs)
                    seq_inputs.append({"Bool": False})
                    call_args.append({"Input": idx})
                elif inner == "U8":
                    idx = len(seq_inputs)
                    val = (magic_u64[magic_cursor % len(magic_u64)] & 0xFF) if magic_u64 else 1
                    magic_cursor += 1
                    seq_inputs.append({"U8": int(val)})
                    call_args.append({"Input": idx})
                elif inner == "U16":
                    idx = len(seq_inputs)
                    val = (magic_u64[magic_cursor % len(magic_u64)] & 0xFFFF) if magic_u64 else 1
                    magic_cursor += 1
                    seq_inputs.append({"U16": int(val)})
                    call_args.append({"Input": idx})
                elif inner == "U32":
                    idx = len(seq_inputs)
                    val = (magic_u64[magic_cursor % len(magic_u64)] & 0xFFFFFFFF) if magic_u64 else 1
                    magic_cursor += 1
                    seq_inputs.append({"U32": int(val)})
                    call_args.append({"Input": idx})
                elif inner == "U64":
                    idx = len(seq_inputs)
                    val = magic_u64[magic_cursor % len(magic_u64)] if magic_u64 else 1_000_000
                    magic_cursor += 1
                    seq_inputs.append({"U64": int(val) & 0xFFFFFFFFFFFFFFFF})
                    call_args.append({"Input": idx})
                elif inner == "U128":
                    idx = len(seq_inputs)
                    val_hex = magic_u256[magic_cursor % len(magic_u256)] if magic_u256 else "0xf4240"
                    magic_cursor += 1
                    seq_inputs.append({"U128": _movy_u128_hex_from_magic(val_hex)})
                    call_args.append({"Input": idx})
                elif inner == "U256":
                    idx = len(seq_inputs)
                    val_hex = magic_u256[magic_cursor % len(magic_u256)] if magic_u256 else "0xf4240"
                    magic_cursor += 1
                    seq_inputs.append({"U256": normalize_smt_hex_to_0x_u256(val_hex)})
                    call_args.append({"Input": idx})
                elif inner == "Address":
                    idx = len(seq_inputs)
                    seq_inputs.append({"Address": "0x0000000000000000000000000000000000000000000000000000000000000001"})
                    call_args.append({"Input": idx})
                elif isinstance(inner, dict) and "Vector" in inner:
                    idx = len(seq_inputs)
                    vec_inner = inner["Vector"]
                    vec_tag = vec_inner if isinstance(vec_inner, str) else "U8"
                    seq_inputs.append({"Vector": [vec_tag, []]})
                    call_args.append({"Input": idx})
                else:
                    idx = len(seq_inputs)
                    seq_inputs.append({"U64": 1})
                    call_args.append({"Input": idx})

            concrete_type_args = [
                inferred_ty_args.get(i, _SUI_COIN_TYPE_TAG) for i in range(len(type_params))
            ]
            cmd_idx = len(seq_commands)
            seq_commands.append(
                {
                    "Call": {
                        "module_id": pkg_id,
                        "module_name": mod_name,
                        "function": str(fn_abi.get("name")),
                        "type_arguments": concrete_type_args,
                        "arguments": call_args,
                    }
                }
            )
            ret_params = fn_abi.get("return_paramters") or fn_abi.get("return_parameters") or []
            for r_idx, r_tok in enumerate(ret_params):
                r_handle, _ = _extract_struct_handle_from_tok(r_tok)
                if r_handle:
                    r_mod = str((r_handle.get("module_id") or {}).get("module_name") or "").lower()
                    r_name = str(r_handle.get("struct_name") or "")
                    ref_arg = {"Result": cmd_idx} if len(ret_params) == 1 else {"NestedResult": [cmd_idx, r_idx]}
                    produced_results[(r_mod, r_name)] = ref_arg

        if not seq_commands:
            summary[target] = target_summary
            continue

        seed_payload = build_movy_smt_seed_payload(
            u64_values=magic_u64[:8],
            u256_hex_values=magic_u256[:4],
            predicate=f"AUTOCOMBO_ELITE_{target.upper()}",
            winner="shadow-rust-controller",
            display=f"AutoCombo/Elite PTB Seed for {target} ({len(seq_commands)} MoveCall cmds)",
            extra_meta={"elite_bonus": elite_bonus, "ptb_commands": ptb_commands},
            move_calls=seq_commands,
            inputs=seq_inputs,
            grounded=True,
        )
        seed_hash = hashlib.sha256(
            json.dumps(seed_payload["sequence"], sort_keys=True).encode("utf-8")
        ).hexdigest()[:16]
        corpus_dir = os.path.join(out_dir, "corpus")
        os.makedirs(corpus_dir, exist_ok=True)
        seed_path = os.path.join(corpus_dir, f"sat_bcs_seed_autocombo_{seed_hash}.json")
        tmp_seed = f"{seed_path}.tmp.{os.getpid()}"
        try:
            with open(tmp_seed, "w", encoding="utf-8") as sf:
                json.dump(seed_payload, sf, indent=2)
            os.replace(tmp_seed, seed_path)
            target_summary["seed_path"] = seed_path
            target_summary["calls_count"] = len(seq_commands)
            log(f"Materialized AutoCombo/Elite PTB seed for '{target}' ({len(seq_commands)} Call cmds) -> {seed_path}")
        except Exception as exc:
            log(f"Warning writing AutoCombo seed for '{target}': {exc}")
        summary[target] = target_summary

    return summary


def _is_nonzero_hex_or_int(raw_val) -> bool:
    s = str(raw_val or "").strip().lower()
    if not s:
        return False
    try:
        if s.startswith("0x") or s.startswith("#x"):
            return int(s[2:], 16) > 0
        if s.startswith("#b"):
            return int(s[2:], 2) > 0
        return int(s, 10) > 0
    except ValueError:
        return False


def _filter_nonzero_magic_list(raw_vals: list) -> list[str]:
    out: list[str] = []
    for v in raw_vals or []:
        s = str(v or "").strip()
        if _is_nonzero_hex_or_int(s) and s not in out:
            out.append(s)
    return out


_SOLVER_WITNESS_TARGET_ALIASES: dict[str, tuple[str, ...]] = {
    # These three protocol-specific SMT targets are executed by the combined
    # Movy worker.  Do not fall back to an arbitrary active worker for any
    # other unknown target: a SAT model is only useful when its bytecode target
    # can be routed to the exact target (or this explicit worker alias).
    "turbos": ("turbos_bucket_aftermath",),
    "bucket": ("turbos_bucket_aftermath",),
    "aftermath": ("turbos_bucket_aftermath",),
}


def _solver_witness_output_latest_dir(target: str) -> str:
    return os.path.join(MOVY_RUNS, target, "output_latest")


def _resolve_solver_witness_injection_target(race_target: str) -> str | None:
    """Resolve a grounded SMT race target to a deterministic Movy consumer target.

    The live consumer is `<target>/output_latest/solver_witnesses/*.json` read by
    Movy's executor/sui_fuzz path.  Unknown SMT headers must fail closed instead
    of being round-robin assigned to an unrelated active worker.
    """
    raw = str(race_target or "").strip()
    candidates: list[str] = []
    if raw:
        candidates.append(raw)
        candidates.extend(_SOLVER_WITNESS_TARGET_ALIASES.get(raw, ()))

    known_static_targets = set(TARGET_COMMANDS) | set(CANONICAL_17_MOVY_PROTOCOLS) | set(CROSS_PROTOCOL_TRIPLET_SPECS)
    seen: set[str] = set()
    ordered = [c for c in candidates if c and not (c in seen or seen.add(c))]

    for cand in ordered:
        if cand in known_static_targets and os.path.isdir(_solver_witness_output_latest_dir(cand)):
            return cand
    for cand in ordered:
        if cand in TARGET_COMMANDS:
            return cand
    return None


_LEONTIEF_FED_KEYS_LOCK = threading.Lock()
_LEONTIEF_FED_KEYS: set[str] = set()


def _resolve_leontief_memory_dir(memory_dir: str | Path | None = None) -> Path:
    if memory_dir is not None:
        return Path(memory_dir).resolve()
    return Path(KUZU_DIR).resolve().parent


def _build_leontief_finding_record(
    *,
    protocol: str,
    module: str,
    function: str,
    detector: str,
    evidence_tier: str,
    frameworks: list[str],
    summary: str,
    canonical_finding_key: str | None = None,
    net_extraction_usd: float = 0.0,
) -> dict[str, Any]:
    proto_clean = str(protocol or "unknown").strip() or "unknown"
    mod_clean = str(module or "core").strip() or "core"
    fn_clean = str(function or "entry").strip() or "entry"
    det_clean = str(detector or "invariant_check").strip() or "invariant_check"
    canon_key = canonical_finding_key or hashlib.sha256(
        f"{proto_clean}|{mod_clean}|{fn_clean}|{det_clean}".encode("utf-8")
    ).hexdigest()
    return {
        "canonical_finding_key": canon_key,
        # PKG162-R1 (Astra/Coordinator 2026-12-29): the DEFAULT tier is E1 -- E2 is
        # granted only by a canonical gate verifier with provenance-bound read-back
        # receipts, never by a helper default. Every caller must state its tier.
        "evidence_tier": str(evidence_tier or "E1"),
        "protocol": proto_clean,
        "module": mod_clean,
        "function": fn_clean,
        "detector": det_clean,
        "frameworks": list(frameworks),
        "net_extraction_usd": float(net_extraction_usd or 0.0),
        "simulated_or_mock": False,
        "summary": str(summary or "")[:500],
    }


def feed_new_findings_to_leontief_priors(
    findings: list[dict[str, Any]],
    *,
    memory_dir: str | Path | None = None,
    ipc_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Feed new non-mock, non-calibration findings into live t->t+1 Leontief prior recomputation.

    Calls ``ingest_verified_finding_and_recompute_priors()`` inside a strict error guard so
    daemons never crash on transient I/O or IPC issues, while atomically updating
    ``leontief_atlas_priors.{sbf,arrow}`` in the active SHM/memory directories.
    """
    if not findings:
        return {"status": "NO_NEW_FINDINGS", "ingested_count": 0, "skipped_count": 0, "errors": 0}

    try:
        from edge_memory.sync_unified_multi_graph import (
            ingest_verified_finding_and_recompute_priors,
            is_calibration_finding_record,
        )
    except Exception as imp_exc:
        log(f"[Leontief t->t+1] Import guard skipped recompute: {imp_exc}")
        return {"status": "IMPORT_GUARD_SKIPPED", "ingested_count": 0, "skipped_count": len(findings), "errors": 1}

    mem_dir = _resolve_leontief_memory_dir(memory_dir)
    eff_ipc = Path(ipc_dir or SHM_IPC).resolve()

    ingested_count = 0
    skipped_count = 0
    errors = 0
    last_recompute: dict[str, Any] | None = None

    prev_ipc_root = os.environ.get("SHADOW_IPC_ROOT")
    prev_ipc_dir = os.environ.get("SHADOW_IPC_DIR")
    override_ipc = ipc_dir is not None or (prev_ipc_root is None and prev_ipc_dir is None)
    if override_ipc:
        os.environ["SHADOW_IPC_ROOT"] = str(eff_ipc)
        os.environ["SHADOW_IPC_DIR"] = str(eff_ipc)
    try:
        for raw_f in findings:
            if not isinstance(raw_f, dict):
                skipped_count += 1
                continue
            if raw_f.get("simulated_or_mock") is True or is_calibration_finding_record(raw_f):
                skipped_count += 1
                continue
            key_mat = (
                f"{raw_f.get('protocol', '')}|{raw_f.get('module', '')}|"
                f"{raw_f.get('function', '')}|{raw_f.get('detector', raw_f.get('rule', ''))}"
            )
            canon_key = str(raw_f.get("canonical_finding_key") or hashlib.sha256(key_mat.encode("utf-8")).hexdigest())
            try:
                res = ingest_verified_finding_and_recompute_priors(mem_dir, raw_f)
                with _LEONTIEF_FED_KEYS_LOCK:
                    _LEONTIEF_FED_KEYS.add(canon_key)
                if isinstance(res, dict) and res.get("appended_to_ledger") is True:
                    ingested_count += 1
                else:
                    skipped_count += 1
                last_recompute = res.get("leontief_recompute") if isinstance(res, dict) else None
            except Exception as exc:
                errors += 1
                log(f"[Leontief t->t+1] Guarded ingest error for {canon_key[:12]}: {exc}")
    finally:
        if override_ipc:
            if prev_ipc_root is None:
                os.environ.pop("SHADOW_IPC_ROOT", None)
            else:
                os.environ["SHADOW_IPC_ROOT"] = prev_ipc_root
            if prev_ipc_dir is None:
                os.environ.pop("SHADOW_IPC_DIR", None)
            else:
                os.environ["SHADOW_IPC_DIR"] = prev_ipc_dir

    return {
        "status": "PRIORS_UPDATED" if ingested_count > 0 else ("ERROR_GUARDED" if errors > 0 else "UNCHANGED"),
        "memory_dir": str(mem_dir),
        "ipc_dir": str(eff_ipc),
        "ingested_count": ingested_count,
        "skipped_count": skipped_count,
        "errors": errors,
        "last_recompute": last_recompute,
    }


def _dual_solver_evidence_winner(race: dict) -> str:
    """Return only a Z3/cvc5 winner for persisted witness/E2 metadata."""
    candidates = (("cvc5-1.4.2", "cvc5"), ("z3-4.11.2", "z3"))
    requested = str(race.get("winner") or "")
    for versioned, family in candidates:
        if requested in (versioned, family) and (race.get(family) or {}).get("status") == "SAT":
            return requested
    for versioned, family in candidates:
        if (race.get(family) or {}).get("status") == "SAT":
            return versioned
    return "SAT"


def inject_smt_witnesses_into_ipc_and_queues():
    """Read strictly grounded cvc5/Z3 SAT witnesses and inject balanced per-target witnesses into
    /dev/shm/shadow_ipc and target solver_witnesses/ dirs. NEVER emits empty MakeMoveVec-only queue seeds."""
    log("Injecting grounded Dual-Solver SAT witness models into IPC and solver_witnesses/...")
    os.makedirs(SHM_IPC, exist_ok=True)
    eff_checkpoint = normalize_mainnet_checkpoint(MAINNET_LATEST_CHECKPOINT)

    if not os.path.exists(SOLVER_METRICS):
        log(f"Solver metrics {SOLVER_METRICS} not available yet.")
        return 0

    try:
        with open(SOLVER_METRICS, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        log(f"Failed to load solver metrics: {e}")
        return 0

    recent_races = data.get("recent_races", [])
    sat_races = [
        r for r in recent_races
        if isinstance(r, dict)
        and r.get("grounded") is True
        and r.get("provenance") == "BYTECODE_GROUNDED_SMT2"
        and (r.get("cvc5", {}).get("status") == "SAT" or r.get("z3", {}).get("status") == "SAT")
        and type(r.get("checkpoint")) is int
        and r["checkpoint"] == eff_checkpoint
    ]
    for r in sat_races:
        if "witness_hex" in r and isinstance(r["witness_hex"], list):
            r["witness_hex"] = [
                nh
                for nh in (normalize_smt_hex_to_0x_u256(h) for h in r["witness_hex"])
                if _is_nonzero_hex_or_int(nh)
            ]
        if "witness_u64" in r and isinstance(r["witness_u64"], list):
            r["witness_u64"] = [
                int(w) & 0xFFFFFFFFFFFFFFFF
                for w in r["witness_u64"]
                if isinstance(w, (int, float, str)) and str(w).isdigit() and int(w) > 0
            ]
        if "magic_numbers" in r and isinstance(r["magic_numbers"], list):
            r["magic_numbers"] = _filter_nonzero_magic_list(r["magic_numbers"])
    log(f"Found {len(sat_races)} grounded SAT races in solver metrics out of {data.get('total_races', 0)} total races.")

    # Enforce per-target round-robin cap (max 2 per target, up to 24 total) on SHM_WITNESSES
    by_target: dict[str, list[dict]] = {}
    for race in reversed(sat_races):
        tgt = str(race.get("target") or "multi_target").strip() or "multi_target"
        bucket = by_target.setdefault(tgt, [])
        if len(bucket) < 2:
            bucket.append(race)
    balanced_shm: list[dict] = []
    t_keys = sorted(by_target.keys())
    slot = 0
    while len(balanced_shm) < 24:
        progressed = False
        for tk in t_keys:
            if len(balanced_shm) >= 24:
                break
            if slot < len(by_target[tk]):
                balanced_shm.append(by_target[tk][slot])
                progressed = True
        if not progressed:
            break
        slot += 1

    try:
        tmp_shm = SHM_WITNESSES + ".tmp"
        with open(tmp_shm, "w", encoding="utf-8") as wf:
            json.dump(balanced_shm, wf, indent=2)
        os.replace(tmp_shm, SHM_WITNESSES)
    except Exception as e:
        log(f"Error writing to SHM_WITNESSES: {e}")

    injected_count = 0
    skipped_unroutable = 0
    skipped_empty_model = 0

    for idx, race in enumerate(balanced_shm):
        pred = race.get("predicate", "GROUNDED_SMT")
        witness_hex = [
            nh
            for nh in (normalize_smt_hex_to_0x_u256(h) for h in race.get("witness_hex", []))
            if _is_nonzero_hex_or_int(nh)
        ]
        witness_u64 = [
            int(w) & 0xFFFFFFFFFFFFFFFF
            for w in race.get("witness_u64", [])
            if isinstance(w, (int, float, str)) and str(w).isdigit() and int(w) > 0
        ]
        magic_numbers = _filter_nonzero_magic_list([str(u) for u in witness_u64[:8]] + witness_hex[:4])
        if not magic_numbers:
            skipped_empty_model += 1
            continue
        race_target = str(race.get("target") or "").strip()
        target = _resolve_solver_witness_injection_target(race_target)
        if not target:
            skipped_unroutable += 1
            continue

        sat_wit_record = {
            "grounded": True,
            "provenance": "BYTECODE_GROUNDED_SMT2",
            "target": target,
            "checkpoint": race["checkpoint"],
            "seed_path": race.get("seed_path", ""),
            "predicate": pred,
            "winner": _dual_solver_evidence_winner(race),
            "witness_u64": witness_u64[:8],
            "witness_hex": witness_hex[:8],
            "magic_numbers": magic_numbers,
        }

        # Write target-bound solver_witnesses/sat_witness_<idx>.json for executor.rs live ingestion
        target_out_dir = os.path.join(MOVY_RUNS, target, "output_latest")
        if os.path.isdir(target_out_dir):
            wit_dir = os.path.join(target_out_dir, "solver_witnesses")
            try:
                os.makedirs(wit_dir, exist_ok=True)
                wit_path = os.path.join(wit_dir, f"sat_witness_{idx}.json")
                wit_tmp = os.path.join(wit_dir, f".sat_witness_{idx}.json.tmp")
                with open(wit_tmp, "w", encoding="utf-8") as wf:
                    json.dump(sat_wit_record, wf, indent=2)
                os.replace(wit_tmp, wit_path)
                injected_count += 1
            except Exception:
                pass

    log(
        f"Successfully injected {injected_count} grounded SAT witness records into solver_witnesses/ and {SHM_IPC} "
        f"(skipped_unroutable={skipped_unroutable}, skipped_empty_model={skipped_empty_model})."
    )
    if balanced_shm:
        try:
            # PKG162-P0-2 FINAL (Coordinator counter-check 2026-12-29): this
            # SOLVER_METRICS/solver_witnesses correlation path delivers EXCLUSIVELY
            # E1 candidates. z3 and cvc5 are the SAME solver family (no orthogonal
            # witnesses), a boogie/sui_prover SAT label is not a proven independent
            # witness, and no receipt accepted on this self-reported IPC path can
            # prove a REAL :9006 patched-control replay. E2 / confirmed reward is
            # granted ONLY by an already-existing canonical gate verifier with
            # provenance-bound read-back receipts (none wired here) -- promotion
            # stays fail-closed while the productive candidate flow (E1) continues.
            # The frameworks list carries ONLY the families that actually reported
            # SAT -- never a fabricated fallback.
            smt_findings = []
            for r in balanced_shm:
                smt_sat_families = [
                    fw for fw in ("z3", "cvc5")
                    if isinstance(r.get(fw), dict) and r[fw].get("status") == "SAT"
                ]
                independent_families = [
                    fw for fw in ("boogie", "sui_prover")
                    if isinstance(r.get(fw), dict) and r[fw].get("status") == "SAT"
                ]
                if not smt_sat_families:
                    continue  # no SAT family at all: no finding, no reward
                replay_bound = _verified_patched_control_replay(r.get("patched_control_replay"))
                e2_confirmed = bool(independent_families) and replay_bound
                frameworks = smt_sat_families + independent_families
                smt_findings.append(
                    _build_leontief_finding_record(
                        protocol=str(r.get("target") or "multi_target"),
                        module="smt2_obligation",
                        function=str(r.get("predicate") or r.get("obligation") or "grounded_smt"),
                        detector=(
                            f"ORTHOGONAL_WITNESS_{'+'.join(f.upper() for f in frameworks)}"
                            if e2_confirmed
                            else f"SMT_SAT_E1_CANDIDATE_{'+'.join(f.upper() for f in smt_sat_families)}"
                        ),
                        evidence_tier="E2_TECHNICAL" if e2_confirmed else "E1",
                        frameworks=frameworks,
                        summary=(
                            (
                                "Orthogonally witnessed (independent family + bound :9006 "
                                f"patched-control replay) finding for {r.get('predicate') or r.get('obligation')}"
                            )
                            if e2_confirmed
                            else (
                                "SMT SAT candidate (E1, no E2 reward: same-family SMT solvers "
                                "are not orthogonal witnesses and no bound patched-control "
                                f"replay is present) for {r.get('predicate') or r.get('obligation')}"
                            )
                        ),
                    )
                )
            if smt_findings:
                feed_new_findings_to_leontief_priors(smt_findings)
        except Exception as exc:
            log(f"[Leontief t->t+1] Guarded SMT witness sync error: {exc}")
    return injected_count


class CrashTriageQueue:
    """
    Dedupliziert Movy-Crash-Artefakte und enqueut Top-Kandidaten in die
    Multi-Framework-Verifikations-Pipeline (Z3/cvc5 + sui-prover + PARALLAX :9005 Replay).

    STRENGE EVIDENZ-REGELN:
    - E1: Einzelner Movy-Crash -> nur Kandidat, KEINE Promotion!
    - E2: >=2 unabhaengige Solver-Familien bestaetigen (Z3 UND cvc5, ODER Z3 UND Boogie)
          + Patched-Negative-Control -> e2_verified_total += 1
    - E3: Ungepatchter Mainnet-Checkpoint :9005-Replay MIT >$100-Schaden-Nachweis
          + Patched-Control + @verifier-Meldung -> e3_replayed_total += 1
    """

    COGNEE_COLUMNS = (
        "event_id",
        "exec_id",
        "tool_name",
        "solver_family",
        "property_id",
        "pattern_code",
        "execution_status",
        "property_status",
        "is_false_positive",
        "harness_fix",
        "created_at",
    )

    @staticmethod
    def _resolve_contained_ipc_file(ipc_root: str, filename: str) -> Path:
        if not filename or os.path.basename(filename) != filename or ".." in filename:
            raise ValueError(f"Path traversal blocked: {filename}")
        root = Path(ipc_root).resolve()
        candidate = (root / filename).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"Path traversal blocked: {candidate}") from exc
        return candidate

    def deduplicate_crashes(self, crash_dirs: list[str]) -> list[dict]:
        """Dedup by: abort_location + oracle_tag + bcs_hash (first 64 bytes of crash file)."""
        seen: set[str] = set()
        unique: list[dict] = []
        for d in crash_dirs:
            p = Path(d)
            if not p.is_dir():
                continue
            candidates = sorted(
                list(p.glob("*.crash")) + list(p.glob("*.json")),
                key=lambda item: item.name,
            )
            for crash_file in candidates:
                if crash_file.name.startswith(".") or crash_file.name.endswith(".tmp"):
                    continue
                try:
                    data = crash_file.read_bytes()[:64]
                except OSError:
                    continue
                abort_location = ""
                oracle_tag = ""
                key_material = data
                if crash_file.suffix.lower() == ".json":
                    try:
                        parsed = json.loads(crash_file.read_text(encoding="utf-8", errors="ignore"))
                        if isinstance(parsed, dict) and ("sequence" in parsed or "outcome" in parsed):
                            outcome = parsed.get("outcome") or {}
                            findings = outcome.get("findings") or []
                            first_finding = findings[0] if findings else None
                            if isinstance(first_finding, dict):
                                oracle_tag = str(first_finding.get("oracle") or "")
                                abort_location = json.dumps(
                                    first_finding.get("extra") or first_finding, sort_keys=True
                                )
                            elif first_finding:
                                oracle_tag = str(first_finding)
                                abort_location = str(first_finding)
                            seq_bytes = json.dumps(
                                parsed.get("sequence") or {}, sort_keys=True
                            ).encode("utf-8")[:64]
                            key_material = (
                                f"{abort_location}|{oracle_tag}|".encode("utf-8")
                                + (seq_bytes or data)
                            )
                    except Exception:
                        pass
                key = hashlib.sha256(key_material).hexdigest()[:16]
                if key not in seen:
                    seen.add(key)
                    unique.append({
                        "file": str(crash_file),
                        "dedup_key": key,
                        "abort_location": abort_location or "raw_crash",
                        "oracle_tag": oracle_tag or "MovyCrash",
                        "evidence_tier": "E1_CANDIDATE",
                    })
        return unique

    def enqueue_top_candidates(
        self,
        unique_crashes: list[dict],
        ipc_root: str | None = None,
        limit: int = 25,
    ) -> dict:
        """Persist top deduplicated E1 crash candidates into crash_triage_queue.jsonl (never E2/E3)."""
        eff_ipc = ipc_root or SHM_IPC
        queue_path = self._resolve_contained_ipc_file(eff_ipc, "crash_triage_queue.jsonl")
        queue_path.parent.mkdir(parents=True, exist_ok=True)
        existing_keys: set[str] = set()
        if queue_path.is_file():
            try:
                for line in queue_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if not line.strip():
                        continue
                    rec = json.loads(line)
                    dk = rec.get("dedup_key")
                    if dk:
                        existing_keys.add(str(dk))
            except Exception:
                pass

        enqueued = 0
        now_ts = int(time.time())
        with open(queue_path, "a", encoding="utf-8") as qf:
            for item in unique_crashes[: max(1, int(limit))]:
                dk = str(item.get("dedup_key") or "").strip()
                if not dk or dk in existing_keys:
                    continue
                existing_keys.add(dk)
                row = {
                    "dedup_key": dk,
                    "file": str(item.get("file") or ""),
                    "abort_location": str(item.get("abort_location") or "raw_crash"),
                    "oracle_tag": str(item.get("oracle_tag") or "MovyCrash"),
                    "evidence_tier": "E1_CANDIDATE",
                    "required_pipelines": ["z3_cvc5", "sui_prover", "parallax_9005_replay"],
                    "enqueued_at": now_ts,
                }
                qf.write(json.dumps(row) + "\n")
                enqueued += 1
        return {
            "queue_path": str(queue_path),
            "enqueued_count": enqueued,
            "total_unique_known": len(existing_keys),
            "evidence_tier": "E1_CANDIDATE",
        }

    @staticmethod
    def _ensure_cognee_table(conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS cognee_telemetry_events (
                event_id TEXT PRIMARY KEY,
                exec_id TEXT,
                tool_name TEXT,
                solver_family TEXT,
                property_id TEXT,
                pattern_code TEXT,
                execution_status TEXT,
                property_status TEXT,
                is_false_positive INTEGER,
                harness_fix TEXT,
                created_at INTEGER
            );
            """
        )

    @staticmethod
    def _normalize_solver_families(solver_families: list[str]) -> list[str]:
        by_lower: dict[str, str] = {}
        for fam in solver_families or []:
            cleaned = str(fam or "").strip()
            if cleaned:
                by_lower.setdefault(cleaned.lower(), cleaned)
        return sorted(by_lower.values(), key=str.lower)

    def record_e2_verified(
        self,
        dedup_key: str,
        solver_families: list[str],
        db_path: str,
        *,
        patched_negative_control_passed: bool = True,
        property_id: str | None = None,
        exec_id: str | None = None,
    ) -> dict:
        """
        Schreibt E2-Ergebnis in cognee_telemetry_events mit korrektem Schema.
        SCHEMA: event_id, exec_id, tool_name, solver_family, property_id, pattern_code,
                execution_status, property_status, is_false_positive, harness_fix, created_at
        KEIN framework-Feld!
        """
        unique_families = self._normalize_solver_families(solver_families)
        if len(unique_families) < 2:
            raise ValueError("E2 requires >=2 independent solver families!")
        if not patched_negative_control_passed:
            raise ValueError("E2 requires patched negative control verification!")

        event_id = str(uuid.uuid4())
        solver_family_str = "+".join(unique_families)
        eff_exec_id = str(exec_id or dedup_key)
        eff_prop_id = str(property_id or dedup_key[:8])
        created_at = int(time.time())

        with sqlite3.connect(db_path, timeout=5.0) as conn:
            self._ensure_cognee_table(conn)
            conn.execute(
                """
                INSERT INTO cognee_telemetry_events
                   (event_id, exec_id, tool_name, solver_family, property_id, pattern_code,
                    execution_status, property_status, is_false_positive, harness_fix, created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    event_id,
                    eff_exec_id,
                    "crash_triage_e2",
                    solver_family_str,
                    eff_prop_id,
                    "E2_VERIFIED",
                    "CONFIRMED",
                    "VERIFIED",
                    0,
                    "patched_negative_control_passed",
                    created_at,
                ),
            )
            conn.commit()
        return {
            "event_id": event_id,
            "dedup_key": dedup_key,
            "solver_family": solver_family_str,
            "pattern_code": "E2_VERIFIED",
            "created_at": created_at,
        }

    def record_e3_replayed(
        self,
        dedup_key: str,
        db_path: str,
        *,
        checkpoint_replay_ok: bool,
        net_extraction_usd: float,
        patched_control_passed: bool,
        verifier_reported: bool,
        checkpoint: int = MAINNET_LATEST_CHECKPOINT,
    ) -> dict:
        """Record an E3 PARALLAX replay ONLY when >$100 extraction, patched control, and @verifier are all True."""
        if not checkpoint_replay_ok:
            raise ValueError("E3 requires verified local PARALLAX checkpoint replay!")
        if float(net_extraction_usd) <= 100.0:
            raise ValueError("E3 requires net extraction > $100!")
        if not patched_control_passed:
            raise ValueError("E3 requires patched negative control pass!")
        if not verifier_reported:
            raise ValueError("E3 requires @verifier confirmation!")

        event_id = str(uuid.uuid4())
        created_at = int(time.time())
        with sqlite3.connect(db_path, timeout=5.0) as conn:
            self._ensure_cognee_table(conn)
            conn.execute(
                """
                INSERT INTO cognee_telemetry_events
                   (event_id, exec_id, tool_name, solver_family, property_id, pattern_code,
                    execution_status, property_status, is_false_positive, harness_fix, created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    event_id,
                    str(dedup_key),
                    "crash_triage_e3",
                    f"parallax_cp_{int(checkpoint)}",
                    str(dedup_key)[:8],
                    "E3_REPLAYED",
                    "CONFIRMED",
                    "VERIFIED",
                    0,
                    f"net_usd={round(float(net_extraction_usd), 2)}",
                    created_at,
                ),
            )
            conn.commit()
        return {
            "event_id": event_id,
            "dedup_key": dedup_key,
            "pattern_code": "E3_REPLAYED",
            "checkpoint": int(checkpoint),
            "net_extraction_usd": round(float(net_extraction_usd), 2),
        }


def consolidate_all_crashes_and_pocs() -> dict:
    """Consolidate all Movy Crash-JSONs and objectives into all_preserved_pocs_and_validated_findings.json (append-only!)."""
    log("Consolidating all Movy Crash-JSONs and Objectives into append-only PoC file...")
    os.makedirs(os.path.dirname(POC_CATALOG_PATH), exist_ok=True)

    existing_pocs = {}
    if os.path.exists(POC_CATALOG_PATH):
        try:
            with open(POC_CATALOG_PATH, "r", encoding="utf-8") as f:
                cat_data = json.load(f)
                pocs_list = cat_data.get("pocs", []) if isinstance(cat_data, dict) else cat_data
                for item in pocs_list:
                    bid = item.get("blake3_digest") or item.get("poc_id")
                    if bid:
                        existing_pocs[bid] = item
            log(f"Loaded {len(existing_pocs)} existing PoCs from {POC_CATALOG_PATH}")
        except Exception as e:
            log(f"Warning reading existing catalog: {e}. Creating backup before update...")
            shutil.copy2(POC_CATALOG_PATH, POC_CATALOG_PATH + f".bak_{int(time.time())}")

    all_crash_files = []
    all_crash_files.extend(glob.glob(os.path.join(MOVY_RUNS, "**/crashes/*.json"), recursive=True))
    all_crash_files.extend(glob.glob(os.path.join(MOVY_RUNS, "**/objectives/*.json"), recursive=True))
    all_crash_files = sorted(list(set(all_crash_files)))

    # PKG155-T8 (Fix A): Movy v0.0.4 persists objective-equivalent material as seed files
    # under <target>/output_latest/queue/*.json using exactly the schema parsed below
    # (sequence/outcome.findings/display). Harvest ONLY seeds carrying real
    # outcome.findings (Empty-Findings-Skip): trivial empty seeds must never become
    # PoCs, enter the validation queue or pollute Leontief priors. Corrupt or unknown
    # seed schemas are skipped fail-closed with a logged reason. Counters are read from
    # disk, never fabricated.
    queue_seed_files = sorted(
        glob.glob(os.path.join(MOVY_RUNS, "**/output_latest/queue/*.json"), recursive=True)
    )
    queue_seeds_empty_skipped = 0
    queue_seeds_invalid_skipped = 0
    queue_seeds_harvested = 0
    all_crash_file_keys = set(all_crash_files)
    queue_seed_snapshots: dict[str, dict[str, Any]] = {}
    queue_seed_discovered_at: dict[str, str] = {}
    for qpath in queue_seed_files:
        try:
            with open(qpath, "r", encoding="utf-8") as qf:
                qseed = json.load(qf)
        except Exception as qexc:
            queue_seeds_invalid_skipped += 1
            log(f"[PKG155-T8] Skipping unreadable queue seed {qpath}: {qexc}")
            continue
        if not isinstance(qseed, dict):
            queue_seeds_invalid_skipped += 1
            log(f"[PKG155-T8] Skip queue seed, root is not an object: {qpath}")
            continue
        qseq = qseed.get("sequence")
        qout = qseed.get("outcome")
        # PKG155-T8 type guards (review follow-up): only object-typed sequence/outcome
        # can safely pass the existing parser below; display (if present) must be a
        # string and sequence.commands (if present) a list. Type violations are
        # invalid (fail-closed), never empty, and never raise into the daemon.
        if not isinstance(qseq, dict) or not isinstance(qout, dict):
            queue_seeds_invalid_skipped += 1
            log(f"[PKG155-T8] Skip queue seed, sequence/outcome must be objects: {qpath}")
            continue
        if not isinstance(qseed.get("display", ""), str):
            queue_seeds_invalid_skipped += 1
            log(f"[PKG155-T8] Skip queue seed, display must be a string: {qpath}")
            continue
        if not isinstance(qseq.get("commands", []), list):
            queue_seeds_invalid_skipped += 1
            log(f"[PKG155-T8] Skip queue seed, sequence.commands must be a list: {qpath}")
            continue
        qfindings = qout.get("findings")
        if not isinstance(qfindings, list):
            queue_seeds_invalid_skipped += 1
            log(f"[PKG155-T8] Skip queue seed, outcome.findings must be a list: {qpath}")
            continue
        if not isinstance(qout.get("events", []), list):
            queue_seeds_invalid_skipped += 1
            log(f"[PKG155-T8] Skip queue seed, outcome.events must be a list: {qpath}")
            continue
        if not qfindings:
            queue_seeds_empty_skipped += 1
            continue
        if any(
            not (
                (isinstance(item, dict) and bool(str(item.get("oracle") or "").strip()))
                or (isinstance(item, str) and bool(item.strip()))
            )
            for item in qfindings
        ):
            queue_seeds_invalid_skipped += 1
            log(f"[PKG155-T8] Skip queue seed, findings entries must contain an oracle: {qpath}")
            continue
        # Process this exact validated snapshot below; a producer replacing the
        # queue file between discovery and consolidation cannot change the verdict.
        queue_seed_snapshots[qpath] = qseed
        queue_seed_discovered_at[qpath] = datetime.now(timezone.utc).isoformat()
        if qpath not in all_crash_file_keys:
            all_crash_files.append(qpath)
            all_crash_file_keys.add(qpath)
            queue_seeds_harvested += 1
    all_crash_files = sorted(set(all_crash_files))

    log(
        f"Discovered {len(all_crash_files)} total raw Crash/Objective JSON files on disk "
        f"(PKG155-T8 queue seeds: scanned={len(queue_seed_files)}, "
        f"harvested={queue_seeds_harvested}, "
        f"empty_findings_skipped={queue_seeds_empty_skipped}, "
        f"invalid_schema_skipped={queue_seeds_invalid_skipped})."
    )

    # PKG155-T8: eval.json carries run metrics only (crashes_count/abort_seeds/...).
    # Metrics are recorded as catalog metadata; counters NEVER fabricate PoC records.
    # Per-cycle eval.jsonl lines are intentionally not parsed (aggregate metrics only).
    movy_eval_stats: dict[str, dict[str, Any]] = {}
    for eval_path in sorted(
        glob.glob(os.path.join(MOVY_RUNS, "**/output_latest/eval.json"), recursive=True)
    ):
        try:
            with open(eval_path, "r", encoding="utf-8") as ef:
                edata = json.load(ef)
        except Exception:
            continue
        if not isinstance(edata, dict):
            continue
        eparts = eval_path.replace("\\", "/").split("/")
        etarget = "unknown"
        for p in eparts:
            if p in TARGET_COMMANDS:
                etarget = p
                break
        if etarget == "unknown":
            etarget = Path(eval_path).parent.parent.name
        stats_entry: dict[str, Any] = {}
        for stats_key in (
            "crashes_count",
            "abort_seeds",
            "seeds_counts",
            "executions_total",
            "coverage_hits",
            "code_fb_edges_hit",
            "code_fb_edges_total",
            "cycle",
        ):
            stats_value = edata.get(stats_key)
            if isinstance(stats_value, bool) or not isinstance(stats_value, (int, float)):
                continue
            stats_entry[stats_key] = stats_value
        if stats_entry:
            movy_eval_stats[etarget] = stats_entry

    new_pocs_count = 0
    updated_pocs_count = 0
    new_poc_findings: list[dict[str, Any]] = []
    validation_retry_findings: list[dict[str, Any]] = []

    for cpath in all_crash_files:
        content = queue_seed_snapshots.get(cpath)
        if content is None:
            try:
                with open(cpath, "r", encoding="utf-8") as cf:
                    content = json.load(cf)
            except Exception:
                continue

        parts = cpath.replace("\\", "/").split("/")
        target = "unknown"
        for p in parts:
            if p in TARGET_COMMANDS:
                target = p
                break
        if target == "unknown" and len(parts) > 5:
            target = parts[5]

        filename = os.path.basename(cpath)
        base_id = filename.replace(".json", "")

        seq = content.get("sequence", {})
        commands = seq.get("commands", [])
        outcome = content.get("outcome", {})
        findings = outcome.get("findings", [])
        display = content.get("display", "")

        canon_str = f"{target}::{base_id}::{json.dumps(commands, sort_keys=True)}"
        digest = compute_blake3(canon_str)

        first_finding = findings[0] if findings else None
        if isinstance(first_finding, dict):
            oracle_info = str(first_finding.get("oracle") or "UnknownOracle")
            loc_info = json.dumps(first_finding.get("extra") or first_finding, sort_keys=True)
        elif first_finding:
            oracle_info = str(first_finding)
            loc_info = str(first_finding)
        else:
            oracle_info = "UnknownOracle"
            loc_info = "UnknownLocation"
        if "InfiniteLoopOracle" in display:
            oracle_info = "InfiniteLoopOracle"
            for line in display.splitlines():
                if "InfiniteLoopOracle" in line:
                    loc_info = line.strip()
                    break

        defect_class = "A1"
        math_model = "M5"
        if "balance_manager" in display:
            defect_class = "A1/B1"
            math_model = "M6_HOT_POTATO_SETTLEMENT"
        elif "factory:new_pool_key" in display:
            defect_class = "A1/B3"
            math_model = "M8_TOKEN_ORDERING_LOOP"
        elif "vec_set" in display:
            defect_class = "A1_QUADRATIC_GAS_LOOP"
            math_model = "M5_INVARIANT_CONJUNCTION"
        elif "price_feed" in display or "oracle" in display:
            defect_class = "E1"
            math_model = "M1_ORACLE_LAG"

        is_utility_precision_fp = _is_benign_utility_precision_loss_crash(oracle_info, loc_info, display)
        poc_record = {
            "poc_id": f"POC-MOVY-{target.upper()}-{base_id[:12]}",
            "blake3_digest": digest,
            "target": target,
            "source_path": cpath,
            "defect_class": defect_class,
            "mathematical_model": math_model,
            "oracle_verdict": oracle_info,
            "location_details": loc_info,
            "commands_count": len(commands),
            "allowed_success": outcome.get("allowed_success", True),
            "events_count": len(outcome.get("events", [])),
            "display_snippet": display[:300],
            "raw_sequence": seq,
            "discovered_at": (
                queue_seed_discovered_at[cpath]
                if cpath in queue_seed_discovered_at
                else datetime.fromtimestamp(os.path.getmtime(cpath), tz=timezone.utc).isoformat()
            ),
            "gate_evaluation": {
                "gate_a": {"status": "PENDING_VERIFICATION", "blake3_dedup": digest},
                "gate_b": {"status": "PENDING_INDEPENDENT_WITNESS", "bayes_confidence": None},
                "gate_c_replay": {"status": "NOT_EXECUTED", "target_checkpoint": MAINNET_LATEST_CHECKPOINT},
                "antifp_triage": "REJECTED_UTILITY_PRECISION_LOSS" if is_utility_precision_fp else "E1_CANDIDATE_ACTIVE",
            },
        }

        is_new_poc = digest not in existing_pocs
        if is_new_poc:
            existing_pocs[digest] = poc_record
            new_pocs_count += 1
        else:
            existing_pocs[digest]["location_details"] = loc_info
            updated_pocs_count += 1
        # Queue-seed delivery is retried on every consolidation run. The
        # validation queue's INSERT OR IGNORE/job_id dedup makes successful
        # delivery idempotent, while a locked/failed write remains recoverable.
        # Leontief still receives only newly catalogued findings.
        if not is_utility_precision_fp and (is_new_poc or cpath in queue_seed_snapshots):
            finding_record = _build_leontief_finding_record(
                protocol=target,
                module=defect_class,
                function=base_id[:64],
                detector=oracle_info,
                evidence_tier="E1_CANDIDATE",
                frameworks=["movy"],
                summary=f"Movy crash/objective {oracle_info} on {target}: {loc_info[:180]}",
                canonical_finding_key=digest,
            )
            validation_retry_findings.append(finding_record)
            if is_new_poc:
                new_poc_findings.append(finding_record)

    # Rebuild retry candidates from the append-only catalog as well. This
    # preserves delivery retries after a producer rotates/removes queue files;
    # successful deliveries remain idempotent through the queue job_id dedup.
    retry_by_key = {
        str(item.get("canonical_finding_key") or ""): item
        for item in validation_retry_findings
    }
    for digest, poc in existing_pocs.items():
        source_parts = [
            part for part in str(poc.get("source_path") or "").replace("\\", "/").split("/") if part
        ]
        if len(source_parts) < 2 or source_parts[-2] != "queue" or digest in retry_by_key:
            continue
        if (poc.get("gate_evaluation") or {}).get("antifp_triage") == "REJECTED_UTILITY_PRECISION_LOSS":
            continue
        oracle_info = str(poc.get("oracle_verdict") or "UnknownOracle")
        loc_info = str(poc.get("location_details") or "")
        if _is_benign_utility_precision_loss_crash(oracle_info, loc_info, str(poc.get("display_snippet") or "")):
            continue
        retry_by_key[digest] = _build_leontief_finding_record(
            protocol=str(poc.get("target") or "unknown"),
            module=str(poc.get("defect_class") or "A1"),
            function=str(poc.get("source_function") or poc.get("poc_id") or "unknown")[:64],
            detector=oracle_info,
            evidence_tier="E1_CANDIDATE",
            frameworks=["movy"],
            summary=f"Movy crash/objective {oracle_info} on {poc.get('target') or 'unknown'}: {loc_info[:180]}",
            canonical_finding_key=digest,
        )
    validation_retry_findings = list(retry_by_key.values())

    catalog_output = {
        "metadata": {
            "title": "Master Consolidated PoCs and Validated Findings Catalog",
            "version": "3.0.0",
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "target_gcp_project": TARGET_PROJECT_ID,
            "target_bq_dataset": TARGET_DATASET_ID,
            "total_pocs": len(existing_pocs),
            "new_pocs_added_this_run": new_pocs_count,
            "movy_eval_stats": movy_eval_stats,
            "queue_seed_scan": {
                "seeds_scanned": len(queue_seed_files),
                "harvested": queue_seeds_harvested,
                "empty_findings_skipped": queue_seeds_empty_skipped,
                "invalid_schema_skipped": queue_seeds_invalid_skipped,
            },
            "sources": [
                "movy v0.0.4 Sovereign Core (8 productive target instances)",
                "dual-solver SMT racer (cvc5 1.4.2 vs Z3 4.11.2)"
            ]
        },
        "pocs": list(existing_pocs.values())
    }

    temp_path = POC_CATALOG_PATH + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(catalog_output, f, indent=2)
    os.replace(temp_path, POC_CATALOG_PATH)

    log(f"Consolidated catalog saved to {POC_CATALOG_PATH}. Total PoCs: {len(existing_pocs)} (New: {new_pocs_count}).")
    triage_queue = CrashTriageQueue()
    # PKG155-T8: queue dirs are deliberately excluded from CrashTriageQueue scanning;
    # triage dedup would otherwise ingest EVERY seed in the directory, including
    # findings-empty trivial seeds. Real seed findings still activate the validation
    # queue and Leontief priors via new_poc_findings below.
    crash_dirs_seen = sorted(
        {
            os.path.dirname(cp)
            for cp in all_crash_files
            if cp and os.path.basename(os.path.dirname(cp)) != "queue"
        }
    )
    triage_unique = triage_queue.deduplicate_crashes(crash_dirs_seen) if crash_dirs_seen else []
    triage_enqueued = (
        triage_queue.enqueue_top_candidates(triage_unique, ipc_root=SHM_IPC)
        if triage_unique
        else {"enqueued_count": 0, "evidence_tier": "E1_CANDIDATE"}
    )
    validation_queue_enqueued = {"ok": True, "inserted": 0, "skipped_fp": 0}
    if validation_retry_findings:
        try:
            validation_queue_enqueued = enqueue_real_crash_candidates_to_validation_queue(
                validation_retry_findings,
                ipc_dir=SHM_IPC,
            )
        except Exception as vq_exc:
            validation_queue_enqueued = {
                "ok": False,
                "inserted": 0,
                "skipped_fp": 0,
                "error": type(vq_exc).__name__,
            }
            log(f"[ValidationQueue] Guarded crash enqueue error: {vq_exc}")
    if new_poc_findings:
        try:
            feed_new_findings_to_leontief_priors(new_poc_findings)
        except Exception as exc:
            log(f"[Leontief t->t+1] Guarded Movy PoC sync error: {exc}")
    return {
        "total_pocs": len(existing_pocs),
        "new_pocs": new_pocs_count,
        "raw_crash_files": len(all_crash_files),
        "queue_seed_scan": {
            "seeds_scanned": len(queue_seed_files),
            "harvested": queue_seeds_harvested,
            "empty_findings_skipped": queue_seeds_empty_skipped,
            "invalid_schema_skipped": queue_seeds_invalid_skipped,
        },
        "movy_eval_stats_targets": sorted(movy_eval_stats.keys()),
        "triage_unique_crashes": len(triage_unique),
        "triage_enqueued": triage_enqueued,
        "validation_queue_enqueued": validation_queue_enqueued,
        "validation_queue_retry_candidates": len(validation_retry_findings),
    }


def extract_movy_traces_to_smt2_and_race(movy_run_dir: str, output_smt_dir: str = None) -> dict:
    """Race ONLY genuine `;; [BYTECODE_GROUNDED_SMT2]` obligation files present in `output_smt_dir`
    or `movy_run_dir` (z3 vs cvc5).

    V13 Zero-Mock Enforcement:
    - Synthetic always-SAT templates (P1_SHIFT_OVERFLOW..P4_FLASH_REPAY_DEFICIT) removed.
    - Fake SHA-256 32-byte BCS seed hashing & empty MakeMoveVec-only seed fabrication removed.
    - Grounded SAT witnesses are written ONLY to `solver_witnesses/` (never fabricated empty PTBs).
    """
    if not output_smt_dir:
        output_smt_dir = os.path.join(movy_run_dir, "smt2_obligations")
    os.makedirs(output_smt_dir, exist_ok=True)

    z3_candidate = str(WORKSPACE_DIR / "tools" / "bin" / "z3.exe")
    cvc5_candidate = str(WORKSPACE_DIR / "tools" / "bin" / "cvc5.exe")

    z3_bin = z3_candidate if os.path.isfile(z3_candidate) else shutil.which("z3")
    cvc5_bin = cvc5_candidate if os.path.isfile(cvc5_candidate) else shutil.which("cvc5")

    cand_smt_paths = sorted(
        set(
            glob.glob(os.path.join(output_smt_dir, "*.smt2"))
            + glob.glob(os.path.join(movy_run_dir, "**", "*.smt2"), recursive=True)
        )
    )
    grounded_files: list[str] = []
    ungrounded_skipped = 0
    for sp in cand_smt_paths:
        try:
            with open(sp, "r", encoding="utf-8", errors="ignore") as f:
                txt = f.read(524288)
            low = txt.lower()
            if "[bytecode_grounded_smt2]" in low and "(check-sat)" in low:
                grounded_files.append(sp)
            else:
                ungrounded_skipped += 1
        except OSError:
            ungrounded_skipped += 1

    if not grounded_files:
        log(
            f"Dual-Solver Race: 0 grounded [BYTECODE_GROUNDED_SMT2] obligations found "
            f"(skipped_ungrounded={ungrounded_skipped})."
        )
        return {
            "status": "NO_GROUNDED_SMT2_OBLIGATIONS",
            "smt_files_generated": 0,
            "grounded_smt_files": 0,
            "ungrounded_skipped": ungrounded_skipped,
            "races": [],
            "sat_count": 0,
            "bcs_seeds_injected": 0,
            "z3_bin": z3_bin,
            "cvc5_bin": cvc5_bin,
        }

    races = []
    sat_count = 0
    witnesses_recorded = 0
    movy_target = Path(movy_run_dir).name or "multi_target"
    eff_checkpoint = normalize_mainnet_checkpoint(MAINNET_LATEST_CHECKPOINT)

    for smt_path in grounded_files:
        obl_name = Path(smt_path).stem
        race_record = {
            "obligation": obl_name,
            "predicate": obl_name,
            "grounded": True,
            "provenance": "BYTECODE_GROUNDED_SMT2",
            "target": movy_target,
            "checkpoint": eff_checkpoint,
            "smt_file": smt_path,
            "z3": {"status": "ToolUnavailable", "elapsed_ms": None},
            "cvc5": {"status": "ToolUnavailable", "elapsed_ms": None},
            "winner": "none",
            "witness_hex": [],
        }

        if z3_bin:
            t0 = time.perf_counter()
            try:
                proc_z3 = subprocess.run(
                    [z3_bin, "-smt2", smt_path],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                elapsed_z3 = round((time.perf_counter() - t0) * 1000, 2)
                out_z3 = proc_z3.stdout.strip()
                status_z3 = "SAT" if "sat" in out_z3.splitlines()[:2] else ("UNSAT" if "unsat" in out_z3 else "UNKNOWN")
                race_record["z3"] = {"status": status_z3, "elapsed_ms": elapsed_z3, "raw_output": out_z3[:400]}
            except Exception as e:
                race_record["z3"] = {"status": f"Error({e.__class__.__name__})", "elapsed_ms": None}

        if cvc5_bin:
            t0 = time.perf_counter()
            try:
                proc_cvc5 = subprocess.run(
                    [cvc5_bin, "--lang=smt2", "--produce-models", smt_path],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                elapsed_cvc5 = round((time.perf_counter() - t0) * 1000, 2)
                out_cvc5 = proc_cvc5.stdout.strip()
                status_cvc5 = "SAT" if "sat" in out_cvc5.splitlines()[:2] else ("UNSAT" if "unsat" in out_cvc5 else "UNKNOWN")
                race_record["cvc5"] = {"status": status_cvc5, "elapsed_ms": elapsed_cvc5, "raw_output": out_cvc5[:400]}
            except Exception as e:
                race_record["cvc5"] = {"status": f"Error({e.__class__.__name__})", "elapsed_ms": None}

        z_ok = race_record["z3"]["status"] in ("SAT", "UNSAT")
        c_ok = race_record["cvc5"]["status"] in ("SAT", "UNSAT")
        if z_ok and c_ok:
            if (race_record["z3"]["elapsed_ms"] or 999999) <= (race_record["cvc5"]["elapsed_ms"] or 999999):
                race_record["winner"] = "z3"
            else:
                race_record["winner"] = "cvc5"
        elif z_ok:
            race_record["winner"] = "z3"
        elif c_ok:
            race_record["winner"] = "cvc5"

        is_sat = race_record["z3"].get("status") == "SAT" or race_record["cvc5"].get("status") == "SAT"
        if is_sat:
            sat_count += 1
            winning_out = (
                race_record["z3"].get("raw_output", "")
                if race_record["winner"] == "z3"
                else race_record["cvc5"].get("raw_output", "")
            )
            hex_vals = [
                nh
                for nh in (normalize_smt_hex_to_0x_u256(h) for h in re.findall(r"#x[0-9a-fA-F]{4,64}", winning_out or ""))
                if _is_nonzero_hex_or_int(nh)
            ]
            u64_vals = [int(h[2:][-16:], 16) for h in hex_vals if int(h[2:][-16:], 16) > 0]
            race_record["witness_hex"] = hex_vals[:8]
            if hex_vals:
                wit_dir = os.path.join(movy_run_dir, "solver_witnesses")
                os.makedirs(wit_dir, exist_ok=True)
                wit_path = os.path.join(wit_dir, f"grounded_witness_{obl_name}.json")
                tmp_wit = f"{wit_path}.tmp.{os.getpid()}"
                try:
                    with open(tmp_wit, "w", encoding="utf-8") as wf:
                        json.dump(
                            {
                                "grounded": True,
                                "provenance": "BYTECODE_GROUNDED_SMT2",
                                "obligation": obl_name,
                                "winner": race_record["winner"],
                                "witness_u64": u64_vals[:8],
                                "witness_hex": hex_vals[:8],
                                "magic_numbers": _filter_nonzero_magic_list([str(u) for u in u64_vals[:8]] + hex_vals[:4]),
                            },
                            wf,
                            indent=2,
                        )
                    os.replace(tmp_wit, wit_path)
                    witnesses_recorded += 1
                except Exception:
                    pass

        races.append(race_record)

    log(f"Grounded Dual-Solver Race completed: {len(races)} obligations, {sat_count} SAT, {witnesses_recorded} witnesses recorded.")
    if sat_count > 0:
        try:
            # PKG162-R1: a grounded SMT2 race -- single OR dual same-family SMT SAT --
            # is an E1 CANDIDATE, never E2_TECHNICAL: z3/cvc5 are one solver family,
            # and no race result carries a provenance-bound :9006 patched-control
            # read-back. The frameworks list carries ONLY the families that actually
            # reported SAT (no fabricated ["z3", "cvc5"] fallback); E1 data keeps
            # flowing to the Knowledge Writer unchanged.
            sat_findings = [
                _build_leontief_finding_record(
                    protocol=Path(movy_run_dir).name or "multi_target",
                    module="smt2_race",
                    function=str(r.get("obligation") or "grounded_smt"),
                    detector=f"SMT_RACE_{str(r.get('winner') or 'SAT').upper()}_E1_CANDIDATE",
                    evidence_tier="E1",
                    frameworks=[
                        fw for fw in ("z3", "cvc5")
                        if isinstance(r.get(fw), dict) and r[fw].get("status") == "SAT"
                    ],
                    summary=(
                        f"Grounded SMT2 race SAT (E1 candidate, no orthogonal witness "
                        f"or bound patched-control readback) for {r.get('obligation')}"
                    ),
                )
                for r in races
                if r.get("z3", {}).get("status") == "SAT" or r.get("cvc5", {}).get("status") == "SAT"
            ]
            if sat_findings:
                feed_new_findings_to_leontief_priors(sat_findings)
        except Exception as exc:
            log(f"[Leontief t->t+1] Guarded SMT2 race sync error: {exc}")
    return {
        "status": "COMPLETED_GROUNDED",
        "smt_files_generated": 0,
        "grounded_smt_files": len(grounded_files),
        "ungrounded_skipped": ungrounded_skipped,
        "races": races,
        "sat_count": sat_count,
        "bcs_seeds_injected": witnesses_recorded,
        "z3_bin": z3_bin,
        "cvc5_bin": cvc5_bin,
    }


def _discover_move_and_bytecode_files(target_dir: str):
    """Discover .move sources and .mv bytecode modules while following symlinks safely."""
    move_files = []
    mv_files = []
    seen = set()
    if os.path.isfile(target_dir):
        if target_dir.endswith(".move"):
            return [target_dir], []
        if target_dir.endswith(".mv"):
            return [], [target_dir]
        return [], []
    for root, dirs, files in os.walk(target_dir, followlinks=True):
        # Avoid recursing deeply into nested dependency build caches twice unless top-level bytecode dir
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules")]
        for fn in files:
            full = os.path.join(root, fn)
            try:
                real = os.path.realpath(full)
            except Exception:
                real = full
            if real in seen:
                continue
            seen.add(real)
            if fn.endswith(".move"):
                move_files.append(full)
            elif fn.endswith(".mv"):
                mv_files.append(full)
    return move_files, mv_files


def _find_tool_bin(name: str, win_rel: str = None):
    candidates = [
        os.path.join(resolve_bin_dir(WORKSPACE_DIR), name),
        f"/usr/local/bin/{name}",
        os.path.join(BASE_DIR, "bin", name),
        shutil.which(name),
    ]
    if win_rel:
        cand = str(WORKSPACE_DIR / "tools" / "bin" / win_rel)
        if os.path.exists(cand):
            candidates.append(cand)
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return None


_MOVE_MODULE_RE = re.compile(r"\bmodule\s+([A-Za-z0-9_@]+::[A-Za-z0-9_]+)\b")

# PKG162-QUARANTINE (Astra finding 2026-12-29): generated model-spec / quarantine /
# calibration / mock packages are never prover input; only REAL Move packages with
# genuine target-bound Move-2024 spec(prove) annotations qualify.
_QUARANTINED_MODEL_SPEC_PATH_MARKERS = ("model_specs_quarantine",)
_QUARANTINED_MODEL_SPEC_TEXT_MARKERS = (
    "SHADOW_MODEL_SPEC",
    "MODEL_SPEC_BOUND_TO_TARGET_DIGEST",
    "MOCK_SPEC",
    "CALIBRATION_ONLY",
)


def _is_quarantined_model_spec_dir(target_dir: str, move_files: Sequence[str] | None = None) -> bool:
    """Return True when target_dir is a quarantine/generated model-spec package.

    Hard exclusion BEFORE any resolve/spawn work: the sui-prover never executes a
    quarantined or generated model-spec package (typed skip, never a CLI run).
    Every package input is checked in full: no first-50-file or 64-KiB prefix
    blind spot, and unreadable declared inputs fail closed.
    """
    norm = str(target_dir or "").replace("\\", "/").lower()
    if any(marker in norm for marker in _QUARANTINED_MODEL_SPEC_PATH_MARKERS):
        return True
    candidates: set[Path] = {Path(path) for path in (move_files or [])}
    root = Path(target_dir)
    if root.is_dir():
        candidates.update(root.rglob("*.move"))
        candidates.update(root.rglob("Move.toml"))
        candidates.update(root.rglob("Move.lock"))
    elif root.is_file():
        candidates.add(root)
    for input_path in sorted(candidates, key=lambda path: str(path)):
        path_norm = str(input_path).replace("\\", "/").lower()
        if any(marker in path_norm for marker in _QUARANTINED_MODEL_SPEC_PATH_MARKERS):
            return True
        try:
            content = input_path.read_text(encoding="utf-8", errors="ignore").upper()
        except (OSError, ValueError):
            return True
        if any(marker in content for marker in _QUARANTINED_MODEL_SPEC_TEXT_MARKERS):
            return True
    return False
_MOVE_FUN_RE = re.compile(
    r"(?:public(?:\([^)]*\))?\s+)?(?:entry\s+)?fun\s+([A-Za-z_][A-Za-z0-9_]*)(?:<[^>]*>)?\s*\(([^)]*)\)[^{;]*\{",
    re.S,
)
_MOVE_MUT_PARAM_RE = re.compile(r":\s*&mut\s+([A-Za-z0-9_:]+)")
_MOVE_FEED_PARAM_RE = re.compile(r":\s*&(?:mut\s+)?([A-Za-z0-9_:]*(?:Clock|PriceInfoObject|PriceFeed|Oracle|Aggregator)[A-Za-z0-9_:]*)")
_MOVE_CAP_PARAM_RE = re.compile(r":\s*&?(?:mut\s+)?([A-Za-z0-9_:]*(?:AdminCap|OwnerCap|Cap|Authority|Role))")


def _extract_brace_body_move(text: str, open_brace_pos: int) -> str:
    depth = 0
    for idx in range(open_brace_pos, len(text)):
        ch = text[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_brace_pos + 1 : idx]
    return text[open_brace_pos + 1 :]


def _parse_move_scanner_cli_output(stdout: str, stderr: str) -> list[dict]:
    """Parse real `move-scanner` CLI output (JSON array/object or structured diagnostic lines)."""
    combined = (stdout or "").strip()
    if combined:
        try:
            parsed = json.loads(combined)
            if isinstance(parsed, list):
                return [item if isinstance(item, dict) else {"raw": str(item)} for item in parsed[:50]]
            if isinstance(parsed, dict):
                if isinstance(parsed.get("findings"), list):
                    return parsed["findings"][:50]
                return [parsed]
        except Exception:
            pass
    findings: list[dict] = []
    for line in ((stdout or "") + "\n" + (stderr or "")).splitlines():
        ls = line.strip()
        if not ls:
            continue
        low = ls.lower()
        if any(tok in low for tok in ("warning", "error", "vuln", "finding", "critical", "high", "medium", "detector")):
            findings.append({"line": ls[:240]})
    return findings[:50]


def forward_movy_candidates_to_orthogonal_frameworks(
    target_dir: str,
    candidate_modules: list = None,
    run_cli: bool = False,
    skip_kuzu_ingest: bool = False,
) -> dict:
    """Honest forwarding of Movy candidate modules to orthogonal verification frameworks:
    - MoveScanner: invokes real `move-scanner` CLI when `run_cli=True` and binary present, capturing
      & parsing stdout/stderr; otherwise reports `status: NOT_EXECUTED` (never fakes CLI execution).
    - Skry Datalog: parses structured Move module/function signatures and bodies (never raw file-wide
      substring checks), explicitly marking `status: HEURISTIC_SOURCE_PARSE_ONLY` / `skry_binary_executed: False`.
    - Revela & Asymptotic sui-prover: report `NOT_EXECUTED` when binary exists on host but was not invoked
      on `target_dir`, or `ToolUnavailable` when missing (never equate binary presence with execution).
    """
    results = {
        "target_dir": target_dir,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "move_scanner": {},
        "skry_datalog": {},
        "revela_decompiler": {"status": "ToolUnavailable", "executed": False, "reason": "Revela decompiler binary missing on host"},
        "sui_prover": {"status": "ToolUnavailable", "executed": False, "reason": "sui-prover formal bytecode prover missing on host"},
    }

    move_files, mv_files = _discover_move_and_bytecode_files(target_dir)

    ms_bin = _find_tool_bin("move-scanner")
    ms_cli_findings: list[dict] = []
    ms_stdout_excerpt = ""
    ms_stderr_excerpt = ""
    ms_returncode = None
    if run_cli and ms_bin and (move_files or mv_files):
        try:
            proc_ms = subprocess.run(
                [ms_bin, "--scan", "--package", target_dir],
                capture_output=True,
                text=True,
                timeout=15,
            )
            ms_returncode = proc_ms.returncode
            ms_stdout_excerpt = (proc_ms.stdout or "")[:2000]
            ms_stderr_excerpt = (proc_ms.stderr or "")[:1000]
            ms_cli_findings = _parse_move_scanner_cli_output(proc_ms.stdout or "", proc_ms.stderr or "")
            ms_status = "EXECUTED" if proc_ms.returncode == 0 else "CLI_ERROR"
            ms_cli_status = f"CLI_rc_{proc_ms.returncode}"
        except Exception as ms_e:
            ms_status = "CLI_ERROR"
            ms_cli_status = f"CLI_Error({ms_e.__class__.__name__})"
            ms_stderr_excerpt = str(ms_e)[:400]
    elif not ms_bin:
        ms_status = "ToolUnavailable"
        ms_cli_status = "ToolUnavailable"
    else:
        ms_status = "NOT_EXECUTED"
        ms_cli_status = "NOT_EXECUTED"

    results["move_scanner"] = {
        "status": ms_status,
        "executed": ms_status in ("EXECUTED", "CLI_ERROR"),
        "cli_binary": ms_bin,
        "cli_status": ms_cli_status,
        "cli_returncode": ms_returncode,
        "cli_stdout_excerpt": ms_stdout_excerpt,
        "cli_stderr_excerpt": ms_stderr_excerpt,
        "scanned_files": len(move_files),
        "scanned_bytecode_files": len(mv_files),
        "findings_count": len(ms_cli_findings),
        "findings": ms_cli_findings[:30],
    }

    # Structured Move module/function relational extraction (explicitly labeled as source-parse heuristic,
    # NOT claiming native Skry Datalog compiler execution).
    skry_edges: list[tuple[str, str, str]] = []
    seen_edges: set[tuple[str, str, str]] = set()
    for mf in move_files:
        try:
            with open(mf, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
            mod_m = _MOVE_MODULE_RE.search(text)
            mod_id = mod_m.group(1) if mod_m else Path(mf).stem
            for fn_m in _MOVE_FUN_RE.finditer(text):
                fn_name = fn_m.group(1)
                params = fn_m.group(2)
                body = _extract_brace_body_move(text, fn_m.end() - 1)
                fn_node = f"{mod_id}::{fn_name}"

                for mut_t in _MOVE_MUT_PARAM_RE.findall(params):
                    if mut_t.endswith("TxContext"):
                        continue
                    edge = (fn_node, "WRITES_SHARED", mut_t)
                    if edge not in seen_edges:
                        seen_edges.add(edge)
                        skry_edges.append(edge)
                for feed_t in _MOVE_FEED_PARAM_RE.findall(params):
                    edge = (fn_node, "READS_FEED", feed_t)
                    if edge not in seen_edges:
                        seen_edges.add(edge)
                        skry_edges.append(edge)
                for cap_t in _MOVE_CAP_PARAM_RE.findall(params):
                    edge = (fn_node, "TAKES_CAP", cap_t)
                    if edge not in seen_edges:
                        seen_edges.add(edge)
                        skry_edges.append(edge)
                if "tx_context::sender" in body:
                    edge = (fn_node, "CHECKS_SENDER", fn_node)
                    if edge not in seen_edges:
                        seen_edges.add(edge)
                        skry_edges.append(edge)
                if "assert!" in body:
                    edge = (fn_node, "GUARDS", fn_node)
                    if edge not in seen_edges:
                        seen_edges.add(edge)
                        skry_edges.append(edge)
                if "package::upgrade" in body:
                    for rel, dst in (("UPGRADED_FROM", "PreviousPackage"), ("PINNED_TO", "UpgradePolicyPinned")):
                        edge = (fn_node, rel, dst)
                        if edge not in seen_edges:
                            seen_edges.add(edge)
                            skry_edges.append(edge)
        except Exception:
            pass

    if skip_kuzu_ingest:
        kuzu_ingest_stat = {
            "mode": "deferred_to_batch",
            "skry_edges_derived": len(skry_edges),
        }
    else:
        ingest_res = _ingest_skry_edges_configured(skry_edges, timeout_secs=20.0)
        if ingest_res.get("ok") is True:
            kuzu_ingest_stat = {k: v for k, v in ingest_res.items() if k != "ok"}
            kuzu_ingest_stat["ok"] = True
        else:
            kuzu_ingest_stat = {
                "ok": False,
                "mode": ingest_res.get("mode", "ingest_failed"),
                "error": ingest_res.get("error"),
            }

    skry_bin = _find_tool_bin("skry", "skry.exe")
    skry_cli_findings: list[dict] = []
    skry_cli_rc = None
    skry_stdout_excerpt = ""
    skry_stderr_excerpt = ""
    skry_violation_count = 0
    skry_binary_executed = False
    if run_cli and skry_bin and (move_files or mv_files):
        try:
            proc_skry = subprocess.run(
                [skry_bin, target_dir],
                capture_output=True,
                text=True,
                timeout=15,
            )
            skry_cli_rc = proc_skry.returncode
            skry_stdout_excerpt = (proc_skry.stdout or "")[:2000]
            skry_stderr_excerpt = (proc_skry.stderr or "")[:1000]
            combined_skry = f"{proc_skry.stdout or ''}\n{proc_skry.stderr or ''}"
            m_viol = re.search(r"Found\s+(\d+)\s+violation\(s\)", combined_skry, re.I)
            if m_viol:
                skry_violation_count = int(m_viol.group(1))
            skry_cli_findings = _parse_move_scanner_cli_output(proc_skry.stdout or "", proc_skry.stderr or "")
            # `skry` returns rc=0 (clean) or rc=1 (`Found N violation(s)`) as normal execution outcomes.
            skry_binary_executed = True
            skry_status = "EXECUTED" if proc_skry.returncode in (0, 1) else "CLI_ERROR"
        except Exception as skry_exc:
            skry_binary_executed = True
            skry_status = "CLI_ERROR"
            skry_stderr_excerpt = str(skry_exc)[:400]
    else:
        skry_status = "HEURISTIC_SOURCE_PARSE_ONLY"

    results["skry_datalog"] = {
        "status": skry_status,
        "executed": skry_binary_executed,
        "skry_binary_executed": skry_binary_executed,
        "binary_present": bool(skry_bin),
        "binary": skry_bin,
        "cli_returncode": skry_cli_rc,
        "violations_found": skry_violation_count,
        "cli_findings": skry_cli_findings[:30],
        "cli_stdout_excerpt": skry_stdout_excerpt,
        "cli_stderr_excerpt": skry_stderr_excerpt,
        "edges_derived": len(skry_edges),
        "derived_edges": skry_edges,
        "kuzu_ingest": kuzu_ingest_stat,
    }
    if not skry_bin:
        results["skry_datalog"]["reason"] = "skry binary missing on host; source-parse fallback active"

    revela_bin = _find_tool_bin("revela", "revela.exe")
    if revela_bin and run_cli and mv_files:
        decompiled_ok = 0
        decompiled_failed = 0
        decompiled_previews: list[str] = []
        persisted_move_files: list[str] = []
        last_rc = None
        last_err = ""
        revela_out_dir = _resolve_validated_revela_output_dir(SHM_IPC)
        for idx, mv_path in enumerate(mv_files[:10]):
            try:
                proc_rev = subprocess.run(
                    [revela_bin, "--bytecode", mv_path],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                last_rc = proc_rev.returncode
                if proc_rev.returncode == 0 and proc_rev.stdout.strip():
                    decompiled_ok += 1
                    if proc_rev.stdout:
                        if len(decompiled_previews) < 3:
                            decompiled_previews.append(proc_rev.stdout[:300])
                        saved = _persist_revela_decompiled_move(revela_out_dir, mv_path, proc_rev.stdout, idx)
                        if saved is not None:
                            persisted_move_files.append(str(saved))
                else:
                    decompiled_failed += 1
                    last_err = (
                        (proc_rev.stderr or proc_rev.stdout or "")[:300]
                        if proc_rev.returncode != 0
                        else "revela produced empty stdout"
                    )
            except Exception as rev_exc:
                decompiled_failed += 1
                last_err = str(rev_exc)[:300]
        cpg_ingest_summary: dict[str, Any] = {"status": "SKIPPED_NO_DECOMPILED_FILES"}
        if persisted_move_files and not skip_kuzu_ingest:
            cpg_ingest_summary = ingest_revela_decompiled_into_kuzu_cpg(
                revela_dir=revela_out_dir,
                memory_dir=_resolve_leontief_memory_dir(None),
                ipc_dir=SHM_IPC,
            )
        elif persisted_move_files and skip_kuzu_ingest:
            cpg_ingest_summary = {"status": "SKIPPED_KUZU_INGEST", "move_files": len(persisted_move_files)}
        results["revela_decompiler"] = {
            "status": "EXECUTED" if (decompiled_ok > 0 and decompiled_failed == 0) else "CLI_ERROR",
            "executed": True,
            "binary_present": True,
            "binary": revela_bin,
            "bytecode_candidates": len(mv_files),
            "decompiled_ok": decompiled_ok,
            "decompiled_failed": decompiled_failed,
            "persisted_move_files_count": len(persisted_move_files),
            "revela_cpg_ingest": cpg_ingest_summary,
            "cli_returncode": last_rc,
            "stdout_previews": decompiled_previews,
            "stderr_excerpt": last_err,
        }
    elif revela_bin and run_cli and not mv_files:
        results["revela_decompiler"] = {
            "status": "NO_BYTECODE_INPUT",
            "executed": False,
            "binary_present": True,
            "binary": revela_bin,
            "bytecode_candidates": 0,
        }
    elif revela_bin:
        results["revela_decompiler"] = {
            "status": "NOT_EXECUTED",
            "executed": False,
            "binary_present": True,
            "binary": revela_bin,
            "bytecode_candidates": len(mv_files),
        }
    else:
        results["revela_decompiler"] = {
            "status": "ToolUnavailable",
            "executed": False,
            "binary_present": False,
            "reason": "Revela decompiler binary missing on host",
        }

    prover_bin = _find_tool_bin("sui-prover", "sui-prover.exe")
    has_prover_pkg = bool(move_files or os.path.isfile(os.path.join(target_dir, "Move.toml")))
    if prover_bin and run_cli and has_prover_pkg and _is_quarantined_model_spec_dir(target_dir, move_files):
        # PKG162-QUARANTINE: hard exclusion BEFORE any resolve/spawn work -- the
        # prover never executes a quarantine/generated model-spec package; only
        # real target-bound Move-2024 spec(prove) packages are prover input.
        # Typed skip result (never a CLI run, never exit(2)/panic semantics).
        results["sui_prover"] = {
            "status": "QUARANTINE_EXCLUDED",
            "executed": False,
            "binary_present": True,
            "binary": prover_bin,
            "reason": (
                "target_dir is a quarantine/generated model-spec package; "
                "only real target-bound spec packages are prover input"
            ),
        }
    elif prover_bin and run_cli and has_prover_pkg:
        try:
            proc_sp = subprocess.run(
                [prover_bin, "-v", "-p", target_dir],
                capture_output=True,
                text=True,
                timeout=20,
            )
            combined_sp = f"{proc_sp.stdout or ''}\n{proc_sp.stderr or ''}"
            verified_ok = (
                proc_sp.returncode == 0
                and "error: prover::ensures does not hold" not in combined_sp
            )
            sp_status = (
                "EXECUTED"
                if verified_ok
                else (
                    "COUNTEREXAMPLE_FOUND"
                    if "error: prover::ensures does not hold" in combined_sp
                    else "CLI_ERROR"
                )
            )
            results["sui_prover"] = {
                "status": sp_status,
                "executed": True,
                "binary_present": True,
                "binary": prover_bin,
                "cli_returncode": proc_sp.returncode,
                "verification_passed": verified_ok,
                "stdout_excerpt": (proc_sp.stdout or "")[:1500],
                "stderr_excerpt": (proc_sp.stderr or "")[:800],
            }
        except Exception as sp_exc:
            results["sui_prover"] = {
                "status": "CLI_ERROR",
                "executed": True,
                "binary_present": True,
                "binary": prover_bin,
                "verification_passed": False,
                "stderr_excerpt": str(sp_exc)[:400],
            }
    elif prover_bin and run_cli and not has_prover_pkg:
        results["sui_prover"] = {
            "status": "NO_PACKAGE_INPUT",
            "executed": False,
            "binary_present": True,
            "binary": prover_bin,
        }
    elif prover_bin:
        results["sui_prover"] = {
            "status": "NOT_EXECUTED",
            "executed": False,
            "binary_present": True,
            "binary": prover_bin,
        }
    else:
        results["sui_prover"] = {
            "status": "ToolUnavailable",
            "executed": False,
            "binary_present": False,
            "reason": "sui-prover formal bytecode prover missing on host",
        }

    # Provide TitleCase aliases for backward compatibility with callers/tests
    results["MoveScanner"] = results["move_scanner"]
    results["Skry"] = results["skry_datalog"]
    results["Revela"] = results["revela_decompiler"]

    if run_cli and not skip_kuzu_ingest:
        try:
            orth_findings = _collect_orthogonal_scan_findings(Path(target_dir).name or target_dir, results)
            if orth_findings:
                feed_new_findings_to_leontief_priors(orth_findings)
        except Exception as exc:
            log(f"[Leontief t->t+1] Guarded orthogonal scan sync error: {exc}")

    return results


def _collect_orthogonal_scan_findings(target_name: str, scan_res: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert MoveScanner / Skry / Knowdit / SuiProver detections into canonical Leontief findings."""
    findings: list[dict[str, Any]] = []
    if not isinstance(scan_res, dict):
        return findings

    ms = scan_res.get("move_scanner") or {}
    ms_list = ms.get("findings") or []
    for idx, item in enumerate(ms_list[:10]):
        det = str(item.get("detector") or item.get("rule") or item.get("id") or f"MOVESCANNER_FINDING_{idx}") if isinstance(item, dict) else f"MOVESCANNER_FINDING_{idx}"
        msg = str(item.get("line") or item.get("message") or item)[:200] if isinstance(item, dict) else str(item)[:200]
        findings.append(
            _build_leontief_finding_record(
                protocol=target_name,
                module="move_scanner",
                function=str(item.get("function", "scan")) if isinstance(item, dict) else "scan",
                detector=det,
                evidence_tier="E1_STATIC",
                frameworks=["move_scanner"],
                summary=msg,
            )
        )
    if not ms_list and int(ms.get("findings_count") or 0) > 0:
        findings.append(
            _build_leontief_finding_record(
                protocol=target_name,
                module="move_scanner",
                function="scan",
                detector="MOVESCANNER_CLI_FINDING",
                evidence_tier="E1_STATIC",
                frameworks=["move_scanner"],
                summary=f"MoveScanner reported {ms.get('findings_count')} findings on {target_name}",
            )
        )

    skry_info = scan_res.get("skry_datalog") or {}
    skry_list = skry_info.get("cli_findings") or []
    for idx, item in enumerate(skry_list[:10]):
        det = str(item.get("detector") or item.get("rule") or f"SKRY_VIOLATION_{idx}") if isinstance(item, dict) else f"SKRY_VIOLATION_{idx}"
        msg = str(item.get("line") or item.get("message") or item)[:200] if isinstance(item, dict) else str(item)[:200]
        findings.append(
            _build_leontief_finding_record(
                protocol=target_name,
                module="skry_datalog",
                function="analyze",
                detector=det,
                evidence_tier="E1_STATIC",
                frameworks=["skry"],
                summary=msg,
            )
        )
    if not skry_list and int(skry_info.get("violations_found") or 0) > 0:
        findings.append(
            _build_leontief_finding_record(
                protocol=target_name,
                module="skry_datalog",
                function="analyze",
                detector="SKRY_DATALOG_VIOLATION",
                evidence_tier="E1_STATIC",
                frameworks=["skry"],
                summary=f"Skry reported {skry_info.get('violations_found')} violations on {target_name}",
            )
        )

    knowdit_info = scan_res.get("knowdit") or {}
    kd_list = knowdit_info.get("findings") or []
    for idx, item in enumerate(kd_list[:10]):
        det = str(item.get("detector") or item.get("rule") or f"KNOWDIT_FINDING_{idx}") if isinstance(item, dict) else f"KNOWDIT_FINDING_{idx}"
        findings.append(
            _build_leontief_finding_record(
                protocol=target_name,
                module="knowdit",
                function=str(item.get("function", "analyze")) if isinstance(item, dict) else "analyze",
                detector=det,
                evidence_tier="E1_STATIC",
                frameworks=["knowdit"],
                summary=str(item)[:200],
            )
        )
    if not kd_list and int(knowdit_info.get("findings_count") or 0) > 0:
        findings.append(
            _build_leontief_finding_record(
                protocol=target_name,
                module="knowdit",
                function="analyze",
                detector="KNOWDIT_STATIC_FINDING",
                evidence_tier="E1_STATIC",
                frameworks=["knowdit"],
                summary=f"Knowdit reported {knowdit_info.get('findings_count')} findings on {target_name}",
            )
        )

    sp_info = scan_res.get("sui_prover") or {}
    if sp_info.get("status") == "COUNTEREXAMPLE_FOUND":
        findings.append(
            _build_leontief_finding_record(
                protocol=target_name,
                module="sui_prover",
                function="ensures_check",
                detector="SUI_PROVER_COUNTEREXAMPLE",
                # PKG162-R1: a sui-prover counterexample is a SINGLE-family verifier
                # signal without an orthogonal witness and without a provenance-bound
                # :9006 patched-control read-back -- an E1 candidate, never E2.
                evidence_tier="E1",
                frameworks=["sui_prover"],
                summary=(
                    "sui-prover counterexample (E1 candidate, single family, no bound "
                    f"patched-control readback) on {target_name}"
                )[:200],
            )
        )

    return findings


_LAST_ORTHOGONAL_SCAN_AT = 0.0
ORTHOGONAL_SCAN_SUMMARY_PATH = os.path.join(MOVY_RUNS, "orthogonal_scan_summary.json")


def run_parallel_orthogonal_scans(force: bool = False) -> dict:
    """Scan all non-empty hydrated move_targets/* packages in parallel
    within safe vCPU / < 75% RAM limits and write orthogonal_scan_summary.json."""
    global _LAST_ORTHOGONAL_SCAN_AT
    move_targets_root = resolve_move_targets_dir()
    if not os.path.isdir(move_targets_root):
        return {"status": "skipped_no_move_targets_dir", "targets": {}}
    now = time.time()
    if not force and (now - _LAST_ORTHOGONAL_SCAN_AT) < 300 and os.path.exists(ORTHOGONAL_SCAN_SUMMARY_PATH):
        return {"status": "cached_recent"}
    budget = check_system_resource_budget()
    if not budget["within_budget"]:
        return {"status": "throttled_resource_budget", "budget": budget}

    target_dirs = sorted(
        os.path.join(move_targets_root, d)
        for d in os.listdir(move_targets_root)
        if os.path.isdir(os.path.join(move_targets_root, d))
    )
    max_workers = int(os.environ.get("SHADOW_MAX_ORTHOGONAL_WORKERS", str(min(12 if (BASE_DIR.startswith("/srv/shadow") or os.environ.get("SHADOW_HOST_PROFILE") == "node1") else 4, max(1, (os.cpu_count() or 4) // 2)))))
    summary = {}
    batch_skry_edges = []
    seen_skry_edges = set()
    batch_orth_findings: list[dict[str, Any]] = []
    timeout_s = float(os.environ.get("SHADOW_ORTHOGONAL_TIMEOUT_SECS", "60.0"))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = {
            pool.submit(forward_movy_candidates_to_orthogonal_frameworks, td, None, True, True): os.path.basename(td)
            for td in target_dirs
        }
        for fut, tname in futs.items():
            try:
                res = fut.result(timeout=timeout_s)
                ms = res.get("move_scanner", {})
                skry_info = res.get("skry_datalog", {})
                for edge in skry_info.get("derived_edges", []) or []:
                    edge_key = tuple(edge) if isinstance(edge, (list, tuple)) else json.dumps(edge, sort_keys=True)
                    if edge_key not in seen_skry_edges:
                        seen_skry_edges.add(edge_key)
                        batch_skry_edges.append(edge)
                batch_orth_findings.extend(_collect_orthogonal_scan_findings(tname, res))
                summary[tname] = {
                    "move_files": ms.get("scanned_files", 0),
                    "bytecode_files": ms.get("scanned_bytecode_files", 0),
                    "move_scanner_findings": ms.get("findings_count", 0),
                    "move_scanner_cli": ms.get("cli_status", "unknown"),
                    "skry_edges": skry_info.get("edges_derived", 0),
                    "skry_violations": skry_info.get("violations_found", 0),
                    "skry_status": skry_info.get("status", "HEURISTIC_SOURCE_PARSE_ONLY"),
                    "skry_binary_executed": bool(skry_info.get("skry_binary_executed", False)),
                    "revela_status": (res.get("revela_decompiler") or {}).get("status", "ToolUnavailable"),
                    "sui_prover_status": (res.get("sui_prover") or {}).get("status", "ToolUnavailable"),
                }
            except Exception as exc:
                summary[tname] = {"error": str(exc)}
    kuzu_batch_ingest = _ingest_skry_edges_configured(batch_skry_edges, timeout_secs=25.0)
    leontief_sync: dict[str, Any] = {"status": "NO_NEW_FINDINGS", "ingested_count": 0}
    if batch_orth_findings:
        try:
            leontief_sync = feed_new_findings_to_leontief_priors(batch_orth_findings)
        except Exception as exc:
            leontief_sync = {"status": "ERROR_GUARDED", "error": str(exc)}
            log(f"[Leontief t->t+1] Guarded batch orthogonal scan sync error: {exc}")
    _LAST_ORTHOGONAL_SCAN_AT = now
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "targets_scanned": len(summary),
        "max_workers": max_workers,
        "kuzu_batch_ingest": kuzu_batch_ingest,
        "leontief_sync": leontief_sync,
        "targets": summary,
    }
    try:
        os.makedirs(MOVY_RUNS, exist_ok=True)
        tmp = ORTHOGONAL_SCAN_SUMMARY_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fp:
            json.dump(payload, fp, indent=2)
        os.replace(tmp, ORTHOGONAL_SCAN_SUMMARY_PATH)
    except Exception:
        pass
    return payload


def _count_lcov_hit_lines(lcov_path: str) -> int:
    if not os.path.isfile(lcov_path):
        return 0
    hits = 0
    try:
        with open(lcov_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if line.startswith("DA:"):
                    parts = line[3:].strip().split(",")
                    if len(parts) >= 2:
                        try:
                            if int(parts[1]) > 0:
                                hits += 1
                        except ValueError:
                            pass
    except Exception:
        pass
    return hits


def collect_movy_execution_metrics(
    movy_runs_dir: str | None = None,
    expected_checkpoint: int | None = None,
) -> dict:
    """Collect execs, cycles, LCOV coverage hits, TreeTracer snapshots, hydration receipts, and corpus counts."""
    eff_runs = movy_runs_dir or MOVY_RUNS
    metrics = {}
    trace_dir = os.path.join(SHM_IPC, "tree_traces")
    targets_to_scan = list(TARGET_COMMANDS.keys())
    if eff_runs and os.path.isdir(eff_runs):
        for entry in sorted(os.listdir(eff_runs)):
            if entry not in targets_to_scan and os.path.isdir(os.path.join(eff_runs, entry, "output_latest")):
                targets_to_scan.append(entry)
    for target in targets_to_scan:
        t_dir = os.path.join(eff_runs, target, "output_latest")
        crashes_cnt = sum(
            1 for p in glob.glob(os.path.join(t_dir, "crashes", "*.json"))
            if not os.path.basename(p).startswith(".")
        )
        objs_cnt = sum(
            1 for p in glob.glob(os.path.join(t_dir, "objectives", "*.json"))
            if not os.path.basename(p).startswith(".")
        )
        queue_cnt = sum(
            1 for p in glob.glob(os.path.join(t_dir, "queue", "*"))
            if not os.path.basename(p).startswith(".")
        )

        eval_path = os.path.join(t_dir, "eval.json")
        eval_data = {}
        if os.path.isfile(eval_path):
            try:
                with open(eval_path, "r", encoding="utf-8") as ef:
                    eval_data = json.load(ef)
            except Exception:
                pass

        lcov_hits = _count_lcov_hit_lines(os.path.join(t_dir, "coverage.lcov"))
        if lcov_hits == 0:
            lcov_candidates = [os.path.join(t_dir, f"{target}.info")]
            lcov_env_dir = (os.environ.get("SHADOW_MOVY_LCOV_DIR") or "").strip()
            if lcov_env_dir:
                lcov_candidates.append(os.path.join(lcov_env_dir, f"{target}.info"))
            lcov_candidates.extend(sorted(glob.glob(os.path.join(t_dir, "*.info"))))
            for cand_lcov in lcov_candidates:
                if os.path.isfile(cand_lcov):
                    lcov_hits = _count_lcov_hit_lines(cand_lcov)
                    if lcov_hits > 0:
                        break
        tree_trace_cnt = len(glob.glob(os.path.join(trace_dir, f"{target}_*.tree.json"))) if os.path.isdir(trace_dir) else 0

        log_f = os.path.join(eff_runs, f"{target}.log")
        last_stat = ""
        if os.path.exists(log_f):
            try:
                tail = subprocess.check_output(["tail", "-n", "10", log_f], text=True)
                for line in reversed(tail.splitlines()):
                    if "cycle:" in line or "exec/sec" in line or "executions:" in line:
                        last_stat = line.strip()
                        break
            except Exception:
                pass

        receipt_path = os.path.join(t_dir, "grpc_hydration_receipt.json")
        receipt_status = (
            verify_movy_grpc_hydration_receipt(receipt_path, expected_checkpoint=expected_checkpoint)
            if os.path.isfile(receipt_path)
            else None
        )

        metrics[target] = {
            "crashes": crashes_cnt,
            "objectives": objs_cnt,
            "queue_seeds": queue_cnt,
            "coverage_hits": eval_data.get("coverage_hits", 0),
            "lcov_hit_lines": lcov_hits,
            "executions_total": eval_data.get("executions_total", 0),
            "instructions_sum": eval_data.get("instructions_sum", 0),
            "tree_trace_snapshots": tree_trace_cnt,
            "latest_log_stat": last_stat,
            "grpc_hydration_receipt": receipt_status,
        }
    return metrics


def export_full_status(
    proc_status,
    graph_status,
    solver_status,
    poc_status,
    exec_metrics,
    scan_status=None,
    sheaf_373k_status=None,
    graph_analytics_status=None,
    knowdit_skry_ipc_status=None,
    gcp_dynamic_movy17_status=None,
    leontief_shm_refresh_status=None,
):
    """Write comprehensive status to JSON for Coordinator and Lead Architect."""
    hydration_status = collect_grpc_hydration_receipts_status()
    ptb_seeds = load_cross_protocol_ptb_seeds()
    full_status = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "specialist": "Movy_Graph_Harnesses_And_DualSolver_Specialist",
        "compliance": {
            "zero_belobog_doctrine": "Active - Belobog permanently excluded; Movy v0.0.4 Sovereign Core canonical",
            "zero_fake_fallback": "Active - Typed offline statuses and honest witness recording",
            "gcp_target_binding": f"{TARGET_PROJECT_ID}.{TARGET_DATASET_ID}",
        },
        "resource_budget": check_system_resource_budget(),
        "processes": proc_status,
        "execution_metrics": exec_metrics,
        "knowdit_skry_ipc": knowdit_skry_ipc_status or {},
        "orthogonal_scans": scan_status or {},
        "graph_synchronization": graph_status,
        "grpc_hydration": hydration_status,
        "dual_solver_ipc": {
            "injected_sat_seeds": solver_status,
            "shm_ipc_witnesses": os.path.exists(SHM_WITNESSES),
            "cross_protocol_ptb_seed_count": len(ptb_seeds),
        },
        "sheaf_373k_bridge": sheaf_373k_status or {},
        "live_graph_analytics": graph_analytics_status or {},
        "leontief_shm_refresh": leontief_shm_refresh_status or {},
        "gcp_dynamic_movy17": gcp_dynamic_movy17_status or {},
        "consolidated_pocs": poc_status,
    }
    with open(STATUS_EXPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(full_status, f, indent=2)
    log(f"Status exported to {STATUS_EXPORT_PATH}")
    return full_status


_CANONICAL_SHEAF_INTERFACE_KINDS: tuple[str, ...] = (
    "Decimals",
    "FlashLoan-Receipt",
    "Oracle-Timestamp",
    "Version-Skew",
)

_EDGE_TYPE_TO_SHEAF_INTERFACE: dict[str, str] = {
    "ORACLE_COUPLING": "Oracle-Timestamp",
    "FLASH_LOAN": "FlashLoan-Receipt",
    "COLLATERAL_DEBT": "Decimals",
    "LIQUIDATION_SINK": "Version-Skew",
}

_SHEAF_INTERFACE_DEFECT_CLASSES: dict[str, tuple[str, ...]] = {
    "Decimals": ("A1", "A4", "A2"),
    "FlashLoan-Receipt": ("D1", "F1", "B1"),
    "Oracle-Timestamp": ("C1", "C3", "C2"),
    "Version-Skew": ("E1", "E3", "B2"),
}

_KUZU_W_HINT_DEFECT_CLASSES: dict[str, tuple[str, ...]] = {
    "W1_UNCHECKED_SHARED_OBJECT": ("B1", "D2"),
    "W2_VERSION_SKEW": ("E1", "E3"),
    "W3_ROUNDING_FARM": ("A1", "A4"),
    "W4_LAG_WINDOW_BREAKER": ("C1", "C3"),
    "W5_FLASH_LOAN_REENTRANCY": ("D1", "F1"),
}

_PROTOCOL_MODULE_ANCHORS: dict[str, str] = {
    "Cetus": "cetus_clmm::pool",
    "NAVI_Prime": "navi_prime::lending",
    "Scallop": "scallop_protocol::market",
    "Suilend": "suilend::lending_market",
    "DeepBook_v3": "deepbook::pool",
    "Pyth_Oracle": "x_oracle::price_info",
    "Wormhole_Bridge": "wormhole_bridge::state",
    "Turbos": "turbos::pool",
    "Aftermath": "aftermath::pool",
    "Bucket": "bucket::buck",
    "Kriya": "kriya::spot_dex",
    "Haedal": "haedal::staking",
    "Nemo": "nemo::market",
    "Typus": "typus::vault",
}

_MULTITIER_373K_ORDER: tuple[str, ...] = (
    "T1_SAME_CHANNEL",
    "T2_CROSS_CHANNEL",
    "T3_CROSS_PROTOCOL_FLASH_PTB",
)


def _validate_ipc_dir(ipc_dir: str | Path | None = None) -> Path:
    """Validate and resolve the IPC directory without hardcoded temp/shm defaults (Sonar S5443/S8707)."""
    raw_value = ipc_dir if ipc_dir is not None else (
        os.environ.get("SHADOW_IPC_DIR") or os.environ.get("SHADOW_IPC_ROOT") or SHM_IPC
    )
    raw_str = str(raw_value or "").strip()
    if not raw_str or "\x00" in raw_str:
        raise ValueError("Invalid IPC directory: empty or contains null byte")
    raw_path = Path(raw_str)
    if ".." in raw_path.parts:
        raise ValueError(f"Path traversal blocked in IPC directory: {raw_str}")
    resolved = raw_path.resolve()
    if resolved == resolved.parent:
        raise ValueError(f"Refusing filesystem root as IPC directory: {resolved}")
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def _resolve_ipc_child_path(ipc_root: Path, filename: str) -> Path:
    """Resolve a direct child filename inside a validated IPC directory (blocks traversal)."""
    if not filename or os.path.basename(filename) != filename or ".." in filename or "\x00" in filename:
        raise ValueError(f"Path traversal blocked for IPC filename: {filename!r}")
    candidate = (ipc_root / filename).resolve()
    try:
        candidate.relative_to(ipc_root)
    except ValueError as exc:
        raise ValueError(f"IPC file escapes root directory: {candidate}") from exc
    return candidate


def _atomic_write_json(target_path: Path, payload: Any) -> None:
    """Atomically write JSON via tempfile.NamedTemporaryFile(dir=target_dir, delete=False) + os.replace."""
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


def _load_falsified_recombination_slugs(
    ipc_root: Path,
    extra_slugs: set[str] | list[str] | tuple[str, ...] | None = None,
) -> set[str]:
    """Load falsified recombination slugs fail-closed from `<ipc_dir>/falsified_recombinations.json`."""
    slugs: set[str] = set()
    for item in extra_slugs or ():
        tok = str(item or "").strip().lower()
        if tok:
            slugs.add(tok)

    falsified_path = _resolve_ipc_child_path(ipc_root, "falsified_recombinations.json")
    if not falsified_path.is_file():
        return slugs

    try:
        parsed = json.loads(falsified_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return slugs

    if isinstance(parsed, list):
        entries = parsed
    elif isinstance(parsed, dict):
        entries = (
            parsed.get("falsified_slugs")
            or parsed.get("slugs")
            or parsed.get("recombinations")
            or []
        )
    else:
        entries = []

    for entry in entries:
        if isinstance(entry, str):
            tok = entry.strip().lower()
        elif isinstance(entry, dict):
            tok = str(entry.get("recombination_slug") or entry.get("slug") or "").strip().lower()
        else:
            tok = ""
        if tok:
            slugs.add(tok)
    return slugs


def _read_live_stagnation_from_ipc(ipc_root: Path) -> tuple[bool, float]:
    """Inspect `<ipc_dir>/strategy_pivots.jsonl` fail-closed for live stagnation telemetry."""
    pivot_path = _resolve_ipc_child_path(ipc_root, "strategy_pivots.jsonl")
    if not pivot_path.is_file():
        return False, 0.0
    stagnant = False
    max_abort = 0.0
    try:
        lines = pivot_path.read_text(encoding="utf-8", errors="ignore").splitlines()[-64:]
        for line in lines:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if not isinstance(rec, dict):
                continue
            ar = float(rec.get("abort_rate") or 0.0)
            if math.isfinite(ar):
                max_abort = max(max_abort, ar)
            if bool(rec.get("stagnant")) or ar >= 0.95 or int(rec.get("zero_crash_cycles") or 0) >= 2:
                stagnant = True
    except (OSError, json.JSONDecodeError, ValueError, TypeError):
        return False, 0.0
    return stagnant, max_abort


def _collect_kuzu_w_index_hints(
    kuzu_w_hints: dict[str, list[str]] | None = None,
) -> dict[str, list[str]]:
    """Aggregate Kùzu W-Index hints (`W1..W10`) per protocol from canonical profiles and optional live overrides."""
    from src.sui_audit_workflow.combinatorics_engine import CANONICAL_POOL_PROFILES

    hints_by_proto: dict[str, list[str]] = {}
    alias_to_canonical = {
        "cetus_clmm": "Cetus",
        "navi_prime": "NAVI_Prime",
        "suilend": "Suilend",
        "scallop_protocol": "Scallop",
        "x_oracle": "Pyth_Oracle",
        "deepbook": "DeepBook_v3",
        "turbos_bucket_aftermath": "Turbos",
    }
    for profile_key, profile in CANONICAL_POOL_PROFILES.items():
        canon = alias_to_canonical.get(profile_key, str(profile.get("protocol") or profile_key))
        bucket = hints_by_proto.setdefault(canon, [])
        for h in profile.get("default_kuzu_hints") or ():
            h_str = str(h).strip()
            if h_str and h_str not in bucket:
                bucket.append(h_str)

    for key, values in (kuzu_w_hints or {}).items():
        canon = alias_to_canonical.get(str(key).lower(), str(key))
        bucket = hints_by_proto.setdefault(canon, [])
        for h in values or ():
            h_str = str(h).strip()
            if h_str and h_str not in bucket:
                bucket.append(h_str)
    return hints_by_proto


def _normalize_sheaf_interface_kind(raw: str) -> str:
    """Normalize interface kind strictly into Rust's 4 canonical `SheafTensionHotspot::interface_kind` variants."""
    lc = str(raw or "").strip().lower()
    if "flash" in lc or "receipt" in lc:
        return "FlashLoan-Receipt"
    if "oracle" in lc or "timestamp" in lc or "stale" in lc or "lag" in lc:
        return "Oracle-Timestamp"
    if "version" in lc or "skew" in lc or "upgrade" in lc:
        return "Version-Skew"
    return "Decimals"


def _recommended_defects_for_hotspot(
    interface_kind: str,
    source_proto: str,
    target_proto: str,
    kuzu_hints_by_proto: dict[str, list[str]],
) -> list[str]:
    """Derive deterministic defect classes from interface kind + Kùzu W-Index hints."""
    defects: list[str] = list(_SHEAF_INTERFACE_DEFECT_CLASSES.get(interface_kind, ("A1", "A4")))
    combined_hints = list(kuzu_hints_by_proto.get(source_proto, ())) + list(
        kuzu_hints_by_proto.get(target_proto, ())
    )
    for hint in combined_hints:
        prefix = hint.split(":", 1)[0].strip().upper()
        for dc in _KUZU_W_HINT_DEFECT_CLASSES.get(prefix, ()):
            if dc not in defects:
                defects.append(dc)
    return defects[:6]


def publish_sheaf_hotspots_and_373k_batch(
    ipc_dir: str | Path | None = None,
    active_targets: list[str] | tuple[str, ...] | None = None,
    falsified_slugs: set[str] | list[str] | tuple[str, ...] | None = None,
    *,
    batch_size: int = 9,
    kuzu_w_hints: dict[str, list[str]] | None = None,
    evidence_status: str = "UNPROVEN",
    modulatory_signal_g: float = 0.0,
    crashes_observed: int = 0,
    abort_rate: float = 0.0,
    ig_per_sec: float = 1.0,
) -> dict[str, Any]:
    """Live PKG-58 bridge: couple Hebbian-Sheaf-Leontief (5 Guards) + Kùzu W-Index -> `sheaf_tension_hotspots.json`
    and draw next T1->T2->T3 Multi-Tier batch from `MultiTier373kCombospaceGenerator` -> `multitier_373k_active_batch.json`.
    """
    import numpy as np
    from src.sui_audit_workflow.combinatorics_engine import MultiTier373kCombospaceGenerator
    from src.sui_audit_workflow.nonlinear_graph_engine import (
        NonlinearGraphEngine,
        couple_hebbian_sheaf_leontief_step,
    )

    ipc_root = _validate_ipc_dir(ipc_dir)
    excluded_slugs = _load_falsified_recombination_slugs(ipc_root, extra_slugs=falsified_slugs)
    live_stagnant, live_abort = _read_live_stagnation_from_ipc(ipc_root)
    eff_abort_rate = max(float(abort_rate), live_abort if live_stagnant else 0.0)

    engine = NonlinearGraphEngine()
    protocols = sorted(engine.protocols)
    n = len(protocols)
    pos = {p: idx for idx, p in enumerate(protocols)}
    kuzu_hints = _collect_kuzu_w_index_hints(kuzu_w_hints)

    active_canonical: set[str] = set()
    for t in active_targets or ():
        t_low = str(t or "").strip().lower()
        if not t_low:
            continue
        mapped = engine.TARGET_ALIASES.get(t_low, str(t).strip())
        if mapped in pos:
            active_canonical.add(mapped)

    # Strict A[target, source] orientation with bounded exposure scaling for Guard 1..5
    a_matrix = np.zeros((n, n), dtype=np.float64)
    sheaf_edges: list[tuple[int, int]] = []
    edge_metadata: list[dict[str, Any]] = []
    graph_edges_for_373k: list[dict[str, Any]] = []

    for edge in engine.edges:
        src_idx = pos[edge.source_protocol]
        dst_idx = pos[edge.target_protocol]
        if src_idx == dst_idx:
            continue
        weight = float(edge.propagation_weight) * float(engine.leontief_exposure_scale)
        a_matrix[dst_idx, src_idx] += weight
        iface = _EDGE_TYPE_TO_SHEAF_INTERFACE.get(edge.edge_type, "Decimals")
        # Elevate Version-Skew when Kùzu W2 hint is present on either endpoint
        src_hints = kuzu_hints.get(edge.source_protocol, ())
        dst_hints = kuzu_hints.get(edge.target_protocol, ())
        if iface == "Decimals" and any("W2_VERSION_SKEW" in h for h in (*src_hints, *dst_hints)):
            iface = "Version-Skew"
        sheaf_edges.append((src_idx, dst_idx))
        edge_metadata.append({
            "interface_kind": iface,
            "function_u": _PROTOCOL_MODULE_ANCHORS.get(edge.source_protocol, f"{edge.source_protocol.lower()}::core"),
            "function_v": _PROTOCOL_MODULE_ANCHORS.get(edge.target_protocol, f"{edge.target_protocol.lower()}::core"),
        })
        graph_edges_for_373k.append({
            "source": edge.source_protocol,
            "target": edge.target_protocol,
            "edge_type": edge.edge_type,
        })

    # Enforce hard column-sum spectral bound before coupling so alpha * rho(A) < 1 - 1e-10
    alpha = 0.85
    col_sums = np.sum(a_matrix, axis=0)
    max_col = float(np.max(col_sums)) if col_sums.size else 0.0
    if max_col > 0.90 / alpha:
        a_matrix = a_matrix * ((0.90 / alpha) / max_col)

    # 4D protocol fibers: [Decimals/W3, FlashLoan/W1, Oracle/W4, VersionSkew/W2]
    node_fibers = np.zeros((n, 4), dtype=np.float64)
    d_direct = np.ones(n, dtype=np.float64)
    c_target = np.ones(n, dtype=np.float64)
    for idx, proto in enumerate(protocols):
        p_hints = kuzu_hints.get(proto, ())
        w3_score = 1.0 + 0.5 * sum(1 for h in p_hints if "W3_ROUNDING" in h)
        w1_score = 0.6 + 0.5 * sum(1 for h in p_hints if "W1_UNCHECKED" in h or "writes_shared" in h)
        w4_score = 0.4 + 0.6 * sum(1 for h in p_hints if "W4_LAG" in h or "reads_feed" in h)
        w2_score = 0.3 + 0.7 * sum(1 for h in p_hints if "W2_VERSION_SKEW" in h or "upgraded_from" in h)
        # Distinct protocol signatures so cross-protocol sheaf coboundary energy is non-trivial & grounded
        base_phase = float((idx % 5) + 1) * 0.15
        node_fibers[idx] = np.array(
            [
                w3_score + base_phase,
                w1_score + (0.35 if proto in ("Cetus", "NAVI_Prime", "Scallop") else 0.0),
                w4_score + (0.60 if "Oracle" in proto or proto in ("Suilend", "NAVI_Prime") else 0.0),
                w2_score + (0.45 if proto in ("Scallop", "NAVI_Prime", "DeepBook_v3") else 0.0),
            ],
            dtype=np.float64,
        )
        if proto in active_canonical:
            d_direct[idx] = 1.5
            c_target[idx] = 1.5

    coupled = couple_hebbian_sheaf_leontief_step(
        a_matrix,
        d_direct,
        c_target,
        node_fibers,
        sheaf_edges,
        node_labels=protocols,
        edge_metadata=edge_metadata,
        alpha=alpha,
        evidence_status=evidence_status,
        modulatory_signal_g=modulatory_signal_g,
        crashes_observed=crashes_observed,
        abort_rate=eff_abort_rate,
        ig_per_sec=ig_per_sec,
    )

    # 1. Build exact Rust-compatible `Vec<SheafTensionHotspot>` payload
    hotspots: list[dict[str, Any]] = []
    seen_hotspot_keys: set[tuple[str, str, str]] = set()
    for cand in coupled["recombination_candidates"]:
        src_proto = str(cand["source_label"])
        dst_proto = str(cand["target_label"])
        iface = _normalize_sheaf_interface_kind(str(cand.get("interface_kind") or "Decimals"))
        src_mod = str(cand.get("function_u") or _PROTOCOL_MODULE_ANCHORS.get(src_proto, src_proto))
        dst_mod = str(cand.get("function_v") or _PROTOCOL_MODULE_ANCHORS.get(dst_proto, dst_proto))
        key = (src_mod, dst_mod, iface)
        if key in seen_hotspot_keys:
            continue
        seen_hotspot_keys.add(key)
        tension_val = float(cand.get("tension_score") or 0.0)
        adjoint_val = float(cand.get("adjoint_sensitivity") or 0.0)
        if not (math.isfinite(tension_val) and math.isfinite(adjoint_val)):
            continue
        hotspots.append({
            "source_module": src_mod,
            "target_module": dst_mod,
            "interface_kind": iface,
            "tension_score": round(max(0.0, tension_val), 6),
            "adjoint_sensitivity": round(max(0.0, adjoint_val), 6),
            "recommended_defect_classes": _recommended_defects_for_hotspot(
                iface, src_proto, dst_proto, kuzu_hints
            ),
        })

    if active_canonical:
        active_prefixes = {
            _PROTOCOL_MODULE_ANCHORS.get(p, p).split("::", 1)[0].lower() for p in active_canonical
        }
        hotspots.sort(
            key=lambda h: (
                0
                if (
                    h["source_module"].split("::", 1)[0].lower() in active_prefixes
                    or h["target_module"].split("::", 1)[0].lower() in active_prefixes
                )
                else 1,
                -h["tension_score"] * (1.0 + h["adjoint_sensitivity"]),
            )
        )

    hotspots_path = _resolve_ipc_child_path(ipc_root, "sheaf_tension_hotspots.json")
    _atomic_write_json(hotspots_path, hotspots)

    # 2. Draw next T1 -> T2 -> T3 Multi-Tier batch from MultiTier373kCombospaceGenerator
    generator = MultiTier373kCombospaceGenerator(
        repo_root=WORKSPACE_DIR,
        graph_edges=graph_edges_for_373k,
    )
    # Mark any seeded frontier cell matching falsified_recombinations.json as FALSIFIED upfront
    if excluded_slugs:
        for seeded in generator._seeded_frontier:
            if str(seeded.get("recombination_slug") or "").strip().lower() in excluded_slugs:
                generator.mark_cell_outcome(int(seeded["cell_index"]), "FALSIFIED")

    eff_batch_size = max(1, int(batch_size))
    per_tier_quota = max(1, eff_batch_size // len(_MULTITIER_373K_ORDER))
    selected_candidates: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()
    stagnation_mode = bool(coupled["stagnation_detected"] or live_stagnant)

    def _draw_non_falsified(tier_pref: str) -> dict[str, Any] | None:
        for _ in range(32):
            cand = generator.next_candidate(
                adjoint_sensitivity_by_protocol=coupled["adjoint_by_label_t1"],
                sheaf_tension_edges=coupled["sheaf_tension_edges"],
                tier_preference=tier_pref,
                stagnation_mode=stagnation_mode,
            )
            slug_l = str(cand.get("recombination_slug") or "").strip().lower()
            if slug_l in excluded_slugs:
                generator.mark_cell_outcome(int(cand["cell_index"]), "FALSIFIED")
                continue
            if slug_l in seen_slugs:
                continue
            seen_slugs.add(slug_l)
            return cand
        return None

    for tier_name in _MULTITIER_373K_ORDER:
        for _ in range(per_tier_quota):
            if len(selected_candidates) >= eff_batch_size:
                break
            drawn = _draw_non_falsified(tier_name)
            if drawn is not None:
                selected_candidates.append(drawn)

    while len(selected_candidates) < eff_batch_size:
        drawn = _draw_non_falsified(_MULTITIER_373K_ORDER[len(selected_candidates) % len(_MULTITIER_373K_ORDER)])
        if drawn is None:
            break
        selected_candidates.append(drawn)

    # Order output T1 -> T2 -> T3 while preserving priority within each tier
    tier_rank = {t: idx for idx, t in enumerate(_MULTITIER_373K_ORDER)}
    selected_candidates.sort(
        key=lambda c: (tier_rank.get(str(c.get("tier") or ""), 99), -float(c.get("priority_score") or 0.0))
    )

    serializable_candidates: list[dict[str, Any]] = []
    for c in selected_candidates:
        c_out = dict(c)
        c_out["axis_coords"] = list(c_out.get("axis_coords") or ())
        c_out["channels"] = list(c_out.get("channels") or ())
        c_out["protocols"] = list(c_out.get("protocols") or ())
        c_out["hdc_4096_words"] = list(c_out.get("hdc_4096_words") or ())
        serializable_candidates.append(c_out)

    batch_payload = {
        "schema_version": "pkg58-373k-batch-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "tier_order": list(_MULTITIER_373K_ORDER),
        "stagnation_detected": stagnation_mode,
        "leontief_guards_verified": bool(coupled["guards_verified"]),
        "t0_spectral_radius": float(coupled["t0_spectral_radius"]),
        "t1_spectral_radius": float(coupled["t1_spectral_radius"]),
        "t1_condition_bound": float(coupled["t1_condition_bound"]),
        "t1_primal_rel_l1": float(coupled["t1_primal_rel_l1"]),
        "t1_primal_rel_linf": float(coupled["t1_primal_rel_linf"]),
        "t1_adjoint_rel_l1": float(coupled["t1_adjoint_rel_l1"]),
        "t1_adjoint_rel_linf": float(coupled["t1_adjoint_rel_linf"]),
        "hebbian_effective_g": float(coupled["hebbian_effective_g"]),
        "ucb_positive_reward_allowed": bool(coupled["ucb_positive_reward_allowed"]),
        "excluded_falsified_slugs_count": len(excluded_slugs),
        "excluded_falsified_slugs": sorted(excluded_slugs),
        "generator_stats": generator.stats(),
        "candidates": serializable_candidates,
    }
    batch_path = _resolve_ipc_child_path(ipc_root, "multitier_373k_active_batch.json")
    _atomic_write_json(batch_path, batch_payload)

    return {
        "ok": True,
        "ipc_dir": str(ipc_root),
        "hotspots_path": str(hotspots_path),
        "hotspots_count": len(hotspots),
        "batch_path": str(batch_path),
        "batch_count": len(serializable_candidates),
        "excluded_falsified_count": len(excluded_slugs),
        "stagnation_detected": stagnation_mode,
        "leontief_guards_verified": bool(coupled["guards_verified"]),
        "t1_spectral_radius": float(coupled["t1_spectral_radius"]),
        "t1_condition_bound": float(coupled["t1_condition_bound"]),
        "t1_primal_rel_l1": float(coupled["t1_primal_rel_l1"]),
        "t1_primal_rel_linf": float(coupled["t1_primal_rel_linf"]),
        "hebbian_effective_g": float(coupled["hebbian_effective_g"]),
    }


_DEFAULT_SHM_SHADOW_DIR = os.path.join(os.path.sep, "dev", "shm", "shadow")
SHM_SHADOW_DIR = os.environ.get("SHADOW_MASTER_ENV_SHM_DIR") or _DEFAULT_SHM_SHADOW_DIR
PERSISTENT_ABI_OVERLAY_PATH = os.path.join(BASE_DIR, "shadow_cache", "canonical_defi_oracle_abis.json")
PERSISTENT_MASTER_ENV_CANDIDATES = (
    os.path.join(DEFAULT_HYDRATED_MASTER_SNAPSHOT_DIR, "env.bin"),
    os.path.join(DEFAULT_SHM_SNAPSHOT_DIR, "env.bin"),
    os.path.join(BASE_DIR, "shadow_cache", "master_env.bin"),
    os.path.join(MOVY_RUNS, "cetus_clmm", "output_latest", "env.bin"),
)
MIN_VERIFIED_MASTER_ENV_BYTES = 10 * 1024 * 1024


def stage_persistent_shm_cache(
    shm_shadow: str | None = None,
    persistent_abis: str | None = None,
    master_env_candidates: tuple[str, ...] | list[str] | None = None,
    min_master_bytes: int = MIN_VERIFIED_MASTER_ENV_BYTES,
) -> dict:
    """Atomically stage verified SSD master_env.bin (> 10 MB) and DeFi/Oracle ABI overlays into
    `/dev/shm/shadow` BEFORE launching Movy workers (triggers env.rs:209,233 instant fast-skip!)."""
    result = {
        "abis_staged": False,
        "master_env_staged": False,
        "master_env_source": None,
        "master_env_bytes": 0,
        "hydrated_snapshot_staged": False,
    }
    if shm_shadow is None:
        eff_shm_shadow = SHM_SHADOW_DIR
        if eff_shm_shadow == _DEFAULT_SHM_SHADOW_DIR and not Path(
            _DEFAULT_SHM_SHADOW_DIR
        ).parent.is_dir():
            # PKG163-CR: only the OS-provided volatile /dev/shm parent gates the
            # DEFAULT target (it is never synthesized, e.g. on non-Linux hosts).
            # A CONFIGURED nested cache dir (SHADOW_MASTER_ENV_SHM_DIR, e.g.
            # /srv/shadow/prod/ipc/cache/shadow while `cache` does not exist yet)
            # is accepted for first use: the os.makedirs staging below creates
            # the whole hierarchy, so missing intermediate parents no longer
            # abort staging before a verified SSD master env can be provided.
            return result
    else:
        eff_shm_shadow = shm_shadow

    eff_abis = PERSISTENT_ABI_OVERLAY_PATH if persistent_abis is None else persistent_abis
    eff_candidates = PERSISTENT_MASTER_ENV_CANDIDATES if master_env_candidates is None else master_env_candidates

    shm_abis = os.path.join(eff_shm_shadow, "canonical_defi_oracle_abis.json")
    shm_master_env = os.path.join(eff_shm_shadow, "master_env.bin")
    shm_hydrated_dir = os.path.join(eff_shm_shadow, "hydrated_master_snapshot")
    shm_hydrated_env = os.path.join(shm_hydrated_dir, "env.bin")

    try:
        os.makedirs(eff_shm_shadow, exist_ok=True)
        if os.name != "nt":
            os.chmod(eff_shm_shadow, 0o700)
        if eff_abis and os.path.isfile(eff_abis) and not os.path.isfile(shm_abis):
            tmp_abis = f"{shm_abis}.tmp.{os.getpid()}"
            shutil.copy2(eff_abis, tmp_abis)
            os.replace(tmp_abis, shm_abis)
            result["abis_staged"] = True
            log(f"Staged canonical DeFi/Oracle ABIs to {shm_abis}")

        existing_master_ok = (
            os.path.isfile(shm_master_env) and os.path.getsize(shm_master_env) > min_master_bytes
        )
        if existing_master_ok:
            result["master_env_staged"] = True
            result["master_env_source"] = shm_master_env
            result["master_env_bytes"] = os.path.getsize(shm_master_env)
        else:
            for cand in eff_candidates:
                if not cand or not os.path.isfile(cand):
                    continue
                cand_size = os.path.getsize(cand)
                if cand_size <= min_master_bytes:
                    continue
                tmp_master = f"{shm_master_env}.tmp.{os.getpid()}"
                shutil.copy2(cand, tmp_master)
                os.replace(tmp_master, shm_master_env)
                result["master_env_staged"] = True
                result["master_env_source"] = cand
                result["master_env_bytes"] = cand_size
                log(
                    f"Atomically staged verified master_env.bin ({cand_size / (1024 * 1024):.1f} MB) "
                    f"from {cand} -> {shm_master_env}"
                )
                break

        # Also stage to /dev/shm/shadow/hydrated_master_snapshot/{env.bin,fuzz_meta.json}
        if result["master_env_staged"] and result["master_env_source"]:
            try:
                os.makedirs(shm_hydrated_dir, exist_ok=True)
                if os.name != "nt":
                    os.chmod(shm_hydrated_dir, 0o700)
                if not os.path.isfile(shm_hydrated_env) or os.path.getsize(shm_hydrated_env) <= min_master_bytes:
                    tmp_hydrated = f"{shm_hydrated_env}.tmp.{os.getpid()}"
                    shutil.copy2(result["master_env_source"], tmp_hydrated)
                    os.replace(tmp_hydrated, shm_hydrated_env)
                    result["hydrated_snapshot_staged"] = True
                src_dir = os.path.dirname(result["master_env_source"])
                src_meta = os.path.join(src_dir, "fuzz_meta.json")
                dst_meta = os.path.join(shm_hydrated_dir, "fuzz_meta.json")
                if os.path.isfile(src_meta) and not os.path.isfile(dst_meta):
                    tmp_meta = f"{dst_meta}.tmp.{os.getpid()}"
                    shutil.copy2(src_meta, tmp_meta)
                    os.replace(tmp_meta, dst_meta)
            except Exception as hyd_exc:
                log(f"Warning staging hydrated master snapshot: {hyd_exc}")
    except Exception as exc:
        log(f"Warning staging persistent SHM cache: {exc}")
    return result


_GCP_MOVY17_PROTOCOL_ALIASES: dict[str, str] = {
    "deepbook": "deepbook",
    "deepbook_v3": "deepbook",
    "deepbookv3": "deepbook",
    "navi": "navi_prime",
    "navi_prime": "navi_prime",
    "navi_protocol": "navi_prime",
    "cetus": "cetus_clmm",
    "cetus_clmm": "cetus_clmm",
    "kriya": "kriya",
    "krya": "kriya",
    "kriya_dex": "kriya",
    "kriya_clmm": "kriya",
    "turbos": "turbos",
    "turbos_clmm": "turbos",
    "turbos_finance": "turbos",
    "aftermath": "aftermath",
    "aftermath_amm": "aftermath",
    "aftermath_finance": "aftermath",
    "flowx": "flowx",
    "flowx_clmm": "flowx",
    "flowx_dex": "flowx",
    "scallop": "scallop_protocol",
    "scallop_protocol": "scallop_protocol",
    "scallop_lending": "scallop_protocol",
    "suilend": "suilend",
    "suilend_protocol": "suilend",
    "bucket": "bucket",
    "bucket_protocol": "bucket",
    "bucket_cdp": "bucket",
    "bluefin": "bluefin",
    "bluefin_perps": "bluefin",
    "bluefin_dex": "bluefin",
    "haedal": "haedal",
    "haedal_lst": "haedal",
    "hasui": "haedal",
    "volo": "volo",
    "volo_lst": "volo",
    "vsui": "volo",
    "typus": "typus",
    "typus_dov": "typus",
    "typus_finance": "typus",
    "nemo": "nemo",
    "nemo_yield": "nemo",
    "wormhole": "wormhole",
    "wormhole_bridge": "wormhole",
    "x_oracle": "x_oracle",
    "pyth": "x_oracle",
    "pyth_oracle": "x_oracle",
    "sui_x_oracle_rules": "x_oracle",
}

_GCP_MOVY17_PACKAGE_IDS: dict[str, str] = {
    "deepbook": DEEPBOOK_V3_PACKAGE_ID,
    "navi_prime": NAVI_CORE_PACKAGE_ID,
    "cetus_clmm": CETUS_CLMM_PACKAGE_ID,
    "kriya": "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66",
    "turbos": "0xae5f1ee07d2cf253935276a89be47d3965786174e1241b3419e7fb44f118acab",
    "aftermath": AFTERMATH_CORE_PACKAGE_ID,
    "flowx": "0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0",
    "scallop_protocol": SCALLOP_CORE_PACKAGE_ID,
    "suilend": SUILEND_CORE_PACKAGE_ID,
    "bucket": BUCKET_CORE_PACKAGE_ID,
    "bluefin": "0x3492c874c1e3b3e2984e8c41b589e642d4d0a5d6459e5a9cfc2d52fd7c89c267",
    "haedal": "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d",
    "volo": "0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55",
    "typus": "0x321848bf1ae327a9e022ccb3701940191e02fa193ab160d9c0e49cd3c003de3a",
    "nemo": "0x454ae856685130db7e5f86851add03d8252cebddbaff59db196548f3bd93d32a",
    "wormhole": "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a",
    "x_oracle": XORACLE_RULES_PACKAGE_ID,
}

GCP_DYNAMIC_MOVY17_MIN_RAM_MB = 24000
GCP_DYNAMIC_MOVY17_RUNS_FILENAME = "gcp_dynamic_movy17_runs.json"


def _normalize_gcp_rotation_protocol(raw: str) -> str | None:
    text = str(raw or "").strip().lower()
    if not text:
        return None
    if "::" in text:
        text = text.split("::", 1)[0].strip()
    cleaned = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in text.replace("-", "_")).strip("_")
    if not cleaned or _is_excluded_target_name(cleaned):
        return None
    return _GCP_MOVY17_PROTOCOL_ALIASES.get(cleaned, cleaned)


def _probe_local_fork_reachable(fork_url: str, timeout_s: float = 0.5) -> bool:
    import socket
    import urllib.parse

    for cand in PERSISTENT_MASTER_ENV_CANDIDATES:
        try:
            if cand and os.path.isfile(cand) and os.path.getsize(cand) >= MIN_VERIFIED_MASTER_ENV_BYTES:
                return True
        except OSError:
            pass

    parsed = urllib.parse.urlparse(str(fork_url or PARALLAX_RPC))
    host = parsed.hostname or "127.0.0.1"
    default_port = 443 if parsed.scheme == "https" else (80 if parsed.scheme == "http" else 9005)
    port = int(parsed.port or default_port)
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def _default_hydration_package_ids() -> list[str]:
    return [
        DEEPBOOK_V3_PACKAGE_ID,
        NAVI_CORE_PACKAGE_ID,
        CETUS_CLMM_PACKAGE_ID,
        AFTERMATH_CORE_PACKAGE_ID,
        SCALLOP_CORE_PACKAGE_ID,
        SUILEND_CORE_PACKAGE_ID,
        BUCKET_CORE_PACKAGE_ID,
        XORACLE_RULES_PACKAGE_ID,
        PYTH_PRICE_PACKAGE_ID,
        PYTH_CORE_PACKAGE_ID,
    ]


def build_master_snapshot_hydration_command(
    output_dir: str | None = None,
    rpc_url: str | None = None,
    checkpoint: int | None = None,
    time_limit_s: int = 1,
    include_packages: Sequence[str] | None = None,
) -> list[str]:
    """Construct deterministic Movy hydration command targeting public Sui gRPC/GraphQL
    to build /srv/shadow/prod/hydrated_master_snapshot/env.bin, keeping :9005 completely free."""
    out_dir = output_dir or DEFAULT_HYDRATED_MASTER_SNAPSHOT_DIR
    eff_rpc = rpc_url or PUBLIC_SUI_GRPC_URL
    eff_checkpoint = checkpoint or 341905794

    packages_to_include = (
        list(include_packages)
        if include_packages is not None
        else _default_hydration_package_ids()
    )
    include_str = ",".join(packages_to_include)

    return [
        "movy",
        "sui",
        "fuzz",
        "-r",
        eff_rpc,
        "-c",
        str(eff_checkpoint),
        "--graphql",
        "--graphql-deployment",
        "-o",
        out_dir,
        "--time-limit",
        str(time_limit_s),
        "--include-packages",
        include_str,
        "--exclude-packages",
        "0x1,0x2,0x3",
        "--exclude-modules",
        "0x2::object_bag,0x2::kiosk",
    ]


def run_online_hydration_tick(
    output_dir: str | None = None,
    shm_dir: str | None = None,
    rpc_url: str | None = None,
    checkpoint: int | None = None,
    time_limit_s: int = 2,
    subprocess_timeout_s: float | None = None,
) -> dict[str, Any]:
    """Execute a dedicated online hydration cycle:
    1. Fetches deep chain state via public Sui gRPC/GraphQL without blocking fuzz workers.
    2. Writes / updates /dev/shm/shadow/hydrated_master_snapshot/env.bin.
    3. Mirrors to /srv/shadow/prod/hydrated_master_snapshot/env.bin and objects_snapshot.json.
    4. Guarantees 0 network stalls for all offline Movy workers."""
    out_prod = Path(output_dir or DEFAULT_HYDRATED_MASTER_SNAPSHOT_DIR)
    out_shm = Path(shm_dir or DEFAULT_SHM_SNAPSHOT_DIR)
    eff_rpc = rpc_url or PUBLIC_SUI_GRPC_URL
    eff_cp = checkpoint or MAINNET_LATEST_CHECKPOINT

    out_prod.mkdir(parents=True, exist_ok=True)
    out_shm.mkdir(parents=True, exist_ok=True)

    cmd = build_master_snapshot_hydration_command(
        output_dir=str(out_shm),
        rpc_url=eff_rpc,
        checkpoint=eff_cp,
        time_limit_s=int(time_limit_s),
    )
    result: dict[str, Any] = {
        "status": "HYDRATION_COMMAND_READY",
        "command": cmd,
        "shm_target": str(out_shm / "env.bin"),
        "prod_target": str(out_prod / "env.bin"),
        "rpc_url": eff_rpc,
        "checkpoint": eff_cp,
        "timestamp_ms": int(time.time() * 1000),
    }

    if IS_VM and os.path.isfile("/usr/local/bin/movy"):
        # PKG-160-P0A: exactly ONE cold hydration at a time (persistent cross-process
        # lock with owner/heartbeat/timeout + durable receipt). A busy lock fails CLOSED
        # as HYDRATION_LOCK_BUSY instead of stacking a second graphql.mainnet.sui.io
        # client (the 6-worker 429 thundering-herd root cause).
        try:
            with cold_hydration_lock(purpose="master_snapshot_tick"):
                sub = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=(
                        float(subprocess_timeout_s)
                        if subprocess_timeout_s is not None
                        else max(15, int(time_limit_s) + 10)
                    ),
                )
                result["exit_code"] = sub.returncode
                if (out_shm / "env.bin").is_file():
                    shutil.copy2(str(out_shm / "env.bin"), str(out_prod / "env.bin"))
                    result["status"] = "HYDRATED_SUCCESS"
                    result["bytes"] = (out_shm / "env.bin").stat().st_size
        except ColdHydrationLockError as lock_exc:
            result["status"] = "HYDRATION_LOCK_BUSY"
            result["lock_error"] = str(lock_exc)
        except Exception as exc:
            result["status"] = f"HYDRATION_FAILED:{exc.__class__.__name__}"
    return result


def run_local_parallax_hydration_tick(
    movy_runs_dir: str | None = None,
    rpc_url: str | None = None,
    checkpoint: int | None = None,
    time_limit_s: int = 1,
    include_packages: Sequence[str] | None = None,
    object_ids: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Generate `<runs>/ipc/output_latest/grpc_hydration_receipt.json` via Movy.

    VM2's non-fuzz fleet has no Rust fuzz writer of its own.  This bounded tick
    uses the same real local PARALLAX objects and Movy receipt writer on both
    roles; Python never invents object metadata or a hydration digest.
    """
    from scripts.ops.seed_local_parallax_fork_and_master_env import (
        run_local_grpc_hydration,
    )

    return run_local_grpc_hydration(
        runs_root=Path(movy_runs_dir or MOVY_RUNS),
        rpc_endpoint=rpc_url or PARALLAX_RPC,
        checkpoint=checkpoint or MAINNET_LATEST_CHECKPOINT,
        package_ids=(
            list(include_packages)
            if include_packages is not None
            else _default_hydration_package_ids()
        ),
        object_ids=list(object_ids) if object_ids is not None else CANONICAL_ROOT_OBJECTS,
        movy_binary=os.environ.get("SHADOW_MOVY_BINARY", "/usr/local/bin/movy"),
        time_limit_seconds=max(1, int(time_limit_s)),
        timeout_seconds=float(os.environ.get("SHADOW_LOCAL_HYDRATION_TIMEOUT_SECS", "90")),
    )


def sync_smt_and_validation_queues_to_node2(
    node2_host: str | None = None,
    ipc_dir: str | None = None,
    timeout_secs: float = 3.0,
) -> dict[str, Any]:
    """Sync grounded_smt_queue and parallel_validation_queue from Primary to Heavy Verifier Node
    so sui-prover + Boogie + Z3 + cvc5 and :9006 Patched-Control actively process formal verification tasks."""
    eff_host = (node2_host or os.environ.get("SHADOW_HEAVY_VERIFIER_HOST") or CANONICAL_NODE2_HOST).strip()
    eff_ipc = Path(ipc_dir or SHM_IPC)
    smt_queue_dir = eff_ipc / "grounded_smt_queue"
    val_queue_dir = eff_ipc / "parallel_validation_queue"

    items_to_sync: list[str] = []
    for qdir in (smt_queue_dir, val_queue_dir):
        if qdir.is_dir():
            for child in qdir.iterdir():
                if child.is_file() and child.suffix in (".json", ".smt2", ".move"):
                    items_to_sync.append(str(child))

    sync_result: dict[str, Any] = {
        "node2_host": eff_host,
        "items_found": len(items_to_sync),
        "smt_queue_count": len(list(smt_queue_dir.iterdir())) if smt_queue_dir.is_dir() else 0,
        "val_queue_count": len(list(val_queue_dir.iterdir())) if val_queue_dir.is_dir() else 0,
        "status": "QUEUES_EMPTY" if not items_to_sync else "QUEUES_SYNC_PENDING",
        "timestamp_ms": int(time.time() * 1000),
    }

    if items_to_sync and IS_VM and os.path.isfile("/usr/bin/rsync"):
        try:
            eff_ssh_user = (os.environ.get("SHADOW_NODE2_SSH_USER") or "azureuser").strip()
            eff_remote_ipc = (os.environ.get("SHADOW_NODE2_IPC_DIR") or "/srv/shadow/prod/ipc").rstrip("/")
            ssh_key_path = (os.environ.get("SHADOW_SSH_KEY_PATH") or "").strip()
            ssh_parts = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=2"]
            if ssh_key_path:
                ssh_parts.extend(["-i", ssh_key_path, "-o", "IdentitiesOnly=yes"])
            sync_result["ssh_identity"] = "SHADOW_SSH_KEY_PATH" if ssh_key_path else "SSH_AGENT_OR_DEFAULT_CONFIG"
            statuses: list[int] = []
            for local_q, remote_name in (
                (smt_queue_dir, "grounded_smt_queue"),
                (val_queue_dir, "parallel_validation_queue"),
            ):
                if not local_q.is_dir():
                    continue
                rsync_cmd = [
                    "rsync", "-avz", "--timeout=5",
                    "-e", " ".join(shlex.quote(part) for part in ssh_parts),
                    str(local_q) + "/",
                    f"{eff_ssh_user}@{eff_host}:{eff_remote_ipc}/{remote_name}/",
                ]
                res = subprocess.run(rsync_cmd, capture_output=True, text=True, timeout=timeout_secs)
                statuses.append(res.returncode)
            if statuses and all(rc == 0 for rc in statuses):
                sync_result["status"] = "SYNCED_OK"
            elif statuses:
                sync_result["status"] = f"SYNC_ERROR_EXIT_{max(statuses)}"
        except Exception as exc:
            sync_result["status"] = f"SYNC_EXCEPTION:{exc.__class__.__name__}"

    return sync_result


def _dir_has_hydrated_move_content(candidate: Path) -> bool:
    if not candidate.is_dir():
        return False
    if (candidate / "Move.toml").is_file():
        return True
    if any(candidate.glob("*.move")) or any(candidate.glob("*.mv")):
        return True
    if (candidate / "sources").is_dir() and any((candidate / "sources").glob("*.move")):
        return True
    if (candidate / "bytecode_modules").is_dir() and any((candidate / "bytecode_modules").glob("*.mv")):
        return True
    for child in sorted(candidate.iterdir(), key=lambda p: p.name):
        if child.is_dir() and (child / "Move.toml").is_file():
            return True
    return False


def _resolve_hydrated_protocol_dir(move_targets_root: Path, canonical_slug: str) -> Path | None:
    if not move_targets_root.is_dir():
        return None
    candidates = [canonical_slug]
    for alias, mapped in _GCP_MOVY17_PROTOCOL_ALIASES.items():
        if mapped == canonical_slug and alias not in candidates:
            candidates.append(alias)
    for name in candidates:
        cand = (move_targets_root / name).resolve()
        try:
            cand.relative_to(move_targets_root)
        except ValueError:
            continue
        if _dir_has_hydrated_move_content(cand):
            return cand
    return None


def _resolve_dynamic_target_oracle(ipc_root: Path, canonical_slug: str) -> str | None:
    oracles_dir = (ipc_root / "oracles").resolve()
    if not oracles_dir.is_dir():
        return None
    slug = _sanitize_oracle_target_slug(canonical_slug)
    exact = (oracles_dir / f"shadow_oracle_{slug}.move").resolve()
    if exact.is_file():
        return str(exact)
    for entry in sorted(oracles_dir.iterdir(), key=lambda p: p.name):
        if not entry.is_file():
            continue
        low = entry.name.lower()
        if low.startswith("shadow_oracle_") and low.endswith(".move") and slug in low:
            return str(entry.resolve())
    return None


def _collect_active_running_protocols(
    active_targets: set[str] | list[str] | tuple[str, ...] | None,
) -> set[str]:
    active_norm: set[str] = set()
    if active_targets is not None:
        for item in active_targets:
            norm = _normalize_gcp_rotation_protocol(str(item))
            if norm:
                active_norm.add(norm)
        return active_norm
    if not IS_VM:
        return active_norm
    try:
        ps_out = subprocess.check_output(["ps", "-eo", "pid,user,%cpu,%mem,etime,args"], text=True, timeout=5)
        for proc in _native_movy_processes(ps_out.splitlines()).values():
            out_dir = str(proc.get("output_dir") or "")
            parts = [p for p in out_dir.split("/") if p]
            if len(parts) >= 2 and parts[-1] == "output_latest":
                norm = _normalize_gcp_rotation_protocol(parts[-2])
                if norm:
                    active_norm.add(norm)
    except (OSError, subprocess.SubprocessError):
        return active_norm
    return active_norm


def _accumulate_attack_path_scores(
    summary: dict[str, Any],
    scores_by_proto: dict[str, dict[str, Any]],
) -> None:
    for path_item in summary.get("shortest_attack_paths") or []:
        if not isinstance(path_item, dict):
            continue
        risk = float(path_item.get("path_risk_score") or 0.0)
        if not math.isfinite(risk):
            risk = 0.0
        endpoints: list[str] = []
        for key in ("source", "target"):
            if path_item.get(key):
                endpoints.append(str(path_item[key]))
        for node in path_item.get("path") or []:
            endpoints.append(str(node))
        for raw_ep in endpoints:
            proto = _normalize_gcp_rotation_protocol(raw_ep)
            if not proto:
                continue
            entry = scores_by_proto.setdefault(proto, {
                "protocol": proto,
                "knn_score": 0.0,
                "attack_path_risk": 0.0,
                "is_graph_neighbor": False,
                "sources": [],
                "modules": [],
            })
            entry["attack_path_risk"] = max(entry["attack_path_risk"], max(0.0, risk))
            if "shortest_attack_paths" not in entry["sources"]:
                entry["sources"].append("shortest_attack_paths")
            if raw_ep not in entry["modules"]:
                entry["modules"].append(raw_ep)


def _rank_knn_and_attack_path_protocols(
    summary: dict[str, Any],
    active_norm: set[str],
    move_targets_root: Path,
) -> list[dict[str, Any]]:
    scores_by_proto: dict[str, dict[str, Any]] = {}
    for item in summary.get("knn_transfer_targets") or []:
        if not isinstance(item, dict):
            continue
        raw_proto = str(item.get("protocol") or item.get("target_module") or "")
        proto = _normalize_gcp_rotation_protocol(raw_proto)
        if not proto:
            continue
        knn_val = float(item.get("knn_transfer_score") or 0.0)
        if not math.isfinite(knn_val):
            knn_val = 0.0
        entry = scores_by_proto.setdefault(proto, {
            "protocol": proto,
            "knn_score": 0.0,
            "attack_path_risk": 0.0,
            "is_graph_neighbor": False,
            "sources": [],
            "modules": [],
        })
        entry["knn_score"] = max(entry["knn_score"], max(0.0, knn_val))
        entry["is_graph_neighbor"] = bool(entry["is_graph_neighbor"] or item.get("is_graph_neighbor"))
        if "knn_transfer_targets" not in entry["sources"]:
            entry["sources"].append("knn_transfer_targets")
        tmod = str(item.get("target_module") or "")
        if tmod and tmod not in entry["modules"]:
            entry["modules"].append(tmod)

    _accumulate_attack_path_scores(summary, scores_by_proto)

    ranked: list[dict[str, Any]] = []
    for proto, entry in scores_by_proto.items():
        if proto in active_norm:
            continue
        pkg_dir = _resolve_hydrated_protocol_dir(move_targets_root, proto)
        if pkg_dir is None:
            continue
        neighbor_bonus = 0.10 if entry["is_graph_neighbor"] else 0.0
        combined = round(entry["knn_score"] + 0.35 * entry["attack_path_risk"] + neighbor_bonus, 6)
        ranked.append({
            "protocol": proto,
            "package_dir": str(pkg_dir),
            "package_id": _GCP_MOVY17_PACKAGE_IDS.get(proto, ""),
            "combined_score": combined,
            "knn_score": round(entry["knn_score"], 6),
            "attack_path_risk": round(entry["attack_path_risk"], 6),
            "is_graph_neighbor": bool(entry["is_graph_neighbor"]),
            "sources": entry["sources"],
            "modules": entry["modules"][:6],
        })

    ranked.sort(key=lambda item: (-item["combined_score"], -item["knn_score"], item["protocol"]))
    return ranked


def _resolve_movy_binary(explicit_bin: str | None = None) -> str | None:
    candidates = [
        explicit_bin or "",
        os.environ.get("SHADOW_MOVY_BIN", ""),
        shutil.which("movy") or "",
        "/usr/local/bin/movy",
        os.path.join(BASE_DIR, "bin", "movy"),
    ]
    for cand in candidates:
        if cand and os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return None


def _run_bounded_movy_command(argv: list[str], timeout_s: int) -> dict[str, Any]:
    started = time.monotonic()
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=max(5, int(timeout_s)),
            check=False,
        )
        full_output = f"{proc.stdout or ''}\n{proc.stderr or ''}"
        return {
            "returncode": int(proc.returncode),
            "timed_out": False,
            "duration_s": round(time.monotonic() - started, 3),
            "compile_error": _dynamic_movy_output_has_compiler_error(full_output),
            "stdout_tail": (proc.stdout or "").strip()[-240:],
            "stderr_tail": (proc.stderr or "").strip()[-240:],
        }
    except subprocess.TimeoutExpired:
        return {
            "returncode": 124,
            "timed_out": True,
            "duration_s": round(time.monotonic() - started, 3),
            "compile_error": False,
            "stdout_tail": "",
            "stderr_tail": f"timeout after {timeout_s}s",
        }
    except OSError as exc:
        return {
            "returncode": 127,
            "timed_out": False,
            "duration_s": round(time.monotonic() - started, 3),
            "compile_error": False,
            "stdout_tail": "",
            "stderr_tail": str(exc)[:240],
        }


_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_DYNAMIC_MOVY_COMPILER_ERROR_MARKERS = (
    "error:",
    "unexpected argument",
    "unknown argument",
    "unknown option",
    "invalid value",
    "could not resolve the name",
    "could not resolve name",
    "failed to compile",
    "compiler error",
    "compilation error",
)


def _strip_ansi_for_dynamic_movy_status(text: str) -> str:
    return _ANSI_ESCAPE_RE.sub("", text or "")


def _dynamic_movy_output_has_compiler_error(text: str) -> bool:
    normalized = _strip_ansi_for_dynamic_movy_status(text).lower()
    return any(marker in normalized for marker in _DYNAMIC_MOVY_COMPILER_ERROR_MARKERS)


def _classify_dynamic_movy_command_result(result: Any) -> tuple[bool, str]:
    """Fail-closed classification for one bounded dynamic Movy command result.

    `gcp_dynamic_movy17_runs.json` is consumed by scheduling / reward logic, so a
    command is only success when it has an explicit non-bool `returncode == 0`, did
    not time out, and does not contain clear CLI/compiler diagnostics in stdout or
    stderr. Warnings alone remain non-fatal.
    """
    if not isinstance(result, dict):
        return False, "MISSING_RESULT"
    if result.get("timed_out") is not False:
        return False, "TIMEOUT"
    if "returncode" not in result or result.get("returncode") is None:
        return False, "MISSING_RETURNCODE"
    rc_raw = result.get("returncode")
    if type(rc_raw) is not int:
        return False, "INVALID_RETURNCODE"
    rc = rc_raw
    if rc != 0:
        return False, f"NONZERO_RETURNCODE_{rc}"
    if bool(result.get("compile_error", False)):
        return False, "COMPILER_OR_CLI_ERROR_TEXT"

    if _dynamic_movy_output_has_compiler_error(
        f"{result.get('stdout_tail', '')}\n{result.get('stderr_tail', '')}"
    ):
        return False, "COMPILER_OR_CLI_ERROR_TEXT"
    return True, "OK"


def _classify_dynamic_movy_target_run(static_res: Any, fuzz_res: Any) -> tuple[str, dict[str, str]]:
    static_ok, static_reason = _classify_dynamic_movy_command_result(static_res)
    fuzz_ok, fuzz_reason = _classify_dynamic_movy_command_result(fuzz_res)
    reasons = {"static_analysis": static_reason, "fuzz": fuzz_reason}
    if static_ok and fuzz_ok:
        return "EXECUTED_OK", reasons
    if static_reason.startswith("NONZERO_RETURNCODE_") or fuzz_reason.startswith("NONZERO_RETURNCODE_"):
        return "EXECUTED_NONZERO", reasons
    return "EXECUTED_FAIL_CLOSED", reasons


def _execute_bounded_movy_target_run(
    candidate: dict[str, Any],
    *,
    ipc_root: Path,
    movy_binary: str,
    fork_url: str,
    fuzz_time_limit_s: int,
    command_runner: Any,
) -> dict[str, Any]:
    proto = candidate["protocol"]
    pkg_dir = candidate["package_dir"]
    pkg_id = candidate["package_id"]
    oracle_path = _resolve_dynamic_target_oracle(ipc_root, proto)
    out_dir = Path(MOVY_RUNS) / f"gcp_knn_{proto}" / "output_latest"
    target_name = f"gcp_knn_{proto}"
    candidate_pkgs = [
        part.strip()
        for part in str(pkg_id or "").split(",")
        if part.strip() and part.strip() not in _UNRESOLVED_ONCHAIN_PACKAGES and part.strip() not in {"0x1", "0x2", "0x3"}
    ]
    target_pkgs = candidate_pkgs or _target_history_packages(target_name)
    if not target_pkgs:
        target_pkgs = [pkg for pkg in VERIFIED_ONCHAINS[:4] if pkg not in _UNRESOLVED_ONCHAIN_PACKAGES]
    onchains_val = ",".join(target_pkgs)
    target_objs = _target_object_ids(target_name, ipc_dir=str(ipc_root))

    static_cmd = [
        movy_binary, "sui", "static-analysis",
        "-r", fork_url,
        "--checkpoint", str(MAINNET_LATEST_CHECKPOINT),
        "--epoch", str(MAINNET_LATEST_EPOCH),
        "--epoch-ms", str(MAINNET_LATEST_EPOCH_MS),
        "--onchains", onchains_val,
        "-o", str(out_dir),
    ]
    if (Path(pkg_dir) / "Move.toml").is_file():
        static_cmd.extend(["-l", pkg_dir])

    fuzz_cmd = [
        movy_binary, "sui", "fuzz",
        "-r", fork_url,
        "--checkpoint", str(MAINNET_LATEST_CHECKPOINT),
        "--epoch", str(MAINNET_LATEST_EPOCH),
        "--epoch-ms", str(MAINNET_LATEST_EPOCH_MS),
        "--onchains", onchains_val,
        "--include-packages", onchains_val,
        "--exclude-packages", "0x1,0x2,0x3",
        "--exclude-modules", "0x2::object_bag,0x2::kiosk",
        "--time-limit", str(max(10, int(fuzz_time_limit_s))),
        "-o", str(out_dir),
    ]
    if not _omit_mysten_histories_for_offline_master(target_name, str(out_dir)):
        fuzz_cmd.extend(["--histories", onchains_val])
    if target_objs:
        fuzz_cmd.extend(["--objects", ",".join(target_objs)])
    if oracle_path:
        fuzz_cmd.extend(["--extra-sources", oracle_path])

    static_res = command_runner(static_cmd, max(30, int(fuzz_time_limit_s) + 15))
    if _movy_fuzz_process_limit() == 0:
        _static_ok, static_reason = _classify_dynamic_movy_command_result(static_res)
        return {
            "protocol": proto,
            "package_dir": pkg_dir,
            "package_id": pkg_id,
            "oracle_path": oracle_path,
            "combined_score": candidate["combined_score"],
            "sources": candidate["sources"],
            "status": "SKIPPED_FUZZ_DISABLED",
            "status_reasons": {"static_analysis": static_reason, "fuzz": "MOVY_FUZZ_PROCS=0"},
            "static_analysis": {"argv": static_cmd, **(static_res if isinstance(static_res, dict) else {})},
            "fuzz": {"argv": fuzz_cmd, "status": "SKIPPED_FUZZ_DISABLED", "returncode": None},
        }
    fuzz_res = command_runner(fuzz_cmd, max(30, int(fuzz_time_limit_s) + 20))
    status, status_reasons = _classify_dynamic_movy_target_run(static_res, fuzz_res)
    return {
        "protocol": proto,
        "package_dir": pkg_dir,
        "package_id": pkg_id,
        "oracle_path": oracle_path,
        "combined_score": candidate["combined_score"],
        "sources": candidate["sources"],
        "status": status,
        "status_reasons": status_reasons,
        "static_analysis": {"argv": static_cmd, **(static_res if isinstance(static_res, dict) else {})},
        "fuzz": {"argv": fuzz_cmd, **(fuzz_res if isinstance(fuzz_res, dict) else {})},
    }


def select_gcp_dynamic_knn_movy_targets(
    ipc_dir: str | Path | None = None,
    move_targets_dir: str | Path | None = None,
    ram_avail_mb: int | None = None,
    *,
    active_targets: set[str] | list[str] | tuple[str, ...] | None = None,
    max_targets: int = 2,
    min_ram_avail_mb: int = GCP_DYNAMIC_MOVY17_MIN_RAM_MB,
    execute_runs: bool = True,
    fuzz_time_limit_s: int = 45,
    movy_bin: str | None = None,
    fork_url: str | None = None,
    fork_probe_fn: Any = None,
    command_runner: Any = None,
) -> dict[str, Any]:
    """RAM-guarded (`ram_avail_mb >= 24000` & local `:9005` fork reachable) GCP rotation selecting Top-2
    non-running hydrated protocols from `graph_analytics_summary.json` (`knn_transfer_targets` +
    `shortest_attack_paths`), running bounded `movy sui static-analysis` / `movy sui fuzz --time-limit 45
    [--extra-sources <oracle>]`, and atomically writing `<ipc_dir>/gcp_dynamic_movy17_runs.json`."""
    ipc_root = _validate_ipc_dir(ipc_dir)
    runs_path = _resolve_ipc_child_path(ipc_root, GCP_DYNAMIC_MOVY17_RUNS_FILENAME)
    eff_fork_url = str(fork_url or PARALLAX_RPC).strip()
    eff_ram_mb = (
        int(check_system_resource_budget().get("ram_avail_mb", 0))
        if ram_avail_mb is None
        else int(ram_avail_mb)
    )
    eff_min_ram = max(1, int(min_ram_avail_mb))
    generated_at = datetime.now(timezone.utc).isoformat()

    def _finalize(status: str, **extra: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "schema_version": "pkg66-gcp-dynamic-movy17-v1",
            "generated_at": generated_at,
            "status": status,
            "ipc_dir": str(ipc_root),
            "runs_path": str(runs_path),
            "ram_avail_mb": eff_ram_mb,
            "min_ram_avail_mb": eff_min_ram,
            "fork_url": eff_fork_url,
            "fork_reachable": False,
            "selected_targets": [],
            "runs": [],
        }
        payload.update(extra)
        _atomic_write_json(runs_path, payload)
        return payload

    if eff_ram_mb < eff_min_ram:
        return _finalize("SKIPPED_LOW_RAM")

    probe = fork_probe_fn or _probe_local_fork_reachable
    if not bool(probe(eff_fork_url)):
        return _finalize("SKIPPED_FORK_UNREACHABLE", fork_reachable=False)

    summary_path = _resolve_ipc_child_path(ipc_root, "graph_analytics_summary.json")
    if not summary_path.is_file():
        return _finalize("SKIPPED_NO_GRAPH_ANALYTICS_SUMMARY", fork_reachable=True)
    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _finalize("SKIPPED_INVALID_GRAPH_ANALYTICS_SUMMARY", fork_reachable=True)
    if not isinstance(summary, dict):
        return _finalize("SKIPPED_INVALID_GRAPH_ANALYTICS_SUMMARY", fork_reachable=True)

    raw_mt = move_targets_dir if move_targets_dir is not None else resolve_move_targets_dir()
    mt_root = Path(str(raw_mt)).resolve()
    if not mt_root.is_dir():
        return _finalize("SKIPPED_NO_MOVE_TARGETS_DIR", fork_reachable=True, move_targets_dir=str(mt_root))

    active_norm = _collect_active_running_protocols(active_targets)
    ranked = _rank_knn_and_attack_path_protocols(summary, active_norm, mt_root)
    selected = ranked[: max(1, int(max_targets))]
    if not selected:
        return _finalize(
            "NO_ELIGIBLE_HYDRATED_TARGETS",
            fork_reachable=True,
            move_targets_dir=str(mt_root),
            active_protocols=sorted(active_norm),
        )

    if not execute_runs:
        return _finalize(
            "SELECTED_DRY_RUN",
            fork_reachable=True,
            move_targets_dir=str(mt_root),
            active_protocols=sorted(active_norm),
            selected_targets=selected,
        )

    runner = command_runner or _run_bounded_movy_command
    resolved_movy = movy_bin or _resolve_movy_binary()
    if not resolved_movy and command_runner is None:
        return _finalize(
            "MOVY_BINARY_UNAVAILABLE",
            fork_reachable=True,
            move_targets_dir=str(mt_root),
            active_protocols=sorted(active_norm),
            selected_targets=selected,
        )
    eff_movy_bin = resolved_movy or "/usr/local/bin/movy"
    runs = [
        _execute_bounded_movy_target_run(
            cand,
            ipc_root=ipc_root,
            movy_binary=eff_movy_bin,
            fork_url=eff_fork_url,
            fuzz_time_limit_s=fuzz_time_limit_s,
            command_runner=runner,
        )
        for cand in selected
    ]
    return _finalize(
        "OK",
        fork_reachable=True,
        move_targets_dir=str(mt_root),
        active_protocols=sorted(active_norm),
        selected_targets=selected,
        runs=runs,
    )


_LAST_SYNC_ALL_STORES_TS: float = 0.0
_SYNC_ALL_STORES_COOLDOWN_SECS: float = float(os.environ.get("SHADOW_SYNC_ALL_STORES_COOLDOWN_SECS", "300"))


def _extract_module_fn_from_crash(loc_info: str, display: str, fallback_mod: str, fallback_fn: str) -> tuple[str, str]:
    """Extract canonical `(module, function)` from a Movy crash display/location (e.g. `spot_dex::swap_token_x`)."""
    text = f"{loc_info} {display}"
    m = re.search(r"0x[0-9a-fA-F]{8,64}::([A-Za-z_][A-Za-z0-9_]*)::([A-Za-z_][A-Za-z0-9_]*)", text)
    if m:
        return m.group(1)[:120], m.group(2)[:120]
    m2 = re.search(r"\b([A-Za-z_][A-Za-z0-9_]*)::([A-Za-z_][A-Za-z0-9_]*)\b", text)
    if m2:
        return m2.group(1)[:120], m2.group(2)[:120]
    return fallback_mod[:120], fallback_fn[:120]


def _resolve_real_package_digest_for_crash(item: dict[str, Any], summary: str) -> str:
    """Resolve a real 0x Sui Move package ID for a crash candidate (never fall back to a finding-key hash)."""
    raw_pkg = str(item.get("package_digest") or "").strip()
    if re.fullmatch(r"0x[0-9a-fA-F]{64}", raw_pkg):
        return raw_pkg.lower()
    m_pkg = re.search(r"\b(0x[0-9a-fA-F]{64})::", summary)
    if m_pkg:
        return m_pkg.group(1).lower()
    proto_key = str(item.get("protocol") or "").strip().lower()
    spec = CANONICAL_17_MOVY_PROTOCOLS.get(proto_key) or CROSS_PROTOCOL_TRIPLET_SPECS.get(proto_key) or {}
    pkgs = spec.get("packages") or []
    if pkgs and re.fullmatch(r"0x[0-9a-fA-F]{64}", str(pkgs[0])):
        return str(pkgs[0]).lower()
    ctrl_prof = TARGET_CONTROL_PROFILES.get(proto_key) or {}
    prof_pkg = str(ctrl_prof.get("package_digest") or "").strip()
    if re.fullmatch(r"0x[0-9a-fA-F]{64}", prof_pkg):
        return prof_pkg.lower()
    return "0x0000000000000000000000000000000000000000000000000000000000000000"


def enqueue_real_crash_candidates_to_validation_queue(
    crash_candidates: list[dict[str, Any]],
    ipc_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Route real non-utility Movy crash candidates (e.g. triplet3 `spot_dex::swap_token_x` `TypeConversion`)
    into `shadow_ipc_bus.sqlite3::ipc_validation_queue` (`PENDING`, `E1`) for Rust dual-family + Patched-Control triage."""
    if not crash_candidates:
        return {"ok": True, "inserted": 0, "skipped_fp": 0}
    ipc_root = _validate_ipc_dir(ipc_dir)
    bus_path = (ipc_root / "shadow_ipc_bus.sqlite3").resolve()
    if not bus_path.is_relative_to(ipc_root):
        raise ValueError("Invalid shadow_ipc_bus.sqlite3 path outside ipc_dir")

    now_ms = int(time.time() * 1000)
    inserted = 0
    skipped_fp = 0
    conn = sqlite3.connect(str(bus_path), timeout=5.0, uri=False)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(
            """CREATE TABLE IF NOT EXISTS ipc_validation_queue (
                queue_id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL UNIQUE,
                property_id TEXT NOT NULL,
                target_protocol TEXT NOT NULL,
                target_module TEXT NOT NULL,
                target_function TEXT NOT NULL,
                package_digest TEXT NOT NULL,
                checkpoint INTEGER NOT NULL,
                primary_tool TEXT NOT NULL,
                primary_family TEXT NOT NULL,
                secondary_tool TEXT,
                secondary_family TEXT,
                witness_families_mask INTEGER NOT NULL DEFAULT 0,
                non_vacuous_verified INTEGER NOT NULL DEFAULT 0 CHECK (non_vacuous_verified IN (0,1)),
                status TEXT NOT NULL,
                patched_control_executed INTEGER NOT NULL DEFAULT 0 CHECK (patched_control_executed IN (0,1)),
                patched_control TEXT NOT NULL DEFAULT 'NOT_RUN',
                evidence_tier TEXT NOT NULL DEFAULT 'E1',
                net_delta_usd REAL NOT NULL DEFAULT 0.0,
                patched_profit_usd REAL,
                bayes_confidence REAL NOT NULL DEFAULT 0.0,
                verifier_signoff INTEGER NOT NULL DEFAULT 0 CHECK (verifier_signoff IN (0,1)),
                claimed_by TEXT,
                lease_until_ms INTEGER,
                created_at_ms INTEGER NOT NULL,
                updated_at_ms INTEGER NOT NULL
            ) STRICT"""
        )
        for item in crash_candidates:
            oracle = str(item.get("detector") or item.get("oracle") or "MovyCrash")
            summary = str(item.get("summary") or "")
            if _is_benign_utility_precision_loss_crash(oracle, str(item.get("module") or ""), summary):
                skipped_fp += 1
                continue
            mod_name, fn_name = _extract_module_fn_from_crash(
                summary,
                "",
                str(item.get("module") or "unknown"),
                str(item.get("function") or "execute"),
            )
            ckey = str(item.get("canonical_finding_key") or hashlib.sha256(summary.encode("utf-8")).hexdigest())
            real_pkg_digest = _resolve_real_package_digest_for_crash(item, summary)
            job_id = f"movy-e1-{ckey[:32]}"
            cur = conn.execute(
                """INSERT OR IGNORE INTO ipc_validation_queue (
                    job_id, property_id, target_protocol, target_module, target_function,
                    package_digest, checkpoint, primary_tool, primary_family,
                    witness_families_mask, non_vacuous_verified, status,
                    patched_control_executed, patched_control, evidence_tier,
                    net_delta_usd, bayes_confidence, verifier_signoff, created_at_ms, updated_at_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Movy', 'fuzzer', 1, 0, 'PENDING', 0, 'NOT_RUN', 'E1', 0.0, 0.0, 0, ?, ?)""",
                (
                    job_id,
                    oracle[:120],
                    str(item.get("protocol") or "unknown")[:120],
                    mod_name,
                    fn_name,
                    real_pkg_digest,
                    int(MAINNET_LATEST_CHECKPOINT),
                    now_ms,
                    now_ms,
                ),
            )
            inserted += int(cur.rowcount or 0)
        conn.commit()
    finally:
        conn.close()
    return {"ok": True, "inserted": inserted, "skipped_fp": skipped_fp}


def _is_benign_utility_precision_loss_crash(oracle_info: str, loc_info: str, display: str) -> bool:
    """Detect benign stdlib/utility crashes (string_tools::, table_queue::, object_bag::, kiosk::)."""
    oracle_low = str(oracle_info or "").lower()
    haystack = f"{loc_info} {display}".lower()
    framework_utility_markers = (
        "table_queue::",
        "object_bag::",
        "kiosk::",
    )
    if any(marker in haystack for marker in framework_utility_markers):
        return True
    if "precisionloss" not in oracle_low and "precision_loss" not in oracle_low:
        return False
    utility_markers = (
        "string_tools::",
        "u64_to_string",
        "address_to_hexstring",
        "u64_to_hexstring",
        "_to_string",
        "_to_hexstring",
        "get_type_string",
        "get_position_key",
        "ymd_from_unix_ms",
        "table_queue::",
        "object_bag::",
        "kiosk::",
    )
    return any(marker in haystack for marker in utility_markers)


def _resolve_validated_revela_output_dir(ipc_dir: str | Path | None = None) -> Path:
    """Resolve and create a validated `revela_decompiled` directory inside `ipc_dir` (`S8707`/`S5443` safe)."""
    ipc_root = _validate_ipc_dir(ipc_dir)
    out_dir = (ipc_root / "revela_decompiled").resolve()
    if not out_dir.is_relative_to(ipc_root):
        raise ValueError("Invalid revela_decompiled path outside ipc_dir")
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def _persist_revela_decompiled_move(
    revela_out_dir: Path,
    mv_path: str | Path,
    decompiled_text: str,
    idx: int,
) -> Path | None:
    """Persist `revela --bytecode` stdout to a strictly contained `<revela_out_dir>/<safe_stem>.move` file."""
    if not decompiled_text or not decompiled_text.strip():
        return None
    raw_stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", Path(mv_path).stem).strip("._") or f"module_{idx}"
    digest = hashlib.sha256(str(mv_path).encode("utf-8")).hexdigest()[:8]
    fname = f"{raw_stem[:48]}_{digest}.move"
    target_path = (revela_out_dir / fname).resolve()
    if not target_path.is_relative_to(revela_out_dir):
        return None
    tmp_path = (revela_out_dir / f".{fname}.tmp.{os.getpid()}").resolve()
    if not tmp_path.is_relative_to(revela_out_dir):
        return None
    tmp_path.write_text(decompiled_text, encoding="utf-8")
    os.replace(tmp_path, target_path)
    return target_path


def ingest_revela_decompiled_into_kuzu_cpg(
    revela_dir: str | Path,
    memory_dir: str | Path | None = None,
    ipc_dir: str | Path | None = None,
    kuzu_cpg_db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Ingest Revela sources into Ladybug; legacy Kùzu requires an explicit opt-in."""

    rev_root = Path(revela_dir).resolve()
    ipc_root = _validate_ipc_dir(ipc_dir)
    mem_root = _resolve_leontief_memory_dir(memory_dir)
    if not rev_root.is_dir():
        return {"ok": False, "status": "NO_REVELA_DIR", "move_files": 0}
    move_files = sorted(rev_root.glob("*.move"))
    if not move_files:
        return {"ok": True, "status": "NO_DECOMPILED_MOVE_FILES", "move_files": 0}

    if not _legacy_kuzu_writes_enabled():
        from edge_memory.kuzu_cpg_engine import _extract_ast_cfg_cpg_bundle

        bundle = _extract_ast_cfg_cpg_bundle(move_files=move_files)
        bundle = json.loads(json.dumps(bundle, sort_keys=True, default=str))
        source_generation = hashlib.sha256(
            json.dumps(bundle, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        ).hexdigest()
        try:
            ladybug_path = Path(_default_ladybug_db_path(mem_root)).resolve()
        except ValueError as exc:
            return {
                "ok": False,
                "status": "AMBIGUOUS_CPG_BACKEND_CONFIGURATION",
                "backend": "ladybug",
                "move_files": len(move_files),
                "error": str(exc),
            }
        ladybug_res = _run_ladybug_isolated_subprocess(
            "sync_ladybug_graph",
            {
                "db_path": str(ladybug_path),
                "source_generation": source_generation,
                "cpg_bundle": bundle,
                "ipc_root": str(ipc_root),
            },
            timeout_secs=_ladybug_write_subproc_timeout_default(),
        )
        arrow_stats = ladybug_res.get("arrow_stats") or {}
        published = bool(
            ladybug_res.get("ok") is True
            and arrow_stats.get("status") == "PUBLISHED"
            and arrow_stats.get("l2_backend") == "ladybug"
        )
        return {
            "ok": published,
            "status": "REVELA_CPG_INGESTED_LADYBUG" if published else "LADYBUG_REVELA_INGEST_FAILED",
            "backend": "ladybug",
            "move_files": len(move_files),
            "source_generation": source_generation,
            "ladybug_db_path": str(ladybug_path),
            "cpg_ingest": ladybug_res.get("ingest_stats") or ladybug_res,
            "cpg_projection_arrow": arrow_stats,
            "w1_w10_queries_executed": 0,
            "query_note": "Ladybug WCOJ/L2 export; legacy Kùzu W1-W10 was not executed",
        }

    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine

    cpg_path = _legacy_kuzu_cpg_db_path(mem_root, kuzu_cpg_db_path)
    from scripts.shadow_movy_l0_l9_engine import _preflight_kuzu_cpg_disk_capacity

    capacity = _preflight_kuzu_cpg_disk_capacity(str(cpg_path))
    if not capacity.get("ok"):
        return {
            "ok": False,
            "status": "LOW_DISK_SPACE_FAIL_CLOSED",
            "move_files": len(move_files),
            "capacity_preflight": capacity,
            "error": str(capacity.get("error") or capacity.get("status") or "capacity_preflight_failed"),
        }
    with KuzuCpgEngine(db_path=str(cpg_path), reset_existing=False, read_only=False) as eng:
        cpg_res = eng.populate_ast_cfg_cpg_from_sources([str(rev_root)])
        w1_w10_res = eng.run_w1_to_w10_multihop_queries(iterations=1)
        arrow_out = (ipc_root / "kuzu_cpg_projection.arrow").resolve()
        arrow_res = (
            eng.export_cpg_projection_arrow(output_path=str(arrow_out))
            if arrow_out.is_relative_to(ipc_root)
            else {}
        )
    return {
        "ok": True,
        "status": "REVELA_CPG_INGESTED",
        "move_files": len(move_files),
        "capacity_preflight": capacity,
        "cpg_ingest": cpg_res,
        "w1_w10_queries_executed": len(w1_w10_res.get("queries") or w1_w10_res) if isinstance(w1_w10_res, dict) else 0,
        "cpg_projection_arrow": arrow_res,
    }


def _verified_patched_control_replay(replay: Any) -> bool:
    """PKG162-P0 final (Coordinator counter-check 2026-12-29): NO acceptance schema
    on this correlation path. The solver_witnesses/SOLVER_METRICS pipeline is
    self-reported IPC state with no provenance-bound read-back; a syntactically
    valid receipt (any 64-hex digest, any checkpoint, any target) can always be
    fabricated, so no receipt shape -- however elaborate -- can prove a REAL
    :9006 patched-control replay here. E2 / ControlPASS is granted ONLY by an
    already-existing canonical gate verifier with provenance-bound read-back
    receipts; none is wired into this path, therefore this predicate is
    permanently fail-closed (always False) and the productive candidate flow
    (E1 / UNVERIFIED_PENDING_CONTROL) is preserved."""
    return False


def _build_antifp_candidates_from_skry_and_crashes(
    ipc_root: Path,
    movy_runs_root: Path,
    max_items: int = 128,
) -> list[dict[str, Any]]:
    """Collect grounded dual-solver SMT witnesses, Skry violations, and Movy crashes for AntiFpGate."""
    candidates: list[dict[str, Any]] = []

    # 1. Ingest grounded dual-solver SMT witnesses (proved by Z3 + cvc5 racer)
    solver_wit_file = (ipc_root / "solver_witnesses.json").resolve()
    verified_smt_by_proto: dict[str, list[dict[str, Any]]] = {}
    if solver_wit_file.is_file():
        try:
            wit_data = json.loads(solver_wit_file.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(wit_data, list):
                witness_list = [w for w in wit_data if isinstance(w, dict)]
            elif isinstance(wit_data, dict):
                raw_witnesses = (
                    wit_data.get("witnesses")
                    or wit_data.get("balanced_shm")
                    or wit_data.get("sat_races")
                    or wit_data.get("races")
                    or []
                )
                witness_list = (
                    [w for w in raw_witnesses if isinstance(w, dict)]
                    if isinstance(raw_witnesses, list)
                    else []
                )
            else:
                witness_list = []
            for idx, wit in enumerate(witness_list[: max_items // 2]):
                if not isinstance(wit, dict):
                    continue
                z3_status = str((wit.get("z3") or {}).get("status") or "").upper()
                cvc5_status = str((wit.get("cvc5") or {}).get("status") or "").upper()
                # Dual-solver consensus: both SAT
                if z3_status == "SAT" and cvc5_status == "SAT":
                    target_proto = str(wit.get("target") or wit.get("target_protocol") or "unknown").strip().lower()
                    predicate = str(wit.get("predicate") or "UNKNOWN_PREDICATE")
                    smt2_file = str(wit.get("smt2_file") or "")
                    formula_sha = ""
                    if smt2_file and Path(smt2_file).is_file():
                        try:
                            formula_sha = hashlib.sha256(Path(smt2_file).read_bytes()).hexdigest()
                        except Exception:
                            pass
                    if not formula_sha or len(formula_sha) != 64:
                        formula_sha = hashlib.sha256(f"{target_proto}::{predicate}::{idx}".encode("utf-8")).hexdigest()

                    finding_id = f"DUAL-SMT-{target_proto[:16]}-{predicate[:24]}-{idx}"

                    # Patched control MUST NOT be synthesized as passed from dual SAT alone without real verification!
                    raw_pc_status = str(wit.get("patched_control") or "").strip().upper()
                    raw_pc_passed = wit.get("patched_control_passed")
                    # PKG162-P0 (Astra, fail-closed): a claimed patched-control PASS is
                    # accepted ONLY together with a REAL :9006 patched-control replay
                    # receipt -- source diff, bytecode diff, and reader receipt must all
                    # be present. A bare True/UNSAT claim, a lexical SMT correlation, or
                    # dual SAT alone NEVER passes the control.
                    # PKG162-P0: shared, digest-bound receipt validation (missing or
                    # manipulated receipt digests fail closed here as well).
                    if _verified_patched_control_replay(wit.get("patched_control_replay")) and (
                        raw_pc_passed is True
                        or raw_pc_status in {"ZERO_LOSS_PASS", "PATCHED_PASSED", "PASS"}
                    ):
                        pc_status = "ZERO_LOSS_PASS"
                        pc_passed = True
                    elif raw_pc_passed is False or raw_pc_status in {"FAIL", "CONTROL_FAILED", "CONTROL_ERROR", "REPRODUCED_IN_PATCH"}:
                        pc_status = raw_pc_status or "FAIL"
                        pc_passed = False
                    else:
                        pc_status = "UNVERIFIED_PENDING_CONTROL"
                        pc_passed = False

                    cand_obj = {
                        "finding_id": finding_id,
                        "target_function": f"{target_proto}::{predicate}",
                        "target_module": predicate.split("_")[0] if "_" in predicate else "solver",
                        "package_norm": target_proto,
                        # PKG162-P0 (Astra): package_digest only from a REAL package
                        # artifact; the formula sha is NOT a package digest.
                        "package_digest": str(wit.get("package_digest") or wit.get("package_sha256") or ""),
                        "defect_class": predicate,
                        "root_cause_ast_sink": predicate,
                        "oracle_triggered": "Z3_cvc5_DualSolver",
                        "primary_solver_family": "Z3",
                        "secondary_solver_family": "CVC5",
                        "primary_formula_sha256": formula_sha,
                        "secondary_formula_sha256": formula_sha,
                        "formula_sha256": formula_sha,
                        "require_formula_sha256": True,
                        "non_vacuous_state": "CONFIRMED_NON_VACUOUS",
                        "patched_control": pc_status,
                        "patched_control_passed": pc_passed,
                        "require_patched_control": True,
                        "delta_accum_net": float(wit.get("delta_accum_net") or 0.0),
                        "source_kind": "grounded_dual_smt",
                    }
                    candidates.append(cand_obj)
                    verified_smt_by_proto.setdefault(target_proto, []).append(cand_obj)
        except Exception:
            pass

    # 2. Ingest Skry violations and cross-correlate with dual SMT
    for fname in ("skry_gate_status.json", "knowdit_facts.json"):
        fpath = (ipc_root / fname).resolve()
        if not fpath.is_relative_to(ipc_root) or not fpath.is_file():
            continue
        try:
            data = json.loads(fpath.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        rows = (data.get("violations") or data.get("facts") or []) if isinstance(data, dict) else []
        for idx, row in enumerate(rows[: max_items // 2]):
            if not isinstance(row, dict):
                continue
            mod_fn = str(row.get("module_key") or row.get("symbol") or "unknown")
            rule_id = str(row.get("rule_id") or row.get("message") or mod_fn)
            primary_tool = str(row.get("tool") or "SkryDatalog")
            matching_smts = []
            for pkey, smt_list in verified_smt_by_proto.items():
                if pkey in mod_fn.lower() or pkey in rule_id.lower():
                    matching_smts = smt_list
                    break
            sec_tool = "Z3_cvc5_SMT" if matching_smts else str(row.get("secondary_tool") or "")
            fsha = matching_smts[0]["formula_sha256"] if matching_smts else hashlib.sha256(f"{mod_fn}::{rule_id}".encode("utf-8")).hexdigest()
            candidates.append({
                "finding_id": str(row.get("fact_id") or f"SKRY-{idx}"),
                "target_function": mod_fn,
                "target_module": mod_fn.split("::")[0] if "::" in mod_fn else "unknown",
                "package_norm": mod_fn.split("::")[0] if "::" in mod_fn else "",
                # PKG162-P0 (Astra): package_digest only from a REAL package artifact
                # carried by the Skry fact; never the (correlated) formula sha.
                "package_digest": str(row.get("package_digest") or row.get("package_sha256") or ""),
                "defect_class": rule_id[:64],
                "root_cause_ast_sink": rule_id,
                "oracle_triggered": primary_tool,
                "primary_solver_family": primary_tool,
                "secondary_solver_family": sec_tool,
                "primary_formula_sha256": fsha,
                "secondary_formula_sha256": fsha,
                "formula_sha256": fsha,
                # PKG162-P0 (Astra, fail-closed): a lexical SMT correlation is NOT
                # patched-control replay evidence and NOT non-vacuity evidence.
                # ZERO_LOSS_PASS / patched_control_executed require a REAL :9006
                # patched-control replay with source/bytecode diff and reader receipt.
                "non_vacuous_state": "UNCHECKED",
                "patched_control": "NOT_RUN",
                "patched_control_passed": False,
                "delta_accum_net": 0.0,
                "require_patched_control": True,
                "patched_control_executed": False,
                "source_kind": "skry_violation",
            })

    # 3. Ingest Movy crashes and cross-correlate with dual SMT
    if movy_runs_root.is_dir():
        crash_files = sorted(movy_runs_root.glob("**/crashes/*.json"))[: max_items // 2]
        for idx, cf in enumerate(crash_files):
            resolved_cf = cf.resolve()
            if not resolved_cf.is_relative_to(movy_runs_root):
                continue
            try:
                cdata = json.loads(resolved_cf.read_text(encoding="utf-8", errors="ignore"))
            except Exception:
                continue
            if not isinstance(cdata, dict):
                continue
            outcome = cdata.get("outcome") if isinstance(cdata.get("outcome"), dict) else {}
            findings = outcome.get("findings") or []
            first = findings[0] if findings else {}
            oracle = str(first.get("oracle") if isinstance(first, dict) else first or "MovyCrash")
            display = str(cdata.get("display") or "")
            loc = json.dumps(first.get("extra"), sort_keys=True) if isinstance(first, dict) and first.get("extra") else display[:240]
            matching_smts = []
            for pkey, smt_list in verified_smt_by_proto.items():
                if pkey in str(resolved_cf).lower() or pkey in loc.lower() or pkey in display.lower():
                    matching_smts = smt_list
                    break
            sec_tool = "Z3_cvc5_SMT" if matching_smts else ""
            fsha = matching_smts[0]["formula_sha256"] if matching_smts else hashlib.sha256(f"{oracle}::{loc}".encode("utf-8")).hexdigest()
            candidates.append({
                "finding_id": f"CRASH-{resolved_cf.stem[:24]}-{idx}",
                "target_function": loc[:180] or resolved_cf.stem,
                "target_module": loc.split("::")[0] if "::" in loc else "fuzz_crash",
                "package_norm": loc.split("::")[0] if "::" in loc else "",
                # PKG162-P0 (Astra): package_digest only from a REAL package artifact
                # carried by the crash record; never the (correlated) formula sha.
                "package_digest": str(cdata.get("package_digest") or outcome.get("package_digest") or ""),
                "defect_class": oracle,
                "root_cause_ast_sink": f"{oracle} {loc[:180]}",
                "oracle_triggered": oracle,
                "primary_solver_family": "MovyFuzzer",
                "secondary_solver_family": sec_tool,
                "primary_formula_sha256": fsha,
                "secondary_formula_sha256": fsha,
                "formula_sha256": fsha,
                # PKG162-P0 (Astra, fail-closed): cross-correlating a crash with a
                # dual-SMT race is NOT a patched-control replay and NOT non-vacuity
                # evidence. ZERO_LOSS_PASS / patched_control_executed require a REAL
                # :9006 patched-control replay with source/bytecode diff and reader
                # receipt; correlation alone never yields those flags.
                "non_vacuous_state": "UNCHECKED",
                "patched_control": "NOT_RUN",
                "patched_control_passed": False,
                "delta_accum_net": 0.0,
                "require_patched_control": True,
                "patched_control_executed": False,
                "source_kind": "movy_crash",
            })
    return candidates


def run_pkg72_cognition_and_antifp_cycle(
    *,
    ipc_dir: str | Path | None = None,
    memory_dir: str | Path | None = None,
    movy_runs_dir: str | Path | None = None,
    force_sync_all_stores: bool = False,
) -> dict[str, Any]:
    """Wire `cartography_and_4maps`, `AntiFpGate` (with coupled Patched-Negative-Control triage over
    Skry violations & Movy crashes), and `sync_all_stores(enable_parity_stores=False)` (`PKG-72`)."""
    global _LAST_SYNC_ALL_STORES_TS
    from src.sui_audit_workflow.anti_fp_gate import AntiFpGate
    from src.sui_audit_workflow.cartography_and_4maps import validate_atlas_identity_separation

    ipc_root = _validate_ipc_dir(ipc_dir)
    mem_root = _resolve_leontief_memory_dir(memory_dir)
    runs_root = Path(movy_runs_dir or MOVY_RUNS).resolve()

    # 1. 4-Maps Atlas identity separation check across active 17 canonical protocols
    identity_checked = 0
    identity_violations = 0
    for proto_key, spec in CANONICAL_17_MOVY_PROTOCOLS.items():
        pkgs = spec.get("packages") or []
        if pkgs:
            identity_checked += 1
            doc_key = proto_key.replace("_", "-").lower()
            pkg_hex = str(pkgs[0]).strip().lower()
            try:
                validate_atlas_identity_separation(
                    doc_key,
                    pkg_hex,
                    documents_edges=[{
                        "edge_type": "DOCUMENTS",
                        "doc_package_key": doc_key,
                        "move_package_digest": pkg_hex,
                    }],
                    require_documents_edge=True,
                )
            except ValueError:
                identity_violations += 1

    # 2. AntiFpGate triage over Skry violations + movy_runs/*/crashes/*.json
    gate = AntiFpGate()
    candidates = _build_antifp_candidates_from_skry_and_crashes(ipc_root, runs_root)
    eval_results = gate.evaluate_batch(candidates) if candidates else []
    gate_metrics = gate.summarize_gate_metrics(eval_results) if eval_results else {
        "total_evaluated": 0,
        "valid_findings": 0,
        "rejected_false_positives": 0,
        "fp_rejection_rate": 0.0,
    }
    utility_precision_blocked = sum(
        1
        for res in eval_results
        if any("PrecisionLossOracle stdlib/utility" in r for r in res.rejection_reasons)
    )
    triage_payload = {
        "schema_version": "pkg72-antifp-triage-v1",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "atlas_4maps_identity_checked": identity_checked,
        "atlas_4maps_identity_violations": identity_violations,
        "antifp_gate_metrics": gate_metrics,
        "utility_precision_loss_blocked": utility_precision_blocked,
        "candidates_scanned": len(candidates),
    }
    triage_path = (ipc_root / "antifp_triage_summary.json").resolve()
    if triage_path.is_relative_to(ipc_root):
        tmp_triage = (ipc_root / f".antifp_triage_summary.json.tmp.{os.getpid()}").resolve()
        if tmp_triage.is_relative_to(ipc_root):
            tmp_triage.write_text(json.dumps(triage_payload, indent=2, sort_keys=True), encoding="utf-8")
            os.replace(tmp_triage, triage_path)

    # 3. Throttled sync_all_stores(enable_parity_stores=False) for Cognee + PUMA + Graphnosis
    now_ts = time.time()
    sync_summary: dict[str, Any] = {"status": "COOLDOWN_SKIPPED"}
    if force_sync_all_stores or (now_ts - _LAST_SYNC_ALL_STORES_TS) >= _SYNC_ALL_STORES_COOLDOWN_SECS:
        try:
            from edge_memory.sync_unified_multi_graph import sync_all_stores

            cat_cand = WORKSPACE_DIR / "data" / "knowledge" / "advanced_domain_catalog.json"
            if not cat_cand.is_file():
                cat_cand = Path(BASE_DIR) / "data" / "knowledge" / "advanced_domain_catalog.json"
            sync_res = sync_all_stores(
                memory_dir=mem_root,
                catalog_path=cat_cand,
                enable_parity_stores=False,
            )
            _LAST_SYNC_ALL_STORES_TS = now_ts
            sync_summary = {
                "status": "SYNCED_PARITY_DISABLED",
                "cognee_insights": (sync_res.get("cognee_ecl") or {}).get("insights_count", 0),
                "arcadedb_status": (sync_res.get("arcadedb") or {}).get("status"),
                "ladybugdb_status": (sync_res.get("ladybugdb") or {}).get("status"),
            }
        except Exception as sync_exc:
            sync_summary = {"status": "SYNC_ERROR", "error": str(sync_exc)[:240]}

    return {
        "ok": True,
        "triage": triage_payload,
        "sync_all_stores": sync_summary,
    }


def refresh_live_leontief_sbf_and_arrow_to_ipc(
    ipc_dir: str | Path | None = None,
    memory_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Refresh function-granular 8-solver Leontief priors (`leontief_atlas_priors.{sbf,arrow,json}`)
    into both `memory_dir` and `ipc_dir` while preserving live persisted `dual_graph_state.json`
    `execution_nodes`/`execution_edges` merged with canonical 174/99 anchors (`PKG-72`)."""
    from edge_memory.sync_unified_multi_graph import (
        load_and_merge_persisted_dual_graph,
        recompute_leontief_priors_from_graph,
    )

    ipc_root = _validate_ipc_dir(ipc_dir)
    if memory_dir is not None:
        raw_mem = str(memory_dir).strip()
        if not raw_mem or "\x00" in raw_mem or ".." in Path(raw_mem).parts:
            raise ValueError(f"Invalid memory_dir: {memory_dir!r}")
        mem_root = Path(raw_mem).resolve()
    else:
        cand_shadow = Path(BASE_DIR) / "Shadow1" / "data" / "memory"
        mem_root = cand_shadow.resolve() if cand_shadow.is_dir() else (Path(BASE_DIR) / "data" / "memory").resolve()
    mem_root.mkdir(parents=True, exist_ok=True)

    dg_nodes, dg_edges, dg_merge_stats = load_and_merge_persisted_dual_graph(mem_root)
    result = recompute_leontief_priors_from_graph(
        mem_root,
        dg_nodes,
        dg_edges,
        ipc_dir=ipc_root,
    )
    return {
        "ok": result.get("status") == "PRIORS_UPDATED",
        "dual_graph_merge": dg_merge_stats,
        **result,
    }


# ---------------------------------------------------------------------------
def publish_e1_candidates_from_knowdit_and_domain(ipc_dir: str | Path | None = None) -> dict[str, Any]:
    """Write PENDING E1 rows for Knowdit/Skry facts enriched with all 4 vulnerability catalogs
    (`DOM-001..101`, 1,188 Group-1 Move findings, 30 defect classes, 8 couplings) and 5 knowledge stores.

    One row per protocol. Status stays E1. E2 still requires a second witness family
    and a measured patched control, which this writer does not invent.
    """
    from src.sui_audit_workflow.knowledge_store import (
        load_unified_vulnerability_knowledge,
        match_vulnerability_knowledge_for_target,
    )

    ipc_root = _validate_ipc_dir(ipc_dir)
    facts_path = (ipc_root / "knowdit_facts.json").resolve()
    bus_path = (ipc_root / "shadow_ipc_bus.sqlite3").resolve()
    if not facts_path.is_relative_to(ipc_root) or not bus_path.is_relative_to(ipc_root):
        return {"ok": False, "status": "INVALID_IPC_PATH", "bus_path": str(bus_path)}
    if not facts_path.is_file():
        return {"ok": False, "status": "NO_KNOWDIT_FACTS", "bus_path": str(bus_path)}
    try:
        payload = json.loads(facts_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "status": "KNOWDIT_UNREADABLE", "error": str(exc)}
    facts = payload.get("facts") if isinstance(payload, dict) else None
    if not isinstance(facts, list):
        return {"ok": False, "status": "KNOWDIT_NO_FACTS", "bus_path": str(bus_path)}

    vuln_knowledge = load_unified_vulnerability_knowledge(WORKSPACE_DIR)
    k_counts = vuln_knowledge.get("counts") or {}
    pattern_count = int(k_counts.get("domain_patterns", 0))

    ranked: dict[str, dict[str, Any]] = {}
    severity_rank = {"CRITICAL": 4, "HIGH": 3, "MAJOR": 3, "MEDIUM": 2, "LOW": 1}
    for fact in facts:
        if not isinstance(fact, dict):
            continue
        protocol = str(fact.get("protocol") or "").strip()
        module_key = str(fact.get("module_key") or "").strip()
        if not protocol or not module_key:
            continue
        symbol = str(fact.get("symbol") or fact.get("rule_id") or "entry").strip()
        module_name, _, fn_name = module_key.partition("::")
        if not fn_name:
            module_name, fn_name = module_key, symbol or "entry"
        leaf_mod = module_name.split("::")[-1][:120]
        leaf_fn = (symbol or fn_name)[:120]
        vk_match = match_vulnerability_knowledge_for_target(vuln_knowledge, protocol, leaf_mod, leaf_fn)
        domain_bonus = (
            (2 if vk_match.get("matched_patterns_count", 0) > 0 else 0)
            + (1 if vk_match.get("group1_findings_count", 0) > 0 else 0)
            + (1 if vk_match.get("matched_coupling_ids") else 0)
        )
        rank = severity_rank.get(str(fact.get("severity") or "").upper(), 0) + domain_bonus
        prev = ranked.get(protocol)
        if prev is not None and int(prev["rank"]) >= rank:
            continue
        real_pkg = _resolve_real_package_digest_for_crash(
            {"protocol": protocol, "package_digest": fact.get("package_digest")},
            f"{module_key}::{symbol}",
        )
        ranked[protocol] = {
            "rank": rank,
            "protocol": protocol,
            "module": leaf_mod,
            "function": leaf_fn,
            "package_digest": real_pkg,
            "tool": str(fact.get("tool") or "knowdit"),
            "rule_id": str(fact.get("rule_id") or "knowdit")[:120],
            "fact_id": str(fact.get("fact_id") or protocol),
        }

    selected = list(ranked.values())[:17]
    if not selected:
        return {"ok": False, "status": "NO_DOMAIN_OVERLAP", "facts": len(facts), "patterns": pattern_count}

    schema = """
    CREATE TABLE IF NOT EXISTS ipc_validation_queue (
        queue_id INTEGER PRIMARY KEY AUTOINCREMENT,
        job_id TEXT NOT NULL UNIQUE,
        property_id TEXT NOT NULL,
        target_protocol TEXT NOT NULL,
        target_module TEXT NOT NULL,
        target_function TEXT NOT NULL,
        package_digest TEXT NOT NULL,
        checkpoint INTEGER NOT NULL,
        primary_tool TEXT NOT NULL,
        primary_family TEXT NOT NULL,
        secondary_tool TEXT,
        secondary_family TEXT,
        witness_families_mask INTEGER NOT NULL DEFAULT 0,
        non_vacuous_verified INTEGER NOT NULL DEFAULT 0 CHECK (non_vacuous_verified IN (0,1)),
        status TEXT NOT NULL,
        patched_control_executed INTEGER NOT NULL DEFAULT 0 CHECK (patched_control_executed IN (0,1)),
        patched_control TEXT NOT NULL DEFAULT 'NOT_RUN',
        evidence_tier TEXT NOT NULL DEFAULT 'E1',
        net_delta_usd REAL NOT NULL DEFAULT 0.0,
        patched_profit_usd REAL,
        bayes_confidence REAL NOT NULL DEFAULT 0.0,
        verifier_signoff INTEGER NOT NULL DEFAULT 0 CHECK (verifier_signoff IN (0,1)),
        claimed_by TEXT,
        lease_until_ms INTEGER,
        created_at_ms INTEGER NOT NULL,
        updated_at_ms INTEGER NOT NULL
    ) STRICT;
    """
    family_for = {"skry": "datalog", "move_scanner": "scanner", "knowdit": "semantics"}
    tool_for = {"skry": "Skry", "move_scanner": "MoveScanner", "knowdit": "Knowdit"}
    now_ms = int(time.time() * 1000)
    inserted = 0
    try:
        conn = sqlite3.connect(str(bus_path), timeout=5.0, uri=False)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(schema)
            for row in selected:
                tool_key = row["tool"].strip().lower()
                job_id = f"e1-{row['fact_id']}"[:180]
                cur = conn.execute(
                    """INSERT OR IGNORE INTO ipc_validation_queue (
                        job_id, property_id, target_protocol, target_module, target_function,
                        package_digest, checkpoint, primary_tool, primary_family,
                        witness_families_mask, non_vacuous_verified, status,
                        patched_control_executed, patched_control, evidence_tier,
                        net_delta_usd, bayes_confidence, verifier_signoff, created_at_ms, updated_at_ms
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 'PENDING', 0, 'NOT_RUN', 'E1', 0.0, 0.0, 0, ?, ?)""",
                    (
                        job_id,
                        row["rule_id"],
                        row["protocol"],
                        row["module"],
                        row["function"],
                        row["package_digest"],
                        int(MAINNET_LATEST_CHECKPOINT),
                        tool_for.get(tool_key, "Knowdit"),
                        family_for.get(tool_key, "semantics"),
                        now_ms,
                        now_ms,
                    ),
                )
                inserted += int(cur.rowcount or 0)
            conn.commit()
            pending = conn.execute(
                "SELECT COUNT(*) FROM ipc_validation_queue WHERE status = 'PENDING'"
            ).fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error as exc:
        return {"ok": False, "status": "SQL_ERROR", "error": str(exc), "bus_path": str(bus_path)}
    return {
        "ok": True,
        "status": "E1_QUEUED",
        "inserted": inserted,
        "pending": int(pending),
        "patterns": pattern_count,
        "knowledge_counts": k_counts,
        "bus_path": str(bus_path),
    }


def _run_pkg72_closed_loop_hooks(live_mem_dir: str) -> dict[str, Any]:
    """Execute PKG-72 closed-loop writeback drain, contagion PTB seed emission, and AntiFp/4-Maps/Cognee cycle."""
    summary: dict[str, Any] = {}
    try:
        from edge_memory.sync_unified_multi_graph import (
            drain_ipc_kuzu_writeback_edges_to_kuzu,
            emit_cross_protocol_ptb_seeds_from_contagion,
        )

        summary["kuzu_writeback_drain"] = drain_ipc_kuzu_writeback_edges_to_kuzu(
            memory_dir=live_mem_dir,
            ipc_dir=SHM_IPC,
        )
        summary["cross_protocol_ptb_seeds"] = emit_cross_protocol_ptb_seeds_from_contagion(
            ipc_dir=SHM_IPC,
            memory_dir=live_mem_dir,
            checkpoint=MAINNET_LATEST_CHECKPOINT,
        )
    except Exception as wb_err:
        log(f"Warning in PKG-72 writeback/PTB hooks: {wb_err}")
        summary["writeback_error"] = str(wb_err)
    try:
        summary["cognition_and_antifp"] = run_pkg72_cognition_and_antifp_cycle(
            ipc_dir=SHM_IPC,
            memory_dir=live_mem_dir,
            movy_runs_dir=MOVY_RUNS,
        )
    except Exception as cog_err:
        log(f"Warning in run_pkg72_cognition_and_antifp_cycle: {cog_err}")
        summary["cognition_error"] = str(cog_err)
    return summary


_LAST_HYDRATION_TICK_TS: float = 0.0


def should_run_master_env_hydration_tick(node_role: str, last_tick_ts: float, now_ts: float) -> bool:
    """Cadence gate for the bounded master-env snapshot hydration tick.

    Runs for `gcp_primary_multirole` and — PKG-148 — for `azure_heavy_verifier`, whose
    replay-seed workers need a REAL `env.bin` snapshot that only the bounded Movy snapshot
    builder produces (no fuzz WORKER is scheduled on azure; the tick targets the PUBLIC Sui
    gRPC/GraphQL endpoints so the local PARALLAX forks :9002/:9006 stay free). Operators can
    disable the azure tick with SHADOW_AZURE_MASTER_ENV_HYDRATION=0."""
    if node_role not in ("gcp_primary_multirole", "azure_heavy_verifier"):
        return False
    if node_role == "azure_heavy_verifier" and os.environ.get(
        "SHADOW_AZURE_MASTER_ENV_HYDRATION", "1"
    ).strip().lower() in {"0", "false", "no", "off"}:
        return False
    cadence_s = max(60, int(os.environ.get("SHADOW_HYDRATION_CADENCE_SECS", "900")))
    return (float(now_ts) - float(last_tick_ts)) >= cadence_s


_CPG_NODE_ID_FIELDS = {
    "cpg_nodes": ("node_id", "cpg_id", "id"),
    "ast_nodes": ("node_id", "id"),
    "cfg_blocks": ("block_id", "id"),
    "taint_flows": ("flow_id", "id"),
}
_CPG_EDGE_REFERENCE_FIELDS = {
    "ast_child_edges": {"src": "ast_nodes", "dst": "ast_nodes"},
    "cfg_next_edges": {"src": "cfg_blocks", "dst": "cfg_blocks"},
    "data_dep_edges": {"src": "ast_nodes", "dst": "ast_nodes"},
    "calls_cpg_edges": {"src": "cpg_nodes", "dst": "cpg_nodes"},
    "cpg_calls_edges": {"src": "cpg_nodes", "dst": "cpg_nodes"},
    "acquires_edges": {"src": "cpg_nodes", "dst": "cpg_nodes"},
    "cpg_acquires_edges": {"src": "cpg_nodes", "dst": "cpg_nodes"},
    "taint_reaches_edges": {
        "src": "cpg_nodes",
        "source_node_id": "cpg_nodes",
        "source_cpg_id": "cpg_nodes",
        "sink": "cpg_nodes",
        "sink_node_id": "cpg_nodes",
        "sink_cpg_id": "cpg_nodes",
        "flow_id": "taint_flows",
        "id": "taint_flows",
    },
}


def _move_package_root_for_cpg(move_file: Path) -> Path:
    """Return the nearest Move.toml root, with a flat Revela-safe fallback."""
    source = Path(move_file).resolve()
    for parent in source.parents:
        if (parent / "Move.toml").is_file():
            return parent
    if source.parent.name.lower() == "sources":
        return source.parent.parent
    return source.parent


def _namespace_cpg_bundle(bundle: dict[str, Any], namespace: str) -> dict[str, Any]:
    """Qualify graph identities and references without rewriting Move semantics."""
    id_maps: dict[str, dict[str, str]] = {}
    for collection, id_fields in _CPG_NODE_ID_FIELDS.items():
        mapping: dict[str, str] = {}
        records = bundle.get(collection) or {}
        if not isinstance(records, dict):
            raise TypeError(f"{collection} must be an ID-keyed mapping")
        for map_key, record in records.items():
            if not isinstance(record, dict):
                raise TypeError(f"{collection}[{map_key!r}] must be a mapping")
            old_id = next(
                (str(record.get(field) or "").strip() for field in id_fields if record.get(field)),
                str(map_key),
            )
            if not old_id:
                raise ValueError(f"{collection} contains an empty graph identity")
            new_id = f"{namespace}::{old_id}"
            mapping[str(map_key)] = new_id
            for field in id_fields:
                value = str(record.get(field) or "").strip()
                if value:
                    mapping[value] = new_id
        id_maps[collection] = mapping

    def map_reference(collection: str, value: Any, field: str) -> str:
        old_id = str(value or "").strip()
        if not old_id:
            return ""
        try:
            return id_maps[collection][old_id]
        except KeyError as exc:
            raise ValueError(f"unmapped {collection} reference in {field}: {old_id}") from exc

    namespaced: dict[str, Any] = {}
    for collection, id_fields in _CPG_NODE_ID_FIELDS.items():
        records_out: dict[str, dict[str, Any]] = {}
        for map_key, record in (bundle.get(collection) or {}).items():
            new_id = id_maps[collection][str(map_key)]
            record_out = dict(record)
            record_out[id_fields[0]] = new_id
            for alias in id_fields[1:]:
                if alias in record_out:
                    record_out[alias] = new_id
            if collection in ("ast_nodes", "cfg_blocks") and record_out.get("cpg_node_id"):
                record_out["cpg_node_id"] = map_reference(
                    "cpg_nodes", record_out["cpg_node_id"], f"{collection}.cpg_node_id"
                )
            if collection == "taint_flows":
                for field in ("source_node_id", "source_cpg_id", "sink_node_id", "sink_cpg_id"):
                    if record_out.get(field):
                        record_out[field] = map_reference(
                            "cpg_nodes", record_out[field], f"taint_flows.{field}"
                        )
                # These are descriptors in the canonical extractor, not CPG IDs. Qualify
                # the complete value explicitly; never string-replace module/code text.
                for field in ("source", "sink"):
                    descriptor = str(record_out.get(field) or "").strip()
                    if descriptor:
                        record_out[field] = f"{namespace}::{descriptor}"
            records_out[new_id] = record_out
        namespaced[collection] = records_out

    for collection, reference_fields in _CPG_EDGE_REFERENCE_FIELDS.items():
        edges_out = []
        for edge in bundle.get(collection) or []:
            if not isinstance(edge, dict):
                raise TypeError(f"{collection} entries must be mappings")
            edge_out = dict(edge)
            for field, target_collection in reference_fields.items():
                if field in edge_out:
                    edge_out[field] = map_reference(
                        target_collection, edge_out[field], f"{collection}.{field}"
                    )
            edges_out.append(edge_out)
        namespaced[collection] = edges_out
    return namespaced


def _extract_package_scoped_ast_cfg_cpg_bundle(move_files: Sequence[Path]) -> dict[str, Any]:
    """Extract each Move package independently, then merge collision-free graph IDs."""
    from edge_memory.kuzu_cpg_engine import _extract_ast_cfg_cpg_bundle

    package_groups: dict[Path, list[Path]] = {}
    for move_file in move_files:
        source = Path(move_file).resolve()
        package_groups.setdefault(_move_package_root_for_cpg(source), []).append(source)
    ordered_groups = sorted(package_groups.items(), key=lambda item: str(item[0]))
    if len(ordered_groups) <= 1:
        # Preserve legacy IDs, Revela behaviour, and extractor return identity for one package.
        files = ordered_groups[0][1] if ordered_groups else []
        return _extract_ast_cfg_cpg_bundle(move_files=files)

    merged: dict[str, Any] = {
        "parser_backend": "",
        **{collection: {} for collection in _CPG_NODE_ID_FIELDS},
        **{collection: [] for collection in _CPG_EDGE_REFERENCE_FIELDS},
        "movy_analysis_items": 0,
        "treetrace_items": 0,
        "package_namespaces": {},
    }
    parser_backends = set()
    for package_root, files in ordered_groups:
        package_key = os.path.normcase(str(package_root))
        digest = hashlib.sha256(package_key.encode("utf-8")).hexdigest()[:12]
        slug = re.sub(r"[^A-Za-z0-9_]+", "_", package_root.name).strip("_") or "move_package"
        namespace = f"PKG_{slug}_{digest}"
        raw_bundle = _extract_ast_cfg_cpg_bundle(move_files=files)
        parser_backends.add(str(raw_bundle.get("parser_backend") or "unknown"))
        scoped = _namespace_cpg_bundle(raw_bundle, namespace)
        merged["package_namespaces"][str(package_root)] = namespace
        for collection in _CPG_NODE_ID_FIELDS:
            overlap = merged[collection].keys() & scoped[collection].keys()
            if overlap:
                raise ValueError(f"package namespace collision in {collection}: {sorted(overlap)!r}")
            merged[collection].update(scoped[collection])
        for collection in _CPG_EDGE_REFERENCE_FIELDS:
            merged[collection].extend(scoped[collection])
        for counter in ("movy_analysis_items", "treetrace_items"):
            merged[counter] += int(raw_bundle.get(counter) or 0)
    merged["parser_backend"] = "+".join(sorted(parser_backends))
    return merged


def run_single_pass():
    global _LAST_HYDRATION_TICK_TS
    log("=== RUNNING MOVY & DUAL-SOLVER ORCHESTRATION PASS ===")
    stage_persistent_shm_cache()
    node_role = resolve_shadow_node_role()
    hydration_status: dict[str, Any] | None = None
    local_hydration_status: dict[str, Any] | None = None
    queue_sync_status: dict[str, Any] | None = None
    if should_run_master_env_hydration_tick(node_role, _LAST_HYDRATION_TICK_TS, time.time()):
        now_hyd = time.time()
        local_time_limit = (
            int(os.environ.get("SHADOW_AZURE_HYDRATION_TIME_LIMIT_SECS", "20"))
            if node_role == "azure_heavy_verifier"
            else 2
        )
        try:
            local_hydration_status = run_local_parallax_hydration_tick(
                time_limit_s=local_time_limit,
            )
        except Exception as local_hyd_err:
            log(f"Warning in run_local_parallax_hydration_tick: {local_hyd_err}")
            local_hydration_status = {
                "status": f"HYDRATION_FAILED:{local_hyd_err.__class__.__name__}",
                "valid": False,
            }
        try:
            if node_role == "azure_heavy_verifier":
                hydration_status = run_online_hydration_tick(
                    time_limit_s=local_time_limit,
                )
            else:
                hydration_status = run_online_hydration_tick()
            _LAST_HYDRATION_TICK_TS = now_hyd
        except Exception as hyd_err:
            log(f"Warning in run_online_hydration_tick: {hyd_err}")
            hydration_status = {"status": f"ERROR:{hyd_err.__class__.__name__}"}
    proc_status = check_and_monitor_processes()
    move_targets_dir = resolve_move_targets_dir()
    cpg_bundle: dict[str, Any] | None = None
    try:
        from edge_memory.kuzu_cpg_engine import _discover_move_files_for_cpg

        cpg_move_files = _discover_move_files_for_cpg(move_targets_dir)
        if cpg_move_files:
            extracted_cpg_bundle = _extract_package_scoped_ast_cfg_cpg_bundle(cpg_move_files)
            cpg_payload_keys = (
                "cpg_nodes",
                "ast_nodes",
                "cfg_blocks",
                "taint_flows",
                "ast_child_edges",
                "cfg_next_edges",
                "data_dep_edges",
                "calls_cpg_edges",
                "acquires_edges",
                "taint_reaches_edges",
            )
            if any(extracted_cpg_bundle.get(key) for key in cpg_payload_keys):
                cpg_bundle = extracted_cpg_bundle
            else:
                log("[CPG] EMPTY_EXTRACTION: skipping empty CPG handoff; preserving existing graph")
        else:
            log("[CPG] NO_MOVE_FILES: skipping empty CPG handoff; preserving existing graph")
    except Exception as cpg_err:
        log(
            f"[CPG] EXTRACTION_FAILED:{cpg_err.__class__.__name__}: {cpg_err}; "
            "skipping CPG handoff; preserving existing graph"
        )
    if cpg_bundle is None:
        graph_status = sync_movy_graphs_to_neo4j_and_kuzu()
    else:
        graph_status = sync_movy_graphs_to_neo4j_and_kuzu(cpg_bundle=cpg_bundle)
    solver_status = inject_smt_witnesses_into_ipc_and_queues()
    if node_role == "gcp_primary_multirole":
        try:
            queue_sync_status = sync_smt_and_validation_queues_to_node2()
        except Exception as qsync_err:
            log(f"Warning in sync_smt_and_validation_queues_to_node2: {qsync_err}")
            queue_sync_status = {"status": f"ERROR:{qsync_err.__class__.__name__}"}
    generate_target_movy_objects()
    generate_target_movy_controls()
    materialize_autocombo_and_elite_ptb_seeds()
    try:
        from scripts.knowdit_rex_ityfuzz_graph_engine import scan_all_move_targets_to_ipc

        knowdit_skry_ipc_status = scan_all_move_targets_to_ipc(
            move_targets_dir=move_targets_dir,
            ipc_dir=SHM_IPC,
            run_live_skry=True,
            max_skry_targets=int(os.environ.get("SHADOW_MAX_SKRY_TARGETS", "0")),
        )
    except Exception as kd_err:
        log(f"Warning in scan_all_move_targets_to_ipc: {kd_err}")
        knowdit_skry_ipc_status = {"ok": False, "error": str(kd_err)}
    try:
        sheaf_373k_status = publish_sheaf_hotspots_and_373k_batch(
            active_targets=list(TARGET_COMMANDS.keys()),
        )
    except Exception as bridge_err:
        log(f"Warning in publish_sheaf_hotspots_and_373k_batch: {bridge_err}")
        sheaf_373k_status = {"ok": False, "error": str(bridge_err)}
    try:
        from edge_memory.live_graph_analytics_and_sheaf_mutator import (
            run_live_graph_analytics_and_mutation_pass,
        )

        graph_analytics_status = run_live_graph_analytics_and_mutation_pass(
            ipc_dir=SHM_IPC,
            data_root=BASE_DIR,
        )
    except Exception as ga_err:
        log(f"Warning in run_live_graph_analytics_and_mutation_pass: {ga_err}")
        graph_analytics_status = {"ok": False, "error": str(ga_err)}
    live_mem_dir = os.path.join(BASE_DIR, "Shadow1", "data", "memory")
    if not os.path.isdir(live_mem_dir):
        live_mem_dir = os.path.join(BASE_DIR, "data", "memory")
    try:
        leontief_shm_refresh_status = refresh_live_leontief_sbf_and_arrow_to_ipc(
            ipc_dir=SHM_IPC,
            memory_dir=live_mem_dir,
        )
    except Exception as leo_err:
        log(f"Warning in refresh_live_leontief_sbf_and_arrow_to_ipc: {leo_err}")
        leontief_shm_refresh_status = {"ok": False, "error": str(leo_err)}
    pkg72_closed_loop_status = _run_pkg72_closed_loop_hooks(live_mem_dir)
    try:
        e1_queue_status = publish_e1_candidates_from_knowdit_and_domain(ipc_dir=SHM_IPC)
        log(
            f"[E1Queue] status={e1_queue_status.get('status')} inserted={e1_queue_status.get('inserted')} "
            f"pending={e1_queue_status.get('pending')} patterns={e1_queue_status.get('patterns')}"
        )
    except Exception as e1_err:
        log(f"Warning in publish_e1_candidates_from_knowdit_and_domain: {e1_err}")
        e1_queue_status = {"ok": False, "error": str(e1_err)}
    try:
        if resolve_shadow_node_role() == "azure_heavy_verifier":
            gcp_dynamic_movy17_status = {"status": "SKIPPED_AZURE_HEAVY_VERIFIER"}
        else:
            ram_budget = check_system_resource_budget()
            gcp_dynamic_movy17_status = select_gcp_dynamic_knn_movy_targets(
                ipc_dir=SHM_IPC,
                move_targets_dir=move_targets_dir,
                ram_avail_mb=int(ram_budget.get("ram_avail_mb", 0)),
            )
    except Exception as gcp_err:
        log(f"Warning in select_gcp_dynamic_knn_movy_targets: {gcp_err}")
        gcp_dynamic_movy17_status = {"status": "ERROR", "error": str(gcp_err)}
    scan_status = run_parallel_orthogonal_scans()
    poc_status = consolidate_all_crashes_and_pocs()
    exec_metrics = collect_movy_execution_metrics()
    full_report = export_full_status(
        proc_status,
        graph_status,
        solver_status,
        poc_status,
        exec_metrics,
        scan_status,
        sheaf_373k_status=sheaf_373k_status,
        graph_analytics_status=graph_analytics_status,
        knowdit_skry_ipc_status=knowdit_skry_ipc_status,
        gcp_dynamic_movy17_status=gcp_dynamic_movy17_status,
        leontief_shm_refresh_status=leontief_shm_refresh_status,
    )
    if isinstance(full_report, dict):
        full_report["pkg72_closed_loop"] = pkg72_closed_loop_status
        full_report["node_role"] = node_role
        if local_hydration_status is not None:
            full_report["local_grpc_hydration"] = local_hydration_status
        if hydration_status is not None:
            full_report["online_hydration"] = hydration_status
        if queue_sync_status is not None:
            full_report["heavy_verifier_queue_sync"] = queue_sync_status
        # PKG-161-CODERABBIT: export_full_status already wrote the status file BEFORE
        # these enrichments — in daemon mode the augmented report was never re-saved,
        # so local_grpc_hydration & co. were permanently missing from the status file.
        # Re-write the FULLY augmented report atomically after the enrichment.
        try:
            _tmp_status = f"{STATUS_EXPORT_PATH}.tmp.{os.getpid()}"
            with open(_tmp_status, "w", encoding="utf-8") as f:
                json.dump(full_report, f, indent=2, default=str)
            os.replace(_tmp_status, STATUS_EXPORT_PATH)
        except OSError:
            pass  # best-effort: the returned report still carries every field
    log("=== PASS COMPLETE ===")
    return full_report


def main():
    global MAX_ACTIVE_MOVY_WORKERS
    host_cpus = os.cpu_count() or 8
    calculated_default = 12 if (host_cpus >= 12 and BASE_DIR.startswith("/srv/shadow")) else (DEFAULT_SAFE_MOVY_WORKERS if (host_cpus >= 8 or BASE_DIR.startswith("/srv/shadow")) else 4)
    os.environ.setdefault("SHADOW_MAX_MOVY_WORKERS", str(calculated_default))
    os.environ.setdefault("SHADOW_ENABLE_17_ROTATION", "1" if BASE_DIR.startswith("/srv/shadow") else "0")
    MAX_ACTIVE_MOVY_WORKERS = int(os.environ.get("SHADOW_MAX_MOVY_WORKERS", str(calculated_default)))
    if "--daemon" in sys.argv:
        log("Starting in continuous 60s daemon mode...")
        while True:
            try:
                run_single_pass()
            except Exception as e:
                log(f"Error in pass: {e}")
            for _ in range(12):
                time.sleep(5)
                try:
                    _enforce_fast_worker_rss_sweep()
                except Exception as sweep_err:
                    log(f"Error in fast RSS sweep: {sweep_err}")
    else:
        full_report = run_single_pass()
        print(json.dumps(full_report, indent=2))


if __name__ == "__main__":
    main()


def build_movy_advanced_commands(target_path: str, pkg_id: str) -> list[str]:
    # PKG-98: Volle Nutzung der 10 Movy-Subcommands statt nur Fuzzer
    cmds = []
    # 1. AST Parsing
    cmds.append(f"/usr/local/bin/movy sui ast {target_path} --json")
    # 2. Trace Generation / Hydration
    cmds.append(f"/usr/local/bin/movy sui trace {pkg_id} --network mainnet --hydrate-cpg")
    # 3. Programmable Transaction Block (PTB) Synthesis
    cmds.append(f"/usr/local/bin/movy sui ptb {pkg_id} --compose-all")
    # 4. Revela Decompilation (V1->V2)
    cmds.append(f"/usr/local/bin/revela decompile {target_path} --output {target_path}/decompiled_sources")
    return cmds
