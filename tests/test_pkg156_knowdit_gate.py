"""PKG-156 Knowdit producer: real MoveScanner CLI and fail-closed gate aggregation."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from scripts import knowdit_rex_ityfuzz_graph_engine as kd


def _move_package(root: Path, name: str = "demo", *, bytecode_version: int | None = None) -> Path:
    package = root / name
    sources = package / "sources"
    sources.mkdir(parents=True)
    (package / "Move.toml").write_text(
        f'[package]\nname = "{name}"\nversion = "0.0.1"\n\n[addresses]\n{name} = "0x1"\n',
        encoding="utf-8",
    )
    (sources / "pool.move").write_text(
        f"module {name}::pool {{ public fun swap(): u64 {{ 1 }} }}\n",
        encoding="utf-8",
    )
    if bytecode_version is not None:
        bytecode = package / "bytecode_modules"
        bytecode.mkdir()
        (bytecode / "pool.mv").write_bytes(b"\xa1\x1c\xeb\x0b" + bytes([bytecode_version, 0, 0, 0]))
    return package


def _mock_scanner(
    monkeypatch: pytest.MonkeyPatch,
    scanner: Path,
    handler,
) -> None:
    monkeypatch.setattr(kd.os, "access", lambda path, _mode: str(path) == str(scanner))

    def fake_run(command, **_kwargs):
        if str(command[0]) != str(scanner):
            raise AssertionError(f"unexpected subprocess: {command}")
        return handler(command)

    monkeypatch.setattr(kd.subprocess, "run", fake_run)


def test_movescanner_uses_real_detector_cli_and_valid_findings_document(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = _move_package(tmp_path)
    scanner = tmp_path / "move-scanner"
    scanner.write_bytes(b"fixture")
    commands: list[list[str]] = []

    def handler(command):
        commands.append(command)
        output = Path(command[command.index("-o") + 1])
        output.write_text(
            json.dumps({"findings": [{"detector": "cap-leak", "severity": "critical", "module": "pool"}]}),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    _mock_scanner(monkeypatch, scanner, handler)
    result = kd.run_skry_and_movescanner_gate(
        package, skry_bin=str(tmp_path / "missing-skry"), movescanner_bin=str(scanner)
    )

    assert len(commands) == 1
    command = commands[0]
    assert command[command.index("-p") + 1] == str(package.resolve())
    assert command[-2:] == ["-n", "detector"]
    assert command.index("-p") < command.index("detector")
    assert command.index("-o") < command.index("detector")
    assert command.index("--skip-build") < command.index("detector")
    assert "--scan" not in command
    assert "--package" not in command
    scanner_result = result["movescanner"]
    assert scanner_result["status"] == "OK"
    assert scanner_result["findings_count"] == 1
    assert scanner_result["findings"][0]["rule_id"] == "cap-leak"
    assert scanner_result["findings"][0]["severity"] == "CRITICAL"


def test_movescanner_valid_empty_findings_is_a_measured_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = _move_package(tmp_path)
    scanner = tmp_path / "move-scanner"
    scanner.write_bytes(b"fixture")

    def handler(command):
        output = Path(command[command.index("-o") + 1])
        output.write_text('{"findings": []}', encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    _mock_scanner(monkeypatch, scanner, handler)
    result = kd.run_skry_and_movescanner_gate(
        package, skry_bin=str(tmp_path / "missing-skry"), movescanner_bin=str(scanner)
    )["movescanner"]

    assert result["status"] == "OK"
    assert result["findings_count"] == 0
    assert result["findings"] == []


@pytest.mark.parametrize(
    ("returncode", "artifact", "stdout", "expected_status"),
    [
        (2, '{"findings": []}', "", "EXIT_2"),
        (0, "", "", "DETECTOR_PARSE_ERROR"),
        (0, None, "not-json", "DETECTOR_PARSE_ERROR"),
        (0, '{"status": "success"}', "", "DETECTOR_PARSE_ERROR"),
        (0, None, "", "DETECTOR_PARSE_ERROR"),
    ],
)
def test_movescanner_exit_parse_and_missing_artifact_are_never_ok(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    returncode: int,
    artifact: str | None,
    stdout: str,
    expected_status: str,
) -> None:
    package = _move_package(tmp_path)
    scanner = tmp_path / "move-scanner"
    scanner.write_bytes(b"fixture")

    def handler(command):
        if artifact is not None:
            output = Path(command[command.index("-o") + 1])
            output.write_text(artifact, encoding="utf-8")
        return subprocess.CompletedProcess(
            command, returncode, stdout=stdout, stderr="usage" if returncode else ""
        )

    _mock_scanner(monkeypatch, scanner, handler)
    result = kd.run_skry_and_movescanner_gate(
        package, skry_bin=str(tmp_path / "missing-skry"), movescanner_bin=str(scanner)
    )["movescanner"]

    assert result["status"] == expected_status
    assert result["status"] != "OK"
    assert result["findings_count"] is None
    assert result["findings"] == []
    assert result["error"]


def test_movescanner_v7_skips_native_and_runs_real_knowdit_source_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = _move_package(tmp_path, bytecode_version=7)

    def forbidden_native(*_args, **_kwargs):
        raise AssertionError("v7 bytecode must not be sent to native MoveScanner")

    monkeypatch.setattr(kd.subprocess, "run", forbidden_native)
    result = kd.run_skry_and_movescanner_gate(
        package,
        skry_bin=str(tmp_path / "missing-skry"),
        movescanner_bin=str(tmp_path / "missing-scanner"),
    )["movescanner"]

    assert result["status"] == "UNSUPPORTED_BYTECODE_V7"
    assert result["native_status"] == "NOT_RUN_UNSUPPORTED_BYTECODE_V7"
    assert result["mode"] == "knowdit_source_fallback"
    assert result["invoked"] is False
    assert result["detector_attempted"] is False
    assert result["findings_count"] is None
    assert result["fallback"]["status"] == "OK"
    assert result["fallback"]["source_files"] == 1
    assert result["fallback"]["modules"] == 1
    assert result["fallback"]["functions"] == 1


def _successful_gate(_package: Path) -> dict[str, Any]:
    return {
        "skry": {"status": "OK", "violations_count": 0, "violations": []},
        "movescanner": {"status": "OK", "findings_count": 0, "findings": []},
    }


def test_batch_gate_valid_empty_scan_remains_ok(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    targets = tmp_path / "targets"
    _move_package(targets)
    monkeypatch.setattr(kd, "run_skry_and_movescanner_gate", _successful_gate)

    result = kd.scan_all_move_targets_to_ipc(targets, ipc_dir=tmp_path / "ipc", run_live_skry=True)

    assert result["ok"] is True
    assert result["status"] == "OK"
    assert result["movescanner_findings_total"] == 0
    gate = json.loads((tmp_path / "ipc" / "skry_movescanner_gate_status.json").read_text(encoding="utf-8"))
    facts = json.loads((tmp_path / "ipc" / "knowdit_facts.json").read_text(encoding="utf-8"))
    assert gate["status"] == "OK"
    assert facts["status"] == "OK"


@pytest.mark.parametrize(
    "scanner_status", ["EXIT_2", "DETECTOR_PARSE_ERROR", "SKIPPED_LIMIT", "UNSUPPORTED_BYTECODE_V7", "OK"]
)
def test_batch_gate_scanner_failures_are_never_top_level_ok(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, scanner_status: str
) -> None:
    targets = tmp_path / "targets"
    _move_package(targets)

    def failed_gate(_package: Path) -> dict[str, Any]:
        return {
            "skry": {"status": "OK", "violations_count": 0, "violations": []},
            "movescanner": {"status": scanner_status, "findings_count": None, "findings": []},
        }

    monkeypatch.setattr(kd, "run_skry_and_movescanner_gate", failed_gate)
    result = kd.scan_all_move_targets_to_ipc(targets, ipc_dir=tmp_path / "ipc", run_live_skry=True)

    assert result["ok"] is False
    assert result["status"] == "DEGRADED"
    assert result["movescanner_findings_total"] is None
    gate = json.loads((tmp_path / "ipc" / "skry_movescanner_gate_status.json").read_text(encoding="utf-8"))
    facts = json.loads((tmp_path / "ipc" / "knowdit_facts.json").read_text(encoding="utf-8"))
    assert gate["status"] == "DEGRADED"
    assert facts["status"] == "DEGRADED"
    target = gate["targets"]["demo"]
    assert target["move_scanner_status"] == scanner_status
    assert target["move_scanner_findings"] is None


def test_batch_gate_implicit_skipped_limit_is_not_ok(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    targets = tmp_path / "targets"
    _move_package(targets, "alpha")
    _move_package(targets, "beta")
    monkeypatch.setattr(kd, "run_skry_and_movescanner_gate", _successful_gate)

    result = kd.scan_all_move_targets_to_ipc(
        targets, ipc_dir=tmp_path / "ipc", run_live_skry=True, max_skry_targets=1
    )

    assert result["ok"] is False
    assert result["status"] == "DEGRADED"
    assert result["movescanner_findings_total"] is None
    gate = json.loads((tmp_path / "ipc" / "skry_movescanner_gate_status.json").read_text(encoding="utf-8"))
    assert gate["targets"]["beta"]["move_scanner_status"] == "SKIPPED_LIMIT"
    assert gate["targets"]["beta"]["move_scanner_findings"] is None


def test_single_package_cli_returns_two_and_writes_degraded_on_gate_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = _move_package(tmp_path)
    output = tmp_path / "analysis.json"
    monkeypatch.setattr(kd, "analyze_package", lambda *_args, **_kwargs: {"status": "OK"})
    monkeypatch.setattr(kd, "step_ityfuzz_snapshots", lambda _analysis: (0, None))
    monkeypatch.setattr(
        kd,
        "run_skry_and_movescanner_gate",
        lambda _package: {
            "skry": {"status": "OK"},
            "movescanner": {"status": "EXIT_2", "findings_count": None},
        },
    )

    returncode = kd.main([
        "--package", str(package), "--output-json", str(output), "--no-neo4j", "--run-live-gate"
    ])

    assert returncode == 2
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["status"] == "DEGRADED"
    assert payload["live_gate_status"] == "DEGRADED"
