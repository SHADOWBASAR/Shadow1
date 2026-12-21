#!/usr/bin/env python3
"""Read-only 24h-Soak verifier for SHADOW VMs (PKG-140 / Phase 5).

Never fakes a 24h pass: returns ``PASS_24H`` only when uptime >= target_hours
and all health checks pass; returns ``IN_PROGRESS_WINDOW`` when healthy but
uptime < target_hours; returns ``DEGRADED`` when any check fails.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
from typing import Any


def read_system_uptime_hours(proc_uptime_path: Path = Path("/proc/uptime")) -> float | None:
    """Return OS uptime in hours from ``/proc/uptime``, or ``None`` if unavailable."""
    if not proc_uptime_path.is_file():
        return None
    try:
        first = proc_uptime_path.read_text(encoding="utf-8").split()[0]
        return round(float(first) / 3600.0, 3)
    except (OSError, ValueError, IndexError):
        return None


def read_failed_units_count() -> int | None:
    """Return systemd failed unit count on Linux, or ``None`` when unavailable."""
    if sys.platform != "linux":
        return None
    try:
        proc = subprocess.run(
            ["systemctl", "--failed", "--no-legend"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode != 0:
            return None
        return len([ln for ln in proc.stdout.splitlines() if ln.strip()])
    except (OSError, subprocess.TimeoutExpired):
        return None


def evaluate_soak_verdict(
    *,
    uptime_hours: float | None,
    target_hours: float,
    failed_units: int | None,
    lbug_arrow_fresh: bool,
    duckpgq_readonly: bool | None,
) -> str:
    """Compute honest soak verdict: PASS_24H | IN_PROGRESS_WINDOW | DEGRADED."""
    if failed_units is not None and failed_units > 0:
        return "DEGRADED"
    if not lbug_arrow_fresh:
        return "DEGRADED"
    if duckpgq_readonly is not True:
        return "DEGRADED"
    if uptime_hours is None:
        return "IN_PROGRESS_WINDOW"
    if uptime_hours >= target_hours:
        return "PASS_24H"
    return "IN_PROGRESS_WINDOW"


def verify_soak(
    *,
    target_hours: float = 24.0,
    ipc_dir: Path,
    memory_dir: Path,
    max_arrow_age_secs: float = 3600.0,
    uptime_hours_override: float | None = None,
    failed_units_override: int | None = None,
    now_epoch: float | None = None,
) -> dict[str, Any]:
    """Inspect live runtime artifacts read-only and emit a structured soak receipt."""
    now = now_epoch if now_epoch is not None else time.time()
    uptime_hours = uptime_hours_override if uptime_hours_override is not None else read_system_uptime_hours()
    failed_units = failed_units_override if failed_units_override is not None else read_failed_units_count()

    status_path = ipc_dir / "multi_graph_feedback_status.json"
    status_data: dict[str, Any] = {}
    if status_path.is_file():
        try:
            status_data = json.loads(status_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            status_data = {}

    lbug_arrow_path = ipc_dir / "lbug_l2_w1_w10.arrow"
    lbug_size = 0
    lbug_age_secs: float | None = None
    lbug_fresh = False
    if lbug_arrow_path.is_file():
        st = lbug_arrow_path.stat()
        lbug_size = st.st_size
        lbug_age_secs = round(max(0.0, now - st.st_mtime), 3)
        lbug_fresh = lbug_size > 0 and lbug_age_secs <= max_arrow_age_secs

    duck_sync = status_data.get("duckpgq_sync") if isinstance(status_data.get("duckpgq_sync"), dict) else {}
    duck_mode = str(duck_sync.get("mode", "")).strip().lower()
    duck_status = str(duck_sync.get("status", "")).strip().upper()
    duckpgq_readonly: bool | None = None
    if duck_sync:
        duckpgq_readonly = duck_mode == "read_only" and "READONLY_OK" in duck_status

    math_4maps = status_data.get("math_4maps") if isinstance(status_data.get("math_4maps"), dict) else {}
    lbug_db_path = memory_dir / "ladybug_cpg_v27.lbug"
    verdict = evaluate_soak_verdict(
        uptime_hours=uptime_hours,
        target_hours=target_hours,
        failed_units=failed_units,
        lbug_arrow_fresh=lbug_fresh,
        duckpgq_readonly=duckpgq_readonly,
    )

    return {
        "schema_version": "pkg140_soak_v1",
        "ts_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "host": socket.gethostname(),
        "node_role": status_data.get("node_role"),
        "target_hours": target_hours,
        "uptime_hours": uptime_hours,
        "failed_units": failed_units,
        "lbug_arrow_path": str(lbug_arrow_path),
        "lbug_arrow_size_bytes": lbug_size,
        "lbug_arrow_age_secs": lbug_age_secs,
        "lbug_arrow_fresh": lbug_fresh,
        "lbug_db_exists": lbug_db_path.exists(),
        "duckpgq_readonly": duckpgq_readonly,
        "spectral_radius_hat": math_4maps.get("spectral_radius_hat"),
        "evidence_summary": {
            "e1_live_signals": status_data.get("live_signals", {}),
            "e3_count": 0,
            "e3_usd": 0.0,
        },
        "soak_verdict": verdict,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only 24h-Soak verifier for SHADOW VMs")
    parser.add_argument("--target-hours", type=float, default=24.0)
    parser.add_argument("--ipc-dir", type=Path, default=Path("/srv/shadow/prod/ipc"))
    parser.add_argument("--memory-dir", type=Path, default=Path("/srv/shadow/prod/data/memory"))
    parser.add_argument("--max-arrow-age-secs", type=float, default=3600.0)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    result = verify_soak(
        target_hours=args.target_hours,
        ipc_dir=args.ipc_dir,
        memory_dir=args.memory_dir,
        max_arrow_age_secs=args.max_arrow_age_secs,
    )
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"soak_verdict={result['soak_verdict']} uptime_hours={result['uptime_hours']}")
    return 0 if result["soak_verdict"] != "DEGRADED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
