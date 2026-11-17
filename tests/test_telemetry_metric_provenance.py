"""Source provenance and compatibility for graph telemetry; no live services."""

import copy
import importlib.util
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

import pytest


@pytest.fixture
def engine(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py"
    spec = importlib.util.spec_from_file_location("telemetry_provenance_test_engine", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.GLOBAL_STATE = copy.deepcopy(module.GLOBAL_STATE)
    for name in ("SQLITE_ASI_ARCH", "SQLITE_UNIFIED", "GRAPHNOSIS_GAI", "KUZU_DB_PATH"):
        monkeypatch.setattr(module, name, str(tmp_path / name))
    monkeypatch.setattr(module, "METRICS_FILE", str(tmp_path / "metrics.prom"))
    monkeypatch.setattr(module, "LIVE_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(module, "_discover_movy_runs", lambda: [])
    monkeypatch.setattr(module, "check_port_open", lambda host, port: port == 7687)
    monkeypatch.setattr(module, "probe_sui_fork_checkpoint", lambda port: 0)

    def forbid_network(*args, **kwargs):
        raise AssertionError("Telemetry tests must not access the network")

    monkeypatch.setattr(module.socket, "socket", forbid_network)
    return module


def test_collection_keeps_sqlite_mirror_and_neo4j_label_counts_separate(engine):
    with sqlite3.connect(engine.SQLITE_ASI_ARCH) as conn:
        conn.execute("CREATE TABLE graph_nodes (id INTEGER)")
        conn.execute("CREATE TABLE graph_edges (id INTEGER)")
        conn.executemany("INSERT INTO graph_nodes VALUES (?)", [(1,), (2,), (3,)])
        conn.executemany("INSERT INTO graph_edges VALUES (?)", [(1,), (2,)])
    # A separate store must never be counted as the SQLite graph mirror.
    with sqlite3.connect(engine.KUZU_DB_PATH) as conn:
        conn.execute("CREATE TABLE graph_nodes (id INTEGER)")
        conn.executemany("INSERT INTO graph_nodes VALUES (?)", [(i,) for i in range(101)])

    queries = []
    closed = []

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def run(self, query):
            queries.append(query)
            # The fake database has 29 nodes in total, of which only 5 carry
            # DualGraphNode. All 13 relationships are counted regardless of label.
            count = 5 if "n:DualGraphNode" in query else 13 if "[r]" in query else 29
            return SimpleNamespace(single=lambda: {"cnt": count})

    driver = SimpleNamespace(session=Session, close=lambda: closed.append(True))
    engine.GraphDatabase = SimpleNamespace(driver=lambda *args, **kwargs: driver)

    engine.collect_telemetry()
    state = engine.GLOBAL_STATE
    assert state["sqlite_graph_nodes"] == state["kuzu_nodes"] == 3
    assert state["sqlite_graph_edges"] == state["kuzu_edges"] == 2
    assert state["neo4j_dual_graph_nodes"] == state["neo4j_nodes"] == 5
    assert state["neo4j_relationships"] == state["neo4j_edges"] == 13
    assert state["neo4j_dual_graph_synced"] == 1
    assert queries == [
        "MATCH (n:DualGraphNode) RETURN count(n) as cnt",
        "MATCH ()-[r]->() RETURN count(r) as cnt",
    ]
    assert closed == [True]

    # A fresh collection follows the real SQLite table, not a cached count or
    # the unrelated graph store; the Neo4j subset remains independent.
    with sqlite3.connect(engine.SQLITE_ASI_ARCH) as conn:
        conn.execute("INSERT INTO graph_nodes VALUES (4)")
    engine.collect_telemetry()
    assert state["sqlite_graph_nodes"] == state["kuzu_nodes"] == 4
    assert state["neo4j_dual_graph_nodes"] == 5


def test_renderer_exports_canonical_counts_and_documented_deprecated_aliases(engine):
    # Exercise the existing renderer directly, with no collection or DB access.
    engine.GLOBAL_STATE.update(
        sqlite_graph_nodes=7, kuzu_nodes=7,
        sqlite_graph_edges=11, kuzu_edges=11,
        neo4j_dual_graph_nodes=17, neo4j_nodes=17,
        neo4j_relationships=23, neo4j_edges=23,
    )
    rendered = engine.write_prometheus_metrics()
    samples = {
        line.split()[0]: float(line.split()[1])
        for line in rendered.splitlines() if line and not line.startswith("#")
    }
    for canonical, alias, expected in (
        ("sqlite_graph_nodes", "kuzu_nodes", 7),
        ("sqlite_graph_edges", "kuzu_edges", 11),
        ("neo4j_dual_graph_nodes", "neo4j_nodes_total", 17),
        ("neo4j_relationships", "neo4j_edges_total", 23),
    ):
        assert samples[canonical] == samples[alias] == expected
        assert f"# TYPE {canonical} gauge" in rendered
        assert f"# HELP {alias} Deprecated alias of {canonical};" in rendered
    assert "SQLite graph_nodes mirror, not Kuzu L2" in rendered
    assert "DualGraphNode label subset, not all Neo4j nodes" in rendered
    assert "all directed relationships, not only verified or DualGraph" in rendered
    assert "does not verify synchronization" in rendered
    saved = json.loads(Path(engine.LIVE_STATE_FILE).read_text(encoding="utf-8"))
    assert saved["deprecated_metric_aliases"] == {
        "kuzu_nodes": "sqlite_graph_nodes", "kuzu_edges": "sqlite_graph_edges",
        "neo4j_nodes": "neo4j_dual_graph_nodes", "neo4j_edges": "neo4j_relationships",
    }
    assert "not Kuzu L2" in saved["metric_sources"]["sqlite_graph_nodes"]
    assert "label subset" in saved["metric_sources"]["neo4j_dual_graph_nodes"]
    assert Path(engine.METRICS_FILE).read_text(encoding="utf-8") == rendered


def test_unavailable_sources_preserve_existing_zero_fallback_and_aliases(engine):
    engine.GraphDatabase = None
    engine.collect_telemetry()
    for alias, canonical in engine.DEPRECATED_GRAPH_ALIASES.items():
        assert engine.GLOBAL_STATE[canonical] == engine.GLOBAL_STATE[alias] == 0
    assert engine.GLOBAL_STATE["neo4j_dual_graph_synced"] == 0


def test_committed_duplicate_seed_does_not_inflate_graph_gauges(engine):
    with sqlite3.connect(engine.SQLITE_ASI_ARCH) as conn:
        conn.execute("CREATE TABLE graph_nodes (node_id TEXT PRIMARY KEY)")
        conn.execute("CREATE TABLE graph_edges (edge_id TEXT PRIMARY KEY)")
        # Repeated feedback for the same seed commits successfully both times,
        # while the second INSERT OR IGNORE adds no rows.
        for _ in range(2):
            conn.execute("INSERT OR IGNORE INTO graph_nodes VALUES ('FEEDBACK-SEED-1')")
            conn.execute("INSERT OR IGNORE INTO graph_edges VALUES ('EDGE-SOLVE-1')")
            conn.commit()
            assert engine.refresh_sqlite_graph_gauges(conn) is True
            assert engine.GLOBAL_STATE["sqlite_graph_nodes"] == engine.GLOBAL_STATE["kuzu_nodes"] == 1
            assert engine.GLOBAL_STATE["sqlite_graph_edges"] == engine.GLOBAL_STATE["kuzu_edges"] == 1

        # A missing edge table must not publish a partial node count, even if
        # that count has changed. Keep both previous canonical/alias pairs.
        conn.execute("INSERT INTO graph_nodes VALUES ('FEEDBACK-SEED-2')")
        conn.execute("DROP TABLE graph_edges")
        conn.commit()
        assert engine.refresh_sqlite_graph_gauges(conn) is False
        assert engine.GLOBAL_STATE["sqlite_graph_nodes"] == engine.GLOBAL_STATE["kuzu_nodes"] == 1
        assert engine.GLOBAL_STATE["sqlite_graph_edges"] == engine.GLOBAL_STATE["kuzu_edges"] == 1
