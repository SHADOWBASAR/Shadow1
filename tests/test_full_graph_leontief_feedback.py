"""Isolated full-graph Leontief feedback: source catalog is not a native runtime witness."""
from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.ipc as ipc
import pytest

from edge_memory.kuzu_cpg_engine import KuzuCpgEngine, read_verified_five_store_domain_vectors
from edge_memory.sync_unified_multi_graph import (
    build_174_dual_graph_nodes_and_99_edges,
    project_framework_observation_arrow_wal,
    recompute_leontief_priors_from_graph,
    sync_duckdb_pgq_store,
    sync_helixdb_store,
    sync_ladybug_store,
    verify_helixdb_hybrid_vector_to_graph_gate,
    query_duckpgq_any_shortest_paths,
)
from src.sui_audit_workflow.nonlinear_graph_engine import (
    SparseCsrMatrix, compute_ordered_8subset_ptb_synergy,
    read_pkg99_knowledge_vector_decision, solve_sparse_leontief_and_adjoint,
)

ROOT = Path(__file__).resolve().parents[1]
STORES = ROOT / "data/knowledge_stores"
DOMAIN = ROOT / "data/knowledge/advanced_domain_catalog.json"
GRAPHNOSIS = ROOT / "data/memory/graphnosis.gai"
SOURCE = ROOT / "artifacts/pkg90_95_receipts/pkg95_verification.json"


def test_eight_operators_primal_adjoint_and_binary_generation_in_fresh_stores(tmp_path, monkeypatch):
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "private_shm"))
    nodes, edges = build_174_dual_graph_nodes_and_99_edges()
    result = recompute_leontief_priors_from_graph(
        tmp_path / "memory", nodes, edges, ipc_dir=tmp_path / "private_ipc", max_function_rows=32,
    )
    assert result["status"] == "PRIORS_UPDATED"
    assert result["all_8_solvers_executed"] is True
    assert set(result["solvers_executed"]) == {
        "sparse_leontief", "supra_diim_3layer", "eisenberg_noe", "woodbury_smw",
        "max_plus_csr", "three_factor_hebbian", "cellular_sheaf", "ordered_8subset_ptb_synergy",
    }
    assert result["protocol_rows_count"] == 17 and result["priors_count"] >= 17
    assert result["persisted_findings_fed_back"] == 0
    assert result["hedge_weights"] and sum(result["hedge_weights"]) == pytest.approx(1, abs=1e-5)
    arrow = Path(result["arrow_path"]).read_bytes()
    sbf = Path(result["sbf_path"]).read_bytes()
    assert arrow == Path(result["ipc_arrow_path"]).read_bytes()
    assert sbf == Path(result["ipc_sbf_path"]).read_bytes()
    assert sbf[:16] == b"SHADOW_SBF_V1\x00\x00\x00"
    assert sbf[-40:-32] == b"SBF_END1"
    assert sbf[-32:] == hashlib.sha256(sbf[:-40] + b"SBF_END1").digest()
    assert sbf[16:48].hex() == result["snapshot_sha256"]
    checkpoint, _published_ns, row_count = struct.unpack_from("<QQI", sbf, 48)
    assert checkpoint == result["checkpoint_seq"] and row_count == result["priors_count"]
    with pa.BufferReader(arrow) as buf:
        table = ipc.open_file(buf).read_all()
    assert table.num_rows == row_count
    assert all(0 <= x <= 0.20 for x in table["bounded_e1_prior"].to_pylist())
    assert table.schema.metadata is not None
    csr = SparseCsrMatrix.from_coo((2, 2), [1], [0], [0.25])
    solved = solve_sparse_leontief_and_adjoint(csr, [4, 2], [1, 2])
    np.testing.assert_allclose(solved["total_effort"], [4, 3], atol=1e-8)
    np.testing.assert_allclose(solved["adjoint_sensitivity"], [1.5, 2], atol=1e-8)
    assert solved["orientation"] == "A[target, source]"
    syn = compute_ordered_8subset_ptb_synergy({7: 1.0})
    assert syn["subset_count"] == 8 and syn["is_emergent_composition_break"]
    assert syn["evidence_class"] == "E1_SEARCH_PRIOR_ONLY" and syn["bounded_e1_prior"] <= 0.20


def test_five_store_cpg_vector_graphnosis_arrow_sqlite_cold_decision(tmp_path):
    knowledge = read_verified_five_store_domain_vectors(STORES, DOMAIN, limit=2)
    assert len(knowledge["stores"]) == 5
    assert all(len(v["embedding"]) == 64 for v in knowledge["vectors"])
    engine = KuzuCpgEngine(db_path=str(tmp_path / "fresh_cpg.db"), max_db_size_mb=128)
    try:
        assert engine.conn is not None, "real Kuzu engine required, not a proxy"
        engine.init_cpg_schema()
        for row in knowledge["vectors"]:
            engine.conn.execute(
                "MERGE (c:CpgNode {node_id:$id}) SET c.protocol_name=$proto, c.module_id=$mod, "
                "c.function_name=$fn, c.node_type=$kind, c.is_entry=false",
                {"id": row["source_id"], "proto": row["target_name"],
                 "mod": row["module_id"], "fn": row["function_name"], "kind": "domain_prior"},
            )
        records = [{"vector_id": "DomainPatternNode::" + row["source_id"],
                    "node_kind": "DomainPatternNode", **row} for row in knowledge["vectors"]]
        assert engine.upsert_cpg_vectors(records) == 2
        rows, _ = engine.query("MATCH (v:CpgVectorNode) RETURN count(v)")
        assert int(rows[0][0]) == 2
    finally:
        engine.close()
    source_hash = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    generation = "full-graph-" + source_hash[:16]
    schema = pa.schema([pa.field("node_id", pa.string()), pa.field("embedding", pa.list_(pa.float32(), 64))],
                       metadata={b"generation": generation.encode(), b"complete": b"1",
                                 b"domain_sha256": knowledge["domain_sha256"].encode()})
    arrow_path = tmp_path / "fresh_cpg.arrow"
    with ipc.new_file(str(arrow_path), schema) as writer:
        writer.write_table(pa.Table.from_pylist(
            [{"node_id": row["source_id"], "embedding": row["embedding"]}
             for row in knowledge["vectors"]], schema=schema))
    observation = {"run_id": generation, "framework_id": "PARALLAX_Fork_Replay",
                   "target_slug": "gcp_shadow_spot_control", "module_fn": "fork::replay",
                   "defect_class": "UNCLASSIFIED", "reward_class": "UNPROVEN", "observed_delta": 0.0,
                   "source_sha256": source_hash, "observed_at_ms": 1796649205000}
    wal = project_framework_observation_arrow_wal(tmp_path / "ipc", observation, source_path=SOURCE)
    kwargs = dict(store_root=STORES, domain_catalog=DOMAIN, graphnosis_path=GRAPHNOSIS,
                  cpg_arrow_path=arrow_path, bus_path=wal["bus_path"],
                  observation_arrow_path=wal["arrow_path"], run_id=generation,
                  expected_generation=generation, expected_source_sha256=source_hash)
    decision = read_pkg99_knowledge_vector_decision(**kwargs)
    assert decision["decision"] == "PRIORITIZE_DOMAIN_VECTOR_REVIEW"
    assert decision["knowledge_store_count"] == 5 and decision["cpg_node_vector_count"] == 2
    assert decision["graphnosis_nodes"] > 0 and decision["graphnosis_edges"] > 0
    assert decision["reward_delta"] == decision["independent_witnesses"] == 0
    assert decision["evidence_tier"] == "E1_SEARCH_PRIOR_ONLY"
    with pytest.raises(ValueError, match="generation"):
        read_pkg99_knowledge_vector_decision(**{**kwargs, "expected_generation": "other"})
    with pytest.raises(ValueError, match="provenance"):
        read_pkg99_knowledge_vector_decision(**{**kwargs, "expected_source_sha256": "0" * 64})


def test_temp_helix_exact_edge_and_duckpgq_shortest(tmp_path, monkeypatch):
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc"))
    nodes = [{"node_id": "isolated", "protocol": "NAVI_Prime", "channel": "DualGraph", "kind": "Node"},
             {"node_id": "source", "protocol": "Cetus", "channel": "DualGraph", "kind": "Node"},
             {"node_id": "sink", "protocol": "DeepBook_v3", "channel": "DualGraph", "kind": "Node",
              "is_econ_sink": True}]
    edges = [{"edge_id": "edge1", "source_id": "source", "target_id": "sink",
              "edge_type": "FLOWS_TO", "weight": 0.9}]
    memory = tmp_path / "memory"
    memory.mkdir()
    assert sync_helixdb_store(memory, nodes, edges, patterns=[])["helix_edges"] == 1
    blocked = verify_helixdb_hybrid_vector_to_graph_gate(
        memory, query_protocol="NAVI_Prime", query_channel="DualGraph",
        query_defect_class="Node", query_fn="isolated", target_id="sink", top_k=1)
    allowed = verify_helixdb_hybrid_vector_to_graph_gate(
        memory, query_protocol="Cetus", query_channel="DualGraph",
        query_defect_class="Node", query_fn="source", target_id="sink", top_k=1)
    assert blocked["leontief_weight_allowed"] is False
    assert allowed["leontief_weight_allowed"] is True
    ladybug = sync_ladybug_store(memory, nodes, edges, patterns=[])
    assert ladybug["status"] in ("UNAVAILABLE", "ERROR", "OK", "SUCCESS", "EMBEDDED_SYNCED")
    assert sync_duckdb_pgq_store(memory, nodes, edges)["counts"]["edges"] == 1
    paths = query_duckpgq_any_shortest_paths(memory, src_id="source", dst_id="sink")
    assert len(paths) == 1 and paths[0]["path_length"] == 1
    assert paths[0]["semantics"] == "ANY_SHORTEST"


def test_reader_and_ucb_source_chain_is_explicit_without_runtime_claim():
    # Textual contract checks alone cannot prove that any *deployed* reader saw these bytes.
    mission = (ROOT / "rust_controller/src/mission_filter/mod.rs").read_text(encoding="utf-8")
    controller = (ROOT / "rust_controller/src/main.rs").read_text(encoding="utf-8")
    scheduler = (ROOT / "rust_controller/src/scheduler.rs").read_text(encoding="utf-8")
    assert "pub fn load_verified_jetson_leontief_priors(" in mission
    assert "arrow_checkpoint != Some(cp)" in mission
    assert "sha.eq_ignore_ascii_case(&sbf_snapshot_sha)" in mission
    assert "sha256_hex_bytes(&arrow_bytes) != expected_arrow_sha" in mission
    assert "[JetsonLeontiefReceipt]" in controller and "load_verified_jetson_leontief_priors" in controller
    assert "pub const CANONICAL_UCB_GAMMA: f64 = 0.95" in scheduler
    assert "Ucb1Bandit" in scheduler and "Ucb1Bandit" in controller
