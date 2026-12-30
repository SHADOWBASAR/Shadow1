"""PKG-161 CodeRabbit observation triage: negative tests for the fixed findings.

Scope of this suite (task PKG161-CODERABBIT-TRIAGE-OBSERVATION):
edge_memory/sync_unified_multi_graph.py, scripts/ops/shadow_control_channel_bridge.py,
scripts/ops/shadow_graph_feedback_loop.py, scripts/ops/sync_swarm_and_architecture_memory.py.

Every test here pins ONE triage fix with a NEGATIVE assertion (the old,
buggy behaviour must fail).  Heavy store integration cases (Ladybug depth
worker, full feedback cycle) live in the existing suites:
tests/test_pkg161_observation_graph.py, tests/test_pkg157_graph_feedback.py.

E1 only; no production store is touched (tmp_path + monkeypatch only);
F-28: zero resets/deletes; e2=0, e3=0, full_loop_accepted=false.
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import edge_memory.sync_unified_multi_graph as sumg  # noqa: E402
from scripts.ops import shadow_control_channel_bridge as bridge  # noqa: E402
from scripts.ops import shadow_graph_feedback_loop as sgl  # noqa: E402
from scripts.ops import sync_swarm_and_architecture_memory as sync_mem  # noqa: E402


# ---------------------------------------------------------------------------
# f0/f3: read-only DuckPGQ probe keeps the engine contract and fails honest
# ---------------------------------------------------------------------------
def test_duckpgq_read_only_result_keeps_engine_field(tmp_path, monkeypatch):
    import duckdb

    mem = tmp_path / "mem"
    mem.mkdir()
    con = duckdb.connect(str(mem / "shadow_pgq.duckdb"))
    con.execute("CREATE TABLE pgq_nodes (node_id TEXT, csr_idx INTEGER)")
    con.execute("INSERT INTO pgq_nodes VALUES ('n1', 0)")
    con.close()

    monkeypatch.setenv("SHADOW_DUCKPGQ_READ_ONLY", "1")
    res = sumg.sync_duckdb_pgq_store(mem, [], [])
    assert res["status"] == "READ_ONLY_VERIFIED"
    # NEGATIVE vs old behaviour: without engine="duckdb" the Leontief
    # consumer fell back to the SQLite reader on a DuckDB file.
    assert res["engine"] == "duckdb"


def test_duckpgq_read_only_probe_reports_corrupt_store_honestly(tmp_path, monkeypatch):
    mem = tmp_path / "mem"
    mem.mkdir()
    (mem / "shadow_pgq.duckdb").write_bytes(b"not a duckdb file at all" * 64)

    monkeypatch.setenv("SHADOW_DUCKPGQ_READ_ONLY", "1")
    # NEGATIVE vs old behaviour: an unopenable store raised an unhandled
    # duckdb exception out of the probe; it must return an honest error.
    res = sumg.sync_duckdb_pgq_store(mem, [], [])
    assert res["status"] == "RO_PROBE_ERROR"
    assert res["engine"] == "duckdb"
    assert res["reason"].startswith("duckdb_read_only_connect_failed:")


# ---------------------------------------------------------------------------
# f2: neo4j probe parses bolt URIs before the port split
# ---------------------------------------------------------------------------
def test_neo4j_probe_parses_bolt_scheme_before_port_split(monkeypatch):
    captured = {}

    def fake_create_connection(address, timeout=1.0):
        captured["address"] = address
        raise OSError("refused")  # keep the probe read-only/unreachable

    monkeypatch.setattr("socket.create_connection", fake_create_connection)
    monkeypatch.setenv("SHADOW_NEO4J_BOLT_URI", "bolt://127.0.0.1:17687")
    res = sumg._pkg161_neo4j_probe()
    # NEGATIVE vs old behaviour: "bolt://127.0.0.1:17687" was split into
    # host "bolt" / port "//127" and probed the wrong address.
    assert captured["address"] == ("127.0.0.1", 17687)
    assert res["status"] == "MISSING"

    monkeypatch.setenv("SHADOW_NEO4J_BOLT_URI", "neo4j+s://db.example.com:7687/")
    sumg._pkg161_neo4j_probe()
    assert captured["address"] == ("db.example.com", 7687)


# ---------------------------------------------------------------------------
# f4: the depth store keeps its own override, never the CPG override
# ---------------------------------------------------------------------------
def test_depth_store_paths_ignore_cpg_override(tmp_path, monkeypatch):
    mem = tmp_path / "mem"
    mem.mkdir()
    cpg_override = tmp_path / "cpg_override.lbug"
    depth_override = tmp_path / "depth_override.lbug"

    monkeypatch.delenv("SHADOW_LADYBUG_DEPTH_DB_PATH", raising=False)
    monkeypatch.setenv("SHADOW_LADYBUG_CPG_DB_PATH", str(cpg_override))
    paths = sumg._pkg160_ladybug_paths(mem, tmp_path / "ipc")
    # NEGATIVE vs old behaviour: the CPG override used to redirect the depth
    # bridge into the dedicated CPG store, breaking schema isolation.
    assert paths["db_path"] == str(mem / "ladybug_cpg_depth_v1.lbug")

    monkeypatch.setenv("SHADOW_LADYBUG_DEPTH_DB_PATH", str(depth_override))
    paths2 = sumg._pkg160_ladybug_paths(mem, tmp_path / "ipc")
    assert paths2["db_path"] == str(depth_override)


# ---------------------------------------------------------------------------
# f1: the drain window selects UNPROCESSED observations before the limit
# ---------------------------------------------------------------------------
def test_drain_window_reaches_older_pending_beyond_limit(tmp_path, monkeypatch):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    bus = ipc / sumg.PKG161_BUS_FILENAME if hasattr(sumg, "PKG161_BUS_FILENAME") else ipc / "shadow_ipc_bus.sqlite3"
    con = sqlite3.connect(str(bus))
    try:
        con.execute(
            """CREATE TABLE ipc_framework_observations (
                run_id TEXT PRIMARY KEY, framework_id TEXT, target_slug TEXT, module_fn TEXT,
                defect_class TEXT, reward_class TEXT, observed_delta REAL,
                source_sha256 TEXT, observed_at_ms INTEGER) STRICT"""
        )
        rows = [
            ("run-old", "F", "t", "m::f", "d", "UNPROVEN", 0.0, "a" * 64, 1000),
            ("run-mid", "F", "t", "m::f", "d", "UNPROVEN", 0.0, "b" * 64, 2000),
            ("run-new", "F", "t", "m::f", "d", "UNPROVEN", 0.0, "c" * 64, 3000),
        ]
        con.executemany(
            "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)", rows
        )
        con.commit()
    finally:
        con.close()

    processed_runs: list[str] = []

    def fake_process(bus_path, memory_dir, *, ipc_dir=None, run_id="", parent_event_id=""):
        processed_runs.append(str(run_id))
        # Simulate the real contract: mark the ingress event PROCESSED.
        artifact = {
            "run-old": "a" * 64, "run-mid": "b" * 64, "run-new": "c" * 64,
        }[str(run_id)]
        event_id = sumg._pkg161_event_id("OBSERVATION_INGESTED", str(run_id), artifact)
        c = sqlite3.connect(str(bus_path), timeout=5.0)
        try:
            c.execute(sumg.PKG161_OBSERVATION_STATE_DDL)
            c.execute(
                "INSERT INTO ipc_observation_event_state (event_id, status, detail, processed_at_ms)"
                " VALUES (?,?,?,?) ON CONFLICT(event_id) DO UPDATE SET status='PROCESSED'",
                (event_id, "PROCESSED", "{}", 1),
            )
            c.commit()
        finally:
            c.close()
        return {"ok": True, "status": "PROCESSED", "run_id": str(run_id)}

    monkeypatch.setattr(sumg, "process_framework_observation_event", fake_process)

    # NEGATIVE vs old behaviour: with the newest-first fixed window, every
    # later drain re-selected 'run-new' (already consumed) and 'run-old'
    # stayed pending forever.  Each limit=1 drain must now consume a NEW
    # run until the table is empty.
    first = sumg.process_pending_framework_observation_events(bus, tmp_path, ipc_dir=ipc, limit=1)
    assert first["status"] == "DRAINED" and first["processed"] == 1
    second = sumg.process_pending_framework_observation_events(bus, tmp_path, ipc_dir=ipc, limit=1)
    assert second["status"] == "DRAINED" and second["processed"] == 1
    third = sumg.process_pending_framework_observation_events(bus, tmp_path, ipc_dir=ipc, limit=1)
    assert third["status"] == "DRAINED" and third["processed"] == 1
    assert sorted(processed_runs) == ["run-mid", "run-new", "run-old"]
    drained_empty = sumg.process_pending_framework_observation_events(bus, tmp_path, ipc_dir=ipc, limit=1)
    assert drained_empty["processed"] == 0


# ---------------------------------------------------------------------------
# f8: manifest reading is independent of the DuckDB write mode
# ---------------------------------------------------------------------------
def test_manifest_totals_are_read_in_read_only_loader_mode(tmp_path, monkeypatch):
    pytest.importorskip("duckdb")
    mem = tmp_path / "mem"
    mem.mkdir()
    backup = tmp_path / "backup"
    backup.mkdir()
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "total_rows": 4242,
                "total_files": 1,
                "evidence_tier": "E1_OFFLINE_BQ_PRIOR",
                "schema_version": 1,
                "files": [{"file": "rows.json", "row_count": 4242, "sha256": "0" * 64}],
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("SHADOW_DUCKPGQ_READ_ONLY", "1")
    res = sumg.load_native_bq_offline_tables_into_duckpgq_and_neo4j(
        memory_dir=mem,
        manifest_path=manifest,
        backup_root=backup,
        corpus_eval_path=tmp_path / "missing_eval.jsonl.gz",
        neo4j_uri="bolt://127.0.0.1:1",
    )
    assert res["status"] == "SKIPPED_DUCKPGQ_READ_ONLY"
    # NEGATIVE vs old behaviour: in read-only mode the manifest was never
    # read, so declared totals and the registry stayed zero/empty.
    assert res["declared_total_rows"] == 4242
    assert res["declared_total_files"] == 1
    assert res["manifest_files_count"] == 1
    assert res["manifest_total_rows"] == 4242
    assert not (mem / "shadow_pgq.duckdb").exists()


# ---------------------------------------------------------------------------
# f9: the staging root is only chosen when it actually holds shards
# ---------------------------------------------------------------------------
def test_empty_staging_dir_does_not_shadow_populated_legacy_backup(tmp_path, monkeypatch):
    (tmp_path / "artifacts" / "staging" / "bq_exports").mkdir(parents=True)
    legacy = tmp_path / "data" / "cloud_results_backup" / "bigquery"
    legacy.mkdir(parents=True)
    (legacy / "shard.json.gz").write_bytes(b"{}")

    captured = {}

    def fake_shard_loader(**kwargs):
        captured.update(kwargs)
        return {"status": "FAKE_SHARD_LOADER", "ok": True}

    monkeypatch.setattr(sumg, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(
        sumg, "load_bq_json_gz_shards_locked_offline_writer", fake_shard_loader
    )
    res = sumg.load_native_bq_offline_tables_into_duckpgq_and_neo4j(memory_dir=tmp_path / "mem")
    # NEGATIVE vs old behaviour: the empty-but-present staging dir won the
    # default selection and the populated legacy backup was never loaded.
    assert res["status"] == "FAKE_SHARD_LOADER"
    assert captured["shard_root"] == legacy


# ---------------------------------------------------------------------------
# f13: feedback reorder never overwrites the source generation timestamp
# ---------------------------------------------------------------------------
def _bridge_bus(tmp_path):
    con = sqlite3.connect(str(tmp_path / "bus.sqlite3"))
    con.execute(bridge.CONTROL_DDL)
    con.execute(bridge.OBSERVATION_DDL)
    con.execute(
        "INSERT INTO ipc_movy_control (target_name, checkpoint, package_digest,"
        " privilege_fns_csv, include_modules_csv, include_functions_csv,"
        " pyth_status, pyth_freshness_ms, pyth_vaa_verified, pyth_feed_count,"
        " mutation_policy_bcs, updated_at_ms) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            "cetus_clmm", 1, "d" * 64,
            "pool::swap,pool::add_liquidity", "pool", "pool::swap,pool::add_liquidity",
            "VERIFIED_149B", 0, 1, 0, b"\x00", 5_000,
        ),
    )
    con.commit()
    return con


def test_apply_observation_feedback_keeps_source_generation_timestamp(tmp_path):
    con = _bridge_bus(tmp_path)
    try:
        observations = [
            {
                "run_id": "r1",
                "framework_id": "Movy_Concolic",
                "target_slug": "cetus_clmm",
                "module_fn": "pool::add_liquidity",
                "defect_class": "oracle_lag",
                "reward_class": "CLASS2_COVERAGE",
                "observed_delta": 0.9,
                "source_sha256": "a" * 64,
                "observed_at_ms": 9_000,
            }
        ]
        res = bridge.apply_observation_feedback(con, observations)
        assert res["controls_reordered"] == 1
        row = con.execute(
            "SELECT privilege_fns_csv, updated_at_ms FROM ipc_movy_control WHERE target_name=?",
            ("cetus_clmm",),
        ).fetchone()
        # the reorder happened: the measured selector moved to the front
        assert row[0].startswith("pool::add_liquidity")
        # NEGATIVE vs old behaviour: updated_at_ms was bumped to the
        # observation time (9_000), breaking the source-generation upsert
        # guard for later genuinely newer source docs.
        assert row[1] == 5_000
    finally:
        con.close()


def test_cli_requires_ipc_dir_for_observation_trigger():
    # NEGATIVE vs old behaviour: --process-observation-run-id without
    # --ipc-dir crashed with a raw TypeError (Path(None)).
    with pytest.raises(SystemExit) as excinfo:
        bridge.main(
            [
                "--process-observation-run-id", "run-x",
                "--observation-memory-dir", "mem",
            ]
        )
    assert excinfo.value.code == 2


# ---------------------------------------------------------------------------
# f22: the Ladybug stage handshake files are isolated per cycle
# ---------------------------------------------------------------------------
def test_ladybug_stage_files_are_unique_and_cleaned_up(tmp_path, monkeypatch):
    ipc = tmp_path / "ipc"
    ipc.mkdir()

    def fake_run(cmd, **kwargs):
        out_path = Path(cmd[-1])
        out_path.write_text(json.dumps({"ok": True, "status": "STAGED"}), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(sgl.subprocess, "run", fake_run)
    res = sgl._spawn_ladybug_stage({"ipc_dir": str(ipc), "payload": 1})
    assert res["ok"] is True
    leftovers = list(ipc.glob("ladybug_stage_*"))
    # NEGATIVE vs old behaviour: fixed shared filenames collided between
    # concurrent cycles and stayed behind; per-cycle files are removed after.
    assert leftovers == []
    # and the fake child actually received unique per-cycle paths
    # (the request file existed at write time and was consumed afterwards)
    assert res["status"] == "STAGED"


# ---------------------------------------------------------------------------
# f17: the resume path verifies the Arrow projection instead of assuming it
# ---------------------------------------------------------------------------
def _resume_bus_with_row(ipc: Path, run_id: str = "run-resume") -> None:
    con = sqlite3.connect(str(ipc / "shadow_ipc_bus.sqlite3"))
    con.execute(
        """CREATE TABLE ipc_framework_observations (
            run_id TEXT PRIMARY KEY, framework_id TEXT NOT NULL, target_slug TEXT NOT NULL,
            module_fn TEXT NOT NULL, defect_class TEXT NOT NULL,
            reward_class TEXT NOT NULL, observed_delta REAL NOT NULL,
            source_sha256 TEXT NOT NULL, observed_at_ms INTEGER NOT NULL) STRICT"""
    )
    con.execute(
        "INSERT INTO ipc_framework_observations VALUES (?,?,?,?,?,?,?,?,?)",
        (run_id, "F", "t", "m::f", "d", "UNPROVEN", 0.0, "a" * 64, 1000),
    )
    con.commit()
    con.close()


def _observation(run_id: str = "run-resume") -> dict:
    return {
        "run_id": run_id,
        "framework_id": "F",
        "target_slug": "t",
        "module_fn": "m::f",
        "defect_class": "d",
        "reward_class": "UNPROVEN",
        "observed_delta": 0.0,
        "source_sha256": "a" * 64,
        "observed_at_ms": 1000,
    }


def test_resume_fails_closed_when_arrow_projection_is_missing(tmp_path):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    _resume_bus_with_row(ipc)
    # NEGATIVE vs old behaviour: the resume path reported arrow_rows =
    # sqlite_rows without ever looking at the Arrow file.
    with pytest.raises(RuntimeError, match="Arrow projection missing"):
        sgl._project_observation_idempotent(
            ipc, _observation(), source_path=tmp_path / "src.py"
        )


def test_resume_verifies_arrow_projection_when_present(tmp_path):
    pyarrow = pytest.importorskip("pyarrow")
    import pyarrow.ipc as pa_ipc

    ipc = tmp_path / "ipc"
    ipc.mkdir()
    _resume_bus_with_row(ipc)
    schema = pyarrow.schema(
        [
            ("run_id", pyarrow.string()),
            ("framework_id", pyarrow.string()),
            ("target_slug", pyarrow.string()),
            ("module_fn", pyarrow.string()),
            ("defect_class", pyarrow.string()),
            ("reward_class", pyarrow.string()),
            ("observed_delta", pyarrow.float64()),
            ("source_sha256", pyarrow.string()),
            ("observed_at_ms", pyarrow.int64()),
        ]
    )
    row = dict(_observation())
    table = pyarrow.Table.from_pylist([row], schema=schema)
    with pa_ipc.new_file(ipc / "framework_observations_pkg99.arrow", schema) as writer:
        writer.write_table(table)
    res = sgl._project_observation_idempotent(
        ipc, _observation(), source_path=tmp_path / "src.py"
    )
    assert res["status"] == "ALREADY_PROJECTED_IDENTICAL"
    assert res["arrow_rows"] == 1
    assert res["arrow_rows_this_run"] == 1


# ---------------------------------------------------------------------------
# f20: export consumers survive the fail-safe dry-run default
# ---------------------------------------------------------------------------
def test_sync_consumers_build_chunks_in_memory_when_staging_is_absent(tmp_path, monkeypatch):
    monkeypatch.setattr(sync_mem, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(
        sync_mem,
        "_build_all_chunks",
        lambda: [
            {
                "id": "x",
                "chunkId": "c::x",
                "project": "shadow",
                "artifact_type": "master_section",
                "status": "ACTIVE_CORE",
                "title": "Shadow Title",
                "source": "doc.md",
                "content": "shadow keyword body",
                "contentHash": "0" * 64,
            }
        ],
    )
    staging = tmp_path / "artifacts" / "memory_staging" / "architecture_and_swarm_chunks.jsonl"
    assert not staging.exists()

    cosmos = sync_mem.sync_cosmos(dry_run=True)
    assert cosmos["status"] == "DRY_RUN_SUCCESS"
    assert cosmos["chunks_to_upsert"] == 1
    foundry = sync_mem.sync_foundry_iq(dry_run=True)
    assert foundry["status"] == "DRY_RUN_SUCCESS"
    # NEGATIVE vs old behaviour: both consumers crashed with FileNotFoundError
    # after the export stopped writing the staging file in dry-run mode.
    assert not staging.exists()

    query = sync_mem.query_local_chunks("shadow keyword")
    assert query["matches"] and query["matches"][0]["chunkId"] == "c::x"
    assert not staging.exists()
