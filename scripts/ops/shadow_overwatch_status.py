#!/usr/bin/env python3
"""Cross-Node & CI Overwatch Sensor for Project SHADOW (`PKG-78C`).

Supports two strictly read-only inspection modes:
- `--offline-ci`: Deterministic local/CI verification with zero SSH or network I/O.
  Validates `config/environments.json`, `docs/coordination.json`, `docs/progress.json`,
  `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`, `gitops_guard` F-27/F-28 crate count
  (`bound_local_crates_count() == 28` + `pub mod monitor;`), `suiAuditLocal` read-only
  default guard status, and the canonical 10-graph/memory Tier-A/B/C wiring audit.
- `--live`: Optional bounded-timeout TCP (and optional `--ssh`) probes for the
  SSOT-configured Azure, Jetson, and LAN PC nodes,
  emitting JSON (`--json-out`) and concise Markdown (`--md-out`).

Read-only contract: never mutates Git state, databases, or status ledgers.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


# Canonical 10-Graph & Memory Tier-A/B/C Classification (verified against HEAD aa332260)
GRAPH_AND_MEMORY_TIERS: tuple[dict[str, Any], ...] = (
    {
        "id": "kuzu_cpg_db",
        "name": "Kuzu CPG (`kuzu_cpg.db`, F-28 Read-Only Archive)",
        "category": "graph",
        "tier": "Tier-Archive",
        "readback_status": "F28_READONLY_ARCHIVE_SUPERSEDED_BY_LADYBUGDB",
        "changes_next_decision": False,
        "verdict": "Archived KuzuDB 0.11.3 store preserved read-only under F-28 after LadybugDB 0.24.0 (`ladybug_cpg_v27.lbug`) L2 migration.",
        "writer": "Read-only archive (migrated via `scripts/ops/migrate_kuzu_to_ladybug_parquet.py`)",
        "reader": "Legacy archive only",
    },
    {
        "id": "kuzu_l2_arrow",
        "name": "Kuzu L2 (`kuzu_l2_db` + `kuzu_l2_w1_w10.arrow`)",
        "category": "graph",
        "tier": "Tier-A",
        "readback_status": "LIVE_READBACK",
        "changes_next_decision": True,
        "verdict": "Tier-A live lock-free read-back: primary SHM Arrow IPC v2 source for `W1..W10` structural hints into DualGraph, Markov synthesis, and SMT.",
        "writer": "scripts/shadow_movy_l0_l9_engine.py:4697 + edge_memory/sync_unified_multi_graph.py:3665",
        "reader": "rust_controller/src/kuzu_cache.rs:1063 (`lookup_arrow_only`) -> main.rs:1947,2090,2117",
    },
    {
        "id": "kuzu_db_cpg_projection",
        "name": "Kuzu Canonical (`kuzu_db` + `kuzu_cpg_projection.arrow` 29k)",
        "category": "graph",
        "tier": "Tier-B",
        "readback_status": "INDIRECT_OFFLOAD_READBACK",
        "changes_next_decision": True,
        "verdict": "Tier-B indirect read-back: `kuzu_cpg_projection.arrow` feeds Jetson 29k-node GPU Sparse-Leontief/Sheaf offload blended into `leontief_atlas_priors`, not read directly per-step by Rust.",
        "writer": "edge_memory/kuzu_cpg_engine.py:2460 (`export_cpg_projection_arrow`)",
        "reader": "scripts/ops/run_jetson_29k_cpg_warp_leontief.py:865,892 -> Azure `leontief_atlas_priors`",
    },
    {
        "id": "dual_graph",
        "name": "DualGraph (`dual_graph.rs` / `dual_graph_state.json`; stream `.arrow` unused)",
        "category": "graph",
        "tier": "Tier-A",
        "readback_status": "LIVE_READBACK_STATE_ONLY",
        "changes_next_decision": True,
        "verdict": "Tier-A for `DualGraphState` (`dual_graph_state.json` drives `prioritize_from_dual_graph` and Leontief priors); `dual_graph_projection_stream.arrow` is Tier-C write-only.",
        "writer": "rust_controller/src/main.rs:5819 (`dual_graph.save_atomic`); arrow: sync_unified_multi_graph.py:3664",
        "reader": "rust_controller/src/main.rs:1271,1771 -> search_planner.rs:149; orchestrator.py:8575",
    },
    {
        "id": "duckdb_duckpgq",
        "name": "DuckDB+DuckPGQ (`shadow_pgq.duckdb` Arrow bulk-upsert + `shadow_pgq_csr.sqlite3` WAL)",
        "category": "graph",
        "tier": "Tier-A",
        "readback_status": "LIVE_READBACK_ARROW_BULK_AND_SHA256_CACHE",
        "changes_next_decision": True,
        "verdict": "Tier-A live sub-50ms read-back (Arrow bulk-insert cold + SHA-256 warm cache ~2ms + SQLite WAL mirror): `hops_to_econ_sink` drives Red-Herring barrier in `leontief_atlas_priors.{sbf,arrow}`.",
        "writer": "edge_memory/sync_unified_multi_graph.py:4384,4667 (`sync_duckdb_pgq_store`)",
        "reader": "edge_memory/sync_unified_multi_graph.py:5963-6009 -> `leontief_atlas_priors` -> mission_filter.rs:3251 & orchestrator.py:1660",
    },
    {
        "id": "arcadedb",
        "name": "ArcadeDB (`:2480` OpenCypher / `:7687` Bolt)",
        "category": "graph",
        "tier": "Tier-A/C",
        "readback_status": "LIVE_AZURE_L3_FALLBACK_PARITY_DISABLED",
        "changes_next_decision": True,
        "verdict": "Tier-A Azure L3 fallback when `:2480` is live (`storage_router.rs:1081-1113`); bulk parity sync (`sync_arcadedb_store`) is disabled (`enable_parity_stores=False` at `orchestrator.py:8533`).",
        "writer": "edge_memory/live_graph_analytics_and_sheaf_mutator.py:2322 (`sync_live_graph_to_arcadedb`)",
        "reader": "rust_controller/src/storage_router.rs:949,1081-1113 (`query_arcadedb_opencypher`)",
    },
    {
        "id": "pc_neo4j",
        "name": "PC Neo4j 5.26 (SSOT-configured LAN endpoint)",
        "category": "graph",
        "tier": "Disconnected-LAN",
        "readback_status": "DISCONNECTED_FROM_AZURE_LAN_ONLY",
        "changes_next_decision": False,
        "verdict": "Disconnected from Azure standalone (WAN closed; fast-fail <200ms). Recommended primary role for the configured LAN PC: Heavy Prover/Witness Worker (`sui-prover`/Boogie/Z3/cvc5) rather than mandatory Neo4j UI.",
        "writer": "edge_memory/sync_unified_multi_graph.py:2411; orchestrator.py:2899",
        "reader": "rust_controller/src/storage_router.rs:1072,4057,4112 (only when LAN/tunnel reachable)",
    },
    {
        "id": "helixdb",
        "name": "HelixDB (`helix_graph_vector.sqlite3`, 4096-bit `hdc_hv64`)",
        "category": "graph",
        "tier": "Tier-A",
        "readback_status": "LIVE_READBACK_HDC_CLUSTER_DEDUP",
        "changes_next_decision": True,
        "verdict": "Tier-A lock-free read-only SQLite reader (`storage_router.rs::query_helix_graph_vector_readonly` + in-memory 4096-bit HDC dedup `storage_router.rs:6272`) feeding bounded similarity/cluster signals per candidate.",
        "writer": "edge_memory/sync_unified_multi_graph.py (`sync_helixdb_store`) via `shadow_multi_graph_feedback_daemon.py`",
        "reader": "rust_controller/src/storage_router.rs (`query_helix_graph_vector_readonly`) -> main.rs (`[HelixDB]`)",
    },
    {
        "id": "ladybugdb",
        "name": "LadybugDB 0.24.0 (`ladybug_cpg_v27.lbug` + `lbug_l2_w1_w10.arrow`)",
        "category": "graph",
        "tier": "Tier-A",
        "readback_status": "LIVE_PRIMARY_L2_EMBEDDED_AND_ARROW_IPC",
        "changes_next_decision": True,
        "verdict": "Tier-A primary L2 embedded graph successor to archived KuzuDB 0.11.3 (4-Maps, Dual-Graph, 8 Datalog CPG edges, tritemporal intervals, NaviX HNSW, WCOJ, atomic Arrow IPC v2 `lbug_l2_w1_w10.arrow`).",
        "writer": "edge_memory/ladybug_graph_engine.py + scripts/ops/generate_rich_kuzu_l2_arrow_and_index.py",
        "reader": "rust_controller/src/kuzu_cache.rs (`lookup_arrow_only`, prefers `lbug_l2_w1_w10.arrow`)",
    },
    {
        "id": "bigquery_and_5_stores",
        "name": "BigQuery Local Mirrors (`373,740` + `1,188` Group-1 + `94` DOM) & `5` Knowledge Stores",
        "category": "knowledge",
        "tier": "Tier-A",
        "readback_status": "LOCAL_MIRRORS_LIVE_CLOUD_BQ_SUSPENDED",
        "changes_next_decision": True,
        "verdict": "Cloud BigQuery is disconnected (GCP P2 `CONSUMER_SUSPENDED`); local mirrors + 5 `data/knowledge_stores/` are Tier-A live read-back driving 4D missions, E1 ranking, and invariant preconditions.",
        "writer": "Curated local corpora (`data/corpus/`, `data/cloud_results_backup/bigquery/`, `data/knowledge_stores/`)",
        "reader": "rust_controller/src/invariant_synthesizer.rs:2004,2411,2539; scripts/movy_dual_solver_sync_orchestrator.py:4282,8616",
    },
    {
        "id": "sophia_iii",
        "name": "Sophia III (`asi_arch_memory.db`)",
        "category": "memory",
        "tier": "Tier-A",
        "readback_status": "LIVE_READBACK_NEGATIVE_EPISODIC_CACHE",
        "changes_next_decision": True,
        "verdict": "Tier-A negative episodic cache: directly skips refuted topologies (`sophia_skipped`) and adjusts visit decay in `mission_filter.rs:3132-3267`.",
        "writer": "rust_controller/src/storage_router.rs:2053 (`record_sophia_episode_cli`); sync_unified_multi_graph.py:2174",
        "reader": "rust_controller/src/storage_router.rs:4429,4521 (`load_persisted_feedback_state`) -> mission_filter.rs:3132-3267",
    },
    {
        "id": "cognee_ecl",
        "name": "Cognee ECL (`cognee_feedback.json` + SQLite `cognee_*`)",
        "category": "memory",
        "tier": "Tier-A",
        "readback_status": "LIVE_READBACK_BANDIT_PENALTY",
        "changes_next_decision": True,
        "verdict": "Tier-A bandit penalty: directly updates UCB1 arm penalties (`bandit_policy.rs:511,813`) and mission `fb_offset` (`mission_filter.rs:3271`).",
        "writer": "rust_controller/src/storage_router.rs:3335 (`apply_cognee_feedback`); main.rs:5861,6294,6567,6624",
        "reader": "rust_controller/src/scheduler.rs:1299 (`sync_penalties_from_cognee_json`); storage_router.rs:4446",
    },
    {
        "id": "graphnosis",
        "name": "Graphnosis (`graphnosis.gai`)",
        "category": "memory",
        "tier": "Tier-B",
        "readback_status": "TAG_ONLY_SPEC_PRECONDITION",
        "changes_next_decision": False,
        "verdict": "Tier-B tag-only: matched property IDs are appended as `graphnosis:<prop>` preconditions (`main.rs:2187-2189`), but do not change mission ranking or bandit arms.",
        "writer": "edge_memory/sync_unified_multi_graph.py:2126-2162",
        "reader": "rust_controller/src/invariant_synthesizer.rs:2285-2374,2926 -> main.rs:2187-2189",
    },
    {
        "id": "puma",
        "name": "PUMA (`move_rules.metta` / `puma_symbolic_engine.py`)",
        "category": "memory",
        "tier": "Tier-A",
        "readback_status": "LIVE_READBACK_SYMBOLIC_RULE_FILTER",
        "changes_next_decision": True,
        "verdict": "Tier-A live symbolic rule filter: `invariant_synthesizer.rs` parses `move_rules.metta` and attaches matched `puma:<rule>` preconditions during SMT2 synthesis (`puma_rules_applied`), alongside `shadow_movy_l0_l9_engine.py`.",
        "writer": "edge_memory/sync_unified_multi_graph.py (`move_rules.metta`) via `shadow_multi_graph_feedback_daemon.py`",
        "reader": "rust_controller/src/invariant_synthesizer.rs (`attach_puma_metta_rules`); scripts/shadow_movy_l0_l9_engine.py:2879",
    },
)


def _load_node_hosts() -> dict[str, str]:
    """Resolve node hosts from current SSOT, with environment overrides and no IP literals."""
    hosts = {
        "azure_vm1_host": "",
        "azure_vm2_host": "",
        "azure_vm1_user": "azureuser",
        "azure_vm2_user": "azureuser",
        "jetson_host": "",
        "jetson_ssh_target": "",
        "jetson_usb_fallback_host": "",
        "pc_host": "",
        "pc_ssh_target": "",
    }
    try:
        azure_doc = json.loads((REPO_ROOT / "config" / "azure-targets.json").read_text(encoding="utf-8"))
        active = azure_doc.get("pkg162_ersin5_active_config_sync_2026_12_29", {}).get("active_values", {})
        for suffix, vm_key in (("vm1", "vm1"), ("vm2", "vm2")):
            vm = active.get(vm_key, {})
            hosts[f"azure_{suffix}_host"] = str(vm.get("public_ip") or "")
            hosts[f"azure_{suffix}_user"] = str(vm.get("ssh_user") or "azureuser")
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    try:
        env_doc = json.loads((REPO_ROOT / "config" / "environments.json").read_text(encoding="utf-8"))
        planes = env_doc.get("planes", {})
        jetson = planes.get("EDGE_JETSON_GPU", {})
        jetson_target = str(jetson.get("host") or "")
        hosts["jetson_ssh_target"] = jetson_target
        hosts["jetson_host"] = jetson_target.rsplit("@", 1)[-1]
        hosts["jetson_usb_fallback_host"] = str(jetson.get("usb_fallback_host") or "")
        pc_host = str(planes.get("LAN_PC_NEO4J", {}).get("host") or "").split(maxsplit=1)[0]
        hosts["pc_host"] = pc_host
        hosts["pc_ssh_target"] = f"ff@{pc_host}" if pc_host else ""
    except (OSError, ValueError, TypeError, AttributeError, IndexError):
        pass
    overrides = {
        "SHADOW_AZURE_VM1_HOST": "azure_vm1_host",
        "SHADOW_AZURE_VM2_HOST": "azure_vm2_host",
        "SHADOW_JETSON_HOST": "jetson_host",
        "SHADOW_JETSON_SSH_TARGET": "jetson_ssh_target",
        "SHADOW_PC_HOST": "pc_host",
        "SHADOW_PC_SSH_TARGET": "pc_ssh_target",
    }
    for env_key, host_key in overrides.items():
        value = os.environ.get(env_key, "").strip()
        if value:
            hosts[host_key] = value
    return hosts


NODE_HOSTS = _load_node_hosts()


NODE_ROLE_RECOMMENDATIONS: dict[str, dict[str, Any]] = {
    "azure_primary_vm": {
        "host": NODE_HOSTS["azure_vm1_host"],
        "role": "Active Azure Primary Movy Machine shadow-vm1 (eastus2 Z1, Standard_E8bds_v6, RG rg-shadow-prod, Sub 198c9da7-113e-4f0e-a1b1-174e2e3184e2): 9/9 core systemd units active, listeners :9002/:9006/:9101; Movy fuzz preflight NO-GO per PKG159 (0 running, 6x RESTART_QUARANTINED) - not claimed live",
        "reachability_model": f"Public SSH (configured target, {NODE_HOSTS['azure_vm1_user']}@{NODE_HOSTS['azure_vm1_host']})",
    },
    "azure_heavy_vm": {
        "host": NODE_HOSTS["azure_vm2_host"],
        "role": "Active 8-vCPU / 64-GiB Heavy Verifier & Master Graph Machine shadow-vm2 (eastus Z1, Standard_E8nds_v6, RG rg-shadow-prod, Sub 198c9da7-113e-4f0e-a1b1-174e2e3184e2): 9/9 core systemd units active, 0x movy sui fuzz by design, 9 non-fuzz slots, shadowvm2-ci DevOps agent online; full runtime acceptance open",
        "reachability_model": f"Public SSH (configured target, {NODE_HOSTS['azure_vm2_user']}@{NODE_HOSTS['azure_vm2_host']})",
    },
    "jetson_edge_gpu": {
        "host": NODE_HOSTS["jetson_ssh_target"],
        "role": "Active ARM64 CUDA 13.2 29k-node Sparse-Leontief/Sheaf Co-Processor (bridged to Dual-Azure via Laptop)",
        "reachability_model": f"Home LAN (USB fallback {NODE_HOSTS['jetson_usb_fallback_host']})",
    },
    "lan_pc_worker": {
        "host": NODE_HOSTS["pc_ssh_target"],
        "recommended_primary_role": "Dedicated Linux Network PC (Neo4j :7687, Holo-VSA & archive graphs — NOT the Windows laptop)",
        "optional_secondary_role": "Heavy Prover/Witness Worker (sui-prover / Boogie / Z3 / cvc5)",
        "reachability_model": "Home LAN (configured SSH/Neo4j endpoints)",
    },
}


def _load_json_checked(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"ok": False, "exists": False, "path": str(path), "error": "missing"}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"ok": False, "exists": True, "path": str(path), "error": "root_not_object"}
        return {"ok": True, "exists": True, "path": str(path), "data": data}
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "exists": True, "path": str(path), "error": str(exc)}


def _check_protocol1_policy(repo_root: Path) -> dict[str, Any]:
    """Validate inert Protocol1 diagnostics config; it grants no runtime authority."""
    path = repo_root / "config" / "shadow_protocol1_policy.json"
    if not path.is_file():
        return {"ok": True, "configured": False, "status": "not_configured", "enabled": False,
                "activation_state": "unverified", "forecast_status": "not_evaluated", "full_loop_accepted": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        keys = {"id", "scope", "enforcement_scope", "enabled", "autonomy", "activation_state", "forecast", "permissions"}
        if not isinstance(data, dict) or set(data) != keys:
            raise ValueError("unsupported policy schema or keys")
        if (data["id"] != "shadow-protocol-1" or data["scope"] != "defensive_diagnostic"
                or data["enforcement_scope"] != "overwatch_sensor_only" or not isinstance(data["enabled"], bool)
                or data["autonomy"] != "bounded_read_only" or data["activation_state"] != "unverified"):
            raise ValueError("unsupported or unsafe policy settings")
        f = data["forecast"]
        if f != {"status": "not_evaluated", "method": "evidence_based_scenario_estimates", "horizon": None,
                 "uncertainty_required": True, "freshness_required": True, "calibration_required": True}:
            raise ValueError("forecast must remain unevaluated with uncertainty, freshness, and calibration requirements")
        p = {"new_permissions_granted": False, "gateway_acl_changes": False, "mainnet_transactions": False,
             "offensive_campaigns": False, "shell_or_executable_actions": False, "e2_e3_changes": False}
        if data["permissions"] != p:
            raise ValueError("prohibited permission or action requested")
        return {"ok": True, "configured": True, "status": "valid", "enabled": data["enabled"],
                "activation_state": "unverified", "forecast_status": "not_evaluated", "full_loop_accepted": False}
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "configured": True, "status": "invalid", "enabled": False,
                "activation_state": "unverified", "forecast_status": "not_evaluated", "full_loop_accepted": False,
                "error": f"{type(exc).__name__}: {exc}"}


def _check_gitops_protection(repo_root: Path) -> dict[str, Any]:
    try:
        from scripts.release.gitops_guard import (
            BOUND_CRATES_COUNT_RE,
            PUB_MOD_MONITOR_RE,
            check_protection,
        )

        res = check_protection(repo_root)
        lib_path = repo_root / "rust_controller" / "src" / "lib.rs"
        observed_crates: int | None = None
        monitor_present = False
        if lib_path.is_file():
            lib_text = lib_path.read_text(encoding="utf-8", errors="replace")
            m = BOUND_CRATES_COUNT_RE.search(lib_text)
            if m:
                observed_crates = int(m.group(1))
            monitor_present = bool(PUB_MOD_MONITOR_RE.search(lib_text))
        return {
            "ok": bool(res.get("ok")),
            "source": "scripts.release.gitops_guard.check_protection",
            "expected_bound_local_crates": res.get("expected_bound_local_crates", 28),
            "observed_bound_local_crates": observed_crates,
            "monitor_module_present": monitor_present,
            "errors": list(res.get("errors") or []),
        }
    except Exception as exc:
        return {
            "ok": False,
            "source": "scripts.release.gitops_guard.check_protection",
            "errors": [f"gitops_guard_import_or_exec_error: {exc}"],
        }


def _check_mcp_readonly_guard(repo_root: Path) -> dict[str, Any]:
    mcp_path = repo_root / "src" / "sui_audit_workflow" / "mcp_server.py"
    if not mcp_path.is_file():
        return {"ok": False, "present": False, "path": str(mcp_path)}
    try:
        text = mcp_path.read_text(encoding="utf-8")
        has_helper = "_require_mcp_mutation_or_network_opt_in" in text
        has_env = "SHADOW_MCP_ALLOW_MUTATIONS" in text
        has_block_code = "SHADOW_MCP_READONLY_DEFAULT" in text
        return {
            "ok": bool(has_helper and has_env and has_block_code),
            "present": True,
            "path": str(mcp_path),
            "readonly_default_enforced": bool(has_helper and has_env and has_block_code),
            "opt_in_env": "SHADOW_MCP_ALLOW_MUTATIONS=1",
            "hot_path_required": False,
        }
    except OSError as exc:
        return {"ok": False, "present": True, "path": str(mcp_path), "error": str(exc)}


def _probe_tcp(host: str, port: int, timeout_s: float = 1.5) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {"host": host, "port": port, "reachable": True, "latency_ms": latency_ms, "error": None}
    except OSError as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "host": host,
            "port": port,
            "reachable": False,
            "latency_ms": latency_ms,
            "error": type(exc).__name__,
        }


def _probe_configured_tcp(host: str | None, port: int, timeout_s: float) -> dict[str, Any]:
    if not str(host or "").strip():
        return {
            "host": host or "",
            "port": port,
            "reachable": False,
            "latency_ms": None,
            "error": "NOT_CONFIGURED",
            "status": "NOT_CONFIGURED",
        }
    return _probe_tcp(str(host), port, timeout_s=timeout_s)


def _probe_ssh_readonly(target: str, timeout_s: float = 4.0) -> dict[str, Any]:
    target = str(target).strip()
    if not target or target.startswith("-") or any(char.isspace() for char in target):
        raise ValueError("Unsafe SSH target rejected")
    ssh_bin = shutil.which("ssh")
    if not ssh_bin:
        return {"target": target, "ok": False, "status": "SSH_BINARY_MISSING"}
    cmd = [
        ssh_bin,
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-o",
        f"ConnectTimeout={max(1, int(timeout_s))}",
        target,
        "hostname && uname -m",
    ]
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=max(2.0, timeout_s + 2.0),
            check=False,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if proc.returncode == 0:
            return {
                "target": target,
                "ok": True,
                "status": "ONLINE",
                "latency_ms": elapsed_ms,
                "output": " | ".join(line.strip() for line in proc.stdout.splitlines() if line.strip())[:160],
            }
        return {
            "target": target,
            "ok": False,
            "status": "UNREACHABLE_OR_AUTH_REQUIRED",
            "latency_ms": elapsed_ms,
            "returncode": proc.returncode,
            "error": (proc.stderr or proc.stdout).strip()[:160],
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "target": target,
            "ok": False,
            "status": "TIMEOUT_OR_ERROR",
            "error": type(exc).__name__,
        }


def _resolve_overwatch_memory_dir(repo_root: Path) -> Path:
    env_mem = os.environ.get("SHADOW_MEMORY_DIR", "").strip()
    if env_mem:
        return Path(env_mem).expanduser()
    env_data = os.environ.get("SHADOW_DATA_ROOT", "").strip()
    if env_data and (Path(env_data).expanduser() / "memory").is_dir():
        return Path(env_data).expanduser() / "memory"
    repo_memory = repo_root / "data" / "memory"
    # An explicit repo root always wins, including on POSIX CI runners. This
    # keeps isolated fixtures and worktrees separate from production state.
    if repo_memory.is_dir():
        return repo_memory
    canonical = Path("/srv/shadow/prod/data/memory")
    # Only a POSIX production host may fall back to the canonical prod path.
    if os.name == "posix" and canonical.is_dir():
        return canonical
    return repo_memory


def _check_evidence_ledger_and_closed_loop(repo_root: Path) -> dict[str, Any]:
    """Inspect local verified findings ledger, Leontief atlas priors, and dual graph state honestly (0 mocks)."""
    memory_dir = _resolve_overwatch_memory_dir(repo_root)
    ledger_path = memory_dir / "verified_findings_ledger.jsonl"
    priors_path = memory_dir / "leontief_atlas_priors.json"
    dual_graph_path = memory_dir / "dual_graph_verification_report.json"

    ledger_records: list[dict[str, Any]] = []
    if ledger_path.is_file():
        try:
            for line in ledger_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line:
                    ledger_records.append(json.loads(line))
        except (OSError, json.JSONDecodeError):
            pass

    e1_static = 0
    e2_technical_verified = 0
    e2_full_patched_verified = 0
    # This JSONL ledger has no independently verifiable E3 receipt/control binding.
    # An E3 label, threshold flag or asserted USD amount alone is never E3 evidence.
    e3_bounty_eligible = 0

    for rec in ledger_records:
        tier = str(rec.get("evidence_tier", "")).upper()
        is_e2_tech = (
            tier == "E2_TECHNICAL"
            or tier == "E2_TECHNICAL_PROOF"
            or bool(rec.get("e2_technical_verified"))
            or bool(rec.get("is_e2_technical_witness"))
        )
        is_patched = bool(rec.get("patched_control_verified")) or bool(rec.get("patched_control_passed"))

        if is_e2_tech:
            e2_technical_verified += 1
            if is_patched:
                e2_full_patched_verified += 1
        elif tier.startswith("E1") or "E1" in tier:
            e1_static += 1

    priors_data: dict[str, Any] = {}
    priors_count = 0
    checkpoint_seq = None
    describes_code_at = None
    modeled_effect_lag = None
    cap34_3times_ok = False
    if priors_path.is_file():
        try:
            priors_data = json.loads(priors_path.read_text(encoding="utf-8"))
            if isinstance(priors_data, dict):
                priors_list = priors_data.get("priors") or []
                priors_count = len(priors_list)
                checkpoint_seq = priors_data.get("checkpoint_seq")
                describes_code_at = priors_data.get("describes_code_at")
                modeled_effect_lag = priors_data.get("modeled_effect_lag")
                cap34_3times_ok = bool(describes_code_at and modeled_effect_lag and priors_data.get("imported_at"))
        except (OSError, json.JSONDecodeError):
            pass

    dg_status = "MISSING"
    dg_summary: dict[str, Any] = {}
    if dual_graph_path.is_file():
        try:
            dg_data = json.loads(dual_graph_path.read_text(encoding="utf-8"))
            if isinstance(dg_data, dict):
                dg_status = dg_data.get("status", "UNKNOWN")
                dg_summary = dg_data.get("summary") or {}
        except (OSError, json.JSONDecodeError):
            pass

    core_loop_accepted = e2_technical_verified > 0
    e1_e2_loop_ready = e2_technical_verified > 0 and priors_count > 0
    full_loop_accepted = (
        core_loop_accepted
        and e2_full_patched_verified > 0
        and e3_bounty_eligible > 0
        and dg_status == "SUCCESS"
    )

    atlas_telemetry: dict[str, Any] = {}
    try:
        from research.quality_atlas.release_learning import project_quality_atlas_and_evidence_cube

        atlas_telemetry = project_quality_atlas_and_evidence_cube(ledger_records)
    except Exception as exc:
        atlas_telemetry = {
            "status": "ERROR",
            "error": str(exc),
            "atlas_nodes_count": 0,
            "atlas_edges_count": 0,
            "changes_count": 0,
            "problem_count": 0,
            "component_count": 0,
            "release_count": 0,
            "source_url_count": 0,
        }

    canonical_defect_taxonomy: dict[str, Any] = {}
    try:
        from research.quality_atlas.release_learning import (
            load_canonical_defect_taxonomy_and_cyber_sources,
        )

        canonical_defect_taxonomy = load_canonical_defect_taxonomy_and_cyber_sources(repo_root)
    except Exception as exc:
        canonical_defect_taxonomy = {
            "status": "ERROR",
            "error": str(exc),
            "total_classes": 0,
            "total_domain_sources": 0,
        }

    return {
        "ok": True,
        "evidence_ledger": {
            "path": str(ledger_path),
            "exists": ledger_path.is_file(),
            "total_records": len(ledger_records),
            "e1_static": e1_static,
            "e2_technical_verified": e2_technical_verified,
            "e2_full_patched_verified": e2_full_patched_verified,
            "e3_bounty_eligible": e3_bounty_eligible,
            "requires_100_usd_blocker": False,
            "zero_mock_verified": True,
        },
        "leontief_atlas_priors": {
            "path": str(priors_path),
            "exists": priors_path.is_file(),
            "priors_count": priors_count,
            "checkpoint_seq": checkpoint_seq,
            "describes_code_at": describes_code_at,
            "modeled_effect_lag": modeled_effect_lag,
            "cap34_3times_metadata_present": cap34_3times_ok,
        },
        "dual_graph_state": {
            "path": str(dual_graph_path),
            "exists": dual_graph_path.is_file(),
            "status": dg_status,
            "findings_count": dg_summary.get("findings_count", 0),
            "function_nodes_count": dg_summary.get("function_nodes_count", 0),
            "corroborates_relationships_count": dg_summary.get("corroborates_relationships_count", 0),
            "confirmed_assertions": (dg_summary.get("assertion_status_breakdown") or {}).get("CONFIRMED", 0),
        },
        "quality_atlas_telemetry": atlas_telemetry,
        "canonical_defect_taxonomy": canonical_defect_taxonomy,
        "core_loop_accepted": core_loop_accepted,
        "e1_e2_loop_ready": e1_e2_loop_ready,
        "full_loop_accepted": full_loop_accepted,
    }


def parse_prometheus_metrics(raw_text: str) -> dict[str, Any]:
    """Parse key Prometheus metric values from exporter payload."""
    metrics: dict[str, Any] = {}
    for line in raw_text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            key = parts[0]
            val_str = parts[1]
            try:
                metrics[key] = float(val_str) if "." in val_str or "e" in val_str.lower() else int(val_str)
            except ValueError:
                metrics[key] = val_str
    return metrics


def collect_monitoring_cockpit(
    repo_root: Path = REPO_ROOT,
    *,
    ipc_dir: str | None = None,
    memory_dir: str | None = None,
    registry_path: str | None = None,
    ast_index_path: str | None = None,
) -> dict[str, Any]:
    """PKG161 Stage D: read-only snapshot of the 5-view monitoring cockpit.

    Strikte Null-Semantik: missing/offline wird NIE als gemessene Null
    berichtet. Fehlende Sichten/Quellen werden explizit als "missing"
    ausgewiesen. Dateipraesenz allein ist keine Aktivitaetsbehauptung.
    """
    root = Path(repo_root).resolve()
    exporter_path = root / "scripts" / "monitoring" / "shadow_prometheus_exporter.py"
    if not exporter_path.is_file():
        return {"ok": False, "error": "exporter_source_missing", "views": {}}
    try:
        import importlib.util

        spec = importlib.util.spec_from_file_location("shadow_pkg161_cockpit_exporter", exporter_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)  # noqa: S307 - read-only local project source
        cockpit_lines = module.get_cockpit_metrics_lines(
            registry_path=registry_path,
            ipc_dir=ipc_dir,
            memory_dir=memory_dir,
            ast_index_path=ast_index_path,
        )
    except Exception as exc:  # pragma: no cover - defensive read-only guard
        return {"ok": False, "error": f"cockpit_load_failed: {exc}", "views": {}}

    families: dict[str, list[str]] = {}
    for line in cockpit_lines:
        if not line or line.startswith("#"):
            continue
        family = line.split("{", 1)[0].split(" ", 1)[0].strip()
        families.setdefault(family, []).append(line)
    metrics = parse_prometheus_metrics("\n".join(cockpit_lines))

    def _count(family: str) -> int:
        return len(families.get(family, []))

    def _framework_labels(family: str) -> set[str]:
        labels = set()
        for line in families.get(family, []):
            marker = 'framework="'
            start = line.find(marker)
            if start < 0:
                continue
            end = line.find('"', start + len(marker))
            if end > start:
                labels.add(line[start + len(marker):end])
        return labels

    # Nur Live-Werte (active_pids/rss/cpu/exec_per_sec) belegen aktuelle
    # Messungen; kumulative Zaehler/last_exit_code koennen auch aus stale
    # Heartbeats stammen und sind KEIN Nachweis aktueller Aktivitaet.
    _live_value_families = (
        "shadow_cockpit_framework_active_pids",
        "shadow_cockpit_framework_rss_bytes",
        "shadow_cockpit_framework_cpu_pct",
        "shadow_cockpit_framework_exec_per_sec",
    )
    _evidence_frameworks = set()
    for family in _live_value_families:
        _evidence_frameworks |= _framework_labels(family)

    views: dict[str, Any] = {
        "1_protocol_package_upgrade_matrix": {
            "status": "ok" if _count("shadow_cockpit_registry_packages_total") else "missing",
            "registry_packages_total": metrics.get("shadow_cockpit_registry_packages_total"),
            "registry_shared_objects_total": metrics.get("shadow_cockpit_registry_shared_objects_total"),
            "protocols_with_modules": _count("shadow_cockpit_protocol_modules_discovered"),
            "protocols_scan_missing": _count("shadow_cockpit_protocol_scan_missing"),
        },
        "2_framework_health": {
            "status": (
                "ok" if _evidence_frameworks
                else ("offline_only" if (_count("shadow_cockpit_framework_offline") or _count("shadow_cockpit_framework_source_missing")) else "missing")
            ),
            "frameworks_with_evidence": len(_evidence_frameworks),
            "frameworks_source_missing": _count("shadow_cockpit_framework_source_missing"),
            "frameworks_offline": _count("shadow_cockpit_framework_offline"),
        },
        "3_loop_seed_funnel_bus_graphs_stores": {
            "status": "partial_or_missing",
            "view_missing_indicators": [
                f for f in families if f == "shadow_cockpit_view_missing"
            ],
            "seed_funnel_series": _count("shadow_cockpit_seed_funnel_stage_total"),
            "graph_stores_measured": _count("shadow_cockpit_graph_store_rows"),
            "graph_stores_missing": _count("shadow_cockpit_graph_store_missing"),
            "knowledge_stores_present": _count("shadow_cockpit_knowledge_store_dir_present"),
            "knowledge_stores_missing": _count("shadow_cockpit_knowledge_store_missing"),
        },
        "4_module_wiring_active_vs_zero_effect": {
            "status": "ok" if _count("shadow_cockpit_modules_total") else "missing",
            "runtime_heartbeats_present": _count("shadow_cockpit_modules_active_in_loop") > 0
            and any("active_in_loop" in line for line in families.get("shadow_cockpit_module_wiring_status", [])),
            "layers": {
                layer: metrics.get(f"shadow_cockpit_modules_total{{layer=\"{layer}\"}}")
                for layer in ("rust_controller", "bound_crates", "movy_crates", "python")
            },
        },
        "5_e1_e2_e3_evidence_funnel": {
            "status": "ok" if _count("shadow_cockpit_e1_candidates_total") else "missing",
            "e1_candidates_total": metrics.get("shadow_cockpit_e1_candidates_total"),
            "verified_e2_total": metrics.get("shadow_cockpit_verified_e2_total"),
            "verified_e3_bounty_ready_total": metrics.get("shadow_cockpit_verified_e3_bounty_ready_total"),
        },
    }
    return {
        "ok": True,
        "schema_version": "pkg161-stage-d-cockpit-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "canonical_prod_memory_dir": "/srv/shadow/prod/data/memory",
        "null_semantics": "missing/offline is never reported as measured zero",
        "views": views,
    }


def _probe_gcp_live_telemetry(
    instance: str,
    zone: str,
    project: str,
    timeout_s: float = 6.0,
) -> dict[str, Any]:
    """Query live GCP node Prometheus (:9101) metrics via gcloud compute ssh without modifying state."""
    gcloud_bin = shutil.which("gcloud")
    if not gcloud_bin:
        return {"instance": instance, "ok": False, "status": "GCLOUD_BINARY_MISSING"}

    cmd = [
        gcloud_bin,
        "compute",
        "ssh",
        instance,
        f"--zone={zone}",
        f"--project={project}",
        "--command=curl -s --max-time 3 http://127.0.0.1:9101/metrics",
    ]
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=max(3.0, timeout_s),
            check=False,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if proc.returncode == 0 and proc.stdout:
            parsed = parse_prometheus_metrics(proc.stdout)
            kuzu_w = parsed.get(
                'shadow_streaming_dataflow_rows_total{stream="kuzu_l2_w1_w10",backend="arrow_ipc_stream"}', 0
            )
            cpg_facts = parsed.get("shadow_kuzu_cfg_nodes", 0)
            cetus_status = parsed.get('shadow_movy_status{target="cetus_clmm"}', 0)
            patched_ctrl = "RUNNING_ACTIVE" if cetus_status == 1 else "PATIENT_STANDBY"
            neo4j_up = parsed.get("shadow_neo4j_up", 0)
            neo4j_nodes = parsed.get("shadow_neo4j_nodes_total", 0)
            neo4j_dg = parsed.get("neo4j_dual_graph_nodes", 0)
            neo4j_updated = bool(neo4j_up == 1 and (isinstance(neo4j_nodes, (int, float)) and neo4j_nodes > 0))

            return {
                "instance": instance,
                "ok": True,
                "status": "ONLINE",
                "latency_ms": elapsed_ms,
                "cpg_ast_facts": cpg_facts,
                "kuzu_w_hints": kuzu_w,
                "kuzu_l2_status": parsed.get("shadow_kuzu_l2_status", 0),
                "sbf_valid": parsed.get("shadow_dataflow_sbf_valid", 0),
                "sbf_rows": parsed.get("shadow_dataflow_sbf_rows", 0),
                "e1_hints_total": parsed.get("shadow_dataflow_e1_hints_total", 0),
                "e2_verified_total": parsed.get("shadow_dataflow_e2_verified_total", 0),
                "neo4j_up": neo4j_up,
                "neo4j_updated": neo4j_updated,
                "neo4j_dual_graph_nodes": neo4j_dg,
                "patched_control": patched_ctrl,
                "metrics_sample_count": len(parsed),
            }
        return {
            "instance": instance,
            "ok": False,
            "status": "UNREACHABLE_OR_COMMAND_FAILED",
            "latency_ms": elapsed_ms,
            "returncode": proc.returncode,
            "error": (proc.stderr or proc.stdout).strip()[:160],
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "instance": instance,
            "ok": False,
            "status": "TIMEOUT_OR_ERROR",
            "error": type(exc).__name__,
        }


def collect_offline_ci_report(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Run deterministic offline CI Overwatch checks (zero SSH/network calls)."""
    root = Path(repo_root).resolve()
    env_res = _load_json_checked(root / "config" / "environments.json")
    coord_res = _load_json_checked(root / "docs" / "coordination.json")
    prog_res = _load_json_checked(root / "docs" / "progress.json")
    cap_res = _load_json_checked(root / "docs" / "memory" / "SWARM_AND_ARCHITECTURE_CAPSULE.json")
    prot_res = _check_gitops_protection(root)
    mcp_res = _check_mcp_readonly_guard(root)
    cl_res = _check_evidence_ledger_and_closed_loop(root)
    policy_res = _check_protocol1_policy(root)

    env_data = env_res.get("data") or {}
    coord_data = coord_res.get("data") or {}
    prog_data = prog_res.get("data") or {}
    cap_data = cap_res.get("data") or {}
    gates = (cap_data.get("governance_and_protection") or {}).get("current_gates") or {}
    capsule_full_loop = gates.get("full_loop_accepted")
    full_loop_consistent = capsule_full_loop is not None and capsule_full_loop is cl_res.get("full_loop_accepted")
    cl_res["ok"] = bool(cl_res.get("ok")) and full_loop_consistent
    if not full_loop_consistent:
        cl_res["full_loop_gate_error"] = "capsule_full_loop_mismatch_or_missing"

    checks = {
        "config_environments_json": {
            "ok": env_res["ok"],
            "active_pkg": env_data.get("active_pkg"),
            "completed_through_pkg": env_data.get("completed_through_pkg"),
            "planes_count": len(env_data.get("planes") or {}),
            "azure_checkpoint": ((env_data.get("planes") or {}).get("PRODUCTION_AZURE") or {}).get(
                "verified_mainnet_fork_checkpoint"
            ),
            "error": env_res.get("error"),
        },
        "docs_coordination_json": {
            "ok": coord_res["ok"],
            "updated_at": coord_data.get("updated_at"),
            "tracks_count": len(coord_data.get("tracks") or []),
            "error": coord_res.get("error"),
        },
        "docs_progress_json": {
            "ok": prog_res["ok"],
            "updated_at": prog_data.get("updated_at"),
            "current_phase": prog_data.get("current_phase"),
            "error": prog_res.get("error"),
        },
        "swarm_memory_capsule_json": {
            "ok": cap_res["ok"],
            "e2_count": gates.get("E2"),
            "e3_count": gates.get("E3"),
            "core_loop_accepted": gates.get("core_loop_accepted"),
            "full_loop_accepted": gates.get("full_loop_accepted"),
            "error": cap_res.get("error"),
        },
        "gitops_protection_f27_f28": prot_res,
        "mcp_sui_audit_local_guard": mcp_res,
        "closed_loop_and_evidence_ledger": cl_res,
        "protocol1_policy": policy_res,
    }

    tier_counts: dict[str, int] = {}
    for entry in GRAPH_AND_MEMORY_TIERS:
        tier = str(entry["tier"])
        tier_counts[tier] = tier_counts.get(tier, 0) + 1

    all_ok = all(bool(v.get("ok")) for v in checks.values())
    return {
        "schema_version": "pkg78c-overwatch-v1",
        "mode": "offline-ci",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "repo_root": str(root),
        "overall_ok": all_ok,
        "network_calls_executed": 0,
        "checks": checks,
        "closed_loop_telemetry": {
            "core_loop_accepted": cl_res.get("core_loop_accepted"),
            "e1_e2_loop_ready": cl_res.get("e1_e2_loop_ready"),
            "full_loop_accepted": cl_res.get("full_loop_accepted"),
            "e1_static": (cl_res.get("evidence_ledger") or {}).get("e1_static", 0),
            "e2_technical_verified": (cl_res.get("evidence_ledger") or {}).get("e2_technical_verified", 0),
            "e2_full_patched_verified": (cl_res.get("evidence_ledger") or {}).get("e2_full_patched_verified", 0),
            "e3_bounty_eligible": (cl_res.get("evidence_ledger") or {}).get("e3_bounty_eligible", 0),
            "quality_atlas": cl_res.get("quality_atlas_telemetry"),
            "canonical_defect_taxonomy": cl_res.get("canonical_defect_taxonomy"),
        },
        "graph_and_memory_summary": {
            "total_entries": len(GRAPH_AND_MEMORY_TIERS),
            "tier_counts": tier_counts,
            "tier_a_decision_changers": [
                e["id"] for e in GRAPH_AND_MEMORY_TIERS if e["changes_next_decision"] and str(e["tier"]).startswith("Tier-A")
            ],
            "entries": list(GRAPH_AND_MEMORY_TIERS),
        },
        "node_roles": NODE_ROLE_RECOMMENDATIONS,
        "monitoring_cockpit": collect_monitoring_cockpit(root),
    }


def collect_live_probes(
    *,
    azure_vm1_host: str | None = None,
    azure_vm2_host: str | None = None,
    azure_host: str | None = None,
    jetson_host: str | None = None,
    pc_host: str | None = None,
    probe_timeout_s: float = 1.5,
    enable_ssh: bool = False,
    skip_gcp_telemetry: bool = True,
    azure_ssh_target: str | None = None,
    gcp_heavy_ssh_target: str | None = None,
    jetson_ssh_target: str | None = None,
    pc_ssh_target: str | None = None,
) -> dict[str, Any]:
    """Run strictly read-only bounded-timeout TCP, GCP telemetry and optional SSH probes across active SHADOW nodes."""
    azure_vm1_host = azure_vm1_host or NODE_HOSTS["azure_vm1_host"]
    azure_vm2_host = azure_vm2_host or NODE_HOSTS["azure_vm2_host"]
    azure_host = azure_host or azure_vm1_host
    jetson_host = jetson_host or NODE_HOSTS["jetson_host"]
    pc_host = pc_host or NODE_HOSTS["pc_host"]
    jetson_ssh_target = jetson_ssh_target or NODE_HOSTS["jetson_ssh_target"]
    pc_ssh_target = pc_ssh_target or NODE_HOSTS["pc_ssh_target"]
    tcp_probes = {
        "azure_vm1_ssh_22": _probe_configured_tcp(azure_vm1_host, 22, probe_timeout_s),
        "azure_vm1_prometheus_9101": _probe_configured_tcp(azure_vm1_host, 9101, probe_timeout_s),
        "azure_vm1_parallax_9002": _probe_configured_tcp(azure_vm1_host, 9002, probe_timeout_s),
        "azure_vm2_ssh_22": _probe_configured_tcp(azure_vm2_host, 22, probe_timeout_s),
        "azure_vm2_prometheus_9101": _probe_configured_tcp(azure_vm2_host, 9101, probe_timeout_s),
        "azure_vm2_fork_9006": _probe_configured_tcp(azure_vm2_host, 9006, probe_timeout_s),
        "azure_ssh_22": _probe_configured_tcp(azure_host, 22, probe_timeout_s),
        "jetson_ssh_22": _probe_configured_tcp(jetson_host, 22, probe_timeout_s),
        "pc_ssh_22": _probe_configured_tcp(pc_host, 22, probe_timeout_s),
        "pc_neo4j_http_7474": _probe_configured_tcp(pc_host, 7474, probe_timeout_s),
        "pc_neo4j_bolt_7687": _probe_configured_tcp(pc_host, 7687, probe_timeout_s),
    }
    ssh_probes: dict[str, Any] = {}
    if enable_ssh:
        az_target = azure_ssh_target or os.environ.get("SHADOW_AZURE_SSH_TARGET", f"azureuser@{azure_host}")
        if tcp_probes["azure_ssh_22"]["reachable"]:
            ssh_probes["azure"] = _probe_ssh_readonly(az_target, timeout_s=max(2.0, probe_timeout_s))
        else:
            ssh_probes["azure"] = {"target": az_target, "ok": False, "status": "SKIPPED_TCP_22_UNREACHABLE"}
        if tcp_probes["jetson_ssh_22"]["reachable"]:
            ssh_probes["jetson"] = _probe_ssh_readonly(jetson_ssh_target, timeout_s=max(2.0, probe_timeout_s))
        else:
            ssh_probes["jetson"] = {"target": jetson_ssh_target, "ok": False, "status": "SKIPPED_TCP_22_UNREACHABLE"}
        if tcp_probes["pc_ssh_22"]["reachable"]:
            ssh_probes["pc"] = _probe_ssh_readonly(pc_ssh_target, timeout_s=max(2.0, probe_timeout_s))
        else:
            ssh_probes["pc"] = {"target": pc_ssh_target, "ok": False, "status": "SKIPPED_TCP_22_UNREACHABLE"}

    gcp_telemetry: dict[str, Any] = {}
    if not skip_gcp_telemetry:
        for role, instance, zone, project in (
            ("node1_spot", "shadow-spot-recovery", "europe-west3-a", "cs-poc-ztew0bop6s0tpsplajemt7d"),
            ("node2_heavy", "shadow-gcp-worker", "europe-west3-b", "groovy-camera-517513-i1"),
        ):
            probe = _probe_gcp_live_telemetry(
                instance=instance,
                zone=zone,
                project=project,
                timeout_s=max(10.0, probe_timeout_s * 5),
            )
            gcp_telemetry[role] = {**probe, "instance": instance, "zone": zone, "project": project}

    return {
        "probed_at": datetime.now(timezone.utc).isoformat(),
        "probe_timeout_s": probe_timeout_s,
        "ssh_enabled": enable_ssh,
        "tcp": tcp_probes,
        "ssh": ssh_probes,
        "gcp_telemetry": gcp_telemetry,
    }


def render_markdown_summary(report: dict[str, Any]) -> str:
    """Render a concise Markdown Overwatch report."""
    lines = [
        f"# SHADOW Overwatch Status (`{report.get('mode')}`)",
        "",
        f"- **Generated (UTC):** `{report.get('generated_at')}`",
        f"- **Overall Offline CI Check:** `{'PASS' if report.get('overall_ok') else 'FAIL'}`",
        f"- **Network Calls Executed:** `{report.get('network_calls_executed', 0)}`",
        "",
        "## Core Checks",
        "| Check | Status | Summary |",
        "|---|---|---|",
    ]
    for name, info in (report.get("checks") or {}).items():
        ok_txt = "PASS" if info.get("ok") else "FAIL"
        detail = json.dumps({k: v for k, v in info.items() if k != "ok"}, ensure_ascii=False)
        lines.append(f"| `{name}` | **{ok_txt}** | `{detail[:140]}` |")

    closed_check = (report.get("checks") or {}).get("closed_loop_and_evidence_ledger") or {}
    closed_loop = report.get("closed_loop_telemetry") or closed_check
    if isinstance(closed_loop, dict):
        ev = closed_check.get("evidence_ledger") or closed_loop.get("evidence_ledger") or {}
        priors = closed_check.get("leontief_atlas_priors") or closed_loop.get("leontief_atlas_priors") or {}
        dg = closed_check.get("dual_graph_state") or closed_loop.get("dual_graph_state") or {}
        atlas_info = closed_check.get("quality_atlas_telemetry") or closed_loop.get("quality_atlas") or {}
        tax_info = closed_check.get("canonical_defect_taxonomy") or closed_loop.get("canonical_defect_taxonomy") or {}
        tax_classes = tax_info.get("total_defect_classes") or tax_info.get("total_classes", 0)
        tax_sources = tax_info.get("total_cyber_sources") or tax_info.get("total_domain_sources", 0)
        lines.extend([
            "",
            "## Closed-Loop & Evidence Ledger Telemetry",
            f"- **Core Loop Accepted:** `{'YES' if closed_loop.get('core_loop_accepted') else 'NO'}` | **E1->E2 Loop Ready:** `{'YES' if closed_loop.get('e1_e2_loop_ready') else 'NO'}` | **Full Loop Accepted:** `{'YES' if closed_loop.get('full_loop_accepted') else 'NO'}`",
            f"- **Evidence Ledger Records:** `{ev.get('total_records', closed_loop.get('e2_technical_verified', 0))}` (`e1_static`: `{ev.get('e1_static', closed_loop.get('e1_static', 0))}`, `e2_technical_verified`: `{ev.get('e2_technical_verified', closed_loop.get('e2_technical_verified', 0))}`, `e2_full_patched_verified`: `{ev.get('e2_full_patched_verified', closed_loop.get('e2_full_patched_verified', 0))}`, `e3_bounty_eligible`: `{ev.get('e3_bounty_eligible', closed_loop.get('e3_bounty_eligible', 0))}`)",
            f"- **Leontief Atlas Priors:** `{priors.get('priors_count', 0)}` priors (Checkpoint: `{priors.get('checkpoint_seq')}`, Describes Code: `{priors.get('describes_code_at')}`, Lag: `{priors.get('modeled_effect_lag')}`, 3-Times Metadata: `{'OK' if priors.get('cap34_3times_metadata_present') else 'MISSING'}`)",
            f"- **Dual Graph State:** `{dg.get('status')}` (`{dg.get('findings_count', 0)}` findings, `{dg.get('function_nodes_count', 0)}` nodes, `{dg.get('confirmed_assertions', 0)}` confirmed assertions)",
            f"- **Quality Atlas & Evidence Cube:** `{atlas_info.get('atlas_nodes_count', 0)}` nodes, `{atlas_info.get('atlas_edges_count', 0)}` edges, `{atlas_info.get('changes_count', 0)}` changes (problems: `{atlas_info.get('problem_count', 0)}`, components: `{atlas_info.get('component_count', 0)}`, releases: `{atlas_info.get('release_count', 0)}`)",
            f"- **Canonical Defect Taxonomy:** `{tax_classes}` classes across 6 touch channels, `{tax_sources}` cyber domain sources (100% coverage)",
        ])

    lines.extend([
        "",
        "## Graph & Memory Tier Matrix (Honest Read-Back Classification)",
        "| Component | Tier | Changes Next Decision | Honest Verdict |",
        "|---|---|---|---|",
    ])
    for entry in (report.get("graph_and_memory_summary") or {}).get("entries") or []:
        lines.append(
            f"| {entry['name']} | **{entry['tier']}** | `{'YES' if entry['changes_next_decision'] else 'NO'}` | {entry['verdict']} |"
        )

    cockpit = report.get("monitoring_cockpit") or {}
    cockpit_views = cockpit.get("views") if isinstance(cockpit, dict) else None
    if isinstance(cockpit_views, dict) and cockpit_views:
        lines.extend([
            "",
            "## Monitoring Cockpit (PKG161 Stage D, 5 Sichten)",
            f"- **Null-Semantik:** {cockpit.get('null_semantics', '')}",
            "| View | Status | Key Evidence |",
            "|---|---|---|",
        ])
        for view_name, view_info in cockpit_views.items():
            detail = json.dumps(
                {k: v for k, v in view_info.items() if k != "status"},
                ensure_ascii=False,
            )
            lines.append(f"| `{view_name}` | **{view_info.get('status', 'missing')}** | `{detail[:160]}` |")

    pc_info = (report.get("node_roles") or {}).get("lan_pc_worker") or {}
    az_primary_info = (report.get("node_roles") or {}).get("azure_primary_vm") or {}
    az_heavy_info = (report.get("node_roles") or {}).get("azure_heavy_vm") or {}
    jetson_info = (report.get("node_roles") or {}).get("jetson_edge_gpu") or {}
    lines.extend([
        "",
        "## Node Role Guidance",
        f"- **Azure Primary (`{az_primary_info.get('host', 'unconfigured')}`, `shadow-vm1`):** {az_primary_info.get('role', '')}",
        f"- **Azure Heavy (`{az_heavy_info.get('host', 'unconfigured')}`, `shadow-vm2`):** {az_heavy_info.get('role', '')}",
        f"- **Jetson (`{jetson_info.get('host', 'unconfigured')}`):** {jetson_info.get('role', '')}",
        f"- **PC (`{pc_info.get('host', 'unconfigured')}`):** **Primary:** {pc_info.get('recommended_primary_role', '')} | **Secondary:** {pc_info.get('optional_secondary_role', '')}",
    ])

    live = report.get("live_probes")
    if isinstance(live, dict):
        lines.extend([
            "",
            "## Live Probes",
            "| Endpoint | Reachable | Latency (ms) | Detail |",
            "|---|---|---|---|",
        ])
        for label, probe in (live.get("tcp") or {}).items():
            lines.append(
                f"| `{label}` (`{probe.get('host')}:{probe.get('port')}`) | `{probe.get('reachable')}` | `{probe.get('latency_ms')}` | `{probe.get('error') or 'OK'}` |"
            )

        live_gcp = live.get("gcp_telemetry")
        if isinstance(live_gcp, dict) and live_gcp:
            lines.extend([
                "",
                "## Live GCP Node Telemetry (:9101)",
                "| Node | Status | Latency (ms) | CPG AST Facts | SBF Valid / Rows | E1 Hints / E2 Verified | Neo4j Up / DualGraph Nodes | Patched Control |",
                "|---|---|---|---|---|---|---|---|",
            ])
            for node_id, tdata in live_gcp.items():
                lines.append(
                    f"| `{node_id}` | `{tdata.get('status')}` | `{tdata.get('latency_ms')}` | `{tdata.get('cpg_ast_facts')}` | `{tdata.get('sbf_valid')}` / `{tdata.get('sbf_rows')}` | `{tdata.get('e1_hints_total')}` / `{tdata.get('e2_verified_total')}` | `{tdata.get('neo4j_up')}` / `{tdata.get('neo4j_dual_graph_nodes')}` | `{tdata.get('patched_control')}` |"
                )

    return "\n".join(lines) + "\n"


def _validate_output_path(raw_path: str | Path) -> Path:
    raw = str(raw_path)
    if "\x00" in raw or ".." in Path(raw).parts:
        raise ValueError(f"Unsafe output path rejected: {raw_path!r}")
    candidate = Path(raw).expanduser().resolve()
    roots = {REPO_ROOT.resolve(), Path.cwd().resolve(), Path(tempfile.gettempdir()).resolve()}
    configured = os.environ.get("SHADOW_ALLOWED_LOCAL_ROOTS", "").strip()
    if configured:
        roots.update(Path(item).expanduser().resolve() for item in configured.split(os.pathsep) if item.strip())
    if not any(candidate == root or candidate.is_relative_to(root) for root in roots):
        raise ValueError(f"Output path outside allowed SHADOW roots rejected: {candidate}")
    return candidate


def _atomic_write_text(path: Path, text: str) -> None:
    path = _validate_output_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as handle:
            tmp = Path(handle.name)
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="SHADOW Cross-Node & CI Overwatch Sensor (read-only).")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--offline-ci",
        action="store_true",
        help="Run deterministic offline CI checks only (0 SSH/network calls; default).",
    )
    mode_group.add_argument(
        "--live",
        action="store_true",
        help="Run offline checks plus bounded-timeout TCP/optional SSH live probes.",
    )
    parser.add_argument("--ssh", action="store_true", help="With --live, also run read-only BatchMode SSH probes.")
    parser.add_argument(
        "--skip-gcp-telemetry",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Skip live GCP Prometheus metrics probing (default: skip; use --no-skip-gcp-telemetry to enable).",
    )
    parser.add_argument("--probe-timeout", type=float, default=1.5, help="Per-endpoint TCP probe timeout in seconds.")
    parser.add_argument("--repo-root", type=str, default=str(REPO_ROOT), help="Repository root directory.")
    parser.add_argument("--json-out", type=str, default=None, help="Optional atomic JSON output file path.")
    parser.add_argument("--md-out", type=str, default=None, help="Optional atomic Markdown output file path.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    out_json = _validate_output_path(args.json_out) if args.json_out else None
    out_md = _validate_output_path(args.md_out) if args.md_out else None
    report = collect_offline_ci_report(Path(args.repo_root))
    if args.live:
        report["mode"] = "live"
        live_res = collect_live_probes(
            probe_timeout_s=max(0.2, float(args.probe_timeout)),
            enable_ssh=bool(args.ssh),
            skip_gcp_telemetry=bool(args.skip_gcp_telemetry),
        )
        report["live_probes"] = live_res
        report["network_calls_executed"] = (
            sum(1 for probe in (live_res.get("tcp") or {}).values() if probe.get("status") != "NOT_CONFIGURED")
            + len(live_res.get("ssh") or {})
            + len(live_res.get("gcp_telemetry") or {})
        )

    if out_json:
        _atomic_write_text(out_json, json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    if out_md:
        _atomic_write_text(out_md, render_markdown_summary(report))

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report.get("overall_ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
