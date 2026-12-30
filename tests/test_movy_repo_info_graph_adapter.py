"""Isolated knowdit-repo-model 0.6.0 graph-reader adapter regressions."""
from __future__ import annotations

import hashlib
import importlib.util
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "movy_repo_info_graph_adapter", ROOT / "scripts/ops/movy_repo_info_graph_adapter.py")
assert SPEC and SPEC.loader
import sys
module = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = module
SPEC.loader.exec_module(module)
read = module.read_repo_info_graph_facts
SchemaError = module.RepoInfoSchemaError


def fixture_db(tmp_path: Path) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db = tmp_path / "repo_info.sqlite3"
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript("""
            CREATE TABLE contract(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
                relative_file_path TEXT NOT NULL, start_line INTEGER NOT NULL,
                start_column INTEGER NOT NULL, end_line INTEGER NOT NULL,
                end_column INTEGER NOT NULL, content TEXT NOT NULL, description TEXT);
            CREATE TABLE function(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
                args TEXT NOT NULL, relative_file_path TEXT NOT NULL,
                start_line INTEGER NOT NULL, start_column INTEGER NOT NULL,
                end_line INTEGER NOT NULL, end_column INTEGER NOT NULL,
                content TEXT, description TEXT);
            CREATE TABLE function_call(id INTEGER PRIMARY KEY, lhs_id INTEGER NOT NULL,
                rhs_id INTEGER NOT NULL, description TEXT,
                FOREIGN KEY(lhs_id) REFERENCES function(id),
                FOREIGN KEY(rhs_id) REFERENCES function(id));
            CREATE TABLE move_struct(id INTEGER PRIMARY KEY, contract_id INTEGER NOT NULL,
                name TEXT NOT NULL, generic_params TEXT NOT NULL, fields TEXT NOT NULL,
                FOREIGN KEY(contract_id) REFERENCES contract(id));
            CREATE TABLE contract_functions(id INTEGER PRIMARY KEY,
                contract_id INTEGER NOT NULL, function_id INTEGER NOT NULL,
                FOREIGN KEY(contract_id) REFERENCES contract(id),
                FOREIGN KEY(function_id) REFERENCES function(id));
            CREATE INDEX ix_function_call_lhs_id ON function_call(lhs_id);
            CREATE INDEX ix_function_call_rhs_id ON function_call(rhs_id);
            CREATE INDEX ix_move_struct_contract_id ON move_struct(contract_id);
            CREATE INDEX ix_contract_functions_contract_id ON contract_functions(contract_id);
            CREATE INDEX ix_contract_functions_function_id ON contract_functions(function_id);
            INSERT INTO contract VALUES(5, '0x1::vault', 'sources/vault.move',
                1, 1, 50, 1, 'module source', NULL);
            INSERT INTO function VALUES(12, 'withdraw', 'coin: Coin<SUI>', 'sources/vault.move',
                20, 1, 30, 1, 'fun source', NULL);
            INSERT INTO function VALUES(9, 'entry_withdraw', '', 'sources/vault.move',
                10, 1, 19, 1, 'entry source', NULL);
            INSERT INTO contract_functions VALUES(2, 5, 12);
            INSERT INTO contract_functions VALUES(1, 5, 9);
            INSERT INTO function_call VALUES(7, 9, 12, 'syntactic call, not exploit');
            INSERT INTO move_struct VALUES(4, 5, 'Vault', '[]',
                '[{"name":"balance","type_repr":"u64"}]');
        """)
        conn.commit()
    return db


def test_real_reader_projection_and_generation_no_source_write(tmp_path: Path) -> None:
    db = fixture_db(tmp_path)
    before = db.read_bytes()
    stat = db.stat()
    facts = read(db)
    rows = facts.reader_rows()
    assert rows == {
        "contract": [(5, "0x1::vault", "sources/vault.move")],
        "function": [(9, "entry_withdraw", "", "sources/vault.move"),
                     (12, "withdraw", "coin: Coin<SUI>", "sources/vault.move")],
        "function_call": [(9, 12)],
        "move_struct": [(4, 5, "Vault", "[]", '[{"name":"balance","type_repr":"u64"}]')],
        "contract_functions": [(5, 9), (5, 12)],
    }
    assert facts.counts == {k: len(v) for k, v in rows.items()}
    assert facts.source_generation == f"knowdit-repo-model-0.6.0:{facts.source_sha256}"
    assert facts == read(db)
    assert db.read_bytes() == before and db.stat().st_mtime_ns == stat.st_mtime_ns
    assert any("no live graph publication" in item for item in facts.unsupported)
    assert not hasattr(facts, "verified_finding")


def test_source_generation_changes_on_actual_row_change(tmp_path: Path) -> None:
    db = fixture_db(tmp_path)
    original = read(db)
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE function SET args=? WHERE id=12", ("amount: u64",))
    changed = read(db)
    assert changed.source_sha256 != original.source_sha256
    assert changed.reader_rows()["function"][1][2] == "amount: u64"


@pytest.mark.parametrize("sql, reason", [
    ("DROP TABLE function_call", "missing RepoDatabase tables"),
    ("ALTER TABLE contract RENAME COLUMN relative_file_path TO file", "missing columns"),
    ("DELETE FROM contract", "empty call graph"),
    ("DELETE FROM function", "empty call graph"),
    ("DELETE FROM contract_functions WHERE function_id=12", "function without"),
    ("UPDATE function_call SET rhs_id=999", "orphaned endpoint"),
    ("UPDATE move_struct SET contract_id=999", "orphaned contract"),
    ("UPDATE move_struct SET fields='not-json'", "invalid JSON"),
])
def test_partial_or_corrupt_exports_fail_closed(tmp_path: Path, sql: str, reason: str) -> None:
    db = fixture_db(tmp_path)
    with sqlite3.connect(db) as conn:
        conn.execute(sql)
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    with pytest.raises(SchemaError, match=reason):
        read(db)
    assert hashlib.sha256(db.read_bytes()).hexdigest() == before


def test_empty_database_and_missing_source_do_not_create_tables(tmp_path: Path) -> None:
    db = tmp_path / "empty.sqlite3"
    sqlite3.connect(db).close()
    before = db.read_bytes()
    with pytest.raises(SchemaError, match="missing RepoDatabase tables"):
        read(db)
    assert db.read_bytes() == before
    with pytest.raises(FileNotFoundError):
        read(tmp_path / "missing.sqlite3")
    assert not (tmp_path / "missing.sqlite3").exists()


def test_same_names_wrong_types_rejected(tmp_path: Path) -> None:
    db = fixture_db(tmp_path)
    with sqlite3.connect(db) as conn:
        conn.executescript("DROP TABLE function_call; CREATE TABLE function_call("
                           "id TEXT, lhs_id TEXT, rhs_id TEXT);")
    with pytest.raises(SchemaError, match="expected INTEGER"):
        read(db)


def test_constraintless_lookalike_schema_rejected(tmp_path: Path) -> None:
    db = fixture_db(tmp_path)
    with sqlite3.connect(db) as conn:
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.executescript("""
            DROP TABLE function_call;
            CREATE TABLE function_call(id INTEGER, lhs_id INTEGER, rhs_id INTEGER);
            INSERT INTO function_call VALUES(7, 9, 12);
        """)
    with pytest.raises(SchemaError, match="NOT NULL|primary key"):
        read(db)


def test_wrong_foreign_key_and_missing_index_rejected(tmp_path: Path) -> None:
    db = fixture_db(tmp_path)
    with sqlite3.connect(db) as conn:
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.executescript("""
            DROP TABLE function_call;
            CREATE TABLE function_call(id INTEGER PRIMARY KEY, lhs_id INTEGER NOT NULL,
                rhs_id INTEGER NOT NULL,
                FOREIGN KEY(lhs_id) REFERENCES contract(id),
                FOREIGN KEY(rhs_id) REFERENCES function(id));
            CREATE INDEX ix_function_call_lhs_id ON function_call(lhs_id);
            CREATE INDEX ix_function_call_rhs_id ON function_call(rhs_id);
            INSERT INTO function_call VALUES(7, 9, 12);
        """)
    with pytest.raises(SchemaError, match="foreign keys do not match"):
        read(db)
    db = fixture_db(tmp_path / "second")
    with sqlite3.connect(db) as conn:
        conn.execute("DROP INDEX ix_move_struct_contract_id")
    with pytest.raises(SchemaError, match="missing indexed columns"):
        read(db)


@pytest.mark.parametrize("table,column", [
    ("contract", "id"), ("function", "id"), ("function_call", "lhs_id"),
    ("function_call", "rhs_id"), ("move_struct", "contract_id"),
    ("contract_functions", "function_id"),
])
def test_ids_and_references_must_fit_rust_i32(tmp_path: Path, table: str, column: str) -> None:
    db = fixture_db(tmp_path)
    with sqlite3.connect(db) as conn:
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute(f"UPDATE {table} SET {column}=2147483648 "
                     f"WHERE rowid=(SELECT min(rowid) FROM {table})")
    with pytest.raises(SchemaError, match="1..=2147483647"):
        read(db)


def test_committed_wal_rows_are_read_without_main_database_write(tmp_path: Path) -> None:
    db = fixture_db(tmp_path)
    writer = sqlite3.connect(db)
    try:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower() == "wal"
        # Keep WAL mode active and add a committed row not checkpointed into main.
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("UPDATE function SET args='from committed WAL' WHERE id=12")
        writer.commit()
        main_before = db.read_bytes()
        assert db.with_name(db.name + "-wal").exists()
        facts = read(db)
        assert facts.reader_rows()["function"][1][2] == "from committed WAL"
        assert db.read_bytes() == main_before
    finally:
        writer.close()


def test_connection_is_closed_for_windows_cleanup(tmp_path: Path) -> None:
    db = fixture_db(tmp_path)
    read(db)
    moved = tmp_path / "moved.sqlite3"
    db.replace(moved)
    assert moved.is_file() and not db.exists()
    moved.replace(db)


def test_symlink_source_fails_closed_when_supported(tmp_path: Path) -> None:
    db = fixture_db(tmp_path)
    link = tmp_path / "repo-link.sqlite3"
    try:
        os.symlink(db, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable without platform privilege")
    with pytest.raises(SchemaError, match="not a symlink"):
        read(link)


def test_syntactic_call_is_not_exploit_evidence(tmp_path: Path) -> None:
    facts = read(fixture_db(tmp_path))
    assert facts.reader_rows()["function_call"] == [(9, 12)]
    assert not any("verified" in key or "finding" in key for key in facts.reader_rows())
    assert any("anti-FP" in warning for warning in facts.unsupported)
