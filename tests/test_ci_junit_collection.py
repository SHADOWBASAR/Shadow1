"""Regression coverage for independent Cargo and nextest output directories."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


SPEC = importlib.util.spec_from_file_location(
    "ci_run_checks", Path(__file__).parents[1] / "scripts/ci/run_checks.py"
)
ci = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ci)


@pytest.mark.parametrize("emit_report", [True, False])
def test_collection_with_external_cargo_target(tmp_path, monkeypatch, emit_report):
    root = tmp_path / "source"
    (root / ".config").mkdir(parents=True)
    (root / ".config/nextest.toml").write_text(
        '[profile.ci.junit]\npath = "junit.xml"\n', encoding="utf-8"
    )
    manifests = {
        label: root / subdir / "Cargo.toml"
        for label, subdir in [("root", ""), ("controller", "controller"), ("adapters", "adapters")]
    }
    out = root / "artifacts"
    (out / "test-results").mkdir(parents=True)
    for label, manifest in manifests.items():
        old = manifest.parent / "target/nextest/ci/junit.xml"
        old.parent.mkdir(parents=True, exist_ok=True)
        old.write_text("stale source", encoding="utf-8")
        (out / f"test-results/rust-{label}.xml").write_text("stale published", encoding="utf-8")
    monkeypatch.setattr(ci, "ROOT", root)
    monkeypatch.setattr(ci, "OUT", out)
    monkeypatch.setattr(ci, "MANIFESTS", manifests)
    monkeypatch.setenv("CARGO_TARGET_DIR", str(tmp_path / "external-cache"))
    monkeypatch.setattr(ci.sys, "argv", ["run_checks.py", "rust", "--rust-runner", "nextest"])

    def cargo(command, **kwargs):
        if command[1] == "nextest":
            manifest = Path(command[command.index("--manifest-path") + 1])
            report = manifest.parent / "target/nextest/ci/junit.xml"
            assert not report.exists(), "stale report must not count as current evidence"
            if emit_report:
                report.write_text("<testsuites/>", encoding="utf-8")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(ci.subprocess, "run", cargo)
    assert ci.main() == (0 if emit_report else 1)
    published = list((out / "test-results").glob("*.xml"))
    assert len(published) == (3 if emit_report else 0)
    summary = json.loads((out / "rust-summary.json").read_text(encoding="utf-8"))
    assert sum(check["exit_code"] for check in summary["checks"]) == (0 if emit_report else 3)
