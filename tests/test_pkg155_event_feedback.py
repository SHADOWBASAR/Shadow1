"""PKG-155 event-driven WAL feedback and hot-path write contracts.

All database, Arrow and verifier-process fixtures are isolated below tmp_path.
No productive service is started, no network endpoint is contacted, and the
synthetic verifier receipts contain zero evidence/eligibility counts.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.ipc as pa_ipc
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from edge_memory import sync_unified_multi_graph as sync_graph  # noqa: E402
from research.quality_atlas import release_learning  # noqa: E402
from scripts.ops import shadow_multi_graph_feedback_daemon as daemon  # noqa: E402


def _create_wal_queue(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path))
    try:
        assert str(con.execute("PRAGMA journal_mode=WAL").fetchone()[0]).lower() == "wal"
        con.execute(
            """CREATE TABLE ipc_validation_queue (
                queue_id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT UNIQUE NOT NULL,
                primary_tool TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                evidence_tier TEXT NOT NULL DEFAULT 'E1'
            ) STRICT"""
        )
        con.commit()
    finally:
        con.close()


def _insert_queue_row(db_path: Path, job_id: str, primary_tool: str) -> None:
    con = sqlite3.connect(str(db_path), timeout=2.0)
    try:
        con.execute(
            "INSERT INTO ipc_validation_queue (job_id, primary_tool, status, evidence_tier) "
            "VALUES (?, ?, 'PENDING', 'E1')",
            (job_id, primary_tool),
        )
        con.commit()
    finally:
        con.close()


def _queue_rows(db_path: Path) -> list[tuple[str, str, str]]:
    con = sqlite3.connect(str(db_path))
    try:
        return list(con.execute(
            "SELECT job_id, status, evidence_tier FROM ipc_validation_queue ORDER BY queue_id"
        ).fetchall())
    finally:
        con.close()


def _baseline_and_trigger(db_path: Path, job_id: str, tool: str) -> dict[str, Any]:
    state: dict[str, Any] = {}
    baseline = daemon._wait_for_validation_queue_change(
        db_path, state, timeout_secs=0.0, poll_interval_secs=0.05
    )
    assert baseline["reason"] == "baseline"
    _insert_queue_row(db_path, job_id, tool)
    trigger = daemon._wait_for_validation_queue_change(
        db_path, state, timeout_secs=1.0, poll_interval_secs=0.05
    )
    assert trigger["reason"] == "new_validation_queue_entries"
    assert trigger["new_job_ids"] == [job_id]
    return trigger


def _write_verifier_fixture(path: Path) -> None:
    path.write_text(
        """from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import sys
import time

parser = argparse.ArgumentParser()
parser.add_argument("--db-path", required=True)
parser.add_argument("--ipc-dir", required=True)
parser.add_argument("--json-out", required=True)
parser.add_argument(
    "--job-ids",
    required=True,
    type=lambda raw: tuple(part.strip() for part in raw.split(",") if part.strip()),
)
args = parser.parse_args()
if os.environ.get("PKG155_FAKE_SLEEP") and os.environ.get("PKG155_FAKE_SLEEP_AFTER_REPORT") != "1":
    time.sleep(float(os.environ["PKG155_FAKE_SLEEP"]))
out = Path(args.json_out)
out.parent.mkdir(parents=True, exist_ok=True)
if os.environ.get("PKG155_FAKE_INVALID") == "1":
    out.write_text("{}", encoding="utf-8")
else:
    preflight_skipped = os.environ.get("PKG155_FAKE_PREFLIGHT_SKIP") == "1"
    zero_summary = {
        "total_simulated": 0,
        "skipped_preflight_count": len(args.job_ids) if preflight_skipped else 0,
        "execution_success_count": 0,
        "distinct_patched_state_count": 0,
        "e2_eligible_count": 0,
        "e3_eligible_count": 0,
    }
    payload = {
        "schema_version": "pkg64.parallax_e2_abi_verification.v3",
        "readonly": True,
        "db_rows_updated": 0,
        "synthetic_fixture": True,
        "receipts": [],
        "skipped_preflight": [
            {
                "job_id": job_id,
                "processed_job_ids": [job_id],
                "skip_reason": "SYNTHETIC_PREFLIGHT_SKIP",
            }
            for job_id in args.job_ids
        ] if preflight_skipped else [],
        "summary": zero_summary,
        "processed_job_ids": list(args.job_ids),
        "observed_args": vars(args),
    }
    out.write_text(json.dumps(payload), encoding="utf-8")
if os.environ.get("PKG155_FAKE_SLEEP_AFTER_REPORT") == "1":
    time.sleep(float(os.environ.get("PKG155_FAKE_SLEEP", "0")))
print(json.dumps({"synthetic_fixture": True, "e2_eligible_count": 0, "e3_eligible_count": 0}))
sys.exit(int(os.environ.get("PKG155_FAKE_EXIT", "0")))
""",
        encoding="utf-8",
    )


def test_wal_enqueue_trigger_covers_all_orthogonal_producers(tmp_path: Path) -> None:
    db_path = tmp_path / "ipc" / daemon.PKG148_BUS_SQLITE_FILENAME
    _create_wal_queue(db_path)
    state: dict[str, Any] = {}
    baseline = daemon._wait_for_validation_queue_change(
        db_path, state, timeout_secs=0.0, poll_interval_secs=0.05
    )
    assert baseline["reason"] == "baseline"
    assert baseline["enqueue_count"] == 0

    producers = (
        ("Skry", "Skry"),
        ("MoveScanner", "MoveScanner"),
        ("Revela", "Revela"),
        ("Triple-SMT", "Triple-SMT"),
        ("sui-prover", "sui-prover"),
        ("Movy", "Movy"),
    )
    for index, (raw_tool, canonical_tool) in enumerate(producers, start=1):
        job_id = f"job-{index}"
        _insert_queue_row(db_path, job_id, raw_tool)
        event = daemon._wait_for_validation_queue_change(
            db_path, state, timeout_secs=1.0, poll_interval_secs=0.05
        )
        assert event["reason"] == "new_validation_queue_entries"
        assert event["enqueue_count"] == 1
        assert event["ptb_enqueue_count"] == 1
        assert event["ptb_candidate_job_ids"] == [job_id]
        assert event["ptb_trigger_tools"] == [canonical_tool]
        assert event["new_entries"] == [{
            "job_id": job_id,
            "primary_tool": raw_tool,
            "ptb_trigger": True,
        }]
        assert event["trigger_generation"] == index
        assert event["journal_mode"] == "wal"
        assert event["read_only"] is True
        assert event["queue_mutations"] == 0

    _insert_queue_row(db_path, "job-knowdit", "Knowdit")
    unrelated = daemon._wait_for_validation_queue_change(
        db_path, state, timeout_secs=1.0, poll_interval_secs=0.05
    )
    assert unrelated["enqueue_count"] == 1
    assert unrelated["ptb_enqueue_count"] == 0
    assert unrelated["ptb_candidate_job_ids"] == []
    assert unrelated["new_entries"][0]["ptb_trigger"] is False
    assert _queue_rows(db_path) == [
        *( (f"job-{i}", "PENDING", "E1") for i in range(1, 7) ),
        ("job-knowdit", "PENDING", "E1"),
    ]


def test_ptb_verifier_dispatch_preserves_real_exit_codes_and_no_mock_promotion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ipc_dir = tmp_path / "ipc"
    db_path = ipc_dir / daemon.PKG148_BUS_SQLITE_FILENAME
    _create_wal_queue(db_path)
    trigger = _baseline_and_trigger(db_path, "job-skry", "Skry")
    verifier = tmp_path / "verifier_fixture.py"
    _write_verifier_fixture(verifier)

    monkeypatch.setenv("PKG155_FAKE_EXIT", "0")
    completed = daemon._run_ptb_verifier_feedback(
        ipc_dir, trigger, timeout_secs=10.0, verifier_script=verifier
    )
    assert completed["status"] == "COMPLETED"
    assert completed["execution_status"] == "Completed"
    assert completed["exit_code"] == 0
    assert completed["ok"] is True
    assert completed["processed_job_ids"] == ["job-skry"]
    assert completed["confirmed_job_ids"] == ["job-skry"]
    assert completed["missing_job_ids"] == []
    assert completed["processing_confirmed"] is True
    assert completed["retry_required"] is False
    assert completed["receipt_summary"]["e2_eligible_count"] == 0
    assert completed["receipt_summary"]["e3_eligible_count"] == 0
    assert completed["activity_evidence_promotion"] is False
    assert completed["atlas_promotion"] is False
    assert completed["full_loop_accepted"] is False
    assert completed["synthetic_fixture"] is True
    receipt = json.loads(Path(completed["report_path"]).read_text(encoding="utf-8"))
    assert receipt["observed_args"]["db_path"] == str(db_path)
    assert receipt["observed_args"]["ipc_dir"] == str(ipc_dir)
    assert receipt["observed_args"]["job_ids"] == ["job-skry"]
    assert _queue_rows(db_path) == [("job-skry", "PENDING", "E1")]

    monkeypatch.setenv("PKG155_FAKE_EXIT", "23")
    failed = daemon._run_ptb_verifier_feedback(
        ipc_dir, trigger, timeout_secs=10.0, verifier_script=verifier
    )
    assert failed["status"] == "ERROR"
    assert failed["execution_status"] == "Failed"
    assert failed["exit_code"] == 23
    assert failed["ok"] is False
    assert failed["activity_evidence_promotion"] is False
    assert _queue_rows(db_path) == [("job-skry", "PENDING", "E1")]

    for child_exit, expected_status, execution_status in (
        (124, "TIMEOUT", "Timeout"),
        (127, "TOOL_UNAVAILABLE", "Unsupported"),
    ):
        monkeypatch.setenv("PKG155_FAKE_EXIT", str(child_exit))
        classified = daemon._run_ptb_verifier_feedback(
            ipc_dir, trigger, timeout_secs=10.0, verifier_script=verifier
        )
        assert classified["status"] == expected_status
        assert classified["execution_status"] == execution_status
        assert classified["exit_code"] == child_exit
        assert classified["ok"] is False

    monkeypatch.setenv("PKG155_FAKE_EXIT", "0")
    monkeypatch.setenv("PKG155_FAKE_INVALID", "1")
    invalid = daemon._run_ptb_verifier_feedback(
        ipc_dir, trigger, timeout_secs=10.0, verifier_script=verifier
    )
    assert invalid["status"] == "INVALID_REPORT"
    assert invalid["exit_code"] == 0
    assert invalid["ok"] is False

    monkeypatch.delenv("PKG155_FAKE_INVALID")
    monkeypatch.setenv("PKG155_FAKE_SLEEP", "2")
    timed_out = daemon._run_ptb_verifier_feedback(
        ipc_dir, trigger, timeout_secs=0.05, verifier_script=verifier
    )
    assert timed_out["status"] == "TIMEOUT"
    assert timed_out["execution_status"] == "Timeout"
    assert timed_out["exit_code"] == 124
    assert timed_out["ok"] is False
    assert timed_out["retry_required"] is True
    assert timed_out["retry_safe"] is False
    assert _queue_rows(db_path) == [("job-skry", "PENDING", "E1")]


def test_ptb_verifier_preflight_skip_confirms_processing_without_e2_promotion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ipc_dir = tmp_path / "ipc"
    db_path = ipc_dir / daemon.PKG148_BUS_SQLITE_FILENAME
    _create_wal_queue(db_path)
    trigger = _baseline_and_trigger(db_path, "job-skipped", "Skry")
    verifier = tmp_path / "verifier_fixture.py"
    _write_verifier_fixture(verifier)
    monkeypatch.setenv("PKG155_FAKE_EXIT", "0")
    monkeypatch.setenv("PKG155_FAKE_PREFLIGHT_SKIP", "1")

    completed = daemon._run_ptb_verifier_feedback(
        ipc_dir, trigger, timeout_secs=10.0, verifier_script=verifier
    )

    assert completed["status"] == "COMPLETED"
    assert completed["processed_job_ids"] == ["job-skipped"]
    assert completed["confirmed_job_ids"] == ["job-skipped"]
    assert completed["missing_job_ids"] == []
    assert completed["retry_required"] is False
    assert completed["receipt_summary"]["total_simulated"] == 0
    assert completed["receipt_summary"]["skipped_preflight_count"] == 1
    assert completed["receipt_summary"]["execution_success_count"] == 0
    assert completed["receipt_summary"]["e2_eligible_count"] == 0
    assert completed["receipt_summary"]["e3_eligible_count"] == 0
    assert completed["activity_evidence_promotion"] is False
    assert completed["atlas_promotion"] is False
    assert completed["full_loop_accepted"] is False
    assert _queue_rows(db_path) == [("job-skipped", "PENDING", "E1")]


def test_main_dispatches_ptb_before_feedback_and_propagates_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ipc_dir = tmp_path / "ipc"
    memory_dir = tmp_path / "memory"
    memory_dir.mkdir()
    db_path = ipc_dir / daemon.PKG148_BUS_SQLITE_FILENAME
    _create_wal_queue(db_path)
    trigger = _baseline_and_trigger(db_path, "job-movy", "Movy")
    verifier = tmp_path / "verifier_fixture.py"
    _write_verifier_fixture(verifier)
    assert daemon.PTB_VERIFIER_SCRIPT == (
        REPO_ROOT / "scripts" / "ops" / "verify_e2_ptb_on_parallax_9005.py"
    )
    monkeypatch.setattr(daemon, "PTB_VERIFIER_SCRIPT", verifier)
    monkeypatch.setattr(
        daemon,
        "_wait_for_validation_queue_change",
        lambda *args, **kwargs: dict(trigger),
    )
    cycles: list[dict[str, Any]] = []

    def fake_cycle(*args: Any, **kwargs: Any) -> dict[str, Any]:
        cycles.append(kwargs)
        return {
            "status": "OK",
            "ts_utc": "synthetic-cycle",
            "leontief_ucb1_writer": {"status": "SKIPPED", "receipts": {"verified": False}},
        }

    monkeypatch.setattr(daemon, "run_feedback_cycle", fake_cycle)
    argv = [
        "--memory-dir", str(memory_dir),
        "--ipc-dir", str(ipc_dir),
        "--ptb-verifier-timeout-secs", "10",
        "--once",
    ]
    monkeypatch.setenv("PKG155_FAKE_EXIT", "23")
    assert daemon.main(argv) == 1
    assert len(cycles) == 1
    failed = cycles[0]["ptb_verifier_feedback"]
    assert failed["exit_code"] == 23
    assert failed["ok"] is False
    assert cycles[0]["validation_queue_trigger"]["ptb_candidate_job_ids"] == ["job-movy"]

    monkeypatch.setenv("PKG155_FAKE_EXIT", "0")
    assert daemon.main(argv) == 0
    assert len(cycles) == 2
    completed = cycles[1]["ptb_verifier_feedback"]
    assert completed["exit_code"] == 0
    assert completed["ok"] is True
    assert completed["receipt_summary"]["e2_eligible_count"] == 0
    assert completed["receipt_summary"]["e3_eligible_count"] == 0
    assert _queue_rows(db_path) == [("job-movy", "PENDING", "E1")]


def test_hot_path_writes_single_json_compat_and_binary_ipc_mirrors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    memory_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    memory_dir.mkdir()
    ipc_dir.mkdir()
    stale_ipc_g1 = b'{"generation":"G1","evidence":"retained"}\n'
    ipc_json = ipc_dir / "leontief_atlas_priors.json"
    ipc_json.write_bytes(stale_ipc_g1)
    monkeypatch.setenv("SHADOW_MEMORY_DIR", str(memory_dir))
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(ipc_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc_dir))
    monkeypatch.setenv("SHADOW_MAINNET_CHECKPOINT", "341905794")
    result = sync_graph.recompute_leontief_priors_from_graph(
        memory_dir,
        [],
        [],
        ipc_dir=ipc_dir,
        max_function_rows=0,
        duckpgq_readonly=True,
        mirror_json_compat_to_ipc=False,
    )
    assert result["status"] == "PRIORS_UPDATED"
    assert result["json_compat_write_count"] == 1
    assert result["ipc_json_compat_written"] is False
    memory_json = memory_dir / "leontief_atlas_priors.json"
    assert memory_json.is_file()
    assert ipc_json.read_bytes() == stale_ipc_g1
    assert Path(result["json_compat_path"]) == memory_json
    assert result["generation_id"]

    tables = []
    for directory in (memory_dir, ipc_dir):
        arrow_path = directory / "leontief_atlas_priors.arrow"
        sbf_path = directory / "leontief_atlas_priors.sbf"
        assert arrow_path.is_file()
        assert sbf_path.is_file()
        with pa.memory_map(str(arrow_path), "r") as source:
            table = pa_ipc.open_file(source).read_all()
        assert table.num_rows == result["priors_count"] > 0
        metadata = {
            key.decode("utf-8"): value.decode("utf-8")
            for key, value in (table.schema.metadata or {}).items()
        }
        assert metadata["snapshot_sha256"] == result["snapshot_sha256"]
        assert metadata["schema_version"] == "pkg79_adaptive_30class_leontief_v5"
        assert json.loads(metadata["skry_env"]) == {"SKRY_NO_LLM": "1"}
        tables.append(table)
    assert tables[0].equals(tables[1])

    envelope = release_learning.load_real_leontief_atlas_priors(priors_path=memory_json)
    assert envelope["snapshot_sha256"] == result["snapshot_sha256"]
    assert len(envelope["priors"]) == result["priors_count"]
    priors_path, _ = daemon._resolve_pkg148_live_inputs(
        memory_dir, ipc_dir, expected_generation=result
    )
    assert priors_path == memory_json

    projection = sync_graph.project_adaptive_decoupled_verifier_parameters(
        protocol_key="NAVI_Prime", ipc_dir=ipc_dir, memory_dir=memory_dir
    )
    assert projection["hot_path_coupled"] is False
    assert projection["evidence_tier"] == "E1_SEARCH_PRIOR_ONLY"
    assert projection["verifier_projection_metadata"]["sui_prover_same_fs_tmpdir"] is True
