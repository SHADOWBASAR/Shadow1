"""Isolated regression tests for the generation-bound Jetson event trigger.

All SQLite/Arrow writes are tmp_path fixtures.  No VM, Jetson, production DB,
service, timer, credential or native base writer is touched.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3

import pyarrow as pa
import pyarrow.ipc as pa_ipc
import pytest

from research.quality_atlas.release_learning import compute_leontief_generation_id
from scripts.ops import jetson_leontief_event_trigger as trigger


CHECKPOINT = 341_905_794
SNAPSHOT = hashlib.sha256(b"live-jetson-event-trigger-fixture").hexdigest()
OTHER_SNAPSHOT = hashlib.sha256(b"live-jetson-event-trigger-other-generation").hexdigest()
SOURCE = hashlib.sha256(b"real-framework-output").hexdigest()


def _canonical(path: Path, snapshot: str = SNAPSHOT) -> dict[str, object]:
    path.parent.mkdir(parents=True, exist_ok=True)
    generation = compute_leontief_generation_id(snapshot, CHECKPOINT)
    table = pa.table(
        {
            "target_key": ["navi-prime::pool::swap"],
            "snapshot_sha256": [snapshot],
            "checkpoint_seq": [CHECKPOINT],
            "generation_id": [generation],
        },
        metadata={
            b"snapshot_sha256": snapshot.encode(),
            b"checkpoint_seq": str(CHECKPOINT).encode(),
            b"generation_id": generation.encode(),
        },
    )
    with pa_ipc.new_file(str(path), table.schema) as writer:
        writer.write_table(table)
    return {
        "generation_id": generation,
        "snapshot_sha256": snapshot,
        "checkpoint_seq": CHECKPOINT,
        "canonical_export_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def _bus(path: Path, *, graph: bool = True) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute(
        """CREATE TABLE ipc_framework_observations (
        run_id TEXT PRIMARY KEY, framework_id TEXT NOT NULL, target_slug TEXT NOT NULL,
        module_fn TEXT NOT NULL, defect_class TEXT NOT NULL, reward_class TEXT NOT NULL,
        observed_delta REAL NOT NULL, source_sha256 TEXT NOT NULL,
        observed_at_ms INTEGER NOT NULL) STRICT"""
    )
    if graph:
        con.execute(
            """CREATE TABLE ipc_observation_events (
            event_id TEXT PRIMARY KEY, run_id TEXT, parent_event_id TEXT,
            event_kind TEXT NOT NULL, created_at_ms INTEGER NOT NULL,
            source_sha256 TEXT) STRICT"""
        )
    con.commit()
    return con


def _observation(con: sqlite3.Connection, run_id: str = "run-event-1", *, at: int = 1_800_000_000_000) -> None:
    con.execute(
        "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
        (run_id, "Movy_Concolic", "navi-prime", "pool::swap", "oracle_lag",
         "CLASS2_COVERAGE", 0.5, SOURCE, at),
    )
    con.commit()


def _graph_event(con: sqlite3.Connection, event_id: str = "graph-event-1", *, at: int = 1_800_000_000_001) -> None:
    con.execute(
        "INSERT INTO ipc_observation_events VALUES (?,?,?,?,?,?)",
        (event_id, "run-event-1", None, "GRAPH_COMMIT", at, SOURCE),
    )
    con.commit()


def _layout(tmp_path: Path) -> dict[str, Path]:
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    canonical = tmp_path / "canonical.arrow"
    _canonical(canonical)
    return {"ipc": ipc, "memory": memory, "canonical": canonical,
            "jobs": tmp_path / "jobs", "state": tmp_path / "state.json"}


def _run(paths: dict[str, Path], **kwargs):
    return trigger.run_once(
        ipc_dir=paths["ipc"], memory_dir=paths["memory"],
        canonical_export=paths["canonical"], job_dir=paths["jobs"],
        state_path=paths["state"], **kwargs,
    )


def _job_files(paths: dict[str, Path]) -> list[Path]:
    return sorted(paths["jobs"].glob("JETSON-*.json"))


def test_wal_observation_measured_and_generation_create_hash_bound_jobs(tmp_path: Path) -> None:
    paths = _layout(tmp_path)
    con = _bus(paths["ipc"] / trigger.BUS_FILENAME)
    _observation(con)
    (paths["ipc"] / trigger.MEASURED_INPUT_FILENAME).write_text(
        json.dumps({"schema_version": "pkg165-unified-math-measured-inputs-v1", "a_matrix": [[0.0]]}),
        encoding="utf-8",
    )
    try:
        first = _run(paths)
        assert first["status"] == "OK" and first["exit_code"] == 0
        assert first["native_cpu_untouched"] is True and first["timer_used"] is False
        files = _job_files(paths)
        assert len(files) == 3  # observation + measured input + canonical generation
        records = [json.loads(path.read_text(encoding="utf-8")) for path in files]
        observation = next(item for item in records if item["event"]["kind"] == "framework_observation")
        assert observation["event"]["event_id"] == "run-event-1"
        assert observation["event"]["source_sha256"] == SOURCE
        assert observation["generation"]["canonical_export_sha256"] == hashlib.sha256(paths["canonical"].read_bytes()).hexdigest()
        assert observation["request_sha256"]
        assert observation["native_cpu_policy"]["native_base_arrow_write"] is False
        assert observation["timer_trigger"] is False
        assert con.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        before = {path.name: path.read_bytes() for path in files}
        second = _run(paths)
        assert second["status"] == "OK"
        assert len(_job_files(paths)) == len(files)
        assert {path.name: path.read_bytes() for path in files} == before
        assert all(item["status"] == "DUPLICATE" for item in second["jobs"])
    finally:
        con.close()


def test_graph_event_is_a_real_trigger_and_replay_is_deduplicated(tmp_path: Path) -> None:
    paths = _layout(tmp_path)
    con = _bus(paths["ipc"] / trigger.BUS_FILENAME)
    _graph_event(con)
    try:
        result = _run(paths)
        graph_jobs = [item for item in result["jobs"] if item["event_key"].startswith("graph_event:")]
        assert len(graph_jobs) == 1
        record = json.loads((_job_files(paths)[0]).read_text(encoding="utf-8"))
        # Locate by kind rather than relying on sorted job ids.
        records = [json.loads(path.read_text(encoding="utf-8")) for path in _job_files(paths)]
        graph = next(item for item in records if item["event"]["kind"] == "graph_event")
        assert graph["event"]["event_id"] == "graph-event-1"
        assert graph["event"]["payload"]["event_kind"] == "GRAPH_COMMIT"
        assert graph["event"]["source_sha256"] == SOURCE
        assert record["schema_version"] == trigger.SCHEMA_VERSION
        assert len(_job_files(paths)) == 2  # graph event + canonical generation
        assert len(_run(paths)["jobs"]) == 2
        assert len(_job_files(paths)) == 2
    finally:
        con.close()


def test_changed_measured_input_and_graph_snapshot_get_new_content_jobs(tmp_path: Path) -> None:
    paths = _layout(tmp_path)
    measured = paths["ipc"] / trigger.MEASURED_INPUT_FILENAME
    graph = paths["memory"] / "dual_graph_state.json"
    measured.write_text(json.dumps({"schema_version": "v1", "value": 1}), encoding="utf-8")
    graph.write_text(json.dumps({"protocol_nodes": {"a": 1}}), encoding="utf-8")
    first = _run(paths, execute=True, worker=lambda request, _path: {"status": "SUCCESS"})
    assert first["status"] == "OK"
    initial_count = len(_job_files(paths))
    measured.write_text(json.dumps({"schema_version": "v1", "value": 2}), encoding="utf-8")
    graph.write_text(json.dumps({"protocol_nodes": {"a": 2}}), encoding="utf-8")
    second = _run(paths, execute=True, worker=lambda request, _path: {"status": "SUCCESS"})
    assert second["status"] == "OK"
    kinds = {item["event_key"].split(":", 1)[0] for item in second["jobs"]}
    assert "measured_input" in kinds and "graph_snapshot" in kinds
    assert len(_job_files(paths)) == initial_count + 2


def test_file_mtime_refresh_without_byte_change_is_not_a_new_event(tmp_path: Path) -> None:
    paths = _layout(tmp_path)
    measured = paths["ipc"] / trigger.MEASURED_INPUT_FILENAME
    measured.write_text(json.dumps({"schema_version": "v1", "value": 1}), encoding="utf-8")
    _run(paths, execute=True, worker=lambda request, _path: {"status": "SUCCESS"})
    count = len(_job_files(paths))
    measured.touch()
    result = _run(paths, execute=True, worker=lambda request, _path: {"status": "SUCCESS"})
    assert result["status"] == "OK"
    assert result["jobs"] and all(item["status"] == "DUPLICATE" for item in result["jobs"])
    assert len(_job_files(paths)) == count


def test_stale_generation_after_worker_never_delivers_or_overwrites_native_base(tmp_path: Path) -> None:
    paths = _layout(tmp_path)
    con = _bus(paths["ipc"] / trigger.BUS_FILENAME, graph=False)
    _observation(con)
    native_base = paths["ipc"] / "leontief_atlas_priors.arrow"
    native_base.write_bytes(b"native-cpu-base-must-remain-byte-identical")
    before = native_base.read_bytes()

    def advance_generation(_request, canonical_path):
        _canonical(canonical_path, OTHER_SNAPSHOT)
        return {"status": "SUCCESS"}

    try:
        result = _run(paths, execute=True, deliver=False, worker=advance_generation)
        assert result["status"] == "REFUSED" and result["exit_code"] == 2
        assert result["errors"][0]["status"] == "REFUSED"
        assert "stale_canonical_generation" in result["errors"][0]["error"]
        assert native_base.read_bytes() == before
        assert con.execute("SELECT COUNT(*) FROM ipc_framework_observations").fetchone()[0] == 1
        failed = [json.loads(path.read_text(encoding="utf-8")) for path in _job_files(paths)]
        assert any(item["status"] == "FAILED" for item in failed)
    finally:
        con.close()


def test_jetson_failure_is_fail_soft_for_native_loop_and_retries_same_job(tmp_path: Path) -> None:
    paths = _layout(tmp_path)
    con = _bus(paths["ipc"] / trigger.BUS_FILENAME, graph=False)
    _observation(con)
    before_count = con.execute("SELECT COUNT(*) FROM ipc_framework_observations").fetchone()[0]
    calls: list[str] = []

    def unavailable(_request, _path):
        raise trigger.WorkerFailure("jetson_offline")

    try:
        failed = _run(paths, execute=True, worker=unavailable)
        assert failed["status"] == "WORKER_FAILED" and failed["exit_code"] == 1
        assert failed["native_cpu_untouched"] is True
        assert con.execute("SELECT COUNT(*) FROM ipc_framework_observations").fetchone()[0] == before_count
        job_id = failed["errors"][0]["job_id"]

        def recovered(request, _path):
            calls.append(str(request["job_id"]))
            return {"status": "SUCCESS", "generation_id": request["generation"]["generation_id"]}

        recovered_result = _run(paths, execute=True, worker=recovered)
        assert recovered_result["status"] == "OK"
        assert job_id in calls
        record = json.loads((paths["jobs"] / f"{job_id}.json").read_text(encoding="utf-8"))
        assert record["status"] == "STAGED" and record["attempts"] == 2
        assert len(_job_files(paths)) == 2  # failed observation + canonical generation
    finally:
        con.close()


def test_immutable_observation_conflict_and_unsafe_remote_path_fail_closed(tmp_path: Path) -> None:
    paths = _layout(tmp_path)
    con = _bus(paths["ipc"] / trigger.BUS_FILENAME, graph=False)
    _observation(con)
    try:
        _run(paths)
        con.execute("UPDATE ipc_framework_observations SET source_sha256=? WHERE run_id='run-event-1'", ("0" * 64,))
        con.commit()
        with pytest.raises(trigger.TriggerRefusal, match="immutable_event_changed"):
            _run(paths)
        with pytest.raises(trigger.TriggerRefusal, match="unsafe_jetson_ipc_dir"):
            trigger._validate_remote_root("/tmp/../production")
    finally:
        con.close()


def test_worker_json_and_cli_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    paths = _layout(tmp_path)
    assert trigger._parse_worker_json('log\n{"status":"SUCCESS","generation_id":"g"}') ["status"] == "SUCCESS"
    rc = trigger.main([
        "--ipc-dir", str(paths["ipc"]), "--memory-dir", str(paths["memory"]),
        "--canonical-export", str(paths["canonical"]), "--job-dir", str(paths["jobs"]),
        "--state-path", str(paths["state"]),
    ])
    assert rc == 0
    assert json.loads(capsys.readouterr().out.strip())["exit_code"] == 0
    paths["canonical"].write_bytes(b"not-arrow")
    rc = trigger.main([
        "--ipc-dir", str(paths["ipc"]), "--memory-dir", str(paths["memory"]),
        "--canonical-export", str(paths["canonical"]), "--job-dir", str(paths["jobs"]),
        "--state-path", str(paths["state"]),
    ])
    assert rc == 2
    assert json.loads(capsys.readouterr().out.strip())["status"] == "REFUSED"


def test_unit_is_event_watcher_without_native_dependency_or_timer_trigger() -> None:
    unit = (Path(__file__).parents[1] / "scripts/monitoring/systemd/shadow-jetson-leontief-event.service").read_text(encoding="utf-8")
    assert "jetson_leontief_event_trigger.py --watch --execute --deliver" in unit
    assert "OnCalendar" not in unit and "shadow-jetson-leontief.timer" not in unit
    assert "Requires=" not in unit and "PartOf=" not in unit
    assert "run_jetson_cuda_leontief_worker.py" not in unit.split("ExecStart=", 1)[1]
    assert "MemoryMax=" in unit
