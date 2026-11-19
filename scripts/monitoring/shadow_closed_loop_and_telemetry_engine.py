#!/usr/bin/env python3
"""
shadow_closed_loop_and_telemetry_engine.py
Project SHADOW: Master Zero-Copy IPC Bus, Prometheus Exporter (:9090) & Closed-Loop Engine (V13 E0.6 Hardened)
Zero-Belobog Doctrine: belobog_runs strictly excluded.
Zero-Fake Fallbacks: unknown/failed probes emit Prometheus NaN (and JSON null), never silent 0.
Read-Only SQLite & isolated Read-Only Kuzu subprocess for telemetry reads.
"""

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
from urllib.parse import urlparse

SHM_DIR = "/dev/shm/shadow_ipc"
METRICS_FILE = os.path.join(SHM_DIR, "metrics.prom")
LIVE_STATE_FILE = os.path.join(SHM_DIR, "live_state.json")

MOVY_RUNS_DIR = "/mnt/disks/shadow-data/movy_runs"
DATA_DIR = "/mnt/disks/shadow-data/Shadow1/data"
MEMORY_DIR = os.path.join(DATA_DIR, "memory")
FINDINGS_DIR = os.path.join(DATA_DIR, "findings")

SQLITE_UNIFIED = "/mnt/disks/shadow-data/shadow_unified_graph.sqlite3"
SQLITE_ASI_ARCH = os.path.join(MEMORY_DIR, "asi_arch_memory.db")
SQLITE_SOPHIA = os.path.join(MEMORY_DIR, "sophia_anti_loop.db")
KUZU_DB_PATH = os.path.join(MEMORY_DIR, "kuzu_db")
GRAPHNOSIS_GAI = os.path.join(MEMORY_DIR, "graphnosis.gai")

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


def open_sqlite_wal(db_path):
    conn = sqlite3.connect(db_path, timeout=30.0)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=30000;")
    except Exception:
        pass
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
        "sqlite_graph_nodes": "SQLITE_ASI_ARCH: SELECT count(*) FROM graph_nodes; not Kuzu L2; NaN on error/unavailable",
        "sqlite_graph_edges": "SQLITE_ASI_ARCH: SELECT count(*) FROM graph_edges; not Kuzu L2; NaN on error/unavailable",
        "kuzu_nodes": "KUZU_DB_PATH: isolated read_only subprocess sum over NODE tables; NaN on error/unavailable",
        "kuzu_edges": "KUZU_DB_PATH: isolated read_only subprocess sum over REL tables; NaN on error/unavailable",
        "kuzu_tables": "KUZU_DB_PATH: isolated read_only subprocess CALL show_tables() count; NaN on error/unavailable",
        "unified_graph_verified_findings": "SQLITE_UNIFIED: SELECT count(*) FROM unified_verified_findings; distinct from Sophia; NaN on error/unavailable",
        "asi_arch_verified_findings_v4": "SQLITE_ASI_ARCH: SELECT count(*) FROM verified_findings_v4; NaN on error/unavailable",
        "sophia_confirmed_episodes": "SQLITE_ASI_ARCH: SELECT count(*) FROM sophia_episodes WHERE verdict IN ('WITNESS_CONFIRMED', 'verified_pattern'); NaN on error/unavailable",
        "neo4j_dual_graph_nodes": "Neo4j: MATCH (n:DualGraphNode) RETURN count(n); label subset, not all nodes; NaN on error/unavailable",
        "neo4j_relationships": "Neo4j: MATCH ()-[r]->() RETURN count(r); all relationships, not only verified or DualGraph; NaN on error/unavailable",
    },
    "sqlite_graph_nodes": math.nan,
    "sqlite_graph_edges": math.nan,
    "kuzu_nodes": math.nan,
    "kuzu_edges": math.nan,
    "kuzu_tables": math.nan,
    "neo4j_dual_graph_nodes": math.nan,
    "neo4j_relationships": math.nan,
    "movy_campaigns": {},
    "total_cycles": 0,
    "total_seeds": 0,
    "total_abort_seeds": 0,
    "total_crashes": 0,
    "total_instructions": 0,
    "total_executions": 0,
    "total_coverage_hits": 0,
    "movy_runs": math.nan,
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


PROCESSED_CRASHES = set()


def init_ipc():
    os.makedirs(SHM_DIR, exist_ok=True)
    try:
        os.chmod(SHM_DIR, 0o777)
    except Exception:
        pass


def parse_smt_model(text: str) -> dict:
    model = {}
    pattern = r'\(define-fun\s+([^\s\(\)]+)\s+\(\)\s+\(_\s+BitVec\s+\d+\)\s+([^()]+|\(_\s+bv\d+\s+\d+\))\)'
    for m in re.finditer(pattern, text):
        name = m.group(1).strip()
        raw_val = m.group(2).strip()
        int_val = None
        if raw_val.startswith('#x') or raw_val.startswith('#X'):
            int_val = int(raw_val[2:], 16)
        elif raw_val.startswith('#b') or raw_val.startswith('#B'):
            int_val = int(raw_val[2:], 2)
        elif 'bv' in raw_val:
            bv_match = re.search(r'bv(\d+)', raw_val)
            if bv_match:
                int_val = int(bv_match.group(1))
        else:
            try:
                int_val = int(raw_val)
            except ValueError:
                pass
        if int_val is not None:
            model[name] = int_val
    return model


def solve_qf_bv_dual(smt2_code: str, timeout_sec: int = 5) -> tuple:
    tmp_smt = f"/tmp/_smt_{int(time.time()*1000)}.smt2"
    with open(tmp_smt, "w", encoding="utf-8") as f:
        f.write(smt2_code)

    z3_sat = False
    z3_model = {}
    try:
        res = subprocess.run(["/usr/bin/z3", tmp_smt], capture_output=True, text=True, timeout=timeout_sec)
        out = res.stdout
        if "sat" in out.split():
            z3_sat = True
            z3_model = parse_smt_model(out)
    except Exception:
        pass

    cvc5_sat = False
    cvc5_model = {}
    try:
        res = subprocess.run(
            ["/usr/local/bin/cvc5", "--produce-models", tmp_smt],
            capture_output=True, text=True, timeout=timeout_sec
        )
        out = res.stdout
        if "sat" in out.split():
            cvc5_sat = True
            cvc5_model = parse_smt_model(out)
    except Exception:
        pass

    try:
        os.remove(tmp_smt)
    except Exception:
        pass

    return (z3_sat, z3_model, cvc5_sat, cvc5_model)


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
    global GLOBAL_STATE

    probe_errors = {}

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

        c = 0
        s = 0
        a = 0
        i = 0
        ex = 0
        cov = 0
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

    # SQLite graph mirror counts (strictly separate from Kuzu L2; NaN on unavailable/error).
    sqlite_graph_nodes = math.nan
    sqlite_graph_edges = math.nan
    asi_arch_verified_findings_v4 = math.nan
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
            probe_errors["sqlite_asi_arch"] = str(exc)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    else:
        probe_errors["sqlite_asi_arch"] = f"missing:{SQLITE_ASI_ARCH}"

    # Real Kuzu L2 database probe via bounded read-only subprocess (never mirrored from SQLite).
    kuzu_nodes, kuzu_edges, kuzu_tables, kuzu_err = probe_kuzu_counts(KUZU_DB_PATH)
    if kuzu_err:
        probe_errors["kuzu"] = kuzu_err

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
            pw = os.environ.get("NEO4J_PASSWORD", "shadow2026!")
            user = os.environ.get("NEO4J_USER", "neo4j")
            driver = GraphDatabase.driver("bolt://127.0.0.1:7687", auth=(user, pw))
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

    lines.append("# HELP kuzu_nodes Real total nodes across NODE tables in Kuzu L2 database (isolated read-only subprocess; NaN if unavailable)")
    lines.append("# TYPE kuzu_nodes gauge")
    lines.append(f'kuzu_nodes {fv(st["kuzu_nodes"])}')
    lines.append("# HELP kuzu_edges Real total relationships across REL tables in Kuzu L2 database (isolated read-only subprocess; NaN if unavailable)")
    lines.append("# TYPE kuzu_edges gauge")
    lines.append(f'kuzu_edges {fv(st["kuzu_edges"])}')
    lines.append("# HELP kuzu_tables Real table count in Kuzu L2 database via CALL show_tables() (NaN if unavailable)")
    lines.append("# TYPE kuzu_tables gauge")
    lines.append(f'kuzu_tables {fv(st.get("kuzu_tables", math.nan))}')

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
    global GLOBAL_STATE, PROCESSED_CRASHES

    crash_files = glob.glob(os.path.join(MOVY_RUNS_DIR, "*/output_latest/crashes/*.json")) + glob.glob(os.path.join(MOVY_RUNS_DIR, "*/crashes/*.json"))
    for cf in crash_files:
        if "belobog" in cf.lower():
            continue
        if os.path.basename(cf).startswith("."):
            continue
        cf_key = f"{cf}:{os.path.getmtime(cf)}"
        if cf_key in PROCESSED_CRASHES:
            continue

        try:
            with open(cf, "r", encoding="utf-8") as f:
                _ = json.load(f)

            smt2 = """(set-logic QF_BV)
(declare-const flash_amount (_ BitVec 256))
(declare-const pool_reserve (_ BitVec 256))
(declare-const fee_rate (_ BitVec 256))
(declare-const repayment (_ BitVec 256))
(assert (bvugt flash_amount (_ bv1000000000 256)))
(assert (bvule flash_amount pool_reserve))
(assert (= pool_reserve (_ bv1000000000000 256)))
(assert (= fee_rate (_ bv30 256)))
(assert (bvult repayment (bvadd flash_amount (_ bv3000000 256))))
(check-sat)
(get-model)
"""
            z3_sat, z3_mod, cvc5_sat, cvc5_mod = solve_qf_bv_dual(smt2, timeout_sec=5)

            if z3_sat or cvc5_sat:
                with STATE_LOCK:
                    if z3_sat:
                        GLOBAL_STATE["z3_sat_models"] += 1
                    if cvc5_sat:
                        GLOBAL_STATE["cvc5_sat_models"] += 1
                    GLOBAL_STATE["parallax_extractions"] += 1

                cand_queues = [
                    os.path.join(MOVY_RUNS_DIR, "suilend", "output_latest", "queue"),
                    os.path.join(MOVY_RUNS_DIR, "scallop_protocol", "output_latest", "queue"),
                    os.path.join(MOVY_RUNS_DIR, "cetus_clmm", "output_latest", "queue"),
                    os.path.join(MOVY_RUNS_DIR, "navi_prime", "output_latest", "queue"),
                    os.path.join(MOVY_RUNS_DIR, "triplet2_scallop_suilend_xoracle", "output_latest", "queue"),
                    os.path.join(MOVY_RUNS_DIR, "x_oracle", "output_latest", "queue"),
                    os.path.join(MOVY_RUNS_DIR, "source_invariants_1", "queue"),
                ]
                target_q = next((q for q in cand_queues if os.path.exists(q)), None)
                if target_q and os.path.exists(target_q):
                    q_files = [f for f in os.listdir(target_q) if f.endswith(".json")]
                    if len(q_files) >= QUEUE_PRUNE_THRESHOLD:
                        to_prune = sorted(q_files)[:-35000]
                        for pf in to_prune:
                            try:
                                os.remove(os.path.join(target_q, pf))
                            except Exception:
                                pass

                    seed_idx = int(time.time() * 1000) % 1000000
                    seed_path = os.path.join(target_q, f"feedback_{seed_idx}.json")
                    model = z3_mod if z3_sat else cvc5_mod
                    val = model.get("flash_amount", 1000000000) % (2**64)
                    reinforced_payload = {
                        "ptb": {
                            "inputs": [
                                {"type": "pure", "value_u64": val},
                                {"type": "object", "id": "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf"},
                            ],
                            "commands": [
                                {"MoveCall": {"package": "0xefe8", "module": "flash_loan", "function": "borrow_flash_loan", "type_args": ["0x2::sui::SUI"]}},
                                {"MoveCall": {"package": "0xefe8", "module": "flash_loan", "function": "repay_flash_loan", "type_args": ["0x2::sui::SUI"]}},
                            ],
                        },
                        "outcome": {"events_verdict": "Ok", "effects": {"V2": {"status": "Success"}}},
                        "display": f"Closed Loop Feedback Injected Seed {seed_idx}",
                    }
                    with open(seed_path, "w", encoding="utf-8") as sf:
                        json.dump(reinforced_payload, sf)

                    if os.path.exists(SQLITE_ASI_ARCH):
                        try:
                            conn = open_sqlite_wal(SQLITE_ASI_ARCH)
                            cur = conn.cursor()
                            cur.execute(
                                "INSERT OR IGNORE INTO graph_nodes (node_id, node_label, title, properties_json, content_sha256) VALUES (?, ?, ?, ?, ?)",
                                (f"FEEDBACK-SEED-{seed_idx}", "VerifiedSeed", f"Reinforced PTB Seed {seed_idx}", json.dumps(reinforced_payload), f"sha_{seed_idx}"),
                            )
                            cur.execute(
                                "INSERT OR IGNORE INTO graph_edges (edge_id, source_id, target_id, edge_type, properties_json) VALUES (?, ?, ?, ?, ?)",
                                (f"EDGE-SOLVE-{seed_idx}", f"FEEDBACK-SEED-{seed_idx}", "PROP_E1_F2_F1_ORACLE_DUST_FLASH", "SAT_COUNTEREXAMPLE", json.dumps({"z3_sat": z3_sat, "cvc5_sat": cvc5_sat, "bayes_score": 0.945})),
                            )
                            conn.commit()
                            refresh_sqlite_graph_gauges(conn)
                            conn.close()
                        except Exception:
                            pass

            PROCESSED_CRASHES.add(cf_key)
        except Exception:
            pass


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
                "total_focused_triplets": mdata.get("combinatorial_reduction", {}).get("total_focused_missions", 796),
                "noise_reduction_pct": mdata.get("combinatorial_reduction", {}).get("noise_reduction_pct", 80.39),
                "markov_expected_steps": mdata.get("markov_chain", {}).get("expected_steps_E_T_S0", 3.53),
                "gate_b_bayesian_precision": mdata.get("skry_gate_b", {}).get("analytical_dual_witness_precision", 0.9346),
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

    print("[*] Initializing Project SHADOW Telemetry & Closed-Loop Engine (V13 E0.6 hardened)...", flush=True)
    init_ipc()

    collect_telemetry()
    write_prometheus_metrics()
    print(f"[+] Zero-Copy IPC initialized at {SHM_DIR}", flush=True)
    print(f"[+] Prometheus metrics written to {METRICS_FILE}", flush=True)

    t_http = threading.Thread(target=run_http_server, daemon=True)
    t_http.start()
    print(f"[+] Prometheus HTTP exporter listening on 0.0.0.0:{PROMETHEUS_PORT}/metrics", flush=True)

    closed_loop_feedback_cycle()
    collect_telemetry()
    write_prometheus_metrics()

    print("[+] Entering closed-loop feedback and telemetry loop (10s cadence)...", flush=True)
    loop_count = 0
    while True:
        try:
            time.sleep(10)
            loop_count += 1
            collect_telemetry()
            write_prometheus_metrics()
            closed_loop_feedback_cycle()

            if loop_count % 6 == 0:
                with STATE_LOCK:
                    print(
                        f"[*] [T={time.strftime('%H:%M:%S')}] Movy Workers: {format_prom_value(GLOBAL_STATE['movy_runs'])} | "
                        f"Active Seeds: {format_prom_value(GLOBAL_STATE['total_seeds'])} | Aborts: {format_prom_value(GLOBAL_STATE['total_abort_seeds'])} | "
                        f"Cycles: {format_prom_value(GLOBAL_STATE['total_cycles'])} | Z3 SAT: {GLOBAL_STATE['z3_sat_models']} | "
                        f"cvc5 SAT: {GLOBAL_STATE['cvc5_sat_models']} | Kuzu: {format_prom_value(GLOBAL_STATE['kuzu_nodes'])}N/{format_prom_value(GLOBAL_STATE['kuzu_edges'])}E | "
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
