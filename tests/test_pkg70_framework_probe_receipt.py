"""PKG-70 regression: CLI discovery is not a fixture-bound framework receipt.

No real verification binary, network endpoint, exploit, or production evidence store is used.
"""

from __future__ import annotations

from typing import Any

import pytest

from scripts.ops import run_full_system_audit_6graphs_leontief_11frameworks as pkg70


@pytest.mark.parametrize("probe_arg", ["--version", "--help"])
@pytest.mark.xfail(
    strict=True,
    reason="PKG-70 production _probe_tool_status currently labels zero-exit CLI discovery OK; @hydro-s15-py-test/@fw-leiter own production correction",
)
def test_zero_exit_cli_probe_is_not_analyzed_fixture_or_witness(
    probe_arg: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    binary = "fixture-only-tool"
    calls: list[tuple[list[str], int]] = []
    monkeypatch.setattr(pkg70.shutil, "which", lambda name: binary if name == binary else None)

    def fake_runner(argv: list[str], timeout_s: int) -> dict[str, Any]:
        calls.append((argv, timeout_s))
        return {"returncode": 0, "stdout": "fixture-only-tool usage\n", "stderr": "", "duration_ms": 1.0}

    receipt = pkg70._probe_tool_status(binary, [binary], [probe_arg], fake_runner)
    assert calls == [([binary, probe_arg], 10)]  # No target/fixture was supplied or examined.
    assert receipt["binary"] == binary
    assert receipt["status"] != "OK"  # OK must mean actual fixture analysis, not discovery.
    assert receipt.get("analyzed_fixture_count", 0) == 0
    assert not receipt.get("fixture_receipt")
    assert not receipt.get("witness")
    assert receipt.get("reward", 0.0) == 0.0
