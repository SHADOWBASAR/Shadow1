"""Prevent restored memory loss and unverified findings during backend outages."""
import importlib.util
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).parents[1]


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_neo4j_outage_cannot_promote_local_candidates():
    graph = load("preservation_graph", "src/sui_audit_workflow/memory_graph.py")
    bridge = graph.Neo4jMirrorBridge.__new__(graph.Neo4jMirrorBridge)
    bridge.ping = lambda: False
    # Any attempt to read local candidates here is an invalid gate bypass.
    bridge.memory = SimpleNamespace(_conn=None)
    assert bridge.execute_anti_fp_cypher_gate() == []
    assert bridge.get_verified_bounties() == []
    assert bridge.failover_active is True


def test_sophia_incompatible_schema_preserves_existing_episode(tmp_path):
    module = load("preservation_sophia", "edge_memory/sophia_episodic_memory.py")
    db = tmp_path / "memory.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE sophia_episodes (episode_id TEXT PRIMARY KEY, notes TEXT)")
        conn.execute("INSERT INTO sophia_episodes VALUES ('historic', 'retain evidence')")
    with pytest.raises(ValueError, match="explicit migration"):
        module.SophiaEpisodicMemory(str(db))
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT * FROM sophia_episodes").fetchall() == [("historic", "retain evidence")]


def test_kuzu_default_reopen_keeps_existing_database(tmp_path, monkeypatch):
    module = load("preservation_kuzu", "edge_memory/kuzu_cpg_engine.py")
    db = tmp_path / "graph.db"
    db.write_bytes(b"existing graph evidence")

    def open_database(path, **kwargs):
        assert Path(path).read_bytes() == b"existing graph evidence"
        return object()

    monkeypatch.setattr(module, "kuzu", SimpleNamespace(Database=open_database, Connection=lambda _: object()))
    monkeypatch.setattr(module.KuzuCpgEngine, "init_schema", lambda self: None)
    module.KuzuCpgEngine(str(db))
    assert db.read_bytes() == b"existing graph evidence"
