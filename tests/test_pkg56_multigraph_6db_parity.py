#!/usr/bin/env python3
"""PKG-56A: 6-DB Multi-Graph Gating & Parity Tests."""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.ipc as pa_ipc

from edge_memory.sync_unified_multi_graph import (
    publish_kuzu_shm_fresh_index_and_status,
    query_duckpgq_any_shortest_paths,
    recompute_leontief_priors_from_graph,
    sync_duckdb_pgq_store,
    sync_helixdb_store,
    verify_arcadedb_revision_consistency_readonly,
    verify_helixdb_hybrid_vector_to_graph_gate,
)
from scripts import shadow_pc_node


def test_duckpgq_multihop_rebranching_any_shortest(tmp_path: Path, monkeypatch) -> None:
    mem_dir = tmp_path / "mem"
    mem_dir.mkdir()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(mem_dir / "ipc"))

    # Diamond / re-branching directed graph:
    # entry -> branch_a -> mid_a -> econ_vault (3 hops)
    # entry -> branch_b -> econ_vault          (2 hops, ANY SHORTEST winner)
    nodes = [
        {"node_id": "entry", "protocol_name": "NAVI_Prime", "kind": "Function"},
        {"node_id": "branch_a", "protocol_name": "NAVI_Prime", "kind": "Function"},
        {"node_id": "mid_a", "protocol_name": "Cetus_CLMM", "kind": "Function"},
        {"node_id": "branch_b", "protocol_name": "Cetus_CLMM", "kind": "Function"},
        {"node_id": "econ_vault", "protocol_name": "DeepBook_v3", "kind": "Vault", "is_econ_sink": True},
    ]
    edges = [
        {"edge_id": "e1", "source_id": "entry", "target_id": "branch_a", "edge_type": "CALLS", "weight": 1.0},
        {"edge_id": "e2", "source_id": "branch_a", "target_id": "mid_a", "edge_type": "CALLS", "weight": 1.0},
        {"edge_id": "e3", "source_id": "mid_a", "target_id": "econ_vault", "edge_type": "FLOWS_TO", "weight": 1.0},
        {"edge_id": "e4", "source_id": "entry", "target_id": "branch_b", "edge_type": "CALLS", "weight": 1.0},
        {"edge_id": "e5", "source_id": "branch_b", "target_id": "econ_vault", "edge_type": "FLOWS_TO", "weight": 1.0},
    ]

    res = sync_duckdb_pgq_store(mem_dir, nodes, edges)
    assert res["counts"]["nodes"] == 5
    assert res["counts"]["edges"] == 5
    assert res["path_semantics"] == "ANY_SHORTEST"
    assert Path(res["sqlite_mirror_path"]).is_file()

    paths = query_duckpgq_any_shortest_paths(mem_dir, src_id="entry", dst_id="econ_vault")
    assert len(paths) == 1
    assert paths[0]["path_length"] == 2
    assert paths[0]["semantics"] == "ANY_SHORTEST"
    if "path" in paths[0]:
        assert paths[0]["path"] == ["entry", "branch_b", "econ_vault"]


def test_kuzu_shm_coherence_and_generation_reopen(tmp_path: Path, monkeypatch) -> None:
    mem_dir = tmp_path / "mem"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(ipc_dir))

    nodes = [{"node_id": "n1", "protocol": "NAVI_Prime", "name": "navi"}]
    edges = [{"edge_id": "e1", "source_id": "n1", "target_id": "n1", "type": "COUPLES"}]
    patterns = [{"pattern_id": "DOM-001", "protocol": "NAVI_Prime"}]

    r1 = publish_kuzu_shm_fresh_index_and_status(mem_dir, nodes, edges, patterns)
    r2 = publish_kuzu_shm_fresh_index_and_status(mem_dir, nodes, edges, patterns)
    assert r1["corpus_sha256"] == r2["corpus_sha256"]

    idx = json.loads((ipc_dir / "kuzu_l2_w1_w10_index.json").read_text(encoding="utf-8"))
    st = json.loads((ipc_dir / "movy_l0_l9_status.json").read_text(encoding="utf-8"))
    sm = json.loads((ipc_dir / "kuzu_l2_summary.json").read_text(encoding="utf-8"))

    assert idx["kuzu_index_complete"] is True
    assert st["kuzu_index_complete"] is True
    assert sm["kuzu_index_complete"] is True
    assert sm["kuzu_nodes"] == 1
    assert idx["corpus_sha256"] == st["corpus_sha256"] == sm["corpus_sha256"]

    rev = verify_arcadedb_revision_consistency_readonly(mem_dir)
    assert rev["readonly_verified"] is True
    assert rev["revision_consistent"] is True


def test_helixdb_hybrid_vector_to_exact_edge_gate(tmp_path: Path, monkeypatch) -> None:
    mem_dir = tmp_path / "mem"
    mem_dir.mkdir()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(mem_dir / "ipc"))

    # Node 'isolated_vec' matches protocol/channel but has NO directed edge to 'sink_pool'
    nodes = [
        {"node_id": "isolated_vec", "protocol": "NAVI_Prime", "channel": "DualGraph", "kind": "Node"},
        {"node_id": "connected_src", "protocol": "Cetus", "channel": "DualGraph", "kind": "Node"},
        {"node_id": "sink_pool", "protocol": "DeepBook_v3", "channel": "DualGraph", "kind": "Node"},
    ]
    edges = [
        {"edge_id": "e_conn", "source_id": "connected_src", "target_id": "sink_pool", "edge_type": "FLOWS_TO", "weight": 0.9},
    ]
    sync_res = sync_helixdb_store(mem_dir, nodes, edges, patterns=[])
    assert sync_res["helix_nodes"] == 3
    assert sync_res["helix_edges"] == 1

    # Pure vector candidate without directed edge MUST NOT produce a Leontief weight
    gate_blocked = verify_helixdb_hybrid_vector_to_graph_gate(
        mem_dir,
        query_protocol="NAVI_Prime",
        query_channel="DualGraph",
        query_defect_class="Node",
        query_fn="isolated_vec",
        target_id="sink_pool",
        top_k=1,
    )
    assert gate_blocked["leontief_weight_allowed"] is False
    assert gate_blocked["confirmed_paths"] == []
    assert len(gate_blocked["rejected_vector_only"]) == 1
    assert gate_blocked["rejected_vector_only"][0]["verified_edge_weight"] == 0.0

    # Candidate with verified directed edge path passes gate
    gate_ok = verify_helixdb_hybrid_vector_to_graph_gate(
        mem_dir,
        query_protocol="Cetus",
        query_channel="DualGraph",
        query_defect_class="Node",
        query_fn="connected_src",
        target_id="sink_pool",
        top_k=1,
    )
    assert gate_ok["leontief_weight_allowed"] is True
    assert gate_ok["confirmed_paths"][0]["path"] == ["connected_src", "sink_pool"]


def test_identical_arrow_export_for_leontief_and_no_hardcoded_password(tmp_path: Path, monkeypatch) -> None:
    mem_a = tmp_path / "mem_a"
    mem_b = tmp_path / "mem_b"
    mem_a.mkdir()
    mem_b.mkdir()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "ipc"))

    nodes = [
        {"node_id": "navi_prime::pool", "protocol_name": "NAVI_Prime", "module_name": "pool", "function_name": "borrow"},
        {"node_id": "cetus_clmm::swap", "protocol_name": "Cetus_CLMM", "module_name": "pool", "function_name": "swap"},
    ]
    edges = [
        {"edge_id": "e1", "source_id": "navi_prime::pool", "target_id": "cetus_clmm::swap", "edge_type": "ORACLE", "weight": 0.4},
    ]

    res_a = recompute_leontief_priors_from_graph(mem_a, nodes, edges)
    res_b = recompute_leontief_priors_from_graph(mem_b, nodes, edges)

    assert Path(res_a["arrow_path"]).is_file()
    assert Path(res_a["sbf_path"]).is_file()
    assert len(res_a["snapshot_sha256"]) == 64
    assert len(res_b["snapshot_sha256"]) == 64

    with pa.memory_map(str(res_a["arrow_path"]), "r") as src_a:
        tbl_a = pa_ipc.open_file(src_a).read_all()
    with pa.memory_map(str(res_b["arrow_path"]), "r") as src_b:
        tbl_b = pa_ipc.open_file(src_b).read_all()

    assert tbl_a.num_rows == tbl_b.num_rows == 17
    for col in ("target_key", "move_package_digest", "bounded_e1_prior", "stage_effort_x", "adjoint_y"):
        assert tbl_a.column(col).to_pylist() == tbl_b.column(col).to_pylist()
    assert shadow_pc_node.DEFAULT_NEO4J_URI.startswith("bolt://192.168.178.41:7687")
    assert "shadow2026!" not in Path("scripts/shadow_pc_node.py").read_text(encoding="utf-8")
