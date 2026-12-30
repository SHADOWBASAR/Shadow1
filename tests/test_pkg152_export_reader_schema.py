"""PKG-152 T2: real-writer export schema vs. reader contract; honest trace-tx digests.

Evidence base: docs/reports/2026-12-25-pkg148b-vm2-nonfuzz-readback.json documents
"EXPORT_VALIDATION_FAILED: function_call missing indexed columns lhs_id,rhs_id" for a
real Exit-0 `movy analysis export-repo-info` generation on VM2 (73 modules, 587
functions, 1243 call edges, 117 structs, 508 function-metadata rows).

The fixtures replicate what knowdit-repo-model 0.6.0 RepoDatabase::init_schema() +
write_repo_info() ACTUALLY write: the five graph-reader tables with their FK
constraints, the two real COMPOUND UNIQUE indexes, and real row shapes from movy's
export_call_graph / export_package_structure walkers -- including the documented root
cause: NO single-column indexes on function_call.{lhs_id,rhs_id},
contract_functions.{contract_id,function_id} or move_struct.contract_id, because
sea-orm's create_table_from_entity never emits CREATE INDEX for #[sea_orm(indexed)]
columns and init_schema's hand-built indexes are compound ones.

Proven here: (1) the pre-fix reader rejection of a real-writer snapshot, (2) the
orchestrator's additive index materialization lets real Exit-0 exports validate,
certificate and rotate WITHOUT touching any row or the canonical generation digest,
(3) fail-closed behavior is fully preserved, and (4) resolve_movy_trace_tx_digest
only ever returns real digest sources (validated operator override, live public
Sui-GraphQL fetch, or a cache row written by that fetch) or an honest None -- never a
fabricated digest.

Test-only: no production path, shared DB/graph store, VM, service or PTB file is
touched; every file written here lives inside pytest's tmp_path.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.ops import movy_repo_info_graph_adapter as adapter  # noqa: E402

ORCHESTRATOR_PATH = ROOT / "scripts" / "movy_dual_solver_sync_orchestrator.py"
READER_CONTRACT_INDEX_COLUMNS = sorted(
    (table, column)
    for table, columns in adapter.INDEXED_COLUMNS.items()
    for column in columns
)

# --- real knowdit-repo-model 0.6.0 writer shapes (crate src/db/*.rs) ----------------

LENDING_MODULE_ID = "0x9d6d2c0d0f8e5e2a7b4c1e8f3a6d9c2b5e8f1a4d::lending_market"
PRICE_MODULE_ID = "0x1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b::price_info"
LENDING_SOURCE_PATH = "suilend/sources/lending_market.move"
# movy export_call_graph.rs::synthetic_relative_path for external callees.
EXTERNAL_MODULE_PATH = "external/0x1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b_price_info.move"

REAL_WRITER_DDL = """
CREATE TABLE contract (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    relative_file_path TEXT NOT NULL,
    start_line INTEGER NOT NULL,
    start_column INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    end_column INTEGER NOT NULL,
    content TEXT NOT NULL,
    description TEXT
);
CREATE TABLE function (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    args TEXT NOT NULL,
    relative_file_path TEXT NOT NULL,
    start_line INTEGER NOT NULL,
    start_column INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    end_column INTEGER NOT NULL,
    content TEXT,
    description TEXT
);
CREATE TABLE function_call (
    id INTEGER PRIMARY KEY,
    lhs_id INTEGER NOT NULL,
    rhs_id INTEGER NOT NULL,
    description TEXT,
    FOREIGN KEY (lhs_id) REFERENCES function (id),
    FOREIGN KEY (rhs_id) REFERENCES function (id)
);
CREATE TABLE move_struct (
    id INTEGER PRIMARY KEY,
    contract_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    generic_params TEXT NOT NULL,
    fields TEXT NOT NULL,
    FOREIGN KEY (contract_id) REFERENCES contract (id)
);
CREATE TABLE contract_functions (
    id INTEGER PRIMARY KEY,
    contract_id INTEGER NOT NULL,
    function_id INTEGER NOT NULL,
    FOREIGN KEY (contract_id) REFERENCES contract (id),
    FOREIGN KEY (function_id) REFERENCES function (id)
);
CREATE TABLE move_struct_ability (
    id INTEGER PRIMARY KEY,
    struct_id INTEGER NOT NULL,
    ability TEXT NOT NULL,
    FOREIGN KEY (struct_id) REFERENCES move_struct (id)
);
CREATE TABLE move_function_metadata (
    function_id INTEGER PRIMARY KEY,
    visibility TEXT NOT NULL,
    is_entry BOOLEAN NOT NULL,
    generic_params TEXT NOT NULL,
    FOREIGN KEY (function_id) REFERENCES function (id)
);
CREATE UNIQUE INDEX ux_move_struct_contract_name ON move_struct (contract_id, name);
CREATE UNIQUE INDEX ux_move_struct_ability_struct_ability
    ON move_struct_ability (struct_id, ability);
"""

# Row shapes follow the real writers: contract.name is the canonical module id
# (export_call_graph.rs::canonical_module_id), function rows carry plain names with
# rendered ABI parameter lists and placeholder locations, function_call.description
# holds rendered type arguments, and the move tables mirror the serde JSON of
# MoveStruct / MoveFunctionMetadata (repo.rs::write_call_graph / write_package_structure).
CONTRACT_ROWS = [
    (1, LENDING_MODULE_ID, LENDING_SOURCE_PATH, 1, 0, 1, 0, "", None),
    (2, PRICE_MODULE_ID, EXTERNAL_MODULE_PATH, 1, 0, 1, 0, "",
     "external module referenced from Move call graph"),
]
FUNCTION_ROWS = [
    (1, "deposit", "Coin<SUI>, u64", LENDING_SOURCE_PATH, 1, 0, 1, 0, None,
     "public fun deposit(Coin<SUI>, u64)"),
    (2, "withdraw", "u64, &mut LendingMarket", LENDING_SOURCE_PATH, 1, 0, 1, 0, None,
     "public fun withdraw(u64, &mut LendingMarket): Coin<SUI>"),
    (3, "accrue_interest", "", LENDING_SOURCE_PATH, 1, 0, 1, 0, None,
     "public(package) fun accrue_interest()"),
    (4, "fresh_price_info", "u64, u64", EXTERNAL_MODULE_PATH, 1, 0, 1, 0, None,
     "external function referenced from Move bytecode"),
]
FUNCTION_CALL_ROWS = [
    (1, 1, 2, None),
    (2, 1, 4, "type_args=<0x2::sui::SUI>"),
    (3, 2, 3, None),
]
MOVE_STRUCT_ROWS = [
    (1, 1, "Obligation",
     json.dumps([{"name": "CoinType", "constraints": ["copy", "drop", "store"],
                  "phantom": True}]),
     json.dumps([{"name": "cash", "type_repr": "Balance<SUI>"},
                 {"name": "collateral", "type_repr": "Table<address,Obligation>"}])),
    (2, 1, "DepositReceipt", "[]",
     json.dumps([{"name": "amount", "type_repr": "u64"},
                 {"name": "epoch", "type_repr": "u64"}])),
]
MOVE_STRUCT_ABILITY_ROWS = [
    (1, 1, "key"), (2, 1, "store"),
    (3, 2, "copy"), (4, 2, "drop"), (5, 2, "store"),
]
CONTRACT_FUNCTIONS_ROWS = [(1, 1, 1), (2, 1, 2), (3, 1, 3), (4, 2, 4)]
MOVE_FUNCTION_METADATA_ROWS = [
    (1, "Public", 1, "[]"), (2, "Public", 1, "[]"),
    (3, "PublicPackage", 0, "[]"), (4, "Public", 0, "[]"),
]
ALL_WRITER_TABLES = (
    "contract", "function", "function_call", "move_struct", "contract_functions",
    "move_struct_ability", "move_function_metadata",
)


@pytest.fixture
def orchestrator(monkeypatch):
    """Fresh orchestrator module instance with a captured log (no production writes)."""
    spec = importlib.util.spec_from_file_location(
        "pkg152_orchestrator_under_test", ORCHESTRATOR_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "log", Mock())
    return module


def build_real_writer_export_db(db_path: Path, *, with_reader_indexes: bool = False) -> Path:
    """One faithful knowdit-repo-model 0.6.0 export generation at `db_path`.

    Mirrors RepoDatabase::init_schema() + write_repo_info() output for the graph-reader
    tables: FK constraints and the two real compound UNIQUE indexes are present, and
    -- the documented PKG-152 root cause -- NO single-column reader-contract indexes
    exist (sea-orm's create_table_from_entity emits no CREATE INDEX for
    #[sea_orm(indexed)] columns).  `with_reader_indexes=True` additionally pre-creates
    the reader-contract index set, modeling a post-PKG-152 materialized generation.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript(REAL_WRITER_DDL)
        conn.executemany("INSERT INTO contract VALUES (?,?,?,?,?,?,?,?,?)", CONTRACT_ROWS)
        conn.executemany("INSERT INTO function VALUES (?,?,?,?,?,?,?,?,?,?)", FUNCTION_ROWS)
        conn.executemany("INSERT INTO function_call VALUES (?,?,?,?)", FUNCTION_CALL_ROWS)
        conn.executemany("INSERT INTO move_struct VALUES (?,?,?,?,?)", MOVE_STRUCT_ROWS)
        conn.executemany(
            "INSERT INTO contract_functions VALUES (?,?,?)", CONTRACT_FUNCTIONS_ROWS
        )
        conn.executemany(
            "INSERT INTO move_struct_ability VALUES (?,?,?)", MOVE_STRUCT_ABILITY_ROWS
        )
        conn.executemany(
            "INSERT INTO move_function_metadata VALUES (?,?,?,?)",
            MOVE_FUNCTION_METADATA_ROWS,
        )
        if with_reader_indexes:
            for table, column in READER_CONTRACT_INDEX_COLUMNS:
                conn.execute(
                    f"CREATE INDEX IF NOT EXISTS ix_{table}_{column} ON {table} ({column})"
                )
        conn.commit()
    return db_path


def single_column_indexed_columns(db_path: Path, table: str) -> set[str]:
    """The single-column indexes of one table (compound indexes are not counted)."""
    with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)) as conn:
        indexed: set[str] = set()
        for index_row in conn.execute(f"PRAGMA index_list({table})").fetchall():
            index_name = str(index_row[1]).replace("'", "''")
            columns = [
                row[2]
                for row in conn.execute(f"PRAGMA index_info('{index_name}')").fetchall()
            ]
            if len(columns) == 1:
                indexed.add(columns[0])
        return indexed


def snapshot_all_tables(db_path: Path) -> dict[str, list[tuple]]:
    with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)) as conn:
        return {
            table: conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
            for table in ALL_WRITER_TABLES
        }


def export_argv(package_dir: Path, db_path: Path) -> list[str]:
    return [
        "/usr/local/bin/movy", "analysis", "export-repo-info",
        "--package", str(package_dir),
        "--database-url", f"sqlite://{db_path}?mode=rwc",
    ]


def _now_ms() -> int:
    return int(time.time() * 1000)


def test_pkg152_real_writer_export_rejected_by_reader_before_materialization(tmp_path):
    """The documented PKG-148B readback failure, reproduced against the real schema.

    A faithful writer snapshot (FKs and compound indexes included, single-column
    reader-contract indexes absent) is rejected with exactly the evidenced error --
    and adding ONLY the two function_call indexes is insufficient: move_struct (and
    then contract_functions) fail next, so the full declared index set is required.
    """
    db = build_real_writer_export_db(tmp_path / "suilend_20260101T000000Z.sqlite3")
    with pytest.raises(
        adapter.RepoInfoSchemaError,
        match=r"function_call: missing indexed columns \['lhs_id', 'rhs_id'\]",
    ):
        adapter.read_repo_info_graph_facts(db)
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("CREATE INDEX ix_function_call_lhs_id ON function_call (lhs_id)")
        conn.execute("CREATE INDEX ix_function_call_rhs_id ON function_call (rhs_id)")
        conn.commit()
    with pytest.raises(
        adapter.RepoInfoSchemaError,
        match=r"move_struct: missing indexed columns \['contract_id'\]",
    ):
        adapter.read_repo_info_graph_facts(db)


def test_pkg152_export_finalize_materializes_reader_contract_and_certificates(
    orchestrator, monkeypatch, tmp_path
):
    """Exit-0 finalize now passes the reader contract, certificate included.

    _finalize_successful_movy_export materializes exactly the reader-contract index
    set on the orchestrator-owned generation, keeps the writer's own compound
    indexes, changes not a single row, persists the VALIDATED certificate with the
    adapter's canonical generation digest, and reports no validation failure.
    """
    analysis_dir = tmp_path / "movy_analysis"
    analysis_dir.mkdir()
    package_dir = tmp_path / "move_targets" / "suilend"
    package_dir.mkdir(parents=True)
    monkeypatch.setattr(
        orchestrator, "_movy_per_package_analysis_dir", lambda: str(analysis_dir)
    )
    db = build_real_writer_export_db(analysis_dir / "suilend_20260101T000000Z.sqlite3")
    before = snapshot_all_tables(db)

    assert orchestrator._finalize_successful_movy_export(
        "analysis_export_repo_info", export_argv(package_dir, db)
    ) is True

    # Per-column coverage is the contract: every reader-contract column of every
    # table carries a single-column index after the finalize pass.
    for table, columns in adapter.INDEXED_COLUMNS.items():
        assert single_column_indexed_columns(db, table) == set(columns)
    with closing(sqlite3.connect(f"file:{db}?mode=ro", uri=True)) as conn:
        index_names = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index'"
                " AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
    expected_index_names = {
        "ux_move_struct_contract_name",
        "ux_move_struct_ability_struct_ability",
        "ix_function_call_lhs_id",
        "ix_function_call_rhs_id",
        "ix_move_struct_contract_id",
        "ix_contract_functions_contract_id",
        "ix_contract_functions_function_id",
    }
    # The writer's compound indexes plus this fix's reader-contract set are present.
    # (A parallel PKG-152 pass materializes the same columns under idx_shadow_* names
    # in the same finalize; names are not contractual -- the per-column coverage
    # asserted above is -- so additional single-column indexes are accepted.)
    assert expected_index_names <= index_names
    assert snapshot_all_tables(db) == before

    gate_key = orchestrator._export_gate_key(str(db))
    assert gate_key in orchestrator._load_validated_export_gate_keys()
    registry_path = orchestrator._export_generation_registry_path()
    with closing(sqlite3.connect(f"file:{registry_path}?mode=ro", uri=True)) as conn:
        row = conn.execute(
            "SELECT status, source_generation, package_stem FROM"
            " movy_export_generation_certificate WHERE gate_key = ?",
            (gate_key,),
        ).fetchone()
    assert row == (
        "VALIDATED",
        adapter.read_repo_info_graph_facts(db).source_generation,
        "suilend",
    )
    logs = " ".join(str(call) for call in orchestrator.log.call_args_list)
    assert "EXPORT_VALIDATION_FAILED" not in logs
    assert "EXPORT_INDEX_MATERIALIZE" not in logs


def test_pkg152_export_index_materialization_is_digest_neutral_and_idempotent(
    orchestrator, tmp_path
):
    """Index DDL is invisible to the canonical generation digest (no fake identity).

    The adapter's selected-row digest is identical (a) before/after materialization,
    (b) versus a twin generation that carried the indexes from the start, and
    (c) after dropping and re-materializing the index set; a second run is a no-op.
    A snapshot missing a contract table is never "fixed" into validity.
    """
    writer_db = build_real_writer_export_db(tmp_path / "writer.sqlite3")
    twin_db = build_real_writer_export_db(
        tmp_path / "twin.sqlite3", with_reader_indexes=True
    )

    with pytest.raises(adapter.RepoInfoSchemaError, match="missing indexed columns"):
        adapter.read_repo_info_graph_facts(writer_db)
    assert orchestrator._materialize_export_reader_contract_indexes(str(writer_db)) is True
    generation = adapter.read_repo_info_graph_facts(writer_db).source_generation
    assert generation == adapter.read_repo_info_graph_facts(twin_db).source_generation

    assert orchestrator._materialize_export_reader_contract_indexes(str(writer_db)) is True
    assert adapter.read_repo_info_graph_facts(writer_db).source_generation == generation
    with closing(sqlite3.connect(writer_db)) as conn:
        for table, column in READER_CONTRACT_INDEX_COLUMNS:
            conn.execute(f"DROP INDEX IF EXISTS ix_{table}_{column}")
        conn.commit()
    with pytest.raises(adapter.RepoInfoSchemaError, match="missing indexed columns"):
        adapter.read_repo_info_graph_facts(writer_db)
    assert orchestrator._materialize_export_reader_contract_indexes(str(writer_db)) is True
    assert adapter.read_repo_info_graph_facts(writer_db).source_generation == generation

    with closing(sqlite3.connect(writer_db)) as conn:
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("DROP TABLE move_struct")
        conn.commit()
    assert orchestrator._materialize_export_reader_contract_indexes(str(writer_db)) is False
    with pytest.raises(adapter.RepoInfoSchemaError, match="missing RepoDatabase tables"):
        adapter.read_repo_info_graph_facts(writer_db)


def test_pkg152_export_reader_contract_holds_for_real_export_rows(orchestrator, tmp_path):
    """Real export rows survive the full reader projection and package-scoped mapping.

    The adapter returns the exact positional reader rows (function_call as (lhs, rhs)
    endpoint pairs ordered by id), the package-scoped mapping produces stable
    movy-pkg keys and suilend::<module>::<fn> function names, no reference is
    orphaned, and the merge keeps every count.
    """
    db = build_real_writer_export_db(tmp_path / "suilend_20260101T000000Z.sqlite3")
    assert orchestrator._materialize_export_reader_contract_indexes(str(db)) is True
    facts = adapter.read_repo_info_graph_facts(db)
    assert facts.counts == {
        "contract": 2, "function": 4, "function_call": 3,
        "move_struct": 2, "contract_functions": 4,
    }
    rows = facts.reader_rows()
    assert rows["contract"] == [
        (1, LENDING_MODULE_ID, LENDING_SOURCE_PATH),
        (2, PRICE_MODULE_ID, EXTERNAL_MODULE_PATH),
    ]
    assert rows["function_call"] == [(1, 2), (1, 4), (2, 3)]
    assert rows["contract_functions"] == [(1, 1), (1, 2), (1, 3), (2, 4)]

    scoped = orchestrator._package_scoped_repo_info_rows(facts, "suilend")
    assert scoped["contract"][0][0] == "movy-pkg:suilend:contract:1"
    assert scoped["function"][0][0] == "movy-pkg:suilend:function:1"
    assert scoped["function"][0][1] == f"suilend::{LENDING_MODULE_ID}::deposit#movy-1@suilend"
    assert scoped["function_call"] == [
        ("movy-pkg:suilend:function:1", "movy-pkg:suilend:function:2"),
        ("movy-pkg:suilend:function:1", "movy-pkg:suilend:function:4"),
        ("movy-pkg:suilend:function:2", "movy-pkg:suilend:function:3"),
    ]
    assert orchestrator._graph_reference_error(scoped) is None
    merged = orchestrator._merge_graph_reader_rows([scoped])
    assert {table: len(values) for table, values in merged.items()} == facts.counts


def test_pkg152_export_validation_stays_fail_closed_on_garbage_and_missing_paths(
    orchestrator, monkeypatch, tmp_path
):
    """The materialization step never fabricates validation success.

    A garbage generation still fails EXPORT_VALIDATION_FAILED against the REAL
    adapter with no certificate and byte-identical content; the helper never creates
    an absent file and never follows a symlink.
    """
    analysis_dir = tmp_path / "movy_analysis"
    analysis_dir.mkdir()
    package_dir = tmp_path / "suilend"
    package_dir.mkdir()
    monkeypatch.setattr(
        orchestrator, "_movy_per_package_analysis_dir", lambda: str(analysis_dir)
    )
    garbage = analysis_dir / "suilend_20260101T000000Z.sqlite3"
    garbage.write_bytes(b"truncated export")
    before = garbage.read_bytes()

    assert orchestrator._finalize_successful_movy_export(
        "analysis_export_repo_info", export_argv(package_dir, garbage)
    ) is False
    assert garbage.read_bytes() == before
    logs = " ".join(str(call) for call in orchestrator.log.call_args_list)
    assert "EXPORT_VALIDATION_FAILED" in logs
    assert (
        orchestrator._export_gate_key(str(garbage))
        not in orchestrator._load_validated_export_gate_keys()
    )

    absent = tmp_path / "absent.sqlite3"
    assert orchestrator._materialize_export_reader_contract_indexes(str(absent)) is False
    assert not absent.exists()
    link = tmp_path / "link.sqlite3"
    try:
        os.symlink(str(garbage), link)
    except (OSError, NotImplementedError):
        link = None
    if link is not None:
        assert orchestrator._materialize_export_reader_contract_indexes(str(link)) is False


def test_pkg152_export_pruning_enabled_after_reader_contract_repair(
    orchestrator, monkeypatch, tmp_path
):
    """Rotation is re-enabled for validated generations and withheld on failure.

    With keep=1, a validated real-writer generation rotates its older predecessor
    away (the readback's disabled pruning); an invalid newest generation never prunes
    the certified fallback.
    """
    analysis_dir = tmp_path / "movy_analysis"
    analysis_dir.mkdir()
    package_dir = tmp_path / "suilend"
    package_dir.mkdir()
    monkeypatch.setattr(
        orchestrator, "_movy_per_package_analysis_dir", lambda: str(analysis_dir)
    )
    monkeypatch.setenv("SHADOW_MOVY_EXPORT_KEEP_PER_TARGET", "1")
    old = build_real_writer_export_db(analysis_dir / "suilend_20260101T000000Z.sqlite3")
    current = build_real_writer_export_db(analysis_dir / "suilend_20260102T000000Z.sqlite3")
    os.utime(old, (1000.0, 1000.0))
    os.utime(current, (2000.0, 2000.0))

    assert orchestrator._finalize_successful_movy_export(
        "analysis_export_repo_info", export_argv(package_dir, current)
    ) is True
    assert current.is_file() and not old.exists()

    fallback = analysis_dir / "suilend_20260103T000000Z.sqlite3"
    fallback.write_bytes(b"truncated export")
    assert orchestrator._finalize_successful_movy_export(
        "analysis_export_repo_info", export_argv(package_dir, fallback)
    ) is False
    assert current.is_file() and fallback.is_file()


def test_pkg152_trace_tx_digest_sources_real_never_fabricated(
    orchestrator, monkeypatch, tmp_path
):
    """resolve_movy_trace_tx_digest only returns real sources or an honest None.

    Audited sources: a format-validated operator override, a live public
    Sui-GraphQL fetch (the ONLY writer of the cache), or a stale-but-real cached
    digest.  A fabricated-format cache digest is rejected, a failed fetch writes no
    cache row, the TTL boundary decides fresh vs. refetch, and absence returns None.
    """
    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir()
    cache_path = ipc_dir / "movy_trace_tx_digest_cache.json"
    monkeypatch.delenv("SHADOW_MOVY_TRACE_TX", raising=False)
    monkeypatch.delenv("SHADOW_MOVY_TRACE_TX_TTL_SECS", raising=False)

    digest_re = orchestrator._TRACE_TX_DIGEST_RE
    # The only accepted alphabet is base58 without 0/I/O/l, length 40..50
    # (a real Sui mainnet digest is 43-44 chars).
    for valid_length in (20, 22, 25):
        assert digest_re.fullmatch("9A" * valid_length)
    for fabricated in ("0" * 44, "I" * 44, "O" * 44, "l" * 44, "9A" * 19, "9A" * 26,
                       "", "not-a-real-digest"):
        assert not digest_re.fullmatch(fabricated)

    # Synthetic format-valid stand-in for a digest returned by the LIVE fetch; the
    # resolver is never trusted to invent one itself.
    live_digest = "9A" * 22
    fetch_calls = []

    def failing_fetch(timeout_s=8.0):
        fetch_calls.append(timeout_s)
        return None

    def live_fetch(timeout_s=8.0):
        fetch_calls.append(timeout_s)
        return live_digest

    # No override, no cache, failing live source: honest None, and no cache row is
    # ever written for a failure (a fabricated digest cannot enter the cache).
    monkeypatch.setattr(
        orchestrator, "_fetch_latest_mainnet_tx_digest_via_graphql", failing_fetch
    )
    assert orchestrator.resolve_movy_trace_tx_digest(ipc_dir=str(ipc_dir)) is None
    assert not cache_path.exists()

    # A cached digest that does not match the real digest format is rejected.
    cache_path.write_text(
        json.dumps({"digest": "0" * 44, "resolved_at_ms": _now_ms()}), encoding="utf-8"
    )
    assert orchestrator.resolve_movy_trace_tx_digest(ipc_dir=str(ipc_dir)) is None

    # A stale-but-real cache wins over a failed live fetch (absence never fabricates).
    cache_path.write_text(
        json.dumps({"digest": live_digest, "resolved_at_ms": 1}), encoding="utf-8"
    )
    assert orchestrator.resolve_movy_trace_tx_digest(ipc_dir=str(ipc_dir)) == live_digest

    # A FRESH cache is served without any live fetch.
    monkeypatch.setattr(
        orchestrator, "_fetch_latest_mainnet_tx_digest_via_graphql", live_fetch
    )
    cache_path.write_text(
        json.dumps({"digest": live_digest, "resolved_at_ms": _now_ms()}), encoding="utf-8"
    )
    calls_before = len(fetch_calls)
    assert orchestrator.resolve_movy_trace_tx_digest(ipc_dir=str(ipc_dir)) == live_digest
    assert len(fetch_calls) == calls_before

    # TTL boundary (default 3600s): a 3700s-old row is stale and triggers a refetch.
    stale_ms = _now_ms() - 3_700_000
    cache_path.write_text(
        json.dumps({"digest": live_digest, "resolved_at_ms": stale_ms}), encoding="utf-8"
    )
    calls_before = len(fetch_calls)
    assert orchestrator.resolve_movy_trace_tx_digest(ipc_dir=str(ipc_dir)) == live_digest
    assert len(fetch_calls) == calls_before + 1
    # The same row is fresh under an extended 7200s TTL: no fetch.
    monkeypatch.setenv("SHADOW_MOVY_TRACE_TX_TTL_SECS", "7200")
    cache_path.write_text(
        json.dumps({"digest": live_digest, "resolved_at_ms": stale_ms}), encoding="utf-8"
    )
    calls_before = len(fetch_calls)
    assert orchestrator.resolve_movy_trace_tx_digest(ipc_dir=str(ipc_dir)) == live_digest
    assert len(fetch_calls) == calls_before
    monkeypatch.delenv("SHADOW_MOVY_TRACE_TX_TTL_SECS", raising=False)

    # The cache written by a successful live fetch is exactly the fetched digest.
    cache_path.unlink()
    assert orchestrator.resolve_movy_trace_tx_digest(ipc_dir=str(ipc_dir)) == live_digest
    cached = json.loads(cache_path.read_text(encoding="utf-8"))
    assert cached["digest"] == live_digest
    assert cached["source"] == "public_sui_graphql"

    # A format-VALID operator override wins without any fetch; an invalid one is
    # ignored and falls through to the real sources.
    monkeypatch.setenv("SHADOW_MOVY_TRACE_TX", live_digest)
    calls_before = len(fetch_calls)
    assert orchestrator.resolve_movy_trace_tx_digest(ipc_dir=str(ipc_dir)) == live_digest
    assert len(fetch_calls) == calls_before
    monkeypatch.setenv("SHADOW_MOVY_TRACE_TX", "0" * 44)
    assert orchestrator.resolve_movy_trace_tx_digest(ipc_dir=str(ipc_dir)) == live_digest
