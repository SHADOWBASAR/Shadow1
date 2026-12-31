"""ERSIN5 CI test-registration contract (TASK_ID ERSIN5-CI-TEST-REGISTRATION).

2026-12-31: the six committed Ersin5/Sonar/tree-sitter fix suites below exist
and are wired into the EXISTING pytest stages of all three CI test lists
("ci.yml", "azure-pipelines.yml", ".gitlab-ci.yml") -- no new jobs, stages,
or gates.  Only committed repository files are asserted (no placeholder
registrations), and the known FUTURE V7 verifier suite must NOT be required
by any CI file before it is committed.  GitHub Actions is billing-blocked
for this organization, so the ci.yml registration is contract-only (no
execution or green-gate claim), mirroring the established
ERSIN5-CI-REGISTRATION convention.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]

CI_FILES = (
    (ROOT / ".github" / "workflows" / "ci.yml", ".github/workflows/ci.yml"),
    (ROOT / "azure-pipelines.yml", "azure-pipelines.yml"),
    (ROOT / ".gitlab-ci.yml", ".gitlab-ci.yml"),
)

REGISTERED_SUITES = (
    "tests/test_move_tree_sitter_grammar_deploy.py",
    "tests/test_ersin5_prometheus_inventory.py",
    "tests/test_sonar_runtime_scheduler_fixes.py",
    "tests/test_ersin5_canonical_root_deploy.py",
    "tests/test_ersin5_leontief_live_inputs.py",
    "tests/test_sonar_cli_path_injection_fixes.py",
)

FUTURE_V7_SUITE = "tests/test_ersin5_v7_verifiers.py"


def test_registered_fix_suites_exist() -> None:
    """Every registered suite exists as a file in the repository tree."""
    for suite in REGISTERED_SUITES:
        assert (ROOT / suite).is_file(), f"{suite} does not exist"


@pytest.mark.parametrize(("ci_path", "ci_name"), CI_FILES)
def test_registered_fix_suites_are_wired_into_all_three_ci_test_lists(
    ci_path: Path, ci_name: str
) -> None:
    """Each of the six suites is registered in every CI test list."""
    ci_text = ci_path.read_text(encoding="utf-8")
    for suite in REGISTERED_SUITES:
        assert suite in ci_text, f"{suite} missing from {ci_name}"


@pytest.mark.parametrize(("ci_path", "ci_name"), CI_FILES)
def test_future_v7_suite_is_not_prematurely_required(
    ci_path: Path, ci_name: str
) -> None:
    """The uncommitted future V7 verifier suite stays unregistered."""
    ci_text = ci_path.read_text(encoding="utf-8")
    assert FUTURE_V7_SUITE not in ci_text, (
        f"{FUTURE_V7_SUITE} is a known future suite and must not be required "
        f"by {ci_name} before it is committed"
    )


@pytest.mark.parametrize(("ci_path", "ci_name"), CI_FILES)
def test_all_three_ci_files_stay_parseable_yaml(ci_path: Path, ci_name: str) -> None:
    """The three edited CI files still parse into YAML mappings."""
    parsed = yaml.safe_load(ci_path.read_text(encoding="utf-8"))
    assert isinstance(parsed, dict), f"{ci_name} did not parse into a YAML mapping"
