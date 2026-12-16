"""Regression tests for v24 dynamic Movy runner result classification.

The tests import the orchestrator but exercise only result classification and a
stubbed command runner; no real loop, SSH, systemd, VM or database is invoked.
"""

from __future__ import annotations

import pytest

from scripts import movy_dual_solver_sync_orchestrator as orch


def _res(
    *,
    returncode: object = 0,
    timed_out: bool = False,
    stdout_tail: str = "",
    stderr_tail: str = "",
    include_returncode: bool = True,
) -> dict[str, object]:
    result: dict[str, object] = {
        "timed_out": timed_out,
        "duration_s": 0.01,
        "stdout_tail": stdout_tail,
        "stderr_tail": stderr_tail,
    }
    if include_returncode:
        result["returncode"] = returncode
    return result


@pytest.mark.parametrize(
    ("static_res", "fuzz_res", "expected_status", "expected_static_reason", "expected_fuzz_reason"),
    [
        pytest.param(
            _res(returncode=2, stderr_tail="error: unexpected argument '--epoch' found"),
            _res(returncode=0, stderr_tail="\x1b[31merror:\x1b[0m Could not resolve the name 'oracle'"),
            "EXECUTED_NONZERO",
            "NONZERO_RETURNCODE_2",
            "COMPILER_OR_CLI_ERROR_TEXT",
            id="real-gcp-json-static-nonzero-plus-ansi-compiler-error-fuzz-rc0",
        ),
        pytest.param(
            _res(returncode=0, timed_out=True),
            _res(returncode=0),
            "EXECUTED_FAIL_CLOSED",
            "TIMEOUT",
            "OK",
            id="timeout-fail-closed-even-rc0",
        ),
        pytest.param(
            _res(include_returncode=False),
            _res(returncode=0),
            "EXECUTED_FAIL_CLOSED",
            "MISSING_RETURNCODE",
            "OK",
            id="missing-returncode-fail-closed",
        ),
        pytest.param(
            _res(returncode=True),
            _res(returncode=0),
            "EXECUTED_FAIL_CLOSED",
            "INVALID_RETURNCODE",
            "OK",
            id="boolean-returncode-is-not-success",
        ),
        pytest.param(
            {"returncode": 0, "stdout_tail": "ok", "stderr_tail": ""},
            _res(returncode=0),
            "EXECUTED_FAIL_CLOSED",
            "TIMEOUT",
            "OK",
            id="missing-timeout-boolean-fail-closed",
        ),
        pytest.param(
            _res(returncode=0, stderr_tail="", stdout_tail="ok") | {"compile_error": True},
            _res(returncode=0),
            "EXECUTED_FAIL_CLOSED",
            "COMPILER_OR_CLI_ERROR_TEXT",
            "OK",
            id="full-output-compiler-error-survives-tail-truncation",
        ),
        pytest.param(
            _res(returncode=0, stderr_tail="warning: dependency graph incomplete"),
            _res(returncode=0, stdout_tail="ok\nwarning: corpus seed skipped"),
            "EXECUTED_OK",
            "OK",
            "OK",
            id="warnings-alone-are-not-errors",
        ),
        pytest.param(
            _res(returncode=0, stdout_tail="static ok"),
            _res(returncode=0, stdout_tail="fuzz ok"),
            "EXECUTED_OK",
            "OK",
            "OK",
            id="both-success-positive",
        ),
    ],
)
def test_dynamic_movy_target_status_fail_closed(
    static_res: dict[str, object],
    fuzz_res: dict[str, object],
    expected_status: str,
    expected_static_reason: str,
    expected_fuzz_reason: str,
) -> None:
    status, reasons = orch._classify_dynamic_movy_target_run(static_res, fuzz_res)

    assert status == expected_status
    assert reasons == {
        "static_analysis": expected_static_reason,
        "fuzz": expected_fuzz_reason,
    }


def test_execute_bounded_movy_target_run_preserves_schema_and_reasons(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    movy_runs = tmp_path / "movy_runs"
    monkeypatch.setattr(orch, "MOVY_RUNS", str(movy_runs))
    candidate = {
        "protocol": "typus",
        "package_dir": str(tmp_path / "move_targets" / "typus"),
        "package_id": "0x" + "1" * 64,
        "combined_score": 1.23,
        "sources": ["knn_transfer_targets"],
    }
    (tmp_path / "move_targets" / "typus").mkdir(parents=True)
    calls: list[list[str]] = []

    def _runner(argv: list[str], timeout_s: int) -> dict[str, object]:
        calls.append(argv)
        if argv[2] == "static-analysis":
            return _res(returncode=2, stderr_tail="error: unexpected argument '--epoch' found")
        return _res(returncode=0, stderr_tail="warning: no crashes")

    run = orch._execute_bounded_movy_target_run(
        candidate,
        ipc_root=tmp_path / "ipc",
        movy_binary="/usr/local/bin/movy",
        fork_url="http://127.0.0.1:9005",
        fuzz_time_limit_s=45,
        command_runner=_runner,
    )

    assert run["status"] == "EXECUTED_NONZERO"
    assert run["status_reasons"] == {"static_analysis": "NONZERO_RETURNCODE_2", "fuzz": "OK"}
    assert run["static_analysis"]["returncode"] == 2
    assert run["fuzz"]["returncode"] == 0
    assert calls[0][1:3] == ["sui", "static-analysis"]
    assert calls[1][1:3] == ["sui", "fuzz"]


@pytest.mark.parametrize("bad_result", [None, [], "invalid", 7])
@pytest.mark.parametrize("bad_stage", ["static-analysis", "fuzz"])
def test_execute_missing_result_is_recorded_without_unpacking_crash(
    tmp_path, monkeypatch: pytest.MonkeyPatch, bad_result, bad_stage
) -> None:
    monkeypatch.setattr(orch, "MOVY_RUNS", str(tmp_path / "runs"))
    monkeypatch.setattr(orch, "_resolve_dynamic_target_oracle", lambda *args: None)
    candidate = {
        "protocol": "fixture", "package_dir": str(tmp_path), "package_id": "0x1",
        "combined_score": 0.0, "sources": [],
    }
    result = orch._execute_bounded_movy_target_run(
        candidate, ipc_root=tmp_path, movy_binary="unused",
        fork_url="http://127.0.0.1:9002", fuzz_time_limit_s=45,
        command_runner=lambda argv, timeout: bad_result if argv[2] == bad_stage else _res(),
    )
    key = "static_analysis" if bad_stage == "static-analysis" else "fuzz"
    assert result["status"] == "EXECUTED_FAIL_CLOSED"
    assert result["status_reasons"][key] == "MISSING_RESULT"
    assert set(result[key]) == {"argv"}


def test_false_returncode_is_not_integer_zero() -> None:
    ok, reason = orch._classify_dynamic_movy_command_result(_res(returncode=False))
    assert (ok, reason) == (False, "INVALID_RETURNCODE")


def test_run_bounded_movy_command_sets_compile_error_before_tail_truncation(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Proc:
        returncode = 0
        stdout = "prefix error: unexpected argument '--epoch' found " + ("x" * 500)
        stderr = ""

    monkeypatch.setattr(orch.subprocess, "run", lambda *args, **kwargs: _Proc())

    result = orch._run_bounded_movy_command(["movy", "sui", "static-analysis"], 5)

    assert result["returncode"] == 0
    assert result["timed_out"] is False
    assert result["compile_error"] is True
    assert "unexpected argument" not in result["stdout_tail"]
    ok, reason = orch._classify_dynamic_movy_command_result(result)
    assert ok is False
    assert reason == "COMPILER_OR_CLI_ERROR_TEXT"
