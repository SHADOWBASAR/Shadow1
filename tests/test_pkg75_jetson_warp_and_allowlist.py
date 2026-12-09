"""Regression suite for PKG-75: Jetson Warp + cuSPARSE Domain-Gap Worker, Neo4j Auth, 17-Proto Exporter & Index Allowlist."""

from __future__ import annotations

import json
import math
from pathlib import Path
import pytest

from scripts.monitoring import shadow_prometheus_exporter as exp
from scripts.ops.run_jetson_cuda_leontief_worker import (
    build_domain_knowledge_csr_graph,
    compute_cpu_domain_gap_coboundary_csr,
    compute_warp_domain_gap_coboundary_csr,
    run_jetson_leontief_pipeline,
    verify_numerical_guards,
)
from scripts.shadow_pc_node import ShadowPcWorkerNode


def test_domain_knowledge_csr_graph_and_bounded_priors(tmp_path: Path) -> None:
    dom = build_domain_knowledge_csr_graph(max_nodes=128)
    n = len(dom["nodes"])
    assert n >= 64
    assert len(dom["row_offsets"]) == n + 1
    assert len(dom["values"]) > n

    res = run_jetson_leontief_pipeline(
        output_dir=tmp_path,
        alpha=0.85,
        max_iters=160,
        tol=1e-9,
        force_cpu=True,
        use_domain_graph=True,
        max_domain_nodes=128,
        checkpoint_seq=341_905_794,
    )
    assert res["status"] == "SUCCESS"
    assert res["row_count"] == n
    assert res["checkpoint_seq"] == 341_905_794
    assert len(res["snapshot_sha256"]) == 64
    assert int(res["snapshot_sha256"], 16) != 0
    assert res["guards"]["all_guards_passed"] is True
    assert res["guards"]["primal_res_linf"] <= 1e-9
    assert res["guards"]["adjoint_res_linf"] <= 1e-9
    assert res["domain_gap_count"] > 0

    priors_doc = json.loads((tmp_path / "leontief_atlas_priors.json").read_text(encoding="utf-8"))
    scores = [float(r["e1_prior_raw"]) for r in priors_doc["priors"]]
    assert min(scores) >= 0.008 - 1e-12
    assert max(scores) <= 0.198 + 1e-12
    assert len({round(s, 6) for s in scores}) >= 10

    gaps_doc = json.loads((tmp_path / "domain_gap_hypotheses.json").read_text(encoding="utf-8"))
    assert gaps_doc["snapshot_sha256"] == res["snapshot_sha256"]
    assert len(gaps_doc["top_domain_gaps"]) > 0


def test_coboundary_cpu_fallback_parity() -> None:
    dom = build_domain_knowledge_csr_graph(max_nodes=48)
    n = len(dom["nodes"])
    cpu_t, cpu_m = compute_cpu_domain_gap_coboundary_csr(
        n,
        dom["row_offsets"],
        dom["col_indices"],
        dom["values"],
        dom["d"],
        dom["c"],
        0.85,
        dom["req_masks"],
        dom["has_masks"],
    )
    fb = compute_warp_domain_gap_coboundary_csr(
        n,
        dom["row_offsets"],
        dom["col_indices"],
        dom["values"],
        dom["d"],
        dom["c"],
        0.85,
        dom["req_masks"],
        dom["has_masks"],
        force_cpu=True,
    )
    assert fb["warp_used"] is False
    for a, b in zip(cpu_t.tolist(), fb["tension"].tolist()):
        assert math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)
    assert cpu_m.tolist() == fb["missing_masks"].tolist()


def test_guard_4_rejects_linf_violation() -> None:
    import numpy as np

    a = np.array([[0.0, 0.2], [0.1, 0.0]], dtype=np.float64)
    d = np.array([1.0, 1.0], dtype=np.float64)
    c = np.array([1.0, 1.0], dtype=np.float64)
    x = np.linalg.solve(np.eye(2) - 0.85 * a, d)
    y = np.linalg.solve(np.eye(2) - 0.85 * a.T, c)
    with pytest.raises(ValueError, match="Guard 4 FAILED"):
        verify_numerical_guards(
            a,
            x,
            y,
            d,
            c,
            0.85,
            primal_res_l1=1e-11,
            adjoint_res_l1=1e-11,
            keys=["cetus::swap", "navi::borrow"],
            primal_res_linf=5e-7,
        )


def test_pc_node_neo4j_missing_credentials_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    monkeypatch.delenv("NEO4J_AUTH", raising=False)
    import scripts.shadow_pc_node as pc_mod

    monkeypatch.setattr(pc_mod, "DEFAULT_NEO4J_PASSWORD", "")
    node = ShadowPcWorkerNode(neo4j_uri="bolt://127.0.0.1:7687", auth=None)
    if pc_mod.GraphDatabase is not None:
        with pytest.raises(PermissionError, match="MISSING_NEO4J_CREDENTIALS"):
            node.get_neo4j_driver()


def test_exporter_retains_12_movy_targets_and_17_canonical_protocols() -> None:
    assert len(exp.MOVY_TARGETS) == 12
    assert len(exp.CANONICAL_PROTOCOLS_17) == 17
    for req in ("kriya", "flowx", "volo", "nemo", "haedal", "typus", "wormhole_bridge"):
        assert req in exp.CANONICAL_PROTOCOLS_17
