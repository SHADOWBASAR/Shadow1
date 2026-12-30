"""PKG-159 tests: Azure Monitor Logs Ingestion wiring of shadow_otlp_acceptance_exporter.

Covers: real URI construction (DCE+DCR+Stream+api-version), Entra bearer header handover,
HTTP errors (401/403/404), missing configuration, and strict no-fake-OK semantics.
Network is replaced in a controlled way for unit tests only; the production code path
(urllib + azure.identity) itself is exercised, not mocked away.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys
from urllib import error as urlerror
from urllib import request as urlrequest

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "monitoring"))

import shadow_otlp_acceptance_exporter as otlp_exp  # noqa: E402


DCE_BASE = "https://dce-shadow-hk-obqlgs7bi4sf2-1694.eastus-1.ingest.monitor.azure.com"
DCR_ID = "dcr-0123456789abcdef0123456789abcdef"
STREAM = "Custom-ShadowAcceptance_CL"
EXPECTED_URI = (
    DCE_BASE + "/dataCollectionRules/" + DCR_ID + "/streams/" + STREAM + "?api-version=2023-01-01"
)


def test_build_logs_ingestion_uri_exact_format():
    uri = otlp_exp.build_logs_ingestion_uri(DCE_BASE, DCR_ID, STREAM, "2023-01-01")
    assert uri == EXPECTED_URI
    # endpoint trailing slash must be normalized, never duplicated paths
    assert otlp_exp.build_logs_ingestion_uri(DCE_BASE + "/", DCR_ID, STREAM, "2023-01-01") == EXPECTED_URI


@pytest.mark.parametrize("endpoint", ["http://example.invalid", "ftp://x", ""])
def test_build_logs_ingestion_uri_rejects_bad_endpoint(endpoint):
    with pytest.raises(ValueError):
        otlp_exp.build_logs_ingestion_uri(endpoint, DCR_ID, STREAM, "2023-01-01")


@pytest.mark.parametrize(("dcr", "stream", "version"), [("", STREAM, "2023-01-01"), (DCR_ID, "", "2023-01-01"), (DCR_ID, STREAM, ""), ("dcr with space", STREAM, "2023-01-01")])
def test_build_logs_ingestion_uri_rejects_bad_parts(dcr, stream, version):
    with pytest.raises(ValueError):
        otlp_exp.build_logs_ingestion_uri(DCE_BASE, dcr, stream, version)


class _Resp:
    def __init__(self, status=200):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Recorder:
    def __init__(self, response=None, http_error=None, url_error=None):
        self.request = None
        self._response = response
        self._http_error = http_error
        self._url_error = url_error
        self.calls = 0

    def __call__(self, req, timeout=None):
        self.calls += 1
        self.request = req
        if self._http_error is not None:
            raise self._http_error
        if self._url_error is not None:
            raise self._url_error
        return self._response or _Resp(200)


def _record():
    return otlp_exp.build_shadow_acceptance_record(None, env="prod")


def _token_provider(scope):
    assert scope == "https://monitor.azure.com/.default"
    return "fake-test-token"  # test-only; never a real secret


def test_export_sends_bearer_and_exact_uri(monkeypatch):
    rec = _Recorder(response=_Resp(204))
    monkeypatch.setattr(otlp_exp, "_open_request", rec)
    result = otlp_exp.export_otlp_acceptance(
        _record(),
        endpoint=DCE_BASE,
        dry_run=False,
        dcr_immutable_id=DCR_ID,
        stream=STREAM,
        token_provider=_token_provider,
    )
    assert result["ok"] is True
    assert result["mode"] == "logs_ingestion_http"
    assert result["status_code"] == 204
    assert result["uri"] == EXPECTED_URI
    req = rec.request
    assert req.full_url == EXPECTED_URI
    assert req.get_header("Content-type") == "application/json"
    auth = req.get_header("Authorization")
    assert auth == "Bearer fake-test-token"
    body = json.loads(req.data.decode("utf-8"))
    # Logs Ingestion API contract: body is a JSON array even for one record.
    assert isinstance(body, list) and len(body) == 1
    # PKG162: the body carries exactly the 14 DCR/LAW columns; receipt-only
    # metadata (Table/Workspace/TelemetryMode/Status) is never ingested.
    assert "Table" not in body[0]
    assert "Workspace" not in body[0]
    assert "TelemetryMode" not in body[0]
    assert "Status" not in body[0]


@pytest.mark.parametrize("status", [401, 403, 404])
def test_export_http_errors_fail_closed(monkeypatch, status):
    http_err = urlerror.HTTPError(
        EXPECTED_URI, status, "fail", hdrs=None, fp=None
    )
    http_err.read = lambda n=512: b"{\"error\":{\"code\":\"\"}}"
    rec = _Recorder(http_error=http_err)
    monkeypatch.setattr(otlp_exp, "_open_request", rec)
    result = otlp_exp.export_otlp_acceptance(
        _record(),
        endpoint=DCE_BASE,
        dry_run=False,
        dcr_immutable_id=DCR_ID,
        stream=STREAM,
        token_provider=_token_provider,
    )
    assert result["ok"] is False
    assert result["mode"] == "http_error"
    assert result["status_code"] == status
    assert "token" not in json.dumps(result).lower()


def test_export_network_error_fail_closed(monkeypatch):
    rec = _Recorder(url_error=urlerror.URLError("refused"))
    monkeypatch.setattr(otlp_exp, "_open_request", rec)
    result = otlp_exp.export_otlp_acceptance(
        _record(),
        endpoint=DCE_BASE,
        dry_run=False,
        dcr_immutable_id=DCR_ID,
        stream=STREAM,
        token_provider=_token_provider,
    )
    assert result["ok"] is False
    assert result["mode"] == "network_error"
    assert "refused" in result["error"]


def test_export_missing_endpoint_conscious_skip(monkeypatch):
    monkeypatch.delenv("SHADOW_OTLP_ENDPOINT", raising=False)
    result = otlp_exp.export_otlp_acceptance(_record(), endpoint=None, dry_run=False, token_provider=_token_provider)
    assert result["ok"] is False
    assert result["mode"] == "skipped_no_endpoint"
    assert "SHADOW_OTLP_ENDPOINT" in result["error"]


def test_export_missing_dcr_or_stream_config_error(monkeypatch):
    for env_dcr, env_stream in (("dcr-x", ""), ("", "Custom-X"), ("", "")):
        monkeypatch.setenv("SHADOW_OTLP_ENDPOINT", DCE_BASE)
        monkeypatch.setenv("SHADOW_OTLP_DCR_IMMUTABLE_ID", env_dcr)
        monkeypatch.setenv("SHADOW_OTLP_STREAM", env_stream)
        result = otlp_exp.export_otlp_acceptance(_record(), dry_run=False, token_provider=_token_provider)
        assert result["ok"] is False
        assert result["mode"] == "config_error"
        assert "missing required" in result["error"]


def test_export_auth_failure_fail_closed(monkeypatch):
    def bad_provider(scope):
        raise otlp_exp.OtlpAuthError("no managed identity; azure-identity unavailable")

    # without a token_provider the production path tries azure.identity; if the
    # package is unavailable it must fail closed with auth_error, never fake OK
    import builtins
    real_import = builtins.__import__

    def fake_import(name, *a, **k):
        if name == "azure.identity":
            raise ImportError(name)
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    result = otlp_exp.export_otlp_acceptance(
        _record(),
        endpoint=DCE_BASE,
        dry_run=False,
        dcr_immutable_id=DCR_ID,
        stream=STREAM,
    )
    assert result["ok"] is False
    assert result["mode"] == "auth_error"
    assert "azure-identity" in result["error"]
    dumped = json.dumps(result)
    # no credential material may ever leak into a receipt
    assert "Bearer " not in dumped
    assert "fake-test-token" not in dumped


def test_export_empty_token_provider_fail_closed():
    result = otlp_exp.export_otlp_acceptance(
        _record(),
        endpoint=DCE_BASE,
        dry_run=False,
        dcr_immutable_id=DCR_ID,
        stream=STREAM,
        token_provider=lambda scope: "",
    )
    assert result["ok"] is False
    assert result["mode"] == "auth_error"


def test_http_body_omits_timegenerated_and_null_fields(monkeypatch):
    rec = _Recorder(response=_Resp(204))
    monkeypatch.setattr(otlp_exp, "_open_request", rec)
    result = otlp_exp.export_otlp_acceptance(
        _record(),
        endpoint=DCE_BASE,
        dry_run=False,
        dcr_immutable_id=DCR_ID,
        stream=STREAM,
        token_provider=_token_provider,
    )
    assert result["ok"] is True
    body = json.loads(rec.request.data.decode("utf-8"))
    # Logs Ingestion API contract: JSON array even for a single record.
    assert isinstance(body, list) and len(body) == 1
    record_body = body[0]
    # HTTP body must carry neither TimeGenerated nor any None-valued field
    assert "TimeGenerated" not in record_body
    assert None not in record_body.values()
    offline = _record()
    expected = otlp_exp.build_ingestion_body(offline)
    # RunId is generated once per export and may legitimately cross a second
    # boundary before _record() is called again for this comparison.
    assert re.fullmatch(r"otlp-\d{8}T\d{6}Z", record_body["RunId"])
    assert {k: v for k, v in record_body.items() if k != "RunId"} == {
        k: v for k, v in expected.items() if k != "RunId"
    }
    # PKG162: every body key is one of the 14 DCR/LAW columns; the four
    # receipt-only metadata fields never appear in the ingestion payload.
    assert set(record_body.keys()) <= set(otlp_exp.SHADOW_ACCEPTANCE_INGESTION_COLUMNS)
    for meta in ("Table", "Workspace", "TelemetryMode", "Status"):
        assert meta not in record_body
    # local receipt keeps ALL fields including None values and TimeGenerated
    receipt = result["record"]
    assert set(receipt.keys()) == set(offline.keys())
    assert receipt["TimeGenerated"] is not None
    assert receipt["HeartbeatAge"] is None
    assert receipt["E2TechnicalCount"] is None
    assert receipt["ApplyLag"] is None

@pytest.mark.parametrize(
    "endpoint",
    [
        "http://localhost.attacker.example",
        "http://127.0.0.1.example.net",
        "http://localhost.evil",
        "http://127.0.0.1.attacker.example",
    ],
)
def test_build_logs_ingestion_uri_rejects_loopback_spoof_hosts(endpoint):
    # CWE-319: Hostnamen mit Loopback-Praefix sind KEIN Loopback; Bearer-
    # Token duerfen nie ueber unverschlusseltes HTTP an solche Hosts gehen.
    with pytest.raises(ValueError):
        otlp_exp.build_logs_ingestion_uri(endpoint, DCR_ID, STREAM, "2023-01-01")


@pytest.mark.parametrize("endpoint", ["http://127.0.0.1", "http://localhost"])
def test_build_logs_ingestion_uri_allows_exact_loopback(endpoint):
    uri = otlp_exp.build_logs_ingestion_uri(endpoint, DCR_ID, STREAM, "2023-01-01")
    assert uri.startswith(endpoint)


def test_redirect_to_other_origin_strips_authorization():
    # CWE-201: Bei einem Redirect auf anderen Ursprung darf der Bearer-Token
    # NICHT in den Folge-Request uebernommen werden.
    handler = otlp_exp._BearerSafeRedirectHandler()
    req = urlrequest.Request(
        "https://dce.example.com/dataCollectionRules/dcr/streams/s?api-version=2023-01-01",
        data=b"[]",
        headers={"Content-Type": "application/json", "Authorization": "Bearer secret"},
        method="POST",
    )
    new_req = handler.redirect_request(
        req, None, 302, "Found", {"Location": "https://evil.example/steal"}, "https://evil.example/steal"
    )
    assert new_req is not None
    assert new_req.get_header("Authorization") is None


def test_redirect_to_same_origin_keeps_authorization():
    handler = otlp_exp._BearerSafeRedirectHandler()
    same_origin = "https://dce.example.com/other/path"
    req = urlrequest.Request(
        "https://dce.example.com/dataCollectionRules/dcr/streams/s?api-version=2023-01-01",
        data=b"[]",
        headers={"Content-Type": "application/json", "Authorization": "Bearer secret"},
        method="POST",
    )
    new_req = handler.redirect_request(req, None, 302, "Found", {"Location": same_origin}, same_origin)
    assert new_req is not None
    assert new_req.get_header("Authorization") == "Bearer secret"


def test_dry_run_never_network(monkeypatch):
    def boom(req, timeout=None):
        raise AssertionError("dry_run must not open any network connection")

    monkeypatch.setattr(otlp_exp, "_open_request", boom)
    result = otlp_exp.export_otlp_acceptance(_record(), endpoint=DCE_BASE, dry_run=True, dcr_immutable_id=DCR_ID, stream=STREAM)
    assert result["ok"] is True
    assert result["mode"] == "dry_run"


def test_record_null_semantics_unchanged():
    offline = otlp_exp.build_shadow_acceptance_record(None, env="prod")
    assert offline["HeartbeatAge"] is None
    assert offline["DataAge"] is None
    assert offline["ApplyLag"] is None
    assert offline["Status"] == "OFFLINE_NULL_AGES"


def test_cli_exit_code_reflects_honest_failure(monkeypatch, tmp_path):
    import subprocess

    monkeypatch.setenv("SHADOW_OTLP_ENDPOINT", DCE_BASE)
    monkeypatch.setenv("SHADOW_OTLP_DCR_IMMUTABLE_ID", "")
    monkeypatch.setenv("SHADOW_OTLP_STREAM", "")
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "monitoring" / "shadow_otlp_acceptance_exporter.py"),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    parsed = json.loads(proc.stdout)
    assert parsed["ok"] is False
    assert parsed["mode"] == "config_error"
