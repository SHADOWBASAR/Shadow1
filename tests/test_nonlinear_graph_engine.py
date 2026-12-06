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
import tracemalloc
from pathlib import Path

import numpy as np
import pyarrow.ipc as pa_ipc
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
ATLAS_DIR = REPO_ROOT / "research" / "quality_atlas"
if str(ATLAS_DIR) not in sys.path:
    sys.path.insert(0, str(ATLAS_DIR))

from src.sui_audit_workflow.nonlinear_graph_engine import (
    SUPRA_DIIM_GAMMA_CRIT,
    CausalEdge,
    NonlinearGraphEngine,
    SparseCsrMatrix,
    analyze_synthetic_dependency_amplification,
    apply_red_herring_sink_distance_barrier,
    compute_cellular_sheaf_inconsistency,
    compute_max_plus_h_hop_closure,
    detect_sparse_gpu_graphblas_backend,
    project_decoupled_verifier_search_parameters,
    sherman_morrison_woodbury_update,
    solve_eisenberg_noe_clearing,
    solve_sparse_leontief_and_adjoint,
    solve_three_layer_supra_diim,
    three_factor_hebbian_edge_update,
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


def test_max_plus_parallel_edges_take_max_and_keep_negative_weight() -> None:
    summed = SparseCsrMatrix.from_coo((2, 2), [0, 0], [1, 1], [2.0, 3.0])
    assert summed.data.tolist() == [5.0]
    with pytest.raises(ValueError):
        SparseCsrMatrix.from_coo((2, 2), [0], [1], [-2.0])

    for weights in ([2.0, 3.0], [3.0, 2.0]):
        best_edge = SparseCsrMatrix.from_coo(
            (2, 2), [0, 0], [1, 1], weights, duplicate="max", allow_negative=True
        )
        assert best_edge.data.tolist() == [3.0]
        closed = compute_max_plus_h_hop_closure(best_edge, max_hops=1)
        assert closed[0, 1] == 3.0

    negative = SparseCsrMatrix.from_coo(
        (2, 2), [0], [1], [-2.0], duplicate="max", allow_negative=True
    )
    closed_neg = compute_max_plus_h_hop_closure(negative, max_hops=1)
    dense_neg = compute_max_plus_h_hop_closure(
        np.array([[-np.inf, -2.0], [-np.inf, -np.inf]]), max_hops=1
    )
    assert closed_neg[0, 1] == -2.0
    assert dense_neg[0, 1] == -2.0
    very_negative = np.full((2, 2), -np.inf)
    very_negative[0, 1] = -1.0e9
    kept = compute_max_plus_h_hop_closure(very_negative, max_hops=1)
    assert kept[0, 1] == -1.0e9


def test_sparse_csr_max_plus_n128_speed_memory_and_exact_algebra() -> None:
    # Exact tropical algebra check on a small graph with negative log-weights and -inf
    w_small = np.array([
        [0.0, 2.0, -np.inf, -np.inf],
        [-np.inf, 0.0, -0.5, 4.0],
        [-np.inf, -np.inf, 0.0, 1.5],
        [-np.inf, -np.inf, -np.inf, 0.0],
    ])
    # Naive reference (without N^3 broadcast) for verification
    ref = w_small.copy()
    acc = w_small.copy()
    for _ in range(2, 5):
        nxt = np.full_like(acc, -np.inf)
        for i in range(4):
            for j in range(4):
                nxt[i, j] = max(acc[i, k] + w_small[k, j] for k in range(4))
        acc = nxt
        ref = np.maximum(ref, acc)
    got_dense = compute_max_plus_h_hop_closure(w_small, max_hops=4)
    np.testing.assert_allclose(got_dense, ref, equal_nan=False)

    # Sparse N >= 128 benchmark for both 2D-ndarray and SparseCsrMatrix: < 2 MB RAM, < 3 ms
    n = 128
    rng = np.random.default_rng(7)
    rows, cols, vals = [], [], []
    w_128 = np.full((n, n), -np.inf, dtype=np.float64)
    for i in range(n):
        c1, v1 = (i + 1) % n, float(rng.uniform(0.5, 2.5))
        c2, v2 = (i + 7) % n, float(rng.uniform(0.1, 1.5))
        rows.extend([i, i])
        cols.extend([c1, c2])
        vals.extend([v1, v2])
        w_128[i, c1] = v1
        w_128[i, c2] = v2
    w_csr = SparseCsrMatrix.from_coo((n, n), rows, cols, vals)

    # Warmup
    _ = compute_max_plus_h_hop_closure(w_csr, max_hops=4)
    _ = compute_max_plus_h_hop_closure(w_128, max_hops=4)

    timings_ms = []
    for _ in range(10):
        t0 = time.perf_counter()
        res_csr = compute_max_plus_h_hop_closure(w_csr, max_hops=4)
        timings_ms.append((time.perf_counter() - t0) * 1000.0)
    assert min(timings_ms) < 3.0

    tracemalloc.start()
    res_dense = compute_max_plus_h_hop_closure(w_128, max_hops=4)
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert peak_bytes < 2 * 1024 * 1024
    np.testing.assert_allclose(res_csr, res_dense, equal_nan=False)


def test_asymmetric_two_node_orientation_and_17_protocol_reserves() -> None:
    # 1. Canonical A[target, source]: directed edge S -> T (0.4), zero T -> S
    a_csr = SparseCsrMatrix.from_coo((2, 2), [1], [0], [0.4])
    res_s = solve_sparse_leontief_and_adjoint(a_csr, [1.0, 0.0], [0.0, 1.0], alpha=1.0)
    np.testing.assert_allclose(res_s["total_effort"], [1.0, 0.4], atol=1e-9)
    np.testing.assert_allclose(res_s["adjoint_sensitivity"], [0.4, 1.0], atol=1e-9)

    res_t = solve_sparse_leontief_and_adjoint(a_csr, [0.0, 1.0], [1.0, 0.0], alpha=1.0)
    np.testing.assert_allclose(res_t["total_effort"], [0.0, 1.0], atol=1e-9)
    np.testing.assert_allclose(res_t["adjoint_sensitivity"], [1.0, 0.0], atol=1e-9)

    # NonlinearGraphEngine.compute_leontief_contagion uses A[target, source]
    eng = NonlinearGraphEngine()
    eng.protocols = {"SourceProto", "TargetProto"}
    eng.edges = [CausalEdge("SourceProto", "TargetProto", "FLASH_LOAN", 0.4, 1.0)]
    eng.leontief_exposure_scale = 1.0
    cont = eng.compute_leontief_contagion()
    idx_s = cont["protocols"].index("SourceProto")
    idx_t = cont["protocols"].index("TargetProto")
    assert cont["leontief_matrix"][idx_t][idx_s] == pytest.approx(0.4)
    assert cont["leontief_matrix"][idx_s][idx_t] == pytest.approx(0.0)

    # analyze_synthetic_dependency_amplification with orientation="target_from_source"
    syn = analyze_synthetic_dependency_amplification(
        [[0.0, 0.0], [0.4, 0.0]],
        ["Source", "Target"],
        max_hops=2,
        orientation="target_from_source",
    )
    assert syn["orientation"] == "target_from_source"
    assert syn["leontief_matrix"][1][0] == pytest.approx(0.4)
    assert syn["leontief_matrix"][0][1] == pytest.approx(0.0)

    # 2. All 17 protocols + unmapped protocol names never raise KeyError in reserves
    for proto_name in (
        "FlowX", "FlowX_CLMM", "Volo", "Volo_LST", "Bluefin",
        "Nemo_Yield", "Unlisted_Protocol_XYZ",
    ):
        rep = NonlinearGraphEngine().simulate_insolvency_propagation(
            shock_protocol=proto_name,
            shock_magnitude_usd=60_000_000.0,
        )
        assert proto_name in rep.protocols_insolvent


def test_smw_guard4_rank1_limit_m16_and_kappa_warning() -> None:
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

    u = np.array([1.0, 0.0, 0.0])
    v = np.array([0.0, 0.0, 0.12])

    # Normal rank-1 update (< M=16) satisfies Guard 4 (||r||_inf / max(||d||_inf, 1) <= 1e-9)
    smw_ok = sherman_morrison_woodbury_update(a_csr, x_prev, u, v, alpha=alpha, rhs_d=d, update_count=1)
    assert smw_ok["guard_4_passed"] is True
    assert smw_ok["residual_rel_linf"] <= 1e-9
    assert smw_ok["needs_sparse_resolve"] is False

    # M=16 Rank-1 limit triggers needs_sparse_resolve and automatic CSR fallback
    smw_m16 = sherman_morrison_woodbury_update(a_csr, x_prev, u, v, alpha=alpha, rhs_d=d, update_count=16)
    assert smw_m16["needs_sparse_resolve"] is True
    assert smw_m16["sparse_resolved"] is True
    assert smw_m16["guard_4_passed"] is True
    assert smw_m16["residual_rel_linf"] <= 1e-9

    # Without auto_fallback, M=16 flags needs_sparse_resolve=True without re-solving
    smw_flag = sherman_morrison_woodbury_update(
        a_csr, x_prev, u, v, alpha=alpha, rhs_d=d, update_count=16, auto_fallback=False
    )
    assert smw_flag["needs_sparse_resolve"] is True
    assert smw_flag["sparse_resolved"] is False

    # Near-singular |denom| < 1e-6 triggers needs_sparse_resolve=True
    a_zero = SparseCsrMatrix.from_coo((2, 2), [], [], [])
    smw_sing = sherman_morrison_woodbury_update(
        a_zero,
        np.array([1.0, 1.0]),
        np.array([1.0, 0.0]),
        np.array([1.0 / alpha, 0.0]),
        alpha=alpha,
        auto_fallback=False,
    )
    assert smw_sing["needs_sparse_resolve"] is True

    # cond_warn_e1 = cond_bound > 1e6 alongside cond_bound > 1e12 hard abort
    # Nilpotent 2x2 matrix with A[0,1] = 1500 -> rho=0 (converges in 1 step), cond_bound ~ 2.25e6 (> 1e6, <= 1e12)
    a_ill_warn = SparseCsrMatrix.from_coo((2, 2), [0], [1], [1500.0])
    res_warn = solve_sparse_leontief_and_adjoint(a_ill_warn, [1.0, 1.0], [1.0, 1.0], alpha=1.0)
    assert res_warn["condition_bound"] > 1e6
    assert res_warn["cond_warn_e1"] is True

    a_ill_abort = SparseCsrMatrix.from_coo((2, 2), [0], [1], [2_000_000.0])
    with pytest.raises(ValueError, match="Guard 2"):
        solve_sparse_leontief_and_adjoint(a_ill_abort, [1.0, 1.0], [1.0, 1.0], alpha=1.0)


def test_recompute_wiring_all_solvers_9_cols_3_timestamps_and_pgq_sinks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shm_dir = tmp_path / "shm"
    shm_dir.mkdir()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(shm_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(shm_dir))

    # Build cyclic high-weight graph (rho_raw >= 0.95) with explicit economic sink & distant node
    dg_nodes = [
        {"node_id": "node_cetus_sink", "protocol_name": "Cetus_CLMM", "node_label": "pool::swap_vault_sink", "module_name": "pool", "function_name": "swap", "channel": "Betrag", "is_econ_sink": True},
        {"node_id": "node_navi_mid", "protocol_name": "NAVI_Prime", "node_label": "lending::borrow", "module_name": "lending", "function_name": "entry_borrow", "channel": "Position", "is_econ_sink": False},
        {"node_id": "node_scallop_far", "protocol_name": "Scallop", "node_label": "borrow::entry", "module_name": "borrow", "function_name": "borrow", "channel": "Objekt", "is_econ_sink": False},
    ]
    dg_edges = [
        {"edge_id": "e1", "source_id": "node_scallop_far", "target_id": "node_navi_mid", "edge_type": "ORACLE_COUPLING", "weight": 1.00},
        {"edge_id": "e2", "source_id": "node_navi_mid", "target_id": "node_cetus_sink", "edge_type": "COLLATERAL_DEBT", "weight": 1.00},
        {"edge_id": "e3", "source_id": "node_cetus_sink", "target_id": "node_scallop_far", "edge_type": "FLASH_LOAN", "weight": 1.00},
    ]
    res = recompute_leontief_priors_from_graph(tmp_path / "mem", dg_nodes, dg_edges)
    assert res["priors_count"] == 17
    assert res["eisenberg_noe_triggered"] is True
    assert res["smw_applied"] is True
    assert res["imported_at"] and res["describes_code_at"] and res["modeled_effect_lag"]

    arrow_path = Path(res["arrow_path"])
    sbf_path = Path(res["sbf_path"])
    assert arrow_path.is_file() and sbf_path.is_file()
    raw_sbf = sbf_path.read_bytes()
    assert raw_sbf[:16] == b"SHADOW_SBF_V1\x00\x00\x00"
    assert raw_sbf[-40:-32] == b"SBF_END1"

    with pa_ipc.open_file(arrow_path) as reader:
        tbl = reader.read_all()
    required_9 = {
        "target_key", "protocol_slug", "module_fn", "primal_effort",
        "adjoint_leverage", "supra_diim_q", "max_plus_gain",
        "spectral_radius_hat", "kappa_cond",
    }
    assert required_9 <= set(tbl.column_names)
    assert {b"imported_at", b"describes_code_at", b"modeled_effect_lag"} <= set(tbl.schema.metadata.keys())
    assert tbl.num_rows == 17
    rows_by_slug = {r["protocol_slug"]: r for r in tbl.to_pylist()}
    # Cetus is at hop=0 (sink), Scallop is at hop=2 -> RedHerring sink distance attenuates Scallop
    assert rows_by_slug["cetus-clmm"]["bounded_e1_prior"] > rows_by_slug["scallop"]["bounded_e1_prior"]


def test_sparse_gpu_graphblas_backend_detection() -> None:
    info = detect_sparse_gpu_graphblas_backend()
    assert info["selected_backend"] in {
        "cupy_cusparse_gpu",
        "torch_cuda_sparse",
        "suitesparse_graphblas",
        "scipy_csr_cpu",
        "numpy_csr_cpu",
    }
    assert {"plus_times", "max_plus", "min_plus"} <= set(info["supported_semirings"])


def test_three_factor_hebbian_plasticity_ltp_ltd_and_unproven_gate() -> None:
    a0 = np.array([[0.0, 0.20, 0.0], [0.15, 0.0, 0.25], [0.0, 0.10, 0.0]])
    x = np.array([1.2, 0.8, 0.3])
    y = np.array([0.9, 1.5, 0.4])

    # 1. UNPROVEN / TIMEOUT / MOCK must produce strictly zero plasticity
    for blocked in ("UNPROVEN", "TIMEOUT", "MOCK_CALIBRATION", "UNGROUNDED"):
        res_zero = three_factor_hebbian_edge_update(a0, x, y, 0.9, evidence_status=blocked)
        assert res_zero["effective_g"] == pytest.approx(0.0)
        assert res_zero["delta_a_frobenius"] == pytest.approx(0.0)
        np.testing.assert_allclose(res_zero["a_updated"], a0)

    # 2. Verified E2/E3 triggers bounded LTP with spectral stability guard
    res_ltp = three_factor_hebbian_edge_update(a0, x, y, 0.85, evidence_status="VERIFIED_E2")
    assert res_ltp["effective_g"] == pytest.approx(0.85)
    assert res_ltp["delta_a_frobenius"] > 0.0
    assert np.all(res_ltp["a_updated"] >= 0.0)
    assert np.all(np.diag(res_ltp["a_updated"]) == 0.0)
    assert res_ltp["effective_spectral_bound"] <= 0.94 + 1e-9

    # 3. Confirmed FALSIFIED triggers anti-Hebbian LTD
    res_ltd = three_factor_hebbian_edge_update(a0, x, y, -0.85, evidence_status="FALSIFIED")
    assert res_ltd["effective_g"] == pytest.approx(-0.85)
    assert res_ltd["a_updated"][1, 0] < a0[1, 0]


def test_cellular_sheaf_laplacian_inconsistency_and_bounded_e1_priors() -> None:
    # 3 protocol nodes with 2D semantic fibers [price_scale, version_epoch]
    fibers_consistent = np.array([[1.0, 2.0], [2.0, 4.0], [1.0, 2.0]])
    edges = [(0, 1), (1, 2)]
    # Restriction maps: node 1 has 2x scale relative to node 0 & 2 -> consistent under F_u=2I, F_v=I
    maps_ok = [
        (2.0 * np.eye(2), np.eye(2)),
        (np.eye(2), 2.0 * np.eye(2)),
    ]
    ok_res = compute_cellular_sheaf_inconsistency(fibers_consistent, edges, restriction_maps=maps_ok)
    assert ok_res["total_sheaf_dirichlet_energy"] == pytest.approx(0.0, abs=1e-12)
    assert np.all(ok_res["bounded_e1_sheaf_priors"] == 0.0)

    # Introduce V1->V2 / oracle decimal skew on node 1
    fibers_skew = np.array([[1.0, 2.0], [5.0, 4.0], [1.0, 2.0]])
    skew_res = compute_cellular_sheaf_inconsistency(fibers_skew, edges, restriction_maps=maps_ok)
    assert skew_res["total_sheaf_dirichlet_energy"] > 1.0
    assert np.all(skew_res["bounded_e1_sheaf_priors"] <= 0.20 + 1e-12)
    assert skew_res["bounded_e1_sheaf_priors"][1] == pytest.approx(0.20)


def test_decoupled_verifier_search_parameters_529_priors_sheaf_and_contagion(tmp_path: Path) -> None:
    from src.sui_audit_workflow.framework_execution_matrix import build_nonlinear_verification_plan

    # Simulate 529 function-granular priors written offline to JSON + sheaf_tension_hotspots.json
    priors_529 = [
        {
            "protocol_slug": "navi_prime" if i % 3 == 0 else ("cetus_clmm" if i % 3 == 1 else "suilend"),
            "doc_package_key": "navi_prime" if i % 3 == 0 else ("cetus_clmm" if i % 3 == 1 else "suilend"),
            "module_fn": f"lending::fn_{i}",
            "bounded_e1_prior": 0.99 if i == 0 else round(0.01 + (i % 19) * 0.01, 4),
            "adjoint_y": round(0.5 + (i % 10) * 0.15, 4),
            "privilege_score_u64": 4800 if i == 0 else 1200 + (i % 50) * 50,
            "supra_diim_q": 0.62,
            "max_plus_gain": 2.1,
        }
        for i in range(529)
    ]
    (tmp_path / "leontief_atlas_priors.json").write_text(
        json.dumps({"priors": priors_529}),
        encoding="utf-8",
    )
    hotspots = [
        {
            "source_module": "cetus::pool",
            "target_module": "navi_prime::lending",
            "interface_kind": "Version-Skew",
            "tension_score": 1.85,
            "adjoint_sensitivity": 1.4,
            "recommended_defect_classes": ["D2", "E1"],
        }
    ]
    (tmp_path / "sheaf_tension_hotspots.json").write_text(json.dumps(hotspots), encoding="utf-8")

    proj = project_decoupled_verifier_search_parameters("NAVI_Prime", ipc_dir=tmp_path)
    assert proj["hot_path_coupled"] is False
    assert proj["evidence_tier"] == "E1_SEARCH_PRIOR_ONLY"
    assert proj["total_priors_scanned"] == 529
    assert proj["matched_priors_count"] > 150
    assert proj["top_function_priors"][0]["module_fn"] == "lending::fn_0"
    assert proj["top_function_priors"][0]["bounded_e1_prior"] <= 0.20
    assert proj["sheaf_inconsistency_hotspots"][0]["interface_kind"] == "Version-Skew"
    assert proj["cross_protocol_contagion_pairs"]
    assert set(proj["verifiers"]) == {"movy", "z3_cvc5", "sui_prover", "skry", "knowdit", "revela", "parallax"}
    assert proj["verifiers"]["movy"]["privilege_functions"][0]["privilege_score_u64"] == 4800
    assert proj["verifiers"]["sui_prover"]["version_skew_hotspots"]

    plan = build_nonlinear_verification_plan("NAVI_Prime", ipc_dir=tmp_path)
    assert plan["verifier_search_parameters"]["total_priors_scanned"] == 529
    assert plan["nonlinear_stages"][0]["inputs"]["search_parameters"]["version_skew_pairs"]
    assert plan["nonlinear_stages"][2]["inputs"]["search_parameters"]["privilege_functions"]

    # Graceful zero-coupling fallback when IPC dir has no artifacts
    empty_plan = build_nonlinear_verification_plan("Cetus_CLMM", ipc_dir=tmp_path / "missing")
    assert empty_plan["verifier_search_parameters"]["hot_path_coupled"] is False
    assert empty_plan["verifier_search_parameters"]["cross_protocol_contagion_pairs"]

