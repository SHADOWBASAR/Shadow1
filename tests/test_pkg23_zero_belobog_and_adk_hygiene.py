"""GAP-M3/M4: local Move oracle and fail-closed ADK audit output."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _adk_module():
    spec = importlib.util.spec_from_file_location("adk_pkg23_hygiene", ROOT / "cloud_platform/adk_swarm_app/main.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_move_oracle_has_no_belobog_dependency_and_retains_fail_closed_marker():
    source = (ROOT / "data/oracles/navi_prime_oracle.move").read_text(encoding="utf-8")
    assert "belobog::" not in source
    assert "oracle::crash_because(" not in source
    assert "fun crash_because(" in source
    assert "abort 1" in source
    assert "crash_because(" in source


def test_audit_without_pipeline_evidence_never_emits_mock_finding(monkeypatch):
    adk = _adk_module()
    monkeypatch.delenv("SHADOW_ADK_FINDINGS_ARTIFACT", raising=False)
    result = adk.run_audit(run_z3=False)
    assert result["findings"] == []
    assert result["findings_status"] == "artifact_not_configured"
    assert "composite_finding" not in result
    assert result["status"] != "audit_completed"


def test_audit_reads_only_explicit_verified_artifact_rows(tmp_path, monkeypatch):
    adk = _adk_module()
    artifact = tmp_path / "pipeline_findings.json"
    artifact.write_text(json.dumps({"findings": [
        {"id": "HINT", "verification_status": "unverified", "evidence_path": "hint.json"},
        {"id": "NO_PROOF", "verification_status": "verified"},
        {"id": "REAL", "verification_status": "verified", "evidence_path": "run/proof.json"},
    ]}), encoding="utf-8")
    monkeypatch.setenv("SHADOW_ADK_FINDINGS_ARTIFACT", str(artifact))
    result = adk.run_audit(run_z3=False)
    assert [row["id"] for row in result["findings"]] == ["REAL"]
    assert result["status"] == "evidence_loaded_not_reverified"
    artifact.write_text("{broken", encoding="utf-8")
    assert adk.run_audit(run_z3=False)["findings"] == []
