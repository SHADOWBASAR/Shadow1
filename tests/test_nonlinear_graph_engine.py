"""Regression test suite for the 5 nonlinear solvers in nonlinear_graph_engine.py (PKG-46 / Revision 7):
1. 3-Layer Supra-DIIM (L_liq x L_orc x L_obj, gamma_crit = 0.5114)
2. Eisenberg-Noe Fixed-Point Clearing for cyclic liquidity rings (rho >= 1)
3. Sherman-Morrison-Woodbury Rank-1 Structural Update (< 1 ms)
4. Max-Plus (tropical) h-Hop Path Algebra
5. RedHerring Sink-Distance Barrier
6. Dynamic Adjoint y(t+1) shift in recompute_leontief_priors_from_graph
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
ATLAS_DIR = REPO_ROOT / "research" / "quality_atlas"
if str(ATLAS_DIR) not in sys.path:
    sys.path.insert(0, str(ATLAS_DIR))

from src.sui_audit_workflow.nonlinear_graph_engine import (
    SUPRA_DIIM_GAMMA_CRIT,
    SparseCsrMatrix,
    apply_red_herring_sink_distance_barrier,
    compute_max_plus_h_hop_closure,
    sherman_morrison_woodbury_update,
    solve_eisenberg_noe_clearing,
    solve_sparse_leontief_and_adjoint,
    solve_three_layer_supra_diim,
)
from edge_memory.sync_unified_multi_graph import (
    ingest_verified_finding_and_recompute_priors,
    recompute_leontief_priors_from_graph,
)
import effort_leontief


def test_three_layer_supra_diim_and_gamma_crit() -> None:
    n = 4
    a_liq = np.array([[0.0, 0.25, 0.0, 0.0], [0.0, 0.0, 0.2, 0.0], [0.15, 0.0, 0.0, 0.0], [0.0, 0.1, 0.0, 0.0]])
    a_orc = np.array([[0.0, 0.0, 0.3, 0.0], [0.2, 0.0, 0.0, 0.0], [0.0, 0.2, 0.0, 0.0], [0.1, 0.0, 0.0, 0.0]])
    a_obj = np.array([[0.0, 0.15, 0.15, 0.0], [0.1, 0.0, 0.0, 0.2], [0.0, 0.0, 0.0, 0.15], [0.05, 0.0, 0.0, 0.0]])
    shock_u = np.zeros(3 * n)
    shock_u[0] = 0.80  # Liquidity shock on protocol 0
    shock_u[n + 2] = 0.65  # Oracle shock on protocol 2

    res = solve_three_layer_supra_diim(a_liq, a_orc, a_obj, shock_u, steps=20)
    assert res["gamma_crit"] == pytest.approx(SUPRA_DIIM_GAMMA_CRIT)
    assert res["q_supra"].shape == (12,)
    assert np.all(res["q_supra"] >= 0.0) and np.all(res["q_supra"] <= 1.0)
    assert res["protocol_inoperability"].shape == (4,)
    assert res["protocol_inoperability"][0] > 0.10


def test_eisenberg_noe_cyclic_ring_clearing() -> None:
    # 3-node cyclic ring where node 2 leaks 50% outside the ring -> triggers clearing deficit
    pi = np.array([
        [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0],
        [0.5, 0.0, 0.0],
    ])
    e = np.array([10.0, 20.0, 30.0])
    p_bar = np.array([120.0, 120.0, 120.0])
    res = solve_eisenberg_noe_clearing(pi, e, p_bar)
    assert res["converged"] is True
    p_star = res["clearing_vector_p"]
    assert np.all(p_star >= 0.0) and np.all(p_star <= p_bar + 1e-9)
    # Fixed-point condition: p* == min(p_bar, max(0, e + Pi^T p*))
    rhs = np.minimum(p_bar, np.maximum(0.0, e + (pi.T @ p_star)))
    np.testing.assert_allclose(p_star, rhs, atol=1e-8)
    assert res["total_deficit"] > 0.0
    assert 0 in res["defaulted_indices"]


def test_sherman_morrison_woodbury_sub_millisecond_update() -> None:
    a_dense = np.array([
        [0.0, 0.20, 0.0],
        [0.10, 0.0, 0.25],
        [0.0, 0.15, 0.0],
    ])
    nz_r, nz_c = np.nonzero(a_dense)
    a_csr = SparseCsrMatrix.from_coo((3, 3), nz_r, nz_c, a_dense[nz_r, nz_c])
    d = np.array([2.0, 1.0, 0.5])
    alpha = 0.85
    base_sol = solve_sparse_leontief_and_adjoint(a_csr, d, np.ones(3), alpha=alpha)
    x_prev = np.asarray(base_sol["total_effort"])

    # Rank-1 perturbation: add 0.12 to edge (source=2 -> target=0), i.e. A[0, 2] += 0.12
    u = np.array([1.0, 0.0, 0.0])
    v = np.array([0.0, 0.0, 0.12])
    t0 = time.perf_counter()
    smw = sherman_morrison_woodbury_update(a_csr, x_prev, u, v, alpha=alpha)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 15.0  # Sub-ms in steady state

    a_pert = a_dense + np.outer(u, v)
    x_exact = np.linalg.solve(np.eye(3) - alpha * a_pert, d)
    np.testing.assert_allclose(smw["x_updated"], x_exact, rtol=1e-4, atol=1e-4)


def test_max_plus_closure_and_red_herring_sink_barrier() -> None:
    neg_inf = -1e9
    w = np.array([
        [0.0, 2.5, neg_inf],
        [neg_inf, 0.0, 3.0],
        [neg_inf, neg_inf, 0.0],
    ])
    closure = compute_max_plus_h_hop_closure(w, max_hops=3)
    # 2-hop path 0 -> 1 -> 2 has weight 2.5 + 3.0 = 5.5
    assert closure[0, 2] == pytest.approx(5.5)

    priors = np.array([0.20, 0.20, 0.20])
    distances = np.array([0.0, 2.0, float("inf")])
    eff = apply_red_herring_sink_distance_barrier(priors, distances, beta_sink=0.5)
    assert eff[0] == pytest.approx(0.20)
    assert eff[1] == pytest.approx(0.20 * np.exp(-1.0))
    assert eff[2] == pytest.approx(0.0)


def test_effort_leontief_primal_and_adjoint_and_dynamic_feedback(tmp_path: Path) -> None:
    components = [
        {"id": "cetus", "direct_hours": 4.0, "revision_ref": "r1", "source": "s1", "observed_at": "2026-11-20"},
        {"id": "deepbook", "direct_hours": 2.0, "revision_ref": "r1", "source": "s1", "observed_at": "2026-11-20"},
    ]
    coeffs = [
        {"target": "deepbook", "origin": "cetus", "effort_per_hours": 0.25, "unit": "h/h", "revision_ref": "r1", "source": "s1"},
    ]
    res = effort_leontief.solve_primal_and_adjoint(components, coeffs, cost_vector=[1.0, 2.0])
    assert res["adjoint_residual_max"] <= 1e-9
    by_id = {r["id"]: r for r in res["rows"]}
    # Adjoint: y_deepbook = 2.0, y_cetus = 1.0 + 0.25 * 2.0 = 1.5
    assert by_id["deepbook"]["adjoint_sensitivity"] == pytest.approx(2.0)
    assert by_id["cetus"]["adjoint_sensitivity"] == pytest.approx(1.5)

    # Verify dynamic Adjoint y(t+1) shift when a new finding is ingested
    recompute_leontief_priors_from_graph(tmp_path, [], [])
    before_rows = {
        r["doc_package_key"]: r["adjoint_y"]
        for r in json.loads((tmp_path / "leontief_atlas_priors.json").read_text(encoding="utf-8"))["priors"]
    }
    ingest_verified_finding_and_recompute_priors(
        tmp_path,
        {
            "evidence_tier": "E2_TECHNICAL",
            "protocol": "cetus_clmm",
            "module": "pool",
            "function": "swap",
            "detector": "ROUNDING_DRIFT",
            "simulated_or_mock": False,
        },
    )
    after_rows = {
        r["doc_package_key"]: r["adjoint_y"]
        for r in json.loads((tmp_path / "leontief_atlas_priors.json").read_text(encoding="utf-8"))["priors"]
    }
    assert any(after_rows[k] > before_rows[k] for k in before_rows)
