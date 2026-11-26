from dataclasses import replace
from dataclasses import asdict
import json
import subprocess
import sys
from pathlib import Path

import pytest

from edge_memory.recovery_loop import EdgeRecoveryLoop, RecoveryMission, RoleBinding


def mission(name="a", digest="v1"):
    return RecoveryMission(name, "cfg", "inv", digest, "movy", "policy1", "movy004", 339738000)


def binding(node="jetson", replacement=None):
    return RoleBinding("edge_supervisor", node, node, replacement)


def test_refutation_changes_selection_after_restart_and_upgrade_reopens(tmp_path):
    a, b = mission(), mission("b")
    with EdgeRecoveryLoop(tmp_path, binding()) as loop:
        assert loop.select([a, b])["selected_mission_id"] == "a"
        assert loop.record(a, {"execution_status": "SUCCESS", "property_status": "CONTRADICTED",
                               "run_id": "ref1", "evidence_uri": "fixture://ref1"})["recorded"]
    with EdgeRecoveryLoop(tmp_path, binding()) as loop:
        assert loop.select([a, b])["selected_mission_id"] == "b"
        loop.invalidate_upgrade("v1", "v2")
        upgraded = replace(a, package_digest="v2")
        assert loop.select([upgraded])["selected_mission_id"] == "a"
        assert loop.sophia.get_statistics()["total_episodes"] == 1


def test_unknown_and_timeout_do_not_suppress_future_work(tmp_path):
    with EdgeRecoveryLoop(tmp_path, binding()) as loop:
        for status in ["UNKNOWN", "TIMEOUT", "CRASH"]:
            assert not loop.record(mission(), {"execution_status": status,
                                   "property_status": "CONTRADICTED", "evidence_uri": "fixture://bad"})["recorded"]
        assert loop.select([mission()])["selected_mission_id"] == "a"


def test_replacement_requires_same_store_and_exclusive_writer(tmp_path):
    with EdgeRecoveryLoop(tmp_path, binding()):
        with pytest.raises(FileExistsError):
            EdgeRecoveryLoop(tmp_path, binding("cloudworker", "jetson"))
    with EdgeRecoveryLoop(tmp_path, binding("cloudworker", "jetson")) as loop:
        assert loop.select([mission()])["binding"]["replacement_for"] == "jetson"
    with pytest.raises(ValueError, match="authoritative"):
        EdgeRecoveryLoop(tmp_path, RoleBinding("edge_supervisor", "other", "jetson"))


def test_policy_tool_and_checkpoint_changes_do_not_reuse_refutation(tmp_path):
    original = mission()
    with EdgeRecoveryLoop(tmp_path, binding()) as loop:
        loop.record(original, {"execution_status": "Completed", "property_status": "CONTRADICTED",
                               "run_id": "ref", "evidence_uri": "fixture://ref"})
        for updated in [replace(original, policy_version="policy2"),
                        replace(original, tool_version="movy005"),
                        replace(original, checkpoint=341905794)]:
            assert loop.select([updated])["selected_mission_id"] == "a"


def test_jetson_recovery_cli_writes_persistent_selection(tmp_path):
    payload = tmp_path / "input.json"
    payload.write_text(json.dumps({"missions": [asdict(mission())]}), encoding="utf-8")
    script = Path(__file__).resolve().parents[1] / "edge_memory" / "jetson_shadow_daemon.py"
    result = subprocess.run([sys.executable, str(script), "recovery-cycle", "--base-dir", str(tmp_path),
                             "--input", str(payload), "--node-id", "cloudworker", "--writer-id", "cloudworker",
                             "--replacement-for", "jetson"], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    report = json.loads((tmp_path / "data/recovery/latest-selection.json").read_text(encoding="utf-8"))
    assert report["selected_mission_id"] == "a"
    assert report["execution_status"] == "not_executed"
    assert report["binding"]["replacement_for"] == "jetson"


def test_sophia_6tuple_dedicated_lock_and_zero_default_tokens(tmp_path):
    from edge_memory.sophia_episodic_memory import SophiaEpisodicMemory, SophiaMissionKey

    db_path = tmp_path / "asi_arch_memory.db"
    mem = SophiaEpisodicMemory(str(db_path))
    try:
        assert mem.lock_path.name == "sophia_sqlite.writer.lock"
        key_v1 = SophiaMissionKey(
            package_digest="0xpkg_v1",
            checkpoint_or_state_hash="cp_341905794",
            property_id="PROP_A1",
            object_type_binding_hash="0xobj_1",
            seed_corpus_digest="seed_1",
            tool_policy_version="v0.0.4-v13",
        )
        assert key_v1.canonical_string() == (
            "v13_6tuple|pkg=0xpkg_v1|cp=cp_341905794|prop=PROP_A1|obj=0xobj_1|seed=seed_1|policy=v0.0.4-v13"
        )
        ep = mem.record_episode_for_mission_key(
            key_v1,
            target_descriptor="cetus::clmm_math::checked_shlw",
            verdict="dead_end_refuted",
            confidence=0.9,
            notes="refuted on v1",
        )
        assert ep.tokens_saved_estimate == 0
        skip_v1, hit_v1, _ = mem.should_skip_mission_key(key_v1)
        assert skip_v1 is True and hit_v1 is not None

        key_v2 = replace(key_v1, package_digest="0xpkg_v2")
        skip_v2, hit_v2, _ = mem.should_skip_mission_key(key_v2)
        assert skip_v2 is False and hit_v2 is None
    finally:
        mem.close()


def test_cognee_ecl_zero_penalty_on_verified_and_idempotent_redelivery(tmp_path):
    from edge_memory.cognee_ecl_feedback import CogneeEclFeedbackEngine

    fb_path = tmp_path / "cognee_feedback.json"
    eng = CogneeEclFeedbackEngine(storage_path=str(fb_path))

    # 1. VERIFIED / non-contradicted run MUST receive 0.0 penalty (never -0.15!)
    v_res = eng.process_result(
        {
            "run_id": "RUN-VERIFIED-1",
            "tool_name": "sui_prover",
            "execution_status": "SUCCESS",
            "property_status": "VERIFIED",
        },
        strategy_arm="clean_arm",
    )
    assert v_res["updated_cumulative_penalty"] == 0.0
    assert eng.get_penalty_for_arm("clean_arm") == 0.0

    # 2. CONTRADICTED run receives bounded [-0.40, -0.15] penalty, and duplicate run_id/job_id is idempotent
    c1 = eng.process_result(
        {
            "run_id": "RUN-CONTR-1",
            "job_id": "JOB-CONTR-1",
            "tool_name": "movy_fuzz",
            "execution_status": "SUCCESS",
            "property_status": "CONTRADICTED",
            "error_message": "Oracle staleness contradiction",
        },
        strategy_arm="oracle_arm",
    )
    assert -0.40 <= c1["updated_cumulative_penalty"] <= -0.15
    assert c1["consecutive_contradictions"] == 1
    assert c1["duplicate_ignored"] is False

    c2 = eng.process_result(
        {
            "run_id": "RUN-CONTR-1",
            "job_id": "JOB-CONTR-1",
            "tool_name": "movy_fuzz",
            "execution_status": "SUCCESS",
            "property_status": "CONTRADICTED",
            "error_message": "Oracle staleness contradiction",
        },
        strategy_arm="oracle_arm",
    )
    assert c2["duplicate_ignored"] is True
    assert c2["updated_cumulative_penalty"] == c1["updated_cumulative_penalty"]
    assert c2["consecutive_contradictions"] == 1

    # Reload from disk and verify idempotency persists
    eng_reloaded = CogneeEclFeedbackEngine(storage_path=str(fb_path))
    c3 = eng_reloaded.process_result(
        {
            "run_id": "RUN-CONTR-1",
            "job_id": "JOB-CONTR-1",
            "tool_name": "movy_fuzz",
            "execution_status": "SUCCESS",
            "property_status": "CONTRADICTED",
        },
        strategy_arm="oracle_arm",
    )
    assert c3["duplicate_ignored"] is True
    assert eng_reloaded.get_penalty_for_arm("oracle_arm") == c1["updated_cumulative_penalty"]


def test_puma_actually_parses_and_evaluates_metta_rules(tmp_path):
    from edge_memory.puma_symbolic_engine import PumaSymbolicEngine, StructDef

    # Default move_rules.metta parses all 6 canonical rules
    default_eng = PumaSymbolicEngine()
    assert "is-hot-potato" in default_eng.parsed_metta_rules
    assert "validate-transfer-safety" in default_eng.parsed_metta_rules
    assert "validate-context-hygiene" in default_eng.parsed_metta_rules

    key_only = StructDef(name="AdminCap", abilities={"key"})
    res_default = default_eng.check_ability_invariance(key_only, "sui::transfer::public_transfer")
    assert res_default.passed is False
    assert "[MeTTa:validate-transfer-safety]" in res_default.details

    # Custom .metta rule modifies evaluation dynamically (proving rules are actually executed, not ignored!)
    custom_metta = tmp_path / "custom.metta"
    custom_metta.write_text(
        '(= (validate-transfer-safety $struct $transfer-method)\n'
        '   (Verdict VIOLATION "Custom MeTTa policy blocks all transfers"))\n',
        encoding="utf-8",
    )
    custom_eng = PumaSymbolicEngine(metta_file_path=str(custom_metta))
    res_custom = custom_eng.check_ability_invariance(
        StructDef(name="Coin", abilities={"key", "store"}),
        "module::internal_transfer",
    )
    assert res_custom.passed is False
    assert "Custom MeTTa policy blocks all transfers" in res_custom.details
