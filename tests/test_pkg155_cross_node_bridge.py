"""Offline PKG-155 cross-node bridge tests.

All SQLite databases and receipts live below tmp_path. Dry-run tests explicitly
forbid subprocess/network calls. No productive service, SSH target, or chain is
contacted.
"""
from __future__ import annotations

import hashlib
import json
import shlex
import shutil
import sqlite3
from pathlib import Path
from pathlib import PurePosixPath
from types import SimpleNamespace
import threading
import time

import pytest

from scripts.ops import shadow_cross_node_bridge_sync as bridge

SCHEMA = """
CREATE TABLE ipc_validation_queue (
    queue_id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK (status IN ('PENDING','VERIFIED_E2')),
    evidence_tier TEXT NOT NULL DEFAULT 'E1',
    payload TEXT NOT NULL DEFAULT '',
    created_at_ms INTEGER NOT NULL DEFAULT 1,
    updated_at_ms INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE ipc_smt_witnesses (
    witness_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
"""


def _db(path: Path, rows: list[tuple[str, str, str]], witnesses: list[str]) -> None:
    con = sqlite3.connect(path)
    try:
        con.executescript(SCHEMA)
        con.execute("PRAGMA journal_mode=WAL")
        for job_id, status, payload in rows:
            con.execute(
                "INSERT INTO ipc_validation_queue "
                "(job_id,status,evidence_tier,payload,updated_at_ms) "
                "VALUES (?,?,?,?,?)",
                (
                    job_id,
                    status,
                    "E2" if status == "VERIFIED_E2" else "E1",
                    payload,
                    200 if status == "VERIFIED_E2" else 100,
                ),
            )
        for witness_id in witnesses:
            con.execute(
                "INSERT INTO ipc_smt_witnesses VALUES (?,?)",
                (witness_id, "witness-" + witness_id),
            )
        con.commit()
    finally:
        con.close()


def _rows(path: Path) -> dict[str, tuple[str, str, str]]:
    con = sqlite3.connect(path)
    try:
        return {
            job_id: (status, tier, payload)
            for job_id, status, tier, payload in con.execute(
                "SELECT job_id,status,evidence_tier,payload "
                "FROM ipc_validation_queue"
            )
        }
    finally:
        con.close()


def _witnesses(path: Path) -> set[str]:
    con = sqlite3.connect(path)
    try:
        return {row[0] for row in con.execute("SELECT witness_id FROM ipc_smt_witnesses")}
    finally:
        con.close()


def _fixture_sui_digest() -> str:
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    value = int.from_bytes(bytes(range(1, 33)), "big")
    encoded = ""
    while value:
        value, remainder = divmod(value, 58)
        encoded = alphabet[remainder] + encoded
    return encoded


def _receipt(
    path: Path,
    *,
    digest: str | None = None,
    object_id: str = "0x" + "a" * 64,
    timestamp: str = "2026-12-26T15:00:00Z",
) -> dict:
    checkpoint = 341905794
    rpc_url = "https://synthetic.invalid/rpc"
    objects = [{"object_id": object_id, "version": 7, "digest": _fixture_sui_digest()}]
    hasher = hashlib.sha256()
    hasher.update(f"checkpoint={checkpoint}\nrpc_url={rpc_url}\n".encode())
    for entry in objects:
        hasher.update(
            f"{entry['object_id']}|{entry['version']}|{entry['digest']}\n".encode()
        )
    payload = {
        "checkpoint": checkpoint,
        "rpc_url": rpc_url,
        "source_mode": "LOCAL_GRPC_HYDRATED",
        "hydrated_count": 1,
        "requested_count": 1,
        "hydrated_objects": objects,
        "hydration_digest_sha256": digest or hasher.hexdigest(),
        "timestamp_utc": timestamp,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return payload


def test_bidirectional_temp_db_merge_promotes_and_is_idempotent(tmp_path: Path) -> None:
    vm1 = tmp_path / "vm1.sqlite3"
    vm2 = tmp_path / "vm2.sqlite3"
    _db(
        vm1,
        [("shared", "PENDING", "pending"), ("vm1-only", "PENDING", "one")],
        ["w1", "shared-w"],
    )
    _db(
        vm2,
        [("shared", "VERIFIED_E2", "verified"), ("vm2-only", "PENDING", "two")],
        ["w2", "shared-w"],
    )
    first = bridge.merge_bidirectional(vm1, vm2, tmp_path / "snapshots")
    assert first["backups"]["VM1"]["source_open_mode"] == "read_only"
    assert first["backups"]["VM1"]["source_journal_mode"].lower() == "wal"
    for database in (vm1, vm2):
        rows = _rows(database)
        assert set(rows) == {"shared", "vm1-only", "vm2-only"}
        assert rows["shared"] == ("VERIFIED_E2", "E2", "verified")
        assert _witnesses(database) == {"w1", "w2", "shared-w"}
        con = sqlite3.connect(database)
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        con.close()
    second = bridge.merge_bidirectional(vm1, vm2, tmp_path / "snapshots-2")
    for merge in second["merges"].values():
        assert merge["queue_rows_inserted"] == 0
        assert merge["queue_rows_promoted_verified_e2"] == 0
        assert merge["witness_rows_inserted"] == 0


def test_verified_e2_never_regresses_to_pending(tmp_path: Path) -> None:
    target = tmp_path / "target.sqlite3"
    peer = tmp_path / "peer.sqlite3"
    _db(target, [("same-job", "VERIFIED_E2", "proof")], [])
    _db(peer, [("same-job", "PENDING", "stale")], [])
    result = bridge.merge_sqlite_bus(target, peer, "regression-test")
    assert result["queue_rows_promoted_verified_e2"] == 0
    assert _rows(target)["same-job"] == ("VERIFIED_E2", "E2", "proof")


def test_read_only_backup_includes_committed_wal_rows(tmp_path: Path) -> None:
    source = tmp_path / "wal-source.sqlite3"
    snapshot = tmp_path / "snapshot.sqlite3"
    con = sqlite3.connect(source)
    con.executescript(SCHEMA)
    assert con.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower() == "wal"
    con.execute(
        "INSERT INTO ipc_validation_queue (job_id,status) VALUES ('wal-job','PENDING')"
    )
    con.commit()
    try:
        result = bridge.backup_sqlite(source, snapshot)
    finally:
        con.close()
    assert result["source_journal_mode"].lower() == "wal"
    assert result["source_open_mode"] == "read_only"
    assert "wal-job" in _rows(snapshot)


def test_backup_progress_enforces_visible_monotonic_total_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.sqlite3"
    snapshot = tmp_path / "snapshot.sqlite3"
    _db(source, [], [])
    ticks = iter([10.0, 16.0])
    monkeypatch.setattr(bridge.time, "monotonic", lambda: next(ticks))
    with pytest.raises(
        bridge.BridgeError, match="sqlite_backup_total_deadline_exceeded"
    ):
        bridge.backup_sqlite(source, snapshot, timeout_s=5.0)
    assert not snapshot.exists()
    assert list(tmp_path.glob(".snapshot.sqlite3.*.tmp")) == []


def test_valid_receipt_install_and_invalid_receipt_failure(tmp_path: Path) -> None:
    root = tmp_path / "movy"
    source = root / "target" / "output_latest" / bridge.RECEIPT_FILENAME
    _receipt(source)
    scan = bridge.scan_movy_root(root, expected_checkpoint=341905794)
    assert scan["errors"] == []
    assert len(scan["valid_receipts"]) == 1
    destination = tmp_path / "installed" / bridge.RECEIPT_FILENAME
    installed = bridge.install_valid_receipt(source, destination, 341905794)
    assert installed["installed"] is True
    assert bridge.install_valid_receipt(source, destination, 341905794)["unchanged"]
    source.write_text(json.dumps({"checkpoint": "bad"}), encoding="utf-8")
    with pytest.raises(bridge.ReceiptValidationError):
        bridge.install_valid_receipt(source, tmp_path / "must-not-exist.json")
    assert not (tmp_path / "must-not-exist.json").exists()


def test_receipt_install_is_idempotent_for_same_canonical_hydration(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source" / bridge.RECEIPT_FILENAME
    destination = tmp_path / "installed" / bridge.RECEIPT_FILENAME
    _receipt(source, timestamp="2026-12-26T15:00:00Z")
    _receipt(destination, timestamp="2026-12-26T15:01:00Z")
    result = bridge.install_valid_receipt(source, destination, 341905794)
    assert result["unchanged"] is True
    assert result["installed"] is False
    persisted = json.loads(destination.read_text(encoding="utf-8"))
    assert persisted["timestamp_utc"] == "2026-12-26T15:01:00Z"


def test_bridge_peers_share_canonical_movy_runs_resolution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configured = "/srv/shadow/prod/data/movy_runs"
    monkeypatch.setenv("SHADOW_MOVY_RUNS_DIR", str(configured))
    monkeypatch.delenv("SHADOW_BRIDGE_VM1_MOVY_RUNS_DIR", raising=False)
    monkeypatch.delenv("SHADOW_BRIDGE_VM2_MOVY_RUNS_DIR", raising=False)
    loaded = bridge.load_bridge_config()
    assert loaded["peers"]["VM1"].movy_runs_dir == str(configured)
    assert loaded["peers"]["VM2"].movy_runs_dir == str(configured)

    monkeypatch.delenv("SHADOW_MOVY_RUNS_DIR")
    monkeypatch.setenv("SHADOW_DATA_ROOT", "/srv/shadow/prod/data")
    monkeypatch.setattr(
        bridge.os.path,
        "isdir",
        lambda path: str(path) == "/srv/shadow/prod/data",
    )
    loaded_from_data_root = bridge.load_bridge_config()
    for peer in loaded_from_data_root["peers"].values():
        assert peer.movy_runs_dir.replace("\\", "/") == configured


def test_legacy_default_root_uses_evidence_backed_nested_run_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    default = tmp_path / "prod" / "movy_runs"
    nested = tmp_path / "prod" / "data" / "movy_runs"
    empty_output = default / "cetus_clmm" / "output_latest"
    empty_output.mkdir(parents=True)
    nested_output = nested / "ipc" / "output_latest"
    nested_output.mkdir(parents=True)
    (nested_output / "env.bin").write_bytes(b"real-snapshot-fixture")
    monkeypatch.setattr(bridge, "DEFAULT_MOVY_RUNS_DIR", str(default))
    monkeypatch.setattr(
        bridge, "_resolve_shared_movy_runs_dir", lambda _root: str(default)
    )

    env_only = bridge.scan_movy_root(default, 341905794)
    assert env_only["requested_root"] == str(default)
    assert env_only["root"] == str(nested)
    assert env_only["valid_receipts"] == []
    assert env_only["errors"] == []

    _receipt(nested_output / bridge.RECEIPT_FILENAME)
    with_receipt = bridge.scan_movy_root(default, 341905794)
    assert with_receipt["root"] == str(nested)
    assert len(with_receipt["valid_receipts"]) == 1
    assert with_receipt["errors"] == []


def test_receipt_install_rechecks_conflict_after_staging(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source" / bridge.RECEIPT_FILENAME
    destination = tmp_path / "installed" / bridge.RECEIPT_FILENAME
    _receipt(source, object_id="0x" + "b" * 64)
    original_copy = bridge.shutil.copyfile

    def copy_then_external_conflict(source_path, destination_path):
        original_copy(source_path, destination_path)
        _receipt(destination, object_id="0x" + "c" * 64)

    monkeypatch.setattr(bridge.shutil, "copyfile", copy_then_external_conflict)
    with pytest.raises(bridge.ReceiptValidationError, match="receipt_conflict"):
        bridge.install_valid_receipt(source, destination)
    installed = json.loads(destination.read_text(encoding="utf-8"))
    assert installed["hydrated_objects"][0]["object_id"] == "0x" + "c" * 64
    assert list(destination.parent.glob(".*.tmp")) == []


def test_receipt_install_serializes_threads_on_shared_destination_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source" / bridge.RECEIPT_FILENAME
    destination = tmp_path / "installed" / bridge.RECEIPT_FILENAME
    _receipt(source)
    original_copy = bridge.shutil.copyfile
    barrier = threading.Barrier(3)
    guard = threading.Lock()
    active = 0
    max_active = 0
    results: list[dict] = []
    errors: list[BaseException] = []

    def slow_copy(source_path, destination_path):
        nonlocal active, max_active
        with guard:
            active += 1
            max_active = max(max_active, active)
        try:
            time.sleep(0.05)
            original_copy(source_path, destination_path)
        finally:
            with guard:
                active -= 1

    def install():
        barrier.wait()
        try:
            results.append(bridge.install_valid_receipt(source, destination))
        except BaseException as exc:  # pragma: no cover - asserted below
            errors.append(exc)

    monkeypatch.setattr(bridge.shutil, "copyfile", slow_copy)
    workers = [threading.Thread(target=install) for _ in range(2)]
    for worker in workers:
        worker.start()
    barrier.wait()
    for worker in workers:
        worker.join(timeout=5)
        assert not worker.is_alive()
    assert errors == []
    assert max_active == 1
    assert sum(bool(result["installed"]) for result in results) == 1
    assert sum(bool(result["unchanged"]) for result in results) == 1


def test_remote_script_and_cleanup_use_one_shlex_quoted_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = bridge.BridgeRunner(
        {
            "remote_python": "python3",
            "connect_timeout_s": 1,
            "operation_timeout_s": 1,
        }
    )
    peer = bridge.Peer("VM2", "192.0.2.20")
    calls: list[tuple[list[str], str | None]] = []

    def fake_ssh(_peer, arguments, input_text=None):
        calls.append((list(arguments), input_text))
        return SimpleNamespace(stdout="", stderr="", returncode=0)

    monkeypatch.setattr(runner, "ssh", fake_ssh)
    remote_args = ["--scan-movy", "/srv/shadow/a path;$(not-run)"]
    runner.remote_script(peer, remote_args)
    assert calls[0][0] == [shlex.join(["python3", "-", *remote_args])]
    assert calls[0][1] == Path(bridge.__file__).read_text(encoding="utf-8")

    paths = [PurePosixPath("/tmp/a path;$(not-run)"), PurePosixPath("/tmp/b")]
    bridge._remove_remote_paths(runner, peer, paths)
    assert calls[1] == (
        [shlex.join(["rm", "-f", "--", *[str(path) for path in paths]])],
        None,
    )


def test_receipt_stage_preflights_push_and_pull_before_rsync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    local_root = tmp_path / "local-movy"
    remote_root = tmp_path / "remote-movy"
    remote_root.mkdir()
    _receipt(
        local_root / "local" / "output_latest" / bridge.RECEIPT_FILENAME
    )
    local = bridge.Peer(
        "VM1", "192.0.2.10", ipc_dir=str(tmp_path / "local-ipc"), movy_runs_dir=str(local_root)
    )
    remote = bridge.Peer(
        "VM2", "192.0.2.20", ipc_dir="/remote/ipc", movy_runs_dir=str(remote_root)
    )
    config = {
        "local_peer": "VM1",
        "remote_peer": "VM2",
        "peers": {"VM1": local, "VM2": remote},
        "expected_checkpoint": 341905794,
    }
    events: list[str] = []

    class FakeRunner:
        def remote_script(self, _peer, arguments):
            if arguments[0] == "--scan-movy":
                payload = {
                    "errors": [],
                    "valid_receipts": [
                        {"relative": f"remote/output_latest/{bridge.RECEIPT_FILENAME}"}
                    ],
                }
            elif arguments[0] == "--check-receipt-destination":
                events.append("push-preflight")
                payload = {"valid": True}
            else:
                assert arguments[0] == "--install-receipt"
                assert arguments[3:5] == ["--receipt-root", remote.movy_runs_dir]
                events.append("push-install")
                payload = {
                    "installed": True,
                    "unchanged": False,
                    "replaced_invalid": False,
                }
            return SimpleNamespace(stdout=json.dumps(payload))

        def rsync(self, _source, destination, extra=()):
            assert extra == ()
            if destination.startswith(remote.address + ":"):
                events.append("push-rsync")
            else:
                events.append("pull-rsync")
                _receipt(Path(destination), object_id="0x" + "d" * 64)
            return SimpleNamespace(stdout="")

        def ssh(self, _peer, arguments, input_text=None):
            assert len(arguments) == 1
            assert arguments[0].startswith("rm -f -- ")
            return SimpleNamespace(stdout="")

    original_validate = bridge.validate_receipt_destination

    def record_local_preflight(root, relative):
        events.append("pull-preflight")
        return original_validate(root, relative)

    monkeypatch.setattr(
        bridge, "validate_receipt_destination", record_local_preflight
    )
    report = bridge._new_report(config, False)
    bridge._receipt_stage(config, FakeRunner(), report)
    assert events == [
        "push-preflight",
        "push-rsync",
        "push-install",
        "pull-preflight",
        "pull-rsync",
    ]
    assert report["errors"] == []


def test_static_facts_sync_is_bidirectional_and_never_overwrites(
    tmp_path: Path,
) -> None:
    local_ipc = tmp_path / "local-ipc"
    remote_ipc = tmp_path / "remote-ipc"
    local_ipc.mkdir()
    remote_ipc.mkdir()
    local_facts = local_ipc / bridge.STATIC_FACTS_FILENAME
    remote_facts = remote_ipc / bridge.STATIC_FACTS_FILENAME
    local_facts.write_text("local-one\n", encoding="utf-8")
    remote_facts.write_text("remote-one\n", encoding="utf-8")
    local = bridge.Peer("VM1", "192.0.2.10", ipc_dir=str(local_ipc))
    remote = bridge.Peer("VM2", "192.0.2.20", ipc_dir="/remote/ipc")
    config = {
        "local_peer": "VM1",
        "remote_peer": "VM2",
        "peers": {"VM1": local, "VM2": remote},
    }

    def remote_path(path: str) -> Path:
        relative = PurePosixPath(path).relative_to("/remote/ipc")
        return remote_ipc.joinpath(*relative.parts)

    class FakeRunner:
        def remote_script(self, _peer, arguments):
            assert arguments == [
                "--prepare-static-facts-destination",
                "/remote/ipc",
                "VM1",
            ]
            (remote_ipc / "peer").mkdir(exist_ok=True)
            return SimpleNamespace(stdout=json.dumps({"destination": "prepared"}))

        def rsync(self, source, destination, extra=()):
            assert extra == ()
            if source.startswith(remote.address + ":"):
                source_path = remote_path(source.split(":", 1)[1])
                destination_path = Path(destination)
            else:
                source_path = Path(source)
                destination_path = remote_path(destination.split(":", 1)[1])
            if destination_path.exists():
                return SimpleNamespace(stdout="")
            destination_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source_path, destination_path)
            return SimpleNamespace(
                stdout=f">f+++++++++ {destination_path.name}\n"
            )

    report = bridge._new_report(config, False)
    runner = FakeRunner()
    bridge._static_facts_stage(config, runner, report)
    local_peer_copy = local_ipc / "peer" / "static_kuzu_facts.vm2.jsonl"
    remote_peer_copy = remote_ipc / "peer" / "static_kuzu_facts.vm1.jsonl"
    assert local_peer_copy.read_text(encoding="utf-8") == "remote-one\n"
    assert remote_peer_copy.read_text(encoding="utf-8") == "local-one\n"
    assert local_facts.read_text(encoding="utf-8") == "local-one\n"
    assert remote_facts.read_text(encoding="utf-8") == "remote-one\n"
    assert report["counters"]["static_kuzu_facts_files_copied"] == 2

    local_facts.write_text("local-two\n", encoding="utf-8")
    remote_facts.write_text("remote-two\n", encoding="utf-8")
    bridge._static_facts_stage(config, runner, report)
    assert local_peer_copy.read_text(encoding="utf-8") == "remote-one\n"
    assert remote_peer_copy.read_text(encoding="utf-8") == "local-one\n"
    assert local_facts.read_text(encoding="utf-8") == "local-two\n"
    assert remote_facts.read_text(encoding="utf-8") == "remote-two\n"
    assert report["counters"]["static_kuzu_facts_files_copied"] == 2


def test_dry_run_uses_active_peers_and_performs_no_subprocess(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    movy = tmp_path / "movy"
    ipc = tmp_path / "ipc"
    movy.mkdir()
    monkeypatch.delenv("SHADOW_BRIDGE_CONFIG", raising=False)
    monkeypatch.delenv("SHADOW_BRIDGE_VM1", raising=False)
    monkeypatch.delenv("SHADOW_BRIDGE_VM2", raising=False)
    monkeypatch.delenv("SHADOW_BRIDGE_VM1_HOST", raising=False)
    monkeypatch.delenv("SHADOW_BRIDGE_VM2_HOST", raising=False)

    def forbidden(*args, **kwargs):
        raise AssertionError("dry-run attempted a subprocess/network operation")

    monkeypatch.setattr(bridge.subprocess, "run", forbidden)
    status = tmp_path / "state" / bridge.STATUS_FILENAME
    rc = bridge.main(
        [
            "--dry-run",
            "--ipc-dir",
            str(ipc),
            "--movy-runs-dir",
            str(movy),
            "--status-path",
            str(status),
        ]
    )
    assert rc == 0
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert captured.err == ""
    assert not status.exists()
    assert not status.parent.exists()
    assert not ipc.exists()
    assert report["status"] == "DRY_RUN"
    assert report["peers"]["VM1"]["host"] == "172.191.172.47"
    assert report["peers"]["VM2"]["host"] == "20.121.136.17"
    assert report["dry_run_plan"]["network_operations"] == 0
    assert report["dry_run_plan"]["database_mutations"] == 0
    assert report["e3"] == 0
    assert report["full_loop_accepted"] is False
    assert list(status.parent.glob("*.tmp")) == []


def test_dry_run_reports_receipt_error_without_status_or_network(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    movy = tmp_path / "movy"
    ipc = tmp_path / "ipc"
    bad_receipt = movy / "broken" / "output_latest" / bridge.RECEIPT_FILENAME
    _receipt(bad_receipt, digest="0" * 64)

    def forbidden(*args, **kwargs):
        raise AssertionError("dry-run attempted a subprocess/network operation")

    monkeypatch.setattr(bridge.subprocess, "run", forbidden)
    status = ipc / bridge.STATUS_FILENAME
    rc = bridge.main(
        [
            "--dry-run",
            "--ipc-dir",
            str(ipc),
            "--movy-runs-dir",
            str(movy),
        ]
    )
    assert rc == 1
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert captured.err == ""
    assert not status.exists()
    assert not ipc.exists()
    assert report["status"] == "ERROR"
    assert report["ok"] is False
    assert report["counters"]["error_count"] == 1
    assert report["errors"][0]["stage"] == "receipt_validation"
    assert "hydration_digest_mismatch" in report["errors"][0]["error"]


def test_peer_config_and_env_override_and_wrapper_has_no_silent_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "bridge.json"
    config.write_text(
        json.dumps(
            {
                "peers": {
                    "VM1": {"host": "192.0.2.10"},
                    "VM2": {"host": "192.0.2.20"},
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("SHADOW_BRIDGE_VM2_HOST", "20.121.136.17")
    loaded = bridge.load_bridge_config(config)
    assert loaded["peers"]["VM1"].host == "192.0.2.10"
    assert loaded["peers"]["VM2"].host == "20.121.136.17"
    wrapper = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "ops"
        / "shadow_vm_bridge_sync.sh"
    ).read_text(encoding="utf-8")
    assert "|| true" not in wrapper
    assert "shadow_cross_node_bridge_sync.py" in wrapper
