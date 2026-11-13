import contextlib
import json
import sys
import types

from scripts.shadow_telemetry import RunEvent, emit


def _install_fake_tracer(monkeypatch, start_span):
    azure = types.ModuleType("azure")
    azure.__path__ = []
    monitor = types.ModuleType("azure.monitor")
    monitor.__path__ = []
    azure_otel = types.ModuleType("azure.monitor.opentelemetry")
    azure_otel.configure_azure_monitor = lambda **kwargs: None
    otel = types.ModuleType("opentelemetry")
    otel.trace = types.SimpleNamespace(
        get_tracer=lambda name: types.SimpleNamespace(start_as_current_span=start_span)
    )
    for name, module in {
        "azure": azure,
        "azure.monitor": monitor,
        "azure.monitor.opentelemetry": azure_otel,
        "opentelemetry": otel,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)


def test_local_event_reports_local_only(monkeypatch, capsys):
    monkeypatch.delenv("APPLICATIONINSIGHTS_CONNECTION_STRING", raising=False)
    payload = emit(RunEvent(run_id="synthetic", framework="mock", duration_ms=1))
    result = json.loads(capsys.readouterr().out)
    assert payload["_export_status"] == "local_only"
    assert result["exported"] is False


def test_noop_tracer_does_not_claim_delivery(monkeypatch, capsys):
    monkeypatch.setenv("APPLICATIONINSIGHTS_CONNECTION_STRING", "synthetic-only")
    span = types.SimpleNamespace(set_attribute=lambda *args: None)
    _install_fake_tracer(monkeypatch, lambda name: contextlib.nullcontext(span))
    payload = emit(RunEvent(run_id="synthetic", framework="mock", duration_ms=1))
    result = json.loads(capsys.readouterr().out)
    assert payload["_export_status"] == "delivery_unconfirmed"
    assert result["exported"] is False


def test_tracing_failure_is_reported(monkeypatch):
    monkeypatch.setenv("APPLICATIONINSIGHTS_CONNECTION_STRING", "synthetic-only")

    def fail(name):
        raise RuntimeError("synthetic trace failure")

    _install_fake_tracer(monkeypatch, fail)
    payload = emit(RunEvent(run_id="synthetic", framework="mock", duration_ms=1), stdout=False)
    assert payload["_export_status"] == "error"
    assert payload["_export_error"] == "RuntimeError"
