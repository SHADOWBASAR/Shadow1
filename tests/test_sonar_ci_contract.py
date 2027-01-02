import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]

# SONARCLOUD-EU-PROJECT-BINDING-RECOVERY (2026-12-31): exact binding contract for
# the verified SonarCloud EU project. Interface: Sonar config -> CI scanner ->
# exact EU project. The legacy US binding (sonarqube.us / shadowbasar /
# SHADOWBASAR_Shadow1) must never return to the scanner interface.
EXPECTED_SONAR_HOST_URL = "https://sonarcloud.io"
EXPECTED_SONAR_ORGANIZATION = "shadowbasar-2"
EXPECTED_SONAR_PROJECT_KEY = "SHADOWBASAR_Shadow12"

_LEGACY_SONAR_HOST = "sonarqube.us"
_LEGACY_SONAR_PROJECT_KEY = re.compile(r"SHADOWBASAR_Shadow1(?![0-9])")
_LEGACY_SONAR_ORGANIZATION = re.compile(r"(?<![A-Za-z0-9-])shadowbasar(?![A-Za-z0-9-])")
_SONAR_INTERFACE_FILES = (
    "sonar-project.properties",
    ".sonar-config.json",
    ".github/workflows/ci.yml",
    ".github/workflows/shadow-clean-index.yml",
)


def _sonar_properties():
    properties = {}
    for line in (ROOT / "sonar-project.properties").read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key, value = stripped.split("=", 1)
            properties[key.strip()] = value.strip()
    return properties


@pytest.fixture(scope="module")
def workflow():
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


def test_sonar_runs_on_supported_pushes_and_internal_prs_with_read_permissions(workflow):
    assert workflow["on"]["push"]["branches"] == [
        "main",
        "feat/openclaw-sync",
        "feat/movy-01-06-integration",
        "feat/g0-unified-freeze",
    ]
    assert "pull_request" in workflow["on"]
    assert "pull_request_target" not in workflow["on"]
    sonar = workflow["jobs"]["sonar"]
    assert "github.event_name == 'push'" in sonar["if"]
    assert "refs/heads/main" in sonar["if"]
    assert "refs/heads/feat/openclaw-sync" in sonar["if"]
    assert "refs/heads/feat/movy-01-06-integration" in sonar["if"]
    assert "refs/heads/feat/g0-unified-freeze" in sonar["if"]
    assert "github.event.pull_request.head.repo.full_name == github.repository" in sonar["if"]
    assert sonar["permissions"] == {"contents": "read"}
    assert 0 < sonar["timeout-minutes"] <= 15
    assert "SONAR_TOKEN" not in str(
        {name: job for name, job in workflow["jobs"].items() if name != "sonar"}
    )


def test_sonar_consumes_the_python_jobs_required_coverage(workflow):
    python_job = workflow["jobs"]["python"]
    sonar = workflow["jobs"]["sonar"]
    assert sonar["needs"] == "python"
    test_run = next(
        step["run"] for step in python_job["steps"] if "python -m pytest" in step.get("run", "")
    )
    assert 'python -c "import pytest_cov"' in test_run.splitlines()
    assert "--cov-report=xml:coverage.xml" in test_run
    assert "test -s coverage.xml" in test_run.splitlines()
    assert "tests/test_pkg78_mcp_guard_and_overwatch.py" in test_run
    assert "tests/test_overwatch_forecast_evaluation.py" in test_run

    upload = next(
        step["with"]
        for step in python_job["steps"]
        if step.get("uses", "").startswith("actions/upload-artifact@")
    )
    download = next(
        step["with"]
        for step in sonar["steps"]
        if step.get("uses", "").startswith("actions/download-artifact@")
    )
    assert "coverage.xml" in upload["path"].splitlines()
    assert download["name"] == upload["name"]
    assert "run-id" not in download
    assert "repository" not in download
    stage = next(
        step["run"] for step in sonar["steps"] if step["name"] == "Stage Python coverage report"
    )
    artifact_path = download["path"].replace("${{ runner.temp }}", "$RUNNER_TEMP")
    assert f'report="{artifact_path}/coverage.xml"' in stage
    assert 'if [[ ! -s "$report" ]]; then' in stage
    assert 'cp "$report" coverage.xml' in stage
    project = (ROOT / "sonar-project.properties").read_text(encoding="utf-8")
    assert "sonar.python.coverage.reportPaths=coverage.xml" in project.splitlines()


def test_sonar_uses_configured_server_and_waits_for_the_gate(workflow):
    sonar = workflow["jobs"]["sonar"]
    assert "continue-on-error" not in sonar
    assert sonar["runs-on"] == "${{ fromJSON(vars.SONAR_RUNNER_LABELS || '\"ubuntu-latest\"') }}"
    steps = sonar["steps"]
    preflight, checkout, *_, scanner = steps
    scanner_environment = {
        "SONAR_TOKEN": "${{ secrets.SONAR_TOKEN }}",
        "SONAR_HOST_URL": "${{ vars.SONAR_HOST_URL }}",
    }
    assert preflight["shell"] == "python"
    assert preflight["env"] == {
        **scanner_environment,
        "SONAR_RUNNER_LABELS": "${{ vars.SONAR_RUNNER_LABELS }}",
    }
    assert checkout["with"]["fetch-depth"] == 0
    assert checkout["with"]["persist-credentials"] is False
    assert scanner["env"] == scanner_environment
    assert scanner["uses"].startswith("SonarSource/sonarqube-scan-action@")
    assert set(scanner["with"]["args"].split()) == {
        "-Dsonar.qualitygate.wait=true",
        "-Dsonar.qualitygate.timeout=300",
    }
    assert all("continue-on-error" not in step for step in steps)


@pytest.mark.parametrize(
    ("url", "token", "labels", "expected_error"),
    [
        ("", "test-token", "", "SKIP"),
        ("https://sonar.example.com", "", "", "SKIP"),
        ("ftp://sonar.example.com", "test-token", "", "must be an HTTP(S) URL"),
        ("https://user:pass@sonar.example.com", "test-token", "", "without credentials"),
        ("https://sonar.example.com?key=value", "test-token", "", "without credentials"),
        ("http://192.168.10.8:9000", "test-token", "", "Set SONAR_RUNNER_LABELS"),
        ("http://localhost:9000", "test-token", "", "Set SONAR_RUNNER_LABELS"),
        ("http://[::1]:9000", "test-token", "", "Set SONAR_RUNNER_LABELS"),
        ("http://jetson.local:9000", "test-token", "", "Set SONAR_RUNNER_LABELS"),
        ("http://jetson.local:9000", "test-token", '["self-hosted","linux"]', None),
        ("https://sonar.example.com/sonar", "test-token", "", None),
    ],
)
def test_sonar_preflight_requires_an_explicit_server_and_lan_runner(
    workflow, url, token, labels, expected_error
):
    run = workflow["jobs"]["sonar"]["steps"][0]["run"]
    result = subprocess.run(
        [sys.executable, "-c", run],
        env={**os.environ, "SONAR_HOST_URL": url, "SONAR_TOKEN": token, "SONAR_RUNNER_LABELS": labels},
        capture_output=True,
        text=True,
        check=False,
    )
    if expected_error == "SKIP":
        assert result.returncode == 1, result.stderr
        assert "::notice::SonarQube scan skipped:" in result.stdout
        assert not token or token not in result.stdout
        assert not url or url not in result.stdout
    elif expected_error is None:
        assert result.returncode == 0, result.stderr
        assert not result.stdout
    else:
        assert result.returncode == 1, result.stderr
        assert result.stdout.startswith("::error::SonarQube scan unavailable.")
        assert expected_error in result.stdout
        assert not token or token not in result.stdout
        assert not url or url not in result.stdout


def test_sonar_properties_bind_the_scanner_to_the_verified_eu_project():
    properties = _sonar_properties()
    assert properties["sonar.projectKey"] == EXPECTED_SONAR_PROJECT_KEY
    assert properties["sonar.organization"] == EXPECTED_SONAR_ORGANIZATION
    assert properties["sonar.host.url"] == EXPECTED_SONAR_HOST_URL


def test_sonar_cli_config_binds_the_verified_eu_project():
    config = json.loads((ROOT / ".sonar-config.json").read_text(encoding="utf-8"))
    project = config["project"]
    assert project["path"] == "."
    assert project["region"] == "eu"
    assert project["projectKey"] == EXPECTED_SONAR_PROJECT_KEY
    assert project["organization"] == EXPECTED_SONAR_ORGANIZATION


def test_ci_scanner_interface_keeps_no_legacy_us_binding():
    for relative_path in _SONAR_INTERFACE_FILES:
        interface_text = (ROOT / relative_path).read_text(encoding="utf-8")
        assert _LEGACY_SONAR_HOST not in interface_text, relative_path
        assert not _LEGACY_SONAR_PROJECT_KEY.search(interface_text), relative_path
        assert not _LEGACY_SONAR_ORGANIZATION.search(interface_text), relative_path


def test_ci_python_job_executes_this_contract_test(workflow):
    python_job = workflow["jobs"]["python"]
    pytest_runs = [
        step["run"]
        for step in python_job["steps"]
        if "python -m pytest" in step.get("run", "")
    ]
    assert pytest_runs, "python job has no pytest step"
    assert any("tests/test_sonar_ci_contract.py" in run for run in pytest_runs)
