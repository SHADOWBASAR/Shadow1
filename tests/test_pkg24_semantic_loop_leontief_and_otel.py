"""PKG-24B isolated semantic-loop, scenario-matrix, SMT and ops regressions."""
from __future__ import annotations

import math
from pathlib import Path

import kuzu
import numpy as np
import pytest
import yaml

from edge_memory.kuzu_cpg_engine import KuzuCpgEngine, _move_signature_type_flags
from src.sui_audit_workflow.combinatorics_engine import (
    CANONICAL_POOL_PROFILES,
    sanitize_target_filename,
    synthesize_adaptive_non_triplet_missions,
    synthesize_bytecode_grounded_smt2,
)
from src.sui_audit_workflow.nonlinear_graph_engine import CausalEdge, NonlinearGraphEngine


def test_semantic_loop_schema_additive_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "new_graph"
    with KuzuCpgEngine(db_path=str(path), max_db_size_mb=128) as engine:
        engine.conn.execute("MERGE (n:CpgNode {node_id:'kept'}) SET n.protocol_name='fixture'")
        engine.init_schema()
        engine.conn.execute("MERGE (h:HypothesisNode {hypothesis_id:'h1'}) SET h.claim='hypothesis'")
        engine.conn.execute("MATCH (h:HypothesisNode {hypothesis_id:'h1'}), (n:CpgNode {node_id:'kept'}) MERGE (h)-[:TARGETS]->(n)")
        tables = engine._list_tables_unlocked()
        assert {"HypothesisNode", "PropertySpecNode", "VerificationNode", "TARGETS",
                "TESTS_PROPERTY", "SUPPORTS", "REFUTES", "DOCUMENTS"} <= tables
    with KuzuCpgEngine(db_path=str(path), max_db_size_mb=128) as reopened:
        assert reopened.conn.execute("MATCH (h:HypothesisNode)-[:TARGETS]->(n:CpgNode) RETURN count(n)").get_next()[0] == 1
        assert reopened.conn.execute("MATCH (n:CpgNode {node_id:'kept'}) RETURN n.protocol_name").get_next()[0] == "fixture"


@pytest.mark.parametrize("args, expected", [
    ("pool: &mut 0x2::pool::Pool<T>, admin: &0x2::governance::AdminCap", (True, True, True)),
    ("x: &mut vector<u8>, capacity: u64, escape: bool", (True, False, False)),
    ("capacity: u64, escape: bool", (False, False, False)),
    ("capability: &0x2::permissions::Capability", (False, False, True)),
    ("message: String, marker: &Capacity", (False, False, False)),
])
def test_move_signature_types(args: str, expected: tuple[bool, bool, bool]) -> None:
    assert _move_signature_type_flags(args) == expected


def test_move_graph_edges_do_not_infer_capacity_or_escape(tmp_path: Path) -> None:
    with KuzuCpgEngine(db_path=str(tmp_path / "moves"), max_db_size_mb=128) as engine:
        engine.ingest_movy_repo_graph(functions=[
            {"name": "pkg::m::plain", "args": "capacity: u64, escape: bool"},
            {"name": "pkg::m::mutate", "args": "pool: &mut Pool, cap: &AdminCap"},
        ])
        for relation in ("WRITES_SHARED", "TAKES_CAP"):
            rows = engine.conn.execute(
                f"MATCH (f:FunctionNode)-[:{relation}]->(s:SharedObjectNode) RETURN f.function_name"
            ).get_as_df().iloc[:, 0].tolist()
            assert "plain" not in rows
            assert "mutate" in rows


def test_leontief_exact_inverse_and_export() -> None:
    engine = NonlinearGraphEngine()
    engine.protocols = {"Cetus", "Scallop"}
    engine.edges = [CausalEdge("Cetus", "Scallop", "TEST", 0.5, 1.0),
                    CausalEdge("Scallop", "Cetus", "TEST", 0.25, 1.0)]
    engine.leontief_exposure_scale = 1.0
    result = engine.compute_leontief_contagion()
    a = np.array(result["adjacency_matrix"])
    l = np.array(result["leontief_matrix"])
    np.testing.assert_allclose(l, np.linalg.inv(np.eye(2) - a))
    exported = engine.export_nonlinear_metrics_for_target("cetus_clmm")
    assert exported["status"] == "scenario_only"
    assert math.isclose(exported["leontief_impact"]["Scallop"], l[1, 0])


def test_leontief_all_14_and_unstable_guard() -> None:
    engine = NonlinearGraphEngine()
    assert len(engine.protocols) == 14
    assert all(engine.export_nonlinear_metrics_for_target(target)["leontief_impact"]
               for target in engine.TARGET_ALIASES)
    engine.edges = [CausalEdge("Cetus", "Cetus", "TEST", 1.0, 1.0)]
    engine.leontief_exposure_scale = 1.0
    with pytest.raises(ValueError, match="Unstable"):
        engine.compute_leontief_contagion()
    assert engine.export_nonlinear_metrics_for_target("Cetus")["leontief_impact"] is None


def test_bv256_smt_and_safe_stem(tmp_path: Path) -> None:
    assert set(("haedal", "kriya", "nemo", "typus", "wormhole_bridge", "pyth_oracle",
                "aftermath", "bucket", "turbos")) <= CANONICAL_POOL_PROFILES.keys()
    smt = synthesize_bytecode_grounded_smt2({"invariant_id": "INV-1"}, "pkg::pool", logic="QF_BV256")
    assert "(set-logic QF_BV)" in smt and "(_ BitVec 256)" in smt
    assert "[BYTECODE_GROUNDED_SMT2]" not in smt
    stem = sanitize_target_filename("pkg::pool/../../escape")
    assert ":" not in stem and "/" not in stem and "\\" not in stem and ".." not in stem
    assert (tmp_path / (stem + ".smt2")).parent == tmp_path
    bundle = synthesize_adaptive_non_triplet_missions(
        targets=["haedal"], include_canonical_pools=False, include_bv256=True,
    )["by_target"]["haedal"]
    assert bundle["synthetic_bv256_payloads"]
    assert bundle["safe_filename_stem"] == "haedal"


def test_ops_config_fails_closed_cloud_logging_and_metrics() -> None:
    config = yaml.safe_load((Path(__file__).resolve().parents[1] / "config" / "cloud-ops-agent-config.yaml").read_text(encoding="utf-8"))
    assert config["logging"]["service"]["pipelines"] == {}
    assert config["metrics"]["service"]["pipelines"] == {}
    assert "/mnt/disks/shadow-data/logs/*.log" in config["logging"]["receivers"]["movy_logs"]["include_paths"]
    assert "/mnt/disks/shadow-data/movy_runs/*/output_latest/eval.jsonl" in config["logging"]["receivers"]["ucb1_and_execution_jsonl"]["include_paths"]
