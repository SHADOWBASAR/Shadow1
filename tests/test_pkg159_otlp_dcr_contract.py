"""PKG-159/PKG-162 DCR contract tests: bicep/otlp_acceptance_dcr.bicep must declare a
stream whose columns match the existing ShadowAcceptance_CL LAW table 1:1 (exactly its
14 columns, with matching types) and route them via a dataFlow with transformKql EXACTLY
'source' (no projection, no casts) to Custom-ShadowAcceptance_CL in the existing LAW.

Pure static contract checks (no network, no Azure mutation).
"""

from __future__ import annotations

import json
import pathlib
import re
import sys
from datetime import datetime, timezone

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "monitoring"))

import shadow_otlp_acceptance_exporter as otlp_exp  # noqa: E402

BICEP_PATH = REPO_ROOT / "bicep" / "otlp_acceptance_dcr.bicep"
PARAMS_PATH = REPO_ROOT / "bicep" / "otlp_acceptance_dcr.parameters.json"

EXPECTED_STREAM = "Custom-ShadowAcceptance_CL"
EXPECTED_OUTPUT_STREAM = "Custom-ShadowAcceptance_CL"

# LAW column -> DCR column type: 1:1 with the existing ShadowAcceptance_CL table.
# PKG162: transformKql 'source' forbids any projection, so the stream declaration
# must equal the destination schema exactly (14 columns, no exporter metadata).
EXPECTED_TYPES = {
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

# Exporter-only record metadata: present in the exporter's local record but never a
# LAW column; with transformKql 'source' these must never be declared in the stream.
EXPORTER_METADATA_FIELDS = ("Table", "Workspace", "TelemetryMode", "Status")


@pytest.fixture(scope="module")
def bicep_text():
    return BICEP_PATH.read_text(encoding="utf-8")


def test_bicep_exists_and_declares_exactly_one_new_resource(bicep_text):
    # exactly one resource WITHOUT the existing keyword (the new DCR); DCE/LAW are existing refs
    new_resources = [
        m
        for m in re.finditer(r"^resources+\S+\s+['\"]([^'\"]+)['\"](?![^=]*\bexisting\b)", bicep_text, re.M)
    ]
    declarations = re.findall(r"^resource\s+(\S+)\s+['\"]([^'\"]+)['\"]", bicep_text, re.M)
    new_ones = [d for d in declarations if not re.search(
        r"resource\s+" + d[0] + r"\b[^\n]*\bexisting\b", bicep_text
    )]
    assert len(new_ones) == 1, declarations
    assert new_ones[0][1].startswith("Microsoft.Insights/dataCollectionRules@")
    # DCE and LAW are existing references, never recreated
    for name, api in declarations:
        if api.startswith("Microsoft.Insights/dataCollectionEndpoints@") or api.startswith(
            "Microsoft.OperationalInsights/workspaces@"
        ):
            assert re.search(r"resource\s+" + name + r"\b[^\n]*\bexisting\b", bicep_text)


def test_stream_declaration_matches_law_table_1_1(bicep_text):
    assert len(EXPECTED_TYPES) == 14, EXPECTED_TYPES
    block = re.search(
        r"['\"]" + EXPECTED_STREAM + r"['\"]\s*:\s*\{(.*?)\n\s*\}\s*\n\s*\}",
        bicep_text,
        re.S,
    )
    assert block, "streamDeclarations block for Custom-ShadowAcceptance_CL not found"
    declared = dict(re.findall(r"\{\s*name:\s*['\"](\w+)['\"]\s*,\s*type:\s*['\"](\w+)['\"]\s*\}", block.group(1)))
    assert set(declared.keys()) == set(EXPECTED_TYPES.keys()), set(EXPECTED_TYPES) - set(declared)
    assert declared == EXPECTED_TYPES
    # exporter-only metadata fields must never be declared in the 'source' stream
    for meta in EXPORTER_METADATA_FIELDS:
        assert meta not in declared
    # the exporter record still carries the metadata locally (receipt/dry-run scope);
    # the 1:1 stream is the ingestion contract, not the local receipt contract
    record = otlp_exp.build_shadow_acceptance_record(None, env="prod")
    assert set(EXPECTED_TYPES) <= set(record.keys())
    assert set(EXPORTER_METADATA_FIELDS) <= set(record.keys())


def test_dataflow_routes_to_microsoft_table_stream(bicep_text):
    flow = re.search(r"dataFlows:\s*\[(.*)", bicep_text, re.S)
    assert flow
    body = bicep_text
    assert "streams: [ streamName ]" in body
    assert "'shadow-acceptance-law'" in body
    assert "outputStream: outputStream" in body
    assert "transformKql" in body
    assert re.search(r"param\s+streamName\s+string\s*=\s*['\"]" + EXPECTED_STREAM + r"['\"]", bicep_text)
    assert re.search(r"param\s+outputStream\s+string\s*=\s*['\"]" + EXPECTED_OUTPUT_STREAM + r"['\"]", bicep_text)
    assert re.search(r"workspaceResourceId:\s*law\.id", bicep_text)


LAW_COLUMNS = set(EXPECTED_TYPES)


def test_transform_kql_is_exactly_source(bicep_text):
    m = re.search(r"transformKql:\s*['\"]([^'\"]+)['\"]", bicep_text)
    assert m, "transformKql not found"
    kql = m.group(1)
    # PKG162: exactly the pass-through 'source'; any projection/cast would break the
    # 1:1 schema match with the 14-column LAW table and reintroduce transformation
    # errors at the ingestion plane (TransformationErrors_Count, 2026-12-28).
    assert kql == "source", kql
    assert "project" not in kql
    assert "coalesce" not in kql.lower()  # null semantics: no 0-substitution ever
    assert len(LAW_COLUMNS) == 14


def test_ingestion_body_exactly_14_dcr_law_columns_and_type_parity(bicep_text):
    """PKG162 follow-up: the exporter ingestion body carries EXACTLY the 14
    DCR/LAW columns (metadata is receipt-only); JSON value types match the DCR
    column types 1:1, and null semantics stay consistent (missing == null)."""
    now = datetime(2026, 12, 29, 1, 0, tzinfo=timezone.utc)
    payload = {
        "ts_utc": "2026-12-29T00:59:00Z",
        "kuzu_l2_arrow": {"updated_at": "2026-12-29T00:58:00Z"},
        "math_4maps": {"spectral_radius_hat": 1.25},
    }
    record = otlp_exp.build_shadow_acceptance_record(
        payload,
        node_name="vm1",
        node_role="gcp_primary_multirole",
        git_commit="abc1234",
        run_id="r1",
        failed_units=0,
        apply_lag_secs=1.5,
        e2_technical_count=0,
        e3_count=0,
        evidence_tier="E1",
        now_utc=now,
    )
    body = otlp_exp.build_ingestion_body(record)
    # exactly the 14 declared columns minus TimeGenerated (service-stamped)
    assert set(body.keys()) == set(EXPECTED_TYPES) - {"TimeGenerated"}
    for meta in EXPORTER_METADATA_FIELDS:
        assert meta not in body
    # JSON value type parity with the DCR column types
    for key, value in body.items():
        col_type = EXPECTED_TYPES[key]
        if col_type == "string":
            assert isinstance(value, str), (key, value)
        elif col_type == "int":
            assert isinstance(value, int) and not isinstance(value, bool), (key, value)
        elif col_type == "real":
            assert isinstance(value, (int, float)) and not isinstance(value, bool), (key, value)
        else:  # pragma: no cover - datetime column is never sent
            raise AssertionError(f"unexpected sent column {key}")
    # null semantics: offline record omits null-valued fields entirely
    offline = otlp_exp.build_shadow_acceptance_record(None, now_utc=now)
    offline_body = otlp_exp.build_ingestion_body(offline)
    assert None not in offline_body.values()
    assert set(offline_body.keys()) <= set(EXPECTED_TYPES) - {"TimeGenerated"}
    # exporter SSOT == DCR stream declaration (bicep 1:1 parity)
    block = re.search(
        r"['\"]" + EXPECTED_STREAM + r"['\"]\s*:\s*\{(.*?)\n\s*\}\s*\n\s*\}",
        bicep_text,
        re.S,
    )
    assert block, "streamDeclarations block not found"
    declared = re.findall(r"\{\s*name:\s*['\"](\w+)['\"]\s*,\s*type:\s*['\"](\w+)['\"]\s*\}", block.group(1))
    assert {name for name, _t in declared} == set(otlp_exp.SHADOW_ACCEPTANCE_INGESTION_COLUMNS)
    assert set(otlp_exp.EXPORTER_RECEIPT_ONLY_METADATA) == set(EXPORTER_METADATA_FIELDS)


def test_dcr_must_associate_existing_dce(bicep_text):
    # Live-proven 2026-12-28: without this association Logs Ingestion returns HTTP 403
    # "DCE FQDN is not associated with the data collection rule". The association must
    # exist from creation time (v2), since adding it to an existing DCR did not take
    # effect at the ingestion plane.
    assert re.search(r"dataCollectionEndpointId:\s*dce\.id", bicep_text)
    assert re.search(r"param\s+dcrName\s+string\s*=\s*['\"]otlp-acceptance-dcr-v2['\"]", bicep_text)
    assert re.search(r"resource\s+dcr\s+[^\n]*=\s*\{\s*\n\s*name:\s*dcrName", bicep_text)


def test_v2_parameters_create_new_dcr_with_same_targets():
    v2 = json.loads((REPO_ROOT / "bicep" / "otlp_acceptance_dcr_v2.parameters.json").read_text(encoding="utf-8"))["parameters"]
    assert v2["dcrName"]["value"] == "otlp-acceptance-dcr-v2"
    assert v2["dataCollectionEndpointName"]["value"] == "dce-shadow-hk-obqlgs7bi4sf2"
    assert v2["logAnalyticsWorkspaceName"]["value"] == "log-shadow-hk-obqlgs7bi4sf2"
    assert v2["streamName"]["value"] == EXPECTED_STREAM
    assert v2["outputStream"]["value"] == EXPECTED_OUTPUT_STREAM
    raw = (REPO_ROOT / "bicep" / "otlp_acceptance_dcr_v2.parameters.json").read_text(encoding="utf-8").lower()
    for forbidden in ("secret", "token", "password", "key=", "authorization"):
        assert forbidden not in raw


def test_parameters_file_complete_and_secret_free():
    params = json.loads(PARAMS_PATH.read_text(encoding="utf-8"))
    values = params["parameters"]
    for key in (
        "location",
        "dcrName",
        "dataCollectionEndpointName",
        "logAnalyticsWorkspaceName",
        "streamName",
        "outputStream",
    ):
        assert key in values, key
        v = values[key]["value"]
        assert isinstance(v, str) and v, key
    assert values["streamName"]["value"] == EXPECTED_STREAM
    assert values["outputStream"]["value"] == EXPECTED_OUTPUT_STREAM
    assert values["dcrName"]["value"] == "otlp-acceptance-dcr-v2"  # active productive DCR
    # no credential-like material anywhere in the parameters file
    raw = PARAMS_PATH.read_text(encoding="utf-8").lower()
    for forbidden in ("secret", "token", "password", "key=", "authorization"):
        assert forbidden not in raw


def test_outputs_expose_cutover_values(bicep_text):
    for out in ("dcrImmutableId", "streamName", "logsIngestionUri", "dcrResourceId"):
        assert re.search(r"output\s+" + out + r"\b", bicep_text), out
    assert re.search(r"dcrImmutableId string = dcr\.properties\.immutableId", bicep_text)
    assert re.search(r"logsIngestionUri string = dce\.properties\.logsIngestion\.endpoint", bicep_text)


def test_api_version_compatible_with_logs_ingestion_2023_01_01(bicep_text):
    # DCR resource API must be >= 2023-03-11 (supports streamDeclarations + transformKql)
    m = re.search(r"dataCollectionRules@(\d{4}-\d{2}-\d{2})", bicep_text)
    assert m
    assert m.group(1) >= "2023-03-11"


ACTIVE_DCR_IMMUTABLE_ID = "dcr-108ee57da0314debb4c5c03200b32ed5"
LEGACY_DCR_IMMUTABLE_ID = "dcr-716d251bef384e549afcb5103a0db0a9"


def test_active_v2_dcr_consistent_across_env_bicep_and_params():
    env_text = (REPO_ROOT / "config" / "shadow_telemetry_env.example").read_text(encoding="utf-8")
    # ACTIVE assignment must be exactly the v2 immutable id
    m = re.search(r"^SHADOW_OTLP_DCR_IMMUTABLE_ID=(\S+)", env_text, re.M)
    assert m, "active SHADOW_OTLP_DCR_IMMUTABLE_ID assignment missing in env example"
    assert m.group(1) == ACTIVE_DCR_IMMUTABLE_ID
    # legacy id may only appear as documented rollback reference, never as active assignment
    assert not re.search(r"^SHADOW_OTLP_DCR_IMMUTABLE_ID=" + LEGACY_DCR_IMMUTABLE_ID, env_text, re.M)
    assert LEGACY_DCR_IMMUTABLE_ID in env_text  # documented reference retained
    # bicep default and both parameter files must target the active v2 rule
    bicep_text = BICEP_PATH.read_text(encoding="utf-8")
    assert re.search(r"param\s+dcrName\s+string\s*=\s*['\"]otlp-acceptance-dcr-v2['\"]", bicep_text)
    for p in (PARAMS_PATH, REPO_ROOT / "bicep" / "otlp_acceptance_dcr_v2.parameters.json"):
        values = json.loads(p.read_text(encoding="utf-8"))["parameters"]
        assert values["dcrName"]["value"] == "otlp-acceptance-dcr-v2", str(p)
