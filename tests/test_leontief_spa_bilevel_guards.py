"""TRACK-03 (PKG-148D-T3): SPA, Bilevel Stress-Test LP, worker Guard-5/tier contracts.

Synthetic, offline, deterministic fixtures only; no production DB/VM/graph access
and 0 Mainnet TX. Every operator runs under the 5 fail-closed Leontief guards
(rho < 1-1e-10, kappa <= 1e6 warn / <= 1e12 abort, min x >= -1e-9, relative
residual <= 1e-9, explicit A[target, source] orientation).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.sui_audit_workflow.nonlinear_graph_engine import (
    SparseCsrMatrix,
    bilevel_stress_test_lp,
    structural_path_analysis,
)
from scripts.ops.run_jetson_cuda_leontief_worker import (
    select_solver_tier,
    verify_numerical_guards,
)


def _cycle_matrix() -> np.ndarray:
    # A[target, source]: directed cycle 0 -> 1 -> 2 -> 0.
    a = np.zeros((3, 3), dtype=np.float64)
    a[1, 0] = 0.5
    a[2, 1] = 0.4
    a[0, 2] = 0.2
    return a


def test_spa_per_pair_influence_matches_dense_inverse_and_orientation():
    a = _cycle_matrix()
    res = structural_path_analysis(a, alpha=0.5, max_hops=24)
    assert res["orientation"] == "A[target, source]"
    assert res["truncated"] is False
    inv = np.linalg.inv(np.eye(3) - 0.5 * a)
    exact = inv - np.eye(3)
    got = {(p["target"], p["source"]): p["influence"] for p in res["per_pair_influence"]}
    for t in range(3):
        for s in range(3):
            assert abs(got.get((t, s), 0.0) - float(exact[t, s])) <= 1e-9, (t, s)
    guards = res["guards"]
    assert guards["all_guards_passed"] is True
    assert 0.0 <= guards["guard1_rho_hat"] < 1.0 - 1e-10
    assert guards["guard4_mass_residual"] <= 1e-9  # Neumann reference tolerance
    assert guards["guard4_tail_bound"] <= 1e-9
    assert guards["guard4_pair_residual"] is not None and guards["guard4_pair_residual"] <= 1e-9
    # Orientation: the direct edge 0 -> 1 lives at A[1, 0], so influence (1, 0)
    # strictly dominates the reverse direction (no 1-hop reverse term).
    assert got[(1, 0)] > got[(0, 1)]
    assert got[(1, 0)] >= 0.25
    top = res["top_paths"][0]
    assert top["path"] == [0, 1]
    assert top["hops"] == 1
    assert top["weight"] == pytest.approx(0.25, abs=1e-12)
    # 1-hop mass is exactly alpha * sum of coefficients.
    assert res["hop_mass"][1] == pytest.approx(0.5 * (0.5 + 0.4 + 0.2), rel=1e-9)


def test_spa_dense_and_csr_inputs_agree():
    a = _cycle_matrix()
    csr = SparseCsrMatrix.from_coo((3, 3), [1, 2, 0], [0, 1, 2], [0.5, 0.4, 0.2])
    res_dense = structural_path_analysis(a, alpha=0.5, max_hops=16)
    res_csr = structural_path_analysis(csr, alpha=0.5, max_hops=16)
    d_dense = {(p["target"], p["source"]): p["influence"] for p in res_dense["per_pair_influence"]}
    d_csr = {(p["target"], p["source"]): p["influence"] for p in res_csr["per_pair_influence"]}
    assert d_dense.keys() == d_csr.keys()
    for key, value in d_dense.items():
        assert value == pytest.approx(d_csr[key], abs=1e-12)


def test_spa_reports_honest_truncation_and_fails_closed():
    res = structural_path_analysis(_cycle_matrix(), alpha=0.5, max_hops=24, max_paths=5)
    assert res["truncated"] is True
    assert res["guards"]["all_guards_passed"] is False  # incomplete census is not verified
    assert res["paths_explored"] <= 6

    with pytest.raises(ValueError, match="Guard 1"):
        structural_path_analysis(np.full((2, 2), 0.9), alpha=0.9)
    with pytest.raises(ValueError, match="non-negative"):
        structural_path_analysis(np.array([[0.0, -0.1], [0.2, 0.0]]))
    with pytest.raises(ValueError, match="max_hops"):
        structural_path_analysis(_cycle_matrix(), max_hops=0)


def test_bilevel_greedy_is_exact_with_duality_certificate():
    rng = np.random.default_rng(20261225)
    n = 6
    a = rng.uniform(0.0, 0.15, size=(n, n))
    np.fill_diagonal(a, 0.0)
    c = rng.uniform(0.5, 2.0, size=n)
    res = bilevel_stress_test_lp(a, c, alpha=0.7, shock_budget=2.0, per_node_shock_cap=0.8)
    assert res["solver"] == "adjoint_greedy_exact"
    assert res["certified_optimal"] is True
    assert res["guards"]["all_guards_passed"] is True
    assert float(np.sum(res["shock_allocation"])) <= 2.0 + 1e-12
    assert float(np.max(res["shock_allocation"])) <= 0.8 + 1e-12
    assert res["adjoint_identity_gap"] <= 1e-9
    # Greedy optimality: no higher-leverage node may remain underfilled.
    y = res["adjoint_leverage"]
    d = res["shock_allocation"]
    for j in range(n):
        for k in range(n):
            if d[j] > 1e-12 and d[k] < 0.8 - 1e-12 and y[k] > y[j] + 1e-12:
                pytest.fail("greedy allocation left a higher-leverage node underfilled")


def test_bilevel_capacity_lp_binds_and_reduces_damage():
    pytest.importorskip("scipy.optimize", reason="scipy required for capacity LP")
    n = 5
    a = np.zeros((n, n))
    a[1, 0] = 0.6
    a[2, 1] = 0.5
    a[3, 2] = 0.4
    a[4, 3] = 0.3
    c = np.array([0.0, 0.0, 0.0, 0.0, 1.0])
    cap = np.full(n, 10.0)
    cap[4] = 0.02  # bind the most damaging response node
    res = bilevel_stress_test_lp(
        a, c, alpha=0.8, shock_budget=5.0, per_node_shock_cap=5.0, response_capacity=cap
    )
    assert res["solver"] == "scipy_highs_capacity_lp"
    assert res["certified_optimal"] is True
    assert res["guards"]["all_guards_passed"] is True
    assert float(res["response"][4]) <= 0.02 + 1e-7
    assert res["damage"] <= 0.02 + 1e-7
    uncon = bilevel_stress_test_lp(a, c, alpha=0.8, shock_budget=5.0, per_node_shock_cap=5.0)
    assert uncon["damage"] > res["damage"] + 1e-6


def test_bilevel_zero_budget_and_fail_closed_inputs():
    res = bilevel_stress_test_lp(_cycle_matrix(), np.ones(3), alpha=0.5, shock_budget=0.0)
    assert float(np.sum(res["shock_allocation"])) == 0.0
    assert res["damage"] == 0.0
    assert res["certified_optimal"] is True

    with pytest.raises(ValueError, match="shock_budget"):
        bilevel_stress_test_lp(_cycle_matrix(), shock_budget=-1.0)
    with pytest.raises(ValueError, match="Guard 1"):
        bilevel_stress_test_lp(np.full((2, 2), 0.9), alpha=0.99)
    with pytest.raises(ValueError, match="n <= 64"):
        bilevel_stress_test_lp(np.eye(70) * 0.1, response_capacity=np.ones(70))
    with pytest.raises(ValueError, match="cost_vector"):
        bilevel_stress_test_lp(_cycle_matrix(), cost_vector=[-1.0, 0.0, 0.5])


def test_worker_guard5_identity_uses_move_package_digest():
    keys = ["proto_a::fn1", "proto_b::fn2"]
    dense = np.zeros((2, 2))
    dense[1, 0] = 0.2
    x = np.ones(2)
    y = np.ones(2)
    d = np.array([1.0, 0.5])
    c = np.ones(2)

    ok = verify_numerical_guards(
        dense, x, y, d, c, 0.5, 1e-12, 1e-12, keys,
        primal_res_linf=1e-12, adjoint_res_linf=1e-12,
        move_package_digests=["0x" + "bb" * 32, "0x" + "cc" * 32],
    )
    assert ok["guard_5_orientation"] is True
    assert ok["cond_warn_e1"] is False

    # doc_package_key == move_package_digest must fail closed (identity law).
    with pytest.raises(ValueError, match="Guard 5"):
        verify_numerical_guards(
            dense, x, y, d, c, 0.5, 1e-12, 1e-12, keys,
            primal_res_linf=1e-12, adjoint_res_linf=1e-12,
            move_package_digests=["0x" + "aa" * 32, "proto_b"],
        )
    with pytest.raises(ValueError, match="move_package_digests must match"):
        verify_numerical_guards(
            dense, x, y, d, c, 0.5, 1e-12, 1e-12, keys,
            primal_res_linf=1e-12, adjoint_res_linf=1e-12,
            move_package_digests=["0x" + "aa" * 32],
        )


def test_worker_guard2_warn_tier_at_1e6_without_abort():
    near = np.array([[0.0, 1.0 - 1e-7], [1.0 - 1e-7, 0.0]])
    guards = verify_numerical_guards(
        near, np.ones(2), np.ones(2), np.ones(2), np.ones(2), 1.0, 1e-12, 1e-12,
        ["k1::f1", "k2::f2"], primal_res_linf=1e-12, adjoint_res_linf=1e-12,
    )
    assert guards["guard_2_kappa_1_max"] is True
    assert guards["cond_warn_e1"] is True  # 1e6 warn tier reached, 1e12 abort not
    assert guards["all_guards_passed"] is True


def test_three_tier_solver_threshold_contract():
    assert select_solver_tier(100, 50, cuda_available=False)["tier"] == "tier1_numpy_blas_cpu"
    assert select_solver_tier(100, 50, cuda_available=True, force_cpu=True)["tier"] == "tier1_numpy_blas_cpu"
    assert select_solver_tier(5_000, 20_000, cuda_available=True)["tier"] == "tier2_numpy_csr_cpu"
    assert select_solver_tier(5_000, 20_000, cuda_available=False)["tier"] == "tier2_numpy_csr_cpu"
    assert select_solver_tier(120_000, 150_000, cuda_available=True)["tier"] == "tier3_cuda_cusparse_fp64"
    # CUDA is selected strictly by the >= 100k-edge contract, not mere availability.
    assert select_solver_tier(17, 60, cuda_available=True)["tier"] == "tier1_numpy_blas_cpu"
    # Without CUDA, large graphs fall back to CPU CSR with an explicit reason.
    big_cpu = select_solver_tier(120_000, 150_000, cuda_available=False)
    assert big_cpu["tier"] == "tier2_numpy_csr_cpu"
    assert "fallback" in big_cpu["reason"]
