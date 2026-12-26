#!/usr/bin/env python3
"""Direct OTLP (GA) exporter for ``ShadowAcceptance_CL`` in ``shadow-telemetry-law``.

Enforces Rule 30/40 telemetry discipline:
- Strictly separates ``HeartbeatAge``, ``DataAge``, and ``ApplyLag``.
- Uses ``None``/``null`` when a source is missing/offline (NEVER fabricates ``0``).
- Enforces Grafana Cloud Free minimum scrape interval (``>= 60s``).
- Restricts Azure Monitor Pipeline OTLP preview to non-prod environments only.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from typing import Any
from urllib import request

SHADOW_ACCEPTANCE_TABLE = "ShadowAcceptance_CL"
MIN_GRAFANA_SCRAPE_INTERVAL_SECS = 60
DEFAULT_LAW_NAME = "shadow-telemetry-law"
ALLOWED_TELEMETRY_MODES = ("direct_otlp_ga", "non_prod_monitor_pipeline")
REPO_ROOT = Path(__file__).resolve().parents[2]


def validate_grafana_scrape_interval(seconds: int) -> int:
    """Enforce Grafana Cloud Free minimum scrape interval of 60 seconds."""
    if not isinstance(seconds, int) or isinstance(seconds, bool):
        raise ValueError("scrape interval must be an integer number of seconds")
    if seconds < MIN_GRAFANA_SCRAPE_INTERVAL_SECS:
        raise ValueError(
            f"Grafana Cloud Free scrape interval {seconds}s violates minimum "
            f"{MIN_GRAFANA_SCRAPE_INTERVAL_SECS}s"
        )
    return seconds


def compute_age_seconds(ts_iso: str | None, now_utc: datetime) -> float | None:
    """Return elapsed seconds since ``ts_iso``, or ``None`` if missing/unparseable."""
    if not ts_iso or not str(ts_iso).strip():
        return None
    raw = str(ts_iso).strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    age = (now_utc - dt).total_seconds()
    return round(max(0.0, age), 3)


def _detect_failed_units() -> int | None:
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
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        return len(lines)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _read_git_head() -> str:
    # Production reports the deployed revision, never the exporter's incidental CWD.
    # Local dry-runs use the checkout containing this script as an explicit fallback.
    for repo_dir in ("/opt/shadow/current", REPO_ROOT):
        try:
            proc = subprocess.run(
                ["git", "-C", str(repo_dir), "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            continue
    return "unknown"


def build_shadow_acceptance_record(
    status_payload: dict[str, Any] | None,
    *,
    node_name: str | None = None,
    node_role: str | None = None,
    git_commit: str | None = None,
    run_id: str | None = None,
    failed_units: int | None = None,
    apply_lag_secs: float | None = None,
    e2_technical_count: int | None = None,
    e3_count: int = 0,
    evidence_tier: str = "E1",
    env: str = "prod",
    telemetry_mode: str = "direct_otlp_ga",
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Build a typed ``ShadowAcceptance_CL`` record with strict null semantics."""
    if telemetry_mode not in ALLOWED_TELEMETRY_MODES:
        raise ValueError(f"Unsupported telemetry_mode: {telemetry_mode!r}")
    if telemetry_mode == "non_prod_monitor_pipeline" and env.strip().lower() == "prod":
        raise ValueError(
            "Azure Monitor Pipeline OTLP preview is restricted to non-prod environments; "
            "use direct_otlp_ga for prod."
        )

    now = now_utc if now_utc is not None else datetime.now(timezone.utc)
    payload = status_payload if isinstance(status_payload, dict) else None
    ts_utc = payload.get("ts_utc") if payload else None
    data_ts = None
    if payload:
        kuzu_arrow = payload.get("kuzu_l2_arrow")
        if isinstance(kuzu_arrow, dict):
            data_ts = kuzu_arrow.get("updated_at")
        if not data_ts:
            data_ts = ts_utc

    heartbeat_age = compute_age_seconds(ts_utc, now)
    data_age = compute_age_seconds(data_ts, now)
    # ApplyLag stays strictly None (null) when offline / unmeasured — never 0.
    apply_lag = float(apply_lag_secs) if apply_lag_secs is not None else None

    canonical_json = json.dumps(payload or {}, sort_keys=True, separators=(",", ":"))
    content_digest = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()[:16]
    resolved_run_id = run_id or f"otlp-{now.strftime('%Y%m%dT%H%M%SZ')}"
    math_4maps = (payload or {}).get("math_4maps") if isinstance((payload or {}).get("math_4maps"), dict) else {}
    spectral_radius = math_4maps.get("spectral_radius_hat")
    resolved_role = node_role or (payload or {}).get("node_role") or "unknown"

    return {
        "Table": SHADOW_ACCEPTANCE_TABLE,
        "Workspace": DEFAULT_LAW_NAME,
        "TelemetryMode": telemetry_mode,
        "TimeGenerated": now.isoformat().replace("+00:00", "Z"),
        "NodeName": node_name or socket.gethostname(),
        "NodeRole": str(resolved_role),
        "GitCommit": git_commit or _read_git_head(),
        "RunId": resolved_run_id,
        "ContentDigest": content_digest,
        "HeartbeatAge": heartbeat_age,
        "DataAge": data_age,
        "ApplyLag": apply_lag,
        "FailedUnits": failed_units if failed_units is not None else _detect_failed_units(),
        "SpectralRadiusHat": float(spectral_radius) if isinstance(spectral_radius, (int, float)) else None,
        "E2TechnicalCount": e2_technical_count,
        "E3Count": int(e3_count),
        "EvidenceTier": evidence_tier,
        "Status": "ONLINE" if payload is not None else "OFFLINE_NULL_AGES",
    }


def _to_otlp_payload(record: dict[str, Any]) -> dict[str, Any]:
    now_ns = str(int(datetime.now(timezone.utc).timestamp() * 1_000_000_000))
    attrs = []
    for k, v in record.items():
        if v is None:
            continue
        if isinstance(v, bool):
            attrs.append({"key": k, "value": {"boolValue": v}})
        elif isinstance(v, int):
            attrs.append({"key": k, "value": {"intValue": str(v)}})
        elif isinstance(v, float):
            attrs.append({"key": k, "value": {"doubleValue": v}})
        else:
            attrs.append({"key": k, "value": {"stringValue": str(v)}})
    return {
        "resourceLogs": [
            {
                "resource": {
                    "attributes": [
                        {"key": "service.name", "value": {"stringValue": "shadow-otlp-acceptance"}},
                    ]
                },
                "scopeLogs": [
                    {
                        "scope": {"name": "shadow.acceptance"},
                        "logRecords": [
                            {
                                "timeUnixNano": now_ns,
                                "body": {"stringValue": SHADOW_ACCEPTANCE_TABLE},
                                "attributes": attrs,
                            }
                        ],
                    }
                ],
            }
        ]
    }


def export_otlp_acceptance(
    record: dict[str, Any],
    *,
    endpoint: str | None = None,
    dry_run: bool = True,
    timeout_secs: int = 10,
) -> dict[str, Any]:
    """Export a ``ShadowAcceptance_CL`` record via OTLP/HTTP JSON or return a dry-run receipt."""
    resolved_endpoint = (endpoint or os.environ.get("SHADOW_OTLP_ENDPOINT", "")).strip()
    if dry_run or not resolved_endpoint:
        return {
            "ok": True,
            "mode": "dry_run" if dry_run else "skipped_no_endpoint",
            "table": SHADOW_ACCEPTANCE_TABLE,
            "workspace": DEFAULT_LAW_NAME,
            "record": record,
        }

    if not resolved_endpoint.startswith(("https://", "http://127.0.0.1", "http://localhost")):
        raise ValueError("OTLP endpoint must use https:// (or loopback http://)")

    body = json.dumps(_to_otlp_payload(record)).encode("utf-8")
    req = request.Request(
        resolved_endpoint,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with request.urlopen(req, timeout=timeout_secs) as resp:  # nosec B310
        return {
            "ok": 200 <= resp.status < 300,
            "mode": "direct_otlp_http",
            "status_code": resp.status,
            "table": SHADOW_ACCEPTANCE_TABLE,
            "record": record,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Export ShadowAcceptance_CL record via Direct OTLP (GA)")
    parser.add_argument("--status-file", type=Path, default=None, help="Path to multi_graph_feedback_status.json")
    parser.add_argument("--node-role", default=None, help="Override NodeRole")
    parser.add_argument("--env", default="prod", help="Environment (prod or non-prod)")
    parser.add_argument("--telemetry-mode", default="direct_otlp_ga", choices=list(ALLOWED_TELEMETRY_MODES))
    parser.add_argument("--endpoint", default=None, help="OTLP HTTP/JSON collector endpoint")
    parser.add_argument("--dry-run", action="store_true", help="Do not send network traffic")
    parser.add_argument("--out-file", type=Path, default=None, help="Atomically write JSON receipt to file")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    payload: dict[str, Any] | None = None
    if args.status_file and args.status_file.is_file():
        payload = json.loads(args.status_file.read_text(encoding="utf-8"))

    record = build_shadow_acceptance_record(
        payload,
        node_role=args.node_role,
        env=args.env,
        telemetry_mode=args.telemetry_mode,
    )
    result = export_otlp_acceptance(record, endpoint=args.endpoint, dry_run=args.dry_run)
    rendered = json.dumps(result, indent=2, sort_keys=True)
    if args.out_file is not None:
        args.out_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = args.out_file.with_name(f".{args.out_file.name}.{os.getpid()}.tmp")
        tmp_path.write_text(rendered + "\n", encoding="utf-8")
        os.replace(tmp_path, args.out_file)
    if args.json:
        print(rendered)
    else:
        print(f"{SHADOW_ACCEPTANCE_TABLE} mode={result['mode']} status={record['Status']}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
