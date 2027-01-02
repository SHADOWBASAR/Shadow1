"""Isolated regression tests for the generation-bound Jetson event trigger.

All SQLite/Arrow writes are tmp_path fixtures.  No VM, Jetson, production DB,
service, timer, credential or native base writer is touched.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tarfile

import pyarrow as pa
import pyarrow.ipc as pa_ipc
import pytest

from research.quality_atlas.release_learning import compute_leontief_generation_id
from scripts.ops import jetson_leontief_event_trigger as trigger


CHECKPOINT = 341_905_794
SNAPSHOT = hashlib.sha256(b"live-jetson-event-trigger-fixture").hexdigest()
OTHER_SNAPSHOT = hashlib.sha256(b"live-jetson-event-trigger-other-generation").hexdigest()
SOURCE = hashlib.sha256(b"real-framework-output").hexdigest()


@pytest.fixture(autouse=True)
def _allow_isolated_tmp_data(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Keep production roots unchanged; admit only this test's isolated data."""
    monkeypatch.setattr(
        trigger, "_ALLOWED_LOCAL_ROOTS",
        frozenset({*trigger._ALLOWED_LOCAL_ROOTS, tmp_path}),
    )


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


def _local_request(
    paths: dict[str, Path], mode: str = trigger.MODE_JETSON_LOCAL,
) -> dict[str, object]:
    canonical = trigger._load_canonical(paths["canonical"])
    event = trigger.Event(
        "canonical_generation", "canonical_generation", str(canonical["generation_id"]),
        int(canonical["checkpoint_seq"]), str(canonical["canonical_export_sha256"]),
        dict(canonical), content_addressed=True,
    )
    return trigger.build_job_request(event, canonical, mode=mode)


def _mock_local_worker(
    monkeypatch: pytest.MonkeyPatch, request: dict[str, object], *, post_all_8: bool = True,
) -> list[list[str]]:
    commands: list[list[str]] = []

    def fake_run(command, **_kwargs):
        assert _kwargs.get("shell") is False
        commands.append(command)
        generation = request["generation"]
        if "--cpg-arrow" in command:
            return subprocess.CompletedProcess(command, 0, stdout=json.dumps({
                "backend": "cuda_13_2_cusparse_fp64_8op", "node_count": 1, "nnz": 1,
                "generation_id": generation["generation_id"],
                "snapshot_sha256": generation["snapshot_sha256"],
                "checkpoint_seq": generation["checkpoint_seq"],
                "canonical_export_sha256": generation["canonical_export_sha256"],
                "canonical_generation_bound": True, "all_8_operators_executed": post_all_8,
            }), stderr="")
        output = Path(command[command.index("--output-dir") + 1])
        for name in trigger.ARTIFACT_FILES:
            (output / name).write_bytes(b"native-test-" + name.encode())
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps({
            "status": "SUCCESS", "backend": "cuda", "row_count": 1,
            "generation_id": generation["generation_id"],
            "snapshot_sha256": generation["snapshot_sha256"],
            "checkpoint_seq": generation["checkpoint_seq"],
            "canonical_export_sha256": generation["canonical_export_sha256"],
            "canonical_generation_bound": True,
        }), stderr="")

    monkeypatch.setattr(trigger.subprocess, "run", fake_run)
    return commands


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


def test_vm2_canonical_fetch_binds_remote_and_local_hashes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source.arrow"
    expected = _canonical(source)
    destination = tmp_path / "jetson" / trigger.CANONICAL_EXPORT_NAME
    transfers: list[Path] = []

    def remote_hash(*_args, **_kwargs):
        return str(expected["canonical_export_sha256"])

    def fetch(_host, _remote, local, _timeout, *, ssh_key=None):
        assert ssh_key is None
        transfers.append(local)
        local.write_bytes(source.read_bytes())

    monkeypatch.setattr(trigger, "_remote_sha256", remote_hash)
    monkeypatch.setattr(trigger, "_scp_from", fetch)
    fetched, receipt = trigger.fetch_canonical_from_vm2(destination)
    assert fetched["canonical_export_sha256"] == expected["canonical_export_sha256"]
    assert receipt["status"] == "FETCHED" and receipt["local_hash_readback"] is True
    assert destination.read_bytes() == source.read_bytes()
    unchanged, readback = trigger.fetch_canonical_from_vm2(destination)
    assert unchanged == fetched and readback["status"] == "UNCHANGED"
    assert len(transfers) == 1


def test_vm2_fetch_change_preserves_last_valid_canonical(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    destination = tmp_path / "jetson" / trigger.CANONICAL_EXPORT_NAME
    _canonical(destination)
    before = destination.read_bytes()
    source = tmp_path / "source.arrow"
    changed = _canonical(source, OTHER_SNAPSHOT)
    hashes = iter([str(changed["canonical_export_sha256"]), "0" * 64])
    monkeypatch.setattr(trigger, "_remote_sha256", lambda *_args, **_kwargs: next(hashes))
    monkeypatch.setattr(
        trigger, "_scp_from",
        lambda _host, _remote, local, _timeout, **_kwargs: local.write_bytes(source.read_bytes()),
    )
    with pytest.raises(trigger.WorkerFailure, match="canonical_source_changed_during_fetch"):
        trigger.fetch_canonical_from_vm2(destination)
    assert destination.read_bytes() == before


def test_jetson_local_executes_worker_without_jetson_ssh_and_validates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    paths = _layout(tmp_path)
    request = _local_request(paths)
    (paths["jobs"] / "staging").mkdir(parents=True)
    commands = _mock_local_worker(monkeypatch, request)
    monkeypatch.setattr(
        trigger, "_remote_sha256",
        lambda *_args, **_kwargs: request["generation"]["canonical_export_sha256"],
    )
    from scripts.ops import sync_jetson_leontief_cross_node as transport
    monkeypatch.setattr(
        transport, "validate_staged_jetson_artifacts",
        lambda stage, **kwargs: {"status": "VALIDATED", "stage": stage.name,
                                 "generation": kwargs["canonical_generation"]["generation_id"]},
    )
    outcome = trigger.execute_jetson_local_job(
        request, paths["canonical"], job_dir=paths["jobs"], worker_python=trigger.DEFAULT_WORKER_PYTHON,
        worker_script=trigger.DEFAULT_WORKER_SCRIPT, timeout=15, deliver=False, azure_host="both",
        azure_ssh_key=None, canonical_source_host=trigger.DEFAULT_CANONICAL_SOURCE_HOST,
        canonical_source_path=trigger.DEFAULT_CANONICAL_SOURCE_PATH,
        canonical_source_ssh_key=None,
    )
    assert len(commands) == 2 and all(command[0] == trigger.DEFAULT_WORKER_PYTHON for command in commands)
    assert "--cpg-arrow" in commands[1]
    assert not any(part in {"ssh", "scp"} for command in commands for part in command)
    assert outcome["delivery"]["status"] == "STAGED_NOT_DELIVERED"
    assert outcome["receipt"]["status"] == "VALIDATED"
    assert outcome["domain_postprocessor"]["all_8_operators_executed"] is True
    assert outcome["canonical_source_hash_readback"] == request["generation"]["canonical_export_sha256"]
    assert request["worker"]["execution_mode"] == trigger.MODE_JETSON_LOCAL


def test_jetson_local_refuses_vm2_generation_change_before_delivery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    paths = _layout(tmp_path)
    request = _local_request(paths)
    (paths["jobs"] / "staging").mkdir(parents=True)
    _mock_local_worker(monkeypatch, request)
    monkeypatch.setattr(trigger, "_remote_sha256", lambda *_args, **_kwargs: "0" * 64)
    delivered: list[bool] = []
    monkeypatch.setattr(trigger, "_deliver_stage", lambda *_args, **_kwargs: delivered.append(True))
    with pytest.raises(trigger.TriggerRefusal, match="stale_canonical_generation_on_vm2"):
        trigger.execute_jetson_local_job(
            request, paths["canonical"], job_dir=paths["jobs"], worker_python=trigger.DEFAULT_WORKER_PYTHON,
            worker_script=trigger.DEFAULT_WORKER_SCRIPT, timeout=15, deliver=True, azure_host="both",
            azure_ssh_key=None, canonical_source_host=trigger.DEFAULT_CANONICAL_SOURCE_HOST,
            canonical_source_path=trigger.DEFAULT_CANONICAL_SOURCE_PATH,
            canonical_source_ssh_key=None,
        )
    assert delivered == []


def test_jetson_local_rejects_incomplete_postprocessor_before_delivery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    paths = _layout(tmp_path)
    request = _local_request(paths)
    (paths["jobs"] / "staging").mkdir(parents=True)
    _mock_local_worker(monkeypatch, request, post_all_8=False)
    delivered: list[bool] = []
    monkeypatch.setattr(trigger, "_deliver_stage", lambda *_args, **_kwargs: delivered.append(True))
    with pytest.raises(trigger.WorkerFailure, match="domain_postprocessor_8op_incomplete"):
        trigger.execute_jetson_local_job(
            request, paths["canonical"], job_dir=paths["jobs"], worker_python=trigger.DEFAULT_WORKER_PYTHON,
            worker_script=trigger.DEFAULT_WORKER_SCRIPT, timeout=15, deliver=True, azure_host="both",
            azure_ssh_key=None, canonical_source_host=trigger.DEFAULT_CANONICAL_SOURCE_HOST,
            canonical_source_path=trigger.DEFAULT_CANONICAL_SOURCE_PATH,
            canonical_source_ssh_key=None,
        )
    assert delivered == []


def test_jetson_local_delivery_process_failure_is_retryable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    paths = _layout(tmp_path)
    request = _local_request(paths)
    (paths["jobs"] / "staging").mkdir(parents=True)
    _mock_local_worker(monkeypatch, request)
    monkeypatch.setattr(
        trigger, "_remote_sha256",
        lambda *_args, **_kwargs: request["generation"]["canonical_export_sha256"],
    )
    from scripts.ops import sync_jetson_leontief_cross_node as transport
    monkeypatch.setattr(
        transport, "validate_staged_jetson_artifacts",
        lambda *_args, **_kwargs: {"status": "VALIDATED"},
    )

    def delivery_failure(*_args, **_kwargs):
        raise subprocess.CalledProcessError(255, "ssh")

    monkeypatch.setattr(trigger, "_deliver_stage", delivery_failure)
    with pytest.raises(trigger.WorkerFailure, match="azure_delivery_failed:CalledProcessError"):
        trigger.execute_jetson_local_job(
            request, paths["canonical"], job_dir=paths["jobs"], worker_python=trigger.DEFAULT_WORKER_PYTHON,
            worker_script=trigger.DEFAULT_WORKER_SCRIPT, timeout=15, deliver=True, azure_host="both",
            azure_ssh_key=None, canonical_source_host=trigger.DEFAULT_CANONICAL_SOURCE_HOST,
            canonical_source_path=trigger.DEFAULT_CANONICAL_SOURCE_PATH,
            canonical_source_ssh_key=None,
        )


def test_jetson_local_run_once_retries_same_job_then_dedups(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    paths = _layout(tmp_path)
    fetches: list[str] = []

    def local_fetch(canonical_path, **_kwargs):
        fetches.append(str(canonical_path))
        return trigger._load_canonical(canonical_path), {"status": "FETCHED"}

    monkeypatch.setattr(trigger, "fetch_canonical_from_vm2", local_fetch)
    attempts: list[str] = []

    def recovered(request, _path):
        attempts.append(str(request["job_id"]))
        if len(attempts) == 1:
            raise trigger.WorkerFailure("local_cuda_unavailable")
        return {"status": "SUCCESS"}

    failed = _run(paths, mode=trigger.MODE_JETSON_LOCAL, execute=True, worker=recovered)
    assert failed["status"] == "WORKER_FAILED" and failed["exit_code"] == 1
    recovered_result = _run(paths, mode=trigger.MODE_JETSON_LOCAL, execute=True, worker=recovered)
    assert recovered_result["status"] == "OK"
    assert len(set(attempts)) == 1 and len(attempts) == 2
    job_id = attempts[0]
    record = json.loads((paths["jobs"] / f"{job_id}.json").read_text(encoding="utf-8"))
    assert record["attempts"] == 2 and record["status"] == "STAGED"
    duplicate = _run(paths, mode=trigger.MODE_JETSON_LOCAL, execute=True, worker=recovered)
    assert duplicate["status"] == "NO_NEW_EVENTS" and duplicate["jobs"] == []
    assert len(fetches) == 3


def test_legacy_vm_job_identity_and_cross_mode_retry_do_not_conflict(tmp_path: Path) -> None:
    paths = _layout(tmp_path)
    canonical = trigger._load_canonical(paths["canonical"])
    event = trigger.Event(
        "canonical_generation", "canonical_generation", str(canonical["generation_id"]),
        int(canonical["checkpoint_seq"]), str(canonical["canonical_export_sha256"]), dict(canonical),
    )
    legacy = trigger.build_job_request(event, canonical, mode=trigger.MODE_VM_REMOTE)
    local = trigger.build_job_request(event, canonical, mode=trigger.MODE_JETSON_LOCAL)
    legacy_material = {
        "schema_version": trigger.SCHEMA_VERSION, "event": event.as_dict(),
        "generation": legacy["generation"],
    }
    expected_legacy = "JETSON-" + hashlib.sha256(
        trigger._canonical_json(legacy_material).encode("utf-8")
    ).hexdigest()
    assert legacy["job_id"] == expected_legacy
    assert local["job_id"] != legacy["job_id"]
    assert "execution_mode" not in legacy["worker"]
    assert local["worker"]["execution_mode"] == trigger.MODE_JETSON_LOCAL
    legacy["status"] = "FAILED"
    legacy["attempts"] = 1
    trigger._atomic_write_json(paths["jobs"] / f"{legacy['job_id']}.json", legacy)
    existing, _path, created = trigger.request_job(
        paths["jobs"], event, canonical, mode=trigger.MODE_VM_REMOTE,
    )
    assert created is False and existing["attempts"] == 1
    _local, local_path, local_created = trigger.request_job(
        paths["jobs"], event, canonical, mode=trigger.MODE_JETSON_LOCAL,
    )
    assert local_created is True and local_path.name != f"{legacy['job_id']}.json"


def test_jetson_local_enforces_canonical_generation_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    paths = _layout(tmp_path)
    con = _bus(paths["ipc"] / trigger.BUS_FILENAME)
    _observation(con)
    (paths["ipc"] / trigger.MEASURED_INPUT_FILENAME).write_text(json.dumps({"value": 1}), encoding="utf-8")
    (paths["memory"] / "dual_graph_state.json").write_text(json.dumps({"value": 1}), encoding="utf-8")
    monkeypatch.setattr(
        trigger, "fetch_canonical_from_vm2",
        lambda path, **_kwargs: (trigger._load_canonical(path), {"status": "UNCHANGED"}),
    )
    try:
        result = _run(paths, mode=trigger.MODE_JETSON_LOCAL)
        assert result["events_seen"] == 1
        assert result["event_source_policy"] == "canonical_generation_only_vm2_fetch"
        assert len(result["jobs"]) == 1
        assert result["jobs"][0]["event_key"] == "canonical_generation"
    finally:
        con.close()


def test_jetson_local_delivery_bundle_excludes_canonical_anchor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    paths = _layout(tmp_path)
    stage = tmp_path / "delivery-stage"
    stage.mkdir()
    for name in trigger.ARTIFACT_FILES:
        (stage / name).write_bytes(b"artifact-" + name.encode())
    receipt = {
        "arrow_sha256": "1" * 64, "sbf_sha256": "2" * 64,
        "priors_json_sha256": "3" * 64, "hypotheses_sha256": "4" * 64,
    }
    (stage / "jetson_delivery_receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
    from scripts.ops import sync_jetson_leontief_cross_node as transport
    observed: dict[str, object] = {}

    def delivery(tar_path, expected, **_kwargs):
        with tarfile.open(tar_path, "r:gz") as bundle:
            observed["members"] = bundle.getnames()
        observed["expected"] = expected
        return {"status": "DELIVERED"}

    monkeypatch.setattr(transport, "deliver_to_azure", delivery)
    canonical = trigger._load_canonical(paths["canonical"])
    result = trigger._deliver_stage(
        stage, paths["canonical"], canonical, host="both", ssh_key=None,
        timeout=15, include_canonical=False,
    )
    assert trigger.CANONICAL_EXPORT_NAME not in observed["members"]
    assert trigger.CANONICAL_EXPORT_NAME not in observed["expected"]
    assert result["canonical_anchor_in_bundle"] is False


def test_jetson_local_successful_delivery_never_calls_jetson_ssh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    paths = _layout(tmp_path)
    request = _local_request(paths)
    (paths["jobs"] / "staging").mkdir(parents=True)
    _mock_local_worker(monkeypatch, request)
    monkeypatch.setattr(
        trigger, "_remote_sha256",
        lambda *_args, **_kwargs: request["generation"]["canonical_export_sha256"],
    )
    from scripts.ops import sync_jetson_leontief_cross_node as transport
    monkeypatch.setattr(
        transport, "validate_staged_jetson_artifacts",
        lambda *_args, **_kwargs: {"status": "VALIDATED"},
    )
    for name in ("_ssh_command", "_scp_to", "_pull_remote_artifacts"):
        monkeypatch.setattr(
            trigger, name,
            lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("Jetson-bound transport called")),
        )
    delivered: list[dict[str, object]] = []

    def delivery(_stage, _canonical, _generation, **kwargs):
        delivered.append(kwargs)
        return {"status": "DELIVERED", "canonical_anchor_in_bundle": False}

    monkeypatch.setattr(trigger, "_deliver_stage", delivery)
    outcome = trigger.execute_jetson_local_job(
        request, paths["canonical"], job_dir=paths["jobs"], worker_python=trigger.DEFAULT_WORKER_PYTHON,
        worker_script=trigger.DEFAULT_WORKER_SCRIPT, timeout=15, deliver=True, azure_host="both",
        azure_ssh_key=None, canonical_source_host=trigger.DEFAULT_CANONICAL_SOURCE_HOST,
        canonical_source_path=trigger.DEFAULT_CANONICAL_SOURCE_PATH,
        canonical_source_ssh_key=None,
    )
    assert delivered[0]["include_canonical"] is False
    assert outcome["delivery"]["status"] == "DELIVERED"
    assert outcome["canonical_anchor_republished"] is False


def test_local_paths_reject_traversal_and_unapproved_roots_before_writes(tmp_path: Path) -> None:
    paths = _layout(tmp_path)
    traversal = dict(paths)
    traversal["jobs"] = tmp_path / "jobs" / ".." / "escape"
    with pytest.raises(trigger.TriggerRefusal, match="path_traversal_refused:job"):
        _run(traversal)

    outside = tmp_path.parent / "unapproved-jetson-root"
    unapproved = dict(paths)
    unapproved["jobs"] = outside
    with pytest.raises(trigger.TriggerRefusal, match="path_outside_allowlist:job"):
        _run(unapproved)
    assert not outside.exists()
    with pytest.raises(trigger.TriggerRefusal, match="unapproved_jetson_ipc_root"):
        trigger._validate_remote_jetson_root("/tmp/unapproved")
    with pytest.raises(trigger.TriggerRefusal, match="unsafe_canonical_source_path"):
        trigger._validate_remote_canonical_path(
            trigger.DEFAULT_JETSON_IPC_DIR + "/" + trigger.CANONICAL_EXPORT_NAME
        )


def test_symlinked_job_root_is_rejected_before_any_write(tmp_path: Path) -> None:
    paths = _layout(tmp_path)
    outside = tmp_path.parent / "jetson-symlink-target"
    outside.mkdir()
    link = tmp_path / "job-link"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"symlink creation unavailable on this host: {exc}")
    malicious = dict(paths)
    malicious["jobs"] = link
    with pytest.raises(trigger.TriggerRefusal, match="symlink_path_refused:job"):
        _run(malicious)
    assert list(outside.iterdir()) == []


def test_ssh_and_scp_use_fixed_executables_and_no_shell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths = _layout(tmp_path)
    calls: list[tuple[list[str], dict[str, object]]] = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        stdout = ""
        if argv[0] == trigger._SSH_EXECUTABLE:
            stdout = "0" * 64 + "  " + trigger.DEFAULT_CANONICAL_SOURCE_PATH + "\n"
        return subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr="")

    monkeypatch.setattr(trigger.subprocess, "run", fake_run)
    assert trigger._remote_sha256(
        trigger.DEFAULT_CANONICAL_SOURCE_HOST, trigger.DEFAULT_CANONICAL_SOURCE_PATH, 15,
    ) == "0" * 64
    remote = (
        trigger.DEFAULT_JETSON_IPC_DIR + "/event_jobs/JETSON-" + "0" * 64
        + "/" + trigger.CANONICAL_EXPORT_NAME + ".tmp.1"
    )
    trigger._scp_to(trigger.DEFAULT_JETSON_HOST, paths["canonical"], remote, 15)
    assert [call[0][0] for call in calls] == [trigger._SSH_EXECUTABLE, trigger._SCP_EXECUTABLE]
    assert all(call[1].get("shell") is False for call in calls)
    assert calls[0][0][-2] == trigger.DEFAULT_CANONICAL_SOURCE_HOST
    assert calls[1][0][-1].startswith(trigger.DEFAULT_JETSON_HOST + ":")


def test_hostile_ssh_host_and_unapproved_key_are_rejected_before_exec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*_args, **_kwargs):
        raise AssertionError("subprocess must not be reached")

    monkeypatch.setattr(trigger.subprocess, "run", forbidden)
    for host in (
        "-oProxyCommand=evil", "evil@192.168.178.36",
        "or@192.168.178.36 -oProxyCommand=evil", "azureuser@20.7.147.218",
    ):
        with pytest.raises(trigger.TriggerRefusal, match="unsupported_ssh_host"):
            trigger._ssh_command(
                host,
                (trigger._REMOTE_SHA256SUM, "--", trigger.DEFAULT_CANONICAL_SOURCE_PATH),
                15,
            )
    key = tmp_path / "unapproved-key"
    key.write_bytes(b"test-only-not-a-credential")
    with pytest.raises(trigger.TriggerRefusal, match="path_outside_allowlist:ssh_key"):
        trigger._ssh_key_options(str(key))
    assert trigger._ssh_key_options(None) == []

    monkeypatch.setattr(trigger, "_ALLOWED_SSH_KEY_ROOTS", frozenset({tmp_path}))
    assert trigger._ssh_key_options(str(key)) == ["-i", str(key.resolve())]


@pytest.mark.parametrize(
    ("field", "hostile"),
    [
        ("worker_python", "/tmp/python3"),
        ("worker_script", "/tmp/worker.py"),
        ("worker_script", trigger.DEFAULT_WORKER_SCRIPT + " --config=/tmp/evil"),
        ("domain_postprocessor_script", "/tmp/postprocessor.py"),
        ("cpg_arrow", "/tmp/cpg.arrow"),
    ],
)
def test_local_worker_and_postprocessor_paths_are_fixed_before_exec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str, hostile: str,
) -> None:
    paths = _layout(tmp_path)
    request = _local_request(paths)
    (paths["jobs"] / "staging").mkdir(parents=True)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("subprocess must not be reached")

    monkeypatch.setattr(trigger.subprocess, "run", forbidden)
    kwargs = dict(
        request=request, canonical_path=paths["canonical"], job_dir=paths["jobs"],
        worker_python=trigger.DEFAULT_WORKER_PYTHON,
        worker_script=trigger.DEFAULT_WORKER_SCRIPT, timeout=15, deliver=False,
        azure_host="both", azure_ssh_key=None,
        canonical_source_host=trigger.DEFAULT_CANONICAL_SOURCE_HOST,
        canonical_source_path=trigger.DEFAULT_CANONICAL_SOURCE_PATH,
        canonical_source_ssh_key=None,
    )
    kwargs[field] = hostile
    with pytest.raises(trigger.TriggerRefusal):
        trigger.execute_jetson_local_job(**kwargs)


def test_legacy_vm_remote_job_uses_allowlisted_remote_argv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths = _layout(tmp_path)
    request = _local_request(paths, trigger.MODE_VM_REMOTE)
    (paths["jobs"] / "staging").mkdir(parents=True)
    commands: list[tuple[str, ...]] = []

    def ssh_ok(_host, command, _timeout):
        commands.append(tuple(command))
        stdout = ""
        if command[0] == trigger._REMOTE_SHA256SUM:
            stdout = str(request["generation"]["canonical_export_sha256"]) + "  remote\n"
        return subprocess.CompletedProcess(command, 0, stdout=stdout, stderr="")

    def worker(_host, command, _timeout, **_kwargs):
        commands.append(tuple(command))
        generation = request["generation"]
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps({
            "status": "SUCCESS", "backend": "cuda", "row_count": 1,
            "generation_id": generation["generation_id"],
            "snapshot_sha256": generation["snapshot_sha256"],
            "checkpoint_seq": generation["checkpoint_seq"],
            "canonical_export_sha256": generation["canonical_export_sha256"],
            "canonical_generation_bound": True,
        }), stderr="")

    def pull(_host, _remote, stage, _timeout):
        result = {}
        for name in trigger.ARTIFACT_FILES:
            raw = b"legacy-vm-" + name.encode()
            (stage / name).write_bytes(raw)
            result[name] = hashlib.sha256(raw).hexdigest()
        return result

    monkeypatch.setattr(trigger, "_ssh_ok", ssh_ok)
    monkeypatch.setattr(trigger, "_ssh_command", worker)
    monkeypatch.setattr(trigger, "_scp_to", lambda *_args: None)
    monkeypatch.setattr(trigger, "_pull_remote_artifacts", pull)
    from scripts.ops import sync_jetson_leontief_cross_node as transport
    monkeypatch.setattr(
        transport, "validate_staged_jetson_artifacts", lambda *_args, **_kwargs: {"status": "VALIDATED"},
    )
    monkeypatch.setattr(transport, "write_receipt_atomically", lambda *_args: None)
    outcome = trigger.execute_remote_job(
        request, paths["canonical"], job_dir=paths["jobs"],
        jetson_host=trigger.DEFAULT_JETSON_HOST,
        jetson_ipc_dir=trigger.DEFAULT_JETSON_IPC_DIR,
        worker_python=trigger.DEFAULT_WORKER_PYTHON,
        worker_script=trigger.DEFAULT_WORKER_SCRIPT, timeout=15, deliver=False,
        azure_host="both", azure_ssh_key=None,
        ipc_dir=paths["ipc"], memory_dir=paths["memory"],
    )
    assert outcome["delivery"]["status"] == "STAGED_NOT_DELIVERED"
    assert any(command[0] == trigger.DEFAULT_WORKER_PYTHON for command in commands)
    assert all(command[0] in {
        trigger._REMOTE_MKDIR, trigger._REMOTE_MV,
        trigger._REMOTE_SHA256SUM, trigger.DEFAULT_WORKER_PYTHON,
    } for command in commands)


def test_unit_is_event_watcher_without_native_dependency_or_timer_trigger() -> None:
    unit = (Path(__file__).parents[1] / "scripts/monitoring/systemd/shadow-jetson-leontief-event.service").read_text(encoding="utf-8")
    assert "jetson_leontief_event_trigger.py --watch --execute --deliver" in unit
    assert "--mode jetson-local" in unit
    operative = "\n".join(line for line in unit.splitlines() if not line.lstrip().startswith("#"))
    assert "User=" not in operative and "Group=" not in operative and "User=azureuser" not in operative
    assert "WorkingDirectory=/home/or/shadow1" in unit
    assert "/srv/shadow/prod/repo" not in unit and "--jetson-host" not in unit
    assert "WantedBy=default.target" in unit and "MemoryMax=5120M" in unit
    assert "OnCalendar" not in unit and "shadow-jetson-leontief.timer" not in unit
    assert "Requires=" not in unit and "PartOf=" not in unit
    assert "run_jetson_cuda_leontief_worker.py" not in unit.split("ExecStart=", 1)[1]
    assert "MemoryMax=" in unit


def test_worker_python_accepts_resolved_trusted_venv_symlink() -> None:
    if os.name != "posix" or not Path(trigger.DEFAULT_WORKER_PYTHON).exists():
        pytest.skip("native Jetson Python symlink is only available on the Jetson")
    resolved = Path(trigger.DEFAULT_WORKER_PYTHON).resolve(strict=True)
    assert resolved.is_file()
    assert trigger._fixed_posix_path(
        trigger.DEFAULT_WORKER_PYTHON, trigger.DEFAULT_WORKER_PYTHON, "worker_python"
    ) == trigger.DEFAULT_WORKER_PYTHON
