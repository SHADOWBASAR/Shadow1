"""Focused regression contracts for the PKG155 GitLab/Sonar repair.

The hosted GitLab jobs for the referenced pipelines were rejected before a
runner started (``ci_quota_exceeded``).  These tests therefore pin the
locally verified CI configuration fix, without claiming a hosted green run.
"""

from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CI = (ROOT / ".gitlab-ci.yml").read_text(encoding="utf-8")
PYPROJECT = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
SONAR = (ROOT / "sonar-project.properties").read_text(encoding="utf-8")


def _graph_job() -> str:
    """Return only the graph job, excluding unrelated Python jobs."""

    match = re.search(
        r"(?ms)^multi-graph-and-leontief-parity:\n(?P<body>.*?)(?=^rust-controller-and-crates-verify:)",
        CI,
    )
    assert match is not None, "multi-graph-and-leontief-parity job is missing"
    return match.group("body")


def test_gitlab_ladybug_pin_matches_pyproject_and_lockfile() -> None:
    job = _graph_job()
    assert "ladybug>=0.24.0,<1" in PYPROJECT
    assert "ladybug==0.24.0" in job
    assert "real-ladybug" not in job
    assert "real_ladybug" not in job


def test_gitlab_smoke_uses_the_installed_ladybug_distribution() -> None:
    job = _graph_job()
    assert re.search(
        r"graph_engine_parity_smoke\.py\s+ladybug\s+>\s+artifacts/gitlab-graph-parity/ladybug\.json",
        job,
    )
    # The smoke script uses importlib.metadata.version(<argument>).  Keeping
    # the argument aligned with the installed distribution prevents a
    # PackageNotFoundError after the LadybugDB cutover.
    assert "graph_engine_parity_smoke.py real-ladybug" not in job


def test_gitlab_graph_job_keeps_its_verification_scope() -> None:
    job = _graph_job()
    for dependency in (
        "kuzu==0.11.3",
        "arcadedb==26.11.1.post3",
        "numpy==2.2.6",
        "pyarrow==20.0.0",
        "pytest==9.0.2",
        "jsonschema",
        "z3-solver",
    ):
        assert dependency in job
    for test_path in (
        "tests/test_pkg31_multigraph_arrow_and_cpg_links.py",
        "tests/test_pkg30_pkg32_live_leontief_atlas_and_antifp.py",
        "tests/test_arcadedb_ladybug_leontief_closed_loop.py",
        "tests/test_pkg39_zero_json_streaming_supradiim_and_hdc.py",
        "research/quality_atlas/test_effort_leontief.py",
    ):
        assert test_path in job
    assert "--ignore" not in job
    assert "--deselect" not in job


def test_sonar_configuration_does_not_hide_active_sources_or_tests() -> None:
    exclusion_line = next(
        line for line in SONAR.splitlines() if line.startswith("sonar.exclusions=")
    )
    exclusions = set(exclusion_line.split("=", 1)[1].split(","))
    for active_root in (
        "src/sui_audit_workflow/**",
        "edge_memory/**",
        "research/**",
        "scripts/**",
        "rust_controller/src/**",
        "tests/**",
    ):
        assert active_root not in exclusions
    assert "sonar.tests=rust_controller/tests,tests" in SONAR
    assert "sonar.issue.ignore" not in SONAR
