"""Offline regressions for the PKG-155 review bridge/snapshot audit."""

from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
from types import SimpleNamespace

import pytest

from scripts.monitoring import shadow_runtime_snapshot as runtime_snapshot
from scripts.ops import audit_move_toml_deps as move_audit
from scripts.ops import shadow_cross_node_bridge_sync as bridge


QUEUE_SCHEMA = """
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


def _queue_db(path: Path, rows: list[tuple[int, str, str, str]]) -> None:
    con = sqlite3.connect(path)
    try:
        con.executescript(QUEUE_SCHEMA)
        con.executemany(
            "INSERT INTO ipc_validation_queue "
            "(queue_id,job_id,status,evidence_tier,payload,updated_at_ms) "
            "VALUES (?,?,?,?,?,?)",
            [
                (
                    queue_id,
                    job_id,
                    status,
                    "E2" if status == "VERIFIED_E2" else "E1",
                    payload,
                    200 if status == "VERIFIED_E2" else 100,
                )
                for queue_id, job_id, status, payload in rows
            ],
        )
        con.commit()
    finally:
        con.close()


def test_queue_id_collision_preserves_both_jobs_without_status_regress(tmp_path: Path) -> None:
    target = tmp_path / "target.sqlite3"
    peer = tmp_path / "peer.sqlite3"
    _queue_db(target, [(1, "target-job", "VERIFIED_E2", "proof")])
    _queue_db(
        peer,
        [
            (1, "peer-job", "PENDING", "peer-payload"),
            (2, "target-job", "PENDING", "stale-payload"),
        ],
    )

    first = bridge.merge_sqlite_bus(target, peer, "queue-id-collision")

    assert first["queue_rows_inserted"] == 1
    con = sqlite3.connect(target)
    try:
        rows = {
            job_id: (queue_id, status, payload)
            for queue_id, job_id, status, payload in con.execute(
                "SELECT queue_id,job_id,status,payload FROM ipc_validation_queue"
            )
        }
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        con.close()
    assert set(rows) == {"target-job", "peer-job"}
    assert rows["target-job"][0] != rows["peer-job"][0]
    assert rows["target-job"][1:] == ("VERIFIED_E2", "proof")
    assert rows["peer-job"][1:] == ("PENDING", "peer-payload")

    second = bridge.merge_sqlite_bus(target, peer, "queue-id-collision-idempotent")
    assert second["queue_rows_inserted"] == 0
    assert second["queue_rows_promoted_verified_e2"] == 0


def test_witness_id_text_business_key_is_not_numerically_remapped(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target.sqlite3"
    peer = tmp_path / "peer.sqlite3"
    _queue_db(target, [])
    _queue_db(peer, [])
    with sqlite3.connect(target) as con:
        con.execute(
            "INSERT INTO ipc_smt_witnesses (witness_id,payload) VALUES ('1','local')"
        )
    with sqlite3.connect(peer) as con:
        con.executemany(
            "INSERT INTO ipc_smt_witnesses (witness_id,payload) VALUES (?,?)",
            [("1", "peer-duplicate"), ("01", "distinct-text-key")],
        )

    first = bridge.merge_sqlite_bus(target, peer, "witness-business-key")
    assert first["witness_rows_inserted"] == 1
    with sqlite3.connect(target) as con:
        rows = dict(
            con.execute("SELECT witness_id,payload FROM ipc_smt_witnesses").fetchall()
        )
    assert rows == {"1": "local", "01": "distinct-text-key"}
    assert all(isinstance(witness_id, str) for witness_id in rows)
    second = bridge.merge_sqlite_bus(target, peer, "witness-business-key-again")
    assert second["witness_rows_inserted"] == 0


def _write_receipt(path: Path, *, claimed_digest: str | None = None) -> None:
    checkpoint = 341905794
    rpc_url = "https://synthetic.invalid/rpc"
    objects = [{"object_id": "0xabc", "version": 7, "digest": "synthetic"}]
    hasher = hashlib.sha256()
    hasher.update(f"checkpoint={checkpoint}\nrpc_url={rpc_url}\n".encode("utf-8"))
    for entry in objects:
        hasher.update(
            f"{entry['object_id']}|{entry['version']}|{entry['digest']}\n".encode("utf-8")
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "checkpoint": checkpoint,
                "rpc_url": rpc_url,
                "hydrated_objects": objects,
                "hydration_digest_sha256": claimed_digest or hasher.hexdigest(),
            }
        ),
        encoding="utf-8",
    )


def _remote_receipt_info(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    workers: list[dict[str, object]],
) -> dict:
    """Execute only the remote receipt block against local temporary fixtures."""
    runs_root = tmp_path / "runs"
    monkeypatch.setenv("SHADOW_MOVY_RUNS_DIR", str(runs_root))
    monkeypatch.setenv("SHADOW_MOVY_CHECKPOINT", "341905794")
    tree = ast.parse(runtime_snapshot.REMOTE)
    start = next(
        index
        for index, node in enumerate(tree.body)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "cp_info" for target in node.targets)
    )
    receipt_start = next(
        index
        for index, node in enumerate(tree.body)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "runs_root" for target in node.targets)
    )
    end = next(
        index
        for index, node in enumerate(tree.body)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Subscript)
            and isinstance(target.value, ast.Name)
            and target.value.id == "out"
            and isinstance(target.slice, ast.Constant)
            and target.slice.value == "consumer_pipeline"
            for target in node.targets
        )
    )
    module = ast.fix_missing_locations(
        ast.Module(
            body=[tree.body[start], *tree.body[receipt_start : end + 1]],
            type_ignores=[],
        )
    )
    namespace = {
        "Path": Path,
        "os": os,
        "json": json,
        "hashlib": hashlib,
        "workers": workers,
        "out": {},
    }
    exec(compile(module, "<remote-receipt-fixture>", "exec"), namespace)
    return namespace["out"]["consumer_pipeline"]


def test_historical_receipt_does_not_hide_missing_active_worker_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = tmp_path / "runs"
    active = runs / "active" / "output_latest" / bridge.RECEIPT_FILENAME
    historical = runs / "historical" / "output_latest" / bridge.RECEIPT_FILENAME
    _write_receipt(active)
    _write_receipt(historical)
    workers = [{"pid": 10, "output_dir": str(active.parent)}]

    present = _remote_receipt_info(tmp_path, monkeypatch, workers)
    assert present["hydration_receipts_present"] == 2
    assert present["active_hydration_receipts_present"] == 1
    assert present["historical_hydration_receipts_present"] == 1
    assert present["active_workers_missing_hydration_receipt"] == 0
    health = runtime_snapshot.evaluate_snapshot_health(
        {"services": {}, "movy_workers": workers, "consumer_pipeline": present}
    )
    assert "missing_hydration_receipt" not in health["alerts"]

    active.unlink()
    missing = _remote_receipt_info(tmp_path, monkeypatch, workers)
    assert missing["hydration_receipts_present"] == 1
    assert missing["active_hydration_receipts_present"] == 0
    assert missing["historical_hydration_receipts_present"] == 1
    assert missing["active_workers_missing_hydration_receipt"] == 1
    health = runtime_snapshot.evaluate_snapshot_health(
        {"services": {}, "movy_workers": workers, "consumer_pipeline": missing}
    )
    assert health["alerts"] == ["missing_hydration_receipt"]


def test_invalid_active_receipt_is_not_counted_as_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    active = (
        tmp_path
        / "runs"
        / "active"
        / "output_latest"
        / bridge.RECEIPT_FILENAME
    )
    _write_receipt(active, claimed_digest="0" * 64)
    workers = [{"pid": 10, "output_dir": str(active.parent)}]

    info = _remote_receipt_info(tmp_path, monkeypatch, workers)
    health = runtime_snapshot.evaluate_snapshot_health(
        {"services": {}, "movy_workers": workers, "consumer_pipeline": info}
    )

    assert info["active_hydration_receipts_present"] == 1
    assert info["active_hydration_receipts_invalid"] == 1
    assert info["active_workers_missing_hydration_receipt"] == 0
    assert health["alerts"] == ["invalid_hydration_receipt"]


def _write_manifest(package: Path, dependencies: dict[str, str] | None = None) -> None:
    package.mkdir(parents=True, exist_ok=True)
    dependency_lines = ""
    if dependencies:
        dependency_lines = "\n[dependencies]\n" + "\n".join(
            f"{name} = {{ local = {json.dumps(local)} }}"
            for name, local in dependencies.items()
        )
    (package / "Move.toml").write_text(
        f'[package]\nname = "{package.name}"\nversion = "0.0.1"\n{dependency_lines}',
        encoding="utf-8",
    )


def test_recursive_relative_dependencies_allow_cycles_but_reject_escape(tmp_path: Path) -> None:
    root = tmp_path / "move_targets"
    app = root / "app"
    middle = root / "middle"
    leaf = root / "leaf"
    outside = tmp_path / "outside"
    _write_manifest(app, {"Middle": "../middle"})
    _write_manifest(middle, {"Leaf": "../leaf"})
    _write_manifest(leaf, {"App": "../app"})

    safe = move_audit.inspect_move_toml(app, root)
    assert safe["status"] == "ok"
    assert safe["build_safe"] is True
    assert len(safe["local_dependencies"]) == 3

    _write_manifest(outside)
    _write_manifest(leaf, {"Outside": "../../outside"})
    blocked = move_audit.inspect_move_toml(app, root)
    assert blocked["status"] == "blocked"
    assert blocked["build_safe"] is False
    assert "local_dependency_outside_root:Outside" in blocked["issues"]


def _directory_link(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=True)
        return
    except OSError as exc:
        if os.name != "nt":
            pytest.skip(f"directory symlinks are unavailable: {exc}")
        completed = subprocess.run(
            ["cmd.exe", "/c", "mklink", "/J", str(link), str(target)],
            check=False,
            capture_output=True,
        )
        if completed.returncode != 0:
            pytest.skip(f"neither directory symlink nor junction is available: {exc}")


def test_absolute_root_escaping_symlink_is_rejected(tmp_path: Path) -> None:
    root = tmp_path / "move_targets"
    app = root / "app"
    outside = tmp_path / "outside"
    _write_manifest(app)
    _write_manifest(outside)
    _directory_link(app / "escape", outside)

    result = move_audit.inspect_move_toml(app, root)

    assert result["status"] == "blocked"
    assert any(issue.startswith("absolute_symlink:") for issue in result["issues"])
    assert any(issue.startswith("symlink_outside_root:") for issue in result["issues"])


def test_scan_preserves_logical_relative_path_for_internal_symlink(
    tmp_path: Path,
) -> None:
    root = tmp_path / "movy"
    physical_output = root / "physical" / "output_latest"
    _write_receipt(physical_output / bridge.RECEIPT_FILENAME)
    logical = root / "logical"
    logical.mkdir(parents=True)
    _directory_link(logical / "output_latest", physical_output)

    scan = bridge.scan_movy_root(root, expected_checkpoint=341905794)

    assert scan["errors"] == []
    relatives = {entry["relative"] for entry in scan["valid_receipts"]}
    assert f"logical/output_latest/{bridge.RECEIPT_FILENAME}" in relatives
    assert f"physical/output_latest/{bridge.RECEIPT_FILENAME}" in relatives


def test_receipt_target_root_and_symlink_are_checked_before_any_target_write(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source" / bridge.RECEIPT_FILENAME
    _write_receipt(source)
    missing_root = tmp_path / "missing-root"
    missing_destination = (
        missing_root / "target" / "output_latest" / bridge.RECEIPT_FILENAME
    )
    with pytest.raises(
        bridge.ReceiptValidationError,
        match="receipt_destination_root_unresolvable",
    ):
        bridge.install_valid_receipt(
            source, missing_destination, destination_root=missing_root
        )
    assert not missing_root.exists()

    root = tmp_path / "movy"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    _directory_link(root / "target", outside)
    destination = root / "target" / "output_latest" / bridge.RECEIPT_FILENAME
    with pytest.raises(
        bridge.ReceiptValidationError,
        match="receipt_destination_symlink_outside_root",
    ):
        bridge.install_valid_receipt(source, destination, destination_root=root)
    assert not (outside / "output_latest").exists()
    assert list(root.glob("**/*.tmp")) == []


def test_temp_build_directory_is_resolved_inside_temp_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_root = tmp_path / "move_targets"
    outside = tmp_path / "outside"
    _write_manifest(outside)
    for target in move_audit.PROTOCOL_TARGETS:
        _write_manifest(source_root / target)
    original_copy = move_audit._copy_source_tree_to_temp
    escaped_target = move_audit.PROTOCOL_TARGETS[0]

    def copy_then_inject_escape(source: Path, temporary: Path) -> None:
        original_copy(source, temporary)
        shutil.rmtree(temporary / escaped_target)
        _directory_link(temporary / escaped_target, outside)

    calls: list[Path] = []

    def fake_build(_command, *, cwd, **_kwargs):
        calls.append(Path(cwd))
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(move_audit, "_copy_source_tree_to_temp", copy_then_inject_escape)
    report = move_audit.audit_move_toml_deps(
        source_root,
        build=True,
        sui_binary="/fake/sui",
        runner=fake_build,
    )

    blocked = report["protocols"][escaped_target]
    assert blocked["build"]["reason"] == "unsafe_temp_build_path"
    assert "unsafe_temp_build_path" in blocked["issues"]
    assert len(calls) == len(move_audit.PROTOCOL_TARGETS) - 1
    assert all(path.resolve() != outside.resolve() for path in calls)
    assert report["source_unchanged"] is True


def test_relative_sui_file_path_is_absolute_before_temp_build_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_root = tmp_path / "move_targets"
    binary = tmp_path / "bin" / "sui-tool"
    binary.parent.mkdir()
    binary.write_text("synthetic", encoding="utf-8")
    for target in move_audit.PROTOCOL_TARGETS:
        _write_manifest(source_root / target)
    monkeypatch.chdir(tmp_path)
    expected_binary = binary.resolve()
    calls: list[tuple[list[str], Path]] = []

    def fake_build(command, *, cwd, **_kwargs):
        calls.append((command, Path(cwd)))
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    report = move_audit.audit_move_toml_deps(
        source_root,
        build=True,
        sui_binary=str(Path("bin") / "sui-tool"),
        runner=fake_build,
    )

    assert report["build_passed_count"] == len(move_audit.PROTOCOL_TARGETS)
    assert len(calls) == len(move_audit.PROTOCOL_TARGETS)
    assert all(Path(command[0]) == expected_binary for command, _cwd in calls)
    assert all(Path(command[0]).is_absolute() for command, _cwd in calls)
    assert all(cwd != tmp_path for _command, cwd in calls)


def test_pure_sui_program_name_is_resolved_through_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_root = tmp_path / "move_targets"
    binary = tmp_path / "path-bin" / "sui-custom"
    binary.parent.mkdir()
    binary.write_text("synthetic", encoding="utf-8")
    for target in move_audit.PROTOCOL_TARGETS:
        _write_manifest(source_root / target)
    lookups: list[str] = []
    commands: list[list[str]] = []

    def fake_which(name: str) -> str:
        lookups.append(name)
        return str(binary)

    def fake_build(command, *, _cwd=None, **_kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(move_audit.shutil, "which", fake_which)
    report = move_audit.audit_move_toml_deps(
        source_root,
        build=True,
        sui_binary="sui-custom",
        runner=fake_build,
    )

    assert lookups == ["sui-custom"]
    assert report["build_passed_count"] == len(move_audit.PROTOCOL_TARGETS)
    assert len(commands) == len(move_audit.PROTOCOL_TARGETS)
    assert all(Path(command[0]) == binary.resolve() for command in commands)


def test_receipt_errors_fail_closed_without_destination_writes(tmp_path: Path) -> None:
    missing = bridge.verify_hydration_receipt(tmp_path / "missing.json")
    assert missing["valid"] is False
    assert missing["reason"] == "receipt_missing"

    corrupt = (
        tmp_path
        / "runs"
        / "broken"
        / "output_latest"
        / bridge.RECEIPT_FILENAME
    )
    corrupt.parent.mkdir(parents=True)
    corrupt.write_text("{not-json", encoding="utf-8")
    scan = bridge.scan_movy_root(tmp_path / "runs")
    assert scan["valid_receipts"] == []
    assert scan["errors"][0]["stage"] == "receipt_validation"
    assert "receipt_corrupt_json" in scan["errors"][0]["error"]

    destination = tmp_path / "installed" / bridge.RECEIPT_FILENAME
    with pytest.raises(bridge.ReceiptValidationError):
        bridge.install_valid_receipt(corrupt, destination)
    assert not destination.exists()
