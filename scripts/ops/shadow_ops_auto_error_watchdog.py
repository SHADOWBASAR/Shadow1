#!/usr/bin/env python3
"""
shadow_ops_auto_error_watchdog.py
Continuous Autonomous SRE Watchdog for Project SHADOW on shadow-control.
Hardened bounded-tail & quick_check edition (prevents multi-GB log OOM / CPU burn).
"""

import glob
import json
import os
import socket
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

REPO_ROOT = Path(__file__).resolve().parents[2]


def _pick_existing_path(candidates: list[str], default: str) -> str:
    for cand in candidates:
        if cand and os.path.exists(cand):
            return cand
    return default


def resolve_shm_ipc_dir() -> str:
    """Resolve IPC directory from env override, user-owned runtime dir, or local repo fallback."""
    env_dir = (os.environ.get("SHADOW_IPC_DIR") or os.environ.get("SHADOW_SHM_IPC") or "").strip()
    if env_dir:
        candidate = Path(env_dir)
        if "\x00" in env_dir or ".." in candidate.parts:
            raise ValueError(f"Unsafe IPC directory path rejected: {env_dir!r}")
        return env_dir
    xdg_runtime = (os.environ.get("XDG_RUNTIME_DIR") or "").strip()
    if xdg_runtime and "\x00" not in xdg_runtime and ".." not in Path(xdg_runtime).parts and os.path.isdir(xdg_runtime):
        return str(Path(xdg_runtime) / "shadow_ipc")
    return str(REPO_ROOT / "data" / "memory" / "shadow_ipc")


def resolve_movy_runs_dir() -> str:
    """Auto-detect Movy runs directory: `SHADOW_MOVY_RUNS` -> Azure -> GCP -> local repo."""
    env_dir = (os.environ.get("SHADOW_MOVY_RUNS") or "").strip()
    if env_dir:
        return env_dir
    return _pick_existing_path(
        [
            "/srv/shadow/prod/movy_runs",
            "/srv/shadow/movy_runs",
            "/mnt/disks/shadow-data/movy_runs",
            str(REPO_ROOT / "movy_runs"),
        ],
        default="/srv/shadow/prod/movy_runs",
    )


def resolve_asi_memory_db_path() -> str:
    """Auto-detect Sophia III SQLite DB: `SHADOW_ASI_MEMORY_DB` -> Azure -> GCP -> local repo."""
    env_db = (os.environ.get("SHADOW_ASI_MEMORY_DB") or os.environ.get("SHADOW_SOPHIA_DB_PATH") or "").strip()
    if env_db:
        return env_db
    return _pick_existing_path(
        [
            "/opt/shadow/current/data/memory/asi_arch_memory.db",
            "/srv/shadow/prod/data/memory/asi_arch_memory.db",
            "/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db",
            str(REPO_ROOT / "data" / "memory" / "asi_arch_memory.db"),
        ],
        default="/opt/shadow/current/data/memory/asi_arch_memory.db",
    )


SHM_IPC = resolve_shm_ipc_dir()
ALERTS_JSON = os.path.join(SHM_IPC, "ops_watchdog_alerts.json")
METRICS_PROM = os.path.join(SHM_IPC, "ops_watchdog.prom")
MOVY_RUNS = resolve_movy_runs_dir()
SQLITE_DB = resolve_asi_memory_db_path()

_LAST_SQLITE_CHECK_TS = 0.0
_LAST_SQLITE_ALERTS: list[dict] = []


def check_port(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


def _read_tail_text(path: str, max_bytes: int = 65536) -> str:
    with open(path, "rb") as fb:
        fb.seek(0, os.SEEK_END)
        size = fb.tell()
        fb.seek(max(0, size - max_bytes))
        return fb.read().decode("utf-8", errors="ignore")


def inspect_logs(movy_runs_dir: str | None = None) -> list[dict]:
    alerts: list[dict] = []
    runs_dir = movy_runs_dir or MOVY_RUNS
    log_files = glob.glob(os.path.join(runs_dir, "*.log"))
    error_patterns = [
        "error: unexpected argument",
        "panicked at",
        "Segmentation fault",
        "ConnectionRefused",
        "SIGSEGV",
    ]
    for lf in log_files:
        try:
            tail = _read_tail_text(lf, 65536).splitlines()[-30:]
            tail_str = "\n".join(tail)
            for ep in error_patterns:
                if ep in tail_str:
                    alerts.append({
                        "source": os.path.basename(lf),
                        "severity": "CRITICAL" if "panicked" in ep or "SIGSEGV" in ep else "WARNING",
                        "pattern": ep,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    })
                    break
        except Exception:
            pass
    return alerts


def inspect_env_and_corpus(movy_runs_dir: str | None = None) -> list[dict]:
    alerts: list[dict] = []
    runs_dir = movy_runs_dir or MOVY_RUNS
    runs = [d for d in glob.glob(os.path.join(runs_dir, "*")) if os.path.isdir(d)]
    for r in runs:
        r_name = os.path.basename(r)
        if r_name in ("smt_queue", "tmp") or "belobog" in r_name.lower():
            continue
        for env_path in [os.path.join(r, "output_latest", "env.bin"), os.path.join(r, "env.bin")]:
            if os.path.exists(env_path):
                sz = os.path.getsize(env_path)
                if sz < 1024 * 1024:
                    alerts.append({
                        "source": f"{r_name}/env.bin",
                        "severity": "WARNING",
                        "issue": f"Stub env.bin detected ({round(sz / 1024, 1)} KB). Expected full snapshot (> 5 MB).",
                        "size_bytes": sz,
                    })
                break

        for c_dir in [os.path.join(r, "output_latest", "corpus"), os.path.join(r, "corpus")]:
            if os.path.exists(c_dir):
                cnt = 0
                with os.scandir(c_dir) as it:
                    for _ in it:
                        cnt += 1
                        if cnt > 2:
                            break
                if cnt <= 1:
                    alerts.append({
                        "source": f"{r_name}/corpus",
                        "severity": "INFO",
                        "issue": f"Low corpus density ({cnt} seeds).",
                        "seed_count": cnt,
                    })
                break
    return alerts


def inspect_sqlite(sqlite_db_path: str | None = None, *, force: bool = False) -> list[dict]:
    global _LAST_SQLITE_CHECK_TS, _LAST_SQLITE_ALERTS
    now = time.time()
    if not force and sqlite_db_path is None and now - _LAST_SQLITE_CHECK_TS < 300.0:
        return list(_LAST_SQLITE_ALERTS)
    db_path = sqlite_db_path or SQLITE_DB
    if sqlite_db_path is None:
        _LAST_SQLITE_CHECK_TS = now
    if not os.path.exists(db_path):
        alerts = [{"source": "sqlite", "severity": "CRITICAL", "issue": f"asi_arch_memory.db not found at {db_path}"}]
        if sqlite_db_path is None:
            _LAST_SQLITE_ALERTS = alerts
        return list(alerts)
    try:
        db_uri = f"file:{quote(os.path.abspath(db_path).replace(chr(92), '/'), safe='/:')}?mode=ro"
        conn = sqlite3.connect(db_uri, uri=True, timeout=5.0)
        try:
            cur = conn.cursor()
            cur.execute("PRAGMA quick_check(1);")
            res = cur.fetchone()
        finally:
            conn.close()
        if res and res[0] == "ok":
            alerts = []
        else:
            alerts = [{"source": "sqlite", "severity": "CRITICAL", "issue": f"PRAGMA quick_check failed: {res}"}]
    except Exception as e:
        alerts = [{"source": "sqlite", "severity": "CRITICAL", "issue": f"SQLite read error: {e}"}]
    if sqlite_db_path is None:
        _LAST_SQLITE_ALERTS = alerts
    return list(alerts)


def inspect_ports() -> list[dict]:
    port_targets = [
        ("sui-fork-9002", "127.0.0.1", 9002),
        ("sui-fork-9005", "127.0.0.1", 9005),
        ("prometheus_exporter", "127.0.0.1", 9101),
    ]
    alerts = []
    for name, host, port in port_targets:
        if not check_port(host, port):
            alerts.append({
                "source": name,
                "severity": "CRITICAL" if port in (9002, 9005) else "WARNING",
                "issue": f"Port {port} ({name}) is unreachable!",
            })
    # Azure standalone runs ArcadeDB :2480; GCP/PC runs Neo4j :7687 — warn only if neither local L3 graph is listening
    if not check_port("127.0.0.1", 2480) and not check_port("127.0.0.1", 7687):
        alerts.append({
            "source": "l3_graph_arcadedb_or_neo4j",
            "severity": "WARNING",
            "issue": "Neither ArcadeDB (:2480) nor Neo4j (:7687) is reachable locally!",
        })
    return alerts


def _atomic_write_text(path: str, text: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def run_watchdog_iteration() -> dict:
    log_alerts = inspect_logs()
    env_alerts = inspect_env_and_corpus()
    sql_alerts = inspect_sqlite()
    port_alerts = inspect_ports()

    all_alerts = log_alerts + env_alerts + sql_alerts + port_alerts
    status_doc = {
        "watchdog_timestamp": datetime.now(timezone.utc).isoformat(),
        "resolved_paths": {
            "shm_ipc": SHM_IPC,
            "movy_runs": MOVY_RUNS,
            "sqlite_db": SQLITE_DB,
        },
        "total_alerts": len(all_alerts),
        "critical_count": sum(1 for a in all_alerts if a.get("severity") == "CRITICAL"),
        "warning_count": sum(1 for a in all_alerts if a.get("severity") == "WARNING"),
        "info_count": sum(1 for a in all_alerts if a.get("severity") == "INFO"),
        "alerts": all_alerts,
    }
    _atomic_write_text(ALERTS_JSON, json.dumps(status_doc, indent=2))

    prom_lines = [
        "# HELP shadow_ops_watchdog_total_alerts Total active watchdog alerts",
        "# TYPE shadow_ops_watchdog_total_alerts gauge",
        f"shadow_ops_watchdog_total_alerts {len(all_alerts)}",
        "# HELP shadow_ops_watchdog_critical_alerts Total active critical alerts",
        "# TYPE shadow_ops_watchdog_critical_alerts gauge",
        f"shadow_ops_watchdog_critical_alerts {status_doc['critical_count']}",
        "# HELP shadow_ops_watchdog_warning_alerts Total active warning alerts",
        "# TYPE shadow_ops_watchdog_warning_alerts gauge",
        f"shadow_ops_watchdog_warning_alerts {status_doc['warning_count']}",
    ]
    _atomic_write_text(METRICS_PROM, "\n".join(prom_lines) + "\n")
    return status_doc


def main() -> None:
    import sys
    if "--once" in sys.argv:
        print(json.dumps(run_watchdog_iteration(), indent=2))
        return
    print(f"[{datetime.now(timezone.utc).isoformat()}] Starting shadow_ops_auto_error_watchdog daemon (bounded tail)...", flush=True)
    while True:
        try:
            doc = run_watchdog_iteration()
            if doc["critical_count"] > 0:
                print(f"[{datetime.now(timezone.utc).isoformat()}] [ALERT] {doc['critical_count']} CRITICAL alerts detected!", flush=True)
        except Exception as e:
            print(f"Watchdog iteration error: {e}", flush=True)
        time.sleep(30)


if __name__ == "__main__":
    main()
