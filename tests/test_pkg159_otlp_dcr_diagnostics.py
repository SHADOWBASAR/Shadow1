"""PKG-160 diagnostics contract tests: bicep/otlp_acceptance_dcr_diagnostics.bicep must
declare exactly ONE diagnosticSettings resource on the existing DCR-v2 with category
LogErrors resource-log category (LAW table DCRLogErrors) and the existing LAW as destination. No secrets, no other resources.
"""

from __future__ import annotations

import json
import pathlib
import re

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
BICEP_PATH = REPO_ROOT / "bicep" / "otlp_acceptance_dcr_diagnostics.bicep"
PARAMS_PATH = REPO_ROOT / "bicep" / "otlp_acceptance_dcr_diagnostics.parameters.json"


def test_exactly_one_new_resource_and_existing_refs():
    text = BICEP_PATH.read_text(encoding="utf-8")
    declarations = re.findall(r"^resource\s+(\S+)\s+['\"]([^'\"]+)['\"]", text, re.M)
    new_ones = [d for d in declarations if not re.search(
        r"resource\s+" + d[0] + r"\b[^\n]*\bexisting\b", text
    )]
    assert len(new_ones) == 1, declarations
    assert new_ones[0][1].startswith("Microsoft.Insights/diagnosticSettings@")
    for name, api in declarations:
        if api.startswith("Microsoft.Insights/dataCollectionRules@") or api.startswith(
            "Microsoft.OperationalInsights/workspaces@"
        ):
            assert re.search(r"resource\s+" + name + r"\b[^\n]*\bexisting\b", text)


def test_diagnostic_setting_dcrlogerrors_to_existing_law():
    text = BICEP_PATH.read_text(encoding="utf-8")
    assert re.search(r"scope:\s*dcr\b", text)
    assert re.search(r"category:\s*['\"]LogErrors['\"]", text)  # LAW table name is DCRLogErrors
    assert re.search(r"enabled:\s*true", text)
    assert re.search(r"workspaceId:\s*law\.id", text)
    assert re.search(r"param\s+dcrName\s+string\s*=\s*['\"]otlp-acceptance-dcr-v2['\"]", text)
    assert re.search(r"param\s+lawName\s+string\s*=\s*['\"]log-shadow-hk-obqlgs7bi4sf2['\"]", text)


def test_parameters_secret_free():
    values = json.loads(PARAMS_PATH.read_text(encoding="utf-8"))["parameters"]
    assert values["dcrName"]["value"] == "otlp-acceptance-dcr-v2"
    assert values["lawName"]["value"] == "log-shadow-hk-obqlgs7bi4sf2"
    raw = PARAMS_PATH.read_text(encoding="utf-8").lower()
    for forbidden in ("secret", "token", "password", "key=", "authorization"):
        assert forbidden not in raw
