"""PKG-155 review hardening for receipts and generation-bound live inputs.

All fixtures are synthetic and confined to tmp_path.  No productive service,
project database, network endpoint, or evidence artifact is touched.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from research.quality_atlas import release_learning  # noqa: E402
from scripts.ops import shadow_multi_graph_feedback_daemon as daemon  # noqa: E402


def _valid_receipt() -> dict[str, Any]:
    return {
        "schema_version": daemon.PTB_VERIFIER_REPORT_SCHEMA,
        "readonly": True,
        "db_rows_updated": 0,
        "synthetic_fixture": True,
        "receipts": [],
        "processed_job_ids": ["job-skry"],
        "summary": {
            "total_simulated": 0,
            "skipped_preflight_count": 0,
            "execution_success_count": 0,
            "distinct_patched_state_count": 0,
            "e2_eligible_count": 0,
            "e3_eligible_count": 0,
        },
    }


@pytest.mark.parametrize("invalid_field", ["summary.total_simulated", "db_rows_updated"])
def test_ptb_receipt_conversion_value_error_is_invalid_report(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    invalid_field: str,
) -> None:
    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir()
    verifier = tmp_path / "verifier_fixture.py"
    verifier.write_text("# synthetic fixture; subprocess.run is replaced\n", encoding="utf-8")
    payload = _valid_receipt()
    if invalid_field == "summary.total_simulated":
        payload["summary"]["total_simulated"] = "not-an-integer"
    else:
        payload["db_rows_updated"] = "not-an-integer"

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        report_path = Path(command[command.index("--json-out") + 1])
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(payload), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(daemon.subprocess, "run", fake_run)
    result = daemon._run_ptb_verifier_feedback(
        ipc_dir,
        {
            "ptb_candidate_job_ids": ["job-skry"],
            "ptb_trigger_tools": ["Skry"],
            "trigger_generation": 2,
            "cursor_rowid": 1,
        },
        verifier_script=verifier,
    )

    assert result["exit_code"] == 0
    assert result["execution_status"] == "Completed"
    assert result["status"] == "INVALID_REPORT"
    assert result["ok"] is False
    assert "ValueError" in result["error"]
    assert result["activity_evidence_promotion"] is False
    assert result["atlas_promotion"] is False
    assert result["full_loop_accepted"] is False


@pytest.mark.parametrize(
    "processed_job_ids,expected_status",
    [(["job-a", "job-b"], "COMPLETED"), (["job-a"], "INVALID_REPORT")],
)
def test_ptb_verifier_forwards_job_ids_and_requires_complete_processing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    processed_job_ids: list[str],
    expected_status: str,
) -> None:
    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir()
    verifier = tmp_path / "verifier_fixture.py"
    verifier.write_text("# synthetic fixture; subprocess.run is replaced\n", encoding="utf-8")
    payload = _valid_receipt()
    payload["processed_job_ids"] = processed_job_ids
    observed: dict[str, Any] = {}

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        observed["command"] = command
        report_path = Path(command[command.index("--json-out") + 1])
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(payload), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(daemon.subprocess, "run", fake_run)
    result = daemon._run_ptb_verifier_feedback(
        ipc_dir,
        {
            "ptb_candidate_job_ids": ["job-a", "job-b"],
            "ptb_trigger_tools": ["Skry"],
            "trigger_generation": 3,
            "cursor_rowid": 2,
        },
        verifier_script=verifier,
    )

    command = observed["command"]
    job_flag = command.index("--job-ids")
    assert command[job_flag + 1:] == ["job-a,job-b"]
    assert result["status"] == expected_status
    assert result["processed_job_ids"] == processed_job_ids
    assert result["confirmed_job_ids"] == processed_job_ids
    if expected_status == "COMPLETED":
        assert result["ok"] is True
        assert result["processing_confirmed"] is True
        assert result["retry_required"] is False
    else:
        assert result["ok"] is False
        assert result["missing_job_ids"] == ["job-b"]
        assert result["retry_required"] is True
        assert "job-b" in result["error"]


def test_ptb_retry_backoff_is_separate_bounded_and_confirmation_gated() -> None:
    pending: dict[str, dict[str, Any]] = {}
    observation = {
        "cursor_rowid": 9,
        "trigger_generation": 4,
        "new_entries": [
            {"job_id": "job-a", "primary_tool": "Skry", "ptb_trigger": True},
            {"job_id": "job-b", "primary_tool": "Movy", "ptb_trigger": True},
        ],
        "ptb_candidate_job_ids": ["job-a", "job-b"],
    }
    trigger = daemon._prepare_ptb_verifier_trigger(observation, pending, now_monotonic=10.0)
    assert trigger["ptb_candidate_job_ids"] == ["job-a", "job-b"]
    assert trigger["cursor_rowid"] == 9
    assert "cursor_rowid" not in pending

    partial = {
        "status": "INVALID_REPORT",
        "confirmed_job_ids": ["job-a"],
        "retry_safe": True,
    }
    tracking = daemon._record_ptb_verifier_outcome(
        pending, trigger, partial, now_monotonic=10.0,
        base_backoff_secs=1.0, max_backoff_secs=4.0,
    )
    assert tracking["confirmed_job_ids"] == ["job-a"]
    assert list(pending) == ["job-b"]
    assert pending["job-b"]["attempt_count"] == 1
    assert pending["job-b"]["next_retry_monotonic"] == 11.0
    assert daemon._prepare_ptb_verifier_trigger(
        {"ptb_candidate_job_ids": []}, pending, now_monotonic=10.5
    )["ptb_candidate_job_ids"] == []

    retry = daemon._prepare_ptb_verifier_trigger(
        {"ptb_candidate_job_ids": []}, pending, now_monotonic=11.0
    )
    assert retry["ptb_candidate_job_ids"] == ["job-b"]
    assert retry["retry_job_ids"] == ["job-b"]
    for now, expected_delay in ((11.0, 2.0), (13.0, 4.0), (17.0, 4.0)):
        failed = {"status": "ERROR", "confirmed_job_ids": [], "retry_safe": True}
        daemon._record_ptb_verifier_outcome(
            pending, retry, failed, now_monotonic=now,
            base_backoff_secs=1.0, max_backoff_secs=4.0,
        )
        assert pending["job-b"]["next_retry_monotonic"] == now + expected_delay
        retry = daemon._prepare_ptb_verifier_trigger(
            {"ptb_candidate_job_ids": []}, pending,
            now_monotonic=now + expected_delay,
        )

    completed = {
        "status": "COMPLETED",
        "confirmed_job_ids": ["job-b"],
        "retry_safe": True,
    }
    daemon._record_ptb_verifier_outcome(pending, retry, completed, now_monotonic=21.0)
    assert pending == {}


def test_ptb_timeout_with_complete_report_does_not_repeat_confirmed_effects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir()
    verifier = tmp_path / "verifier_fixture.py"
    verifier.write_text("# synthetic fixture; subprocess.run is replaced\n", encoding="utf-8")
    payload = _valid_receipt()

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        report_path = Path(command[command.index("--json-out") + 1])
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(payload), encoding="utf-8")
        raise subprocess.TimeoutExpired(command, float(kwargs["timeout"]))

    monkeypatch.setattr(daemon.subprocess, "run", fake_run)
    result = daemon._run_ptb_verifier_feedback(
        ipc_dir,
        {"ptb_candidate_job_ids": ["job-skry"], "trigger_generation": 5},
        verifier_script=verifier,
    )
    assert result["status"] == "TIMEOUT"
    assert result["exit_code"] == 124
    assert result["ok"] is False
    assert result["processing_confirmed"] is True
    assert result["confirmed_job_ids"] == ["job-skry"]
    assert result["retry_required"] is False
    assert result["retry_safe"] is True

    pending = {
        "job-skry": {
            "job_id": "job-skry",
            "attempt_count": 0,
            "next_retry_monotonic": 0.0,
            "retry_blocked": False,
        }
    }
    tracking = daemon._record_ptb_verifier_outcome(
        pending,
        {"ptb_candidate_job_ids": ["job-skry"]},
        result,
        now_monotonic=1.0,
    )
    assert tracking["retry_job_ids"] == []
    assert tracking["blocked_job_ids"] == []
    assert pending == {}

    unknown_timeout = {
        "status": "TIMEOUT",
        "confirmed_job_ids": [],
        "retry_safe": False,
    }
    unresolved = {
        "job-unknown": {
            "job_id": "job-unknown",
            "attempt_count": 0,
            "next_retry_monotonic": 0.0,
            "retry_blocked": False,
        }
    }
    blocked = daemon._record_ptb_verifier_outcome(
        unresolved,
        {"ptb_candidate_job_ids": ["job-unknown"]},
        unknown_timeout,
        now_monotonic=2.0,
    )
    assert blocked["blocked_job_ids"] == ["job-unknown"]
    assert unresolved["job-unknown"]["retry_blocked"] is True
    assert daemon._prepare_ptb_verifier_trigger(
        {"ptb_candidate_job_ids": []}, unresolved, now_monotonic=3600.0
    )["ptb_candidate_job_ids"] == []


def _write_prior_envelope(path: Path, snapshot: str, checkpoint: int) -> bytes:
    payload = {
        "snapshot_sha256": snapshot,
        "checkpoint_seq": checkpoint,
        "priors": [{
            "doc_package_key": "navi-prime",
            "module_fn": "navi::flash::borrow",
            "stage_effort_x": float(checkpoint),
            "adjoint_y": 1.0,
            "bounded_e1_prior": 0.25,
            "spectral_radius_hat": 0.5,
            "kappa_cond": 1.0,
        }],
    }
    raw = json.dumps(payload, sort_keys=True).encode("utf-8")
    path.write_bytes(raw)
    return raw


def test_pkg148_single_memory_compat_selects_g2_not_retained_ipc_g1(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    memory_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    memory_dir.mkdir()
    ipc_dir.mkdir()
    g1 = "1" * 64
    g2 = "2" * 64
    ipc_g1 = ipc_dir / "leontief_atlas_priors.json"
    memory_g2 = memory_dir / "leontief_atlas_priors.json"
    stale_g1_bytes = _write_prior_envelope(ipc_g1, g1, 1)
    current_g2_bytes = _write_prior_envelope(memory_g2, g2, 2)
    (memory_dir / "dual_graph_state.json").write_text(
        json.dumps({"edges": []}), encoding="utf-8"
    )

    # Without an explicit recompute result, persistent memory is the canonical
    # single compatibility envelope and takes priority over retained IPC G1.
    selected, _ = daemon._resolve_pkg148_live_inputs(memory_dir, ipc_dir)
    assert selected == memory_g2

    observed: dict[str, Any] = {}

    def fake_planner(**kwargs: Any) -> dict[str, Any]:
        envelope = release_learning.load_real_leontief_atlas_priors(
            priors_path=kwargs["priors_path"]
        )
        observed["priors_path"] = Path(kwargs["priors_path"])
        observed["generation"] = {
            "snapshot_sha256": envelope["snapshot_sha256"],
            "checkpoint_seq": envelope["checkpoint_seq"],
        }
        return {
            "status": "SUCCESS",
            "inputs": {
                "generation": observed["generation"],
                "priors_count": len(envelope["priors"]),
            },
            "queue": {},
            "contagion": {},
            "bus": {"generation_id": envelope["snapshot_sha256"]},
            "receipts": {"count": 0, "reader_ids": [], "verified": True},
        }

    monkeypatch.setattr(release_learning, "plan_next_audit_assignments", fake_planner)
    result = daemon._run_pkg148_live_writer_step(
        memory_dir,
        ipc_dir,
        expected_generation={
            "status": "PRIORS_UPDATED",
            "snapshot_sha256": g2,
            "checkpoint_seq": 2,
        },
    )

    assert result["status"] == "SUCCESS"
    assert observed["priors_path"] == memory_g2
    assert observed["generation"] == {"snapshot_sha256": g2, "checkpoint_seq": 2}
    assert result["generation"] == observed["generation"]

    # A different expected generation cannot silently fall back to either G1
    # or G2.  Both existing envelopes remain byte-for-byte intact evidence.
    missing, _ = daemon._resolve_pkg148_live_inputs(
        memory_dir,
        ipc_dir,
        expected_generation={
            "status": "PRIORS_UPDATED",
            "snapshot_sha256": "3" * 64,
            "checkpoint_seq": 3,
        },
    )
    assert missing is None
    failed_recompute, _ = daemon._resolve_pkg148_live_inputs(
        memory_dir,
        ipc_dir,
        expected_generation={
            "status": "WARN",
            "snapshot_sha256": g2,
            "checkpoint_seq": 2,
        },
    )
    assert failed_recompute is None
    held, _ = daemon._resolve_pkg148_live_inputs(
        memory_dir,
        ipc_dir,
        expected_generation={
            "status": "JETSON_GENERATION_WINDOW_HELD",
            "jetson_generation_window": {
                "base_snapshot_sha256": g2,
                "base_checkpoint_seq": 2,
            },
        },
    )
    assert held == memory_g2
    assert ipc_g1.read_bytes() == stale_g1_bytes
    assert memory_g2.read_bytes() == current_g2_bytes
