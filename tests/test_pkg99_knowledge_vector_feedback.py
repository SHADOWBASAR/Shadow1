"""PKG99 real five-store/domain -> fresh Kuzu/Arrow -> strict WAL -> E1 reader."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.ipc as ipc
import pytest

from edge_memory.kuzu_cpg_engine import KuzuCpgEngine, read_verified_five_store_domain_vectors
from edge_memory.sync_unified_multi_graph import project_framework_observation_arrow_wal
from src.sui_audit_workflow.nonlinear_graph_engine import (
    SparseCsrMatrix, compute_max_plus_h_hop_closure, read_pkg99_knowledge_vector_decision,
)

REPO = Path(__file__).resolve().parents[1]
STORES = REPO / "data/knowledge_stores"
DOMAIN = REPO / "data/knowledge/advanced_domain_catalog.json"
GRAPH = REPO / "data/memory/graphnosis.gai"
SOURCE = REPO / "artifacts/pkg90_95_receipts/pkg95_verification.json"


def _fixture(tmp_path: Path):
    knowledge = read_verified_five_store_domain_vectors(STORES, DOMAIN, limit=2)
    source = json.loads(SOURCE.read_bytes())
    assert source["honest_evidence_verdict"]["E2"] == 0
    assert "bcs_len=" in source["gcp_shadow_spot_control"]["parallax_replay_status"]
    generation = "pkg99-" + hashlib.sha256(SOURCE.read_bytes()).hexdigest()[:16]
    db_path = tmp_path / "fresh_kuzu_cpg.db"
    engine = KuzuCpgEngine(db_path=str(db_path), reset_existing=False)
    try:
        assert engine.conn is not None, "real Kuzu required (proxy is not a witness)"
        engine.init_cpg_schema()
        for row in knowledge["vectors"]:
            engine.conn.execute(
                "MERGE (c:CpgNode {node_id: $id}) SET c.protocol_name=$proto, "
                "c.module_id=$mod, c.function_name=$fn, c.node_type=$kind, c.is_entry=false",
                {"id": row["source_id"], "proto": row["target_name"],
                 "mod": row["module_id"], "fn": row["function_name"], "kind": "domain_prior"},
            )
        records = [{"vector_id": "DomainPatternNode::" + row["source_id"],
                    "node_kind": "DomainPatternNode", **row} for row in knowledge["vectors"]]
        assert engine.upsert_cpg_vectors(records) == 2
        rows, _ = engine.query("MATCH (c:CpgNode) RETURN count(c)")
        vectors, _ = engine.query("MATCH (v:CpgVectorNode) RETURN count(v)")
        assert int(rows[0][0]) == int(vectors[0][0]) == 2
        arrow_path = tmp_path / "kuzu_cpg_projection.arrow"
        schema = pa.schema([
            pa.field("node_id", pa.string()),
            pa.field("embedding", pa.list_(pa.float32(), 64)),
        ], metadata={b"generation": generation.encode(), b"complete": b"1",
                    b"domain_sha256": knowledge["domain_sha256"].encode()})
        table = pa.Table.from_pylist([
            {"node_id": row["source_id"], "embedding": row["embedding"]}
            for row in knowledge["vectors"]
        ], schema=schema)
        with ipc.new_file(str(arrow_path), schema) as writer:
            writer.write_table(table)
    finally:
        engine.close()

    digest = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    observation = {"run_id": generation, "framework_id": "PARALLAX_Fork_Replay",
                   "target_slug": "gcp_shadow_spot_control", "module_fn": "fork::replay",
                   "defect_class": "UNCLASSIFIED", "reward_class": "UNPROVEN",
                   "observed_delta": 0.0, "source_sha256": digest,
                   "observed_at_ms": 1796649205000}
    result = project_framework_observation_arrow_wal(tmp_path / "ipc", observation, source_path=SOURCE)
    kwargs = {"store_root": STORES, "domain_catalog": DOMAIN, "graphnosis_path": GRAPH,
              "cpg_arrow_path": arrow_path, "bus_path": result["bus_path"],
              "observation_arrow_path": result["arrow_path"], "run_id": generation,
              "expected_generation": generation, "expected_source_sha256": digest}
    return knowledge, kwargs


def test_five_store_domain_fresh_kuzu_arrow_wal_graphnosis_decision(tmp_path: Path):
    knowledge, kwargs = _fixture(tmp_path)
    result = read_pkg99_knowledge_vector_decision(**kwargs)
    assert len(knowledge["stores"]) == result["knowledge_store_count"] == 5
    assert result["domain_pattern_count"] >= result["domain_vector_count"] == 16
    assert result["cpg_node_vector_count"] == 2
    assert result["graphnosis_nodes"] > 0 and result["graphnosis_edges"] > 0
    assert result["decision"] == "PRIORITIZE_DOMAIN_VECTOR_REVIEW"
    assert result["independent_witnesses"] == result["reward_delta"] == 0
    assert result["evidence_tier"] == "E1_SEARCH_PRIOR_ONLY"
    assert result == read_pkg99_knowledge_vector_decision(**kwargs)


def test_generation_and_provenance_fail_closed(tmp_path: Path):
    _, kwargs = _fixture(tmp_path)
    with pytest.raises(ValueError, match="generation"):
        read_pkg99_knowledge_vector_decision(**{**kwargs, "expected_generation": "other"})
    with pytest.raises(ValueError, match="provenance"):
        read_pkg99_knowledge_vector_decision(**{**kwargs, "expected_source_sha256": "0" * 64})
    with pytest.raises(ValueError, match="not bound"):
        read_verified_five_store_domain_vectors(STORES, REPO / "data/knowledge/canonical_defect_taxonomy.json")


def test_existing_sparse_guards_are_not_regressed():
    csr = SparseCsrMatrix.from_coo((2, 2), [0, 0], [1, 1], [-2.0, -4.0],
                                   duplicate="max", allow_negative=True)
    assert csr.data.tolist() == [-2.0]
    with pytest.raises(ValueError, match="non-negative"):
        SparseCsrMatrix.from_coo((2, 2), [0], [1], [-2.0])
    giant = SparseCsrMatrix.from_coo((1025, 1025), [0], [1], [1.0])
    with pytest.raises(ValueError, match="Dense"):
        compute_max_plus_h_hop_closure(giant)
