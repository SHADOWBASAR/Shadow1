"""PKG-157 framework dependency matrix contract tests.

All checks are local and read-only. No framework binary, network, database, or
Mainnet path is executed by the matrix builder.
"""
from __future__ import annotations

import builtins
import copy
import json
from pathlib import Path

import pytest

from scripts.ops import framework_dependency_matrix as matrix


REQUIRED = {
    "movy",
    "movy_static_analysis",
    "movy_fuzz",
    "parallax",
    "revela",
    "skry",
    "move-scanner",
    "knowdit",
    "sui-prover",
    "boogie",
    "z3",
    "cvc5",
    "bitwuzla",
    "rust_controller",
    "python_feedback",
    "ladybug",
    "leontief_ucb",
}


def test_required_frameworks_and_closed_dataflow_are_declared():
    built = matrix.build_framework_dependency_matrix(
        which=lambda name: f"/fake/{name}",
        module_present=lambda name: True,
    )
    names = {row["name"] for row in built["frameworks"]}
    assert REQUIRED <= names
    assert matrix.validate_matrix(built) == []
    assert built["acceptance"] == {
        "declared": True,
        "built": False,
        "executed": False,
        "readback": False,
        "independent_accepted": False,
        "E1": 0,
        "E2": 0,
        "E3": 0,
        "full_loop_accepted": False,
    }
    assert built["mainnet_transactions"] == 0
    assert built["database_resets"] == 0


def test_missing_binary_is_explicit_and_never_executed():
    built = matrix.build_framework_dependency_matrix(
        which=lambda name: None,
        module_present=lambda name: False,
    )
    movy = next(row for row in built["frameworks"] if row["name"] == "movy")
    assert movy["status"] == "DECLARED_WITH_MISSING_INPUTS"
    assert "movy" in movy["missing_inputs"]["binaries"]
    assert movy["runtime_probe"]["executed"] is False
    assert movy["runtime_probe"]["readiness_only"] is True
    assert matrix.validate_matrix(built) == []


def test_validator_rejects_unknown_dependency_and_acceptance_promotion():
    built = matrix.build_framework_dependency_matrix(
        which=lambda name: f"/fake/{name}",
        module_present=lambda name: True,
    )
    broken = copy.deepcopy(built)
    broken["frameworks"][0]["depends_on"] = ("not-a-framework",)
    broken["acceptance"]["full_loop_accepted"] = True
    errors = matrix.validate_matrix(broken)
    assert any("unknown dependency" in error for error in errors)
    assert any("full_loop_accepted" in error for error in errors)


def test_real_repo_source_inputs_are_bound_to_existing_files():
    built = matrix.build_framework_dependency_matrix(
        which=lambda name: f"/fake/{name}",
        module_present=lambda name: True,
    )
    by_name = {row["name"]: row for row in built["frameworks"]}
    for name in ("movy", "sui-prover", "rust_controller", "python_feedback"):
        assert by_name[name]["source_checks"]
        assert all(row["present"] for row in by_name[name]["source_checks"])


def test_atomic_cli_output_and_check(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    destination = tmp_path / "nested" / "framework-matrix.json"
    rc = matrix.main([
        "--repo-root",
        str(matrix.REPO_ROOT),
        "--output-json",
        str(destination),
        "--check",
    ])
    assert rc == 0
    saved = json.loads(destination.read_text(encoding="utf-8"))
    assert saved["schema_version"] == matrix.SCHEMA_VERSION
    assert not destination.with_suffix(".json.tmp").exists()
    assert "FRAMEWORK_MATRIX_OK" in capsys.readouterr().out


def test_default_module_probe_does_not_import_parent_packages(monkeypatch: pytest.MonkeyPatch):
    real_import = builtins.__import__

    def _guard(name, *args, **kwargs):
        if name.startswith(("scripts", "src", "edge_memory")):
            raise AssertionError(f"unexpected package import: {name}")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _guard)
    assert matrix._module_present(
        "scripts.ops.framework_dependency_matrix", repo_root=matrix.REPO_ROOT
    )


def test_require_available_fails_closed_without_claiming_runtime(tmp_path: Path):
    destination = tmp_path / "matrix.json"
    rc = matrix.main([
        "--repo-root",
        str(matrix.REPO_ROOT),
        "--output-json",
        str(destination),
        "--require-available",
    ])
    assert rc == 1
    saved = json.loads(destination.read_text(encoding="utf-8"))
    assert saved["acceptance"]["executed"] is False
    assert saved["acceptance"]["full_loop_accepted"] is False
