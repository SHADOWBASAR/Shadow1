"""PKG-155 focused Ladybug recovery, Move.toml and hydration-path regressions."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from edge_memory import ladybug_graph_engine as lbe
from scripts import movy_dual_solver_sync_orchestrator as orchestrator
from scripts.monitoring import shadow_prometheus_exporter as exporter
from scripts.monitoring import shadow_runtime_snapshot as runtime_snapshot
from scripts.ops import audit_move_toml_deps as move_audit
from scripts.ops import seed_local_parallax_fork_and_master_env as seeder


class _Result:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class _Connection:
    def __init__(self) -> None:
        self.closed = False
        self.queries: list[str] = []
        self.results: list[_Result] = []

    def execute(self, query: str) -> _Result:
        self.queries.append(query)
        result = _Result()
        self.results.append(result)
        return result

    def close(self) -> None:
        self.closed = True


class _Database:
    def __init__(self) -> None:
        self.closed = False
        self.connection = _Connection()

    def close(self) -> None:
        self.closed = True


class _RecoveryModule:
    def __init__(self, pending_connections: int = 0) -> None:
        self.pending_connections = pending_connections
        self.databases: list[_Database] = []
        self.database_kwargs: list[dict] = []
        self.connection_attempts = 0

    def Database(self, _path: str, **kwargs):
        self.database_kwargs.append(kwargs)
        database = _Database()
        self.databases.append(database)
        return database

    def Connection(self, database: _Database):
        self.connection_attempts += 1
        if self.connection_attempts <= self.pending_connections:
            raise RuntimeError("Checkpoint recovery pending; retry database open")
        return database.connection


def test_ladybug_buffer_env_bounds_and_explicit_probe_size(monkeypatch) -> None:
    monkeypatch.delenv("SHADOW_LBUG_BUFFER_POOL_MB", raising=False)
    assert lbe.resolve_ladybug_buffer_pool_mb() == 4096
    assert lbe.resolve_ladybug_buffer_pool_mb(64) == 64
    monkeypatch.setenv("SHADOW_LBUG_BUFFER_POOL_MB", " 6144 ")
    assert lbe.resolve_ladybug_buffer_pool_mb() == 6144
    assert lbe.resolve_ladybug_buffer_pool_mb(64) == 64
    for invalid in ("not-an-int", "4095", "8193", "0", "-1"):
        monkeypatch.setenv("SHADOW_LBUG_BUFFER_POOL_MB", invalid)
        with pytest.raises(ValueError):
            lbe.resolve_ladybug_buffer_pool_mb()


def test_ladybug_recovery_retry_closes_failed_rw_handles(tmp_path, monkeypatch) -> None:
    module = _RecoveryModule(pending_connections=2)
    monkeypatch.setattr(lbe, "import_ladybug_module", lambda: (module, "ladybug"))
    monkeypatch.setattr(lbe.time, "sleep", lambda _seconds: None)
    monkeypatch.setenv("SHADOW_LBUG_BUFFER_POOL_MB", "6144")

    engine = lbe.LadybugGraphEngine(tmp_path / "recovery.lbug", ensure_schema=False)

    assert engine.recovery_open_attempts == 3
    assert engine.recovery_retries == 2
    assert engine.buffer_pool_mb == 6144
    assert len(module.databases) == 3
    assert [db.closed for db in module.databases[:2]] == [True, True]
    assert module.database_kwargs[-1]["buffer_pool_size"] == 6144 * 1024 * 1024
    active_database = module.databases[-1]
    active_connection = active_database.connection

    engine.close()
    assert active_connection.queries == ["CHECKPOINT;"]
    assert active_connection.results[0].closed is True
    assert active_connection.closed is True
    assert active_database.closed is True
    assert engine.conn is None
    assert engine.db is None
    engine.close()  # idempotent: no second checkpoint or native handle access
    assert active_connection.queries == ["CHECKPOINT;"]


def test_ladybug_schema_failure_closes_connection_and_database(tmp_path, monkeypatch) -> None:
    module = _RecoveryModule()
    monkeypatch.setattr(lbe, "import_ladybug_module", lambda: (module, "ladybug"))

    def _fail_schema(_self):
        raise RuntimeError("schema write failed")

    monkeypatch.setattr(lbe.LadybugGraphEngine, "ensure_v27_schema", _fail_schema)
    with pytest.raises(RuntimeError, match="schema write failed"):
        lbe.LadybugGraphEngine(tmp_path / "failed-schema.lbug", buffer_pool_mb=64)

    assert len(module.databases) == 1
    assert module.databases[0].connection.closed is True
    assert module.databases[0].closed is True


def _write_manifest(package: Path, *, dependency: str | None = None) -> None:
    package.mkdir(parents=True, exist_ok=True)
    dependency_table = ""
    if dependency is not None:
        dependency_table = f'\n[dependencies]\nDep = {{ local = "{dependency}" }}\n'
    (package / "Move.toml").write_text(
        f'[package]\nname = "{package.name}"\nversion = "0.0.1"\n'
        f'\n[addresses]\n{package.name} = "0x2"\n{dependency_table}',
        encoding="utf-8",
    )


def test_move_audit_checks_21_and_builds_only_temp_copies(tmp_path) -> None:
    source_root = tmp_path / "move_targets"
    for target in move_audit.PROTOCOL_TARGETS:
        _write_manifest(source_root / target)
    _write_manifest(source_root / "cetus_clmm", dependency="../deepbook")
    original = {
        target: (source_root / target / "Move.toml").read_bytes()
        for target in move_audit.PROTOCOL_TARGETS
    }
    calls: list[tuple[list[str], Path]] = []

    def _fake_build(command, *, cwd, **_kwargs):
        working = Path(cwd)
        calls.append((command, working))
        assert not working.is_relative_to(source_root)
        (working / "build").mkdir(exist_ok=True)
        (working / "build" / "only-temp.txt").write_text("ok", encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="built", stderr="")

    report = move_audit.audit_move_toml_deps(
        source_root,
        build=True,
        sui_binary="/fake/sui",
        runner=_fake_build,
    )

    assert report["protocols_total"] == 21
    assert len(report["protocols"]) == 21
    assert report["ok"] is True
    assert report["source_unchanged"] is True
    assert report["build_passed_count"] == 21
    assert len(calls) == 21
    expected_sui = str(Path("/fake/sui").expanduser().resolve())
    assert all(command[:3] == [expected_sui, "move", "build"] for command, _ in calls)
    assert all((working / "build" / "only-temp.txt").is_file() is False for _, working in calls)
    for target, before in original.items():
        assert (source_root / target / "Move.toml").read_bytes() == before
        assert not (source_root / target / "build").exists()


def test_move_audit_flags_missing_local_dependency_without_source_writes(tmp_path) -> None:
    source_root = tmp_path / "move_targets"
    for target in move_audit.PROTOCOL_TARGETS:
        _write_manifest(source_root / target)
    _write_manifest(source_root / "x_oracle", dependency="../not-present")
    before = (source_root / "x_oracle" / "Move.toml").read_bytes()

    report = move_audit.audit_move_toml_deps(source_root)

    assert report["ok"] is False
    assert "x_oracle" in report["blocked_targets"]
    issues = report["protocols"]["x_oracle"]["issues"]
    assert "local_dependency_missing:Dep" in issues
    assert (source_root / "x_oracle" / "Move.toml").read_bytes() == before


def _receipt_digest(checkpoint: int, rpc_url: str, entries: list[tuple[str, int, str]]) -> str:
    hasher = hashlib.sha256()
    hasher.update(f"checkpoint={checkpoint}\nrpc_url={rpc_url}\n".encode("utf-8"))
    for object_id, version, digest in sorted(entries):
        hasher.update(f"{object_id}|{version}|{digest}\n".encode("utf-8"))
    return hasher.hexdigest()


def test_shared_runs_env_and_valid_receipt_path(tmp_path, monkeypatch) -> None:
    runs = tmp_path / "configured_runs"
    monkeypatch.setenv("SHADOW_MOVY_RUNS_DIR", str(runs))
    assert orchestrator._resolve_shared_movy_runs_dir(orchestrator.WORKSPACE_DIR) == str(runs)
    assert exporter._resolve_runs_dir() == str(runs)
    assert seeder.build_parser().parse_args([]).runs_root == runs
    assert orchestrator.DEFAULT_MOVY_RUNS_DIR == "/srv/shadow/prod/movy_runs"
    assert seeder.DEFAULT_RUNS_ROOT == Path("/srv/shadow/prod/movy_runs")

    output = runs / "cetus_clmm" / "output_latest"
    output.mkdir(parents=True)
    checkpoint = 341905794
    rpc_url = "https://fullnode.mainnet.sui.io:443"
    entries = [("0x2", 7, "digest")]
    receipt = output / "grpc_hydration_receipt.json"
    receipt.write_text(json.dumps({
        "checkpoint": checkpoint,
        "rpc_url": rpc_url,
        "hydrated_objects": [
            {"object_id": entries[0][0], "version": entries[0][1], "digest": entries[0][2]}
        ],
        "hydration_digest_sha256": _receipt_digest(checkpoint, rpc_url, entries),
    }), encoding="utf-8")

    status = orchestrator.collect_grpc_hydration_receipts_status(
        movy_runs_dir=str(runs),
        ipc_dir=str(tmp_path / "ipc-missing"),
        expected_checkpoint=checkpoint,
    )
    assert status["movy_runs_dir"] == str(runs.resolve())
    assert status["all_valid"] is True
    verdict = status["targets"]["cetus_clmm"]
    assert verdict["valid"] is True
    assert Path(verdict["receipt_path"]) == receipt.resolve()


def test_runtime_snapshot_uses_canonical_runs_and_alerts_invalid_receipt() -> None:
    ast.parse(runtime_snapshot.REMOTE)
    assert 'SHADOW_MOVY_RUNS_DIR' in runtime_snapshot.REMOTE
    assert '/srv/shadow/prod/movy_runs' in runtime_snapshot.REMOTE
    assert 'hydration_receipts_valid' in runtime_snapshot.REMOTE
    health = runtime_snapshot.evaluate_snapshot_health({
        "services": {},
        "movy_workers": [{"pid": 1, "output_dir": "/runs/a/output_latest"}],
        "consumer_pipeline": {
            "hydration_receipts_present": 1,
            "hydration_receipts_valid": 0,
            "hydration_receipts_invalid": 1,
        },
    })
    assert health["healthy"] is False
    assert health["alerts"] == ["invalid_hydration_receipt"]
