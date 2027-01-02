"""Focused offline regressions for the SonarCloud PR #7 security findings."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from scripts.ops import shadow_control_channel_bridge as control
from scripts.ops import validate_g0_graph_data_manifest as validator
from scripts.ops import v7_source_binding_ir as ir


def test_assignment_export_must_remain_below_ipc_staging_parent(tmp_path: Path):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    export = tmp_path / "canonical" / "export.arrow"
    export.parent.mkdir()
    export.write_bytes(b"ok")
    root, resolved_export = control._resolve_assignment_inputs(ipc, export)
    assert root == ipc.resolve()
    assert resolved_export == export.resolve()
    with pytest.raises(ValueError, match="Path traversal blocked"):
        control._resolve_assignment_inputs(ipc, tmp_path / ".." / "escape.arrow")


def test_v7_read_rejects_traversal_before_open(tmp_path: Path):
    with pytest.raises(ir.BindingError, match="Path traversal blocked"):
        ir._read_limited(tmp_path / ".." / "escape.mv", 16, "MODULE_READ_FAILED")


def test_v7_process_rejects_unsafe_absolute_executable(tmp_path: Path):
    with pytest.raises(ir.BindingError) as caught:
        ir._run_bounded_process(
            [str(tmp_path / "missing-binary"), "--version"],
            cwd=None, timeout=1, stdout_limit=16, stderr_limit=16,
        )
    assert caught.value.code == "UNSAFE_PROCESS_EXECUTABLE"


def test_validator_python_arguments_are_validated_before_spawn():
    runner = validator.Runner(host=None)
    with pytest.raises(ValueError, match="control characters"):
        runner.run_python("python3", "print('offline')", ("bad\narg",))
    with pytest.raises(ValueError, match="allowed bare name"):
        runner.run_python("definitely-not-a-real-python", "print('offline')")


def test_validator_manifest_read_is_confined_before_runner(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(validator, "Runner", lambda **kwargs: pytest.fail("Runner must not be constructed"))
    outside = Path(os.path.abspath(os.sep)) / "definitely-outside-shadow-manifest.json"
    with pytest.raises(SystemExit) as exc_info:
        validator.main(["--manifest", str(outside)])
    assert exc_info.value.code == 2
