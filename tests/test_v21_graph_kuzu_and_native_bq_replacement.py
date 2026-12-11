"""Verification test suite for Track C (Master Plan v21.0 Komponente C):
- Kùzu WAL-Quarantine directory resolution strictly relative to active_wal_res.parent.
- Kùzu reset cleanup deleting ONLY explicit suffixes (.wal, .shadow, .lock) without prefix globs.
- Kùzu main_cli path validation and immediate safe_sqlite_path.is_file() check.
- Native BigQuery Offline Table Replacement into DuckDB/DuckPGQ (74,652 manifest rows, 114 tables, 373,740 eval space).
- Graceful Neo4j Bolt circuit-breaker fallback when offline.
- Non-destructive Arrow IPC parity (kuzu_cpg_projection.arrow & kuzu_l2_w1_w10.arrow) with 0 DB resets (F-28).
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

from edge_memory.kuzu_cpg_engine import (
    KuzuCpgEngine,
    quarantine_torn_kuzu_wal_if_sigsegv,
)
from edge_memory.sync_unified_multi_graph import (
    load_native_bq_offline_tables_into_duckpgq_and_neo4j,
    _validate_neo4j_uri,
    resolve_standalone_bolt_endpoint,
)


def test_kuzu_wal_quarantine_directory_isolated_to_wal_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify quarantine_torn_kuzu_wal_if_sigsegv isolates quarantine strictly inside active_wal_res.parent."""
    monkeypatch.delenv("SHADOW_KUZU_WAL_PROBED", raising=False)

    db_path = tmp_path / "kuzu_test_db"
    db_path.write_bytes(b"KUZU_TEST_DB_DATA")

    wal_path = Path(f"{db_path}.wal")
    wal_bytes = b"CORRUPTED_WAL_HEADER_" + b"\xff" * 512
    wal_path.write_bytes(wal_bytes)

    def fake_subprocess_run(cmd, *args, **kwargs):
        if wal_path.exists():
            return SimpleNamespace(returncode=-11, stdout="", stderr="SIGSEGV native crash")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    res = quarantine_torn_kuzu_wal_if_sigsegv(db_path)
    assert res["wal_present"] is True
    assert res["probed"] is True
    assert res["quarantined"] is True
    quarantined_path = Path(res["quarantined_wal_path"])

    # Must be strictly inside active_wal_res.parent (wal_dir), NOT escaping to tmp_path or root
    assert quarantined_path.is_relative_to(wal_path.parent)
    assert "quarantined" in quarantined_path.name
    assert quarantined_path.is_file()
    assert quarantined_path.read_bytes() == wal_bytes
    assert not wal_path.exists()


def test_kuzu_reset_cleanup_deletes_only_explicit_suffixes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify reset cleanup deletes ONLY explicit suffixes (.wal, .shadow, .lock) and preserves backup directories."""
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "test_kuzu_reset_cleanup_deletes_only_explicit_suffixes")

    db_dir = tmp_path / "test_kuzu_db"
    db_dir.mkdir(parents=True, exist_ok=True)

    # Create files with explicit suffixes in parent directory
    wal_file = tmp_path / f"{db_dir.name}.wal"
    wal_file.write_text("wal data", encoding="utf-8")
    shadow_file = tmp_path / f"{db_dir.name}.shadow"
    shadow_file.write_text("shadow data", encoding="utf-8")
    lock_file = tmp_path / f"{db_dir.name}.lock"
    lock_file.write_text("lock data", encoding="utf-8")

    # Create backup directory that shares name prefix (would be destroyed by prefix glob f"{name}*")
    backup_dir = tmp_path / f"{db_dir.name}_backup"
    backup_dir.mkdir(parents=True, exist_ok=True)
    preserved_backup_file = backup_dir / "precious_knowledge.json"
    preserved_backup_file.write_text('{"backup": true}', encoding="utf-8")

    other_file = tmp_path / f"{db_dir.name}_model_weights.bin"
    other_file.write_bytes(b"\x00\x01\x02")

    # Instantiate engine with reset_existing=True in test environment
    engine = KuzuCpgEngine(db_path=str(db_dir), reset_existing=True)
    try:
        # Explicit suffix files must be cleaned
        assert not wal_file.exists()
        assert not shadow_file.exists()
        assert not lock_file.exists()

        # Backup directory and unmatching files must be preserved!
        assert backup_dir.is_dir()
        assert preserved_backup_file.is_file()
        assert preserved_backup_file.read_text(encoding="utf-8") == '{"backup": true}'
        assert other_file.is_file()
    finally:
        engine.close()


def test_kuzu_main_cli_path_validation_and_missing_sqlite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify main_cli checks safe_sqlite_path.is_file() before opening Kùzu and exits 1 on missing file."""
    from edge_memory.kuzu_cpg_engine import main_cli

    missing_sqlite = tmp_path / "non_existent_knowledge.sqlite"
    test_db = tmp_path / "cli_kuzu_db"

    test_args = [
        "kuzu_cpg_engine.py",
        "--db-path", str(test_db),
        "--ingest-movy-sqlite", str(missing_sqlite),
    ]
    monkeypatch.setattr("sys.argv", test_args)

    # Calling main_cli should exit with code 1 immediately
    with pytest.raises(SystemExit) as exc_info:
        main_cli()
    assert exc_info.value.code == 1

    # Test DB should not have been created/mutated
    assert not (test_db / "active.wal").exists()


def test_native_bq_offline_tables_duckdb_ingestion(tmp_path: Path) -> None:
    """Verify native BigQuery offline manifest and 373k eval space load cleanly into DuckDB views and registry."""
    pytest.importorskip("duckdb")
    duckdb_file = tmp_path / "shadow_pgq.duckdb"

    manifest_path = REPO_ROOT / "data" / "knowledge" / "sui_mainnet_offline_bq_vector_seed_manifest.json"
    backup_root = REPO_ROOT / "data" / "cloud_results_backup" / "bigquery"
    corpus_eval = REPO_ROOT / "data" / "corpus" / "function_defect_eval_space_373740.jsonl.gz"

    if not manifest_path.is_file() or not backup_root.is_dir():
        pytest.skip("Offline BigQuery backup files not present in workspace")

    res = load_native_bq_offline_tables_into_duckpgq_and_neo4j(
        memory_dir=tmp_path,
        manifest_path=manifest_path,
        backup_root=backup_root,
        corpus_eval_path=corpus_eval,
        duckdb_path=duckdb_file,
        load_views=True,
        max_eval_rows=500,  # Bound eval space in test for high speed
    )

    assert res["status"] == "NATIVE_BQ_OFFLINE_TABLES_LOADED"
    assert res["manifest_files_count"] == 114
    assert res["manifest_total_rows"] == 74652
    assert res["declared_total_rows"] == 74652
    assert res["declared_total_files"] == 114
    assert res["views_created_count"] == 114
    assert res["views_failed_count"] == 0
    assert res["eval_space_view_created"] is True
    assert res["eval_space_row_count"] == 500
    assert res["arrow_parity"]["zero_db_resets_preserved"] is True

    # Connect to DuckDB and verify analytical SQL queries directly
    import duckdb
    con = duckdb.connect(str(duckdb_file))
    try:
        # Check registry table
        reg_count = con.execute("SELECT count(1) FROM bq_offline_manifest_registry").fetchone()[0]
        assert reg_count == 114

        total_rows_sum = con.execute("SELECT sum(row_count) FROM bq_offline_manifest_registry").fetchone()[0]
        assert total_rows_sum == 74652

        # Check a specific registered BQ view (e.g. accumulation sequences)
        acc_count = con.execute("SELECT count(1) FROM bq_accumulation_sequences").fetchone()[0]
        assert acc_count == 6

        # Check eval space view
        eval_count = con.execute("SELECT count(1) FROM bq_eval_space_373k").fetchone()[0]
        assert eval_count == 500
    finally:
        con.close()


def test_native_bq_offline_tables_graceful_neo4j_fallback(tmp_path: Path) -> None:
    """Verify loader gracefully degrades when Neo4j is offline without raising any exception."""
    pytest.importorskip("duckdb")
    duckdb_file = tmp_path / "shadow_pgq_fallback.duckdb"

    res = load_native_bq_offline_tables_into_duckpgq_and_neo4j(
        memory_dir=tmp_path,
        duckdb_path=duckdb_file,
        neo4j_uri="bolt://127.0.0.1:29999",  # Unreachable port
        load_views=False,
    )

    assert res["status"] == "NATIVE_BQ_OFFLINE_TABLES_LOADED"
    assert res["neo4j"]["synced"] is False
    assert "FAST_FAIL" in res["neo4j"]["status"] or "OFFLINE" in res["neo4j"]["status"]
    assert res["arrow_parity"]["zero_db_resets_preserved"] is True


def test_arrow_parity_non_destructive_invariant(tmp_path: Path) -> None:
    """Verify Arrow IPC parity inspection respects F-28 zero-DB-reset contract."""
    pytest.importorskip("duckdb")
    res = load_native_bq_offline_tables_into_duckpgq_and_neo4j(
        memory_dir=tmp_path,
        duckdb_path=tmp_path / "shadow_pgq_parity.duckdb",
        load_views=False,
    )
    parity = res["arrow_parity"]
    assert parity["zero_db_resets_preserved"] is True
    # If kuzu_cpg_projection exists anywhere, it must be reported
    if parity["kuzu_cpg_projection_exists"]:
        assert parity["kuzu_cpg_projection_bytes"] > 0
