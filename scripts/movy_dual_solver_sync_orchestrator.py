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
- Project/dataset bindings loaded dynamically from config/gcp-targets.json (shadow-511912.shadow_asi_arch).
"""

import os
import re
import signal
import sys
import time
import glob
import json
import shutil
import hashlib
import sqlite3
import shlex
import posixpath
import subprocess
import threading
import concurrent.futures
from datetime import datetime, timezone
from pathlib import Path

_CANDIDATE_WORKSPACE = Path(__file__).resolve().parent.parent
WORKSPACE_DIR = (
    Path("/mnt/disks/shadow-data/Shadow1")
    if Path("/mnt/disks/shadow-data/Shadow1/edge_memory").is_dir()
    and not (_CANDIDATE_WORKSPACE / "edge_memory").is_dir()
    else _CANDIDATE_WORKSPACE
)
if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))
CONFIG_PATH = WORKSPACE_DIR / "config" / "gcp-targets.json"

TARGET_PROJECT_ID = "shadow-511912"
TARGET_DATASET_ID = "shadow_asi_arch"
if CONFIG_PATH.exists():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
            TARGET_PROJECT_ID = cfg.get("project_id", TARGET_PROJECT_ID)
            TARGET_DATASET_ID = cfg.get("datasets", {}).get("canonical_projection", TARGET_DATASET_ID)
    except Exception:
        pass

# Paths
IS_VM = os.path.exists("/mnt/disks/shadow-data")
BASE_DIR = "/mnt/disks/shadow-data" if IS_VM else str(WORKSPACE_DIR / "data")
MOVY_RUNS = os.path.join(BASE_DIR, "movy_runs")
SHADOW_UNIFIED_SQLITE = os.path.join(MOVY_RUNS, "shadow_unified_graph.sqlite3")
MOVY_ANALYSIS_SQLITE = (
    os.path.join(BASE_DIR, "Shadow1/data/movy_analysis.sqlite3")
    if IS_VM
    else str(WORKSPACE_DIR / "data" / "movy_analysis.sqlite3")
)
SOLVER_METRICS = os.path.join(MOVY_RUNS, "solver_racing_metrics.json")
SOLVER_RACER_PY = os.path.join(BASE_DIR, "real_dual_solver_smt_racer.py") if IS_VM else str(WORKSPACE_DIR / "scripts" / "real_dual_solver_smt_racer.py")
SHM_IPC = "/dev/shm/shadow_ipc" if os.path.exists("/dev/shm") else os.path.join(BASE_DIR, "shm_ipc")
SHM_WITNESSES = os.path.join(SHM_IPC, "solver_witnesses.json")
KUZU_DIR = os.path.join(BASE_DIR, "Shadow1/data/memory/kuzu_db") if IS_VM else str(WORKSPACE_DIR / "data" / "memory" / "kuzu_db")
POC_CATALOG_PATH = os.path.join(BASE_DIR, "Shadow1/data/all_preserved_pocs_and_validated_findings.json") if IS_VM else str(WORKSPACE_DIR / "data" / "all_preserved_pocs_and_validated_findings.json")
STATUS_EXPORT_PATH = os.path.join(MOVY_RUNS, "movy_sync_orchestrator_status.json")

# Neo4j configuration
NEO4J_URI = "bolt://127.0.0.1:7687"
NEO4J_AUTH = ("neo4j", "shadow2026!")

OBJECTS_ARGS_FILE = os.path.join(MOVY_RUNS, "movy_cli_objects_args.txt")

VERIFIED_ONCHAINS = [
    "0x2",
    "0x1",
    "0x3",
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
    "0x08d79f4d920b03d88faca1e421af023a87fbb1e4a6fd200248e6e9998d09e470",
    "0xe6717fb7c9d44706bf8ce8a651e25c0a7902d32cb0ff40c0976251ce8ac25655",
    "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1",
    "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c",
]

# Verified real Sui Mainnet Pyth PriceInfoObject IDs confirmed grpc-status: 0
# on shadow-control :9005 (CP 341905794, Move type 0x8d97f1cd...::price_info::PriceInfoObject):
VERIFIED_PYTH_PRICE_INFO_OBJECTS = {
    "USDC_USD": "0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab",
    "SUI_USD": "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37",
}

CANONICAL_ROOT_OBJECTS = [
    "0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab",
    "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f",
    "0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9",
    "0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7",
    "0x84030d26d85eaa7035084a057f2f11f701b7e2e4eda87551becbc7c97505ece1",
    "0xbb4e2f4b6205c2e2a2db47aeb4f830796ec7c005f88537ee775986639bc442fe",
    "0xaf16199a2dff736e9f07a845f23c5da6df6f756eddb631aed9d24a93efc4549d",
    "0xe05dafb5133bcffb8d59f4e12465dc0e9faeaa05e3e342a08fe135800e3e4407",
    "0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007c99aec79e5b8",
    "0x5dec622733a204ca27f5a90d8c2fad453cc6665186fd5dff13a83d0b6c9027ab",
    "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37",
    "0x0000000000000000000000000000000000000000000000000000000000000006",
]

DEEPBOOK_V3_PACKAGE_ID = "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809"
CETUS_CLMM_PACKAGE_ID = "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
NAVI_CORE_PACKAGE_ID = "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca"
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

# Target-scoped `--histories` packages (1-3 relevant packages per worker instead of all 29)
# to prevent cold-start WAN GraphQL pagination stalls while keeping full `--onchains` bytecode.
TARGET_HISTORY_PACKAGES: dict[str, list[str]] = {
    "cetus_clmm": [CETUS_CLMM_PACKAGE_ID],
    "navi_prime": [NAVI_CORE_PACKAGE_ID, NAVI_ORACLE_PACKAGE_ID],
    "x_oracle": [PYTH_PRICE_PACKAGE_ID, XORACLE_RULES_PACKAGE_ID],
    "deepbook": [DEEPBOOK_V3_PACKAGE_ID],
    "triplet1_cetus_navi_deepbook": [CETUS_CLMM_PACKAGE_ID, NAVI_CORE_PACKAGE_ID, DEEPBOOK_V3_PACKAGE_ID],
    "scallop_protocol": [SCALLOP_CORE_PACKAGE_ID, SCALLOP_MARKET_PACKAGE_ID],
    "triplet2_scallop_suilend_xoracle": [SCALLOP_CORE_PACKAGE_ID, SUILEND_CORE_PACKAGE_ID, PYTH_PRICE_PACKAGE_ID],
    "suilend": [SUILEND_CORE_PACKAGE_ID],
    "sui_x_oracle_rules": [XORACLE_RULES_PACKAGE_ID, PYTH_CORE_PACKAGE_ID, PYTH_PRICE_PACKAGE_ID],
    "turbos_bucket_aftermath": [TURBOS_CLMM_PACKAGE_ID, BUCKET_CORE_PACKAGE_ID, AFTERMATH_CORE_PACKAGE_ID],
    "w9_clmm_hydrated": [CETUS_CLMM_PACKAGE_ID],
    "w10_orderbook_hydrated": [DEEPBOOK_V3_PACKAGE_ID],
}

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


def get_harvested_onchain_args(target: str | None = None) -> str:
    """Build harvested onchain, history, objects and latest Mainnet checkpoint args without -f.

    When `target` is supplied, `--histories` is scoped to `TARGET_HISTORY_PACKAGES[target]`
    (1-3 relevant packages instead of all 29) so cold workers never stall on quadratic WAN history scans.
    """
    onchains_str = ",".join(VERIFIED_ONCHAINS)
    if target and target in TARGET_HISTORY_PACKAGES:
        histories_str = ",".join(TARGET_HISTORY_PACKAGES[target])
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
                            if part.startswith("0x") and part not in objects_collected:
                                objects_collected.append(part)
                        i += 1
                else:
                    i += 1
        except Exception:
            pass
    for root_obj in CANONICAL_ROOT_OBJECTS:
        if root_obj not in objects_collected:
            objects_collected.append(root_obj)
    objs_str = ",".join(objects_collected)
    args = [
        "--graphql-deployment",
        f"--checkpoint {MAINNET_LATEST_CHECKPOINT}",
        f"--epoch {MAINNET_LATEST_EPOCH}",
        f"--epoch-ms {MAINNET_LATEST_EPOCH_MS}",
        f"--onchains {onchains_str}",
        f"--histories {histories_str}",
    ]
    if objs_str:
        args.append(f"--objects {objs_str}")
    return " ".join(args)


HARVESTED_ONCHAIN_ARGS = get_harvested_onchain_args()
PARALLAX_RPC_HISTORICAL = "http://127.0.0.1:9002"
PARALLAX_RPC = os.environ.get("SHADOW_MOVY_RPC", "http://127.0.0.1:9005")
PARALLAX_RPC_EPOCH_1302 = PARALLAX_RPC
MOVY_BUILD_ROOT = "/dev/shm/movy_builds" if os.path.exists("/dev/shm") else "/tmp/movy_builds"
MAX_RAM_USAGE_PCT = 75.0
MAX_SHM_USAGE_PCT = 70.0
MAX_ACTIVE_MOVY_WORKERS = int(os.environ.get("SHADOW_MAX_MOVY_WORKERS", "12"))
WORKER_MAX_RSS_GB = float(os.environ.get("SHADOW_WORKER_MAX_RSS_GB", "14.0"))
WORKER_HARD_MAX_RSS_GB = float(os.environ.get("SHADOW_WORKER_HARD_MAX_RSS_GB", "20.0"))
WORKER_RLIMIT_AS_GB = float(os.environ.get("SHADOW_WORKER_RLIMIT_AS_GB", "22.0"))
WORKER_RSS_CONSECUTIVE_LIMIT = int(os.environ.get("SHADOW_WORKER_RSS_CONSECUTIVE_LIMIT", "2"))
WORKER_STAGNANT_SECS = float(os.environ.get("SHADOW_WORKER_STAGNANT_SECS", "600.0"))
WORKER_COLDSTART_SECS = float(os.environ.get("SHADOW_WORKER_COLDSTART_SECS", "600.0"))
WORKER_LOG_MAX_BYTES = int(os.environ.get("SHADOW_WORKER_LOG_MAX_BYTES", str(100 * 1024 * 1024)))
WORKER_RUST_LOG = "info,sui_adapter_latest::static_programmable_transactions::linkage::resolution=error"

# Per-worker sustained RSS, eval stagnation & cold-start tracking state (resettable in tests)
_WORKER_RSS_STRIKES: dict[str, int] = {}
_WORKER_EVAL_PROGRESS: dict[str, dict] = {}
_WORKER_COLDSTART_SEEN: dict[str, dict] = {}
_LAST_KUZU_SYNC_HASH: dict[str, str] = {}

def get_target_oracle_extra_sources_arg(target: str, explicit_oracle: str | None = None) -> str:
    """Return `--extra-sources <path> ` when `/dev/shm/shadow_ipc/oracles/shadow_oracle_<target>.move`
    (or an explicit oracle path) exists before launching `movy sui fuzz` (`PKG-03 / F-02`)."""
    candidates = [explicit_oracle] if explicit_oracle else []
    ipc_dir = os.environ.get("SHADOW_IPC_DIR") or "/dev/shm/shadow_ipc"
    candidates.append(os.path.join(ipc_dir, "oracles", f"shadow_oracle_{target}.move"))
    candidates.append(f"/dev/shm/shadow_ipc/oracles/shadow_oracle_{target}.move")
    for cand in candidates:
        if cand and os.path.exists(cand):
            return f"--extra-sources {cand} "
    return ""


# Target definitions using 100% real current Mainnet on-chain bytecode, objects & Pyth
# via PARALLAX gRPC (:9005 CP 341905794 / Epoch 1302) — NO local *_defensive_audit mock overlays and NO -f!
TARGET_COMMANDS = {
    "cetus_clmm": (
        f"/usr/local/bin/movy sui fuzz "
        f"--flash-wrapper cetus "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('cetus_clmm')} "
        f"{get_target_oracle_extra_sources_arg('cetus_clmm')}"
        "-o /mnt/disks/shadow-data/movy_runs/cetus_clmm/output_latest --time-limit 86400"
    ),
    "navi_prime": (
        f"/usr/local/bin/movy sui fuzz "
        f"--flash-wrapper navi --pyth-vaa-prefix 504e415501000000 "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('navi_prime')} "
        f"{get_target_oracle_extra_sources_arg('navi_prime')}"
        "-o /mnt/disks/shadow-data/movy_runs/navi_prime/output_latest --time-limit 86400"
    ),
    "x_oracle": (
        f"/usr/local/bin/movy sui fuzz "
        f"--pyth-vaa-prefix 504e415501000000 "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('x_oracle')} "
        f"{get_target_oracle_extra_sources_arg('x_oracle')}"
        "-o /mnt/disks/shadow-data/movy_runs/x_oracle/output_latest --time-limit 86400"
    ),
    "deepbook": (
        f"/usr/local/bin/movy sui fuzz "
        f"--flash-wrapper deepbook "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('deepbook')} "
        f"{get_target_oracle_extra_sources_arg('deepbook')}"
        "-o /mnt/disks/shadow-data/movy_runs/deepbook/output_latest --time-limit 86400"
    ),
    "triplet1_cetus_navi_deepbook": (
        f"/usr/local/bin/movy sui fuzz "
        f"--flash-wrapper cetus --pyth-vaa-prefix 504e415501000000 "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('triplet1_cetus_navi_deepbook')} "
        f"{get_target_oracle_extra_sources_arg('triplet1_cetus_navi_deepbook')}"
        "-o /mnt/disks/shadow-data/movy_runs/triplet1_cetus_navi_deepbook/output_latest --time-limit 86400"
    ),
    "scallop_protocol": (
        f"/usr/local/bin/movy sui fuzz "
        f"--flash-wrapper scallop --pyth-vaa-prefix 504e415501000000 "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('scallop_protocol')} "
        f"{get_target_oracle_extra_sources_arg('scallop_protocol')}"
        "-o /mnt/disks/shadow-data/movy_runs/scallop_protocol/output_latest --time-limit 86400"
    ),
    "triplet2_scallop_suilend_xoracle": (
        f"/usr/local/bin/movy sui fuzz "
        f"--flash-wrapper scallop --pyth-vaa-prefix 504e415501000000 "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('triplet2_scallop_suilend_xoracle')} "
        f"{get_target_oracle_extra_sources_arg('triplet2_scallop_suilend_xoracle')}"
        "-o /mnt/disks/shadow-data/movy_runs/triplet2_scallop_suilend_xoracle/output_latest --time-limit 86400"
    ),
    "suilend": (
        f"/usr/local/bin/movy sui fuzz "
        f"--flash-wrapper suilend --pyth-vaa-prefix 504e415501000000 "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('suilend')} "
        f"{get_target_oracle_extra_sources_arg('suilend')}"
        "-o /mnt/disks/shadow-data/movy_runs/suilend/output_latest --time-limit 86400"
    ),
    "sui_x_oracle_rules": (
        f"/usr/local/bin/movy sui fuzz "
        f"--pyth-vaa-prefix 504e415501000000 "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('sui_x_oracle_rules')} "
        f"{get_target_oracle_extra_sources_arg('sui_x_oracle_rules')}"
        "-o /mnt/disks/shadow-data/movy_runs/sui_x_oracle_rules/output_latest --time-limit 86400"
    ),
    "turbos_bucket_aftermath": (
        f"/usr/local/bin/movy sui fuzz "
        f"--flash-wrapper cetus --pyth-vaa-prefix 504e415501000000 "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('turbos_bucket_aftermath')} "
        f"{get_target_oracle_extra_sources_arg('turbos_bucket_aftermath')}"
        "-o /mnt/disks/shadow-data/movy_runs/turbos_bucket_aftermath/output_latest --time-limit 86400"
    ),
    "w9_clmm_hydrated": (
        f"/usr/local/bin/movy sui fuzz "
        f"--flash-wrapper cetus "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('w9_clmm_hydrated')} "
        f"{get_target_oracle_extra_sources_arg('w9_clmm_hydrated')}"
        "-o /mnt/disks/shadow-data/movy_runs/w9_clmm_hydrated/output_latest --time-limit 86400"
    ),
    "w10_orderbook_hydrated": (
        f"/usr/local/bin/movy sui fuzz "
        f"--flash-wrapper deepbook "
        f"-r {PARALLAX_RPC} {get_harvested_onchain_args('w10_orderbook_hydrated')} "
        f"{get_target_oracle_extra_sources_arg('w10_orderbook_hydrated')}"
        "-o /mnt/disks/shadow-data/movy_runs/w10_orderbook_hydrated/output_latest --time-limit 86400"
    ),
}


def check_system_resource_budget(max_ram_pct: float = MAX_RAM_USAGE_PCT, max_shm_pct: float = MAX_SHM_USAGE_PCT) -> dict:
    """Measure host CPU, RAM%, and /dev/shm% so worker scaling never causes OOM."""
    vcpus = os.cpu_count() or 1
    ram_used_pct = 0.0
    ram_avail_gb = 0.0
    shm_used_pct = 0.0
    try:
        meminfo = {}
        if os.path.exists("/proc/meminfo"):
            with open("/proc/meminfo", "r", encoding="utf-8") as mf:
                for line in mf:
                    parts = line.split(":")
                    if len(parts) == 2:
                        num = parts[1].strip().split()[0]
                        if num.isdigit():
                            meminfo[parts[0].strip()] = int(num)
        total_kb = float(meminfo.get("MemTotal", 0))
        avail_kb = float(meminfo.get("MemAvailable", meminfo.get("MemFree", 0)))
        if total_kb > 0:
            ram_used_pct = round(((total_kb - avail_kb) / total_kb) * 100.0, 2)
            ram_avail_gb = round(avail_kb / (1024.0 * 1024.0), 2)
    except Exception:
        pass
    try:
        if os.path.exists("/dev/shm") and hasattr(os, "statvfs"):
            st = os.statvfs("/dev/shm")
            if st.f_blocks > 0:
                shm_used_pct = round(((st.f_blocks - st.f_bavail) / st.f_blocks) * 100.0, 2)
    except Exception:
        pass
    within_budget = (ram_used_pct < max_ram_pct) and (shm_used_pct < max_shm_pct)
    return {
        "vcpus": vcpus,
        "ram_used_pct": ram_used_pct,
        "ram_avail_gb": ram_avail_gb,
        "shm_used_pct": shm_used_pct,
        "max_ram_pct": max_ram_pct,
        "max_shm_pct": max_shm_pct,
        "within_budget": within_budget,
    }


def log(msg: str):
    ts = datetime.now(timezone.utc).isoformat()
    print(f"[{ts}] [MOVY-ORCHESTRATOR] {msg}", flush=True)


def compute_blake3(data: str) -> str:
    try:
        import blake3
        return blake3.blake3(data.encode("utf-8")).hexdigest()
    except Exception:
        return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _movy_output_dir(argv):
    for i, arg in enumerate(argv[3:], 3):
        if arg in ("-o", "--output") and i + 1 < len(argv):
            return posixpath.normpath(argv[i + 1])
        if arg.startswith("--output="):
            return posixpath.normpath(arg.split("=", 1)[1])
    return None


def _native_movy_processes(lines):
    """Index actual fuzz executables by PID, excluding shell/grep wrappers."""
    processes = {}
    for line in lines:
        parts = line.strip().split(None, 5)
        if len(parts) != 6:
            continue
        try:
            argv = shlex.split(parts[5])
            if len(argv) < 3 or posixpath.basename(argv[0]) != "movy" or argv[1:3] != ["sui", "fuzz"]:
                continue
            pid = int(parts[0])
            processes[pid] = {
                "pid": pid,
                "cpu": float(parts[2]),
                "mem": float(parts[3]),
                "etime": parts[4],
                "status": "RUNNING",
                "output_dir": _movy_output_dir(argv),
            }
        except ValueError:
            continue
    return processes


def reset_worker_watchdog_state() -> None:
    """Clear per-worker RSS strike counters, eval stagnation, cold-start, and Kùzu sync cache."""
    _WORKER_RSS_STRIKES.clear()
    _WORKER_EVAL_PROGRESS.clear()
    _WORKER_COLDSTART_SEEN.clear()
    _LAST_KUZU_SYNC_HASH.clear()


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
    """Gracefully terminate ONLY the offending runaway/stagnant worker (SIGTERM then SIGKILL fallback)."""
    if pid <= 1 or pid == os.getpid():
        return False
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return True
    except PermissionError as exc:
        log(f"WARNING: Could not SIGTERM worker '{target}' (PID {pid}): {exc}")
        return False
    except OSError as exc:
        log(f"WARNING: Error terminating worker '{target}' (PID {pid}): {exc}")
        return False

    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            log(f"Gracefully terminated worker '{target}' (PID {pid}) via SIGTERM ({reason})")
            return True
        except OSError:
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


def check_and_monitor_processes() -> dict:
    """Check status of all configured Movy instances and SMT racer, enforcing per-worker RSS ceiling,
    eval.json stagnation watchdog, and safe respawn without -f."""
    log("Checking health of all Movy instances and Dual-Solver SMT racer...")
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
    if not smt_running and os.path.exists(SOLVER_RACER_PY):
        log("WARNING: real_dual_solver_smt_racer is NOT running! Restarting...")
        racer_log_path = os.path.join(BASE_DIR, "real_dual_solver_racer.out")
        os.makedirs(os.path.dirname(racer_log_path), exist_ok=True)
        with open(racer_log_path, "a", encoding="utf-8") as out_log:
            proc = subprocess.Popen(
                [sys.executable, SOLVER_RACER_PY],
                stdout=out_log,
                stderr=subprocess.STDOUT,
                preexec_fn=os.setpgrp,
            )
        proc_info["real_dual_solver_smt_racer"] = {
            "pid": proc.pid,
            "cpu": 0.0,
            "mem": 0.0,
            "etime": "00:00",
            "status": "RESTARTED",
        }
        log(f"Restarted real_dual_solver_smt_racer with PID {proc.pid}")

    # Check each Movy instance within safe vCPU / RAM / /dev/shm budget (NEVER -f)
    movy_processes = _native_movy_processes(lines)
    active_count = len(movy_processes)
    now_ts = time.time()
    for target, cmd_str in TARGET_COMMANDS.items():
        cmd_argv = shlex.split(cmd_str)
        output_dir = _movy_output_dir(cmd_argv)
        found = False
        recycled_reason = None
        for process in movy_processes.values():
            if output_dir is not None and process["output_dir"] == output_dir:
                pid = int(process["pid"])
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

                # Eval.json stagnation & cold-start watchdog
                eval_snap = _read_worker_eval_snapshot(output_dir)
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
                else:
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

                rotate_worker_log_if_oversized(os.path.join(MOVY_RUNS, f"{target}.log"))
                proc_info[target] = {key: value for key, value in process.items() if key != "output_dir"}
                found = True
                break
        if not found and IS_VM and os.path.exists("/usr/local/bin/movy"):
            budget = check_system_resource_budget()
            if not budget["within_budget"] or active_count >= MAX_ACTIVE_MOVY_WORKERS:
                proc_info[target] = {
                    "status": "THROTTLED_RESOURCE_BUDGET",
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
            os.makedirs(f"/mnt/disks/shadow-data/movy_runs/{target}/output_latest", exist_ok=True)
            os.makedirs(MOVY_BUILD_ROOT, exist_ok=True)
            log(f"WARNING: Movy instance for '{target}' is NOT running! Starting (without -f)...")
            log_path = f"/mnt/disks/shadow-data/movy_runs/{target}.log"
            rotate_worker_log_if_oversized(log_path)
            child_env = dict(os.environ)
            child_env["RUST_LOG"] = WORKER_RUST_LOG
            child_env["SHADOW_WORKER_TARGET"] = target
            child_env.setdefault("SHADOW_MOVY_GRAPHQL_MAX_PAGES", "25")
            child_env.setdefault("SHADOW_MOVY_HISTORY_MAX_PAGES", "25")
            with open(log_path, "a", encoding="utf-8") as out_log:
                proc = subprocess.Popen(
                    cmd_argv,
                    shell=False,
                    env=child_env,
                    stdout=out_log,
                    stderr=subprocess.STDOUT,
                    preexec_fn=os.setpgrp,
                )
            _apply_worker_rlimit_as(proc.pid, target)
            active_count += 1
            proc_info[target] = {
                "pid": proc.pid,
                "cpu": 0.0,
                "mem": 0.0,
                "etime": "00:00",
                "status": recycled_reason or "RESTARTED",
            }
            log(f"Started Movy instance for '{target}' with PID {proc.pid} ({proc_info[target]['status']})")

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


def select_freshest_graph_sqlite_path() -> str | None:
    """Prefer fresh `data/movy_analysis.sqlite3` whenever it is newer than stale
    `shadow_unified_graph.sqlite3`, falling back cleanly if only one exists."""
    candidates: list[tuple[float, str]] = []
    for path in (MOVY_ANALYSIS_SQLITE, SHADOW_UNIFIED_SQLITE):
        if path and os.path.exists(path) and _sqlite_has_graph_tables(path):
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                mtime = 0.0
            candidates.append((mtime, path))
    if not candidates:
        return SHADOW_UNIFIED_SQLITE if os.path.exists(SHADOW_UNIFIED_SQLITE) else None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def _compute_kuzu_sync_fingerprint(source_sqlite: str, skry_edges: list) -> str:
    """Hash `(source_sqlite, mtime_ns, size)` + derived Skry inputs for L1 RW sync gating."""
    try:
        st = os.stat(source_sqlite)
        meta_part = f"{os.path.abspath(source_sqlite)}:{st.st_mtime_ns}:{st.st_size}"
    except OSError:
        meta_part = f"{os.path.abspath(source_sqlite)}:0:0"
    skry_part = json.dumps(sorted([list(e) for e in (skry_edges or [])]), separators=(",", ":"))
    return hashlib.sha256(f"{meta_part}|{skry_part}".encode("utf-8")).hexdigest()


def sync_movy_graphs_to_neo4j_and_kuzu(force_kuzu_sync: bool = False):
    """Sync internal call graphs, structs, and functions from the freshest Movy SQLite DB into Neo4j & Kùzu."""
    source_sqlite = select_freshest_graph_sqlite_path()
    if not source_sqlite or not os.path.exists(source_sqlite):
        log(f"Graph database {MOVY_ANALYSIS_SQLITE} / {SHADOW_UNIFIED_SQLITE} not found yet!")
        return {"status": "SKIPPED"}

    log(f"Synchronizing Movy internal graphs from {source_sqlite}...")
    conn = sqlite3.connect(source_sqlite)
    cursor = conn.cursor()

    try:
        cursor.execute("SELECT id, name, relative_file_path FROM contract")
        contracts = cursor.fetchall()
    except Exception as e:
        log(f"contract query error: {e}")
        contracts = []

    try:
        cursor.execute("SELECT id, name, args, relative_file_path FROM function")
        functions = cursor.fetchall()
    except Exception as e:
        log(f"function query error: {e}")
        functions = []

    try:
        cursor.execute("SELECT lhs_id, rhs_id FROM function_call")
        calls = cursor.fetchall()
    except Exception as e:
        log(f"function_call query error: {e}")
        calls = []

    try:
        cursor.execute("SELECT id, contract_id, name, generic_params, fields FROM move_struct")
        structs = cursor.fetchall()
    except Exception as e:
        log(f"move_struct query error: {e}")
        structs = []

    try:
        cursor.execute("SELECT contract_id, function_id FROM contract_functions")
        contract_funcs = cursor.fetchall()
    except Exception as e:
        log(f"contract_functions query error: {e}")
        contract_funcs = []

    conn.close()

    log(f"Read from shadow_unified_graph.sqlite3: {len(contracts)} contracts, {len(functions)} functions, {len(calls)} calls, {len(structs)} structs.")

    # 1. Sync to Neo4j
    neo4j_synced = False
    neo4j_nodes = 0
    neo4j_rels = 0
    try:
        from neo4j import GraphDatabase
        driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH, connection_timeout=3.0)
        with driver.session() as session:
            try:
                session.run("DROP CONSTRAINT contract_module_id IF EXISTS")
            except Exception as ce:
                log(f"Note dropping legacy constraint: {ce}")
            session.run("CREATE CONSTRAINT contract_module_name IF NOT EXISTS FOR (c:ContractModule) REQUIRE c.name IS UNIQUE")
            session.run("CREATE CONSTRAINT move_function_id IF NOT EXISTS FOR (f:MoveFunction) REQUIRE f.id IS UNIQUE")
            session.run("CREATE CONSTRAINT move_struct_id IF NOT EXISTS FOR (s:MoveStruct) REQUIRE s.id IS UNIQUE")

            if contracts:
                contract_batch = [{"id": int(c[0]), "name": str(c[1]), "path": str(c[2])} for c in contracts]
                session.run("""
                    UNWIND $batch AS c
                    MERGE (m:ContractModule {name: c.name})
                    SET m.id = c.id, m.path = c.path
                """, {"batch": contract_batch})

            if functions:
                func_batch = [{"id": int(f[0]), "name": str(f[1]), "args": str(f[2]), "path": str(f[3])} for f in functions]
                session.run("""
                    UNWIND $batch AS f
                    MERGE (fn:MoveFunction {id: f.id})
                    SET fn.name = f.name, fn.args = f.args, fn.path = f.path
                """, {"batch": func_batch})

            if contract_funcs:
                cf_batch = [{"cid": int(cf[0]), "fid": int(cf[1])} for cf in contract_funcs]
                session.run("""
                    UNWIND $batch AS link
                    MATCH (m:ContractModule {id: link.cid})
                    MATCH (fn:MoveFunction {id: link.fid})
                    MERGE (m)-[:CONTAINS_FUNCTION]->(fn)
                """, {"batch": cf_batch})

            if calls:
                calls_batch = [{"caller": int(c[0]), "callee": int(c[1])} for c in calls]
                session.run("""
                    UNWIND $batch AS edge
                    MATCH (f1:MoveFunction {id: edge.caller})
                    MATCH (f2:MoveFunction {id: edge.callee})
                    MERGE (f1)-[:CALLS]->(f2)
                """, {"batch": calls_batch})

            if structs:
                struct_batch = [{"id": int(s[0]), "cid": int(s[1]), "name": str(s[2]), "generics": str(s[3]), "fields": str(s[4])} for s in structs]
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
            log(f"Neo4j L3 graph sync complete! Total nodes: {neo4j_nodes}, Total relationships: {neo4j_rels}")
            neo4j_synced = True
        driver.close()
    except Exception as e:
        log(f"Neo4j sync status: offline or withheld ({e.__class__.__name__})")

    # 2. Sync to Kùzu (isolated subprocess: schema-valid RO probe closed BEFORE RW acquisition; seed anchors & pass Skry edges)
    kuzu_synced = False
    kuzu_table_stats = {}
    try:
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

        derived_skry_edges = _derive_skry_edges_from_sqlite_rows(functions, structs)
        kuzu_key = os.path.abspath(str(KUZU_DIR))
        sync_hash = _compute_kuzu_sync_fingerprint(source_sqlite, derived_skry_edges)
        if not force_kuzu_sync and _LAST_KUZU_SYNC_HASH.get(kuzu_key) == sync_hash:
            kuzu_synced = True
            kuzu_table_stats = {
                "ro_probes": ro_probes,
                "mode": "skipped_unchanged_hash",
                "sync_hash": sync_hash,
                "skry_edges_count": len(derived_skry_edges),
            }
            log(f"Kùzu L1 RW sync skipped (unchanged source hash={sync_hash[:12]}): avoiding lock contention")
        else:
            sync_res = _run_kuzu_isolated_subprocess(
                "sync_graph",
                {
                    "db_path": str(KUZU_DIR),
                    "contracts": contracts,
                    "functions": functions,
                    "calls": calls,
                    "structs": structs,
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

    return {
        "source_sqlite_path": source_sqlite,
        "contracts": len(contracts),
        "functions": len(functions),
        "calls": len(calls),
        "structs": len(structs),
        "neo4j_synced": neo4j_synced,
        "neo4j_nodes": neo4j_nodes,
        "neo4j_rels": neo4j_rels,
        "kuzu_synced": kuzu_synced,
        "kuzu_stats": kuzu_table_stats,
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
    for existing_ctrl_file in sorted(glob.glob(os.path.join(eff_ipc, "movy_control_*.json"))):
        fname = os.path.basename(existing_ctrl_file)
        t_cand = fname[len("movy_control_") : -len(".json")]
        if t_cand and t_cand not in target_profiles_to_process:
            target_profiles_to_process[t_cand] = {
                "worker_role": f"{t_cand}_autonomous_non_triplet_worker",
                "search_focus": f"{t_cand}_adaptive_non_triplet_invariants",
                "package_digest": t_cand,
                "target_module": t_cand,
                "target_function": "execute",
                "function_scores": {},
                "disabled_mutators": [],
            }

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

        merged_scores: dict[str, int] = {}
        for k, v in (existing.get("function_scores") or {}).items():
            clean_k = _sanitize_function_score_key(k)
            if not clean_k:
                continue
            try:
                iv = int(round(float(v)))
            except Exception:
                continue
            merged_scores[clean_k] = max(merged_scores.get(clean_k, 0), iv)
        for k, v in profile["function_scores"].items():
            clean_k = _sanitize_function_score_key(k)
            merged_scores[clean_k] = max(merged_scores.get(clean_k, 0), int(v))

        magic_numbers: list[str] = []
        for m in list(existing.get("magic_numbers") or []) + witness_magic_by_target.get(target, []):
            ms = str(m).strip()
            if ms and ms not in magic_numbers:
                magic_numbers.append(ms)
        magic_numbers = magic_numbers[:32]

        merged_priv = sorted(
            set(
                [_sanitize_function_score_key(k) for k in (existing.get("privilege_functions") or []) if str(k).strip()]
                + [_sanitize_function_score_key(k) for k in (existing.get("priority_functions") or []) if str(k).strip()]
                + list(profile["function_scores"].keys())
            )
        )
        preserved_ptb_commands = _merge_unique_str_list(existing.get("ptb_commands") or [], [])
        preserved_kuzu_hints = _merge_unique_str_list(existing.get("kuzu_hints") or [], [])
        preserved_invariants = _merge_dict_list_by_key(existing.get("invariants") or [], [], "invariant_id")
        preserved_auto_combos = _merge_dict_list_by_key(existing.get("auto_combos") or [], [], "combo_id")
        preserved_grounded_smt = _merge_unique_str_list(existing.get("grounded_smt_files") or [], [])
        preserved_ptb_cmd_objs = list(existing.get("ptb_command_objects") or [])
        preserved_taint_flows = list(existing.get("kuzu_cpg_taint_flows") or [])
        preserved_treetrace = list(existing.get("treetrace_feedback") or [])

        default_oracle_cand = os.path.join(eff_ipc, "oracles", f"shadow_oracle_{target}.move")
        preserved_extra_oracle = existing.get("extra_oracle_source") or (
            default_oracle_cand if os.path.isfile(default_oracle_cand) else None
        )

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
            "checkpoint": MAINNET_LATEST_CHECKPOINT,
            "epoch": MAINNET_LATEST_EPOCH,
            "rpc_endpoint": PARALLAX_RPC,
            "function_scores": merged_scores,
            "privilege_functions": merged_priv,
            "priority_functions": list(merged_priv),
            "disabled_mutators": list(existing.get("disabled_mutators") or profile["disabled_mutators"]),
            "magic_numbers": magic_numbers,
            "invariants": preserved_invariants,
            "auto_combos": preserved_auto_combos,
            "grounded_smt_files": preserved_grounded_smt,
            "updated_at_ms": now_ms,
        }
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

    ctrl_files = sorted(glob.glob(os.path.join(eff_ipc, "movy_control_*.json")))
    # Prioritize w10_orderbook_hydrated first when present
    ctrl_files.sort(key=lambda p: (0 if "w10_orderbook_hydrated" in os.path.basename(p) else 1, p))

    for ctrl_path in ctrl_files:
        fname = os.path.basename(ctrl_path)
        target = fname[len("movy_control_") : -len(".json")]
        if not target:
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
                    seq_inputs.append(
                        {
                            "Object": [
                                obj_tag,
                                {
                                    "SharedObject": {
                                        "id": obj_id,
                                        "initial_shared_version": 1,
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
                    seq_inputs.append({"U128": normalize_smt_hex_to_0x_u256(val_hex)})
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


def inject_smt_witnesses_into_ipc_and_queues():
    """Read strictly grounded cvc5/Z3 SAT witnesses and inject balanced per-target witnesses into
    /dev/shm/shadow_ipc and target solver_witnesses/ dirs. NEVER emits empty MakeMoveVec-only queue seeds."""
    log("Injecting grounded Dual-Solver SAT witness models into IPC and solver_witnesses/...")
    os.makedirs(SHM_IPC, exist_ok=True)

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
        and (r.get("cvc5", {}).get("status") == "SAT" or r.get("z3", {}).get("status") == "SAT")
    ]
    for r in sat_races:
        if "witness_hex" in r and isinstance(r["witness_hex"], list):
            r["witness_hex"] = [normalize_smt_hex_to_0x_u256(h) for h in r["witness_hex"]]
        if not isinstance(r.get("checkpoint"), int) or r.get("checkpoint", 0) <= 0:
            r["checkpoint"] = MAINNET_LATEST_CHECKPOINT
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
    all_targets = list(TARGET_COMMANDS.keys())

    for idx, race in enumerate(balanced_shm):
        pred = race.get("predicate", "GROUNDED_SMT")
        witness_hex = [normalize_smt_hex_to_0x_u256(h) for h in race.get("witness_hex", [])]
        witness_u64 = [int(w) & 0xFFFFFFFFFFFFFFFF for w in race.get("witness_u64", []) if isinstance(w, (int, float, str)) and str(w).isdigit()]
        race_target = str(race.get("target") or "").strip()
        target = race_target if race_target in TARGET_COMMANDS else all_targets[idx % len(all_targets)]

        sat_wit_record = {
            "grounded": True,
            "provenance": "BYTECODE_GROUNDED_SMT2",
            "target": target,
            "checkpoint": MAINNET_LATEST_CHECKPOINT,
            "seed_path": race.get("seed_path", ""),
            "predicate": pred,
            "winner": race.get("winner"),
            "witness_u64": witness_u64[:8],
            "witness_hex": witness_hex[:8],
            "magic_numbers": [str(u) for u in witness_u64[:8]] + witness_hex[:4],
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

    log(f"Successfully injected {injected_count} grounded SAT witness records into solver_witnesses/ and {SHM_IPC}.")
    return injected_count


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

    log(f"Discovered {len(all_crash_files)} total raw Crash/Objective JSON files on disk.")

    new_pocs_count = 0
    updated_pocs_count = 0

    for cpath in all_crash_files:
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
            "discovered_at": datetime.fromtimestamp(os.path.getmtime(cpath), tz=timezone.utc).isoformat(),
            "gate_evaluation": {
                "gate_a": {"status": "PENDING_VERIFICATION", "blake3_dedup": digest},
                "gate_b": {"status": "PENDING_INDEPENDENT_WITNESS", "bayes_confidence": None},
                "gate_c_replay": {"status": "NOT_EXECUTED", "target_checkpoint": MAINNET_LATEST_CHECKPOINT}
            }
        }

        if digest not in existing_pocs:
            existing_pocs[digest] = poc_record
            new_pocs_count += 1
        else:
            existing_pocs[digest]["location_details"] = loc_info
            updated_pocs_count += 1

    catalog_output = {
        "metadata": {
            "title": "Master Consolidated PoCs and Validated Findings Catalog",
            "version": "3.0.0",
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "target_gcp_project": TARGET_PROJECT_ID,
            "target_bq_dataset": TARGET_DATASET_ID,
            "total_pocs": len(existing_pocs),
            "new_pocs_added_this_run": new_pocs_count,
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
    return {
        "total_pocs": len(existing_pocs),
        "new_pocs": new_pocs_count,
        "raw_crash_files": len(all_crash_files),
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

    for smt_path in grounded_files:
        obl_name = Path(smt_path).stem
        race_record = {
            "obligation": obl_name,
            "predicate": obl_name,
            "grounded": True,
            "provenance": "BYTECODE_GROUNDED_SMT2",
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
            hex_vals = [normalize_smt_hex_to_0x_u256(h) for h in re.findall(r"#x[0-9a-fA-F]{4,64}", winning_out or "")]
            u64_vals = [int(h[2:][-16:], 16) for h in hex_vals]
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
                                "magic_numbers": [str(u) for u in u64_vals[:8]] + hex_vals[:4],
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
        f"/usr/local/bin/{name}",
        f"/mnt/disks/shadow-data/bin/{name}",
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
        ingest_res = _run_kuzu_isolated_subprocess(
            "ingest_skry",
            {"db_path": str(KUZU_DIR), "skry_edges": skry_edges},
            timeout_secs=20.0,
        )
        if ingest_res.get("ok") is True:
            kuzu_ingest_stat = {k: v for k, v in ingest_res.items() if k != "ok"}
            kuzu_ingest_stat["ok"] = True
        else:
            kuzu_ingest_stat = {
                "ok": False,
                "mode": ingest_res.get("mode", "ingest_failed"),
                "error": ingest_res.get("error"),
            }

    results["skry_datalog"] = {
        "status": "HEURISTIC_SOURCE_PARSE_ONLY",
        "skry_binary_executed": False,
        "edges_derived": len(skry_edges),
        "derived_edges": skry_edges,
        "kuzu_ingest": kuzu_ingest_stat,
    }

    revela_bin = _find_tool_bin("revela", "revela.exe")
    if revela_bin:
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
    if prover_bin:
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

    return results


_LAST_ORTHOGONAL_SCAN_AT = 0.0
ORTHOGONAL_SCAN_SUMMARY_PATH = os.path.join(MOVY_RUNS, "orthogonal_scan_summary.json")


def run_parallel_orthogonal_scans(force: bool = False) -> dict:
    """Scan all non-empty /mnt/disks/shadow-data/move_targets/* packages in parallel
    within 12 vCPU / < 75% RAM limits and write orthogonal_scan_summary.json."""
    global _LAST_ORTHOGONAL_SCAN_AT
    move_targets_root = os.path.join(BASE_DIR, "move_targets")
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
    max_workers = min(4, max(1, (os.cpu_count() or 4) // 3))
    summary = {}
    batch_skry_edges = []
    seen_skry_edges = set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = {
            pool.submit(forward_movy_candidates_to_orthogonal_frameworks, td, None, True, True): os.path.basename(td)
            for td in target_dirs
        }
        for fut, tname in futs.items():
            try:
                res = fut.result(timeout=25)
                ms = res.get("move_scanner", {})
                skry_info = res.get("skry_datalog", {})
                for edge in skry_info.get("derived_edges", []) or []:
                    edge_key = tuple(edge) if isinstance(edge, (list, tuple)) else json.dumps(edge, sort_keys=True)
                    if edge_key not in seen_skry_edges:
                        seen_skry_edges.add(edge_key)
                        batch_skry_edges.append(edge)
                summary[tname] = {
                    "move_files": ms.get("scanned_files", 0),
                    "bytecode_files": ms.get("scanned_bytecode_files", 0),
                    "move_scanner_findings": ms.get("findings_count", 0),
                    "move_scanner_cli": ms.get("cli_status", "unknown"),
                    "skry_edges": skry_info.get("edges_derived", 0),
                }
            except Exception as exc:
                summary[tname] = {"error": str(exc)}
    kuzu_batch_ingest = _run_kuzu_isolated_subprocess(
        "ingest_skry",
        {"db_path": str(KUZU_DIR), "skry_edges": batch_skry_edges},
        timeout_secs=25.0,
    )
    _LAST_ORTHOGONAL_SCAN_AT = now
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "targets_scanned": len(summary),
        "max_workers": max_workers,
        "kuzu_batch_ingest": kuzu_batch_ingest,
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


def collect_movy_execution_metrics() -> dict:
    """Collect execs, cycles, LCOV coverage hits, TreeTracer snapshots, and corpus counts."""
    metrics = {}
    trace_dir = os.path.join(SHM_IPC, "tree_traces")
    for target in TARGET_COMMANDS.keys():
        t_dir = os.path.join(MOVY_RUNS, target, "output_latest")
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
        tree_trace_cnt = len(glob.glob(os.path.join(trace_dir, f"{target}_*.tree.json"))) if os.path.isdir(trace_dir) else 0

        log_f = os.path.join(MOVY_RUNS, f"{target}.log")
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
        }
    return metrics


def export_full_status(proc_status, graph_status, solver_status, poc_status, exec_metrics, scan_status=None):
    """Write comprehensive status to JSON for Coordinator and Lead Architect."""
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
        "orthogonal_scans": scan_status or {},
        "graph_synchronization": graph_status,
        "dual_solver_ipc": {
            "injected_sat_seeds": solver_status,
            "shm_ipc_witnesses": os.path.exists(SHM_WITNESSES),
        },
        "consolidated_pocs": poc_status,
    }
    with open(STATUS_EXPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(full_status, f, indent=2)
    log(f"Status exported to {STATUS_EXPORT_PATH}")
    return full_status


SHM_SHADOW_DIR = "/dev/shm/shadow"
PERSISTENT_ABI_OVERLAY_PATH = "/mnt/disks/shadow-data/shadow_cache/canonical_defi_oracle_abis.json"
PERSISTENT_MASTER_ENV_CANDIDATES = (
    "/mnt/disks/shadow-data/shadow_cache/master_env.bin",
    "/mnt/disks/shadow-data/movy_runs/cetus_clmm/output_latest/env.bin",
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
    }
    if shm_shadow is None:
        if not os.path.isdir("/dev/shm"):
            return result
        eff_shm_shadow = SHM_SHADOW_DIR
    else:
        eff_shm_shadow = shm_shadow

    eff_abis = PERSISTENT_ABI_OVERLAY_PATH if persistent_abis is None else persistent_abis
    eff_candidates = PERSISTENT_MASTER_ENV_CANDIDATES if master_env_candidates is None else master_env_candidates

    shm_abis = os.path.join(eff_shm_shadow, "canonical_defi_oracle_abis.json")
    shm_master_env = os.path.join(eff_shm_shadow, "master_env.bin")

    try:
        os.makedirs(eff_shm_shadow, exist_ok=True)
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
    except Exception as exc:
        log(f"Warning staging persistent SHM cache: {exc}")
    return result


def run_single_pass():
    log("=== RUNNING MOVY & DUAL-SOLVER ORCHESTRATION PASS ===")
    stage_persistent_shm_cache()
    proc_status = check_and_monitor_processes()
    graph_status = sync_movy_graphs_to_neo4j_and_kuzu()
    solver_status = inject_smt_witnesses_into_ipc_and_queues()
    generate_target_movy_controls()
    materialize_autocombo_and_elite_ptb_seeds()
    scan_status = run_parallel_orthogonal_scans()
    poc_status = consolidate_all_crashes_and_pocs()
    exec_metrics = collect_movy_execution_metrics()
    full_report = export_full_status(proc_status, graph_status, solver_status, poc_status, exec_metrics, scan_status)
    log("=== PASS COMPLETE ===")
    return full_report


def main():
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
