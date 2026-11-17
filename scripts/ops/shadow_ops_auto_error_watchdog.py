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

SHM_IPC = "/dev/shm/shadow_ipc"
ALERTS_JSON = os.path.join(SHM_IPC, "ops_watchdog_alerts.json")
METRICS_PROM = os.path.join(SHM_IPC, "ops_watchdog.prom")
MOVY_RUNS = "/mnt/disks/shadow-data/movy_runs"
SQLITE_DB = "/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db"

os.makedirs(SHM_IPC, exist_ok=True)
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


def inspect_logs() -> list[dict]:
    alerts: list[dict] = []
    log_files = glob.glob(os.path.join(MOVY_RUNS, "*.log"))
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


def inspect_env_and_corpus() -> list[dict]:
    alerts: list[dict] = []
    runs = [d for d in glob.glob(os.path.join(MOVY_RUNS, "*")) if os.path.isdir(d)]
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


def inspect_sqlite() -> list[dict]:
    global _LAST_SQLITE_CHECK_TS, _LAST_SQLITE_ALERTS
    now = time.time()
    if now - _LAST_SQLITE_CHECK_TS < 300.0:
        return list(_LAST_SQLITE_ALERTS)
    _LAST_SQLITE_CHECK_TS = now
    if not os.path.exists(SQLITE_DB):
        _LAST_SQLITE_ALERTS = [{"source": "sqlite", "severity": "CRITICAL", "issue": "asi_arch_memory.db not found"}]
        return list(_LAST_SQLITE_ALERTS)
    try:
        conn = sqlite3.connect(f"file:{SQLITE_DB}?mode=ro", uri=True)
        cur = conn.cursor()
        cur.execute("PRAGMA quick_check(1);")
        res = cur.fetchone()
        conn.close()
        if res and res[0] == "ok":
            _LAST_SQLITE_ALERTS = []
        else:
            _LAST_SQLITE_ALERTS = [{"source": "sqlite", "severity": "CRITICAL", "issue": f"PRAGMA quick_check failed: {res}"}]
    except Exception as e:
        _LAST_SQLITE_ALERTS = [{"source": "sqlite", "severity": "CRITICAL", "issue": f"SQLite read error: {e}"}]
    return list(_LAST_SQLITE_ALERTS)


def inspect_ports() -> list[dict]:
    port_targets = [
        ("sui-fork-339738000", "127.0.0.1", 9002),
        ("sui-fork-341905794", "127.0.0.1", 9005),
        ("neo4j", "127.0.0.1", 7687),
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
    return alerts


def _atomic_write_text(path: str, text: str) -> None:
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
