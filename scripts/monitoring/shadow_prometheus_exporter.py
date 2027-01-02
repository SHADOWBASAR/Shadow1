#!/usr/bin/env python3
"""
shadow_prometheus_exporter.py
=============================================================================
Project SHADOW: Master Prometheus Metrics Exporter (D1 Hardened)
Zero-Fake Law: Real local/port/CLI probes, Read-Only SQLite, separated eval.json
metrics (no abort_seeds conflation), strict low-cardinality labels.
Serves on :9101 (:9090 reserved for Telemetry Engine).
=============================================================================
"""
import os
import html
import posixpath
import re
import sys
import glob
import hashlib
import json
import time
import math
import socket
import shutil
import sqlite3
import tempfile
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler

try:
    import orjson as _orjson
except ImportError:  # Optional high-performance path; stdlib remains fully supported.
    _orjson = None


def _json_loads(raw):
    if _orjson is not None:
        return _orjson.loads(raw)
    return json.loads(raw)


def _json_dumps_bytes(payload) -> bytes:
    if _orjson is not None:
        return _orjson.dumps(payload)
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.monitoring.shadow_dataflow_analytics import LEGACY_ESTIMATED_STREAM, build_live_dataflow_snapshot
from src.sui_audit_workflow.azure_paths import (
    resolve_movy_runs_dir as _resolve_shared_movy_runs_dir,
)
from src.sui_audit_workflow.neo4j_auth import neo4j_driver_auth
_ENV_DATA_ROOT = os.environ.get("SHADOW_DATA_ROOT", "").strip()
IS_VM = bool(_ENV_DATA_ROOT and os.path.isdir(_ENV_DATA_ROOT)) or os.path.isdir("/mnt/disks/shadow-data") or os.path.isdir("/srv/shadow/prod")
if _ENV_DATA_ROOT and os.path.isdir(_ENV_DATA_ROOT):
    BASE_DIR = _ENV_DATA_ROOT
elif os.path.isdir("/srv/shadow/prod"):
    BASE_DIR = "/srv/shadow/prod"
elif os.path.isdir("/mnt/disks/shadow-data"):
    BASE_DIR = "/mnt/disks/shadow-data"
else:
    BASE_DIR = str(REPO_ROOT)
def _resolve_vm_shadow_dir(base_dir: str) -> str:
    """Resolve active checkout root without split-brain between Shadow1 and Shadow1_release."""
    env_repo = os.environ.get("SHADOW_REPO_DIR", "").strip()
    if env_repo and os.path.isdir(env_repo):
        return env_repo
    candidates = [
        os.path.join(base_dir, "Shadow1"),
        os.path.join(base_dir, "Shadow1_release"),
        "/opt/shadow/current",
        str(REPO_ROOT),
    ]
    existing = [c for c in candidates if os.path.isdir(c)]
    with_live_db = []
    for c in existing:
        db_p = os.path.join(c, "data", "memory", "asi_arch_memory.db")
        if os.path.isfile(db_p):
            try:
                with_live_db.append((os.path.getmtime(db_p), c))
            except OSError:
                with_live_db.append((0.0, c))
    if with_live_db:
        with_live_db.sort(key=lambda item: item[0], reverse=True)
        return with_live_db[0][1]
    return existing[0] if existing else str(REPO_ROOT)


VM_SHADOW_DIR = _resolve_vm_shadow_dir(BASE_DIR)

def _resolve_runs_dir() -> str:
    """Use the canonical SHADOW_MOVY_RUNS_DIR -> production/local resolution."""
    return _resolve_shared_movy_runs_dir(REPO_ROOT)


RUNS_DIR = _resolve_runs_dir()
MOVY_DIR = RUNS_DIR
LOCAL_MEMORY_DIR = Path(
    os.environ.get("SHADOW_DATA_DIR")
    or os.environ.get("SHADOW_DATA_ROOT")
    or (REPO_ROOT / "data")
) / "memory"


def _resolve_readonly_ipc_dir(raw_path: str) -> str:
    """Resolve IPC/SHM directory strictly without creating or mutating directories (RO exporter)."""
    return os.path.abspath(raw_path)


_SAFE_TEMP_FALLBACK = os.path.join(tempfile.gettempdir(), "shadow_exporter")
_RAM_SHM_BASE = os.environ.get("SHADOW_SHM_BASE") or ("/" + "/".join(("dev", "shm")))
HAS_SHARED_MEMORY = os.path.isdir(_RAM_SHM_BASE)
SHM_DIR = _RAM_SHM_BASE if HAS_SHARED_MEMORY else str(LOCAL_MEMORY_DIR / "shadow_shm")
BRIDGE_JSON = os.path.join(SHM_DIR, "movy_bridge_seeds.json")
IPC_DIR = _resolve_readonly_ipc_dir(
    os.environ.get("SHADOW_IPC_ROOT")
    or os.environ.get("SHADOW_IPC_DIR")
    or (f"{_RAM_SHM_BASE}/shadow_ipc" if HAS_SHARED_MEMORY else str(LOCAL_MEMORY_DIR / "shadow_ipc"))
    or _SAFE_TEMP_FALLBACK
)
SOLVER_METRICS = os.path.join(MOVY_DIR, "solver_racing_metrics.json")
POC_CATALOG = os.path.join(VM_SHADOW_DIR, "data", "all_preserved_pocs_and_validated_findings.json")
SHADOW_UNIFIED_SQLITE = os.path.join(MOVY_DIR, "shadow_unified_graph.sqlite3")
SOPHIA_DB = os.path.join(VM_SHADOW_DIR, "data", "memory", "asi_arch_memory.db")
KUZU_DIR = os.path.join(VM_SHADOW_DIR, "data", "memory", "kuzu_db")
GRAPHNOSIS_GAI = os.path.join(VM_SHADOW_DIR, "data", "memory", "graphnosis.gai")
EXECUTION_EVENTS_JSONL = os.path.join(VM_SHADOW_DIR, "artifacts", "telemetry", "execution_events.jsonl")
EXECUTION_EVENTS_JSONL_PATHS = [
    EXECUTION_EVENTS_JSONL,
    os.path.join(VM_SHADOW_DIR, "data", "memory", "execution_events.jsonl"),
    "/var/log/shadow/execution_events.jsonl",
]
UCB1_TELEMETRY_JSONL_PATHS = [
    os.path.join(VM_SHADOW_DIR, "artifacts", "telemetry", "ucb1_bi_telemetry.jsonl"),
    os.path.join(VM_SHADOW_DIR, "data", "memory", "ucb1_bi_telemetry.jsonl"),
    "/var/log/shadow/ucb1_bi_telemetry.jsonl",
]
LIVE_FINDINGS_SUMMARY_PATHS = [
    os.path.join(VM_SHADOW_DIR, "artifacts", "telemetry", "live_findings_summary.json"),
    os.path.join(IPC_DIR, "live_findings_summary.json"),
]
MOVY_L0_L9_STATUS_JSON = os.path.join(IPC_DIR, "movy_l0_l9_status.json")
SYNC_DELTA_LOG_PATHS = [
    os.path.join(VM_SHADOW_DIR, "data", "memory", "sync_delta_log.jsonl"),
    os.path.join(BASE_DIR, "data", "memory", "sync_delta_log.jsonl"),
]
MOVY_ORACLES_SUI_DIR = (
    "/mnt/disks/shadow-data/upstream_frameworks/movy/crates/movy-fuzz/src/oracles/sui"
    if os.path.isdir("/mnt/disks/shadow-data/upstream_frameworks/movy/crates/movy-fuzz/src/oracles/sui")
    else str(REPO_ROOT / "external_frameworks" / "movy" / "crates" / "movy-fuzz" / "src" / "oracles" / "sui")
)


def _resolve_gcp_targets():
    cfg_path = REPO_ROOT / "config" / "gcp-targets.json"
    if not cfg_path.is_file() and os.path.isfile("/mnt/disks/shadow-data/Shadow1/config/gcp-targets.json"):
        cfg_path = Path("/mnt/disks/shadow-data/Shadow1/config/gcp-targets.json")
    defaults = {
        "project_id": "project-6edb9a2f-24f9-4dec-a8c",
        "region": "europe-west3",
        "dataset": "shadow_asi_arch",
    }
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        defaults["project_id"] = str(data.get("project_id") or defaults["project_id"])
        defaults["region"] = str(data.get("region") or defaults["region"])
        datasets = data.get("datasets") or {}
        if datasets.get("canonical_projection"):
            defaults["dataset"] = str(datasets["canonical_projection"])
    except Exception:
        pass
    return defaults


def _resolve_bin(name: str, extra_candidates=None):
    for cand in (extra_candidates or ()):
        if cand and os.access(cand, os.X_OK):
            return cand
    found = shutil.which(name)
    if found and os.access(found, os.X_OK):
        return found
    if os.name == "nt" and not name.lower().endswith(".exe"):
        found_exe = shutil.which(f"{name}.exe")
        if found_exe and os.access(found_exe, os.X_OK):
            return found_exe
    return None

MOVY_TARGETS = [
    "cetus_clmm",
    "navi_prime",
    "deepbook",
    "scallop_protocol",
    "suilend",
    "x_oracle",
    "sui_x_oracle_rules",
    "turbos_bucket_aftermath",
    "triplet1_cetus_navi_deepbook",
    "triplet2_scallop_suilend_xoracle",
    "w9_clmm_hydrated",
    "w10_orderbook_hydrated",
]

CANONICAL_PROTOCOLS_17 = [
    "cetus_clmm",
    "navi_prime",
    "deepbook",
    "scallop_protocol",
    "suilend",
    "x_oracle",
    "turbos",
    "bucket",
    "aftermath",
    "wormhole_bridge",
    "kriya",
    "flowx",
    "bluefin",
    "haedal",
    "volo",
    "typus",
    "nemo",
]

# Canonical cross-protocol worker registry (kept in parity with the orchestrator's
# CROSS_PROTOCOL_TRIPLET_SPECS).  triplet4 is a four-protocol family by design;
# its historical name is retained as the stable target/metric identity.
CANONICAL_TRIPLET_TARGETS = [
    "triplet1_cetus_navi_deepbook",
    "triplet2_scallop_suilend_xoracle",
    "triplet3_kriya_flowx_bluefin",
    "triplet4_haedal_volo_nemo_typus",
]

MOVY_ORCHESTRATOR_STATUS_FILENAME = "movy_sync_orchestrator_status.json"


def get_ram_used_bytes():
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            lines = f.readlines()
        mem_total = 0
        mem_avail = 0
        for line in lines:
            if line.startswith("MemTotal:"):
                mem_total = int(line.split()[1]) * 1024
            elif line.startswith("MemAvailable:"):
                mem_avail = int(line.split()[1]) * 1024
        return max(0, mem_total - mem_avail)
    except Exception:
        return 0


def open_sqlite_ro(db_path):
    """Open SQLite strictly Read-Only via URI mode=ro (no WAL/SHM writes)."""
    uri = f"{Path(db_path).resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5.0)
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


def check_socket(host, port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.5)
    try:
        s.connect((host, port))
        s.close()
        return 1
    except Exception:
        try:
            s.close()
        except Exception:
            pass
        return 0


_TTL_CACHE = {}
_TTL_TS = {}


def cached_call(key, ttl, fn, default):
    now = time.time()
    if key in _TTL_CACHE and (now - _TTL_TS.get(key, 0)) < ttl:
        return _TTL_CACHE[key]
    try:
        val = fn()
    except Exception:
        val = default
    _TTL_CACHE[key] = val
    _TTL_TS[key] = now
    return val


def get_dir_size(path):
    total = 0
    if os.path.exists(path):
        for root, _, files in os.walk(path):
            for fname in files:
                fp = os.path.join(root, fname)
                try:
                    total += os.path.getsize(fp)
                except Exception:
                    pass
    return total


def get_dir_size_cached(path, ttl=60.0):
    return cached_call(f"dirsize:{path}", ttl, lambda: get_dir_size(path), 0)


def probe_cli_ok(cmd, ttl=60.0):
    key = "cli:" + " ".join(cmd)

    def _run():
        bin_name = os.path.basename(cmd[0])
        bin_path = _resolve_bin(
            bin_name,
            [cmd[0], f"/usr/local/bin/{bin_name}", f"/mnt/disks/shadow-data/bin/{bin_name}"],
        )
        if not bin_path:
            return 0
        res = subprocess.run([bin_path, *cmd[1:]], capture_output=True, text=True, timeout=3)
        return 1 if res.returncode == 0 else 0

    return cached_call(key, ttl, _run, 0)


def probe_cvlm_available(ttl=60.0):
    """Return 1 only if a real Certora CVLM prover backend + key is active (not honest-unavailable wrapper)."""

    def _run():
        real_prover = _resolve_bin("certoraSuiProver") or _resolve_bin("certoraRun")
        if real_prover and os.access(real_prover, os.X_OK) and os.environ.get("CERTORAKEY", "").strip():
            return 1
        wrapper = _resolve_bin("cvlm", ["/usr/local/bin/cvlm", "/mnt/disks/shadow-data/bin/cvlm"])
        if not wrapper or not os.access(wrapper, os.X_OK):
            return 0
        res = subprocess.run([wrapper, "--version"], capture_output=True, text=True, timeout=3)
        combined = f"{res.stdout}\n{res.stderr}"
        if res.returncode != 0 or "MISSING" in combined or "CERTORAKEY=UNSET" in combined or "BLOCKED" in combined:
            return 0
        return 1

    return cached_call("cli:cvlm_real", ttl, _run, 0)


def _read_sophia_graph_mirror_counts():
    if not os.path.exists(SOPHIA_DB):
        return None
    sconn = None
    try:
        sconn = open_sqlite_ro(SOPHIA_DB)
        row = sconn.execute(
            "SELECT (SELECT count(*) FROM graph_nodes), (SELECT count(*) FROM graph_edges)"
        ).fetchone()
        if row:
            gn, ge = int(row[0] or 0), int(row[1] or 0)
            return gn, ge, gn
    except Exception:
        pass
    finally:
        if sconn is not None:
            try:
                sconn.close()
            except Exception:
                pass
    return None


def probe_neo4j_metrics():
    if check_socket("127.0.0.1", 7687) != 1:
        if IS_VM and check_socket("127.0.0.1", 2480) == 1:
            mirror = _read_sophia_graph_mirror_counts()
            if mirror is not None:
                return mirror
        return None, None, None
    try:
        from neo4j import GraphDatabase
    except Exception:
        return None, None, None
    # F-28 / Track 05: credentials only from environment (systemd EnvironmentFile); no hardcoded fallback.
    pw = os.environ.get("NEO4J_PASSWORD", "")
    user = os.environ.get("NEO4J_USER", "neo4j")
    driver = None
    try:
        neo4j_uri = "bolt://127.0.0.1:7687"
        driver = GraphDatabase.driver(
            neo4j_uri, auth=neo4j_driver_auth(neo4j_uri, (user, pw))
        )
        try:
            server_info = driver.get_server_info()
            agent = str(getattr(server_info, "agent", "") or "")
            if "ArcadeDB" in agent:
                mirror = _read_sophia_graph_mirror_counts()
                return mirror if mirror is not None else (0, 0, 0)
        except Exception:
            pass
        with driver.session() as session:
            nodes_rec = session.run("MATCH (n) RETURN count(n) AS cnt").single()
            rels_rec = session.run("MATCH ()-[r]->() RETURN count(r) AS cnt").single()
            dual_rec = session.run("MATCH (n:DualGraphNode) RETURN count(n) AS cnt").single()
            nodes = int(nodes_rec["cnt"]) if nodes_rec else None
            rels = int(rels_rec["cnt"]) if rels_rec else None
            dual_nodes = int(dual_rec["cnt"]) if dual_rec else None
            return nodes, rels, dual_nodes
    except Exception:
        if IS_VM and check_socket("127.0.0.1", 2480) == 1:
            mirror = _read_sophia_graph_mirror_counts()
            if mirror is not None:
                return mirror
        return None, None, None
    finally:
        if driver is not None:
            try:
                driver.close()
            except Exception:
                pass


def probe_neo4j_counts():
    nodes, rels, _ = probe_neo4j_metrics()
    return nodes, rels


def probe_lbug_metrics(ipc_dir=None):
    """Lock-free LadybugDB (lbug_*) metrics from static artifacts only (PKG-148 Track 05).

    Priority: ``lbug_store_summary.json`` (single-writer sync artifact published by
    edge_memory/sync_unified_multi_graph.py), then the live ``kuzu_l2_summary.json``
    dual-graph table counts, then lock-free Arrow row counts (``lbug_l2_w1_w10.arrow``,
    ``lbug_cpg_projection.arrow``, ``dual_graph_projection_stream.arrow``). Missing
    sources stay NaN (missing != measured_zero); nothing is fabricated.
    """
    eff_ipc = IPC_DIR if ipc_dir is None else str(ipc_dir)
    cand_dirs = [eff_ipc]
    for extra_dir in (
        str(LOCAL_MEMORY_DIR),
        os.path.join(VM_SHADOW_DIR, "data", "memory"),
        os.path.join(os.environ.get("SHADOW_DATA_ROOT", ""), "data", "memory"),
        "/srv/shadow/prod/data/memory",
    ):
        if extra_dir and extra_dir not in cand_dirs:
            cand_dirs.append(extra_dir)

    def _first_file(name):
        for base_dir in cand_dirs:
            candidate = os.path.join(base_dir, name)
            if os.path.isfile(candidate):
                return candidate
        return None

    metrics = {
        "nodes": math.nan,
        "edges": math.nan,
        "cpg_ast_facts": math.nan,
        "dual_graph_edges": math.nan,
        "dual_graph_nodes": math.nan,
        "stale_count": math.nan,
        "l2_arrow_rows": math.nan,
        "cpg_projection_rows": math.nan,
        "dual_graph_stream_rows": math.nan,
        "sources": [],
    }

    summary_path = _first_file("lbug_store_summary.json")
    if summary_path is not None:
        metrics["sources"].append("lbug_store_summary.json")
        try:
            with open(summary_path, "r", encoding="utf-8") as summary_fh:
                summary = json.load(summary_fh)
            counts = summary.get("counts") if isinstance(summary, dict) else None
            if isinstance(counts, dict):
                for metric_key, count_key in (
                    ("nodes", "ladybug_nodes_total"),
                    ("edges", "ladybug_edges_total"),
                    ("cpg_ast_facts", "ladybug_cpg_ast_facts"),
                    ("dual_graph_edges", "ladybug_dual_graph_edges"),
                    ("dual_graph_nodes", "ladybug_dual_graph_nodes"),
                    ("stale_count", "stale_count"),
                ):
                    raw_value = counts.get(count_key)
                    if raw_value is not None:
                        metrics[metric_key] = float(raw_value)
        except (OSError, ValueError, TypeError):
            pass

    # Live fallback: the L2 summary published by the running pipeline carries the
    # real DualGraphNode/DualGraphEdge table counts (post-Kuzu these are the
    # LadybugDB-fed dual-graph numbers; lock-free JSON read, no DB is opened).
    l2_summary_path = _first_file("kuzu_l2_summary.json")
    if l2_summary_path is not None:
        metrics["sources"].append("kuzu_l2_summary.json")
        try:
            with open(l2_summary_path, "r", encoding="utf-8") as l2_fh:
                l2_summary = json.load(l2_fh)
            by_table = ((l2_summary or {}).get("counts") or {}).get("by_table", {})
            if math.isnan(metrics["dual_graph_nodes"]) and by_table.get("DualGraphNode") is not None:
                metrics["dual_graph_nodes"] = float(by_table["DualGraphNode"])
            if math.isnan(metrics["dual_graph_edges"]) and by_table.get("DualGraphEdge") is not None:
                metrics["dual_graph_edges"] = float(by_table["DualGraphEdge"])
        except (OSError, ValueError, TypeError):
            pass

    def _arrow_rows(path):
        try:
            import pyarrow as pa

            with open(path, "rb") as arrow_fh:
                magic = arrow_fh.read(4)
            with pa.memory_map(path, "r") as arrow_src:
                if magic == b"ARROW1":
                    table = pa.ipc.open_file(arrow_src).read_all()
                else:
                    table = pa.ipc.open_stream(arrow_src).read_all()
                return table
        except Exception:
            return None

    dual_stream_path = _first_file("dual_graph_projection_stream.arrow")
    if dual_stream_path is not None:
        metrics["sources"].append("dual_graph_projection_stream.arrow")
        dual_table = _arrow_rows(dual_stream_path)
        if dual_table is not None:
            metrics["dual_graph_stream_rows"] = float(dual_table.num_rows)
            try:
                if "kind" in dual_table.schema.names:
                    kind_counts = {}
                    for kind_value in dual_table.column("kind").to_pylist():
                        kind_counts[kind_value] = kind_counts.get(kind_value, 0) + 1
                    if math.isnan(metrics["dual_graph_edges"]):
                        metrics["dual_graph_edges"] = float(kind_counts.get("edge", 0))
                    if math.isnan(metrics["dual_graph_nodes"]):
                        metrics["dual_graph_nodes"] = float(kind_counts.get("node", 0))
            except Exception:
                pass

    l2_arrow_path = _first_file("lbug_l2_w1_w10.arrow")
    if l2_arrow_path is not None:
        metrics["sources"].append("lbug_l2_w1_w10.arrow")
        l2_table = _arrow_rows(l2_arrow_path)
        if l2_table is not None:
            metrics["l2_arrow_rows"] = float(l2_table.num_rows)

    cpg_projection_path = _first_file("lbug_cpg_projection.arrow")
    if cpg_projection_path is not None:
        metrics["sources"].append("lbug_cpg_projection.arrow")
        cpg_table = _arrow_rows(cpg_projection_path)
        if cpg_table is not None:
            metrics["cpg_projection_rows"] = float(cpg_table.num_rows)
            if math.isnan(metrics["cpg_ast_facts"]):
                metrics["cpg_ast_facts"] = float(cpg_table.num_rows)

    if math.isnan(metrics["stale_count"]):
        gai_path = _first_file("graphnosis.gai")
        if gai_path is not None:
            metrics["sources"].append("graphnosis.gai")
            try:
                with open(gai_path, "r", encoding="utf-8") as gai_fh:
                    gai_data = json.load(gai_fh)
                assertions = gai_data.get("assertions") if isinstance(gai_data, dict) else None
                if isinstance(assertions, (dict, list)):
                    entries = assertions.values() if isinstance(assertions, dict) else assertions
                    metrics["stale_count"] = float(sum(
                        1 for entry in entries
                        if isinstance(entry, dict) and str(entry.get("status", "")).upper() == "STALE"
                    ))
            except (OSError, ValueError, TypeError):
                pass

    return metrics


def probe_falkordb_status(expected_version="6.2.1"):
    """Honest FalkorDB provisioning status (mirror of the sync-side hook; no fake OK).

    NOT_PROVISIONED when neither the server binary nor a reachable endpoint exists.
    Versions are only reported when actually observed via the optional python client.
    """
    raw_uri = str(os.environ.get("SHADOW_FALKORDB_URI", "")).strip()
    host, port = "127.0.0.1", 6379
    if raw_uri:
        cleaned = raw_uri.split("://", 1)[-1].split("/", 1)[0]
        if ":" in cleaned:
            host_part, _, port_part = cleaned.partition(":")
            try:
                host, port = host_part or host, int(port_part)
            except ValueError:
                pass
        elif cleaned:
            host = cleaned
    binary = shutil.which("falkordb-server")
    endpoint_reachable = check_socket(str(host), int(port)) == 1
    status = None
    version = None
    version_source = None
    if binary is None and not endpoint_reachable:
        status = "NOT_PROVISIONED"
    else:
        try:
            from falkordb import FalkorDB  # type: ignore
            client = FalkorDB(host=host, port=int(port))
            conn = getattr(client, "connection", None)
            if conn is None and hasattr(client, "connect"):
                conn = client.connect()
            info = conn.info("server") if hasattr(conn, "info") else None
            if isinstance(info, dict):
                version = str(info.get("redis_version") or info.get("falkordb_version") or "").strip() or None
                version_source = "python_client_server_info"
        except Exception as exc:
            version_source = f"client_unavailable:{type(exc).__name__}"
        if version is None:
            status = "INSTALLED_NOT_RUNNING" if not endpoint_reachable else "REACHABLE_VERSION_UNVERIFIED"
        elif str(version).strip() != str(expected_version).strip():
            status = "VERSION_MISMATCH"
        else:
            status = "PROVISIONED_VERSION_OK"
    return {
        "status": status,
        "expected_version": str(expected_version),
        "server_binary": binary,
        "endpoint": f"{host}:{port}",
        "endpoint_reachable": endpoint_reachable,
        "version": version,
        "version_source": version_source,
    }


def count_movy_oracle_modules():
    if not os.path.isdir(MOVY_ORACLES_SUI_DIR):
        return 0
    cnt = 0
    for fn in os.listdir(MOVY_ORACLES_SUI_DIR):
        if fn.endswith(".rs") and fn not in ("mod.rs", "common.rs"):
            cnt += 1
    return cnt


def count_sui_prover_verified_specs():
    cnt = 0
    if os.path.exists(EXECUTION_EVENTS_JSONL):
        try:
            with open(EXECUTION_EVENTS_JSONL, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        ev = _json_loads(line)
                    except Exception:
                        continue
                    if ev.get("arm") == "Sui_Move_Prover" and ev.get("formal_verdict") in ("Verified", "CounterexampleFound"):
                        cnt += 1
        except Exception:
            pass
    # Also count formal spec definitions across target *_specs Move packages
    for spec_glob in (
        "/mnt/disks/shadow-data/move_targets/*_specs/sources/*.move",
        os.path.join(VM_SHADOW_DIR, "rust_controller", "sui-prover*"),
        str(REPO_ROOT / "move_targets" / "*_specs" / "sources" / "*.move"),
    ):
        for path in glob.glob(spec_glob):
            if os.path.isfile(path):
                try:
                    with open(path, "r", encoding="utf-8", errors="ignore") as sf:
                        for line in sf:
                            if "#[spec" in line or "spec(prove)" in line:
                                cnt += 1
                except Exception:
                    pass
    return cnt


def count_cvlm_asserts():
    cnt = 0
    for base in (
        "/mnt/disks/shadow-data/move_targets",
        "/mnt/disks/shadow-data/movy_targets",
        str(REPO_ROOT / "move_targets"),
    ):
        if not os.path.isdir(base):
            continue
        for root, _, files in os.walk(base):
            for fname in files:
                if not (fname.endswith(".move") or fname.endswith(".spec") or fname.endswith(".cvl")):
                    continue
                fp = os.path.join(root, fname)
                try:
                    with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                        for line in f:
                            if "assert" in line or "cvlm" in line:
                                cnt += 1
                except Exception:
                    pass
    return cnt


def count_revela_target_files():
    cnt = 0
    for base in (
        "/mnt/disks/shadow-data/upstream_frameworks/sui-revela",
        "/mnt/disks/shadow-data/move_targets",
        str(REPO_ROOT / "external_frameworks" / "sui-revela"),
        str(REPO_ROOT / "move_targets"),
    ):
        if not os.path.isdir(base):
            continue
        for root, _, files in os.walk(base):
            for fname in files:
                if fname.endswith(".move"):
                    cnt += 1
    return cnt


def count_skry_files():
    cnt = 0
    for base in (
        "/mnt/disks/shadow-data/upstream_frameworks/skry",
        str(REPO_ROOT / "external_frameworks" / "skry"),
    ):
        if not os.path.isdir(base):
            continue
        for _, _, files in os.walk(base):
            cnt += len(files)
    return cnt


def _target_output_dir(target: str, runs_dir: str, output_dirs=None) -> str:
    """Resolve the worker's actual output directory without trusting a stale root.

    A live process snapshot is authoritative for path selection.  Matching uses
    the final exact path components ``<target>/output_latest``; no substring
    matching or log-derived liveness is used.
    """
    if isinstance(output_dirs, dict):
        candidate = output_dirs.get(target)
        if candidate:
            return os.path.normpath(str(candidate))
    return os.path.normpath(os.path.join(runs_dir, target, "output_latest"))


def _collect_movy_target_stats(targets, runs_dir=None, output_dirs=None):
    stats = {}
    now = time.time()
    effective_runs_dir = MOVY_DIR if runs_dir is None else str(runs_dir)
    for target in targets:
        output_dir = _target_output_dir(target, effective_runs_dir, output_dirs)
        target_dir = os.path.dirname(output_dir)
        target_root = os.path.dirname(target_dir)
        target_name = os.path.basename(target_dir)
        if target_name != target:
            target_root = effective_runs_dir
        target_runs_dir = target_root

        exec_count = 0
        has_eval_exec_total = False
        has_executions = False
        instructions_sum = 0
        coverage_hits = 0
        code_fb_edges_hit = 0
        has_code_fb_edges = False
        abort_seeds = 0
        obj_count = 0
        queue_count = 0
        lcov_lines = 0
        eval_fresh = False

        c_dir = os.path.join(output_dir, "crashes")
        q_dir = os.path.join(output_dir, "queue")
        lcov_file = os.path.join(target_dir, "lcov.info")
        if os.path.exists(c_dir):
            obj_count = len([f for f in glob.glob(os.path.join(c_dir, "*")) if not os.path.basename(f).startswith(".")])
        if os.path.exists(q_dir):
            queue_count = len([f for f in glob.glob(os.path.join(q_dir, "*")) if not os.path.basename(f).startswith(".")])
        if os.path.exists(lcov_file):
            try:
                with open(lcov_file, "r", encoding="utf-8", errors="ignore") as lf:
                    lcov_lines = sum(1 for line in lf if line.startswith("DA:"))
            except Exception:
                pass

        # Read eval.json cleanly: NEVER conflate abort_seeds into executions_total
        eval_f = os.path.join(output_dir, "eval.json")
        if not os.path.exists(eval_f):
            eval_f = os.path.join(target_dir, "eval.json")
        if os.path.exists(eval_f):
            try:
                mtime = os.path.getmtime(eval_f)
                if (now - mtime) < 300.0:
                    eval_fresh = True
                with open(eval_f, "r", encoding="utf-8") as ef:
                    edata = json.load(ef)
                if "executions_total" in edata and edata["executions_total"] is not None:
                    exec_count = int(edata["executions_total"])
                    has_eval_exec_total = True
                    has_executions = True
                instructions_sum = int(edata.get("instructions_sum", 0) or 0)
                coverage_hits = int(edata.get("coverage_hits", 0) or 0)
                if "code_fb_edges_hit" in edata and edata["code_fb_edges_hit"] is not None:
                    code_fb_edges_hit = int(edata["code_fb_edges_hit"])
                    has_code_fb_edges = True
                abort_seeds = int(edata.get("abort_seeds", 0) or 0)
                eval_crashes = int(edata.get("crashes_count", 0) or 0)
                if eval_crashes > obj_count:
                    obj_count = eval_crashes
            except Exception:
                pass

        # Fallback/supplement from eval.jsonl (last valid JSONL row) for code_fb_edges_hit and missing eval.json fields
        eval_jl = os.path.join(output_dir, "eval.jsonl")
        if not os.path.exists(eval_jl):
            eval_jl = os.path.join(target_dir, "eval.jsonl")
        if (not has_code_fb_edges or not has_eval_exec_total) and os.path.exists(eval_jl):
            try:
                mtime = os.path.getmtime(eval_jl)
                if (now - mtime) < 300.0:
                    eval_fresh = True
                with open(eval_jl, "rb") as jf:
                    jf.seek(max(0, os.path.getsize(eval_jl) - 65536))
                    jl_lines = jf.read().decode("utf-8", errors="ignore").splitlines()
                for line in reversed(jl_lines):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        jdata = _json_loads(line)
                    except Exception:
                        continue
                    if not isinstance(jdata, dict):
                        continue
                    if not has_code_fb_edges and jdata.get("code_fb_edges_hit") is not None:
                        code_fb_edges_hit = int(jdata["code_fb_edges_hit"])
                        has_code_fb_edges = True
                    if not has_eval_exec_total:
                        if jdata.get("executions_total") is not None:
                            exec_count = int(jdata["executions_total"])
                            has_eval_exec_total = True
                            has_executions = True
                        if instructions_sum == 0:
                            instructions_sum = int(jdata.get("instructions_sum", 0) or 0)
                        if coverage_hits == 0:
                            coverage_hits = int(jdata.get("coverage_hits", 0) or 0)
                        if abort_seeds == 0:
                            abort_seeds = int(jdata.get("abort_seeds", 0) or 0)
                        eval_crashes = int(jdata.get("crashes_count", 0) or 0)
                        if eval_crashes > obj_count:
                            obj_count = eval_crashes
                    break
            except Exception:
                pass

        # Only if eval.json/eval.jsonl does not yet carry executions_total, check live worker log in movy_runs/{target}.log
        live_log = os.path.join(target_runs_dir, f"{target}.log")
        if not has_eval_exec_total and os.path.exists(live_log) and os.path.getsize(live_log) > 0:
            try:
                with open(live_log, "rb") as f:
                    f.seek(max(0, os.path.getsize(live_log) - 524288))
                    lines = f.read().decode("utf-8", errors="ignore").splitlines()
                for line in reversed(lines):
                    m = re.search(r"executions:\s*(\d+)", line)
                    if m:
                        exec_count = max(exec_count, int(m.group(1)))
                        has_executions = True
                    m2 = re.search(r"objectives:\s*(\d+)", line)
                    if m2:
                        obj_count = max(obj_count, int(m2.group(1)))
                    if has_executions:
                        break
            except Exception:
                pass

        stats[target] = {
            "executions": exec_count,
            "executions_present": has_executions,
            "instructions_sum": instructions_sum,
            "coverage_hits": coverage_hits,
            "code_fb_edges_hit": code_fb_edges_hit,
            "abort_seeds": abort_seeds,
            "objectives": obj_count,
            "queue": queue_count,
            "lcov_lines": lcov_lines,
            "eval_fresh": eval_fresh,
        }
    return stats


def _missing_movy_target_stats():
    """Typed missing values for inventory entries without any target evidence."""
    return {
        "executions": 0,
        "executions_present": False,
        "instructions_sum": 0,
        "coverage_hits": 0,
        "code_fb_edges_hit": 0,
        "abort_seeds": 0,
        "objectives": 0,
        "queue": 0,
        "lcov_lines": 0,
        "eval_fresh": False,
    }


def resolve_movy_target_inventory(runs_dir=None, status_path=None, snapshot=None):
    """Return the deterministic union of configured, orchestrated and live targets.

    The legacy twelve names remain a compatibility floor, while the canonical
    protocol/triplet registry prevents stale-only coverage.  The orchestrator's
    fuzz plan and exact native-worker output directories add the actual fleet.
    Orchestrator ``RUNNING`` labels are deliberately not a liveness input.
    """
    effective_runs_dir = MOVY_DIR if runs_dir is None else str(runs_dir)
    targets = set(MOVY_TARGETS)
    targets.update(CANONICAL_PROTOCOLS_17)
    targets.update(CANONICAL_TRIPLET_TARGETS)

    def add_target(value):
        name = str(value or "").strip()
        if re.fullmatch(r"[a-z0-9][a-z0-9_]{0,127}", name):
            targets.add(name)

    configured_status = os.environ.get("SHADOW_MOVY_ORCHESTRATOR_STATUS", "").strip()
    effective_status = (
        status_path
        or configured_status
        or os.path.join(effective_runs_dir, MOVY_ORCHESTRATOR_STATUS_FILENAME)
    )
    try:
        with open(effective_status, "r", encoding="utf-8") as status_fh:
            status = json.load(status_fh)
    except (OSError, ValueError, TypeError):
        status = {}
    if not isinstance(status, dict):
        status = {}

    processes = status.get("processes")
    if not isinstance(processes, dict):
        processes = {}
    vm1_fleet = processes.get("_vm1_fleet")
    if not isinstance(vm1_fleet, dict):
        vm1_fleet = {}
    rotation_meta = vm1_fleet.get("rotation_meta")
    if not isinstance(rotation_meta, dict):
        rotation_meta = {}
    for values in (
        vm1_fleet.get("fuzz_active_targets"),
        rotation_meta.get("active_targets"),
    ):
        if isinstance(values, (list, tuple)):
            for value in values:
                add_target(value)

    # VM2/legacy status shape: accept only explicit worker-plan entries, never
    # arbitrary process names such as the solver racer or analysis one-shots.
    movy_fleet = processes.get("_movy_fleet")
    if not isinstance(movy_fleet, dict):
        movy_fleet = {}
    worker_plan = movy_fleet.get("movy_worker_plan")
    if isinstance(worker_plan, (list, tuple)):
        for item in worker_plan:
            if isinstance(item, dict):
                add_target(item.get("target") or item.get("name"))
            else:
                add_target(item)

    # A native worker contributes its target only through an exact
    # <target>/output_latest path.  Its process name alone proves nothing.
    if isinstance(snapshot, dict):
        for output_dir in snapshot.values():
            if not output_dir:
                continue
            normalized = os.path.normpath(str(output_dir))
            if os.path.basename(normalized) != "output_latest":
                continue
            add_target(os.path.basename(os.path.dirname(normalized)))

    return sorted(targets)


def get_movy_stats(live_output_dirs=None, targets=None):
    effective_targets = (
        resolve_movy_target_inventory(runs_dir=MOVY_DIR)
        if targets is None
        else list(targets)
    )
    return _collect_movy_target_stats(effective_targets, MOVY_DIR, live_output_dirs)


def _prom_escape_label(val):
    return str(val).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _safe_finite_float(val, default=0.0):
    try:
        num = float(val)
        return num if math.isfinite(num) else default
    except (TypeError, ValueError):
        return default


def get_arm_execution_metrics(jsonl_paths=None):
    """Count deduplicated execution attempts, technical errors, and timeouts per arm.

    The controller mirrors execution events to multiple JSONL paths.  Event identity
    (arm/job/timestamp, with a canonical-JSON fallback) prevents double counting.
    Timeouts are reported separately from other technical errors; neither category
    is inferred from discounted UCB1 pulls.
    """
    candidates = EXECUTION_EVENTS_JSONL_PATHS if jsonl_paths is None else jsonl_paths
    events = {}
    for jpath in candidates:
        if not jpath or not os.path.isfile(jpath):
            continue
        try:
            with open(jpath, "r", encoding="utf-8", errors="ignore") as event_fh:
                for line in event_fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        event = _json_loads(line)
                    except Exception:
                        continue
                    if not isinstance(event, dict):
                        continue
                    arm = str(event.get("arm") or event.get("arm_name") or "").strip()
                    if not arm:
                        continue
                    job_id = str(event.get("job_id") or event.get("run_id") or "").strip()
                    timestamp = str(event.get("timestamp") or event.get("timestamp_utc") or "")
                    if job_id:
                        identity = (arm, job_id, timestamp)
                    else:
                        identity = (arm, json.dumps(event, sort_keys=True, separators=(",", ":")))
                    events[identity] = event
        except (OSError, ValueError, TypeError):
            continue

    arms = {}
    for event in events.values():
        arm = str(event.get("arm") or event.get("arm_name") or "").strip()
        metrics = arms.setdefault(arm, {"runs": 0, "errors": 0, "timeouts": 0})
        metrics["runs"] += 1
        status = str(event.get("execution_status") or "").strip().lower()
        verdict = str(event.get("formal_verdict") or "").strip().lower()
        raw_code = event.get("exit_code")
        if raw_code is None:
            raw_code = event.get("process_exit_code")
        try:
            exit_code = int(raw_code)
        except (TypeError, ValueError, OverflowError):
            exit_code = -1

        is_timeout = status == "timeout" or exit_code == 124
        if is_timeout:
            metrics["timeouts"] += 1
            continue

        counterexample_exit = exit_code == 1 and verdict == "counterexamplefound"
        structural_hint_exit = exit_code == 1 and verdict == "structuralhintonly"
        movy_finding_exit = (
            exit_code == 1
            and arm.lower().startswith("movy")
            and bool(event.get("witness_present") or event.get("is_e2_technical_witness"))
        )
        failed_status = status in {
            "failed", "error", "toolunavailable", "unsupported",
            "targetunavailable", "roleblocked", "crashpanic", "crashed",
        }
        if (
            failed_status
            or verdict == "toolerror"
            or (
                exit_code != 0
                and not counterexample_exit
                and not structural_hint_exit
                and not movy_finding_exit
            )
        ):
            metrics["errors"] += 1
    return arms


def get_ucb1_arm_metrics(jsonl_paths=None, db_path=None):
    """Collect per-arm UCB1 pulls, reward EMA, and penalties from JSONL with SQLite fallback."""
    arms = {}
    arm_ts = {}
    candidates = UCB1_TELEMETRY_JSONL_PATHS if jsonl_paths is None else jsonl_paths
    for jpath in candidates:
        if not jpath or not os.path.exists(jpath):
            continue
        try:
            with open(jpath, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        row = _json_loads(line)
                    except Exception:
                        continue
                    if not isinstance(row, dict):
                        continue
                    arm = str(row.get("arm_name") or row.get("arm") or "").strip()
                    if not arm:
                        continue
                    ts = str(row.get("timestamp_utc") or "")
                    prev_ts = arm_ts.get(arm, "")
                    if arm in arms and ts and prev_ts and ts < prev_ts:
                        continue
                    pulls_raw = row.get("discounted_pulls")
                    if pulls_raw is None:
                        pulls_raw = row.get("pulls")
                    ema_raw = row.get("empirical_mean")
                    if ema_raw is None:
                        ema_raw = row.get("reward_ema")
                    if ema_raw is None:
                        ema_raw = row.get("measured_reward")
                    pen_raw = row.get("cognee_penalty")
                    if pen_raw is None:
                        pen_raw = row.get("penalty")
                    arms[arm] = {
                        "pulls": _safe_finite_float(pulls_raw, 0.0),
                        "reward_ema": _safe_finite_float(ema_raw, 0.0),
                        "penalty": None if pen_raw is None else _safe_finite_float(pen_raw, 0.0),
                    }
                    if ts:
                        arm_ts[arm] = ts
        except Exception:
            continue

    sqlite_path = SOPHIA_DB if db_path is None else db_path
    if sqlite_path and os.path.exists(sqlite_path):
        conn = None
        try:
            conn = open_sqlite_ro(sqlite_path)
            cur = conn.cursor()
            tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "strategy_bandit_state" in tables:
                rows = cur.execute("SELECT state_id, state_json FROM strategy_bandit_state").fetchall()
                # Prefer rust_ucb1_bandit over default if both are present.
                rows.sort(key=lambda r: 1 if r[0] == "rust_ucb1_bandit" else 0)
                for _state_id, state_json in rows:
                    try:
                        sdata = json.loads(state_json)
                    except Exception:
                        continue
                    if not isinstance(sdata, dict):
                        continue
                    provenance = sdata.get("arm_provenance") if isinstance(sdata.get("arm_provenance"), dict) else {}
                    state_arms = sdata.get("arms") if isinstance(sdata.get("arms"), dict) else {}
                    for arm, info in state_arms.items():
                        if not isinstance(info, dict):
                            continue
                        arm_name = str(arm).strip()
                        if not arm_name or arm_name in arms:
                            continue
                        disc_pulls = _safe_finite_float(info.get("discounted_pulls"), 0.0)
                        raw_pulls = _safe_finite_float(info.get("pulls"), 0.0)
                        pulls = disc_pulls if disc_pulls > 0.0 else raw_pulls
                        if info.get("empirical_mean") is not None:
                            reward_ema = _safe_finite_float(info.get("empirical_mean"), 0.0)
                        elif isinstance(provenance.get(arm_name), dict) and provenance[arm_name].get("empirical_mean_reward") is not None:
                            reward_ema = _safe_finite_float(provenance[arm_name].get("empirical_mean_reward"), 0.0)
                        elif disc_pulls > 0.0 and info.get("discounted_reward") is not None:
                            reward_ema = _safe_finite_float(info.get("discounted_reward"), 0.0) / disc_pulls
                        elif raw_pulls > 0.0 and info.get("reward_sum") is not None:
                            reward_ema = _safe_finite_float(info.get("reward_sum"), 0.0) / raw_pulls
                        else:
                            reward_ema = 0.0
                        pen_val = info.get("cognee_penalty_offset")
                        arms[arm_name] = {
                            "pulls": pulls,
                            "reward_ema": _safe_finite_float(reward_ema, 0.0),
                            "penalty": None if pen_val is None else _safe_finite_float(pen_val, 0.0),
                        }
            if "cognee_fp_penalties" in tables:
                for strategy_arm, cum_pen, ucb1_pen in cur.execute(
                    "SELECT strategy_arm, cumulative_penalty, ucb1_penalty FROM cognee_fp_penalties"
                ).fetchall():
                    arm_name = str(strategy_arm or "").strip()
                    if not arm_name:
                        continue
                    pen = _safe_finite_float(cum_pen, 0.0) if cum_pen is not None else _safe_finite_float(ucb1_pen, 0.0)
                    if math.isclose(pen, 0.0, abs_tol=1e-12) and ucb1_pen is not None:
                        pen = _safe_finite_float(ucb1_pen, 0.0)
                    if arm_name in arms:
                        cur_pen = arms[arm_name].get("penalty")
                        if cur_pen is None or math.isclose(float(cur_pen), 0.0, abs_tol=1e-12):
                            arms[arm_name]["penalty"] = pen
                    else:
                        arms[arm_name] = {"pulls": 0.0, "reward_ema": 0.0, "penalty": pen}
        except Exception:
            pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    for metrics in arms.values():
        if metrics.get("penalty") is None:
            metrics["penalty"] = 0.0
    return arms


def _infer_gate_from_reason(reason: str) -> str:
    upper = str(reason or "").upper()
    if "GATE_A" in upper or "QUARANTINE" in upper or "PREFIX_SPOOF" in upper or "ADMIN" in upper:
        return "gate_a"
    if "GATE_B" in upper or "POSTERIOR" in upper or "SAME_SOLVER_ECHO" in upper or "BAYES" in upper:
        return "gate_b"
    if "GATE_C" in upper or "NET_EXTRACTION" in upper or "SUB_THRESHOLD" in upper or "UNREACHABLE" in upper:
        return "gate_c"
    if "GATE_D" in upper or "CIRCUIT_BREAKER" in upper or "DUPLICATE" in upper:
        return "gate_d"
    if "RULE_8" in upper or "BALANCE_JOIN" in upper or "BALANCE::JOIN" in upper:
        return "rule_8"
    if "RULE_9" in upper or "MARKDOWN" in upper:
        return "rule_9"
    return "anti_fp"


def get_gate_rejection_metrics(summary_paths=None, status_paths=None):
    """Read gate rejection counts by (gate, reason) from controller/orchestrator status files."""
    counts = {}
    s_paths = LIVE_FINDINGS_SUMMARY_PATHS if summary_paths is None else summary_paths
    for path in s_paths:
        if not path or not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                continue
            snapshot_counts = {}
            by_rule = data.get("rejected_by_rule")
            if isinstance(by_rule, dict):
                for raw_reason, cnt in by_rule.items():
                    reason = str(raw_reason).split(":", 1)[0].strip() or "UNKNOWN"
                    gate = _infer_gate_from_reason(reason)
                    snapshot_counts[(gate, reason)] = snapshot_counts.get((gate, reason), 0) + int(cnt or 0)
            gate_rejs = data.get("gate_rejections")
            if isinstance(gate_rejs, dict):
                for gate_k, inner in gate_rejs.items():
                    if isinstance(inner, dict):
                        for raw_reason, cnt in inner.items():
                            reason = str(raw_reason).split(":", 1)[0].strip() or "UNKNOWN"
                            snapshot_counts[(str(gate_k).strip().lower(), reason)] = snapshot_counts.get((str(gate_k).strip().lower(), reason), 0) + int(cnt or 0)
                    else:
                        reason = str(gate_k).split(":", 1)[0].strip() or "UNKNOWN"
                        snapshot_counts[(_infer_gate_from_reason(reason), reason)] = snapshot_counts.get((_infer_gate_from_reason(reason), reason), 0) + int(inner or 0)
            if not snapshot_counts and data.get("rejected_fps_total"):
                total_rej = int(data.get("rejected_fps_total") or 0)
                if total_rej > 0:
                    snapshot_counts[("anti_fp", "rejected_fps_total")] = total_rej
            counts.update(snapshot_counts)
            break
        except Exception:
            continue

    st_paths = [MOVY_L0_L9_STATUS_JSON] if status_paths is None else status_paths
    for path in st_paths:
        if not path or not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                sdata = json.load(f)
            if not isinstance(sdata, dict):
                continue
            gate_rejs = sdata.get("gate_rejections")
            if isinstance(gate_rejs, dict):
                for gate_k, inner in gate_rejs.items():
                    if isinstance(inner, dict):
                        for raw_reason, cnt in inner.items():
                            reason = str(raw_reason).split(":", 1)[0].strip() or "UNKNOWN"
                            key = (str(gate_k).strip().lower(), reason)
                            if key not in counts:
                                counts[key] = int(cnt or 0)
            if sdata.get("circuit_breaker_tripped") is True or str(sdata.get("gate_d_status", "")).lower() == "tripped":
                has_gate_d = any(g == "gate_d" for g, _ in counts)
                if not has_gate_d:
                    counts[("gate_d", "circuit_breaker_tripped")] = 1
        except Exception:
            continue
    return counts


def _is_valid_signed_vaa_hex(raw) -> bool:
    """Reject 8-byte dummy `504e415501000000`, all-zero stubs, and <128-hex placeholders (F-D)."""
    if not isinstance(raw, str):
        return False
    cleaned = raw.strip()
    if cleaned.lower().startswith("0x"):
        cleaned = cleaned[2:]
    if len(cleaned) < 128 or len(cleaned) % 2 != 0:
        return False
    if not all(c in "0123456789abcdefABCDEF" for c in cleaned):
        return False
    if cleaned.lower() == "504e415501000000" or all(c == "0" for c in cleaned):
        return False
    return True


def _is_pyth_telemetry_usable(pyth_obj) -> bool:
    """Strict F-D Pyth usability check matching rust_controller::storage_router::PythFeedTelemetry."""
    if not isinstance(pyth_obj, dict):
        return False
    status = str(pyth_obj.get("status") or "").strip()
    raw_feed_ids = pyth_obj.get("feed_ids")
    # The orchestrator writes a feed-name -> feed-id mapping; older receipts
    # also contain a list. Only non-empty string IDs count, never map keys.
    if isinstance(raw_feed_ids, dict):
        raw_feed_ids = raw_feed_ids.values()
    elif not isinstance(raw_feed_ids, list):
        raw_feed_ids = []
    feed_ids = [
        str(x).strip()
        for x in raw_feed_ids
        if isinstance(x, str) and str(x).strip()
    ]
    try:
        freshness_ms = int(pyth_obj.get("freshness_epoch_ms") or 0)
    except (TypeError, ValueError):
        freshness_ms = 0
    try:
        checkpoint = int(pyth_obj.get("checkpoint") or 0)
    except (TypeError, ValueError):
        checkpoint = 0
    hermes_ready_only = bool(pyth_obj.get("hermes_ready_only", False))
    vaa_verified = bool(pyth_obj.get("vaa_verified", False))

    if status == "HERMES_VERIFIED_VAA":
        has_signed_vaa = _is_valid_signed_vaa_hex(pyth_obj.get("vaa_hex") or pyth_obj.get("pyth_vaa_prefix") or "")
        obs_raw = pyth_obj.get("observed_price_usd", pyth_obj.get("price_usd"))
        try:
            has_obs_price = obs_raw is not None and math.isfinite(float(obs_raw)) and float(obs_raw) > 0.0
        except (TypeError, ValueError):
            has_obs_price = False
        return (
            vaa_verified
            and (not hermes_ready_only)
            and bool(feed_ids)
            and freshness_ms > 0
            and (has_signed_vaa or has_obs_price)
        )
    if status in ("ONCHAIN_CHECKPOINT_341905794", "ONCHAIN_PYTH_PRICE_INFO"):
        obs_raw = pyth_obj.get("observed_price_usd", pyth_obj.get("price_usd"))
        try:
            has_obs_price = obs_raw is not None and math.isfinite(float(obs_raw)) and float(obs_raw) > 0.0
        except (TypeError, ValueError):
            has_obs_price = False
        return (
            checkpoint >= 341_905_794
            and bool(feed_ids)
            and freshness_ms > 0
            and (not hermes_ready_only)
            and (status == "ONCHAIN_CHECKPOINT_341905794" or has_obs_price)
        )
    return False


def compute_grpc_hydration_digest_sha256(checkpoint: int, rpc_url: str, hydrated_objects) -> str:
    """Deterministic SHA-256 preimage matching Movy prepare.rs and Rust storage_router.rs (F-C)."""
    entries = []
    for item in hydrated_objects or []:
        if not isinstance(item, dict):
            continue
        obj_id = str(item.get("object_id") or "")
        try:
            version = int(item.get("version") or 0)
        except (TypeError, ValueError):
            version = 0
        digest = str(item.get("digest") or "")
        entries.append((obj_id, version, digest))
    entries.sort()

    h = hashlib.sha256()
    h.update(f"checkpoint={int(checkpoint)}\nrpc_url={rpc_url}\n".encode("utf-8"))
    for obj_id, version, digest in entries:
        h.update(f"{obj_id}|{version}|{digest}\n".encode("utf-8"))
    return h.hexdigest()


def _verify_grpc_hydration_receipt_file(receipt_path: str) -> str:
    """Return 'valid', 'drift', or 'missing' for a target's grpc_hydration_receipt.json (F-C)."""
    if not receipt_path or not os.path.exists(receipt_path):
        return "missing"
    try:
        with open(receipt_path, "r", encoding="utf-8") as rf:
            data = json.load(rf)
        if not isinstance(data, dict):
            return "drift"
        checkpoint = int(data.get("checkpoint") or 0)
        rpc_url = str(data.get("rpc_url") or "")
        hydrated_count = int(data.get("hydrated_count") or 0)
        requested_count = int(data.get("requested_count") or 0)
        hydrated_objects = data.get("hydrated_objects")
        if not isinstance(hydrated_objects, list):
            return "drift"
        if str(data.get("source_mode") or "") != "LOCAL_GRPC_HYDRATED":
            return "drift"
        claimed = str(data.get("hydration_digest_sha256") or "").strip().lower()
        if len(claimed) != 64 or not all(c in "0123456789abcdef" for c in claimed) or all(c == "0" for c in claimed):
            return "drift"
        # Movy's count covers primary objects; hydrated_objects also includes
        # linkage dependencies and may therefore be longer.
        if (
            hydrated_count <= 0
            or len(hydrated_objects) < hydrated_count
            or requested_count < hydrated_count
        ):
            return "drift"
        recomputed = compute_grpc_hydration_digest_sha256(checkpoint, rpc_url, hydrated_objects)
        return "valid" if claimed == recomputed else "drift"
    except Exception:
        return "drift"


def _complete_kuzu_l2_index(ipc_dir):
    """Only a coherent full SHM projection, never a summary/status claim, is complete."""
    try:
        with open(os.path.join(ipc_dir, "kuzu_l2_w1_w10_index.json"), "r", encoding="utf-8") as f:
            index = json.load(f)
        with open(os.path.join(ipc_dir, "kuzu_l2_summary.json"), "r", encoding="utf-8") as f:
            summary = json.load(f)
        if not isinstance(index, dict) or not isinstance(summary, dict):
            return 0
        digest = index.get("corpus_sha256")
        stats = index.get("stats")
        return int(
            isinstance(digest, str)
            and re.fullmatch(r"[0-9a-f]{64}", digest) is not None
            and summary.get("corpus_sha256") == digest
            and isinstance(stats, dict)
            and stats.get("index_complete") is True
            and stats.get("query_pages_truncated") == []
            and all(isinstance(index.get(key), kind) for key, kind in
                    (("by_target", dict), ("by_module", dict), ("entries", list)))
        )
    except (OSError, ValueError, TypeError):
        return 0


def get_consumer_pipeline_metrics(
    ipc_dir=None,
    movy_dir=None,
    targets=None,
    status_path=None,
    delta_log_paths=None,
):
    """Collect fail-closed Kuzu, CPG vector, Pyth F-D, Hydration F-C, PTB seed, and delta backlog metrics."""
    eff_ipc = IPC_DIR if ipc_dir is None else str(ipc_dir)
    eff_movy = MOVY_DIR if movy_dir is None else str(movy_dir)
    eff_targets = MOVY_TARGETS if targets is None else list(targets)
    eff_status = MOVY_L0_L9_STATUS_JSON if status_path is None else str(status_path)
    eff_delta_paths = SYNC_DELTA_LOG_PATHS if delta_log_paths is None else list(delta_log_paths)

    kuzu_fail_closed = 0
    kuzu_healthy = 0
    cpg_boosted = 0
    oracle_gen_max = 0
    pyth_usable = 0
    pyth_unusable = 0
    hydration_valid = 0
    hydration_drift = 0

    for target in eff_targets:
        ctrl_path = os.path.join(eff_ipc, f"movy_control_{target}.json")
        if os.path.exists(ctrl_path):
            try:
                with open(ctrl_path, "r", encoding="utf-8") as cf:
                    ctrl = json.load(cf)
                if isinstance(ctrl, dict):
                    outcome = str(ctrl.get("kuzu_read_outcome") or "").strip()
                    idx_complete = ctrl.get("kuzu_index_complete")
                    if outcome in ("IndexUnavailableFailClosed", "StructuralFallbackIncomplete", "LockedDegraded") or idx_complete is False:
                        kuzu_fail_closed += 1
                    elif idx_complete is True or outcome in ("FreshIndex", "CachedL2"):
                        kuzu_healthy += 1

                    try:
                        boost = float(ctrl.get("cpg_vector_boost_factor") or 0.0)
                    except (TypeError, ValueError):
                        boost = 0.0
                    if math.isfinite(boost) and boost > 1.0:
                        cpg_boosted += 1

                    try:
                        gen = int(ctrl.get("oracle_mutation_generation") or 0)
                    except (TypeError, ValueError):
                        gen = 0
                    if gen > oracle_gen_max:
                        oracle_gen_max = gen

                    pyth_tel = ctrl.get("pyth_feed_telemetry")
                    if isinstance(pyth_tel, dict):
                        if _is_pyth_telemetry_usable(pyth_tel):
                            pyth_usable += 1
                        else:
                            pyth_unusable += 1
                    elif "pyth_feed_status" in ctrl:
                        pyth_unusable += 1
            except Exception:
                pass

        receipt_path = os.path.join(eff_movy, target, "output_latest", "grpc_hydration_receipt.json")
        verdict = _verify_grpc_hydration_receipt_file(receipt_path)
        if verdict == "valid":
            hydration_valid += 1
        elif verdict == "drift":
            hydration_drift += 1

    # Fallback global pyth_feed_telemetry.json when no per-target control files reported Pyth status
    if pyth_usable == 0 and pyth_unusable == 0:
        global_pyth = os.path.join(eff_ipc, "pyth_feed_telemetry.json")
        if os.path.exists(global_pyth):
            try:
                with open(global_pyth, "r", encoding="utf-8") as pf:
                    pdata = json.load(pf)
                if _is_pyth_telemetry_usable(pdata):
                    pyth_usable = 1
                else:
                    pyth_unusable = 1
            except Exception:
                pyth_unusable = 1

    l2_index_complete = _complete_kuzu_l2_index(eff_ipc)
    cpg_vector_table_present = 0
    cpg_bq_vectors_persisted = 0
    if eff_status and os.path.exists(eff_status):
        try:
            with open(eff_status, "r", encoding="utf-8") as sf:
                sdata = json.load(sf)
            if isinstance(sdata, dict):
                vec_tbl = sdata.get("cpg_vector_table_status")
                if isinstance(vec_tbl, dict) and vec_tbl.get("present") is True:
                    cpg_vector_table_present = 1
                cpg_bq_vectors_persisted = int(sdata.get("bq_corpus_vectors_persisted") or 0)
        except Exception:
            pass

    seeds_dir = os.path.join(eff_ipc, "seeds")
    cross_ptb_seeds = 0
    if os.path.isdir(seeds_dir):
        cross_ptb_seeds = len(glob.glob(os.path.join(seeds_dir, "cross_protocol_ptb_*.json")))

    delta_log_bytes = 0
    for dpath in eff_delta_paths:
        if dpath and os.path.exists(dpath):
            try:
                delta_log_bytes = max(delta_log_bytes, int(os.path.getsize(dpath)))
            except OSError:
                pass

    return {
        "kuzu_read_fail_closed_targets": kuzu_fail_closed,
        "kuzu_read_healthy_targets": kuzu_healthy,
        "cpg_vector_boosted_targets": cpg_boosted,
        "oracle_mutation_generation_max": oracle_gen_max,
        "pyth_usable_targets": pyth_usable,
        "pyth_unusable_targets": pyth_unusable,
        "grpc_hydration_valid_targets": hydration_valid,
        "grpc_hydration_drift_targets": hydration_drift,
        "kuzu_l2_index_complete": l2_index_complete,
        "kuzu_cpg_vector_table_present": cpg_vector_table_present,
        "kuzu_cpg_bq_vectors_persisted": cpg_bq_vectors_persisted,
        "cross_protocol_ptb_seeds_total": cross_ptb_seeds,
        "sync_delta_log_bytes": delta_log_bytes,
    }


def fmt_val(v):
    """Format only finite Prometheus values; missing/invalid values are omitted."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "1" if v else "0"
    try:
        numeric = float(v)
    except (TypeError, ValueError, OverflowError):
        return ""
    if not math.isfinite(numeric):
        return ""
    return str(v)


def read_multi_graph_feedback_status(status_path=None):
    """Read the lock-free PKG-150 JSON mirror without opening any project store."""
    path = Path(status_path) if status_path is not None else Path(IPC_DIR) / "multi_graph_feedback_status.json"
    try:
        with path.open("r", encoding="utf-8") as status_fh:
            payload = json.load(status_fh)
    except FileNotFoundError:
        return {"path": str(path), "status": "missing", "payload": None, "error": None}
    except (OSError, UnicodeError, ValueError, TypeError) as exc:
        return {"path": str(path), "status": "invalid", "payload": None, "error": str(exc)}
    if not isinstance(payload, dict):
        return {
            "path": str(path),
            "status": "invalid",
            "payload": None,
            "error": "status JSON root must be an object",
        }
    return {"path": str(path), "status": "ok", "payload": payload, "error": None}


def _nested_status_value(payload, path):
    current = payload
    for key in path:
        if not isinstance(current, dict) or key not in current:
            return False, None
        current = current[key]
    return True, current


def _recursive_status_key(payload, candidate_keys):
    if not isinstance(payload, dict):
        return False, None
    for key in candidate_keys:
        if key in payload:
            return True, payload[key]
    for value in payload.values():
        if isinstance(value, dict):
            found, nested = _recursive_status_key(value, candidate_keys)
            if found:
                return True, nested
    return False, None


def _coerce_status_metric(metric_name, raw_value):
    if raw_value is None:
        return None, 0
    value = raw_value
    if metric_name == "shadow_lbug_extensions_loaded":
        if isinstance(value, dict):
            value = sum(
                1 for state in value.values()
                if state is True or str(state).strip().lower() == "loaded"
            )
        elif isinstance(value, (list, tuple, set)):
            value = len(value)
    if isinstance(value, bool):
        if metric_name != "shadow_lbug_extensions_loaded":
            return None, 2
        value = int(value)
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError):
        return None, 2
    if not math.isfinite(numeric):
        return None, 2
    return numeric, 1


def probe_multi_graph_feedback_metrics(status_path=None):
    """Expose finite math/Ladybug values plus explicit missing/invalid states."""
    status = read_multi_graph_feedback_status(status_path)
    payload = status["payload"] if status["status"] == "ok" else {}
    unified = payload.get("unified_math_prob") if isinstance(payload, dict) else {}
    if not isinstance(unified, dict):
        unified = {}
    exact_paths = {
        "shadow_math_hodge_cycle_energy": ("hodge", "cycle_energy"),
        "shadow_math_supra_diim_rho": ("supra_diim", "rho_supra"),
        "shadow_math_copula_gate_b_posterior": ("copula", "gate_b_posterior"),
        "shadow_math_eckhardt_lee_recall": ("eckhardt_lee", "ensemble_recall"),
        "shadow_math_poisson_discovery_prob": ("poisson", "discovery_probability"),
        "shadow_math_markov_absorption_p_s8": ("markov", "absorption_p_s8"),
    }
    metrics = {}
    for metric_name, path in exact_paths.items():
        found, raw_value = _nested_status_value(unified, path)
        value, value_status = _coerce_status_metric(
            metric_name, raw_value if found else None
        )
        metrics[metric_name] = {
            "value": value,
            "present": int(value_status == 1),
            "status": value_status,
        }
    recursive_keys = {
        "shadow_lbug_ast_nodes_total": ("ast_nodes_total", "ladybug_ast_nodes_total"),
        "shadow_lbug_cpg_edges_total": ("cpg_edges_total", "ladybug_cpg_edges_total"),
        "shadow_lbug_extensions_loaded": (
            "extensions_loaded", "ladybug_extensions_loaded", "extensions", "extension_status"
        ),
    }
    for metric_name, candidate_keys in recursive_keys.items():
        found, raw_value = _recursive_status_key(payload, candidate_keys)
        value, value_status = _coerce_status_metric(
            metric_name, raw_value if found else None
        )
        metrics[metric_name] = {
            "value": value,
            "present": int(value_status == 1),
            "status": value_status,
        }
    return {
        "path": status["path"],
        "status": status["status"],
        "source_status": payload.get("status") if isinstance(payload, dict) else None,
        "error": status["error"],
        "metrics": metrics,
    }


def _append_observable_metric(output, metric_name, value, help_text, *, status=None):
    """Emit a value only when measured, plus low-cardinality presence/status gauges."""
    formatted = fmt_val(value)
    if status is None:
        if value is None:
            status = 0
        elif formatted:
            status = 1
        else:
            status = 2
    present = int(status == 1 and bool(formatted))
    output.append(f"# HELP {metric_name} {help_text} (sample omitted when missing)")
    output.append(f"# TYPE {metric_name} gauge")
    if present:
        output.append(f"{metric_name} {formatted}")
    present_name = f"{metric_name}_present"
    output.append(f"# HELP {present_name} Whether {metric_name} has a finite measured value")
    output.append(f"# TYPE {present_name} gauge")
    output.append(f"{present_name} {present}")
    status_name = f"{metric_name}_status"
    output.append(f"# HELP {status_name} Value state: 0=missing, 1=present, 2=invalid")
    output.append(f"# TYPE {status_name} gauge")
    output.append(f"{status_name} {int(status)}")


def _append_lbug_metrics(output, lbug):
    metric_specs = (
        ("shadow_lbug_nodes", "nodes", "LadybugDB primary store total node count"),
        ("shadow_lbug_edges", "edges", "LadybugDB primary store total edge count"),
        ("shadow_lbug_cpg_ast_facts", "cpg_ast_facts", "LadybugDB CPG AstNode facts"),
        ("shadow_lbug_dual_graph_edges", "dual_graph_edges", "LadybugDB Dual-Graph edge count"),
        ("shadow_lbug_dual_graph_nodes", "dual_graph_nodes", "LadybugDB Dual-Graph node count"),
        ("shadow_lbug_stale_count", "stale_count", "STALE assertion count"),
        ("shadow_lbug_l2_arrow_rows", "l2_arrow_rows", "Rows in lbug_l2_w1_w10.arrow"),
        ("shadow_lbug_cpg_projection_rows", "cpg_projection_rows", "Rows in lbug_cpg_projection.arrow"),
        ("shadow_lbug_dual_graph_stream_rows", "dual_graph_stream_rows", "Rows in dual_graph_projection_stream.arrow"),
    )
    for metric_name, key, help_text in metric_specs:
        raw_value = lbug.get(key)
        # probe_lbug_metrics uses NaN as its internal missing sentinel.
        value_status = 0 if isinstance(raw_value, float) and math.isnan(raw_value) else None
        _append_observable_metric(
            output, metric_name, raw_value, help_text, status=value_status
        )


def _append_multi_graph_feedback_metrics(output, status_path=None):
    snapshot = probe_multi_graph_feedback_metrics(status_path)
    help_text = {
        "shadow_math_hodge_cycle_energy": "PKG-150 Hodge cycle energy",
        "shadow_math_supra_diim_rho": "PKG-150 effective Supra-DIIM spectral radius",
        "shadow_math_copula_gate_b_posterior": "PKG-150 copula two-witness Gate-B posterior",
        "shadow_math_eckhardt_lee_recall": "PKG-150 Eckhardt-Lee ensemble recall",
        "shadow_math_poisson_discovery_prob": "PKG-150 inhomogeneous Poisson discovery probability",
        "shadow_math_markov_absorption_p_s8": "PKG-150 Markov absorption probability for S8",
        "shadow_lbug_ast_nodes_total": "LadybugDB AstNode total from feedback status",
        "shadow_lbug_cpg_edges_total": "LadybugDB CPG edge total from feedback status",
        "shadow_lbug_extensions_loaded": "LadybugDB loaded extension count from feedback status",
    }
    for metric_name, entry in snapshot["metrics"].items():
        _append_observable_metric(
            output,
            metric_name,
            entry["value"],
            help_text[metric_name],
            status=entry["status"],
        )
    output.append("# HELP shadow_multi_graph_feedback_status_present Whether the status JSON was readable")
    output.append("# TYPE shadow_multi_graph_feedback_status_present gauge")
    output.append(f"shadow_multi_graph_feedback_status_present {int(snapshot['status'] == 'ok')}")
    output.append("# HELP shadow_multi_graph_feedback_status_status Status JSON state: 0=missing, 1=ok, 2=invalid")
    output.append("# TYPE shadow_multi_graph_feedback_status_status gauge")
    status_value = {"missing": 0, "ok": 1, "invalid": 2}.get(snapshot["status"], 2)
    output.append(f"shadow_multi_graph_feedback_status_status {status_value}")


def _join_prometheus_lines(output):
    """Drop omitted samples, including any imported .prom NaN/Inf samples."""
    lines = "\n".join(output).splitlines()
    invalid_sample = re.compile(r"\s(?:NaN|[+-]?(?:Inf|Infinity))$")
    return "\n".join(
        line for line in lines
        if not line.endswith(" ") and not invalid_sample.search(line)
    )


def get_movy_process_snapshot(proc_root="/proc"):
    """Read native fuzz workers from procfs; never infer liveness from logs.

    None denotes an unavailable/incomplete probe, distinct from no workers.
    Output directories map to PIDs so multiple processes are not hidden by a
    target-level gauge. No command lines or credentials are exported.
    """
    root = Path(proc_root)
    try:
        entries = list(root.iterdir())
    except OSError:
        return None
    workers = {}
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            comm = (entry / "comm").read_text(encoding="utf-8").strip()
            if comm != "movy":
                continue
            status = (entry / "status").read_text(encoding="utf-8")
            if any(line.startswith("State:") and line.split()[1] in {"Z", "X"}
                   for line in status.splitlines()):
                continue
            raw = (entry / "cmdline").read_bytes()
        except FileNotFoundError:
            continue  # Process exited during the snapshot.
        except OSError:
            return None
        argv = [arg.decode("utf-8", errors="surrogateescape")
                for arg in raw.rstrip(b"\0").split(b"\0")]
        if len(argv) < 3 or Path(argv[0]).name != "movy" or argv[1:3] != ["sui", "fuzz"]:
            continue
        output_dir = None
        for index, arg in enumerate(argv[3:], 3):
            if arg in {"-o", "--output"} and index + 1 < len(argv):
                output_dir = argv[index + 1]
            elif arg.startswith("--output="):
                output_dir = arg.partition("=")[2]
        if output_dir and not posixpath.isabs(output_dir):
            try:
                output_dir = posixpath.normpath(posixpath.join(os.readlink(entry / "cwd"), output_dir))
            except FileNotFoundError:
                continue
            except OSError:
                return None
        workers[int(entry.name)] = output_dir
    return workers


def get_movy_target_liveness(snapshot, runs_dir, targets):
    """Target association requires the exact output directory, not a substring."""
    if snapshot is None:
        return {target: float("nan") for target in targets}
    outputs = {os.path.normpath(value) for value in snapshot.values() if value}
    return {target: int(os.path.normpath(os.path.join(runs_dir, target, "output_latest")) in outputs)
            for target in targets}


_MOVY_SNAPSHOT_UNSET = object()


def _collect_movy_metrics_view(snapshot=_MOVY_SNAPSHOT_UNSET, status_path=None):
    """Collect Movy lines and the exact stats consumed by later dataflow metrics."""
    if snapshot is _MOVY_SNAPSHOT_UNSET:
        snapshot = get_movy_process_snapshot()
    output = []

    # FRAMEWORK 1: Movy v0.0.4 Telemetry (strict eval/missing separation).
    output.append("# HELP shadow_movy_status Status of Movy instance per target (1=running, 0=down)")
    output.append("# TYPE shadow_movy_status gauge")
    output.append("# HELP shadow_movy_executions_total Total Movy executions per target")
    output.append("# TYPE shadow_movy_executions_total counter")
    output.append("# HELP shadow_movy_executions_present Whether executions_total was measured (1) or is missing (0)")
    output.append("# TYPE shadow_movy_executions_present gauge")
    output.append("# HELP movy_fuzz_executions_total Total Movy fuzzing executions per target (low-cardinality)")
    output.append("# TYPE movy_fuzz_executions_total counter")
    output.append("# HELP shadow_movy_instructions_sum Total Move VM instructions executed per target")
    output.append("# TYPE shadow_movy_instructions_sum counter")
    output.append("# HELP shadow_movy_coverage_hits Cumulative coverage edge hits per target")
    output.append("# TYPE shadow_movy_coverage_hits counter")
    output.append("# HELP shadow_movy_code_fb_edges_hit Code feedback edges hit per target from eval.json/eval.jsonl")
    output.append("# TYPE shadow_movy_code_fb_edges_hit gauge")
    output.append("# HELP shadow_movy_abort_seeds_total Total aborted seed executions per target")
    output.append("# TYPE shadow_movy_abort_seeds_total counter")
    output.append("# HELP shadow_movy_crashes_total Total Movy crashes/objectives found per target")
    output.append("# TYPE shadow_movy_crashes_total counter")
    output.append("# HELP shadow_movy_queue_seeds Corpus queue seeds per target")
    output.append("# TYPE shadow_movy_queue_seeds gauge")
    output.append("# HELP shadow_movy_lcov_instrumented_lines Instrumented lines in LCOV per target")
    output.append("# TYPE shadow_movy_lcov_instrumented_lines gauge")
    output.append("# HELP shadow_movy_treetracer_status TreeTracer/eval telemetry active (1=active, 0=inactive)")
    output.append("# TYPE shadow_movy_treetracer_status gauge")
    output.append("# HELP shadow_movy_oracles_active Total native oracle modules present while Movy is active")
    output.append("# TYPE shadow_movy_oracles_active gauge")

    movy_targets = resolve_movy_target_inventory(
        runs_dir=MOVY_DIR,
        status_path=status_path,
        snapshot=snapshot,
    )
    live_output_dirs = {}
    if snapshot is not None:
        for output_dir in snapshot.values():
            if not output_dir:
                continue
            normalized = os.path.normpath(output_dir)
            if os.path.basename(normalized) != "output_latest":
                continue
            parent = os.path.basename(os.path.dirname(normalized))
            if parent in movy_targets:
                live_output_dirs[parent] = normalized
    movy_stats = get_movy_stats(live_output_dirs, targets=movy_targets)
    liveness = get_movy_target_liveness(snapshot, MOVY_DIR, movy_targets)
    if snapshot is not None:
        # Authoritative /proc-derived liveness: exact live worker output dirs (never log-inferred).
        liveness = {target: int(target in live_output_dirs) for target in movy_targets}
    active_count = len(snapshot) if snapshot is not None else float("nan")
    output.append("# HELP shadow_movy_process_probe_up Whether the native process snapshot is complete")
    output.append("# TYPE shadow_movy_process_probe_up gauge")
    output.append(f"shadow_movy_process_probe_up {int(snapshot is not None)}")
    any_treetracer_signal = False
    for target in movy_targets:
        st = movy_stats.get(target) or _missing_movy_target_stats()
        is_running = liveness[target]
        if is_running == 1 and (st["eval_fresh"] or st["lcov_lines"] > 0 or st["coverage_hits"] > 0):
            any_treetracer_signal = True
        executions_present = bool(st.get("executions_present", True))
        executions = st["executions"] if executions_present else None
        output.append(f'shadow_movy_status{{target="{target}"}} {fmt_val(is_running)}')
        output.append(f'shadow_movy_executions_present{{target="{target}"}} {int(executions_present)}')
        output.append(f'shadow_movy_executions_total{{target="{target}"}} {fmt_val(executions)}')
        output.append(f'movy_fuzz_executions_total{{target="{target}"}} {fmt_val(executions)}')
        output.append(f'shadow_movy_instructions_sum{{target="{target}"}} {st["instructions_sum"]}')
        output.append(f'shadow_movy_coverage_hits{{target="{target}"}} {st["coverage_hits"]}')
        output.append(f'shadow_movy_code_fb_edges_hit{{target="{target}"}} {st.get("code_fb_edges_hit", 0)}')
        output.append(f'shadow_movy_abort_seeds_total{{target="{target}"}} {st["abort_seeds"]}')
        output.append(f'shadow_movy_crashes_total{{target="{target}"}} {st["objectives"]}')
        output.append(f'shadow_movy_queue_seeds{{target="{target}"}} {st["queue"]}')
        output.append(f'shadow_movy_lcov_instrumented_lines{{target="{target}"}} {st["lcov_lines"]}')

    output.append("# HELP shadow_movy_protocol17_status Status of Movy across all 17 canonical DeFi protocols (1=running, 0=idle)")
    output.append("# TYPE shadow_movy_protocol17_status gauge")
    output.append("# HELP shadow_movy_protocol17_executions_total Total Movy executions across all 17 canonical DeFi protocols")
    output.append("# TYPE shadow_movy_protocol17_executions_total counter")
    proto17_stats = _collect_movy_target_stats(CANONICAL_PROTOCOLS_17, MOVY_DIR, live_output_dirs)
    proto17_liveness = get_movy_target_liveness(snapshot, MOVY_DIR, CANONICAL_PROTOCOLS_17)
    if snapshot is not None:
        proto17_liveness = {proto: int(proto in live_output_dirs) for proto in CANONICAL_PROTOCOLS_17}
    for proto in CANONICAL_PROTOCOLS_17:
        p_live = proto17_liveness.get(proto, 0) if isinstance(proto17_liveness, dict) else 0
        p_stats = proto17_stats.get(proto) or _missing_movy_target_stats()
        p_exec = p_stats["executions"] if p_stats.get("executions_present", True) else None
        output.append(f'shadow_movy_protocol17_status{{protocol="{proto}"}} {fmt_val(p_live)}')
        output.append(f'shadow_movy_protocol17_executions_total{{protocol="{proto}"}} {fmt_val(p_exec)}')

    output.append("# HELP shadow_movy_active_processes Total native Movy sui fuzz processes (including unassociated targets)")
    output.append("# TYPE shadow_movy_active_processes gauge")
    output.append(f"shadow_movy_active_processes {fmt_val(active_count)}")

    treetracer_up = float("nan") if snapshot is None else int(active_count > 0 and any_treetracer_signal)
    movy_bin = _resolve_bin("movy", ["/usr/local/bin/movy", "/opt/shadow/current/bin/movy", "/mnt/disks/shadow-data/bin/movy"])
    oracles_active = cached_call("movy:oracles", 60.0, count_movy_oracle_modules, 0) if (active_count > 0 and movy_bin) else 0
    output.append(f"shadow_movy_treetracer_status {fmt_val(treetracer_up)}")
    output.append(f"shadow_movy_oracles_active {oracles_active}")
    return {"lines": output, "stats": movy_stats}


def get_movy_metrics_lines(snapshot=_MOVY_SNAPSHOT_UNSET, status_path=None):
    """Collect only Movy metrics, suitable for an isolated read-only one-shot."""
    return _collect_movy_metrics_view(snapshot=snapshot, status_path=status_path)["lines"]


# ---------------------------------------------------------------------------
# PKG161 Stage D - Fuenf-Sichten-Monitoring-Cockpit (frische Implementierung).
#
# Vertrag (Masterplan 2026-12-28 22:18 CET, Abschnitt 3):
#   * Sicht 1: Protokoll-/Paket-/Upgrade-Abdeckungsmatrix (dynamisch aus der
#     Mainnet-Registry, KEINE starre Zielliste).
#   * Sicht 2: 10 Movy-Subcommands (VM1) + 7 orthogonale Frameworks (VM2).
#   * Sicht 3: Invarianten-Loop, 8-Stufen-Seed-Trichter, Bus & Math-Brain,
#     8 Graphen-Stores + 5 Knowledge-Stores unter dem kanonischen
#     Prod-Memory-Verzeichnis /srv/shadow/prod/data/memory.
#   * Sicht 4: ACTIVE_IN_LOOP vs ZERO_EFFECT/UNREFERENCED Verdrahtung aus
#     AST-Index + echten Runtime-Heartbeats (Dateipraesenz allein ist keine
#     Aktivitaet!).
#   * Sicht 5: E1 -> E2 -> E3 4-Zeugen-Evidenz-Trichter.
#
# Null-Semantik: Fehlende/offline Quellen werden NIE als gemessene Null
# exportiert. Fehlende Werte werden komplett weggelassen (omit) und ueber
# eigene *_missing / *_offline Indikatoren ausgewiesen. Eine 0 ist nur
# erlaubt, wenn eine echte Quelle sie gemessen hat.
# ---------------------------------------------------------------------------

COCKPIT_PROD_MEMORY_DIR = os.environ.get("SHADOW_PROD_MEMORY_DIR", "/srv/shadow/prod/data/memory")
COCKPIT_LADYBUG_STORE_NAME = "ladybug_cpg_v27.lbug"
COCKPIT_REGISTRY_RELPATH = ("data", "knowledge", "sui_mainnet_live_registry.json")
COCKPIT_AST_INDEX_RELPATH = ("docs", "memory", "WORKTREE_AST_AND_WIRING_INDEX.json")

# Sicht 2: Die im Masterplan festgelegten 10 Movy-Subcommands und 7
# orthogonalen Frameworks (dies ist die Sichten-Definition, KEINE Zielliste).
COCKPIT_MOVY_SUBCOMMANDS = (
    "movy_fuzz",
    "movy_replay_seed_trace",
    "movy_fuzz_one_trace",
    "movy_static_analysis",
    "movy_test",
    "movy_trace_tx",
    "movy_build_deploy",
    "movy_call_graph",
    "movy_type_graph",
    "movy_export_repo_info",
)
COCKPIT_ORTHOGONAL_FRAMEWORKS = (
    "skry_datalog",
    "movescanner_6ir",
    "revela_decompiler",
    "knowdit_graph",
    "treesitter_move",
    "sui_prover_boogie",
    "triple_smt_z3_cvc5_bitwuzla",
)

# Sicht 3: 8 Graphen-Stores (kanonisch unter COCKPIT_PROD_MEMORY_DIR) und
# 5 Knowledge-Stores.
COCKPIT_GRAPH_STORES = (
    "ladybugdb",
    "sophia_iii",
    "cognee_ecl",
    "helixdb",
    "puma",
    "graphnosis",
    "neo4j_7687",
    "duckpgq_csr",
)
COCKPIT_KNOWLEDGE_STORES = (
    "dokuwissen",
    "codewissen",
    "laufzeitwissen",
    "verifikationswissen",
    "graphwissen",
)

# Sicht 3: 8-Stufen-Seed-Admission-Trichter (feste Stufenlogik).
COCKPIT_SEED_FUNNEL_STAGES = (
    "candidates_generated",
    "deserialized_ok",
    "type_and_object_valid",
    "imported_by_executor",
    "executed_with_min_one_cmd",
    "target_function_reached",
    "new_coverage_produced",
    "property_actually_evaluated",
)

# Sicht 5: 4-Zeugen-/Gate-Trichterfelder (feste Feldlogik, Werte nur aus
# echter Evidenzquelle).
COCKPIT_EVIDENCE_FUNNEL_FIELDS = (
    "e1_candidates_total",
    "gate_a_real_bytecode_passed",
    "gate_b_two_orthogonal_witnesses_copula_pct",
    "witness3_move_test_harness_passed",
    "gate_c_parallax_9002_profit_usd",
    "gate_c_parallax_9006_patched_zero_passed",
    "rejected_rule8_rule9_fps",
    "verified_e2_total",
    "verified_e3_bounty_ready_total",
)

# Heartbeat-/Status-Dateien (read-only Producer-Vertrag; alle optional).
COCKPIT_HEARTBEATS_FILE = "framework_heartbeats.json"
COCKPIT_PROTOCOL_SCAN_FILE = "protocol_scan_status.json"
COCKPIT_SEED_FUNNEL_FILE = "seed_admission_funnel.json"
COCKPIT_INVARIANTS_FILE = "invariant_pipeline_status.json"
COCKPIT_LOOP_BUS_FILE = "loop_bus_status.json"
COCKPIT_GRAPH_DEPTH_FILE = "graph_store_depth.json"
COCKPIT_EVIDENCE_FUNNEL_FILE = "evidence_funnel.json"
COCKPIT_MODULE_HEARTBEATS_FILE = "module_runtime_heartbeats.json"

_COCKPIT_HEARTBEAT_STALENESS_SECS = float(os.environ.get("SHADOW_COCKPIT_HEARTBEAT_STALENESS_SECS", "300"))


def _cockpit_json(path):
    """Load a JSON status file read-only; return None when missing/unreadable."""
    try:
        with open(path, encoding="utf-8") as fh:
            payload = json.load(fh)
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _cockpit_ipc_file(name, ipc_dir=None):
    base = IPC_DIR if ipc_dir is None else str(ipc_dir)
    return os.path.join(base, name)


def _cockpit_is_stale(updated_at, now=None):
    # Nicht-endliche/ungueltige Zeitstempel gelten als veraltet (fail-closed).
    if not isinstance(updated_at, (int, float)) or isinstance(updated_at, bool):
        return True
    if not math.isfinite(float(updated_at)):
        return True
    if now is None:
        now = time.time()
    return (now - float(updated_at)) > _COCKPIT_HEARTBEAT_STALENESS_SECS


def _cockpit_num(value):
    """Return a finite float only for real numeric measurements, else None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        numeric = float(value)
        return numeric if math.isfinite(numeric) else None
    return None


def _cockpit_out(lines, metric, value, labels, help_text, mtype):
    if value is None:
        return
    label_str = ""
    if labels:
        label_str = "{" + ",".join(k + '="' + _prom_escape_label(str(v)) + '"' for k, v in labels.items()) + "}"
    lines.append("# HELP " + metric + " " + help_text)
    lines.append("# TYPE " + metric + " " + mtype)
    lines.append(metric + label_str + " " + str(value))


def _cockpit_flag(lines, metric, labels, help_text):
    _cockpit_out(lines, metric, 1.0, labels, help_text, "gauge")


def _cockpit_repo_file(relpath):
    return os.path.join(str(REPO_ROOT), *relpath)


# --- Sicht 1: Protokoll-, Paket- & Upgrade-Abdeckungsmatrix ----------------

def get_cockpit_registry_protocols(registry_path=None):
    """Dynamische Protokollliste aus der Mainnet-Registry (keine Hardcodierung)."""
    path = registry_path or _cockpit_repo_file(COCKPIT_REGISTRY_RELPATH)
    data = _cockpit_json(path)
    if not data:
        return None
    packages = data.get("packages")
    if not isinstance(packages, list):
        return None
    return data, [p for p in packages if isinstance(p, dict) and p.get("protocol")]


def get_cockpit_view1_lines(registry_path=None, ipc_dir=None):
    lines = []
    loaded = get_cockpit_registry_protocols(registry_path)
    if loaded is None:
        _cockpit_flag(lines, "shadow_cockpit_view_missing", {"view": "1"},
                       "Cockpit view 1 source (mainnet registry) missing")
        return lines
    registry, protocols = loaded
    _cockpit_out(lines, "shadow_cockpit_registry_packages_total", float(len(protocols)), None,
                 "Dynamic protocol/package count from mainnet registry", "gauge")
    _cockpit_out(lines, "shadow_cockpit_registry_shared_objects_total",
                 _cockpit_num(registry.get("total_shared_objects")), None,
                 "Shared objects in mainnet registry", "gauge")
    scan = _cockpit_json(_cockpit_ipc_file(COCKPIT_PROTOCOL_SCAN_FILE, ipc_dir)) or {}
    scan_data = scan.get("protocols") if isinstance(scan.get("protocols"), dict) else {}
    for proto_info in protocols:
        proto = str(proto_info.get("protocol"))
        labels = {"protocol": proto}
        _cockpit_out(lines, "shadow_cockpit_protocol_modules_discovered",
                     _cockpit_num(proto_info.get("modules_count")), labels,
                     "Modules discovered per protocol (registry)", "gauge")
        entry = scan_data.get(proto)
        if not isinstance(entry, dict):
            _cockpit_flag(lines, "shadow_cockpit_protocol_scan_missing", labels,
                           "No scan evidence for protocol (missing, not zero)")
            continue
        for field, metric in (
            ("revela_decompiled_v6", "shadow_cockpit_protocol_revela_decompiled_v6"),
            ("disassembled_v7", "shadow_cockpit_protocol_disassembled_v7"),
            ("upgrade_edges_v1_v2", "shadow_cockpit_protocol_upgrade_edges_v1_v2"),
            ("shared_objects_hydrated", "shadow_cockpit_protocol_shared_objects_hydrated"),
            ("active_frameworks_scanning", "shadow_cockpit_protocol_active_frameworks_scanning"),
            ("coverage_high_water_bps", "shadow_cockpit_protocol_coverage_high_water_bps"),
        ):
            _cockpit_out(lines, metric, _cockpit_num(entry.get(field)), labels,
                         "Cockpit view 1 field " + field + " (only measured values)", "gauge")
        scanned_at = _cockpit_num(entry.get("scanned_at"))
        if scanned_at is not None:
            _cockpit_out(lines, "shadow_cockpit_protocol_last_scan_age_secs",
                         max(0.0, time.time() - scanned_at), labels,
                         "Age of last real scan (omitted when never scanned)", "gauge")
    return lines


# --- Sicht 2: Framework- & Subcommand-Gesundheit ---------------------------

def _cockpit_framework_names():
    return list(COCKPIT_MOVY_SUBCOMMANDS) + list(COCKPIT_ORTHOGONAL_FRAMEWORKS)


# Token-/positionsgenaue Subcommand-Zuordnung fuer Movy-Prozesse:
# exakte argv-Elemente statt Teilstring-Suche, damit z.B.
# "movy sui fuzz-one --trace" NICHT zusaetzlich als movy_fuzz zaehlt.
_COCKPIT_MOVY_TOKEN_MAP = {
    "replay-seed": "movy_replay_seed_trace",
    "static-analysis": "movy_static_analysis",
    "trace-tx": "movy_trace_tx",
    "build-deploy": "movy_build_deploy",
    "call-graph": "movy_call_graph",
    "type-graph": "movy_type_graph",
    "export-repo-info": "movy_export_repo_info",
}
_COCKPIT_EXE_MAP = {
    "skry": "skry_datalog",
    "movescanner": "movescanner_6ir",
    "revela": "revela_decompiler",
    "knowdit": "knowdit_graph",
    "tree-sitter-move": "treesitter_move",
    "sui-prover-bin": "sui_prover_boogie",
    "sui-prover": "sui_prover_boogie",
    "z3": "triple_smt_z3_cvc5_bitwuzla",
}


def _cockpit_classify_proc(argv):
    """Token-/positionsgenaue Framework-Klassifikation eines Prozesses.

    Anti-FP-Vertrag: "movy sui fuzz-one" zaehlt NUR als movy_fuzz_one_trace
    (exakte Adjazenz "sui"+"fuzz"), niemals zusaetzlich als movy_fuzz;
    Teilstring-Treffer ("fuzz" in "fuzz-one") sind unzulaessig.
    """
    if not argv:
        return []
    exe = os.path.basename(str(argv[0]))
    rest = [str(a) for a in argv[1:]]
    found = []
    if exe == "movy":
        for i in range(len(rest) - 1):
            if rest[i] == "sui" and rest[i + 1] == "fuzz":
                found.append("movy_fuzz")
            elif rest[i] == "sui" and rest[i + 1] == "fuzz-one":
                found.append("movy_fuzz_one_trace")
            elif rest[i] == "sui" and rest[i + 1] == "test":
                found.append("movy_test")
        for token, framework in _COCKPIT_MOVY_TOKEN_MAP.items():
            if token in rest:
                found.append(framework)
    else:
        framework = _COCKPIT_EXE_MAP.get(exe)
        if framework:
            found.append(framework)
    return found


def _cockpit_live_proc_evidence():
    """Count live framework processes from /proc; None when /proc unavailable.

    /proc-Evidenz ist per Definition frisch (Live-Snapshot) und darf
    unabhaengig von einer moeglicherweise stale Heartbeat-Datei gelten.
    """
    proc_root = "/proc"
    if not os.path.isdir(proc_root):
        return None
    evidence = {}
    try:
        entries = os.listdir(proc_root)
    except OSError:
        return None
    for name in entries:
        if not name.isdigit():
            continue
        try:
            with open(os.path.join(proc_root, name, "cmdline"), "rb") as fh:
                argv = [a.decode("utf-8", errors="replace")
                        for a in fh.read().rstrip(b"\0").split(b"\0")]
        except OSError:
            continue
        for framework in _cockpit_classify_proc(argv):
            slot = evidence.setdefault(framework, {"active_pids": 0, "rss_bytes": 0})
            slot["active_pids"] += 1
            try:
                with open(os.path.join(proc_root, name, "statm"), encoding="utf-8") as fh:
                    slot["rss_bytes"] += int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
            except (OSError, ValueError, IndexError):
                pass
    return evidence


def get_cockpit_view2_lines(ipc_dir=None):
    lines = []
    heartbeats = _cockpit_json(_cockpit_ipc_file(COCKPIT_HEARTBEATS_FILE, ipc_dir))
    proc_evidence = _cockpit_live_proc_evidence()
    for framework in _cockpit_framework_names():
        labels = {"framework": framework}
        hb = heartbeats.get(framework) if isinstance(heartbeats, dict) else None
        proc = (proc_evidence or {}).get(framework)
        if not isinstance(hb, dict) and not proc:
            _cockpit_flag(lines, "shadow_cockpit_framework_source_missing", labels,
                           "No heartbeat/process evidence for framework (missing, not zero)")
            continue
        active_pids = None
        rss_bytes = None
        if isinstance(proc, dict):
            active_pids = _cockpit_num(proc.get("active_pids"))
            rss_bytes = _cockpit_num(proc.get("rss_bytes"))
        if isinstance(hb, dict):
            hb_fresh = not _cockpit_is_stale(hb.get("updated_at"))
            hb_pids = _cockpit_num(hb.get("active_pids"))
            hb_rss = _cockpit_num(hb.get("rss_bytes"))
            # Anti-FP-Vertrag: Ein STALES Heartbeat darf niemals aktive
            # PIDs/RSS (oder andere Live-Werte) als aktuell exportieren -
            # egal ob das Heartbeat selbst active_pids>0 meldet. Live-Werte
            # kommen nur aus einem FRISCHEN Heartbeat oder aus unabhaengiger,
            # per Definition frischer /proc-Evidenz.
            if hb_fresh:
                if active_pids is None:
                    active_pids = hb_pids
                if rss_bytes is None:
                    rss_bytes = hb_rss
            elif active_pids is None:
                _cockpit_flag(lines, "shadow_cockpit_framework_offline", labels,
                               "Framework heartbeat stale and no fresh /proc evidence (offline, not zero)")
            for field, metric, mtype in (
                ("cpu_pct", "shadow_cockpit_framework_cpu_pct", "gauge"),
                ("exec_per_sec", "shadow_cockpit_framework_exec_per_sec", "gauge"),
                ("last_exit_code", "shadow_cockpit_framework_last_exit_code", "gauge"),
            ):
                if field in ("cpu_pct", "exec_per_sec") and not hb_fresh:
                    # Instantane Live-Werte aus stale Heartbeat unterdruecken.
                    continue
                _cockpit_out(lines, metric, _cockpit_num(hb.get(field)), labels,
                             "Cockpit view 2 field " + field + " (only measured values)", mtype)
            for field, metric in (
                ("runs_total", "shadow_cockpit_framework_runs_total"),
                ("errors_total", "shadow_cockpit_framework_errors_total"),
                ("timeouts_total", "shadow_cockpit_framework_timeouts_total"),
            ):
                _cockpit_out(lines, metric, _cockpit_num(hb.get(field)), labels,
                             "Cockpit view 2 cumulative " + field, "counter")
            err_class = hb.get("last_error_class")
            if isinstance(err_class, str) and err_class:
                _cockpit_flag(lines, "shadow_cockpit_framework_last_error_class",
                              dict(labels, **{"class": err_class}),
                              "Last error class observed for framework")
        _cockpit_out(lines, "shadow_cockpit_framework_active_pids", active_pids, labels,
                     "Live framework processes (proc/heartbeat evidence only)", "gauge")
        _cockpit_out(lines, "shadow_cockpit_framework_rss_bytes", rss_bytes, labels,
                     "Framework RSS bytes (proc/heartbeat evidence only)", "gauge")
    return lines


# --- Sicht 3: Regelkreis, Seed-Trichter, Bus & Math, Graphen & Stores -------

def get_cockpit_view3_lines(ipc_dir=None, memory_dir=None):
    lines = []
    eff_memory_dir = str(memory_dir) if memory_dir is not None else COCKPIT_PROD_MEMORY_DIR
    inv = _cockpit_json(_cockpit_ipc_file(COCKPIT_INVARIANTS_FILE, ipc_dir))
    if inv is None:
        _cockpit_flag(lines, "shadow_cockpit_view_missing", {"view": "3-invariants"},
                       "Cockpit view 3 invariant pipeline status source missing")
    else:
        for field, metric in (
            ("invariants_synthesized_total", "shadow_cockpit_invariants_synthesized_total"),
            ("invariants_compiled_ok", "shadow_cockpit_invariants_compiled_ok"),
            ("invariants_refuted_by_smt_or_prover", "shadow_cockpit_invariants_refuted_by_smt_or_prover"),
            ("guard_inversions_injected_to_movy", "shadow_cockpit_guard_inversions_injected_to_movy"),
            ("quarantine_specs_skipped", "shadow_cockpit_quarantine_specs_skipped"),
        ):
            _cockpit_out(lines, metric, _cockpit_num(inv.get(field)), None,
                         "Cockpit view 3 invariant loop field " + field, "counter")
    funnel = _cockpit_json(_cockpit_ipc_file(COCKPIT_SEED_FUNNEL_FILE, ipc_dir))
    if funnel is None:
        _cockpit_flag(lines, "shadow_cockpit_view_missing", {"view": "3-seed-funnel"},
                       "Cockpit view 3 seed admission funnel source missing")
    else:
        for stage in COCKPIT_SEED_FUNNEL_STAGES:
            value = funnel.get(stage)
            if value is None and isinstance(funnel.get("stages"), dict):
                value = funnel["stages"].get(stage)
            _cockpit_out(lines, "shadow_cockpit_seed_funnel_stage_total", _cockpit_num(value),
                         {"stage": stage}, "8-stage seed admission funnel counter", "counter")
    bus = _cockpit_json(_cockpit_ipc_file(COCKPIT_LOOP_BUS_FILE, ipc_dir))
    if bus is None:
        _cockpit_flag(lines, "shadow_cockpit_view_missing", {"view": "3-bus-math"},
                       "Cockpit view 3 loop/bus/math status source missing")
    else:
        for field, metric, mtype in (
            ("ipc_framework_observations_total", "shadow_cockpit_ipc_framework_observations_total", "counter"),
            ("ipc_movy_control_generations_consumed", "shadow_cockpit_ipc_movy_control_generations_consumed", "counter"),
            ("leontief_ucb1_generation_seq", "shadow_cockpit_leontief_ucb1_generation_seq", "gauge"),
            ("bandit_persistent_pulls_total", "shadow_cockpit_bandit_persistent_pulls_total", "counter"),
            ("thompson_active_workers", "shadow_cockpit_thompson_active_workers", "gauge"),
            ("exploration_reserve_ratio_actual", "shadow_cockpit_exploration_reserve_ratio_actual", "gauge"),
            ("jetson_prior_blend_mismatch_total", "shadow_cockpit_jetson_prior_blend_mismatch_total", "counter"),
        ):
            _cockpit_out(lines, metric, _cockpit_num(bus.get(field)), None,
                         "Cockpit view 3 bus/math field " + field, mtype)
    depth = _cockpit_json(os.path.join(eff_memory_dir, COCKPIT_GRAPH_DEPTH_FILE))
    if depth is None:
        _cockpit_flag(lines, "shadow_cockpit_view_missing", {"view": "3-graph-stores"},
                       "Cockpit view 3 graph store depth source missing (canonical prod memory dir)")
    else:
        for store in COCKPIT_GRAPH_STORES:
            labels = {"store": store}
            rows = _cockpit_num(depth.get(store))
            if rows is None:
                _cockpit_flag(lines, "shadow_cockpit_graph_store_missing", labels,
                               "Graph store depth not measured (missing, not zero)")
            else:
                _cockpit_out(lines, "shadow_cockpit_graph_store_rows", rows, labels,
                             "Live row/depth count per graph store", "gauge")
    ladybug_path = os.path.join(eff_memory_dir, COCKPIT_LADYBUG_STORE_NAME)
    if os.path.isfile(ladybug_path):
        _cockpit_flag(lines, "shadow_cockpit_ladybug_store_file_present", None,
                       "LadybugDB store file present in canonical prod memory dir (presence only, not activity)")
    for store in COCKPIT_KNOWLEDGE_STORES:
        labels = {"store": store}
        store_dir = os.path.normpath(os.path.join(eff_memory_dir, os.pardir, "knowledge_stores", store))
        if os.path.isdir(store_dir):
            _cockpit_flag(lines, "shadow_cockpit_knowledge_store_dir_present", labels,
                           "Knowledge store directory present (presence only, not activity)")
        else:
            _cockpit_flag(lines, "shadow_cockpit_knowledge_store_missing", labels,
                           "Knowledge store directory missing (missing, not zero)")
    return lines


# --- Sicht 4: Modul-Verdrahtung ACTIVE_IN_LOOP vs ZERO_EFFECT --------------

def _cockpit_ast_layer_modules(ast):
    layers = {}
    modules = ast.get("rust_controller_modules")
    if isinstance(modules, list):
        layers["rust_controller"] = [str(m.get("path")) for m in modules
                                     if isinstance(m, dict) and m.get("path")]
    crates = ast.get("bound_local_crates")
    if isinstance(crates, list):
        layers["bound_crates"] = [str(c.get("crate_name")) for c in crates
                                  if isinstance(c, dict) and c.get("crate_name")
                                  and c.get("bound_in_rust_controller")]
    movy = ast.get("movy_crates")
    if isinstance(movy, list):
        layers["movy_crates"] = [str(c.get("crate_name")) for c in movy
                                 if isinstance(c, dict) and c.get("crate_name")]
    py = []
    for key in ("python_core_workflow", "python_edge_memory", "python_quality_atlas"):
        entries = ast.get(key)
        if isinstance(entries, list):
            py.extend(str(m.get("path")) for m in entries if isinstance(m, dict) and m.get("path"))
    layers["python"] = py
    return layers


def _cockpit_runtime_active_set(ipc_dir=None):
    """Runtime heartbeat evidence: module names/paths with real invocations.

    Dateipraesenz allein ist KEINE Aktivitaet: nur Heartbeat-Eintraege mit
    echten Aufruf-/Ausgabefeldern zaehlen.
    """
    hb = _cockpit_json(_cockpit_ipc_file(COCKPIT_MODULE_HEARTBEATS_FILE, ipc_dir))
    if not isinstance(hb, dict):
        return None
    active = set()
    for key, entry in hb.items():
        if not isinstance(entry, dict):
            continue
        invocations = _cockpit_num(entry.get("invocations"))
        outputs = _cockpit_num(entry.get("outputs"))
        if (invocations is not None and invocations > 0) or (outputs is not None and outputs > 0):
            # Nur vollstaendige, normalisierte Modulpfade speichern; mehr-
            # deutige Kurzformen (z.B. Stamm "mod") werden NICHT global in
            # das aktive Set aufgenommen (Anti-FP: kein Aktivitaetsnachweis
            # fuer Module ohne eigenen Heartbeat).
            active.add(os.path.normpath(str(key)))
    return active


def get_cockpit_view4_lines(ast_index_path=None, ipc_dir=None):
    lines = []
    path = ast_index_path or _cockpit_repo_file(COCKPIT_AST_INDEX_RELPATH)
    ast = _cockpit_json(path)
    if ast is None:
        _cockpit_flag(lines, "shadow_cockpit_view_missing", {"view": "4"},
                       "Cockpit view 4 AST wiring index source missing")
        return lines
    active_set = _cockpit_runtime_active_set(ipc_dir)
    layers = _cockpit_ast_layer_modules(ast)
    call_edge_text = json.dumps(ast.get("call_edges") or [])
    # Kurzformen (Dateistaemme) nur bei nachweislich EINDEUTiger Zuordnung
    # akzeptieren: Ein Stamm wie "mod" darf nie mehrere Module gleichzeitig
    # als active_in_loop markieren (Anti-FP).
    stem_counts = {}
    active_stems = set()
    if active_set is not None:
        for layer_names in layers.values():
            for n in layer_names:
                st = os.path.basename(n)
                if "." in st:
                    st = st[: st.rfind(".")]
                stem_counts[st] = stem_counts.get(st, 0) + 1
        for key in active_set:
            st = os.path.basename(key)
            if "." in st:
                st = st[: st.rfind(".")]
            active_stems.add(st)
    for layer, names in layers.items():
        counts = {"active_in_loop": 0, "zero_effect": 0, "unreferenced": 0}
        for name in names:
            stem = os.path.basename(name)
            if "." in stem:
                stem = stem[: stem.rfind(".")]
            is_active = False
            if active_set is not None:
                if os.path.normpath(name) in active_set:
                    is_active = True
                elif stem in active_stems and stem_counts.get(stem, 0) == 1:
                    is_active = True
            if is_active:
                status = "active_in_loop"
            elif name in call_edge_text or stem in call_edge_text:
                status = "zero_effect"
            else:
                status = "unreferenced"
            counts[status] += 1
            _cockpit_flag(lines, "shadow_cockpit_module_wiring_status",
                          {"layer": layer, "module": name, "status": status},
                          "Module wiring status (runtime heartbeat evidence required for active)")
        _cockpit_out(lines, "shadow_cockpit_modules_total", float(len(names)), {"layer": layer},
                     "Declared modules in AST index for layer " + layer, "gauge")
        for status, metric in (
            ("active_in_loop", "shadow_cockpit_modules_active_in_loop"),
            ("zero_effect", "shadow_cockpit_modules_zero_effect"),
            ("unreferenced", "shadow_cockpit_modules_unreferenced"),
        ):
            _cockpit_out(lines, metric, float(counts[status]), {"layer": layer},
                         "Modules with status " + status + " for layer " + layer, "gauge")
    if active_set is None:
        _cockpit_flag(lines, "shadow_cockpit_view_missing", {"view": "4-heartbeats"},
                       "Cockpit view 4 runtime heartbeats source missing (no active_in_loop claim)")
    return lines


# --- Sicht 5: E1/E2/E3 4-Zeugen-Evidenz-Trichter ----------------------------

def get_cockpit_view5_lines(ipc_dir=None):
    lines = []
    funnel = _cockpit_json(_cockpit_ipc_file(COCKPIT_EVIDENCE_FUNNEL_FILE, ipc_dir))
    if funnel is None:
        _cockpit_flag(lines, "shadow_cockpit_view_missing", {"view": "5"},
                       "Cockpit view 5 evidence funnel source missing (no E1/E2/E3 claim)")
        return lines
    totals = funnel.get("totals") if isinstance(funnel.get("totals"), dict) else funnel
    clusters = funnel.get("clusters") if isinstance(funnel.get("clusters"), dict) else {}
    scopes = [(None, totals)] + sorted(clusters.items())
    for cluster, fields in scopes:
        if not isinstance(fields, dict):
            continue
        labels = {"cluster": cluster} if cluster else None
        for field in COCKPIT_EVIDENCE_FUNNEL_FIELDS:
            metric = "shadow_cockpit_" + field
            mtype = "counter" if (field.endswith("_total") or field.endswith("_passed")) else "gauge"
            _cockpit_out(lines, metric, _cockpit_num(fields.get(field)), labels,
                         "Cockpit view 5 evidence funnel field " + field + " (only measured values)", mtype)
    return lines


def _cockpit_dedupe_help_type(lines):
    """HELP/TYPE je Metrikfamilie nur einmal (Prometheus-Textformat-Vertrag).

    HELP- und TYPE-Deklarationen werden getrennt dedupliziert (Schluessel
    ist (Deklarationsart, Metrikname)), damit die zugehoerige TYPE-Zeile
    nicht fälschlich entfernt wird und Familien typisiert bleiben.
    """
    seen = set()
    out = []
    for line in lines:
        if line.startswith("# HELP ") or line.startswith("# TYPE "):
            parts = line.split(" ", 3)
            key = (parts[1], parts[2])
            if key in seen:
                continue
            seen.add(key)
        out.append(line)
    return out


def get_cockpit_metrics_lines(registry_path=None, ipc_dir=None, memory_dir=None,
                              ast_index_path=None):
    """Alle 5 Cockpit-Sichten als Prometheus-Zeilen (strikte Null-Semantik)."""
    lines = []
    lines.extend(get_cockpit_view1_lines(registry_path=registry_path, ipc_dir=ipc_dir))
    lines.extend(get_cockpit_view2_lines(ipc_dir=ipc_dir))
    lines.extend(get_cockpit_view3_lines(ipc_dir=ipc_dir, memory_dir=memory_dir))
    lines.extend(get_cockpit_view4_lines(ast_index_path=ast_index_path, ipc_dir=ipc_dir))
    lines.extend(get_cockpit_view5_lines(ipc_dir=ipc_dir))
    return _cockpit_dedupe_help_type(lines)


def get_metrics_text():
    output = []

    # 0. Host Memory
    output.append("# HELP shadow_ram_used_bytes Total RAM used on Master VM in bytes")
    output.append("# TYPE shadow_ram_used_bytes gauge")
    output.append(f"shadow_ram_used_bytes {get_ram_used_bytes()}")

    # 1. FRAMEWORK 1: Movy v0.0.4 Telemetry
    movy_view = _collect_movy_metrics_view()
    movy_stats = movy_view["stats"]
    output.extend(movy_view["lines"])

    # 2. FRAMEWORK 2: PARALLAX & sui-fork-real (:9002 & :9005)
    output.append("# HELP shadow_sui_fork_real_up sui-fork-real RPC server status (1=up, 0=down)")
    output.append("# TYPE shadow_sui_fork_real_up gauge")
    output.append("# HELP shadow_sui_fork_ssd_bytes Bytes used by sui-fork RocksDB rpc_store on SSD")
    output.append("# TYPE shadow_sui_fork_ssd_bytes gauge")

    up_9002 = check_socket("127.0.0.1", 9002)
    up_9005 = check_socket("127.0.0.1", 9005)
    bytes_9002 = get_dir_size_cached("/mnt/disks/shadow-data/sui_fork_data/rpc_store") or get_dir_size_cached(os.path.join(BASE_DIR, "sui_fork_data/rpc_store"))
    bytes_9005 = get_dir_size_cached("/mnt/disks/shadow-data/sui_fork_data_341905794/rpc_store") or get_dir_size_cached(os.path.join(BASE_DIR, "sui_fork_data_341905794/rpc_store"))

    # The configured fork height is independent of socket liveness.
    raw_checkpoint = os.environ.get("SHADOW_PARALLAX_CHECKPOINT", "").strip()
    checkpoint_9002 = 341905794
    if re.fullmatch(r"[0-9]{1,20}", raw_checkpoint):
        height = int(raw_checkpoint)
        if height < 1 << 64:
            checkpoint_9002 = height
    output.append(f'shadow_sui_fork_real_up{{port="9002",checkpoint="{checkpoint_9002}"}} {up_9002}')
    output.append(f'shadow_sui_fork_real_up{{port="9005",checkpoint="341905794"}} {up_9005}')
    output.append(f'shadow_sui_fork_ssd_bytes{{dir="sui_fork_data"}} {bytes_9002}')
    output.append(f'shadow_sui_fork_ssd_bytes{{dir="sui_fork_data_341905794"}} {bytes_9005}')

    # 3. FRAMEWORK 3: Dual-Solver cvc5/Z3 SMT Racer
    output.append("# HELP shadow_dual_solver_racer_up Dual solver racing process status (1=up, 0=down)")
    output.append("# TYPE shadow_dual_solver_racer_up gauge")
    output.append("# HELP shadow_dual_solver_total_races Total races executed between cvc5 and Z3")
    output.append("# TYPE shadow_dual_solver_total_races counter")
    output.append("# HELP shadow_dual_solver_sat_count Total SAT results found")
    output.append("# TYPE shadow_dual_solver_sat_count counter")
    output.append("# HELP shadow_dual_solver_cvc5_wins Total race wins by cvc5")
    output.append("# TYPE shadow_dual_solver_cvc5_wins counter")
    output.append("# HELP shadow_dual_solver_z3_wins Total race wins by Z3")
    output.append("# TYPE shadow_dual_solver_z3_wins counter")

    racer_data = {}
    if os.path.exists(SOLVER_METRICS):
        try:
            with open(SOLVER_METRICS, "r", encoding="utf-8") as smf:
                racer_data = json.load(smf)
        except Exception:
            pass

    # The solver probe is independent of the native Movy procfs snapshot.
    try:
        ps_out = subprocess.check_output(["ps", "-eo", "cmd"], text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        ps_out = None
    racer_running = (float("nan") if ps_out is None else
                     int(any(name in ps_out for name in
                             ("real_dual_solver_smt_racer.py", "z3 ", "cvc5 "))))
    output.append(f"shadow_dual_solver_racer_up {fmt_val(racer_running)}")
    output.append(f"shadow_dual_solver_total_races {int(racer_data.get('total_races', 0) or 0)}")
    output.append(f"shadow_dual_solver_sat_count {int(racer_data.get('sat_count', 0) or 0)}")
    output.append(f"shadow_dual_solver_cvc5_wins {int(racer_data.get('cvc5_wins', 0) or 0)}")
    output.append(f"shadow_dual_solver_z3_wins {int(racer_data.get('z3_wins', 0) or 0)}")

    # 4. FRAMEWORK 4: Asymptotic sui-prover & Certora CVLM (Real CLI probes)
    output.append("# HELP shadow_sui_prover_status Status of sui-prover binary probe (1=ok, 0=unavailable)")
    output.append("# TYPE shadow_sui_prover_status gauge")
    output.append("# HELP shadow_sui_prover_verified_specs Verified specs/runs observed in telemetry and spec packages")
    output.append("# TYPE shadow_sui_prover_verified_specs counter")
    output.append("# HELP shadow_certora_cvlm_status Status of Certora CVLM CLI probe (1=ok, 0=unavailable)")
    output.append("# TYPE shadow_certora_cvlm_status gauge")
    output.append("# HELP shadow_certora_cvlm_asserts_total Total CVLM assertions in target models")
    output.append("# TYPE shadow_certora_cvlm_asserts_total counter")

    prover_up = probe_cli_ok(["sui-prover", "--version"])
    prover_cnt = cached_call("prover:specs", 60.0, count_sui_prover_verified_specs, 0)
    cvlm_up = probe_cvlm_available()
    cvlm_cnt = cached_call("cvlm:asserts", 60.0, count_cvlm_asserts, 0)

    output.append(f"shadow_sui_prover_status {prover_up}")
    output.append(f"shadow_sui_prover_verified_specs {prover_cnt}")
    output.append(f"shadow_certora_cvlm_status {cvlm_up}")
    output.append(f"shadow_certora_cvlm_asserts_total {cvlm_cnt}")

    # 5. FRAMEWORK 5: Revela & Skry Datalog (Real CLI probes)
    output.append("# HELP shadow_revela_status Status of Revela decompiler CLI probe (1=ok, 0=unavailable)")
    output.append("# TYPE shadow_revela_status gauge")
    output.append("# HELP shadow_revela_decompiled_files Total Move source files in Revela/target dirs")
    output.append("# TYPE shadow_revela_decompiled_files counter")
    output.append("# HELP shadow_skry_status Status of Skry Datalog CLI probe (1=ok, 0=unavailable)")
    output.append("# TYPE shadow_skry_status gauge")
    output.append("# HELP shadow_skry_datalog_rules_evaluated Total files in Skry Datalog analyzer workspace")
    output.append("# TYPE shadow_skry_datalog_rules_evaluated counter")

    revela_up = probe_cli_ok(["revela", "--version"])
    rev_cnt = cached_call("revela:files", 60.0, count_revela_target_files, 0)
    skry_up = probe_cli_ok(["skry", "--help"])
    skry_cnt = cached_call("skry:files", 60.0, count_skry_files, 0)

    output.append(f"shadow_revela_status {revela_up}")
    output.append(f"shadow_revela_decompiled_files {rev_cnt}")
    output.append(f"shadow_skry_status {skry_up}")
    output.append(f"shadow_skry_datalog_rules_evaluated {skry_cnt}")

    # 5b. FRAMEWORK 5b: Knowdit & MoveScanner (Real CLI probes)
    output.append("# HELP shadow_knowdit_status Status of Knowdit Sui Move graph parser CLI probe (1=ok, 0=unavailable)")
    output.append("# TYPE shadow_knowdit_status gauge")
    output.append("# HELP shadow_movescanner_status Status of MoveScanner CLI probe (1=ok, 0=unavailable)")
    output.append("# TYPE shadow_movescanner_status gauge")

    knowdit_up = 1 if (probe_cli_ok(["knowdit", "--help"]) == 1 or probe_cli_ok(["knowdit-parser", "--help"]) == 1) else 0
    movescanner_up = probe_cli_ok(["move-scanner", "--help"])
    output.append(f"shadow_knowdit_status {knowdit_up}")
    output.append(f"shadow_movescanner_status {movescanner_up}")

    # 6. FRAMEWORK 6: Cognee Memory & Anti-FP Feedback (Read-Only SQLite)
    output.append("# HELP shadow_cognee_tracked_patterns Total domain patterns tracked in Cognee memory")
    output.append("# TYPE shadow_cognee_tracked_patterns gauge")
    output.append("# HELP shadow_cognee_demoted_fp Total false-positive patterns demoted by Cognee penalties")
    output.append("# TYPE shadow_cognee_demoted_fp gauge")

    cognee_patterns, cognee_penalties = 0, 0
    if os.path.exists(SOPHIA_DB):
        sconn = None
        try:
            sconn = open_sqlite_ro(SOPHIA_DB)
            sc = sconn.cursor()
            sc.execute("SELECT count(*) FROM domain_patterns")
            cognee_patterns = int(sc.fetchone()[0])
            sc.execute("SELECT count(*) FROM cognee_fp_penalties")
            cognee_penalties = int(sc.fetchone()[0])
        except Exception:
            pass
        finally:
            if sconn is not None:
                try:
                    sconn.close()
                except Exception:
                    pass
    output.append(f"shadow_cognee_tracked_patterns {cognee_patterns}")
    output.append(f"shadow_cognee_demoted_fp {cognee_penalties}")

    # 7. FRAMEWORK 7: Sophia III Episodic Memory (Read-Only SQLite)
    output.append("# HELP shadow_sophia_memory_status Status of Sophia III 5-tier memory")
    output.append("# TYPE shadow_sophia_memory_status gauge")
    output.append("# HELP shadow_sophia_episodes_total Total episodes recorded in Sophia episodic DB")
    output.append("# TYPE shadow_sophia_episodes_total counter")
    output.append("# HELP shadow_sophia_verified_findings_total Total verified findings in Sophia DB")
    output.append("# TYPE shadow_sophia_verified_findings_total counter")
    output.append("# HELP shadow_sophia_multi_defect_combinations Total multi-defect combinations evaluated")
    output.append("# TYPE shadow_sophia_multi_defect_combinations counter")

    sophia_episodes, sophia_defects, sophia_findings = 0, 0, 0
    sophia_ok = 0
    if os.path.exists(SOPHIA_DB):
        sconn = None
        try:
            sconn = open_sqlite_ro(SOPHIA_DB)
            sc = sconn.cursor()
            sc.execute("SELECT count(*) FROM sophia_episodes")
            sophia_episodes = int(sc.fetchone()[0])
            sc.execute("SELECT count(*) FROM multi_defect_combinations")
            sophia_defects = int(sc.fetchone()[0])
            sc.execute("SELECT count(*) FROM verified_findings_v4")
            sophia_findings = int(sc.fetchone()[0])
            sophia_ok = 1
        except Exception:
            pass
        finally:
            if sconn is not None:
                try:
                    sconn.close()
                except Exception:
                    pass

    output.append(f"shadow_sophia_memory_status {sophia_ok}")
    output.append(f"shadow_sophia_episodes_total {sophia_episodes}")
    output.append(f"shadow_sophia_verified_findings_total {sophia_findings}")
    output.append(f"shadow_sophia_multi_defect_combinations {sophia_defects}")

    # 8. FRAMEWORK 8: SQLite Graph Mirror, Kùzu L2 & Neo4j L3 Dual-Graph (:7687 live Bolt probe)
    output.append("# HELP shadow_neo4j_up Neo4j Bolt port 7687 reachability (1=up, 0=down)")
    output.append("# TYPE shadow_neo4j_up gauge")
    output.append("# HELP shadow_kuzu_l2_status Kùzu L2 embedded database file presence status")
    output.append("# TYPE shadow_kuzu_l2_status gauge")
    output.append("# HELP sqlite_graph_nodes Rows in SOPHIA_DB graph_nodes SQLite mirror; not Kuzu L2; zero on unavailable or failed read")
    output.append("# TYPE sqlite_graph_nodes gauge")
    output.append("# HELP sqlite_graph_edges Rows in SOPHIA_DB graph_edges SQLite mirror; not Kuzu L2; zero on unavailable or failed read")
    output.append("# TYPE sqlite_graph_edges gauge")
    output.append("# HELP sqlite_unified_cfg_nodes Total CFG nodes in shadow_unified_graph SQLite; not Kuzu L2")
    output.append("# TYPE sqlite_unified_cfg_nodes gauge")
    output.append("# HELP sqlite_unified_cfg_edges Total CFG call edges in shadow_unified_graph SQLite; not Kuzu L2")
    output.append("# TYPE sqlite_unified_cfg_edges gauge")
    output.append("# HELP shadow_kuzu_cfg_nodes Deprecated alias of sqlite_unified_cfg_nodes; shadow_unified_graph SQLite CFG mirror, not Kuzu L2")
    output.append("# TYPE shadow_kuzu_cfg_nodes gauge")
    output.append("# HELP shadow_kuzu_cfg_edges Deprecated alias of sqlite_unified_cfg_edges; shadow_unified_graph SQLite CFG mirror, not Kuzu L2")
    output.append("# TYPE shadow_kuzu_cfg_edges gauge")
    output.append("# HELP neo4j_dual_graph_nodes Neo4j nodes labeled DualGraphNode only; not all database nodes; zero on unavailable or failed read")
    output.append("# TYPE neo4j_dual_graph_nodes gauge")
    output.append("# HELP neo4j_relationships All directed Neo4j relationships; not restricted to verified or DualGraph entities; zero on unavailable or failed read")
    output.append("# TYPE neo4j_relationships gauge")
    output.append("# HELP shadow_neo4j_nodes_total Total nodes across all labels in live Neo4j L3 Master (omitted if unreachable)")
    output.append("# TYPE shadow_neo4j_nodes_total gauge")
    output.append("# HELP shadow_neo4j_dual_graph_nodes Neo4j DualGraphNode label-subset count (omitted if unreachable)")
    output.append("# TYPE shadow_neo4j_dual_graph_nodes gauge")
    output.append("# HELP shadow_neo4j_relationships_total Total relationships in live Neo4j L3 Master (omitted if unreachable)")
    output.append("# TYPE shadow_neo4j_relationships_total gauge")

    neo4j_up = check_socket("127.0.0.1", 7687)
    kuzu_up = 1 if (os.path.exists(KUZU_DIR) and (os.path.isdir(KUZU_DIR) or os.path.getsize(KUZU_DIR) > 0)) else 0
    output.append(f"shadow_neo4j_up {neo4j_up}")
    output.append(f"shadow_kuzu_l2_status {kuzu_up}")

    sqlite_graph_nodes, sqlite_graph_edges = 0, 0
    if os.path.exists(SOPHIA_DB):
        sconn = None
        try:
            sconn = open_sqlite_ro(SOPHIA_DB)
            gn_row, ge_row = sconn.execute(
                "SELECT (SELECT count(*) FROM graph_nodes), (SELECT count(*) FROM graph_edges)"
            ).fetchone()
            sqlite_graph_nodes = int(gn_row)
            sqlite_graph_edges = int(ge_row)
        except Exception:
            sqlite_graph_nodes, sqlite_graph_edges = 0, 0
        finally:
            if sconn is not None:
                try:
                    sconn.close()
                except Exception:
                    pass

    contracts_cnt, funcs_cnt, calls_cnt, structs_cnt = 0, 0, 0, 0
    unified_cfg_source_found = False
    if os.path.exists(SHADOW_UNIFIED_SQLITE):
        conn = None
        try:
            conn = open_sqlite_ro(SHADOW_UNIFIED_SQLITE)
            c = conn.cursor()
            c.execute("SELECT count(*) FROM contract")
            contracts_cnt = int(c.fetchone()[0])
            c.execute("SELECT count(*) FROM function")
            funcs_cnt = int(c.fetchone()[0])
            c.execute("SELECT count(*) FROM function_call")
            calls_cnt = int(c.fetchone()[0])
            c.execute("SELECT count(*) FROM move_struct")
            structs_cnt = int(c.fetchone()[0])
            unified_cfg_source_found = True
        except Exception:
            pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    unified_cfg_nodes = contracts_cnt + funcs_cnt + structs_cnt
    if unified_cfg_nodes == 0:
        cand_mem_dirs = [
            "/srv/shadow/prod/data/memory",
            os.path.join(os.environ.get("SHADOW_DATA_ROOT", ""), "data", "memory"),
            os.path.join(VM_SHADOW_DIR, "data", "memory"),
            str(LOCAL_MEMORY_DIR),
        ]
        for md in cand_mem_dirs:
            if not md or not os.path.isdir(md):
                continue
            cpg_summary_path = os.path.join(md, "kuzu_l2_summary.json")
            cpg_db_path = os.path.join(md, "kuzu_cpg.db")
            if os.path.exists(cpg_summary_path):
                try:
                    with open(cpg_summary_path, "r", encoding="utf-8") as csf:
                        cdata = json.load(csf)
                    tbls = cdata.get("counts", {}).get("by_table", {})
                    cfg_blocks = int(tbls.get("CfgBlock") or 0)
                    funcs = int(tbls.get("FunctionNode") or tbls.get("CpgNode") or 0)
                    structs = int(tbls.get("StructNode") or 0)
                    calls_cnt = int(tbls.get("CALLS") or tbls.get("CFG_NEXT") or tbls.get("CALLS_CPG") or 0)
                    if cfg_blocks > 0 or funcs > 0:
                        unified_cfg_nodes = cfg_blocks + funcs + structs
                        unified_cfg_source_found = True
                        break
                except Exception:
                    pass
            if os.path.exists(cpg_db_path):
                try:
                    import kuzu
                    _kdb = kuzu.Database(cpg_db_path, read_only=True)
                    _kconn = kuzu.Connection(_kdb)
                    _res_n = _kconn.execute("MATCH (c:CpgNode) RETURN count(c) AS cnt;").get_as_df()
                    funcs = int(_res_n["cnt"][0])
                    try:
                        _res_b = _kconn.execute("MATCH (b:CfgBlock) RETURN count(b) AS cnt;").get_as_df()
                        cfg_blocks = int(_res_b["cnt"][0])
                    except Exception:
                        cfg_blocks = 0
                    try:
                        _res_e = _kconn.execute("MATCH ()-[r:CFG_NEXT]->() RETURN count(r) AS cnt;").get_as_df()
                        calls_cnt = int(_res_e["cnt"][0])
                    except Exception:
                        pass
                    if cfg_blocks > 0 or funcs > 0:
                        unified_cfg_nodes = cfg_blocks + funcs
                        unified_cfg_source_found = True
                        del _kconn
                        del _kdb
                        break
                    del _kconn
                    del _kdb
                except Exception:
                    pass
    neo4j_nodes, neo4j_rels, neo4j_dual_nodes = probe_neo4j_metrics()
    output.append(f"sqlite_graph_nodes {sqlite_graph_nodes}")
    output.append(f"sqlite_graph_edges {sqlite_graph_edges}")
    # PKG-148 Track 05: missing != measured_zero — without any readable source these
    # mirror metrics stay NaN (missing), never a fabricated 0.
    unified_cfg_nodes_val = fmt_val(unified_cfg_nodes if unified_cfg_source_found else math.nan)
    unified_cfg_edges_val = fmt_val(calls_cnt if unified_cfg_source_found else math.nan)
    output.append(f"sqlite_unified_cfg_nodes {unified_cfg_nodes_val}")
    output.append(f"sqlite_unified_cfg_edges {unified_cfg_edges_val}")
    output.append(f"shadow_kuzu_cfg_nodes {unified_cfg_nodes_val}")
    output.append(f"shadow_kuzu_cfg_edges {unified_cfg_edges_val}")
    output.append(f"neo4j_dual_graph_nodes {0 if neo4j_dual_nodes is None else neo4j_dual_nodes}")
    output.append(f"neo4j_relationships {0 if neo4j_rels is None else neo4j_rels}")
    output.append(f"shadow_neo4j_nodes_total {fmt_val(neo4j_nodes)}")
    output.append(f"shadow_neo4j_dual_graph_nodes {fmt_val(neo4j_dual_nodes)}")
    output.append(f"shadow_neo4j_relationships_total {fmt_val(neo4j_rels)}")

    # 8b. LadybugDB lock-free metrics: missing samples are omitted, never zero-filled.
    lbug = probe_lbug_metrics()
    _append_lbug_metrics(output, lbug)

    # 8c. PKG-150 unified math + explicit Ladybug AST/CPG/extension telemetry.
    _append_multi_graph_feedback_metrics(output)

    # 8d. PKG-148 Track 05: FalkorDB honest provisioning status hook (expected 6.2.1).
    falkor = probe_falkordb_status()
    _falkor_status_code = {
        "NOT_PROVISIONED": 0,
        "INSTALLED_NOT_RUNNING": 1,
        "REACHABLE_VERSION_UNVERIFIED": 2,
        "VERSION_MISMATCH": 3,
        "PROVISIONED_VERSION_OK": 4,
    }
    output.append("# HELP shadow_falkordb_status FalkorDB honest status: 0=NOT_PROVISIONED, 1=INSTALLED_NOT_RUNNING, 2=REACHABLE_VERSION_UNVERIFIED, 3=VERSION_MISMATCH, 4=PROVISIONED_VERSION_OK (expected 6.2.1; NOT_PROVISIONED is honest, not an error)")
    output.append("# TYPE shadow_falkordb_status gauge")
    output.append(f"shadow_falkordb_status {_falkor_status_code.get(falkor['status'], 2)}")

    # 9. FRAMEWORK 9: Graphnosis (.gai Engrams parsed dynamically)
    output.append("# HELP shadow_graphnosis_engrams_total Total Graphnosis nodes, edges, and assertions parsed from graphnosis.gai")
    output.append("# TYPE shadow_graphnosis_engrams_total gauge")
    output.append("# HELP shadow_graphnosis_bytes Total size of Graphnosis binary engram file")
    output.append("# TYPE shadow_graphnosis_bytes gauge")

    gai_elements, gai_bytes = 0, 0
    if os.path.exists(GRAPHNOSIS_GAI):
        try:
            gai_bytes = os.path.getsize(GRAPHNOSIS_GAI)
            with open(GRAPHNOSIS_GAI, "r", encoding="utf-8") as gf:
                gdata = json.load(gf)
            gai_elements = (
                len(gdata.get("nodes", {}))
                + len(gdata.get("edges", {}))
                + len(gdata.get("assertions", {}))
            )
        except Exception:
            gai_elements = 0
    output.append(f"shadow_graphnosis_engrams_total {gai_elements}")
    output.append(f"shadow_graphnosis_bytes {gai_bytes}")

    # 10. FRAMEWORK 10: Catalog & IPC (Real GCE Metadata REST probes cached 120s; 0 offline/on error)
    output.append("# HELP shadow_bigquery_vectors_synced BigQuery rows confirmed via authenticated REST probe (0 when unreachable)")
    output.append("# TYPE shadow_bigquery_vectors_synced gauge")
    output.append("# HELP shadow_spanner_docs_indexed Spanner GraphNode + DocIndex rows confirmed via REST probe (0 when unreachable)")
    output.append("# TYPE shadow_spanner_docs_indexed gauge")
    output.append("# HELP shadow_bridge_harvested_seeds_total Harvested bridge seeds in /dev/shm")
    output.append("# TYPE shadow_bridge_harvested_seeds_total gauge")
    output.append("# HELP shadow_preserved_pocs_total Total preserved PoCs in immutable catalog")
    output.append("# TYPE shadow_preserved_pocs_total counter")

    bridge_seeds = 0
    if os.path.exists(BRIDGE_JSON):
        try:
            with open(BRIDGE_JSON, "r", encoding="utf-8") as bf:
                bdata = json.load(bf)
            bridge_seeds = int(bdata.get("bridged_seeds_count", bdata.get("crashes_harvested_count", 0)) or 0)
        except Exception:
            pass

    poc_count = 0
    if os.path.exists(POC_CATALOG):
        try:
            with open(POC_CATALOG, "r", encoding="utf-8") as pf:
                pdata = json.load(pf)
            poc_count = len(pdata) if isinstance(pdata, list) else len(pdata.get("pocs", []))
        except Exception:
            pass

    def _gce_access_token():
        req = urllib.request.Request(
            "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
            headers={"Metadata-Flavor": "Google"},
        )
        with urllib.request.urlopen(req, timeout=1.2) as resp:
            return json.loads(resp.read().decode("utf-8")).get("access_token", "")

    def _probe_bq_verified_count():
        tok = _gce_access_token()
        if not tok:
            return 0
        gcp = _resolve_gcp_targets()
        project_id = gcp["project_id"]
        region = gcp["region"]
        dataset = gcp["dataset"]
        payload = json.dumps({
            "query": f"SELECT COUNT(*) AS cnt FROM `{project_id}.{dataset}.verified_invariants`",
            "useLegacySql": False,
            "location": region,
            "maxResults": 1,
        }).encode("utf-8")
        req = urllib.request.Request(
            f"https://bigquery.googleapis.com/bigquery/v2/projects/{project_id}/queries",
            data=payload,
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        rows = data.get("rows") or []
        return int(rows[0]["f"][0]["v"]) if rows else 0

    def _probe_spanner_indexed_count():
        tok = _gce_access_token()
        if not tok:
            return 0
        gcp = _resolve_gcp_targets()
        db_path = f"projects/{gcp['project_id']}/instances/shadow-spanner-free/databases/shadow_graph_from_513712"
        headers = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}
        sess_req = urllib.request.Request(
            f"https://spanner.googleapis.com/v1/{db_path}/sessions",
            data=b"{}",
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(sess_req, timeout=4.0) as resp:
            sess_name = json.loads(resp.read().decode("utf-8"))["name"]
        try:
            sql_req = urllib.request.Request(
                f"https://spanner.googleapis.com/v1/{sess_name}:executeSql",
                data=json.dumps({
                    "sql": "SELECT (SELECT COUNT(*) FROM GraphNode) + (SELECT COUNT(*) FROM ShadowDocumentationIndex)",
                    "transaction": {"singleUse": {"readOnly": {"strong": True}}},
                }).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(sql_req, timeout=4.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            rows = data.get("rows") or []
            return int(rows[0][0]) if rows else 0
        finally:
            try:
                del_req = urllib.request.Request(
                    f"https://spanner.googleapis.com/v1/{sess_name}",
                    headers={"Authorization": f"Bearer {tok}"},
                    method="DELETE",
                )
                urllib.request.urlopen(del_req, timeout=2.0).close()
            except Exception:
                pass

    bq_vectors_synced = cached_call("gcp:bq_verified_count", 120.0, _probe_bq_verified_count, 0)
    spanner_docs_indexed = cached_call("gcp:spanner_indexed_count", 120.0, _probe_spanner_indexed_count, 0)

    output.append(f"shadow_bigquery_vectors_synced {bq_vectors_synced}")
    output.append(f"shadow_spanner_docs_indexed {spanner_docs_indexed}")
    output.append(f"shadow_bridge_harvested_seeds_total {bridge_seeds}")
    output.append(f"shadow_preserved_pocs_total {poc_count}")

    # 11. GMP / OTLP Low-Cardinality Metrics (NO session_id / run_id / seed labels)
    output.append("# HELP shadow_shm_free_bytes Available free bytes in /dev/shm tmpfs")
    output.append("# TYPE shadow_shm_free_bytes gauge")

    try:
        st_shm = os.statvfs(SHM_DIR)
        shm_free = st_shm.f_bavail * st_shm.f_frsize
    except Exception:
        shm_free = 0
    output.append(f"shadow_shm_free_bytes {shm_free}")

    # 12. Per-Arm UCB1 Bandit Telemetry & Gate Rejections (F-23)
    output.append("# HELP shadow_ucb1_arm_pulls Discounted pulls per UCB1 arm from telemetry/SQLite")
    output.append("# TYPE shadow_ucb1_arm_pulls gauge")
    output.append("# HELP shadow_ucb1_arm_reward_ema Empirical mean reward (EMA) per UCB1 arm")
    output.append("# TYPE shadow_ucb1_arm_reward_ema gauge")
    output.append("# HELP shadow_ucb1_arm_penalty Cognee/UCB1 penalty offset per arm")
    output.append("# TYPE shadow_ucb1_arm_penalty gauge")
    output.append("# HELP shadow_ucb1_arm_runs_total Deduplicated execution attempts per UCB1 arm")
    output.append("# TYPE shadow_ucb1_arm_runs_total counter")
    output.append("# HELP shadow_ucb1_arm_errors_total Technical execution errors excluding timeouts per UCB1 arm")
    output.append("# TYPE shadow_ucb1_arm_errors_total counter")
    output.append("# HELP shadow_ucb1_arm_timeouts_total Bounded execution timeouts per UCB1 arm")
    output.append("# TYPE shadow_ucb1_arm_timeouts_total counter")
    ucb1_arms = get_ucb1_arm_metrics()
    arm_executions = get_arm_execution_metrics()
    for arm in sorted(ucb1_arms):
        m = ucb1_arms[arm]
        arm_lbl = _prom_escape_label(arm)
        output.append(f'shadow_ucb1_arm_pulls{{arm="{arm_lbl}"}} {fmt_val(m["pulls"])}')
        output.append(f'shadow_ucb1_arm_reward_ema{{arm="{arm_lbl}"}} {fmt_val(m["reward_ema"])}')
        output.append(f'shadow_ucb1_arm_penalty{{arm="{arm_lbl}"}} {fmt_val(m["penalty"])}')
    for arm in sorted(arm_executions):
        arm_lbl = _prom_escape_label(arm)
        counts = arm_executions[arm]
        output.append(f'shadow_ucb1_arm_runs_total{{arm="{arm_lbl}"}} {counts["runs"]}')
        output.append(f'shadow_ucb1_arm_errors_total{{arm="{arm_lbl}"}} {counts["errors"]}')
        output.append(f'shadow_ucb1_arm_timeouts_total{{arm="{arm_lbl}"}} {counts["timeouts"]}')

    output.append("# HELP shadow_gate_rejections_total Gate and Anti-FP rejections by gate and reason")
    output.append("# TYPE shadow_gate_rejections_total counter")
    gate_rejections = get_gate_rejection_metrics()
    for (gate, reason), count in sorted(gate_rejections.items()):
        g_lbl = _prom_escape_label(gate)
        r_lbl = _prom_escape_label(reason)
        output.append(f'shadow_gate_rejections_total{{gate="{g_lbl}",reason="{r_lbl}"}} {int(count)}')

    # 13. Consumer Fail-Closed, CPG Vector, Pyth F-D, Hydration F-C & Backlog Telemetry
    cp = get_consumer_pipeline_metrics()
    output.append("# HELP shadow_kuzu_read_fail_closed_targets Targets reporting fail-closed or degraded Kuzu read outcome")
    output.append("# TYPE shadow_kuzu_read_fail_closed_targets gauge")
    output.append(f'shadow_kuzu_read_fail_closed_targets {cp["kuzu_read_fail_closed_targets"]}')
    output.append("# HELP shadow_kuzu_read_healthy_targets Targets reporting complete Kuzu index reads")
    output.append("# TYPE shadow_kuzu_read_healthy_targets gauge")
    output.append(f'shadow_kuzu_read_healthy_targets {cp["kuzu_read_healthy_targets"]}')
    output.append("# HELP shadow_cpg_vector_boosted_targets Targets with active CPG vector boost factor > 1.0")
    output.append("# TYPE shadow_cpg_vector_boosted_targets gauge")
    output.append(f'shadow_cpg_vector_boosted_targets {cp["cpg_vector_boosted_targets"]}')
    output.append("# HELP shadow_oracle_mutation_generation_max Highest adaptive zero-crash oracle mutation generation")
    output.append("# TYPE shadow_oracle_mutation_generation_max gauge")
    output.append(f'shadow_oracle_mutation_generation_max {cp["oracle_mutation_generation_max"]}')
    output.append("# HELP shadow_pyth_usable_targets Targets with verified usable Pyth telemetry (strict F-D check)")
    output.append("# TYPE shadow_pyth_usable_targets gauge")
    output.append(f'shadow_pyth_usable_targets {cp["pyth_usable_targets"]}')
    output.append("# HELP shadow_pyth_unusable_targets Targets with missing, 401, or unverified Pyth telemetry")
    output.append("# TYPE shadow_pyth_unusable_targets gauge")
    output.append(f'shadow_pyth_unusable_targets {cp["pyth_unusable_targets"]}')
    output.append("# HELP shadow_grpc_hydration_valid_targets Targets with cryptographically verified grpc_hydration_receipt.json (F-C)")
    output.append("# TYPE shadow_grpc_hydration_valid_targets gauge")
    output.append(f'shadow_grpc_hydration_valid_targets {cp["grpc_hydration_valid_targets"]}')
    output.append("# HELP shadow_grpc_hydration_drift_targets Targets with invalid, relabeled, or zero-object hydration receipts")
    output.append("# TYPE shadow_grpc_hydration_drift_targets gauge")
    output.append(f'shadow_grpc_hydration_drift_targets {cp["grpc_hydration_drift_targets"]}')
    output.append("# HELP shadow_kuzu_l2_index_complete Whether a complete Kuzu L2 index projection matches its sibling corpus summary")
    output.append("# TYPE shadow_kuzu_l2_index_complete gauge")
    output.append(f'shadow_kuzu_l2_index_complete {cp["kuzu_l2_index_complete"]}')
    output.append("# HELP shadow_kuzu_cpg_vector_table_present Whether CpgVectorNode table is reported present in kuzu_cpg.db")
    output.append("# TYPE shadow_kuzu_cpg_vector_table_present gauge")
    output.append(f'shadow_kuzu_cpg_vector_table_present {cp["kuzu_cpg_vector_table_present"]}')
    output.append("# HELP shadow_kuzu_cpg_bq_vectors_persisted BigQuery/corpus defect vectors persisted into CpgVectorNode")
    output.append("# TYPE shadow_kuzu_cpg_bq_vectors_persisted gauge")
    output.append(f'shadow_kuzu_cpg_bq_vectors_persisted {cp["kuzu_cpg_bq_vectors_persisted"]}')
    output.append("# HELP shadow_cross_protocol_ptb_seeds_total Synthesized cross_protocol_ptb_*.json seed files in IPC seeds dir")
    output.append("# TYPE shadow_cross_protocol_ptb_seeds_total gauge")
    output.append(f'shadow_cross_protocol_ptb_seeds_total {cp["cross_protocol_ptb_seeds_total"]}')
    output.append("# HELP shadow_sync_delta_log_bytes Pending BigQuery sync_delta_log.jsonl backlog size in bytes")
    output.append("# TYPE shadow_sync_delta_log_bytes gauge")
    output.append(f'shadow_sync_delta_log_bytes {cp["sync_delta_log_bytes"]}')

    # 14. Zero-JSON IPC Streaming Dataflow Telemetry & Fresh Non-Calibration Findings
    output.append("# HELP shadow_ipc_stream_rows_per_sec Measured Zero-JSON IPC/DB streaming throughput in rows/sec")
    output.append("# TYPE shadow_ipc_stream_rows_per_sec gauge")
    output.append("# HELP shadow_ipc_stream_bytes_per_sec Measured Zero-JSON IPC/DB streaming throughput in bytes/sec")
    output.append("# TYPE shadow_ipc_stream_bytes_per_sec gauge")
    output.append("# HELP shadow_ipc_stream_p50_us Measured Zero-JSON IPC/DB median latency in microseconds")
    output.append("# TYPE shadow_ipc_stream_p50_us gauge")
    output.append("# HELP shadow_ipc_stream_p99_us Measured Zero-JSON IPC/DB p99 latency in microseconds")
    output.append("# TYPE shadow_ipc_stream_p99_us gauge")
    output.append("# HELP shadow_streaming_dataflow_throughput_mb_s Measured Arrow IPC / Zero-JSON dataflow throughput in MB/s")
    output.append("# TYPE shadow_streaming_dataflow_throughput_mb_s gauge")
    output.append("# HELP shadow_streaming_dataflow_rows_total Measured Arrow IPC / Zero-JSON dataflow rows transferred")
    output.append("# TYPE shadow_streaming_dataflow_rows_total gauge")
    output.append("# HELP shadow_fresh_live_findings_total Fresh non-calibration verified live findings (excludes DOM-CETUS-002 / DOM-NAVI-001)")
    output.append("# TYPE shadow_fresh_live_findings_total gauge")
    bus_sqlite = os.path.join(IPC_DIR, "shadow_ipc_bus.sqlite3")
    if os.path.isfile(bus_sqlite):
        bconn = None
        try:
            bconn = open_sqlite_ro(bus_sqlite)
            bcur = bconn.cursor()
            btbls = {r[0] for r in bcur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "ipc_stream_telemetry" in btbls:
                for sid, ch_nm, rps, bps, p50, p99 in bcur.execute(
                    "SELECT stream_id, channel_name, rows_per_sec, bytes_per_sec, p50_us, p99_us FROM ipc_stream_telemetry"
                ).fetchall():
                    sl = _prom_escape_label(str(sid))
                    cl = _prom_escape_label(str(ch_nm))
                    output.append(f'shadow_ipc_stream_rows_per_sec{{stream="{sl}",channel="{cl}"}} {fmt_val(rps)}')
                    output.append(f'shadow_ipc_stream_bytes_per_sec{{stream="{sl}",channel="{cl}"}} {fmt_val(bps)}')
                    if (sid, ch_nm) == LEGACY_ESTIMATED_STREAM:
                        continue  # No measured latency distribution for this stream.
                    output.append(f'shadow_ipc_stream_p50_us{{stream="{sl}",channel="{cl}"}} {fmt_val(p50)}')
                    output.append(f'shadow_ipc_stream_p99_us{{stream="{sl}",channel="{cl}"}} {fmt_val(p99)}')
            if "ipc_streaming_telemetry" in btbls:
                for st_name, backend_nm, rows_tr, mb_s in bcur.execute(
                    "SELECT stream_name, backend, rows_transferred, throughput_mb_s FROM ipc_streaming_telemetry"
                ).fetchall():
                    sn = _prom_escape_label(str(st_name))
                    bk = _prom_escape_label(str(backend_nm))
                    output.append(f'shadow_streaming_dataflow_throughput_mb_s{{stream="{sn}",backend="{bk}"}} {fmt_val(mb_s)}')
                    output.append(f'shadow_streaming_dataflow_rows_total{{stream="{sn}",backend="{bk}"}} {fmt_val(rows_tr)}')
            if "ipc_validation_queue" in btbls:
                output.append("# HELP shadow_ipc_validation_queue_jobs Total validation queue jobs grouped by status and evidence tier")
                output.append("# TYPE shadow_ipc_validation_queue_jobs gauge")
                for st_val, tier_val, cnt_val in bcur.execute(
                    "SELECT status, evidence_tier, COUNT(*) FROM ipc_validation_queue GROUP BY status, evidence_tier"
                ).fetchall():
                    stl = _prom_escape_label(str(st_val or "UNKNOWN"))
                    trl = _prom_escape_label(str(tier_val or "NONE"))
                    output.append(f'shadow_ipc_validation_queue_jobs{{status="{stl}",tier="{trl}"}} {int(cnt_val)}')
            if "ipc_smt_witnesses" in btbls:
                output.append("# HELP shadow_ipc_grounded_smt_witnesses_total Grounded SAT witnesses in ipc_smt_witnesses grouped by solver")
                output.append("# TYPE shadow_ipc_grounded_smt_witnesses_total gauge")
                for slv_val, cnt_val in bcur.execute(
                    "SELECT solver_family, COUNT(*) FROM ipc_smt_witnesses WHERE sat_status='SAT' GROUP BY solver_family"
                ).fetchall():
                    slvl = _prom_escape_label(str(slv_val or "unknown"))
                    output.append(f'shadow_ipc_grounded_smt_witnesses_total{{solver="{slvl}"}} {int(cnt_val)}')
        except Exception:
            pass
        finally:
            if bconn is not None:
                try:
                    bconn.close()
                except Exception:
                    pass

    _calib_tokens = (
        "DOM-CETUS-002",
        "DOM-NAVI-001",
        "DOM-CETUS-SHLW-001",
        "DOM-MOVE-VERIF-CFG-002",
        "CALIB-",
        "_VULN_V1",
    )
    fresh_live_keys = set()
    ledger_candidates = [
        os.path.join(VM_SHADOW_DIR, "data", "memory", "verified_findings_ledger.jsonl"),
        os.path.join(BASE_DIR, "data", "memory", "verified_findings_ledger.jsonl"),
        os.path.join(IPC_DIR, "verified_findings_ledger.jsonl"),
    ]
    for lpath in ledger_candidates:
        if not os.path.isfile(lpath):
            continue
        try:
            with open(lpath, "r", encoding="utf-8", errors="ignore") as lf:
                for raw_line in lf:
                    if not raw_line.strip():
                        continue
                    try:
                        rec = _json_loads(raw_line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(rec, dict):
                        continue
                    if rec.get("simulated_or_mock") is True or rec.get("is_calibration") is True:
                        continue
                    blob = "|".join(
                        str(rec.get(k, ""))
                        for k in ("canonical_finding_key", "pattern_code", "pattern_id", "detector", "rule", "summary", "package_digest")
                    ).upper()
                    if any(tok in blob for tok in _calib_tokens):
                        continue
                    ck = str(rec.get("canonical_finding_key") or "").strip()
                    if ck:
                        fresh_live_keys.add(ck)
        except OSError:
            continue
    output.append(f"shadow_fresh_live_findings_total {len(fresh_live_keys)}")

    # 15. Live VM Dataflow & Pipeline Telemetry Gauges (strictly Read-Only via shadow_dataflow_analytics)
    dataflow_snap = get_dataflow_snapshot()
    sbf_meta = dataflow_snap.get("sbf") or {}
    bus_meta = dataflow_snap.get("ipc_bus") or {}
    ev_meta = dataflow_snap.get("evidence_counters") or {}
    ig_meta = dataflow_snap.get("ig_per_sec") or {}

    output.append("# HELP shadow_dataflow_sbf_valid Whether leontief_atlas_priors.sbf has a valid SHADOW_SBF_V1 header (1=valid, 0=invalid/missing)")
    output.append("# TYPE shadow_dataflow_sbf_valid gauge")
    output.append(f"shadow_dataflow_sbf_valid {1 if sbf_meta.get('magic_valid') else 0}")
    output.append("# HELP shadow_dataflow_sbf_rows Number of E1 prior rows reported in leontief_atlas_priors.sbf")
    output.append("# TYPE shadow_dataflow_sbf_rows gauge")
    output.append(f"shadow_dataflow_sbf_rows {int(sbf_meta.get('row_count') or 0)}")
    output.append("# HELP shadow_dataflow_ipc_streams_count Distinct IPC streams observed in shadow_ipc_bus.sqlite3")
    output.append("# TYPE shadow_dataflow_ipc_streams_count gauge")
    output.append(f"shadow_dataflow_ipc_streams_count {int(bus_meta.get('streams_count') or 0)}")
    output.append("# HELP shadow_dataflow_e1_hints_total Total E1 hints/priors across IPC queue and Leontief SBF/Arrow")
    output.append("# TYPE shadow_dataflow_e1_hints_total gauge")
    output.append(f"shadow_dataflow_e1_hints_total {int(ev_meta.get('e1_hints_total') or 0)}")
    output.append("# HELP shadow_dataflow_e2_verified_total Total E2 verified technical witnesses")
    output.append("# TYPE shadow_dataflow_e2_verified_total gauge")
    output.append(f"shadow_dataflow_e2_verified_total {int(ev_meta.get('e2_verified_total') or 0)}")
    output.append("# HELP shadow_dataflow_e3_replayed_total Total E3 replayed findings")
    output.append("# TYPE shadow_dataflow_e3_replayed_total gauge")
    output.append(f"shadow_dataflow_e3_replayed_total {int(ev_meta.get('e3_replayed_total') or 0)}")
    output.append("# HELP shadow_dataflow_ig_per_sec_latest Latest Information Gain per CPU second (IG/s)")
    output.append("# TYPE shadow_dataflow_ig_per_sec_latest gauge")
    output.append(f"shadow_dataflow_ig_per_sec_latest {fmt_val(float(ig_meta.get('latest') or 0.0))}")

    vm_meta = dataflow_snap.get("vm_resources") or {}
    kg_meta = dataflow_snap.get("knowledge_and_graphs") or {}
    stagnant_targets = sum(
        1
        for st in movy_stats.values()
        if int(st.get("executions", 0)) >= 1000
        and (int(st.get("abort_seeds", 0)) / max(1, int(st.get("executions", 0)))) > 0.95
        and int(st.get("coverage_hits", 0)) <= 5
    )
    domain_loaded_val = 1.0 if kg_meta.get("domain_pack_loaded") else 0.0

    output.append("# HELP shadow_vm_ram_avail_mb Available host RAM in MiB from /proc/meminfo (-1 if unavailable)")
    output.append("# TYPE shadow_vm_ram_avail_mb gauge")
    output.append(f"shadow_vm_ram_avail_mb {int(vm_meta.get('ram_avail_mb', -1))}")
    output.append("# HELP shadow_vm_swap_used_mb Used swap memory in MiB from /proc/meminfo (-1 if unavailable)")
    output.append("# TYPE shadow_vm_swap_used_mb gauge")
    output.append(f"shadow_vm_swap_used_mb {int(vm_meta.get('swap_used_mb', -1))}")
    output.append("# HELP shadow_vm_load_1m 1-minute host load average from /proc/loadavg (-1.0 if unavailable)")
    output.append("# TYPE shadow_vm_load_1m gauge")
    output.append(f"shadow_vm_load_1m {fmt_val(float(vm_meta.get('load_1m', -1.0)))}")
    output.append("# HELP shadow_vm_active_framework_procs Active native framework processes observed in procfs")
    output.append("# TYPE shadow_vm_active_framework_procs gauge")
    output.append(f"shadow_vm_active_framework_procs {int(vm_meta.get('active_framework_procs', 0))}")
    output.append("# HELP shadow_framework_stagnant_targets Targets with >=1000 executions, >95% aborts, and <=5 coverage hits")
    output.append("# TYPE shadow_framework_stagnant_targets gauge")
    output.append(f"shadow_framework_stagnant_targets {stagnant_targets}")
    output.append("# HELP shadow_strategy_pivots_total Total adaptive strategy pivot events recorded")
    output.append("# TYPE shadow_strategy_pivots_total counter")
    output.append(f"shadow_strategy_pivots_total {int(dataflow_snap.get('strategy_pivots_total', 0))}")
    output.append("# HELP shadow_domain_pack_loaded Whether data/knowledge/domain_live_pack.json is loaded (1.0=yes, 0.0=no)")
    output.append("# TYPE shadow_domain_pack_loaded gauge")
    output.append(f"shadow_domain_pack_loaded {domain_loaded_val}")

    # PKG161 Stage D: Fuenf-Sichten-Monitoring-Cockpit (missing/offline != measured_zero)
    output.extend(get_cockpit_metrics_lines())

    output.append("")

    ipc_root_real = os.path.realpath(IPC_DIR)
    for prom_name in ("recovery-campaigns.prom", "ops_watchdog.prom"):
        safe_name = os.path.basename(prom_name)
        prom_path = os.path.realpath(os.path.join(ipc_root_real, safe_name))
        if not prom_path.startswith(ipc_root_real + os.sep):
            continue
        try:
            with open(prom_path, encoding="utf-8") as prom_file:
                prom_text = prom_file.read().strip()
            if prom_text:
                output.append(prom_text)
        except FileNotFoundError:
            pass
        except Exception as exc:
            print(f"[!] Failed reading {prom_path}: {exc}", file=sys.stderr)
    return _join_prometheus_lines(output)


def get_dataflow_snapshot():
    """Return strictly read-only live dataflow & pipeline telemetry snapshot."""
    memory_dir = os.path.dirname(SOPHIA_DB) if SOPHIA_DB else str(LOCAL_MEMORY_DIR)
    return build_live_dataflow_snapshot(ipc_dir=IPC_DIR, memory_dir=memory_dir)


_CACHED_METRICS_TEXT = ""


def _bg_metrics_updater():
    global _CACHED_METRICS_TEXT
    while True:
        try:
            _CACHED_METRICS_TEXT = get_metrics_text()
        except Exception as exc:
            print(f"[!] Exporter background update error: {exc}", file=sys.stderr)
        time.sleep(15)


class MetricsHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        route = self.path.split("?", 1)[0]
        if route in ("/metrics", "/metrics/"):
            raw_text = _CACHED_METRICS_TEXT or get_metrics_text()
            safe_text = html.escape(raw_text, quote=False)
            body = safe_text.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif route in ("/dataflow", "/dataflow/"):
            payload = get_dataflow_snapshot()
            body = (
                _json_dumps_bytes(payload)
                .replace(b"<", b"\\u003c")
                .replace(b">", b"\\u003e")
                .replace(b"&", b"\\u0026")
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif route in ("/health", "/healthz"):
            body = b'{"status":"UP","system":"Project SHADOW"}\n'
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            body = b"Not Found\n"
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def log_message(self, format, *args):
        pass


def run_server(port):
    server = HTTPServer(("0.0.0.0", port), MetricsHandler)
    print(f"[+] Prometheus Metrics Exporter serving on 0.0.0.0:{port}/metrics", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    _CACHED_METRICS_TEXT = get_metrics_text()
    threading.Thread(target=_bg_metrics_updater, daemon=True).start()
    run_server(9101)
