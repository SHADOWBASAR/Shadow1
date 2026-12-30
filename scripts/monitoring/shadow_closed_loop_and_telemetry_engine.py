#!/usr/bin/env python3
"""
shadow_closed_loop_and_telemetry_engine.py
Project SHADOW: Master Zero-Copy IPC Bus, Prometheus Exporter (:9090) & Closed-Loop Engine (V13 E0.6 Hardened)
Zero-Belobog Doctrine: belobog_runs strictly excluded.
Zero-Fake Fallbacks: unknown/failed probes emit Prometheus NaN (and JSON null), never silent 0.
Read-Only SQLite & isolated Read-Only Kuzu subprocess for telemetry reads.
"""

import hashlib
import os
import sys
import math
import time
import json
import glob
import re
import socket
import sqlite3
import subprocess
import threading
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from src.sui_audit_workflow.neo4j_auth import neo4j_driver_auth

SHM_DIR = "/dev/shm/shadow_ipc"
METRICS_FILE = os.path.join(SHM_DIR, "metrics.prom")
LIVE_STATE_FILE = os.path.join(SHM_DIR, "live_state.json")
KUZU_L2_SUMMARY_FILE = os.path.join(SHM_DIR, "kuzu_l2_summary.json")
# PKG-148 Track 05: LadybugDB primary store summary. Honors the deployed IPC dir
# (the Primary uses /srv/shadow/prod/ipc via SHADOW_IPC_DIR/SHADOW_IPC_ROOT) without
# changing the legacy SHM_DIR constants.
LBUG_IPC_DIR = (
    os.environ.get("SHADOW_IPC_DIR")
    or os.environ.get("SHADOW_IPC_ROOT")
    or SHM_DIR
)
LBUG_STORE_SUMMARY_FILE = os.path.join(LBUG_IPC_DIR, "lbug_store_summary.json")
KUZU_CPG_LIVE_SNAPSHOT_FILE = os.environ.get(
    "SHADOW_KUZU_CPG_SNAPSHOT", os.path.join(SHM_DIR, "kuzu_cpg_live_snapshot.json")
)
KUZU_CPG_SNAPSHOT_MAX_AGE_SEC = 300

MOVY_RUNS_DIR = "/mnt/disks/shadow-data/movy_runs"
DATA_DIR = "/mnt/disks/shadow-data/Shadow1/data"
MEMORY_DIR = os.path.join(DATA_DIR, "memory")
FINDINGS_DIR = os.path.join(DATA_DIR, "findings")


def _default_sqlite_unified_path():
    candidates = [
        os.path.join(MOVY_RUNS_DIR, "shadow_unified_graph.sqlite3"),
        os.path.join(DATA_DIR, "movy_analysis.sqlite3"),
        "/mnt/disks/shadow-data/shadow_unified_graph.sqlite3",
    ]
    for cand in candidates:
        if os.path.exists(cand):
            return cand
    return candidates[0]


def _discover_movy_analysis_db_paths():
    """Presence-only canonical/per-package discovery; never opens SQLite content."""
    candidates = [os.path.join(DATA_DIR, "movy_analysis.sqlite3")]
    export_dir = str(os.environ.get("SHADOW_MOVY_ANALYSIS_DIR") or "").strip()
    if not export_dir:
        export_dir = os.path.join(MEMORY_DIR, "movy_analysis")
    candidates.extend(sorted(glob.glob(os.path.join(export_dir, "*.sqlite3"))))
    found = []
    seen = set()
    for candidate in candidates:
        if not os.path.isfile(candidate) or os.path.islink(candidate):
            continue
        resolved = os.path.abspath(candidate)
        key = os.path.normcase(resolved)
        if key not in seen:
            seen.add(key)
            found.append(resolved)
    return found


def _refresh_movy_analysis_db_paths():
    global SQLITE_MOVY_ANALYSIS_PATHS
    SQLITE_MOVY_ANALYSIS_PATHS = _discover_movy_analysis_db_paths()
    return list(SQLITE_MOVY_ANALYSIS_PATHS)


SQLITE_UNIFIED = _default_sqlite_unified_path()
SQLITE_MOVY_ANALYSIS = os.path.join(DATA_DIR, "movy_analysis.sqlite3")
SQLITE_MOVY_ANALYSIS_PATHS = _discover_movy_analysis_db_paths()
SQLITE_ASI_ARCH = os.path.join(MEMORY_DIR, "asi_arch_memory.db")
SQLITE_SOPHIA = os.path.join(MEMORY_DIR, "sophia_anti_loop.db")
KUZU_DB_PATH = os.path.join(MEMORY_DIR, "kuzu_db")
GRAPHNOSIS_GAI = os.path.join(MEMORY_DIR, "graphnosis.gai")
PARALLAX_CUTOVER_ISO = os.environ.get("SHADOW_V13_CUTOVER_ISO", "2026-11-19T00:00:00")

try:
    import numpy as np
except ImportError:
    np = None

try:
    from neo4j import GraphDatabase
except ImportError:
    GraphDatabase = None

VERIFIED_CRASHES_JSON = os.path.join(FINDINGS_DIR, "movy_verified_crashes.json")
LATEST_BOUNTIES_JSON = os.path.join(MEMORY_DIR, "latest_verified_bounties.json")
LIVE_FINDINGS_SUMMARY_JSON = os.path.join(
    os.path.dirname(DATA_DIR), "artifacts", "telemetry", "live_findings_summary.json"
)

SUI_FORK_URL = "http://127.0.0.1:9002"
SUI_FORK_SECONDARY_URL = "127.0.0.1:9005"

QUEUE_PRUNE_THRESHOLD = 50000
PROMETHEUS_PORT = 9090

KNOWN_MOVY_TARGETS = [
    "cetus_clmm",
    "deepbook",
    "navi_prime",
    "scallop_protocol",
    "suilend",
    "x_oracle",
    "sui_x_oracle_rules",
    "turbos_bucket_aftermath",
    "w9_clmm_hydrated",
    "w10_orderbook_hydrated",
    "triplet1_cetus_navi_deepbook",
    "triplet2_scallop_suilend_xoracle",
]

EXCLUDED_RUN_DIRS = {
    "belobog_runs",
    "movy_runs",
    "prover_benchmark",
    "smt_queue",
    "smt_queue_stale_archive",
    "smt_queue_stale_archive_full",
    "static_analysis",
    "treetracer_graph_exports",
}


def open_sqlite_ro(db_path):
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5.0)
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


STATE_LOCK = threading.Lock()
KUZU_PROBE_TTL_SEC = 30.0
KUZU_PROBE_TIMEOUT_SEC = 10.0
_KUZU_PROBE_LOCK = threading.Lock()
_KUZU_PROBE_CACHE = {
    "key": None,
    "ts": 0.0,
    "result": (math.nan, math.nan, math.nan, "not_probed"),
}

_KUZU_RO_PROBE_SCRIPT = (
    "import json, sys, kuzu\n"
    "db = kuzu.Database(sys.argv[1], read_only=True)\n"
    "conn = kuzu.Connection(db)\n"
    "res = conn.execute('CALL show_tables() RETURN *;')\n"
    "rows = []\n"
    "while res.has_next():\n"
    "    rows.append(res.get_next())\n"
    "nodes = 0\n"
    "edges = 0\n"
    "for r in rows:\n"
    "    name, kind = r[1], r[2]\n"
    "    if kind == 'NODE':\n"
    "        nodes += int(conn.execute(f'MATCH (n:`{name}`) RETURN count(n)').get_next()[0])\n"
    "    elif kind == 'REL':\n"
    "        edges += int(conn.execute(f'MATCH ()-[e:`{name}`]->() RETURN count(e)').get_next()[0])\n"
    "print(json.dumps({'nodes': nodes, 'edges': edges, 'tables': len(rows)}))\n"
)

# Only Neo4j legacy names remain aliases; kuzu_* is strictly decoupled from SQLite.
DEPRECATED_GRAPH_ALIASES = {
    "neo4j_nodes": "neo4j_dual_graph_nodes",
    "neo4j_edges": "neo4j_relationships",
}
GLOBAL_STATE = {
    "deprecated_metric_aliases": DEPRECATED_GRAPH_ALIASES,
    "metric_sources": {
        "movy_runs": "Active live movy worker processes from /proc or ps; NaN on probe error",
        "movy_analysis_db_count": "Canonical plus per-package repo-info DB files; presence only, no SQLite content read",
        "sqlite_graph_nodes": "SQLITE_ASI_ARCH: SELECT count(*) FROM graph_nodes; not Kuzu L2; NaN on error/unavailable",
        "sqlite_graph_edges": "SQLITE_ASI_ARCH: SELECT count(*) FROM graph_edges; not Kuzu L2; NaN on error/unavailable",
        "kuzu_nodes": "KUZU_DB_PATH (Kuzu L1 kuzu_db): isolated read_only subprocess sum over NODE tables; distinct from Kuzu L2; NaN on error/unavailable",
        "kuzu_edges": "KUZU_DB_PATH (Kuzu L1 kuzu_db): isolated read_only subprocess sum over REL tables; distinct from Kuzu L2; NaN on error/unavailable",
        "kuzu_tables": "KUZU_DB_PATH (Kuzu L1 kuzu_db): isolated read_only subprocess CALL show_tables() count; distinct from Kuzu L2; NaN on error/unavailable",
        "kuzu_l2_nodes": "KUZU_L2_SUMMARY_FILE: lock-free JSON summary emitted by L0-L9 engine; NaN on error/unavailable",
        "kuzu_l2_edges": "KUZU_L2_SUMMARY_FILE: lock-free JSON summary emitted by L0-L9 engine; NaN on error/unavailable",
        "kuzu_l2_schema_valid": "KUZU_L2_SUMMARY_FILE: lock-free schema_valid boolean (1/0); NaN on error/unavailable",
        "z3_sat_models": "solver_racing_metrics.json: grounded BYTECODE_GROUNDED_SMT2 Z3 SAT count (0 when none, NaN on read error)",
        "cvc5_sat_models": "solver_racing_metrics.json: grounded BYTECODE_GROUNDED_SMT2 cvc5 SAT count (0 when none, NaN on read error)",
        "parallax_anomalous_extractions": "SQLITE_ASI_ARCH verified_findings_v4: post-cutover non-synthetic E3 >$100 WITNESS_CONFIRMED rows (0 when none, NaN on read error)",
        "unified_graph_verified_findings": "SQLITE_UNIFIED: SELECT count(*) FROM unified_verified_findings; distinct from Sophia; NaN on error/unavailable",
        "asi_arch_verified_findings_v4": "SQLITE_ASI_ARCH: SELECT count(*) FROM verified_findings_v4; NaN on error/unavailable",
        "sophia_confirmed_episodes": "SQLITE_ASI_ARCH: SELECT count(*) FROM sophia_episodes WHERE verdict IN ('WITNESS_CONFIRMED', 'verified_pattern'); NaN on error/unavailable",
        "neo4j_dual_graph_nodes": "Neo4j: MATCH (n:DualGraphNode) RETURN count(n); label subset, not all nodes; NaN on error/unavailable",
        "neo4j_relationships": "Neo4j: MATCH ()-[r]->() RETURN count(r); all relationships, not only verified or DualGraph; NaN on error/unavailable",
        "live_e3_bounties": "LIVE_FINDINGS_SUMMARY_JSON: Rust controller e3_verified_bounties_count; NaN on missing/error",
        "live_e2_witnesses": "LIVE_FINDINGS_SUMMARY_JSON: Rust controller e2_technical_witnesses_count; NaN on missing/error",
        "live_gate_candidates": "LIVE_FINDINGS_SUMMARY_JSON: Rust controller gate_candidates_seen; NaN on missing/error",
        "live_rejected_fps": "LIVE_FINDINGS_SUMMARY_JSON: Rust controller rejected_fps_total; NaN on missing/error",
    },
    "sqlite_graph_nodes": math.nan,
    "sqlite_graph_edges": math.nan,
    "kuzu_nodes": math.nan,
    "kuzu_edges": math.nan,
    "kuzu_tables": math.nan,
    "kuzu_l2_nodes": math.nan,
    "kuzu_l2_edges": math.nan,
    "kuzu_l2_schema_valid": math.nan,
    "neo4j_dual_graph_nodes": math.nan,
    "neo4j_relationships": math.nan,
    "movy_campaigns": {},
    "total_cycles": math.nan,
    "total_seeds": math.nan,
    "total_abort_seeds": math.nan,
    "total_crashes": math.nan,
    "total_instructions": math.nan,
    "total_executions": math.nan,
    "total_coverage_hits": math.nan,
    "movy_runs": math.nan,
    "movy_analysis_db_count": 0,
    "movy_analysis_db_paths": [],
    "z3_sat_models": 0,
    "cvc5_sat_models": 0,
    "unified_graph_verified_findings": math.nan,
    "asi_arch_verified_findings_v4": math.nan,
    "sophia_confirmed_episodes": math.nan,
    "sophia_episodes": math.nan,
    "sophia_negative_cache": math.nan,
    "sophia_tokens_saved": math.nan,
    "graphnosis_nodes": math.nan,
    "graphnosis_edges": math.nan,
    "graphnosis_assertions": math.nan,
    "graphnosis_matroid_rank": math.nan,
    "graphnosis_spectral_laplacian_trace": math.nan,
    "graphnosis_spectral_laplacian_fiedler": math.nan,
    "graphnosis_ricci_curvature_mean": math.nan,
    "neo4j_nodes": math.nan,
    "neo4j_edges": math.nan,
    "neo4j_dual_graph_synced": math.nan,
    "parallax_extractions": 0,
    "live_e3_bounties": math.nan,
    "live_e2_witnesses": math.nan,
    "live_gate_candidates": math.nan,
    "live_rejected_fps": math.nan,
    "sui_fork_checkpoint": math.nan,
    "neo4j_7687_listening": None,
    "sui_fork_9002_listening": None,
    "sui_fork_9005_listening": None,
    "probe_errors": {},
    "ipc_status": "ONLINE",
    "last_update_ts": 0,
}


def format_prom_value(val):
    """Render numeric/bool/unknown values in Prometheus text exposition format."""
    if val is None:
        return "NaN"
    if isinstance(val, bool):
        return "1" if val else "0"
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return "NaN"
    return str(val)


def sanitize_json_state(obj):
    """Convert non-finite floats (NaN/Inf) to None for strict RFC-8259 JSON output."""
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: sanitize_json_state(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_json_state(v) for v in obj]
    return obj


def refresh_sqlite_graph_gauges(conn):
    """Refresh SQLite graph mirror gauges from one read snapshot; never touches Kuzu gauges.

    The caller owns the connection and any preceding commit. No writes or new
    connections occur here, including when INSERT OR IGNORE inserted no rows.
    """
    try:
        nodes, edges = conn.execute(
            "SELECT (SELECT count(*) FROM graph_nodes), "
            "(SELECT count(*) FROM graph_edges)"
        ).fetchone()
    except sqlite3.Error:
        return False
    with STATE_LOCK:
        GLOBAL_STATE["sqlite_graph_nodes"] = int(nodes)
        GLOBAL_STATE["sqlite_graph_edges"] = int(edges)
    return True


def check_port_open(host="127.0.0.1", port=7687, timeout=0.5):
    """Return True if listening, False if cleanly refused/closed, None on probe exception."""
    s = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        res = s.connect_ex((host, port))
        return res == 0
    except Exception:
        return None
    finally:
        if s is not None:
            try:
                s.close()
            except Exception:
                pass


def probe_active_movy_workers(proc_root="/proc"):
    """Count live non-zombie `movy` worker processes via /proc or ps; return (NaN, err) on failure."""
    if proc_root and os.path.isdir(proc_root):
        try:
            entries = os.listdir(proc_root)
            count = 0
            for entry in entries:
                if not entry.isdigit():
                    continue
                pdir = os.path.join(proc_root, entry)
                try:
                    stat_path = os.path.join(pdir, "stat")
                    if os.path.exists(stat_path):
                        with open(stat_path, "r", encoding="utf-8", errors="ignore") as sf:
                            stat_txt = sf.read()
                        rparen = stat_txt.rfind(")")
                        if rparen != -1:
                            rest = stat_txt[rparen + 1 :].strip().split()
                            if rest and rest[0] == "Z":
                                continue
                    comm = ""
                    comm_path = os.path.join(pdir, "comm")
                    if os.path.exists(comm_path):
                        with open(comm_path, "r", encoding="utf-8", errors="ignore") as cf:
                            comm = cf.read().strip()
                    argv0_base = ""
                    cmd_path = os.path.join(pdir, "cmdline")
                    if os.path.exists(cmd_path):
                        with open(cmd_path, "rb") as cmdf:
                            raw = cmdf.read()
                        if raw:
                            argv0 = raw.split(b"\x00", 1)[0].decode("utf-8", errors="ignore")
                            argv0_base = os.path.basename(argv0)
                    if comm == "movy" or argv0_base == "movy":
                        count += 1
                except (FileNotFoundError, ProcessLookupError, PermissionError, OSError):
                    continue
            return count, None
        except Exception as proc_err:
            fallback_reason = f"proc_scan_failed:{proc_err}"
    else:
        fallback_reason = "proc_unavailable"

    try:
        res = subprocess.run(
            ["ps", "-eo", "pid,stat,comm,args"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if res.returncode != 0:
            return math.nan, f"{fallback_reason};ps_rc={res.returncode}:{res.stderr.strip()}"
        count = 0
        for idx, line in enumerate(res.stdout.splitlines()):
            stripped = line.strip()
            if not stripped or (idx == 0 and stripped.upper().startswith("PID")):
                continue
            parts = stripped.split(None, 3)
            if len(parts) < 3:
                continue
            stat_col = parts[1]
            if stat_col.startswith("Z"):
                continue
            comm = parts[2]
            args0 = parts[3].split()[0] if len(parts) > 3 and parts[3].strip() else ""
            if comm == "movy" or os.path.basename(args0) == "movy":
                count += 1
        return count, None
    except Exception as ps_err:
        return math.nan, f"{fallback_reason};ps_failed:{ps_err}"


def probe_kuzu_counts(kuzu_db_path=None, timeout_sec=None, ttl_sec=None):
    """Read real Kuzu L2 node/edge/table counts via bounded read-only subprocess.

    Never falls back to SQLite or silent 0; returns (NaN, NaN, NaN, error_reason) on failure.
    """
    path = KUZU_DB_PATH if kuzu_db_path is None else kuzu_db_path
    timeout = KUZU_PROBE_TIMEOUT_SEC if timeout_sec is None else timeout_sec
    ttl = KUZU_PROBE_TTL_SEC if ttl_sec is None else ttl_sec

    if not path or not os.path.exists(path):
        return math.nan, math.nan, math.nan, f"kuzu_db_missing:{path}"

    wal_path = path + ".wal"
    try:
        db_stat = os.stat(path)
        wal_mtime = os.path.getmtime(wal_path) if os.path.exists(wal_path) else None
        cache_key = (os.path.abspath(path), db_stat.st_mtime, db_stat.st_size, wal_mtime)
    except OSError as exc:
        return math.nan, math.nan, math.nan, f"kuzu_stat_failed:{exc}"

    now = time.monotonic()
    with _KUZU_PROBE_LOCK:
        if ttl > 0 and _KUZU_PROBE_CACHE["key"] == cache_key and (now - _KUZU_PROBE_CACHE["ts"]) < ttl:
            cached = _KUZU_PROBE_CACHE["result"]
            if cached[3] is None:
                return cached

    last_err = "unknown_kuzu_probe_error"
    for attempt in range(2):
        try:
            proc = subprocess.run(
                [sys.executable, "-c", _KUZU_RO_PROBE_SCRIPT, path],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            if proc.returncode == 0:
                payload = json.loads(proc.stdout.strip())
                result = (
                    int(payload["nodes"]),
                    int(payload["edges"]),
                    int(payload["tables"]),
                    None,
                )
                with _KUZU_PROBE_LOCK:
                    _KUZU_PROBE_CACHE["key"] = cache_key
                    _KUZU_PROBE_CACHE["ts"] = time.monotonic()
                    _KUZU_PROBE_CACHE["result"] = result
                return result
            stderr_txt = (proc.stderr or "").strip()
            last_err = f"kuzu_subproc_rc={proc.returncode}:{stderr_txt[:200]}"
            if "Could not set lock" in stderr_txt and attempt == 0:
                time.sleep(0.5)
                continue
            break
        except subprocess.TimeoutExpired:
            last_err = f"kuzu_subproc_timeout:{timeout}s"
            break
        except Exception as exc:
            last_err = f"kuzu_subproc_exception:{exc}"
            break

    return math.nan, math.nan, math.nan, last_err


def probe_kuzu_cpg_live_snapshot(snapshot_path=None, db_path=None, max_age_sec=None):
    """Trust only a fresh, path-bound and schema-verified single-writer snapshot."""
    path = snapshot_path or KUZU_CPG_LIVE_SNAPSHOT_FILE
    expected_db = db_path or os.path.join(MEMORY_DIR, "kuzu_cpg.db")
    age_limit = KUZU_CPG_SNAPSHOT_MAX_AGE_SEC if max_age_sec is None else max_age_sec
    try:
        with open(path, "r", encoding="utf-8") as stream:
            data = json.load(stream)
        if os.path.normcase(os.path.abspath(data["db_path"])) != os.path.normcase(os.path.abspath(expected_db)):
            raise ValueError("db_path_mismatch")
        if data.get("schema_verified") is not True:
            raise ValueError("schema_unverified")
        from datetime import datetime, timezone
        observed = datetime.fromisoformat(data["updated_at_utc"].replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - observed).total_seconds()
        if not 0 <= age <= age_limit:
            raise ValueError(f"stale_or_future:{age:.1f}s")
        values = tuple(data[key] for key in ("kuzu_nodes", "kuzu_edges", "kuzu_tables"))
        if any(type(value) is not int or value < 0 for value in values):
            raise ValueError("invalid_counts")
        return (*values, data, None)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return math.nan, math.nan, math.nan, None, f"cpg_snapshot_unavailable:{exc}"


def probe_kuzu_cpg_counts(db_path=None, snapshot_path=None, direct_probe=None, max_age_sec=None):
    """Prefer a direct RO observation, then use the verified writer snapshot on lock/error."""
    path = db_path or os.path.join(MEMORY_DIR, "kuzu_cpg.db")
    probe = direct_probe or probe_kuzu_counts
    nodes, edges, tables, error = probe(path)
    if error is None:
        return nodes, edges, tables, "DIRECT_READ_ONLY", None
    snap_nodes, snap_edges, snap_tables, _, snap_error = probe_kuzu_cpg_live_snapshot(
        snapshot_path, path, max_age_sec
    )
    if snap_error is None:
        return snap_nodes, snap_edges, snap_tables, "FRESH_SINGLE_WRITER_SNAPSHOT", None
    return math.nan, math.nan, math.nan, "UNAVAILABLE", f"{error};{snap_error}"


def probe_sui_fork_checkpoint(port=9002):
    listening = check_port_open("127.0.0.1", port)
    if listening is not True:
        return math.nan
    try:
        out = subprocess.check_output(["ps", "-eo", "cmd"], text=True, timeout=2)
        for line in out.splitlines():
            if "sui-fork-real" in line and f":{port}" in line:
                m = re.search(r"--checkpoint\s+(\d+)", line)
                if m:
                    return int(m.group(1))
    except Exception:
        return math.nan
    return math.nan


def probe_kuzu_l2_summary(summary_path=None):
    """Lock-free read of Kuzu L2 JSON summary emitted by L0-L9 engine (`kuzu_l2_summary.json`)."""
    path = KUZU_L2_SUMMARY_FILE if summary_path is None else summary_path
    if not path or not os.path.exists(path):
        return math.nan, math.nan, math.nan, f"kuzu_l2_summary_missing:{path}"
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return math.nan, math.nan, math.nan, "kuzu_l2_summary_not_object"
        nodes = int(data["nodes"]) if data.get("nodes") is not None else math.nan
        edges = int(data["edges"]) if data.get("edges") is not None else math.nan
        schema_valid = (
            (1 if bool(data["schema_valid"]) else 0)
            if "schema_valid" in data and data["schema_valid"] is not None
            else math.nan
        )
        return nodes, edges, schema_valid, None
    except Exception as exc:
        return math.nan, math.nan, math.nan, f"kuzu_l2_summary_error:{exc}"


def probe_lbug_store_summary(summary_path=None):
    """Lock-free read of the LadybugDB primary store summary (``lbug_store_summary.json``).

    Missing or unreadable sources return ``(None, reason)``; counts are never
    fabricated (missing != measured_zero).
    """
    path = LBUG_STORE_SUMMARY_FILE if summary_path is None else summary_path
    if not path or not os.path.exists(path):
        return None, f"lbug_store_summary_missing:{path}"
    try:
        with open(path, "r", encoding="utf-8") as stream:
            data = json.load(stream)
        if not isinstance(data, dict):
            return None, "lbug_store_summary_not_object"
        return data, None
    except Exception as exc:
        return None, f"lbug_store_summary_error:{exc}"


def probe_live_findings_summary(summary_path=None):
    """Read-only probe of controller's atomic `live_findings_summary.json`.

    Returns `(e3_bounties, e2_witnesses, gate_candidates, rejected_fps, err)`.
    Never fabricates 0 when absent or unreadable; returns honest `NaN`.
    """
    path = LIVE_FINDINGS_SUMMARY_JSON if summary_path is None else summary_path
    if not path or not os.path.exists(path):
        return math.nan, math.nan, math.nan, math.nan, f"live_findings_summary_missing:{path}"
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return math.nan, math.nan, math.nan, math.nan, "live_findings_summary_not_object"
        e3 = int(data["e3_verified_bounties_count"]) if data.get("e3_verified_bounties_count") is not None else math.nan
        e2 = int(data["e2_technical_witnesses_count"]) if data.get("e2_technical_witnesses_count") is not None else math.nan
        cands = int(data["gate_candidates_seen"]) if data.get("gate_candidates_seen") is not None else math.nan
        rejs = int(data["rejected_fps_total"]) if data.get("rejected_fps_total") is not None else math.nan
        return e3, e2, cands, rejs, None
    except Exception as exc:
        return math.nan, math.nan, math.nan, math.nan, f"live_findings_summary_error:{exc}"


def probe_grounded_solver_metrics(metrics_path=None):
    """Read grounded Z3/cvc5 SAT model counts from `solver_racing_metrics.json`.

    Returns `(z3_sat, cvc5_sat, err)`: `(0, 0, None)` when file absent or 0 grounded SATs;
    `(NaN, NaN, err)` on read/parse error. Never counts ungrounded template SATs.
    """
    path = (
        os.path.join(MOVY_RUNS_DIR, "solver_racing_metrics.json")
        if metrics_path is None
        else metrics_path
    )
    if not path or not os.path.exists(path):
        return 0, 0, None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return math.nan, math.nan, "solver_metrics_not_object"
        if (
            data.get("grounded_only") is True
            and "z3_grounded_sat_count" in data
            and "cvc5_grounded_sat_count" in data
        ):
            return (
                int(data["z3_grounded_sat_count"]),
                int(data["cvc5_grounded_sat_count"]),
                None,
            )
        z3_cnt = 0
        cvc5_cnt = 0
        for row in data.get("recent_races") or []:
            if not isinstance(row, dict) or row.get("grounded") is not True:
                continue
            if (row.get("z3") or {}).get("status") == "SAT":
                z3_cnt += 1
            if (row.get("cvc5") or {}).get("status") == "SAT":
                cvc5_cnt += 1
        return z3_cnt, cvc5_cnt, None
    except Exception as exc:
        return math.nan, math.nan, f"solver_metrics_error:{exc}"


_SYNTHETIC_FINDING_MARKERS = (
    "_defensive_audit",
    "_for_testing",
    "synthetic",
    "calibration",
    "mock",
    "find-seed-anchor",
)


def probe_parallax_e3_extractions(conn):
    """Count genuine post-cutover non-synthetic E3 (>$100) WITNESS_CONFIRMED rows in `verified_findings_v4`."""
    cur = conn.cursor()
    tbl = cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='verified_findings_v4'"
    ).fetchone()
    if not tbl:
        return 0
    cols = [r[1] for r in cur.execute("PRAGMA table_info(verified_findings_v4)").fetchall()]
    col_set = set(cols)
    status_col = "gate_status" if "gate_status" in col_set else ("status" if "status" in col_set else None)
    usd_cols = [c for c in ("bounty_estimate_usd", "tvl_risk_usd", "delta_accum_usd") if c in col_set]
    if not status_col or not usd_cols:
        return 0

    select_cols = list(cols)
    rows = cur.execute(f"SELECT {', '.join(select_cols)} FROM verified_findings_v4").fetchall()
    confirmed = 0
    for row in rows:
        rec = dict(zip(select_cols, row))
        st_val = str(rec.get(status_col) or "").strip().upper()
        if st_val != "WITNESS_CONFIRMED":
            continue
        usd_vals = []
        for uc in usd_cols:
            raw_u = rec.get(uc)
            if raw_u is not None:
                try:
                    usd_vals.append(float(raw_u))
                except (TypeError, ValueError):
                    pass
        if not usd_vals or max(usd_vals) <= 100.0:
            continue
        ident_blob = " ".join(
            str(rec.get(k) or "")
            for k in ("finding_id", "protocol", "affected_target", "target_protocol", "target_module", "raw_payload")
            if k in rec
        ).lower()
        if any(marker in ident_blob for marker in _SYNTHETIC_FINDING_MARKERS):
            continue
        if "updated_at" in rec and rec.get("updated_at"):
            if str(rec["updated_at"]).strip() < PARALLAX_CUTOVER_ISO:
                continue
        confirmed += 1
    return confirmed


def init_ipc():
    os.makedirs(SHM_DIR, exist_ok=True)
    try:
        os.chmod(SHM_DIR, 0o777)
    except Exception:
        pass


def _discover_movy_runs():
    discovered = []
    if os.path.isdir(MOVY_RUNS_DIR):
        for d in os.listdir(MOVY_RUNS_DIR):
            if d.startswith(".") or "belobog" in d.lower() or d in EXCLUDED_RUN_DIRS:
                continue
            full_d = os.path.join(MOVY_RUNS_DIR, d)
            if not os.path.isdir(full_d):
                continue
            if (
                d in KNOWN_MOVY_TARGETS
                or os.path.exists(os.path.join(full_d, "output_latest", "eval.json"))
                or os.path.exists(os.path.join(full_d, "eval.json"))
            ):
                discovered.append(d)
    return sorted(set(KNOWN_MOVY_TARGETS + discovered))


def collect_telemetry():
    """Harvests metrics across Movy runs (Zero-Belobog), Read-Only SQLite, Kuzu L2, Graphnosis, Neo4j, and Sui Fork."""
    global GLOBAL_STATE, SQLITE_MOVY_ANALYSIS_PATHS

    probe_errors = {}
    movy_analysis_db_paths = _refresh_movy_analysis_db_paths()

    movy_workers, movy_proc_err = probe_active_movy_workers()
    if movy_proc_err:
        probe_errors["movy_runs"] = movy_proc_err

    runs = _discover_movy_runs()
    movy_campaign_data = {}
    total_cycles = 0
    total_seeds = 0
    total_aborts = 0
    total_crashes = 0
    total_instr = 0
    total_execs = 0
    total_cov_hits = 0
    eval_errors = 0
    eval_successes = 0
    crash_dir_errors = 0
    crash_dir_successes = 0

    for r in runs:
        if "belobog" in r.lower():
            continue
        r_dir = os.path.join(MOVY_RUNS_DIR, r)
        eval_f = os.path.join(r_dir, "output_latest", "eval.json")
        if not os.path.exists(eval_f):
            eval_f = os.path.join(r_dir, "eval.json")
        q_dir = os.path.join(r_dir, "output_latest", "queue")
        if not os.path.exists(q_dir):
            q_dir = os.path.join(r_dir, "queue")
        c_dir = os.path.join(r_dir, "output_latest", "crashes")
        if not os.path.exists(c_dir):
            c_dir = os.path.join(r_dir, "crashes")

        c = math.nan
        s = math.nan
        a = math.nan
        i = math.nan
        ex = math.nan
        cov = math.nan
        if os.path.exists(eval_f):
            try:
                with open(eval_f, "r", encoding="utf-8") as f:
                    d = json.load(f)
                c = int(d.get("cycle", 0) or 0)
                s = int(d.get("seeds_counts", 0) or 0)
                a = int(d.get("abort_seeds", 0) or 0)
                i = int(d.get("instructions_sum", 0) or 0)
                ex = int(d.get("executions_total", 0) or 0)
                cov = int(d.get("coverage_hits", 0) or 0)
                eval_successes += 1
            except Exception as exc:
                eval_errors += 1
                probe_errors[f"movy_eval:{r}"] = str(exc)
                c = s = a = i = ex = cov = math.nan
        else:
            eval_errors += 1
            probe_errors[f"movy_eval:{r}"] = f"missing:{eval_f}"

        try:
            q_count = len([f for f in os.listdir(q_dir) if not f.startswith(".")]) if os.path.exists(q_dir) else 0
        except Exception as exc:
            probe_errors[f"movy_queue:{r}"] = str(exc)
            q_count = math.nan

        try:
            c_count = len([f for f in os.listdir(c_dir) if not f.startswith(".")]) if os.path.exists(c_dir) else 0
            crash_dir_successes += 1
        except Exception as exc:
            crash_dir_errors += 1
            probe_errors[f"movy_crashes:{r}"] = str(exc)
            c_count = math.nan

        movy_campaign_data[r] = {
            "cycle": c,
            "seeds": s,
            "abort_seeds": a,
            "instructions": i,
            "executions": ex,
            "coverage_hits": cov,
            "queue_count": q_count,
            "crashes_count": c_count,
        }

        if not (isinstance(c, float) and math.isnan(c)):
            total_cycles += c
            total_seeds += s
            total_aborts += a
            total_instr += i
            total_execs += ex
            total_cov_hits += cov
        if not (isinstance(c_count, float) and math.isnan(c_count)):
            total_crashes += c_count

    if eval_errors > 0 and eval_successes == 0:
        total_cycles = total_seeds = total_aborts = total_instr = total_execs = total_cov_hits = math.nan
    if crash_dir_errors > 0 and crash_dir_successes == 0:
        total_crashes = math.nan

    # Grounded Dual-Solver SAT metrics (read-only from solver_racing_metrics.json)
    z3_sat_models, cvc5_sat_models, solver_metrics_err = probe_grounded_solver_metrics()
    if solver_metrics_err:
        probe_errors["solver_racing_metrics"] = solver_metrics_err

    # Live Rust controller findings & gate-rejection telemetry (honest NaN when absent/corrupt)
    (
        live_e3_bounties,
        live_e2_witnesses,
        live_gate_candidates,
        live_rejected_fps,
        live_findings_err,
    ) = probe_live_findings_summary()
    if live_findings_err:
        probe_errors["live_findings_summary"] = live_findings_err

    # SQLite graph mirror counts (strictly separate from Kuzu L2; NaN on unavailable/error).
    sqlite_graph_nodes = math.nan
    sqlite_graph_edges = math.nan
    asi_arch_verified_findings_v4 = math.nan
    parallax_extractions = 0
    sophia_episodes = math.nan
    sophia_neg_cache = math.nan
    sophia_tokens = math.nan
    sophia_confirmed_episodes = math.nan

    if os.path.exists(SQLITE_ASI_ARCH):
        conn = None
        try:
            conn = open_sqlite_ro(SQLITE_ASI_ARCH)
            cur = conn.cursor()
            try:
                cur.execute("SELECT count(*) FROM graph_nodes")
                sqlite_graph_nodes = int(cur.fetchone()[0])
                cur.execute("SELECT count(*) FROM graph_edges")
                sqlite_graph_edges = int(cur.fetchone()[0])
            except Exception as exc:
                sqlite_graph_nodes = math.nan
                sqlite_graph_edges = math.nan
                probe_errors["sqlite_graph"] = str(exc)

            try:
                cur.execute("SELECT count(*) FROM verified_findings_v4")
                asi_arch_verified_findings_v4 = int(cur.fetchone()[0])
            except Exception as exc:
                asi_arch_verified_findings_v4 = math.nan
                probe_errors["asi_arch_verified_findings_v4"] = str(exc)

            try:
                parallax_extractions = probe_parallax_e3_extractions(conn)
            except Exception as exc:
                parallax_extractions = math.nan
                probe_errors["parallax_anomalous_extractions"] = str(exc)

            try:
                cur.execute("SELECT count(*) FROM sophia_episodes")
                sophia_episodes = int(cur.fetchone()[0])
                cur.execute("SELECT count(*) FROM sophia_episodes WHERE negative_cache = 1")
                sophia_neg_cache = int(cur.fetchone()[0])
                cur.execute("SELECT COALESCE(SUM(tokens_saved_estimate * hit_count), 0) FROM sophia_episodes")
                sophia_tokens = int(cur.fetchone()[0])
            except Exception as exc:
                sophia_episodes = math.nan
                sophia_neg_cache = math.nan
                sophia_tokens = math.nan
                probe_errors["sophia_episodes"] = str(exc)

            try:
                cur.execute(
                    "SELECT count(*) FROM sophia_episodes WHERE verdict IN ('WITNESS_CONFIRMED', 'verified_pattern')"
                )
                sophia_confirmed_episodes = int(cur.fetchone()[0])
            except Exception as exc:
                sophia_confirmed_episodes = math.nan
                probe_errors["sophia_confirmed_episodes"] = str(exc)
        except Exception as exc:
            parallax_extractions = math.nan
            probe_errors["sqlite_asi_arch"] = str(exc)
            probe_errors["parallax_anomalous_extractions"] = str(exc)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    else:
        probe_errors["sqlite_asi_arch"] = f"missing:{SQLITE_ASI_ARCH}"

    # Real Kuzu L1 database probe via bounded read-only subprocess (never mirrored from SQLite).
    kuzu_nodes, kuzu_edges, kuzu_tables, kuzu_err = probe_kuzu_counts(KUZU_DB_PATH)
    if kuzu_err:
        probe_errors["kuzu"] = kuzu_err

    # L1 and CPG are distinct databases: never substitute CPG counts for L1.
    cpg_nodes, cpg_edges, cpg_tables, cpg_source, cpg_err = probe_kuzu_cpg_counts()
    _, _, _, cpg_snapshot, _ = probe_kuzu_cpg_live_snapshot()
    if cpg_err:
        probe_errors["kuzu_cpg_snapshot"] = cpg_err

    # Lock-free Kuzu L2 JSON summary emitted by L0-L9 engine.
    kuzu_l2_nodes, kuzu_l2_edges, kuzu_l2_schema_valid, kuzu_l2_err = probe_kuzu_l2_summary(KUZU_L2_SUMMARY_FILE)
    if kuzu_l2_err:
        probe_errors["kuzu_l2_summary"] = kuzu_l2_err

    # Unified graph verified findings (distinct from Sophia; NaN on unavailable/error).
    unified_graph_verified_findings = math.nan
    if os.path.exists(SQLITE_UNIFIED):
        conn = None
        try:
            conn = open_sqlite_ro(SQLITE_UNIFIED)
            cur = conn.cursor()
            cur.execute("SELECT count(*) FROM unified_verified_findings")
            unified_graph_verified_findings = int(cur.fetchone()[0])
        except Exception as exc:
            unified_graph_verified_findings = math.nan
            probe_errors["unified_graph_verified_findings"] = str(exc)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    else:
        probe_errors["unified_graph_verified_findings"] = f"missing:{SQLITE_UNIFIED}"

    neo4j_listening = check_port_open("127.0.0.1", 7687)
    sui_fork_listening = check_port_open("127.0.0.1", 9002)
    rpc_shim_listening = check_port_open("127.0.0.1", 9005)
    sui_fork_cp = probe_sui_fork_checkpoint(9002)
    if isinstance(sui_fork_cp, float) and math.isnan(sui_fork_cp):
        probe_errors["sui_fork_checkpoint"] = "unavailable_or_not_listening"

    # Graphnosis Dual-Graph (NaN on missing file or exception, never silent 0).
    graphnosis_nodes = math.nan
    graphnosis_edges = math.nan
    graphnosis_assertions = math.nan
    graphnosis_matroid_rank = math.nan
    graphnosis_spectral_trace = math.nan
    graphnosis_fiedler = math.nan
    graphnosis_ricci_mean = math.nan

    if os.path.exists(GRAPHNOSIS_GAI):
        try:
            with open(GRAPHNOSIS_GAI, "r", encoding="utf-8") as f:
                gdata = json.load(f)
            gnodes = gdata.get("nodes", {})
            gedges = gdata.get("edges", {})
            gasserts = gdata.get("assertions", {})
            graphnosis_nodes = len(gnodes)
            graphnosis_edges = len(gedges)
            graphnosis_assertions = len(gasserts)

            nkeys = list(gnodes.keys())
            nidx = {k: idx for idx, k in enumerate(nkeys)}
            adj = {idx: set() for idx in range(len(nkeys))}
            epairs = []
            for e in gedges.values():
                u, v = e.get("source_id"), e.get("target_id")
                if u in nidx and v in nidx and nidx[u] != nidx[v]:
                    iu, iv = nidx[u], nidx[v]
                    adj[iu].add(iv)
                    adj[iv].add(iu)
                    epairs.append((iu, iv))

            visited = set()
            components = 0
            for i in range(len(nkeys)):
                if i not in visited:
                    components += 1
                    q = [i]
                    visited.add(i)
                    while q:
                        curr = q.pop(0)
                        for nbr in adj[curr]:
                            if nbr not in visited:
                                visited.add(nbr)
                                q.append(nbr)
            graphnosis_matroid_rank = max(0, len(nkeys) - components)

            curvatures = []
            for iu, iv in epairs:
                triangles = len(adj[iu].intersection(adj[iv]))
                ric = 4.0 - len(adj[iu]) - len(adj[iv]) + 3.0 * triangles
                curvatures.append(ric)
            graphnosis_ricci_mean = round(float(sum(curvatures) / len(curvatures)), 4) if curvatures else 0.0

            if np is not None and len(nkeys) > 0:
                deg = [len(adj[i]) for i in range(len(nkeys))]
                A = np.zeros((len(nkeys), len(nkeys)), dtype=float)
                for iu, iv in epairs:
                    A[iu, iv] = 1.0
                    A[iv, iu] = 1.0
                D = np.diag(deg)
                L = D - A
                eigvals = np.sort(np.linalg.eigvalsh(L))
                graphnosis_fiedler = round(float(eigvals[1]), 4) if len(eigvals) > 1 else 0.0
                graphnosis_spectral_trace = round(float(np.trace(L)), 2)
            elif len(nkeys) == 0:
                graphnosis_fiedler = 0.0
                graphnosis_spectral_trace = 0.0
        except Exception as exc:
            graphnosis_nodes = math.nan
            graphnosis_edges = math.nan
            graphnosis_assertions = math.nan
            graphnosis_matroid_rank = math.nan
            graphnosis_spectral_trace = math.nan
            graphnosis_fiedler = math.nan
            graphnosis_ricci_mean = math.nan
            probe_errors["graphnosis"] = str(exc)
    else:
        probe_errors["graphnosis"] = f"missing:{GRAPHNOSIS_GAI}"

    # Neo4j Dual-Graph Sync state (NaN on unavailable/exception, never silent 0).
    neo4j_nodes = math.nan
    neo4j_edges = math.nan
    neo4j_synced = math.nan
    if neo4j_listening is True and GraphDatabase is not None:
        driver = None
        try:
            # F-28 / Track 05: credentials only from environment (systemd EnvironmentFile); no hardcoded fallback.
            pw = os.environ.get("NEO4J_PASSWORD", "")
            user = os.environ.get("NEO4J_USER", "neo4j")
            neo4j_uri = "bolt://127.0.0.1:7687"
            driver = GraphDatabase.driver(
                neo4j_uri, auth=neo4j_driver_auth(neo4j_uri, (user, pw))
            )
            with driver.session() as session:
                rec1 = session.run("MATCH (n:DualGraphNode) RETURN count(n) as cnt").single()
                if rec1 is None:
                    raise RuntimeError("neo4j DualGraphNode query returned no row")
                neo4j_nodes = int(rec1["cnt"])
                rec2 = session.run("MATCH ()-[r]->() RETURN count(r) as cnt").single()
                if rec2 is None:
                    raise RuntimeError("neo4j relationship query returned no row")
                neo4j_edges = int(rec2["cnt"])
                neo4j_synced = 1 if neo4j_nodes > 0 else 0
        except Exception as exc:
            neo4j_nodes = math.nan
            neo4j_edges = math.nan
            neo4j_synced = math.nan
            probe_errors["neo4j"] = str(exc)
        finally:
            if driver is not None:
                try:
                    driver.close()
                except Exception:
                    pass
    else:
        probe_errors["neo4j"] = "driver_missing" if GraphDatabase is None else "port_7687_not_listening"

    with STATE_LOCK:
        GLOBAL_STATE["movy_runs"] = movy_workers
        GLOBAL_STATE["movy_analysis_db_count"] = len(movy_analysis_db_paths)
        GLOBAL_STATE["movy_analysis_db_paths"] = movy_analysis_db_paths
        GLOBAL_STATE["movy_campaigns"] = movy_campaign_data
        GLOBAL_STATE["total_cycles"] = total_cycles
        GLOBAL_STATE["total_seeds"] = total_seeds
        GLOBAL_STATE["total_abort_seeds"] = total_aborts
        GLOBAL_STATE["total_crashes"] = total_crashes
        GLOBAL_STATE["total_instructions"] = total_instr
        GLOBAL_STATE["total_executions"] = total_execs
        GLOBAL_STATE["total_coverage_hits"] = total_cov_hits
        GLOBAL_STATE["sqlite_graph_nodes"] = sqlite_graph_nodes
        GLOBAL_STATE["sqlite_graph_edges"] = sqlite_graph_edges
        GLOBAL_STATE["kuzu_nodes"] = kuzu_nodes
        GLOBAL_STATE["kuzu_edges"] = kuzu_edges
        GLOBAL_STATE["kuzu_tables"] = kuzu_tables
        GLOBAL_STATE["kuzu_cpg_nodes"] = cpg_nodes
        GLOBAL_STATE["kuzu_cpg_edges"] = cpg_edges
        GLOBAL_STATE["kuzu_cpg_tables"] = cpg_tables
        GLOBAL_STATE["kuzu_cpg_snapshot_status"] = cpg_source if not cpg_err else cpg_err
        GLOBAL_STATE["cpg_vector_nodes"] = cpg_snapshot.get("cpg_vector_nodes") if cpg_snapshot else None
        GLOBAL_STATE["vector_boost_by_target"] = cpg_snapshot.get("vector_boost_by_target", {}) if cpg_snapshot else {}
        GLOBAL_STATE["kuzu_l2_nodes"] = kuzu_l2_nodes
        GLOBAL_STATE["kuzu_l2_edges"] = kuzu_l2_edges
        GLOBAL_STATE["kuzu_l2_schema_valid"] = kuzu_l2_schema_valid
        GLOBAL_STATE["z3_sat_models"] = z3_sat_models
        GLOBAL_STATE["cvc5_sat_models"] = cvc5_sat_models
        GLOBAL_STATE["parallax_extractions"] = parallax_extractions
        GLOBAL_STATE["live_e3_bounties"] = live_e3_bounties
        GLOBAL_STATE["live_e2_witnesses"] = live_e2_witnesses
        GLOBAL_STATE["live_gate_candidates"] = live_gate_candidates
        GLOBAL_STATE["live_rejected_fps"] = live_rejected_fps
        GLOBAL_STATE["unified_graph_verified_findings"] = unified_graph_verified_findings
        GLOBAL_STATE["asi_arch_verified_findings_v4"] = asi_arch_verified_findings_v4
        GLOBAL_STATE["sophia_confirmed_episodes"] = sophia_confirmed_episodes
        GLOBAL_STATE["sophia_episodes"] = sophia_episodes
        GLOBAL_STATE["sophia_negative_cache"] = sophia_neg_cache
        GLOBAL_STATE["sophia_tokens_saved"] = sophia_tokens
        GLOBAL_STATE["graphnosis_nodes"] = graphnosis_nodes
        GLOBAL_STATE["graphnosis_edges"] = graphnosis_edges
        GLOBAL_STATE["graphnosis_assertions"] = graphnosis_assertions
        GLOBAL_STATE["graphnosis_matroid_rank"] = graphnosis_matroid_rank
        GLOBAL_STATE["graphnosis_spectral_laplacian_trace"] = graphnosis_spectral_trace
        GLOBAL_STATE["graphnosis_spectral_laplacian_fiedler"] = graphnosis_fiedler
        GLOBAL_STATE["graphnosis_ricci_curvature_mean"] = graphnosis_ricci_mean
        GLOBAL_STATE["neo4j_nodes"] = neo4j_nodes
        GLOBAL_STATE["neo4j_edges"] = neo4j_edges
        for alias, canonical in DEPRECATED_GRAPH_ALIASES.items():
            GLOBAL_STATE[canonical] = GLOBAL_STATE[alias]
        GLOBAL_STATE["neo4j_dual_graph_synced"] = neo4j_synced
        GLOBAL_STATE["sui_fork_checkpoint"] = sui_fork_cp
        GLOBAL_STATE["neo4j_7687_listening"] = neo4j_listening
        GLOBAL_STATE["sui_fork_9002_listening"] = sui_fork_listening
        GLOBAL_STATE["sui_fork_9005_listening"] = rpc_shim_listening
        GLOBAL_STATE["probe_errors"] = probe_errors
        GLOBAL_STATE["last_update_ts"] = time.time()


def write_prometheus_metrics():
    with STATE_LOCK:
        st = dict(GLOBAL_STATE)

    fv = format_prom_value
    lines = [
        "# HELP movy_campaign_cycles Fuzzing cycles completed per run",
        "# TYPE movy_campaign_cycles counter",
    ]
    for r, data in st["movy_campaigns"].items():
        lines.append(f'movy_campaign_cycles{{run="{r}"}} {fv(data["cycle"])}')

    lines.append("# HELP movy_campaign_seeds Generated and tested seeds per run")
    lines.append("# TYPE movy_campaign_seeds counter")
    for r, data in st["movy_campaigns"].items():
        lines.append(f'movy_campaign_seeds{{run="{r}"}} {fv(data["seeds"])}')

    lines.append("# HELP movy_campaign_abort_seeds Aborted seed executions per run")
    lines.append("# TYPE movy_campaign_abort_seeds counter")
    for r, data in st["movy_campaigns"].items():
        lines.append(f'movy_campaign_abort_seeds{{run="{r}"}} {fv(data["abort_seeds"])}')

    lines.append("# HELP movy_campaign_crashes Crash corpus files per run")
    lines.append("# TYPE movy_campaign_crashes gauge")
    for r, data in st["movy_campaigns"].items():
        lines.append(f'movy_campaign_crashes{{run="{r}"}} {fv(data["crashes_count"])}')

    lines.append("# HELP movy_campaign_instructions_total Executed Move bytecode instructions")
    lines.append("# TYPE movy_campaign_instructions_total counter")
    for r, data in st["movy_campaigns"].items():
        lines.append(f'movy_campaign_instructions_total{{run="{r}"}} {fv(data["instructions"])}')

    lines.append("# HELP movy_campaign_executions_total Executed seeds reported in eval.json per run")
    lines.append("# TYPE movy_campaign_executions_total counter")
    for r, data in st["movy_campaigns"].items():
        lines.append(f'movy_campaign_executions_total{{run="{r}"}} {fv(data.get("executions", math.nan))}')

    lines.append("# HELP movy_campaign_coverage_hits Coverage hits reported in eval.json per run")
    lines.append("# TYPE movy_campaign_coverage_hits counter")
    for r, data in st["movy_campaigns"].items():
        lines.append(f'movy_campaign_coverage_hits{{run="{r}"}} {fv(data.get("coverage_hits", math.nan))}')

    lines.append(f'movy_campaign_seeds_total {fv(st["total_seeds"])}')
    lines.append(f'movy_campaign_abort_seeds_total {fv(st["total_abort_seeds"])}')
    lines.append(f'movy_campaign_crashes_total {fv(st["total_crashes"])}')
    lines.append(f'movy_campaign_cycles_total {fv(st["total_cycles"])}')
    lines.append(f'movy_campaign_instructions_sum_total {fv(st["total_instructions"])}')
    lines.append(f'movy_campaign_executions_sum_total {fv(st.get("total_executions", math.nan))}')
    lines.append(f'movy_campaign_coverage_hits_total {fv(st.get("total_coverage_hits", math.nan))}')

    lines.append("# HELP movy_runs Active live movy worker processes observed via /proc or ps (NaN on probe error)")
    lines.append("# TYPE movy_runs gauge")
    lines.append(f'movy_runs {fv(st["movy_runs"])}')

    lines.append("# HELP movy_analysis_db_count Canonical and per-package Movy repo-info DBs; presence only")
    lines.append("# TYPE movy_analysis_db_count gauge")
    lines.append(f'movy_analysis_db_count {fv(st.get("movy_analysis_db_count", 0))}')

    lines.append("# HELP z3_sat_models Counterexamples synthesized by Z3 SMT solver")
    lines.append("# TYPE z3_sat_models counter")
    lines.append(f'z3_sat_models {fv(st["z3_sat_models"])}')

    lines.append("# HELP cvc5_sat_models Counterexamples synthesized by cvc5 CryptoMiniSat")
    lines.append("# TYPE cvc5_sat_models counter")
    lines.append(f'cvc5_sat_models {fv(st["cvc5_sat_models"])}')

    lines.append("# HELP sqlite_graph_nodes Rows in SQLITE_ASI_ARCH graph_nodes SQLite mirror; not Kuzu L2; NaN on unavailable or failed read")
    lines.append("# TYPE sqlite_graph_nodes gauge")
    lines.append(f'sqlite_graph_nodes {fv(st["sqlite_graph_nodes"])}')
    lines.append("# HELP sqlite_graph_edges Rows in SQLITE_ASI_ARCH graph_edges SQLite mirror; not Kuzu L2; NaN on unavailable or failed read")
    lines.append("# TYPE sqlite_graph_edges gauge")
    lines.append(f'sqlite_graph_edges {fv(st["sqlite_graph_edges"])}')

    lines.append("# HELP kuzu_nodes Real total nodes across NODE tables in Kuzu L1 (kuzu_db) database (isolated read-only subprocess; distinct from Kuzu L2; NaN if unavailable)")
    lines.append("# TYPE kuzu_nodes gauge")
    lines.append(f'kuzu_nodes {fv(st["kuzu_nodes"])}')
    lines.append("# HELP kuzu_edges Real total relationships across REL tables in Kuzu L1 (kuzu_db) database (isolated read-only subprocess; distinct from Kuzu L2; NaN if unavailable)")
    lines.append("# TYPE kuzu_edges gauge")
    lines.append(f'kuzu_edges {fv(st["kuzu_edges"])}')
    lines.append("# HELP kuzu_tables Real table count in Kuzu L1 (kuzu_db) database via CALL show_tables() (distinct from Kuzu L2; NaN if unavailable)")
    lines.append("# TYPE kuzu_tables gauge")
    lines.append(f'kuzu_tables {fv(st.get("kuzu_tables", math.nan))}')
    for metric in ("kuzu_cpg_nodes", "kuzu_cpg_edges", "kuzu_cpg_tables", "cpg_vector_nodes"):
        lines.append(f"# HELP {metric} Kuzu CPG single-writer snapshot; NaN if missing, stale or unverified")
        lines.append(f"# TYPE {metric} gauge")
        lines.append(f'{metric} {fv(st.get(metric, math.nan) if st.get(metric) is not None else math.nan)}')
    lines.append(f'# kuzu_cpg_snapshot_status {str(st.get("kuzu_cpg_snapshot_status", "NOT_PROBED")).replace(chr(10), " ").replace(chr(13), " ")}')
    lines.append("# HELP kuzu_l2_nodes Lock-free Kuzu L2 node count from /dev/shm/shadow_ipc/kuzu_l2_summary.json (NaN if unavailable)")
    lines.append("# TYPE kuzu_l2_nodes gauge")
    lines.append(f'kuzu_l2_nodes {fv(st.get("kuzu_l2_nodes", math.nan))}')
    lines.append("# HELP kuzu_l2_edges Lock-free Kuzu L2 edge count from /dev/shm/shadow_ipc/kuzu_l2_summary.json (NaN if unavailable)")
    lines.append("# TYPE kuzu_l2_edges gauge")
    lines.append(f'kuzu_l2_edges {fv(st.get("kuzu_l2_edges", math.nan))}')
    lines.append("# HELP kuzu_l2_schema_valid Lock-free Kuzu L2 schema validity flag (1=valid, 0=invalid, NaN if unavailable)")
    lines.append("# TYPE kuzu_l2_schema_valid gauge")
    lines.append(f'kuzu_l2_schema_valid {fv(st.get("kuzu_l2_schema_valid", math.nan))}')

    # PKG-148 Track 05: LadybugDB primary store lbug_* metrics (lock-free summary read;
    # NaN strictly means missing/unmeasured, never measured_zero).
    lbug_summary, _lbug_probe_err = probe_lbug_store_summary(LBUG_STORE_SUMMARY_FILE)
    lbug_counts = {}
    if isinstance(lbug_summary, dict) and isinstance(lbug_summary.get("counts"), dict):
        lbug_counts = lbug_summary["counts"]

    def _lbug_val(key):
        raw = lbug_counts.get(key)
        return fv(raw if raw is not None else math.nan)

    lines.append("# HELP shadow_lbug_nodes LadybugDB primary store total nodes from lbug_store_summary.json (NaN if unavailable; missing != measured_zero)")
    lines.append("# TYPE shadow_lbug_nodes gauge")
    lines.append(f"shadow_lbug_nodes {_lbug_val('ladybug_nodes_total')}")
    lines.append("# HELP shadow_lbug_edges LadybugDB primary store total edges from lbug_store_summary.json (NaN if unavailable)")
    lines.append("# TYPE shadow_lbug_edges gauge")
    lines.append(f"shadow_lbug_edges {_lbug_val('ladybug_edges_total')}")
    lines.append("# HELP shadow_lbug_cpg_ast_facts LadybugDB CPG AstNode facts from lbug_cpg_projection.arrow/summary (NaN if unavailable; supersedes kuzu-backed cpg_ast_facts=0)")
    lines.append("# TYPE shadow_lbug_cpg_ast_facts gauge")
    lines.append(f"shadow_lbug_cpg_ast_facts {_lbug_val('ladybug_cpg_ast_facts')}")
    lines.append("# HELP shadow_lbug_dual_graph_edges LadybugDB Dual-Graph edges (NaN if unavailable)")
    lines.append("# TYPE shadow_lbug_dual_graph_edges gauge")
    lines.append(f"shadow_lbug_dual_graph_edges {_lbug_val('ladybug_dual_graph_edges')}")
    lines.append("# HELP shadow_lbug_stale_count STALE assertion count from the LadybugDB primary summary (NaN if unavailable)")
    lines.append("# TYPE shadow_lbug_stale_count gauge")
    lines.append(f"shadow_lbug_stale_count {_lbug_val('stale_count')}")

    lines.append("# HELP unified_graph_verified_findings Rows in shadow_unified_graph.sqlite3::unified_verified_findings (distinct from Sophia; NaN on error)")
    lines.append("# TYPE unified_graph_verified_findings gauge")
    lines.append(f'unified_graph_verified_findings {fv(st.get("unified_graph_verified_findings", math.nan))}')

    lines.append("# HELP asi_arch_verified_findings_v4 Rows in asi_arch_memory.db::verified_findings_v4 (NaN on error)")
    lines.append("# TYPE asi_arch_verified_findings_v4 gauge")
    lines.append(f'asi_arch_verified_findings_v4 {fv(st.get("asi_arch_verified_findings_v4", math.nan))}')

    lines.append("# HELP sophia_confirmed_episodes Confirmed witness/pattern episodes in asi_arch_memory.db::sophia_episodes (NaN on error)")
    lines.append("# TYPE sophia_confirmed_episodes gauge")
    lines.append(f'sophia_confirmed_episodes {fv(st.get("sophia_confirmed_episodes", math.nan))}')

    lines.append("# HELP sophia_episodes_total Total recorded invariant episodes in Sophia memory (NaN on error)")
    lines.append("# TYPE sophia_episodes_total gauge")
    lines.append(f'sophia_episodes_total {fv(st.get("sophia_episodes", math.nan))}')

    lines.append("# HELP sophia_negative_cache_total Negative cache entries in Sophia memory (NaN on error)")
    lines.append("# TYPE sophia_negative_cache_total gauge")
    lines.append(f'sophia_negative_cache_total {fv(st.get("sophia_negative_cache", math.nan))}')

    lines.append("# HELP sophia_tokens_saved_total Estimated LLM reasoning tokens saved by Sophia memory (NaN on error)")
    lines.append("# TYPE sophia_tokens_saved_total gauge")
    lines.append(f'sophia_tokens_saved_total {fv(st.get("sophia_tokens_saved", math.nan))}')

    lines.append("# HELP graphnosis_nodes Total nodes in Graphnosis unified reasoning topology (NaN on error)")
    lines.append("# TYPE graphnosis_nodes gauge")
    lines.append(f'graphnosis_nodes {fv(st.get("graphnosis_nodes", math.nan))}')

    lines.append("# HELP graphnosis_edges Total directed edges in Graphnosis reasoning topology (NaN on error)")
    lines.append("# TYPE graphnosis_edges gauge")
    lines.append(f'graphnosis_edges {fv(st.get("graphnosis_edges", math.nan))}')

    lines.append("# HELP graphnosis_assertions Total formal invariant assertions encoded in topology (NaN on error)")
    lines.append("# TYPE graphnosis_assertions gauge")
    lines.append(f'graphnosis_assertions {fv(st.get("graphnosis_assertions", math.nan))}')

    lines.append("# HELP graphnosis_matroid_rank Matroid graphic independence rank (|V| - c) (NaN on error)")
    lines.append("# TYPE graphnosis_matroid_rank gauge")
    lines.append(f'graphnosis_matroid_rank {fv(st.get("graphnosis_matroid_rank", math.nan))}')

    lines.append("# HELP graphnosis_spectral_laplacian_trace Trace of Combinatorial Graph Laplacian L = D - A (NaN on error)")
    lines.append("# TYPE graphnosis_spectral_laplacian_trace gauge")
    lines.append(f'graphnosis_spectral_laplacian_trace {fv(st.get("graphnosis_spectral_laplacian_trace", math.nan))}')

    lines.append("# HELP graphnosis_spectral_laplacian_fiedler Algebraic connectivity lambda_2 (Fiedler eigenvalue) (NaN on error)")
    lines.append("# TYPE graphnosis_spectral_laplacian_fiedler gauge")
    lines.append(f'graphnosis_spectral_laplacian_fiedler {fv(st.get("graphnosis_spectral_laplacian_fiedler", math.nan))}')

    lines.append("# HELP graphnosis_ricci_curvature_mean Mean Forman-Ricci discrete curvature across edges (NaN on error)")
    lines.append("# TYPE graphnosis_ricci_curvature_mean gauge")
    lines.append(f'graphnosis_ricci_curvature_mean {fv(st.get("graphnosis_ricci_curvature_mean", math.nan))}')

    lines.append("# HELP neo4j_dual_graph_nodes Neo4j nodes labeled DualGraphNode only; not all database nodes; NaN on unavailable or failed read")
    lines.append("# TYPE neo4j_dual_graph_nodes gauge")
    lines.append(f'neo4j_dual_graph_nodes {fv(st["neo4j_dual_graph_nodes"])}')
    lines.append("# HELP neo4j_relationships All directed Neo4j relationships; not restricted to verified or DualGraph entities; NaN on unavailable or failed read")
    lines.append("# TYPE neo4j_relationships gauge")
    lines.append(f'neo4j_relationships {fv(st["neo4j_relationships"])}')

    lines.append("# HELP neo4j_nodes_total Deprecated alias of neo4j_dual_graph_nodes; DualGraphNode label subset, not all Neo4j nodes")
    lines.append("# TYPE neo4j_nodes_total gauge")
    lines.append(f'neo4j_nodes_total {fv(st.get("neo4j_nodes", math.nan))}')

    lines.append("# HELP neo4j_edges_total Deprecated alias of neo4j_relationships; all directed relationships, not only verified or DualGraph")
    lines.append("# TYPE neo4j_edges_total gauge")
    lines.append(f'neo4j_edges_total {fv(st.get("neo4j_edges", math.nan))}')

    lines.append("# HELP neo4j_dual_graph_synced Legacy presence flag: one when DualGraphNode count is positive; NaN on unavailable or failed read")
    lines.append("# TYPE neo4j_dual_graph_synced gauge")
    lines.append(f'neo4j_dual_graph_synced {fv(st.get("neo4j_dual_graph_synced", math.nan))}')

    lines.append("# HELP parallax_anomalous_extractions Total verified exploits over 100 USD")
    lines.append("# TYPE parallax_anomalous_extractions counter")
    lines.append(f'parallax_anomalous_extractions {fv(st["parallax_extractions"])}')

    lines.append("# HELP shadow_live_e3_bounties Live E3 (>$100) verified bounties reported by shadow-rust-controller (NaN if summary missing/unreadable)")
    lines.append("# TYPE shadow_live_e3_bounties gauge")
    lines.append(f'shadow_live_e3_bounties {fv(st.get("live_e3_bounties", math.nan))}')

    lines.append("# HELP shadow_live_e2_witnesses Live E2 sub-threshold technical witnesses reported by shadow-rust-controller (NaN if summary missing/unreadable)")
    lines.append("# TYPE shadow_live_e2_witnesses gauge")
    lines.append(f'shadow_live_e2_witnesses {fv(st.get("live_e2_witnesses", math.nan))}')

    lines.append("# HELP shadow_live_gate_candidates Live candidate findings evaluated by Anti-FP/ValidationGate (NaN if summary missing/unreadable)")
    lines.append("# TYPE shadow_live_gate_candidates gauge")
    lines.append(f'shadow_live_gate_candidates {fv(st.get("live_gate_candidates", math.nan))}')

    lines.append("# HELP shadow_live_rejected_fps Live candidate rejections blocked by Anti-FP/ValidationGate (NaN if summary missing/unreadable)")
    lines.append("# TYPE shadow_live_rejected_fps gauge")
    lines.append(f'shadow_live_rejected_fps {fv(st.get("live_rejected_fps", math.nan))}')

    lines.append("# HELP sui_fork_checkpoint Current replayed checkpoint sequence (NaN if fork down or probe fails)")
    lines.append("# TYPE sui_fork_checkpoint gauge")
    lines.append(f'sui_fork_checkpoint {fv(st["sui_fork_checkpoint"])}')

    lines.append("# HELP neo4j_7687_listening Local Neo4j Bolt graph database listening state (NaN on socket error)")
    lines.append("# TYPE neo4j_7687_listening gauge")
    lines.append(f'neo4j_7687_listening {fv(st.get("neo4j_7687_listening"))}')

    lines.append("# HELP sui_fork_9002_listening Local Sui Fork replayer daemon listening state (NaN on socket error)")
    lines.append("# TYPE sui_fork_9002_listening gauge")
    lines.append(f'sui_fork_9002_listening {fv(st.get("sui_fork_9002_listening"))}')

    lines.append("# HELP sui_fork_9005_listening Local Sui Fork secondary replayer daemon listening state (NaN on socket error)")
    lines.append("# TYPE sui_fork_9005_listening gauge")
    lines.append(f'sui_fork_9005_listening {fv(st.get("sui_fork_9005_listening"))}')

    lines.append("shadow_ipc_status 1")

    prom_content = "\n".join(lines) + "\n"

    tmp_prom = METRICS_FILE + ".tmp"
    with open(tmp_prom, "w", encoding="utf-8") as f:
        f.write(prom_content)
    os.replace(tmp_prom, METRICS_FILE)

    tmp_json = LIVE_STATE_FILE + ".tmp"
    with open(tmp_json, "w", encoding="utf-8") as f:
        json.dump(sanitize_json_state(st), f, indent=2, allow_nan=False)
    os.replace(tmp_json, LIVE_STATE_FILE)

    return prom_content


class PrometheusMetricsHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path in ["/metrics", "/metrics/"]:
            collect_telemetry()
            body = write_prometheus_metrics().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif url.path in ["/health", "/healthz"]:
            resp = json.dumps({"status": "UP", "ipc": SHM_DIR, "port": PROMETHEUS_PORT}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)
        elif url.path in ["/state", "/live_state.json"]:
            collect_telemetry()
            with STATE_LOCK:
                resp = json.dumps(sanitize_json_state(GLOBAL_STATE), indent=2, allow_nan=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"404 Not Found")

    def log_message(self, format, *args):
        return


def run_http_server():
    server = HTTPServer(("0.0.0.0", PROMETHEUS_PORT), PrometheusMetricsHandler)
    server.serve_forever()


def closed_loop_feedback_cycle():
    """Read-only guard: :9090 telemetry engine NEVER mutates Movy queues, SQLite DBs,
    or parallax_anomalous_extractions. Legacy dummy always-SAT & 0xefe8::flash_loan
    injection permanently removed (V13 E0.6 / Paket C)."""
    return {
        "status": "READ_ONLY_TELEMETRY_MODE",
        "files_created": 0,
        "sqlite_writes": 0,
        "parallax_increments": 0,
    }


_LEONTIEF_SEEN_KEYS_LOCK = threading.Lock()
_LEONTIEF_SEEN_KEYS: set[str] = set()


def _resolve_active_leontief_memory_dir(memory_dir=None):
    if memory_dir is not None:
        return Path(memory_dir).resolve()
    if os.path.isdir(DATA_DIR):
        return Path(MEMORY_DIR).resolve()
    local_mem = Path(_REPO_ROOT) / "data" / "memory"
    if local_mem.parent.is_dir():
        return local_mem.resolve()
    return None


def _collect_new_live_findings_for_leontief(
    *,
    sqlite_asi_arch=None,
    sqlite_unified=None,
    movy_runs_dir=None,
    verified_crashes_json=None,
    latest_bounties_json=None,
    live_findings_summary_json=None,
):
    """Read-only collection of non-synthetic Knowdit/Skry/MoveScanner/Movy/SMT findings."""
    findings = []
    asi_db = SQLITE_ASI_ARCH if sqlite_asi_arch is None else str(sqlite_asi_arch)
    uni_db = SQLITE_UNIFIED if sqlite_unified is None else str(sqlite_unified)
    runs_dir = MOVY_RUNS_DIR if movy_runs_dir is None else str(movy_runs_dir)
    crashes_p = VERIFIED_CRASHES_JSON if verified_crashes_json is None else str(verified_crashes_json)
    bounties_p = LATEST_BOUNTIES_JSON if latest_bounties_json is None else str(latest_bounties_json)
    live_sum_p = LIVE_FINDINGS_SUMMARY_JSON if live_findings_summary_json is None else str(live_findings_summary_json)

    # 1. SQLite asi_arch_memory.db::verified_findings_v4 (read-only)
    if asi_db and os.path.isfile(asi_db):
        conn = None
        try:
            conn = open_sqlite_ro(asi_db)
            has_tbl = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='verified_findings_v4'"
            ).fetchone()
            if has_tbl:
                cols = {r[1] for r in conn.execute("PRAGMA table_info(verified_findings_v4)").fetchall()}
                wanted = [c for c in ("finding_id", "protocol", "affected_target", "target_protocol", "target_module", "gate_status", "bounty_estimate_usd", "tvl_risk_usd") if c in cols]
                if wanted:
                    for row in conn.execute(f"SELECT {', '.join(wanted)} FROM verified_findings_v4").fetchall():
                        rec = dict(zip(wanted, row))
                        gate = str(rec.get("gate_status") or "").upper()
                        if gate and gate not in ("WITNESS_CONFIRMED", "E2_TECHNICAL", "E3_VERIFIED", "CONFIRMED"):
                            continue
                        blob = " ".join(str(rec.get(k) or "") for k in wanted).lower()
                        if any(m in blob for m in _SYNTHETIC_FINDING_MARKERS):
                            continue
                        proto = str(rec.get("protocol") or rec.get("target_protocol") or rec.get("affected_target") or "unknown")
                        usd = float(rec.get("bounty_estimate_usd") or rec.get("tvl_risk_usd") or 0.0)
                        fid = str(rec.get("finding_id") or "")
                        findings.append(
                            {
                                "canonical_finding_key": fid or hashlib.sha256(f"v4|{proto}|{blob}".encode("utf-8")).hexdigest(),
                                "evidence_tier": "E3_VERIFIED" if usd > 100.0 else "E2_TECHNICAL",
                                "protocol": proto,
                                "module": str(rec.get("target_module") or rec.get("affected_target") or "core"),
                                "function": "verified_finding",
                                "detector": gate or "VERIFIED_FINDING_V4",
                                "frameworks": ["rust_controller"],
                                "net_extraction_usd": usd,
                                "simulated_or_mock": False,
                                "summary": f"verified_findings_v4 {fid} ({proto})",
                            }
                        )
        except Exception:
            pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    # 2. SQLite shadow_unified_graph.sqlite3::unified_verified_findings (read-only)
    if uni_db and os.path.isfile(uni_db):
        conn = None
        try:
            conn = open_sqlite_ro(uni_db)
            has_tbl = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='unified_verified_findings'"
            ).fetchone()
            if has_tbl:
                cols = [r[1] for r in conn.execute("PRAGMA table_info(unified_verified_findings)").fetchall()]
                if cols:
                    sel = cols[:8]
                    for row in conn.execute(f"SELECT {', '.join(sel)} FROM unified_verified_findings").fetchall():
                        rec = dict(zip(sel, row))
                        blob = " ".join(str(v or "") for v in rec.values()).lower()
                        if any(m in blob for m in _SYNTHETIC_FINDING_MARKERS):
                            continue
                        fid = str(rec.get("finding_id") or rec.get("id") or "")
                        proto = str(rec.get("protocol") or rec.get("target") or "unknown")
                        findings.append(
                            {
                                "canonical_finding_key": fid or hashlib.sha256(f"uni|{proto}|{blob}".encode("utf-8")).hexdigest(),
                                "evidence_tier": "E2_TECHNICAL",
                                "protocol": proto,
                                "module": str(rec.get("module") or "unified_graph"),
                                "function": str(rec.get("function") or "entry"),
                                "detector": str(rec.get("detector") or "UNIFIED_VERIFIED"),
                                "frameworks": ["unified_graph"],
                                "net_extraction_usd": 0.0,
                                "simulated_or_mock": False,
                                "summary": f"unified_verified_findings {fid} ({proto})",
                            }
                        )
        except Exception:
            pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    # 3. Grounded Dual-Solver SMT races (solver_racing_metrics.json)
    solver_metrics = os.path.join(runs_dir, "solver_racing_metrics.json") if runs_dir else ""
    if solver_metrics and os.path.isfile(solver_metrics):
        try:
            with open(solver_metrics, "r", encoding="utf-8") as sf:
                sdata = json.load(sf)
            for race in sdata.get("recent_races") or []:
                if not isinstance(race, dict) or race.get("grounded") is not True:
                    continue
                z3_sat = (race.get("z3") or {}).get("status") == "SAT"
                c5_sat = (race.get("cvc5") or {}).get("status") == "SAT"
                if not (z3_sat or c5_sat):
                    continue
                proto = str(race.get("target") or "multi_target")
                pred = str(race.get("predicate") or race.get("obligation") or "grounded_smt")
                findings.append(
                    {
                        "evidence_tier": "E2_TECHNICAL",
                        "protocol": proto,
                        "module": "smt2_race",
                        "function": pred,
                        "detector": f"SMT_SAT_{str(race.get('winner') or 'DUAL').upper()}",
                        "frameworks": [fw for fw, flag in (("z3", z3_sat), ("cvc5", c5_sat)) if flag],
                        "net_extraction_usd": 0.0,
                        "simulated_or_mock": False,
                        "summary": f"Grounded SMT SAT ({proto}::{pred})",
                    }
                )
        except Exception:
            pass

    # 4. Orthogonal static/formal scan summary (Knowdit / Skry / MoveScanner / SuiProver)
    orth_summary = os.path.join(runs_dir, "orthogonal_scan_summary.json") if runs_dir else ""
    if orth_summary and os.path.isfile(orth_summary):
        try:
            with open(orth_summary, "r", encoding="utf-8") as of:
                odata = json.load(of)
            for tname, tinfo in (odata.get("targets") or {}).items():
                if not isinstance(tinfo, dict):
                    continue
                if int(tinfo.get("move_scanner_findings") or 0) > 0:
                    findings.append(
                        {
                            "evidence_tier": "E1_STATIC",
                            "protocol": tname,
                            "module": "move_scanner",
                            "function": "scan",
                            "detector": "MOVESCANNER_CLI_FINDING",
                            "frameworks": ["move_scanner"],
                            "simulated_or_mock": False,
                            "summary": f"MoveScanner findings={tinfo.get('move_scanner_findings')} on {tname}",
                        }
                    )
                if int(tinfo.get("skry_violations") or 0) > 0:
                    findings.append(
                        {
                            "evidence_tier": "E1_STATIC",
                            "protocol": tname,
                            "module": "skry_datalog",
                            "function": "analyze",
                            "detector": "SKRY_DATALOG_VIOLATION",
                            "frameworks": ["skry"],
                            "simulated_or_mock": False,
                            "summary": f"Skry violations={tinfo.get('skry_violations')} on {tname}",
                        }
                    )
                if int(tinfo.get("knowdit_findings") or 0) > 0:
                    findings.append(
                        {
                            "evidence_tier": "E1_STATIC",
                            "protocol": tname,
                            "module": "knowdit",
                            "function": "analyze",
                            "detector": "KNOWDIT_STATIC_FINDING",
                            "frameworks": ["knowdit"],
                            "simulated_or_mock": False,
                            "summary": f"Knowdit findings={tinfo.get('knowdit_findings')} on {tname}",
                        }
                    )
                if tinfo.get("sui_prover_status") == "COUNTEREXAMPLE_FOUND":
                    findings.append(
                        {
                            "evidence_tier": "E2_TECHNICAL",
                            "protocol": tname,
                            "module": "sui_prover",
                            "function": "ensures_check",
                            "detector": "SUI_PROVER_COUNTEREXAMPLE",
                            "frameworks": ["sui_prover"],
                            "simulated_or_mock": False,
                            "summary": f"sui-prover counterexample on {tname}",
                        }
                    )
        except Exception:
            pass

    # 5. JSON finding feeds (verified crashes / bounties / live controller summary)
    for jpath, fw_name, tier in (
        (crashes_p, "movy", "E2_TECHNICAL"),
        (bounties_p, "parallax", "E3_VERIFIED"),
        (live_sum_p, "rust_controller", "E2_TECHNICAL"),
    ):
        if not jpath or not os.path.isfile(jpath):
            continue
        try:
            with open(jpath, "r", encoding="utf-8") as jf:
                jdata = json.load(jf)
            items = jdata if isinstance(jdata, list) else (jdata.get("findings") or jdata.get("recent_findings") or jdata.get("crashes") or jdata.get("bounties") or [])
            for item in items:
                if not isinstance(item, dict) or item.get("simulated_or_mock") is True:
                    continue
                blob = json.dumps(item, sort_keys=True, default=str).lower()
                if any(m in blob for m in _SYNTHETIC_FINDING_MARKERS):
                    continue
                proto = str(item.get("protocol") or item.get("target") or item.get("affected_target") or "unknown")
                findings.append(
                    {
                        "canonical_finding_key": item.get("canonical_finding_key") or item.get("finding_id") or item.get("blake3_digest"),
                        "evidence_tier": str(item.get("evidence_tier") or tier),
                        "protocol": proto,
                        "module": str(item.get("module") or fw_name),
                        "function": str(item.get("function") or "entry"),
                        "detector": str(item.get("detector") or item.get("oracle") or f"{fw_name.upper()}_FINDING"),
                        "frameworks": [fw_name],
                        "net_extraction_usd": float(item.get("net_extraction_usd") or item.get("bounty_estimate_usd") or 0.0),
                        "simulated_or_mock": False,
                        "summary": str(item.get("summary") or f"{fw_name} finding on {proto}")[:300],
                    }
                )
        except Exception:
            pass

    return findings


def sync_live_findings_to_leontief_priors(
    *,
    memory_dir=None,
    ipc_dir=None,
    movy_runs_dir=None,
    sqlite_asi_arch=None,
    sqlite_unified=None,
    verified_crashes_json=None,
    latest_bounties_json=None,
    live_findings_summary_json=None,
):
    """Consume new verified findings and trigger t->t+1 Leontief prior recomputation atomically.

    Guarded by try/except so the :9090 daemon never crashes on transient errors.
    """
    mem_dir = _resolve_active_leontief_memory_dir(memory_dir)
    if mem_dir is None:
        return {"status": "SKIPPED_NO_ACTIVE_MEMORY_DIR", "ingested_count": 0, "errors": 0}

    try:
        from edge_memory.sync_unified_multi_graph import (
            ingest_verified_finding_and_recompute_priors,
            is_calibration_finding_record,
        )
    except Exception as imp_exc:
        return {"status": "IMPORT_GUARD_SKIPPED", "ingested_count": 0, "errors": 1, "error": str(imp_exc)}

    eff_ipc = Path(ipc_dir or os.environ.get("SHADOW_IPC_DIR") or os.environ.get("SHADOW_IPC_ROOT") or SHM_DIR).resolve()
    candidates = _collect_new_live_findings_for_leontief(
        sqlite_asi_arch=sqlite_asi_arch,
        sqlite_unified=sqlite_unified,
        movy_runs_dir=movy_runs_dir,
        verified_crashes_json=verified_crashes_json,
        latest_bounties_json=latest_bounties_json,
        live_findings_summary_json=live_findings_summary_json,
    )
    if not candidates:
        return {"status": "NO_NEW_FINDINGS", "memory_dir": str(mem_dir), "ipc_dir": str(eff_ipc), "ingested_count": 0, "errors": 0}

    ledger_path = mem_dir / "verified_findings_ledger.jsonl"
    known_keys: set[str] = set()
    try:
        if ledger_path.is_file():
            for line in ledger_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                if not line.strip():
                    continue
                try:
                    ck = json.loads(line).get("canonical_finding_key")
                    if ck:
                        known_keys.add(str(ck))
                except Exception:
                    continue
    except Exception:
        pass

    ingested_count = 0
    errors = 0
    last_recompute = None

    prev_ipc_root = os.environ.get("SHADOW_IPC_ROOT")
    prev_ipc_dir = os.environ.get("SHADOW_IPC_DIR")
    override_ipc = ipc_dir is not None or (prev_ipc_root is None and prev_ipc_dir is None)
    if override_ipc:
        os.environ["SHADOW_IPC_ROOT"] = str(eff_ipc)
        os.environ["SHADOW_IPC_DIR"] = str(eff_ipc)
    try:
        for finding in candidates:
            if finding.get("simulated_or_mock") is True or is_calibration_finding_record(finding):
                continue
            key_mat = (
                f"{finding.get('protocol', '')}|{finding.get('module', '')}|"
                f"{finding.get('function', '')}|{finding.get('detector', finding.get('rule', ''))}"
            )
            canon_key = str(finding.get("canonical_finding_key") or hashlib.sha256(key_mat.encode("utf-8")).hexdigest())
            with _LEONTIEF_SEEN_KEYS_LOCK:
                if canon_key in known_keys or canon_key in _LEONTIEF_SEEN_KEYS:
                    continue
            try:
                res = ingest_verified_finding_and_recompute_priors(mem_dir, finding)
                with _LEONTIEF_SEEN_KEYS_LOCK:
                    _LEONTIEF_SEEN_KEYS.add(canon_key)
                known_keys.add(canon_key)
                ingested_count += 1
                last_recompute = res.get("leontief_recompute") if isinstance(res, dict) else None
            except Exception:
                errors += 1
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
        "errors": errors,
        "last_recompute": last_recompute,
    }


def run_diagnose():
    init_ipc()
    collect_telemetry()
    with STATE_LOCK:
        st = dict(GLOBAL_STATE)

    st["prometheus_9090_listening"] = check_port_open("127.0.0.1", PROMETHEUS_PORT)

    macro_file = "/dev/shm/shadow_ipc/macro_math_and_796_matrix.json"
    if os.path.exists(macro_file):
        try:
            with open(macro_file, "r", encoding="utf-8") as mf:
                mdata = json.load(mf)
            st["macro_math_and_796_matrix_present"] = True
            st["macro_math_summary"] = {
                "total_focused_triplets": mdata.get("combinatorial_reduction", {}).get("total_focused_missions"),
                "noise_reduction_pct": mdata.get("combinatorial_reduction", {}).get("noise_reduction_pct"),
                "markov_expected_steps": mdata.get("markov_chain", {}).get("expected_steps_E_T_S0"),
                "gate_b_bayesian_precision": mdata.get("skry_gate_b", {}).get("analytical_dual_witness_precision"),
            }
        except Exception as e:
            st["macro_math_and_796_matrix_present"] = False
            st["macro_math_error"] = str(e)
    else:
        st["macro_math_and_796_matrix_present"] = False

    print(json.dumps(sanitize_json_state(st), indent=2, allow_nan=False))
    sys.exit(0)


def main():
    if "--diagnose" in sys.argv:
        run_diagnose()
        return

    print("[*] Initializing Project SHADOW Honest Read-Only Telemetry Engine (:9090, V13)...", flush=True)
    init_ipc()

    collect_telemetry()
    write_prometheus_metrics()
    try:
        sync_live_findings_to_leontief_priors()
    except Exception as leontief_init_err:
        print(f"[!] Guarded Leontief t->t+1 init sync note: {leontief_init_err}", flush=True)
    print(f"[+] Zero-Copy IPC initialized at {SHM_DIR}", flush=True)
    print(f"[+] Prometheus metrics written to {METRICS_FILE}", flush=True)

    t_http = threading.Thread(target=run_http_server, daemon=True)
    t_http.start()
    print(f"[+] Prometheus HTTP exporter listening on 0.0.0.0:{PROMETHEUS_PORT}/metrics", flush=True)

    print("[+] Entering read-only telemetry loop (10s cadence)...", flush=True)
    loop_count = 0
    while True:
        try:
            time.sleep(10)
            loop_count += 1
            collect_telemetry()
            write_prometheus_metrics()
            try:
                sync_live_findings_to_leontief_priors()
            except Exception as leontief_loop_err:
                print(f"[!] Guarded Leontief t->t+1 loop sync note: {leontief_loop_err}", flush=True)

            if loop_count % 6 == 0:
                with STATE_LOCK:
                    print(
                        f"[*] [T={time.strftime('%H:%M:%S')}] Movy Workers: {format_prom_value(GLOBAL_STATE['movy_runs'])} | "
                        f"Active Seeds: {format_prom_value(GLOBAL_STATE['total_seeds'])} | Aborts: {format_prom_value(GLOBAL_STATE['total_abort_seeds'])} | "
                        f"Cycles: {format_prom_value(GLOBAL_STATE['total_cycles'])} | Z3 SAT: {format_prom_value(GLOBAL_STATE['z3_sat_models'])} | "
                        f"cvc5 SAT: {format_prom_value(GLOBAL_STATE['cvc5_sat_models'])} | Kuzu L1: {format_prom_value(GLOBAL_STATE['kuzu_nodes'])}N/{format_prom_value(GLOBAL_STATE['kuzu_edges'])}E | "
                        f"Kuzu L2: {format_prom_value(GLOBAL_STATE['kuzu_l2_nodes'])}N/{format_prom_value(GLOBAL_STATE['kuzu_l2_edges'])}E | "
                        f"SQLite Graph Mirror Edges: {format_prom_value(GLOBAL_STATE['sqlite_graph_edges'])}",
                        flush=True,
                    )
        except KeyboardInterrupt:
            print("[*] Engine exiting.", flush=True)
            break
        except Exception as e:
            print(f"[!] Exception in loop: {e}", flush=True)


if __name__ == "__main__":
    main()
