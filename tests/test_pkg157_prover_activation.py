"""PKG-157 N5 real prover activation and fail-closed evidence tests."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.ops import run_sui_prover_verified_specs as activation

ROOT = Path(__file__).resolve().parents[1]
REAL_SPEC_ROOT = ROOT / "external_frameworks" / "sui-prover" / "prover-core-libs" / "specs"


def test_real_move2024_spec_selection_excludes_mock_and_quarantine() -> None:
    packages = activation.discover_spec_packages(REAL_SPEC_ROOT)
    assert packages, "the checked-in official Move stdlib specs must be selected"
    stdlib = next(package for package in packages if package.path.name == "move-stdlib")
    assert stdlib.edition.startswith("2024")
    assert stdlib.annotated_specs_count == 179
    assert stdlib.source_sha256
    assert all(spec.spec_id for spec in stdlib.specs)
    assert all("quarantine" not in package.path.as_posix().lower() for package in packages)
    assert all("mock" not in package.path.as_posix().lower() for package in packages)

    with pytest.raises(ValueError, match="EXCLUDED_SPEC_PROVENANCE"):
        activation.load_spec_package(ROOT / "packages" / "navi_prime_mock_specs")


def test_parser_counts_real_pass_markers_not_binary_readiness() -> None:
    output = "\n".join(
        [
            "✓ std::u64_spec::bitwise_not_spec",
            "✓ std::u64_spec::max_spec",
            "✓ std::u64_spec::min_spec",
            "Verification successful",
            "non-vacuous",
        ]
    )
    report = activation.parse_prover_output(0, output, annotated_specs_count=3)
    assert report["status"] == "VERIFIED"
    assert report["verification_passed"] is True
    assert report["verified_targets"] == 3
    assert report["verified_specs"] == 3
    assert report["tool_error"] is False
    assert len(report["verified_spec_ids"]) == 3

    readiness = activation.probe_binary(
        ROOT / "does-not-exist" / "sui-prover", version_args=("--version",)
    )
    assert readiness["available"] is False
    assert "verified_targets" not in readiness
    assert "verified_specs" not in readiness


def test_parser_reads_boogie_summary_and_preserves_fail_closed_states() -> None:
    proved = activation.parse_prover_output(
        0,
        "Boogie program verifier finished with 2 verified, 0 errors\nVerification successful",
        annotated_specs_count=2,
    )
    assert proved["verified_targets"] == 2
    assert proved["verified_specs"] == 2

    no_specs = activation.parse_prover_output(
        0, "Verification successful\nNo specifications found", annotated_specs_count=0
    )
    assert no_specs["status"] == "NO_SPECS"
    assert no_specs["verified_targets"] == 0
    assert no_specs["verified_specs"] == 0

    build_error = activation.parse_prover_output(
        1, "", "Failed to build Move modules: Unbound module '0xdead::missing'", annotated_specs_count=1
    )
    assert build_error["status"] == "TOOL_ERROR"
    assert build_error["compilation_failed"] is True
    assert build_error["tool_error"] is True
    assert build_error["verified_specs"] == 0

    vacuous = activation.parse_prover_output(
        0, "✓ std::u64_spec::max_spec\nVerification successful\nvacuous requires", annotated_specs_count=1
    )
    assert vacuous["verification_passed"] is False
    assert vacuous["verified_specs"] == 0
    assert vacuous["tool_error"] is True

    counterexample = activation.parse_prover_output(
        1, "error: prover::ensures does not hold\nexiting with verification errors", annotated_specs_count=1
    )
    assert counterexample["status"] == "COUNTEREXAMPLE"
    assert counterexample["counterexample_detected"] is True
    assert counterexample["exit_code"] == 1
    assert counterexample["verified_specs"] == 0


def test_parser_does_not_accept_inflated_or_empty_success() -> None:
    inflated = activation.parse_prover_output(
        0, "verified_targets: 99\nVerification successful", annotated_specs_count=2
    )
    assert inflated["verified_targets"] == 2
    assert inflated["count_capped"] is True

    empty = activation.parse_prover_output(0, "", annotated_specs_count=1)
    assert empty["verified_targets"] == 0
    assert empty["verified_specs"] == 0
    assert empty["status"] == "TOOL_ERROR"


def _write_target(root: Path, name: str, version: int, *, assembly: bool = False) -> None:
    target = root / name
    target.mkdir(parents=True)
    (target / "Move.toml").write_text('[package]\nname = "demo"\nedition = "2024.beta"\n', encoding="utf-8")
    (target / "sources").mkdir()
    (target / "sources" / "demo.move").write_text("module 0x1::demo { public fun f(): u64 { 1 } }", encoding="utf-8")
    (target / "bytecode_modules").mkdir()
    (target / "bytecode_modules" / "demo.mv").write_bytes(
        activation.MOVE_MAGIC + version.to_bytes(4, "little") + b"real-fixture"
    )
    if assembly:
        out = target / "disassembled_v7"
        out.mkdir()
        (out / "demo.mv.asm").write_text("module 0x1::demo\n", encoding="utf-8")


def test_six_target_v7_hydration_is_measured_not_inferred() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        names = ["aftermath", "bluefin", "bucket", "cetus_clmm", "deepbook", "flowx"]
        for name in names:
            version = 7 if name in {"cetus_clmm", "deepbook"} else 6
            _write_target(root, name, version, assembly=version == 7)
        report = activation.inspect_move_v7_hydration(root)
        assert report["target_count"] == 6
        assert report["v7_targets"] == 2
        assert report["hydrated_targets"] == 2
        assert report["not_required_targets"] == 4
        assert report["ok"] is True

        # Removing one real assembly artifact changes the verdict; no binary
        # existence or directory existence can substitute for hydration.
        (root / "cetus_clmm" / "disassembled_v7" / "demo.mv.asm").unlink()
        degraded = activation.inspect_move_v7_hydration(root)
        assert degraded["ok"] is False
        assert degraded["status"] == "DEGRADED"
        assert next(row for row in degraded["targets"] if row["target"] == "cetus_clmm")["status"] == "MISSING"


def test_unavailable_execution_never_emits_verified_event(tmp_path: Path) -> None:
    package = activation.discover_spec_packages(REAL_SPEC_ROOT)[0]
    report = activation.run_prover(
        package,
        prover_bin=tmp_path / "missing-prover",
        boogie_bin=tmp_path / "missing-boogie",
        z3_bin=tmp_path / "missing-z3",
    )
    assert report["status"] == "UNAVAILABLE"
    assert report["verified_targets"] == 0
    assert report["verified_specs"] == 0
    with pytest.raises(ValueError, match="CLEAN_PROOF"):
        activation.build_execution_event(package, report)


def test_cli_probe_only_is_real_subprocess_and_json(tmp_path: Path) -> None:
    script = ROOT / "scripts" / "ops" / "run_sui_prover_verified_specs.py"
    completed = subprocess.run(
        [
            sys.executable,
            str(script),
            "--probe-only",
            "--spec-root",
            str(REAL_SPEC_ROOT),
            "--prover-bin",
            str(tmp_path / "missing-prover"),
            "--boogie-bin",
            str(tmp_path / "missing-boogie"),
            "--z3-bin",
            str(tmp_path / "missing-z3"),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert completed.returncode == 2
    payload = json.loads(completed.stdout)
    assert payload["status"] == "UNAVAILABLE"
    assert payload["verified_targets"] == 0
    assert payload["verified_specs"] == 0
    assert payload["spec_selection"]["packages"][0]["annotated_specs_count"] == 179


@pytest.mark.skipif(shutil.which("sui-prover") is None, reason="real local sui-prover is not installed")
def test_real_local_prover_when_installed(tmp_path: Path) -> None:
    """Execution-first smoke test; a failed real run is never converted to PASS."""
    package = activation.discover_spec_packages(REAL_SPEC_ROOT)[0]
    report = activation.run_prover(
        package,
        prover_bin=shutil.which("sui-prover") or "sui-prover",
        boogie_bin=shutil.which("boogie"),
        z3_bin=shutil.which("z3"),
        install_dir=tmp_path / "build",
        timeout=45,
        extra_args=("--functions", "bitwise_not_spec"),
    )
    assert report["command_line"][0]
    if report["verification_passed"]:
        assert report["verified_targets"] > 0
        assert report["verified_specs"] > 0
        assert report["tool_error"] is False
    else:
        assert report["verified_specs"] == 0
        assert report["status"] in {"TOOL_ERROR", "COUNTEREXAMPLE", "NO_PROOF", "TIMEOUT", "UNAVAILABLE"}
