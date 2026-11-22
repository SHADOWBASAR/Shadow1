"""PKG-23 isolated framework wiring and calibration-bound runner checks."""
import json
from pathlib import Path
from unittest.mock import Mock

from src.sui_audit_workflow import framework_execution_matrix as matrix
from src.sui_audit_workflow import real_framework_runner as runner_module


def test_native_cli_help_not_version_for_movy_and_scanner(monkeypatch):
    runner = runner_module.RealFrameworkRunner()
    monkeypatch.setattr(runner_module.shutil, "which", lambda name: f"/fake/{name}" if name in ("movy", "move-scanner") else None)
    monkeypatch.setattr(runner_module.Path, "is_file", lambda self: False)
    inventory = runner.inspect_all_frameworks()
    assert inventory["movy"]["probe_args"] == ["--help"]
    assert inventory["move-scanner"]["probe_args"] == ["--help"]
    seen = []

    def fake_run(args, **kwargs):
        seen.append(args)
        return Mock(returncode=0, stdout="usage: native", stderr="")

    monkeypatch.setattr(runner_module.subprocess, "run", fake_run)
    health = runner.check_native_cli_health()
    assert health["movy"]["status"] == health["move-scanner"]["status"] == "Available"
    assert ["/fake/movy", "--help"] in seen
    assert ["/fake/move-scanner", "--help"] in seen


def test_oracle_ids_match_registry_and_missing_shared_objects_are_not_invented():
    live = json.loads((runner_module.PROJECT_ROOT / "data/knowledge/sui_mainnet_live_registry.json").read_text())
    oracles = runner_module.RealFrameworkRunner().get_protocol_and_oracle_registry()["oracles_4"]
    for name, entry in oracles.items():
        package = next(p for p in live["packages"] if p["protocol"] == name)
        objects = [o for o in live["shared_objects"] if o["protocol"] == name]
        assert entry["package_id"] == package["package_id"]
        assert entry["state_object"] == (objects[0]["object_id"] if objects else None)


def test_runner_marks_unhydrated_navi_target_unavailable(monkeypatch, tmp_path):
    monkeypatch.setenv("SHADOW_MOVE_TARGETS_DIR", str(tmp_path / "absent"))
    runner = runner_module.RealFrameworkRunner()
    monkeypatch.setattr(runner, "inspect_cloned_repositories", lambda: {})
    monkeypatch.setattr(runner, "inspect_all_frameworks", lambda: {})
    monkeypatch.setattr(runner, "query_kuzu_multihop_context", lambda **kwargs: {"status": "UNAVAILABLE"})
    monkeypatch.setattr(runner, "prioritize_373k_production_targets", lambda **kwargs: {})
    monkeypatch.setattr(runner, "verify_all_invariants", lambda: [])
    result = runner.run_full_diagnostic()
    assert result["target_status"] == "TARGET_UNAVAILABLE"
    assert all("navi_prime_mock" not in m["file_path"] for m in result["parsed_move_modules"])
    assert result["summary"]["is_mainnet_finding"] is False


def test_matrix_hydrates_deepbook_v3_shared_objects_and_grpc_endpoint(monkeypatch):
    monkeypatch.setenv("SHADOW_PARALLAX_GRPC_URL", "http://127.0.0.1:9005")
    profile = matrix.load_live_mainnet_registry_overrides()["DeepBook_v3"]
    assert profile.package_id.startswith("0x2c8d603b")
    assert any(value.startswith("0xaf16199") for value in profile.core_shared_objects.values())
    plan = matrix.build_nonlinear_verification_plan("DeepBook_v3")
    assert plan["nonlinear_stages"][2]["inputs"]["package_id"] == profile.package_id
    assert plan["nonlinear_stages"][3]["inputs"]["grpc_endpoint"].endswith(":9005")
    assert plan["nonlinear_stages"][2]["inputs"]["shared_objects"]


def test_matrix_real_bytecode_resolution_is_unavailable_without_artifact(tmp_path):
    path = matrix.resolve_protocol_mv_bytecode("DeepBook_v3", move_targets_root=tmp_path)
    assert not path.is_file()


def test_calibration_proofs_are_not_mainnet_claims():
    result = runner_module.ProofResult("id", "proto", "0x1", "mod", "fn", "inv", False, True, False, 1.0, "z3", 1)
    assert result.to_dict(include_provenance=True)["is_mainnet_finding"] is False
    assert "CALIBRATION" in result.provenance
