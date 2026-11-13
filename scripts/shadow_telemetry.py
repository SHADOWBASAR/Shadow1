"""Structured telemetry for Shadow runs -> Azure App Insights / Log Analytics.

Emits one JSON event per framework/gate run. Callers must provide redacted
fields; values are not scrubbed for prompts, source content, keys or user data.
With APPLICATIONINSIGHTS_CONNECTION_STRING set, a span is submitted to the
existing tracer, but delivery is not confirmed. Without it, events are only printed.

The event contract is intentionally small and stable so dashboards and the Rust
`observability` crate can rely on it.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from typing import Optional

ALLOWED_GATES = {"A", "B", "C", "D", "none"}
_SECRET_HINT = ("key", "token", "secret", "password", "signature", "seed", "mnemonic")


@dataclass
class RunEvent:
    run_id: str
    framework: str
    duration_ms: int
    error_class: str = "none"            # none | timeout | build | runtime | schema | other
    gate_result: str = "none"            # A | B | C | D | none
    cost_usd: float = 0.0
    cost_kind: str = "estimated"         # measured | estimated
    framework_version: str = ""
    model_version: str = ""
    artifact_sha256: str = ""
    resource: str = ""                   # e.g. gh-runner | azure-vm | codespaces
    ts: float = field(default_factory=time.time)

    def validate(self) -> "RunEvent":
        if self.gate_result not in ALLOWED_GATES:
            raise ValueError(f"invalid gate_result: {self.gate_result}")
        if self.duration_ms < 0:
            raise ValueError("duration_ms must be >= 0")
        for k, v in asdict(self).items():
            if isinstance(v, str) and any(h in k.lower() for h in _SECRET_HINT):
                raise ValueError(f"field {k} looks secret-bearing and is not allowed")
        return self


def artifact_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def emit(event: RunEvent, *, stdout: bool = True) -> dict:
    payload = asdict(event.validate())
    conn = os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING")
    exported = False
    export_status = "local_only"
    if conn:
        try:
            from azure.monitor.opentelemetry import configure_azure_monitor  # noqa: F401
            from opentelemetry import trace

            tracer = trace.get_tracer("shadow.telemetry")
            with tracer.start_as_current_span("shadow.run") as span:
                for k, v in payload.items():
                    span.set_attribute(f"shadow.{k}", v)
            export_status = "delivery_unconfirmed"
        except Exception as exc:  # export is best-effort; never crash a run
            export_status = "error"
            payload["_export_error"] = type(exc).__name__
    payload["_export_status"] = export_status
    if stdout:
        print(json.dumps({"shadow_event": payload, "exported": exported}))
    return payload


def _cli() -> int:
    data = json.loads(sys.stdin.read()) if not sys.stdin.isatty() else {}
    emit(RunEvent(**data))
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
