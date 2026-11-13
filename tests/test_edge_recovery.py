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
