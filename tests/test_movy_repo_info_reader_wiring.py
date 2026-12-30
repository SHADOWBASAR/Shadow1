"""Isolated reader wiring: no production databases or graph backend access."""
from __future__ import annotations

import hashlib
import os
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import movy_dual_solver_sync_orchestrator as orch
from tests.test_movy_repo_info_graph_adapter import fixture_db


def _isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    runs = tmp_path / "runs"
    runs.mkdir()
    monkeypatch.setattr(orch, "BASE_DIR", str(tmp_path))
    monkeypatch.delenv("SHADOW_MOVY_ANALYSIS_DIR", raising=False)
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


def _writer_repo(tmp_path: Path, filename: str = "alpha-0123456789ab.sqlite3") -> Path:
    export_dir = tmp_path / "data" / "memory" / "movy_analysis"
    repo = fixture_db(export_dir)
    writer_path = export_dir / filename
    repo.rename(writer_path)
    return writer_path


def test_valid_writer_repo_info_selected_and_rows_consumed_without_rw_open(monkeypatch, tmp_path):
    _isolated(monkeypatch, tmp_path)
    repo = _writer_repo(tmp_path)
    before = (hashlib.sha256(repo.read_bytes()).hexdigest(), repo.stat().st_mtime_ns)
    real_connect = sqlite3.connect

    def forbid_rw_repo(database, *args, **kwargs):
        if str(repo) in str(database):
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


def test_missing_writer_repo_info_fails_closed_without_publish(monkeypatch, tmp_path):
    _isolated(monkeypatch, tmp_path)
    assert not (tmp_path / "data" / "memory" / "movy_analysis").exists()
    assert orch.select_freshest_graph_sqlite_path() is None
    assert orch.sync_movy_graphs_to_neo4j_and_kuzu() == {"status": "SKIPPED"}


def test_writer_package_discovery_is_deterministic_and_validates_freshness(monkeypatch, tmp_path):
    _isolated(monkeypatch, tmp_path)
    alpha = _writer_repo(tmp_path)
    beta = _writer_repo(tmp_path, "beta-fedcba987654.sqlite3")
    export_dir = alpha.parent
    Path(f"{export_dir / 'orphan.sqlite3'}-wal").write_bytes(b"orphan wal")
    Path(f"{export_dir / 'orphan.sqlite3'}-shm").write_bytes(b"orphan shm")
    (export_dir / "directory.sqlite3").mkdir()
    symlink = export_dir / "link.sqlite3"
    try:
        symlink.symlink_to(alpha)
    except OSError:
        symlink = None

    expected = sorted(str(path.resolve()) for path in (alpha, beta))
    assert orch._discover_per_package_repo_info_paths() == expected
    monkeypatch.setenv("SHADOW_MOVY_ANALYSIS_DIR", str(export_dir))
    assert orch._discover_per_package_repo_info_paths() == expected
    if symlink is not None:
        assert str(symlink) not in expected

    shared_mtime = max(alpha.stat().st_mtime_ns, beta.stat().st_mtime_ns) + 1_000_000_000
    os.utime(alpha, ns=(shared_mtime, shared_mtime))
    os.utime(beta, ns=(shared_mtime, shared_mtime))
    assert orch.select_freshest_graph_sqlite_path() == str(alpha)
    os.utime(beta, ns=(shared_mtime + 1_000_000_000, shared_mtime + 1_000_000_000))
    assert orch.select_freshest_graph_sqlite_path() == str(beta)
    with sqlite3.connect(beta) as conn:
        conn.execute("DROP TABLE function_call")
    assert orch.select_freshest_graph_sqlite_path() == str(alpha)
    fallback = orch.sync_movy_graphs_to_neo4j_and_kuzu()
    assert fallback["source_sqlite_paths"] == [str(alpha.resolve())]
    assert (fallback["contracts"], fallback["functions"], fallback["calls"], fallback["structs"]) == (1, 2, 1, 1)


def test_multi_package_sync_scopes_ids_generations_and_idempotency(monkeypatch, tmp_path):
    _isolated(monkeypatch, tmp_path)
    monkeypatch.setenv("SHADOW_ENABLE_LEGACY_KUZU_WRITES", "1")
    alpha = _writer_repo(tmp_path)
    beta = _writer_repo(tmp_path, "beta-fedcba987654.sqlite3")
    for path in (alpha, beta):
        with sqlite3.connect(path) as conn:
            conn.execute(
                "UPDATE function SET args=? WHERE id=12",
                ("pool: &mut Pool, cap: &AdminCap, oracle: &Clock",),
            )
    with sqlite3.connect(beta) as conn:
        conn.execute("UPDATE function SET name='0x1::vault::' || name")
    kuzu_dir = tmp_path / "data" / "memory" / "kuzu_db"
    kuzu_dir.mkdir(parents=True)
    (kuzu_dir / "placeholder").write_bytes(b"synthetic")
    monkeypatch.setattr(orch, "KUZU_DIR", str(kuzu_dir))
    monkeypatch.setattr(orch, "_probe_kuzu_readonly_counts", lambda _path: {"ok": True})
    monkeypatch.setattr(
        orch,
        "read_lockfree_kuzu_summary_and_dual_graph",
        lambda: {
            "fresh": True,
            "summary_path": "synthetic-summary",
            "nodes": 999,
            "edges": 999,
            "w_hits": 0,
            "dual_graph_present": True,
            "dual_graph_nodes": 1,
            "dual_graph_edges": 1,
        },
    )
    kuzu_calls = []

    def stub_kuzu(operation, payload, timeout_secs):
        kuzu_calls.append((operation, payload))
        return {"ok": True, "ingest_stats": {"mode": "fixture_sync"}}

    monkeypatch.setattr(orch, "_run_kuzu_isolated_subprocess", stub_kuzu)
    neo4j_calls = []

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def run(self, query, params=None):
            neo4j_calls.append((query, params))
            return SimpleNamespace(single=lambda: {"total": 0})

        def execute_write(self, work):
            # PKG-148 CR4 contract migration to the new transaction API: the
            # package-scoped CALLS replacement (DELETE + MERGE) now runs inside ONE
            # execute_write transaction.  The fake session doubles as the
            # transaction object, so work(self) records the identical statement
            # sequence through run and every assertion below keeps holding (no
            # production weakening, no lost old CALLS edges).
            return work(self)

    class FakeDriver:
        def session(self):
            return FakeSession()

        def close(self):
            return None

    driver = FakeDriver()
    monkeypatch.setattr(
        "edge_memory.sync_unified_multi_graph.resolve_standalone_bolt_endpoint",
        lambda *args, **kwargs: {"reachable": True, "uri": "bolt://synthetic", "backend": "fixture_no_write"},
    )
    monkeypatch.setitem(
        sys.modules,
        "neo4j",
        SimpleNamespace(GraphDatabase=SimpleNamespace(driver=lambda *args, **kwargs: driver)),
    )

    first = orch.sync_movy_graphs_to_neo4j_and_kuzu()
    expected_paths = sorted(str(path.resolve()) for path in (alpha, beta))
    assert first["source_sqlite_paths"] == expected_paths
    assert first["source_sqlite_path"] == expected_paths[0]
    assert (first["contracts"], first["functions"], first["calls"], first["structs"]) == (2, 4, 2, 2)
    assert first["neo4j_synced"] and first["kuzu_synced"]
    assert first["kuzu_stats"]["mode"] == "fixture_sync"
    assert first["source_generation"] == first["kuzu_stats"]["sync_hash"]
    assert len(kuzu_calls) == 1

    def neo4j_batch(marker):
        return next(params["batch"] for query, params in neo4j_calls if marker in query)

    contract_batch = neo4j_batch("MERGE (m:ContractModule")
    function_batch = neo4j_batch("MERGE (fn:MoveFunction")
    contract_function_batch = neo4j_batch("MERGE (m)-[:CONTAINS_FUNCTION]")
    call_batch = neo4j_batch("MERGE (f1)-[:CALLS]")
    struct_batch = neo4j_batch("MERGE (st:MoveStruct")
    contract_ids = {row["id"] for row in contract_batch}
    function_ids = {row["id"] for row in function_batch}
    assert len(contract_ids) == len({row["name"] for row in contract_batch}) == 2
    assert len(function_ids) == len({row["name"] for row in function_batch}) == 4
    assert {row["name"].split("::", 1)[0] for row in contract_batch} == {alpha.stem, beta.stem}
    assert len(contract_function_batch) == 4
    assert all(row["cid"] in contract_ids and row["fid"] in function_ids for row in contract_function_batch)
    assert all(row["caller"] in function_ids and row["callee"] in function_ids for row in call_batch)
    assert len({row["id"] for row in struct_batch}) == 2
    assert all(row["cid"] in contract_ids for row in struct_batch)
    kuzu_payload = kuzu_calls[0][1]
    kuzu_function_names = {row[1] for row in kuzu_payload["functions"]}
    assert kuzu_function_names == {
        f"{package}::0x1::vault::{function}#movy-{local_id}@{package}"
        for package in (alpha.stem, beta.stem)
        for function, local_id in (("entry_withdraw", 9), ("withdraw", 12))
    }
    assert all(caller in kuzu_function_names and callee in kuzu_function_names for caller, callee in kuzu_payload["calls"])

    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine

    query_capture = []

    class CaptureConnection:
        def execute(self, query, params=None):
            query_capture.append((query, params))
            return SimpleNamespace()

    real_engine = KuzuCpgEngine.__new__(KuzuCpgEngine)
    real_engine.conn = CaptureConnection()
    ingest_stats = real_engine._ingest_movy_repo_graph_unlocked(
        contracts=kuzu_payload["contracts"],
        functions=kuzu_payload["functions"],
        calls=kuzu_payload["calls"],
        structs=kuzu_payload["structs"],
        skry_edges=[],
    )
    assert ingest_stats["functions_ingested"] == 4
    assert ingest_stats["calls_ingested"] == 2
    assert ingest_stats["structs_ingested"] == 2
    function_node_ids = [
        params["id"]
        for query, params in query_capture
        if "MERGE (fn:FunctionNode {id: $id})" in query and params and "id" in params
    ]
    assert len(set(function_node_ids)) == 8  # four full IDs plus four package-bound aliases
    alpha_ids = {node_id for node_id in function_node_ids if node_id.endswith(f"@{alpha.stem}")}
    beta_ids = {node_id for node_id in function_node_ids if node_id.endswith(f"@{beta.stem}")}
    assert len(alpha_ids) == len(beta_ids) == 4
    assert alpha_ids.isdisjoint(beta_ids)

    contract_mod_ids = {
        params["id"]
        for query, params in query_capture
        if "MERGE (c:ContractNode" in query and params and "id" in params
    }
    movy_function_mod_ids = {
        params["mod_id"]
        for query, params in query_capture
        if "MERGE (mf:MovyFunctionNode" in query and params and "mod_id" in params
    }
    expected_mod_ids = {f"MOD-{alpha.stem}::0x1::vault", f"MOD-{beta.stem}::0x1::vault"}
    assert movy_function_mod_ids == contract_mod_ids == expected_mod_ids
    expected_struct_modules = {f"{alpha.stem}::0x1::vault", f"{beta.stem}::0x1::vault"}
    assert {row[1] for row in kuzu_payload["structs"]} == expected_struct_modules
    struct_rows = [
        params
        for query, params in query_capture
        if "MERGE (sn:StructNode" in query and params
    ]
    assert len(struct_rows) == 2
    assert {params["mod"] for params in struct_rows} == expected_struct_modules
    assert len({params["id"] for params in struct_rows}) == 2
    for params in struct_rows:
        assert params["id"].startswith(f"STRUCT-{params['mod']}::")
        assert "movy-pkg:" not in params["id"]
        assert "movy-pkg:" not in params["mod"]
    assert all(
        "movy-pkg:" not in edge[0] and "movy-pkg:" not in edge[2]
        for edge in kuzu_payload["skry_edges"]
        if edge[1] == "WRAPS_OBJECT"
    )
    expected_object_ids = {
        object_id
        for package in (alpha.stem, beta.stem)
        for object_id in (
            f"OBJ-SHARED-{package}::0x1::vault",
            f"OBJ-FEED-{package}::0x1::vault-oracle",
            f"OBJ-CAP-{package}::0x1::vault-admin",
        )
    }
    captured_object_ids = {
        params["sid"]
        for query, params in query_capture
        if "MERGE (s:SharedObjectNode" in query and params and "sid" in params
    }
    assert expected_object_ids <= captured_object_ids
    derived_object_targets = {
        edge[2]
        for edge in kuzu_payload["skry_edges"]
        if edge[1] in ("WRITES_SHARED", "READS_FEED", "TAKES_CAP")
    }
    assert expected_object_ids <= derived_object_targets
    for relation, target_template in (
        ("WRITES_SHARED", "OBJ-SHARED-{package}::0x1::vault"),
        ("READS_FEED", "OBJ-FEED-{package}::0x1::vault-oracle"),
        ("TAKES_CAP", "OBJ-CAP-{package}::0x1::vault-admin"),
    ):
        matches = [
            params
            for query, params in query_capture
            if f"MERGE (f)-[r:{relation}]" in query and params
        ]
        assert len(matches) == 2
        for params in matches:
            package = alpha.stem if params["src"].endswith(f"@{alpha.stem}") else beta.stem
            assert params["dst"] == target_template.format(package=package)

    second = orch.sync_movy_graphs_to_neo4j_and_kuzu()
    assert len(kuzu_calls) == 1
    assert second["kuzu_stats"]["mode"] == "skipped_unchanged_hash"
    assert second["source_generation"] == first["source_generation"]

    gamma = _writer_repo(tmp_path, "gamma-001122334455.sqlite3")
    third = orch.sync_movy_graphs_to_neo4j_and_kuzu()
    assert len(kuzu_calls) == 2
    assert third["source_generation"] != first["source_generation"]
    assert (third["contracts"], third["functions"], third["calls"], third["structs"]) == (3, 6, 3, 3)

    original_stat = gamma.stat()
    with sqlite3.connect(gamma) as conn:
        conn.execute("UPDATE function SET name='renamed_fun' WHERE id=12")
    os.utime(gamma, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
    fourth = orch.sync_movy_graphs_to_neo4j_and_kuzu()
    assert len(kuzu_calls) == 3
    assert fourth["source_generation"] != third["source_generation"]


def test_legacy_kuzu_module_and_object_derivation_remains_unchanged():
    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine

    query_capture = []

    class CaptureConnection:
        def execute(self, query, params=None):
            query_capture.append((query, params))
            return SimpleNamespace()

    engine = KuzuCpgEngine.__new__(KuzuCpgEngine)
    engine.conn = CaptureConnection()
    functions = [
        (2, "pool::withdraw", "pool: &mut Pool, cap: &AdminCap, oracle: &Clock", "sources/vault.move")
    ]
    stats = engine._ingest_movy_repo_graph_unlocked(functions=functions)
    assert stats["functions_ingested"] == 1
    assert {
        params["mod_id"]
        for query, params in query_capture
        if "MERGE (mf:MovyFunctionNode" in query and params
    } == {"MOD-pool"}
    expected_objects = {"OBJ-SHARED-pool", "OBJ-FEED-pool-oracle", "OBJ-CAP-pool-admin"}
    assert expected_objects <= {
        params["sid"]
        for query, params in query_capture
        if "MERGE (s:SharedObjectNode" in query and params
    }
    derived = orch._derive_skry_edges_from_sqlite_rows(functions, [])
    assert expected_objects <= {edge[2] for edge in derived}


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


def test_legacy_repo_path_is_not_duplicated_when_override_points_to_legacy_dir(monkeypatch, tmp_path):
    runs = _isolated(monkeypatch, tmp_path)
    repo = _repo(runs)
    monkeypatch.setenv("SHADOW_MOVY_ANALYSIS_DIR", str(repo.parent))
    result = orch.sync_movy_graphs_to_neo4j_and_kuzu()
    assert result["source_sqlite_paths"] == [str(repo)]
    assert (result["contracts"], result["functions"], result["calls"], result["structs"]) == (1, 2, 1, 1)


@pytest.mark.parametrize(
    ("orphan_sql", "reason"),
    [
        ("INSERT INTO function_call VALUES (2, 999)", "orphaned_function_call"),
        ("INSERT INTO contract_functions VALUES (1, 999)", "orphaned_contract_function"),
        ("INSERT INTO move_struct VALUES (3, 999, 'S', '[]', '[]')", "orphaned_struct_contract"),
    ],
)
def test_canonical_orphaned_references_fail_closed_before_graph_writers(
    monkeypatch, tmp_path, orphan_sql, reason
):
    _isolated(monkeypatch, tmp_path)
    canonical = Path(orch.MOVY_ANALYSIS_SQLITE)
    with sqlite3.connect(canonical) as conn:
        conn.executescript(
            """
            CREATE TABLE contract(id INTEGER, name TEXT, relative_file_path TEXT);
            CREATE TABLE function(id INTEGER, name TEXT, args TEXT, relative_file_path TEXT);
            CREATE TABLE function_call(lhs_id INTEGER, rhs_id INTEGER);
            CREATE TABLE move_struct(id INTEGER, contract_id INTEGER, name TEXT, generic_params TEXT, fields TEXT);
            CREATE TABLE contract_functions(contract_id INTEGER, function_id INTEGER);
            INSERT INTO contract VALUES(1, 'canonical', 'canonical.move');
            INSERT INTO function VALUES(2, 'f', '', 'canonical.move');
            INSERT INTO contract_functions VALUES(1, 2);
            """
        )
        conn.execute(orphan_sql)

    driver_calls = []
    kuzu_calls = []

    def record_driver(*args, **kwargs):
        driver_calls.append((args, kwargs))
        raise RuntimeError("writer must not be reached")

    def record_kuzu(*args, **kwargs):
        kuzu_calls.append((args, kwargs))
        return {"ok": True, "ingest_stats": {}}

    monkeypatch.setattr(
        "edge_memory.sync_unified_multi_graph.resolve_standalone_bolt_endpoint",
        lambda *args, **kwargs: {"reachable": True, "uri": "bolt://synthetic", "backend": "fixture_no_write"},
    )
    monkeypatch.setitem(
        sys.modules,
        "neo4j",
        SimpleNamespace(GraphDatabase=SimpleNamespace(driver=record_driver)),
    )
    monkeypatch.setattr(orch, "_run_kuzu_isolated_subprocess", record_kuzu)

    assert orch.sync_movy_graphs_to_neo4j_and_kuzu() == {"status": "SKIPPED", "reason": reason}
    assert driver_calls == []
    assert kuzu_calls == []


@pytest.mark.parametrize(
    ("mapping_case", "reason"),
    [("missing", "missing_function_contract"), ("ambiguous", "ambiguous_function_contract")],
)
def test_function_contract_mapping_fails_closed_before_graph_writers(
    monkeypatch, tmp_path, mapping_case, reason
):
    _isolated(monkeypatch, tmp_path)
    repo = _writer_repo(tmp_path)
    with sqlite3.connect(repo) as conn:
        if mapping_case == "ambiguous":
            conn.execute(
                "INSERT INTO contract VALUES(6, '0x2::other', 'sources/other.move', "
                "1, 1, 50, 1, 'module source', NULL)"
            )
            conn.execute("INSERT INTO contract_functions VALUES(3, 6, 12)")
        else:
            conn.execute("DELETE FROM contract_functions WHERE function_id=12")

    driver_calls = []
    kuzu_calls = []

    def record_driver(*args, **kwargs):
        driver_calls.append((args, kwargs))
        raise RuntimeError("writer must not be reached")

    def record_kuzu(*args, **kwargs):
        kuzu_calls.append((args, kwargs))
        return {"ok": True, "ingest_stats": {}}

    monkeypatch.setattr(
        "edge_memory.sync_unified_multi_graph.resolve_standalone_bolt_endpoint",
        lambda *args, **kwargs: {"reachable": True, "uri": "bolt://synthetic", "backend": "fixture_no_write"},
    )
    monkeypatch.setitem(
        sys.modules,
        "neo4j",
        SimpleNamespace(GraphDatabase=SimpleNamespace(driver=record_driver)),
    )
    monkeypatch.setattr(orch, "_run_kuzu_isolated_subprocess", record_kuzu)

    assert orch.sync_movy_graphs_to_neo4j_and_kuzu() == {"status": "SKIPPED", "reason": reason}
    assert driver_calls == []
    assert kuzu_calls == []


def test_selection_to_sync_corruption_rejected(monkeypatch, tmp_path):
    repo = _repo(_isolated(monkeypatch, tmp_path))
    monkeypatch.setattr(orch, "_select_freshest_canonical_graph_sqlite_path", lambda: str(repo))
    with sqlite3.connect(repo) as conn:
        conn.execute("DROP TABLE contract_functions")
    assert orch.sync_movy_graphs_to_neo4j_and_kuzu() == {
        "status": "SKIPPED", "reason": "invalid_repo_info_snapshot"
    }


def test_repo_generation_invalidates_kuzu_skip_with_same_size_and_mtime(monkeypatch, tmp_path):
    repo = _repo(_isolated(monkeypatch, tmp_path))
    monkeypatch.setenv("SHADOW_ENABLE_LEGACY_KUZU_WRITES", "1")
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


def test_ladybug_projection_runs_when_lockfree_kuzu_probe_fails(monkeypatch, tmp_path):
    """Kùzu is optional; its probe must not uninitialise the Ladybug inputs."""
    _isolated(monkeypatch, tmp_path)
    _writer_repo(tmp_path)

    def fail_lockfree_probe():
        raise RuntimeError("synthetic_lockfree_probe_failure")

    monkeypatch.setattr(orch, "read_lockfree_kuzu_summary_and_dual_graph", fail_lockfree_probe)
    captured = {}

    def stub_ladybug(operation, payload, timeout_secs):
        captured.update({"operation": operation, "payload": payload, "timeout_secs": timeout_secs})
        return {
            "ok": True,
            "mode": "fixture_no_write",
            "arrow_stats": {"status": "PUBLISHED", "l2_backend": "ladybug"},
        }

    monkeypatch.setattr(orch, "_run_ladybug_isolated_subprocess", stub_ladybug)
    result = orch.sync_movy_graphs_to_neo4j_and_kuzu()

    assert result["kuzu_synced"] is False
    assert result["kuzu_stats"]["mode"] == "sync_exception:RuntimeError"
    assert result["ladybug_synced"] is True
    assert result["ladybug_arrow_published"] is True
    assert captured["operation"] == "sync_ladybug_graph"
    payload = captured["payload"]
    assert payload["source_generation"] == result["source_generation"]
    assert payload["functions"]
    assert payload["calls"]
    assert isinstance(payload["skry_edges"], list)


def test_ladybug_is_primary_and_legacy_kuzu_write_requires_opt_in(monkeypatch, tmp_path):
    _isolated(monkeypatch, tmp_path)
    _writer_repo(tmp_path)
    monkeypatch.delenv("SHADOW_ENABLE_LEGACY_KUZU_WRITES", raising=False)
    kuzu_calls = []

    def forbid_kuzu_write(*args, **kwargs):
        kuzu_calls.append((args, kwargs))
        return {"ok": False, "mode": "unexpected_legacy_write"}

    monkeypatch.setattr(orch, "_run_kuzu_isolated_subprocess", forbid_kuzu_write)

    def stub_ladybug(operation, payload, timeout_secs):
        return {
            "ok": True,
            "mode": "fixture_no_write",
            "arrow_stats": {"status": "PUBLISHED", "l2_backend": "ladybug"},
        }

    monkeypatch.setattr(orch, "_run_ladybug_isolated_subprocess", stub_ladybug)
    result = orch.sync_movy_graphs_to_neo4j_and_kuzu()

    assert result["graph_primary"] == "ladybug"
    assert result["kuzu_role"] == "read_only_historical"
    assert result["kuzu_writes_enabled"] is False
    assert result["kuzu_synced"] is False
    assert result["kuzu_stats"]["mode"] == "SKIPPED_LADYBUG_PRIMARY_READ_ONLY"
    assert result["ladybug_synced"] is True
    assert kuzu_calls == []
