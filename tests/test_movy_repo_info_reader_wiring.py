"""Isolated reader wiring: no production databases or graph backend access."""
from __future__ import annotations

import hashlib
import os
import sqlite3
from pathlib import Path

import pytest

from scripts import movy_dual_solver_sync_orchestrator as orch
from tests.test_movy_repo_info_graph_adapter import fixture_db


def _isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    runs = tmp_path / "runs"
    runs.mkdir()
    monkeypatch.setattr(orch, "MOVY_RUNS", str(runs))
    monkeypatch.setattr(orch, "MOVY_ANALYSIS_SQLITE", str(tmp_path / "canonical.sqlite3"))
    monkeypatch.setattr(orch, "SHADOW_UNIFIED_SQLITE", str(tmp_path / "unified.sqlite3"))
    monkeypatch.setattr(orch, "KUZU_DIR", str(tmp_path / "absent_kuzu"))
    monkeypatch.setattr(orch, "IS_VM", False)
    monkeypatch.setattr(orch, "read_lockfree_kuzu_summary_and_dual_graph", lambda: {"fresh": False})
    monkeypatch.setattr(orch, "_run_kuzu_isolated_subprocess", lambda *args, **kw: {"ok": False, "mode": "fixture_no_write"})
    monkeypatch.setattr(orch, "_LAST_KUZU_SYNC_HASH", {})
    monkeypatch.setattr("edge_memory.sync_unified_multi_graph.resolve_standalone_bolt_endpoint",
                        lambda *args, **kw: {"reachable": False, "backend": "fixture_no_write"})
    return runs


def _repo(runs: Path) -> Path:
    return fixture_db(runs / "movy_analysis")


def test_valid_repo_info_selected_and_rows_consumed_without_rw_open(monkeypatch, tmp_path):
    repo = _repo(_isolated(monkeypatch, tmp_path))
    before = (hashlib.sha256(repo.read_bytes()).hexdigest(), repo.stat().st_mtime_ns)
    real_connect = sqlite3.connect

    def forbid_rw_repo(database, *args, **kwargs):
        if "repo_info.sqlite3" in str(database):
            assert kwargs.get("uri") is True and "mode=ro" in str(database)
        return real_connect(database, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", forbid_rw_repo)
    assert orch.select_freshest_graph_sqlite_path() == str(repo)
    result = orch.sync_movy_graphs_to_neo4j_and_kuzu()
    assert result["source_sqlite_path"] == str(repo)
    assert (result["contracts"], result["functions"], result["calls"], result["structs"]) == (1, 2, 1, 1)
    assert not result["neo4j_synced"] and not result["kuzu_synced"]
    assert before == (hashlib.sha256(repo.read_bytes()).hexdigest(), repo.stat().st_mtime_ns)
    assert not any(key in result for key in ("finding", "e2", "verified_finding"))


def test_invalid_repo_info_fails_closed_without_publish(monkeypatch, tmp_path):
    repo = _repo(_isolated(monkeypatch, tmp_path))
    with sqlite3.connect(repo) as conn:
        conn.execute("DROP TABLE function_call")
    before = repo.read_bytes(), repo.stat().st_mtime_ns
    assert orch.select_freshest_graph_sqlite_path() is None
    assert orch.sync_movy_graphs_to_neo4j_and_kuzu() == {"status": "SKIPPED"}
    assert (repo.read_bytes(), repo.stat().st_mtime_ns) == before


def test_canonical_fallback_and_deterministic_freshness(monkeypatch, tmp_path):
    runs = _isolated(monkeypatch, tmp_path)
    repo = _repo(runs)
    canonical = Path(orch.MOVY_ANALYSIS_SQLITE)
    # Canonical fixtures have the five graph reader projections; no schema migration.
    with sqlite3.connect(canonical) as conn:
        conn.executescript("""
            CREATE TABLE contract(id INTEGER, name TEXT, relative_file_path TEXT);
            CREATE TABLE function(id INTEGER, name TEXT, args TEXT, relative_file_path TEXT);
            CREATE TABLE function_call(lhs_id INTEGER, rhs_id INTEGER);
            CREATE TABLE move_struct(id INTEGER, contract_id INTEGER, name TEXT, generic_params TEXT, fields TEXT);
            CREATE TABLE contract_functions(contract_id INTEGER, function_id INTEGER);
            INSERT INTO contract VALUES(1, 'canonical', 'canonical.move');
            INSERT INTO function VALUES(2, 'f', '', 'canonical.move');
        """)
    now = max(repo.stat().st_mtime_ns, canonical.stat().st_mtime_ns)
    os.utime(canonical, ns=(now + 1_000_000_000, now + 1_000_000_000))
    assert orch.select_freshest_graph_sqlite_path() == str(canonical)
    result = orch.sync_movy_graphs_to_neo4j_and_kuzu()
    assert result["source_sqlite_path"] == str(canonical)
    assert result["contracts"] == 1 and result["calls"] == 0
    os.utime(repo, ns=(now + 2_000_000_000, now + 2_000_000_000))
    assert orch.select_freshest_graph_sqlite_path() == str(repo)
    with sqlite3.connect(repo) as conn:
        conn.execute("DROP TABLE function_call")
    assert orch.select_freshest_graph_sqlite_path() == str(canonical)


def test_selection_to_sync_corruption_rejected(monkeypatch, tmp_path):
    repo = _repo(_isolated(monkeypatch, tmp_path))
    monkeypatch.setattr(orch, "select_freshest_graph_sqlite_path", lambda: str(repo))
    with sqlite3.connect(repo) as conn:
        conn.execute("DROP TABLE contract_functions")
    assert orch.sync_movy_graphs_to_neo4j_and_kuzu() == {
        "status": "SKIPPED", "reason": "invalid_repo_info_snapshot"
    }


def test_repo_generation_invalidates_kuzu_skip_with_same_size_and_mtime(monkeypatch, tmp_path):
    repo = _repo(_isolated(monkeypatch, tmp_path))
    sync_calls = []

    def stub_sync(*args, **kwargs):
        sync_calls.append(args)
        return {"ok": True, "ingest_stats": {"mode": "fixture_no_write"}}

    monkeypatch.setattr(orch, "_run_kuzu_isolated_subprocess", stub_sync)
    orch.sync_movy_graphs_to_neo4j_and_kuzu()
    original_stat = repo.stat()
    with sqlite3.connect(repo) as conn:
        conn.execute("UPDATE function SET name='renamed_fun' WHERE id=12")
    assert repo.stat().st_size == original_stat.st_size
    os.utime(repo, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
    orch.sync_movy_graphs_to_neo4j_and_kuzu()
    assert len(sync_calls) == 2
