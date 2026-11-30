"""PKG-70 framework receipt boundary, using only offline, deterministic fixtures.

CLI discovery is availability, not analysis. A parser's digest-bound local result
is evidence of analysis of *that fixture*, never a native witness or reward.
See implementation_plan.md#restoration-evidence-contract and chapter 33.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest

from scripts.ops import run_full_system_audit_6graphs_leontief_11frameworks as pkg70
from src.sui_audit_workflow.real_framework_runner import RealFrameworkRunner


@pytest.mark.parametrize("flag", ["--version", "--help"])
@pytest.mark.xfail(
    strict=True,
    reason=(
        "PKG-70 _probe_tool_status currently returns OK on exit=0 without target or "
        "semantic analysis; @hydro-s15-py-test/@fw-leiter must implement "
        "available_only with zero native analyses/artifacts/witness/reward"
    ),
)
def test_cli_discovery_is_available_only_not_analyzed(
    flag: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    binary = "offline-fixture-binary"
    calls: list[tuple[list[str], int]] = []
    monkeypatch.setattr(pkg70.shutil, "which", lambda name: binary if name == binary else None)

    def fake_runner(argv: list[str], timeout_s: int) -> dict[str, Any]:
        calls.append((argv, timeout_s))
        return {"returncode": 0, "stdout": "offline fixture usage", "stderr": "", "duration_ms": 1.0}

    receipt = pkg70._probe_tool_status(binary, [binary], [flag], fake_runner)
    assert calls == [([binary, flag], 10)]
    assert receipt["binary"] == binary
    assert receipt["status"] == "available_only"
    assert receipt["native_analyses_count"] == 0
    assert receipt["analyzed_fixture_count"] == 0
    assert receipt["artifacts"] == []
    assert receipt["witness"] is None
    assert receipt["reward"] == 0.0


def test_harmless_move_parser_returns_digest_bound_analysis_result(tmp_path: Path) -> None:
    """Positive control: actual source input + parser result, without a native proof."""
    source = b"module 0x1::fixture {\n    public fun harmless(x: u64): u64 { x }\n}\n"
    move_file = tmp_path / "fixture.move"
    move_file.write_bytes(source)

    parsed = RealFrameworkRunner().parse_move_file(move_file)
    assert parsed.file_path == str(move_file)
    assert parsed.sha256 == hashlib.sha256(source).hexdigest()
    assert parsed.module_identifier == "0x1::fixture"
    assert [fn["name"] for fn in parsed.functions] == ["harmless"]
    assert parsed.spec_blocks == []
    assert parsed.hot_potato_structs == []

    changed = source.replace(b"harmless", b"harmless2")
    move_file.write_bytes(changed)
    reparsed = RealFrameworkRunner().parse_move_file(move_file)
    assert reparsed.sha256 == hashlib.sha256(changed).hexdigest()
    assert reparsed.sha256 != parsed.sha256
    assert [fn["name"] for fn in reparsed.functions] == ["harmless2"]
