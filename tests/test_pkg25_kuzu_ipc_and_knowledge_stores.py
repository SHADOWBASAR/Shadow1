"""PKG-25B: isolated Kuzu writer, lock-free IPC readback and E1 store provenance."""
import json
import math
import os
from pathlib import Path

import pytest

from edge_memory.kuzu_cpg_engine import KuzuCpgEngine
from scripts.monitoring.shadow_closed_loop_and_telemetry_engine import (
    probe_kuzu_cpg_counts, probe_kuzu_cpg_live_snapshot,
)
from scripts.shadow_movy_l0_l9_engine import MovyOfflineEngine


@pytest.fixture
def graph(tmp_path):
    db_path = tmp_path / "isolated_cpg.db"
    engine = KuzuCpgEngine(db_path=str(db_path), reset_existing=False)
    try:
        yield engine, tmp_path
    finally:
        engine.close()


def test_additive_schema_writer_and_reader(graph):
    engine, directory = graph
    engine.init_cpg_schema()
    engine.init_cpg_schema()
    engine.conn.execute("MERGE (a:CpgNode {node_id:'pkg::f'}) SET a.protocol_name='pkg', a.module_id='pkg::m', a.function_name='f', a.node_type='function', a.is_entry=true")
    engine.conn.execute("MERGE (b:CpgNode {node_id:'pkg::g'}) SET b.protocol_name='pkg', b.module_id='pkg::m', b.function_name='g', b.node_type='function', b.is_entry=false")
    engine.conn.execute("MATCH (a:CpgNode {node_id:'pkg::f'}), (b:CpgNode {node_id:'pkg::g'}) MERGE (a)-[:CPG_CALLS {variable_name:'g'}]->(b)")
    engine.conn.execute("MERGE (a:CfgBlock {block_id:'b1'}) SET a.cpg_node_id='pkg::f', a.module_id='pkg::m', a.function_name='f', a.block_kind='entry', a.condition_expr='', a.block_index=0")
    engine.conn.execute("MERGE (a:CfgBlock {block_id:'b2'}) SET a.cpg_node_id='pkg::f', a.module_id='pkg::m', a.function_name='f', a.block_kind='exit', a.condition_expr='', a.block_index=1")
    engine.conn.execute("MATCH (a:CfgBlock {block_id:'b1'}), (b:CfgBlock {block_id:'b2'}) MERGE (a)-[:CFG_NEXT {branch_kind:'next', guard_expr:''}]->(b)")
    engine.conn.execute("MERGE (a:AstNode {node_id:'ast1'}) SET a.cpg_node_id='pkg::f', a.module_id='pkg::m', a.function_name='f', a.ast_kind='function', a.code_text='f', a.line_number=1")
    assert engine.upsert_cpg_vectors([{"vector_id": "TargetScore::pkg", "node_kind": "TargetScore", "target_name": "pkg", "embedding": [0.1] * 64}]) == 1
    snapshot = engine.export_live_snapshot(ipc_dir=str(directory / "ipc"), vector_boost_by_target={"pkg": 1.25})
    assert set(("CpgNode", "CPG_CALLS", "CfgBlock", "CFG_NEXT", "AstNode", "CpgVectorNode", "TARGETS", "TESTS_PROPERTY", "SUPPORTS", "REFUTES", "DOCUMENTS")) <= set(snapshot["schema_tables"])
    assert snapshot["schema_verified"] is True
    assert snapshot["cfg_blocks"] == 2 and snapshot["ast_nodes"] == 1
    assert snapshot["cpg_vector_nodes"] == 1 and snapshot["kuzu_edges"] >= 2
    assert engine.query("MATCH (a:CfgBlock)-[:CFG_NEXT]->(b:CfgBlock) RETURN a.block_id, b.block_id")[0]
    assert engine.query("MATCH (a:CpgNode)-[:CPG_CALLS]->(b:CpgNode) RETURN a.node_id, b.node_id")[0]
    assert (directory / "kuzu_cpg_live_snapshot.json").exists()
    assert json.loads((directory / "ipc" / "kuzu_cpg_live_snapshot.json").read_text()) == snapshot


def test_reset_interlock_preserved(tmp_path):
    with pytest.raises(RuntimeError, match="PRODUCTION_DB_RESET_FORBIDDEN"):
        KuzuCpgEngine(db_path=str(tmp_path / "production" / "kuzu_cpg.db"), reset_existing=True)


def test_locked_probe_uses_fresh_snapshot_and_rejects_stale(graph):
    engine, directory = graph
    snapshot = engine.export_live_snapshot(ipc_dir=str(directory / "ipc"), vector_boost_by_target={"pkg": 1.25})
    path = directory / "ipc" / "kuzu_cpg_live_snapshot.json"
    locked = lambda _path: (math.nan, math.nan, math.nan, "Could not set lock")
    nodes, edges, tables, source, error = probe_kuzu_cpg_counts(str(engine.db_path), str(path), locked)
    assert (nodes, edges, tables) == tuple(snapshot[k] for k in ("kuzu_nodes", "kuzu_edges", "kuzu_tables"))
    assert source == "FRESH_SINGLE_WRITER_SNAPSHOT" and error is None
    assert snapshot["vector_boost_by_target"]["pkg"] == 1.25
    stale = dict(snapshot, updated_at_utc="2020-01-01T00:00:00Z")
    path.write_text(json.dumps(stale))
    assert math.isnan(probe_kuzu_cpg_counts(str(engine.db_path), str(path), locked)[0])
    assert "stale_or_future" in probe_kuzu_cpg_live_snapshot(str(path), str(engine.db_path))[-1]
    assert "db_path_mismatch" in probe_kuzu_cpg_live_snapshot(str(directory / "kuzu_cpg_live_snapshot.json"), str(directory / "other"))[-1]


def test_five_manifest_priors_are_selection_hints(tmp_path):
    MovyOfflineEngine._KNOWLEDGE_MAP_CACHE.clear()
    movy = MovyOfflineEngine(workdir=str(tmp_path / "work"), shm_dir=str(tmp_path / "ipc"),
                             search_paths=[], run_movy_campaigns=False)
    data = movy.load_five_knowledge_stores_and_domain_patterns(cycle=25)
    expected = {"codewissen", "dokuwissen", "graphwissen", "laufzeitwissen", "verifikationswissen"}
    assert {p["store_id"] for p in data["store_priors"]} == expected
    assert data["stores_count"] == 5
    for prior in data["store_priors"]:
        assert prior["evidence_level"] == "E1_PRIOR"
        assert prior["role"] == "CALIBRATION_REFERENCE"
        assert prior["usage"] == ["target_prioritization", "invariant_hints"]
        assert len(prior["manifest_sha256"]) == 64
        assert Path(prior["source"]).name == "STORE_MANIFEST.json"
        assert prior["cycle"] == 25
