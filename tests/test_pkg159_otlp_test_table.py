"""PKG-160 table schema isolation contract tests: the test table Bicep must create
exactly ONE new table with exactly the 14 production columns/types. No secrets.
"""

from __future__ import annotations

import json
import pathlib
import re

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
BICEP_PATH = REPO_ROOT / "bicep" / "otlp_acceptance_test_table.bicep"
PARAMS_PATH = REPO_ROOT / "bicep" / "otlp_acceptance_test_table.parameters.json"

PROD_COLUMNS = {
    "TimeGenerated": "datetime",
    "NodeName": "string",
    "NodeRole": "string",
    "GitCommit": "string",
    "RunId": "string",
    "ContentDigest": "string",
    "HeartbeatAge": "real",
    "DataAge": "real",
    "ApplyLag": "real",
    "FailedUnits": "int",
    "SpectralRadiusHat": "real",
    "E2TechnicalCount": "int",
    "E3Count": "int",
    "EvidenceTier": "string",
}


def test_exactly_one_new_table_existing_law():
    text = BICEP_PATH.read_text(encoding="utf-8")
    declarations = re.findall(r"^resource\s+(\S+)\s+['\"]([^'\"]+)['\"]", text, re.M)
    new_ones = [d for d in declarations if not re.search(
        r"resource\s+" + d[0] + r"\b[^\n]*\bexisting\b", text
    )]
    assert len(new_ones) == 1, declarations
    assert new_ones[0][1].startswith("Microsoft.OperationalInsights/workspaces/tables@")
    for name, api in declarations:
        if api.startswith("Microsoft.OperationalInsights/workspaces@") and not api.startswith(
            "Microsoft.OperationalInsights/workspaces/tables@"
        ):
            assert re.search(r"resource\s+" + name + r"\b[^\n]*\bexisting\b", text)
    assert "parent: law" in text


def test_same_14_columns_and_types_as_production_table():
    text = BICEP_PATH.read_text(encoding="utf-8")
    columns = dict(re.findall(r"\{\s*name:\s*['\"](\w+)['\"]\s*,\s*type:\s*['\"](\w+)['\"]\s*\}", text))
    assert set(columns.keys()) == set(PROD_COLUMNS.keys())
    assert columns == PROD_COLUMNS
    assert len(columns) == 14


def test_parameters_secret_free():
    values = json.loads(PARAMS_PATH.read_text(encoding="utf-8"))["parameters"]
    assert values["workspaceName"]["value"] == "log-shadow-hk-obqlgs7bi4sf2"
    assert values["testTableName"]["value"] == "ShadowAcceptanceTest_CL"
    raw = PARAMS_PATH.read_text(encoding="utf-8").lower()
    for forbidden in ("secret", "token", "password", "key=", "authorization"):
        assert forbidden not in raw
