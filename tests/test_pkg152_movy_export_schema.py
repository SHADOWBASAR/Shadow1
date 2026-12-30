"""PKG-152 Movy export index repair; all SQLite writes stay in tmp_path."""
from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts import movy_dual_solver_sync_orchestrator as orch
from scripts.ops.movy_repo_info_graph_adapter import (
    RepoInfoSchemaError,
    read_repo_info_graph_facts,
)
from tests.test_movy_repo_info_graph_adapter import fixture_db

ORIGINAL_INDEXES = (
    "ix_function_call_lhs_id",
    "ix_function_call_rhs_id",
    "ix_move_struct_contract_id",
    "ix_contract_functions_contract_id",
    "ix_contract_functions_function_id",
)
EXPECTED_INDEXES = (
    ("idx_shadow_function_call_lhs_id", "function_call", "lhs_id"),
    ("idx_shadow_function_call_rhs_id", "function_call", "rhs_id"),
    ("idx_shadow_move_struct_contract_id", "move_struct", "contract_id"),
    ("idx_shadow_contract_functions_contract_id", "contract_functions", "contract_id"),
    ("idx_shadow_contract_functions_function_id", "contract_functions", "function_id"),
)
GENERATION_NAME = "pkg_20261225T204351Z.sqlite3"


def _without_indexes(tmp_path: Path) -> Path:
    db = fixture_db(tmp_path)
    with closing(sqlite3.connect(db)) as conn:
        for index_name in ORIGINAL_INDEXES:
            conn.execute(f"DROP INDEX IF EXISTS {index_name}")
        conn.commit()
    return db


def _schema(db: Path) -> list[tuple]:
    with closing(sqlite3.connect(db)) as conn:
        return conn.execute(
            "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
        ).fetchall()


def _export_argv(db: Path, package: Path) -> list[str]:
    return [
        "movy",
        "analysis",
        "export-repo-info",
        "--package",
        str(package),
        "--database-url",
        f"sqlite://{db}?mode=rwc",
    ]


def test_indexes_repair_real_schema_and_are_idempotent(tmp_path: Path) -> None:
    db = _without_indexes(tmp_path)
    with pytest.raises(RepoInfoSchemaError, match="missing indexed columns"):
        read_repo_info_graph_facts(db)

    expected_names = [name for name, _table, _column in EXPECTED_INDEXES]
    assert orch._ensure_movy_export_indexes(str(db)) == expected_names
    facts = read_repo_info_graph_facts(db)
    assert facts.counts == {
        "contract": 1,
        "function": 2,
        "function_call": 1,
        "move_struct": 1,
        "contract_functions": 2,
    }

    assert orch._ensure_movy_export_indexes(str(db)) == expected_names
    assert read_repo_info_graph_facts(db) == facts
    with closing(sqlite3.connect(db)) as conn:
        for index_name, table, column in EXPECTED_INDEXES:
            columns = conn.execute(f"PRAGMA index_info('{index_name}')").fetchall()
            assert [row[2] for row in columns] == [column]
            stored = conn.execute(
                "SELECT tbl_name FROM sqlite_master WHERE type='index' AND name=?",
                (index_name,),
            ).fetchone()
            assert stored == (table,)


def test_empty_export_still_fails_closed_after_indexes(tmp_path: Path) -> None:
    db = _without_indexes(tmp_path)
    with closing(sqlite3.connect(db)) as conn:
        for table in (
            "function_call",
            "move_struct",
            "contract_functions",
            "function",
            "contract",
        ):
            conn.execute(f"DELETE FROM {table}")
        conn.commit()

    orch._ensure_movy_export_indexes(str(db))
    with pytest.raises(RepoInfoSchemaError, match="empty call graph"):
        read_repo_info_graph_facts(db)


def test_missing_tables_are_not_synthesized(tmp_path: Path) -> None:
    db = tmp_path / "partial.sqlite3"
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("CREATE TABLE unrelated(id INTEGER PRIMARY KEY)")
        conn.commit()
    before = _schema(db)

    assert orch._ensure_movy_export_indexes(str(db)) == []
    with pytest.raises(RepoInfoSchemaError, match="missing RepoDatabase tables"):
        read_repo_info_graph_facts(db)
    assert _schema(db) == before


def test_wrong_columns_fail_closed_without_schema_changes(tmp_path: Path) -> None:
    db = _without_indexes(tmp_path)
    with closing(sqlite3.connect(db)) as conn:
        conn.executescript("""
            DROP TABLE function_call;
            CREATE TABLE function_call(
                id INTEGER PRIMARY KEY, wrong_lhs INTEGER NOT NULL, wrong_rhs INTEGER NOT NULL);
            DROP TABLE move_struct;
            CREATE TABLE move_struct(id INTEGER PRIMARY KEY, wrong_contract INTEGER NOT NULL);
            DROP TABLE contract_functions;
            CREATE TABLE contract_functions(
                id INTEGER PRIMARY KEY, wrong_contract INTEGER NOT NULL,
                wrong_function INTEGER NOT NULL);
        """)
        conn.commit()
    before = _schema(db)

    assert orch._ensure_movy_export_indexes(str(db)) == []
    with pytest.raises(RepoInfoSchemaError, match="function_call: missing columns"):
        read_repo_info_graph_facts(db)
    assert _schema(db) == before
    assert not any(name.startswith("idx_shadow_") for _type, name, _table, _sql in before)


def test_export_handler_repairs_indexes_before_validation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db = _without_indexes(tmp_path / "analysis")
    generation = db.with_name(GENERATION_NAME)
    db.rename(generation)
    monkeypatch.setenv("SHADOW_MOVY_ANALYSIS_DIR", str(generation.parent))
    persist = Mock(return_value=True)
    prune = Mock()
    monkeypatch.setattr(orch, "_persist_export_generation_registry_row", persist)
    monkeypatch.setattr(orch, "_prune_rotated_movy_export_dbs", prune)

    assert orch._finalize_successful_movy_export(
        "pkg", _export_argv(generation, tmp_path / "pkg")
    ) is True
    assert read_repo_info_graph_facts(generation).counts["function_call"] == 1
    persist.assert_called_once()
    prune.assert_called_once()


def test_path_escape_is_rejected_before_index_creation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    db = _without_indexes(tmp_path / "outside")
    generation = db.with_name(GENERATION_NAME)
    db.rename(generation)
    monkeypatch.setenv("SHADOW_MOVY_ANALYSIS_DIR", str(analysis_dir))
    ensure = Mock()
    monkeypatch.setattr(orch, "_ensure_movy_export_indexes", ensure)

    assert orch._finalize_successful_movy_export(
        "pkg", _export_argv(generation, tmp_path / "pkg")
    ) is False
    ensure.assert_not_called()
    assert not any(name.startswith("idx_shadow_") for _type, name, _table, _sql in _schema(generation))


def test_symlink_is_rejected_before_index_creation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db = _without_indexes(tmp_path / "analysis")
    target = db.with_name("target.sqlite3")
    db.rename(target)
    link = target.with_name(GENERATION_NAME)
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable without platform privilege")
    monkeypatch.setenv("SHADOW_MOVY_ANALYSIS_DIR", str(target.parent))
    ensure = Mock()
    monkeypatch.setattr(orch, "_ensure_movy_export_indexes", ensure)

    assert orch._finalize_successful_movy_export(
        "pkg", _export_argv(link, tmp_path / "pkg")
    ) is False
    ensure.assert_not_called()
    assert not any(name.startswith("idx_shadow_") for _type, name, _table, _sql in _schema(target))


def test_graph_sqlite_fallback_checks_repo_roots_then_persistent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env_root = tmp_path / "configured-repo"
    module_root = tmp_path / "module-repo"
    relative = "data/memory/movy_analysis.sqlite3"
    env_db = env_root / relative
    module_db = module_root / relative
    persistent = tmp_path / "persistent" / "movy_analysis.sqlite3"
    resolved = tmp_path / "staging" / "resolved.sqlite3"
    for path in (env_db, module_db, persistent):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture")
    monkeypatch.setenv("SHADOW_REPO_ROOT", str(env_root))
    monkeypatch.setattr(orch, "_CANDIDATE_WORKSPACE", module_root)

    assert orch._resolve_graph_sqlite_path(str(resolved), relative, str(persistent)) == str(env_db)
    env_db.unlink()
    assert orch._resolve_graph_sqlite_path(str(resolved), relative, str(persistent)) == str(module_db)
    module_db.unlink()
    assert orch._resolve_graph_sqlite_path(str(resolved), relative, str(persistent)) == str(persistent)
    persistent.unlink()
    monkeypatch.setattr(orch, "IS_VM", True)
    assert orch._resolve_graph_sqlite_path(str(resolved), relative, str(persistent)) == str(persistent)
    monkeypatch.setattr(orch, "IS_VM", False)
    assert orch._resolve_graph_sqlite_path(str(resolved), relative, str(persistent)) == str(resolved)


def test_parallel_index_paths_never_create_duplicate_indexes(tmp_path: Path) -> None:
    db = _without_indexes(tmp_path)
    assert orch._materialize_export_reader_contract_indexes(str(db)) is True
    assert orch._ensure_movy_export_indexes(str(db)) == [name for name, _table, _column in EXPECTED_INDEXES]
    with closing(sqlite3.connect(db)) as conn:
        for table, column in ((t, c) for _name, t, c in EXPECTED_INDEXES):
            matching = []
            for row in conn.execute(f"PRAGMA index_list({table})").fetchall():
                name = row[1]
                columns = [r[2] for r in conn.execute(f"PRAGMA index_info('{name}')").fetchall()]
                if columns == [column]:
                    matching.append(name)
            assert len(matching) == 1, (table, column, matching)
