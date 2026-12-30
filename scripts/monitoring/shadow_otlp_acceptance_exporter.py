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
# Azure Monitor Logs Ingestion (documented stable api-version for DCE+DCR streams)
DEFAULT_LOGS_INGESTION_API_VERSION = "2023-01-01"
AZURE_MONITOR_DEFAULT_SCOPE = "https://monitor.azure.com/.default"
REPO_ROOT = Path(__file__).resolve().parents[2]

# PKG162-QUARANTINE-DCR-SOURCE follow-up (2026-12-29): the ingestion payload is the
# EXACT 1:1 contract with the DCR stream declaration in bicep/otlp_acceptance_dcr.bicep
# (transformKql 'source'): only these 14 ShadowAcceptance_CL LAW columns are ever sent.
# Exporter metadata (Table, Workspace, TelemetryMode, Status) is receipt-only and
# must never appear in the ingestion body; undeclared fields would break the
# pass-through 'source' transform at the ingestion plane.
SHADOW_ACCEPTANCE_INGESTION_COLUMNS = (
    "TimeGenerated",  # declared for schema parity; the service stamps it (never sent)
    "NodeName",
    "NodeRole",
    "GitCommit",
    "RunId",
    "ContentDigest",
    "HeartbeatAge",
    "DataAge",
    "ApplyLag",
    "FailedUnits",
    "SpectralRadiusHat",
    "E2TechnicalCount",
    "E3Count",
    "EvidenceTier",
)
EXPORTER_RECEIPT_ONLY_METADATA = ("Table", "Workspace", "TelemetryMode", "Status")


def build_ingestion_body(record: dict[str, Any]) -> dict[str, Any]:
    """Build the Logs Ingestion payload: exactly the 14 DCR/LAW columns.

    - Receipt-only metadata (Table/Workspace/TelemetryMode/Status) is never sent.
    - TimeGenerated is never sent: Azure Monitor stamps ingestion time itself
      (sending it caused a metriken-proven KQL TransformationErrors_Count on
      2026-12-28); the column stays declared in the DCR for schema parity.
    - Null-valued fields are omitted: missing properties are treated as null by
      Logs Ingestion, and explicit nulls in declared columns were a suspected
      transformation-error cause. Local receipts keep every field (incl. None).
    """
    return {
        key: value
        for key, value in record.items()
        if key in SHADOW_ACCEPTANCE_INGESTION_COLUMNS
        and key != "TimeGenerated"
        and value is not None
    }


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


def build_logs_ingestion_uri(
    endpoint: str,
    dcr_immutable_id: str,
    stream: str,
    api_version: str,
) -> str:
    """Build the Azure Monitor Logs Ingestion URI from DCE base + DCR + stream.

    Documented format (MS Learn "Logs ingestion API in Azure Monitor"):
    <DCE logsIngestion base>/dataCollectionRules/<dcrImmutableId>/streams/<stream>?api-version=<version>
    """
    base = endpoint.strip().rstrip("/")
    # Scheme/Host exakt pruefen: http NUR fuer echten Loopback
    # (127.0.0.1 / localhost); Hostnamen wie "localhost.attacker.example"
    # oder "127.0.0.1.example.net" sind kein Loopback (CWE-319).
    from urllib.parse import urlsplit

    split = urlsplit(base)
    scheme_ok = split.scheme == "https"
    loopback_ok = split.scheme == "http" and split.hostname in ("127.0.0.1", "localhost", "::1")
    if not (scheme_ok or loopback_ok):
        raise ValueError("OTLP endpoint must use https:// (or loopback http://127.0.0.1|localhost)")
    dcr = dcr_immutable_id.strip()
    if not dcr or any(ch.isspace() for ch in dcr):
        raise ValueError("DCR immutable id must be a non-empty single token (no whitespace)")
    s = stream.strip()
    if not s or any(ch.isspace() for ch in s):
        raise ValueError("stream must be a non-empty single token (no whitespace)")
    v = api_version.strip()
    if not v or any(ch.isspace() for ch in v):
        raise ValueError("api-version must be a non-empty single token (no whitespace)")
    return f"{base}/dataCollectionRules/{dcr}/streams/{s}?api-version={v}"


class OtlpConfigError(RuntimeError):
    """Fail-closed configuration error (missing URI parts)."""


class _BearerSafeRedirectHandler(request.HTTPRedirectHandler):
    """Redirect-Handler, der den Bearer-Token nie an einen anderen Ursprung weitergibt.

    Bei 301/302/303 (und 307/308-Neuaufbau) auf anderes Scheme/Host/Port wird
    der ``Authorization``-Header aus dem Folge-Request entfernt (CWE-201).
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new_request = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_request is None:
            return None
        from urllib.parse import urlsplit

        old_origin = urlsplit(req.full_url)
        new_origin = urlsplit(newurl)
        if (old_origin.scheme, old_origin.netloc) != (new_origin.scheme, new_origin.netloc):
            for header_store in (new_request.headers, new_request.unredirected_hdrs):
                for key in list(header_store.keys()):
                    if key.lower() == "authorization":
                        del header_store[key]
        return new_request


def _open_request(req, timeout_secs):
    """Open the request with the bearer-safe redirect handler (injection point)."""
    opener = request.build_opener(_BearerSafeRedirectHandler)
    return opener.open(req, timeout=timeout_secs)


class OtlpAuthError(RuntimeError):
    """Fail-closed Entra authentication error (no token material embedded)."""


def _get_entra_token(scope: str, token_provider=None) -> str:
    """Return an Entra bearer token via an injected provider or azure.identity.

    No credential creation, no hardcoded tokens, no logging of token material.
    """
    if token_provider is not None:
        token = token_provider(scope)
        if not token or not str(token).strip():
            raise OtlpAuthError("token provider returned an empty token")
        return str(token).strip()
    try:
        from azure.identity import DefaultAzureCredential  # noqa: PLC0415
    except ImportError as exc:
        raise OtlpAuthError(
            "azure-identity is not installed; cannot acquire Entra bearer token"
        ) from exc
    try:
        credential = DefaultAzureCredential()
        token = credential.get_token(scope)
    except Exception as exc:  # broad: auth stack failures must fail closed, not crash
        raise OtlpAuthError(f"Entra credential failed: {type(exc).__name__}") from exc
    if not token or not getattr(token, "token", None):
        raise OtlpAuthError("Entra credential returned an empty token")
    return token.token


def export_otlp_acceptance(
    record,
    *,
    endpoint=None,
    dry_run=True,
    timeout_secs=10,
    dcr_immutable_id=None,
    stream=None,
    api_version=None,
    scope=None,
    token_provider=None,
):
    """Export a ShadowAcceptance_CL record via Azure Monitor Logs Ingestion.

    Fail-closed semantics (no fake OK):
    - dry_run: no network, honest receipt.
    - Missing endpoint: skipped_no_endpoint with ok=False (conscious skip).
    - Missing DCR/stream: config_error with ok=False.
    - Missing/failed Entra auth: auth_error with ok=False (no token in receipt).
    - HTTP 4xx/5xx (incl. 401/403/404) or network failure: http_error/network_error
      with ok=False and the real status code.
    """
    resolved_endpoint = (endpoint or os.environ.get("SHADOW_OTLP_ENDPOINT", "")).strip()
    if dry_run:
        return {
            "ok": True,
            "mode": "dry_run",
            "table": SHADOW_ACCEPTANCE_TABLE,
            "workspace": DEFAULT_LAW_NAME,
            "record": record,
        }
    if not resolved_endpoint:
        return {
            "ok": False,
            "mode": "skipped_no_endpoint",
            "table": SHADOW_ACCEPTANCE_TABLE,
            "workspace": DEFAULT_LAW_NAME,
            "error": "SHADOW_OTLP_ENDPOINT (DCE logsIngestion base) is not configured; no export attempted",
            "record": record,
        }

    resolved_dcr = (dcr_immutable_id or os.environ.get("SHADOW_OTLP_DCR_IMMUTABLE_ID", "")).strip()
    resolved_stream = (stream or os.environ.get("SHADOW_OTLP_STREAM", "")).strip()
    resolved_api_version = (api_version or os.environ.get("SHADOW_OTLP_API_VERSION", "")).strip() or DEFAULT_LOGS_INGESTION_API_VERSION
    resolved_scope = (scope or os.environ.get("SHADOW_OTLP_SCOPE", "")).strip() or AZURE_MONITOR_DEFAULT_SCOPE
    missing = [
        name
        for name, value in (
            ("SHADOW_OTLP_DCR_IMMUTABLE_ID", resolved_dcr),
            ("SHADOW_OTLP_STREAM", resolved_stream),
        )
        if not value
    ]
    if missing:
        return {
            "ok": False,
            "mode": "config_error",
            "table": SHADOW_ACCEPTANCE_TABLE,
            "workspace": DEFAULT_LAW_NAME,
            "error": "missing required Logs Ingestion configuration: " + ", ".join(missing),
            "record": record,
        }

    try:
        uri = build_logs_ingestion_uri(resolved_endpoint, resolved_dcr, resolved_stream, resolved_api_version)
    except ValueError as exc:
        return {
            "ok": False,
            "mode": "config_error",
            "table": SHADOW_ACCEPTANCE_TABLE,
            "workspace": DEFAULT_LAW_NAME,
            "error": str(exc),
            "record": record,
        }

    try:
        bearer = _get_entra_token(resolved_scope, token_provider=token_provider)
    except OtlpAuthError as exc:
        return {
            "ok": False,
            "mode": "auth_error",
            "table": SHADOW_ACCEPTANCE_TABLE,
            "workspace": DEFAULT_LAW_NAME,
            "uri": uri,
            "error": str(exc),
            "record": record,
        }

    # PKG162: the ingestion body is exactly the 14 DCR/LAW columns (1:1 with the
    # 'source' stream declaration); metadata is receipt-only, TimeGenerated is
    # stamped by the service, and null-valued fields are omitted.
    ingestion_body = build_ingestion_body(record)
    # Logs Ingestion API verlangt auch fuer einen einzelnen Datensatz ein
    # JSON-Array (Request-Vertrag, MS Learn "Logs ingestion API").
    body = json.dumps([ingestion_body]).encode("utf-8")
    req = request.Request(
        uri,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + bearer,
        },
        method="POST",
    )
    try:
        with _open_request(req, timeout_secs) as resp:  # nosec B310
            return {
                "ok": 200 <= resp.status < 300,
                "mode": "logs_ingestion_http",
                "status_code": resp.status,
                "table": SHADOW_ACCEPTANCE_TABLE,
                "workspace": DEFAULT_LAW_NAME,
                "uri": uri,
                "record": record,
            }
    except request.HTTPError as exc:
        # 401/403/404 etc: honest failure, real status code, no fake OK.
        detail = ""
        try:
            detail = exc.read(512).decode("utf-8", errors="replace")[:512]
        except Exception:  # noqa: BLE001 - body read is best-effort only
            detail = ""
        return {
            "ok": False,
            "mode": "http_error",
            "status_code": exc.code,
            "table": SHADOW_ACCEPTANCE_TABLE,
            "workspace": DEFAULT_LAW_NAME,
            "uri": uri,
            "error": ("HTTP %d: %s" % (exc.code, detail.strip()[:256])),
            "record": record,
        }
    except request.URLError as exc:
        return {
            "ok": False,
            "mode": "network_error",
            "table": SHADOW_ACCEPTANCE_TABLE,
            "workspace": DEFAULT_LAW_NAME,
            "uri": uri,
            "error": "network error: %s" % (exc.reason,),
            "record": record,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Export ShadowAcceptance_CL record via Azure Monitor Logs Ingestion (DCE+DCR+Stream)")
    parser.add_argument("--status-file", type=Path, default=None, help="Path to multi_graph_feedback_status.json")
    parser.add_argument("--node-role", default=None, help="Override NodeRole")
    parser.add_argument("--env", default="prod", help="Environment (prod or non-prod)")
    parser.add_argument("--telemetry-mode", default="direct_otlp_ga", choices=list(ALLOWED_TELEMETRY_MODES))
    parser.add_argument("--endpoint", default=None, help="DCE logsIngestion base endpoint (https://...ingest.monitor.azure.com)")
    parser.add_argument("--dcr-immutable-id", default=None, help="Data Collection Rule immutableId (dcr-...)")
    parser.add_argument("--stream", default=None, help="DCR stream name (e.g. Custom-ShadowAcceptance_CL); must match the DCR stream declaration")
    parser.add_argument("--api-version", default=None, help="Logs Ingestion api-version (default 2023-01-01)")
    parser.add_argument("--scope", default=None, help="Entra token scope (default https://monitor.azure.com/.default)")
    parser.add_argument("--dry-run", action="store_true", help="Do not send network traffic")
    parser.add_argument("--out-file", type=Path, default=None, help="Atomically write JSON receipt to file")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    payload = None
    if args.status_file and args.status_file.is_file():
        payload = json.loads(args.status_file.read_text(encoding="utf-8"))

    record = build_shadow_acceptance_record(
        payload,
        node_role=args.node_role,
        env=args.env,
        telemetry_mode=args.telemetry_mode,
    )
    result = export_otlp_acceptance(
        record,
        endpoint=args.endpoint,
        dry_run=args.dry_run,
        dcr_immutable_id=args.dcr_immutable_id,
        stream=args.stream,
        api_version=args.api_version,
        scope=args.scope,
    )
    rendered = json.dumps(result, indent=2, sort_keys=True)
    if args.out_file is not None:
        args.out_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = args.out_file.with_name("." + args.out_file.name + "." + str(os.getpid()) + ".tmp")
        tmp_path.write_text(rendered + "\n", encoding="utf-8")
        os.replace(tmp_path, args.out_file)
    if args.json:
        print(rendered)
    else:
        print(SHADOW_ACCEPTANCE_TABLE + " mode=" + result["mode"] + " status=" + record["Status"])
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
