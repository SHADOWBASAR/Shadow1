"""PKG-78 Regression & 29,196-Node Scale Tests for the 8-Operator Proactive Leontief/Sheaf/Synergy Engine."""

from __future__ import annotations

import json
import math
import pathlib
import sys
from typing import List, Tuple

import numpy as np
import pyarrow as pa
import pyarrow.ipc as ipc
import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops.run_jetson_29k_cpg_warp_leontief import (
    _SparseOperator,
    _compute_reverse_bfs_sink_distances,
    _compute_vectorized_8subset_ptb_synergy,
    _solve_neumann_sparse,
    _solve_sparse_eisenberg_noe_clearing,
    _solve_sparse_max_plus_tropical,
    _solve_sparse_supra_diim_3layer,
    _solve_sparse_woodbury_rank1,
    solve_cpg_gpu_leontief,
)
from src.sui_audit_workflow.nonlinear_graph_engine import (
    SparseCsrMatrix,
    compute_ordered_8subset_ptb_synergy,
    solve_eisenberg_noe_clearing,
    solve_sparse_max_plus_tropical,
    solve_three_layer_supra_diim,
)


PROTOCOLS_17_SLUGS = (
    "navi_prime",
    "cetus_clmm",
    "deepbook_v3",
    "suilend",
    "scallop",
    "bucket_protocol",
    "pyth_network",
    "haedal_lst",
    "volo_lst",
    "aftermath",
    "bluefin",
    "typus",
    "turbos_finance",
    "kriya_dex",
    "flowx_clmm",
    "nemo_yield",
    "wormhole_bridge",
)


def _write_synthetic_cpg_arrow(
    path: pathlib.Path,
    num_nodes: int,
    *,
    checkpoint_seq: int = 341905794,
    as_file: bool = True,
) -> Tuple[pathlib.Path, List[str]]:
    """Create a realistic CPG projection Arrow snapshot matching kuzu_cpg_engine.py schema."""
    rng = np.random.default_rng(20261206)
    target_keys: List[str] = []
    fn_names: List[str] = []
    defect_tags: List[str] = []
    v_boosts: List[float] = []
    sem_links: List[str] = []
    planted_vuln_keys: List[str] = []

    noise_mods = ("string_tools::utf8", "table_queue::push", "object_bag::borrow", "vec_map::get", "kiosk::display", "events::emit_event")
    value_fns = ("pool::swap", "lending::borrow", "vault::liquidate", "oracle::update_price", "flash::flash_loan", "bridge::withdraw")
    helper_fns = ("math::checked_mul", "state::read_config", "accounting::sync_index", "router::dispatch")

    proto_vuln_counts = {p: 0 for p in PROTOCOLS_17_SLUGS}
    for i in range(num_nodes):
        proto = PROTOCOLS_17_SLUGS[i % len(PROTOCOLS_17_SLUGS)]
        bucket = i % 20
        if bucket < 7:
            # 35% noise / utility decoy nodes (e.g. string_tools, table_queue, object_bag, vec_map)
            nf = noise_mods[i % len(noise_mods)]
            target_keys.append(f"{proto}::{nf}_{i}")
            fn_names.append(f"{nf}_{i}")
            defect_tags.append("")
            v_boosts.append(float(rng.uniform(0.0, 0.4)))
            sem_links.append("helper_call")
        elif bucket == 7 and proto_vuln_counts[proto] < 2:
            # Planted true unguarded multi-defect vulnerabilities (2 per protocol = 34 total)
            proto_vuln_counts[proto] += 1
            vf = value_fns[i % len(value_fns)]
            tk = f"{proto}::{vf}_vuln_{i}"
            target_keys.append(tk)
            fn_names.append(f"{vf}_vuln_{i}")
            defect_tags.append("A1_Q64_SHIFT,E1_ORACLE_STALE,F1_FLASH_ARBITRAGE")
            v_boosts.append(float(rng.uniform(2.6, 4.2)))
            sem_links.append("unchecked_math_path")
            planted_vuln_keys.append(tk)
        elif bucket < 13:
            # Guarded value functions, many with noisy static-scanner FP tags (guards present!)
            vf = value_fns[i % len(value_fns)]
            target_keys.append(f"{proto}::{vf}_guarded_{i}")
            fn_names.append(f"{vf}_guarded_{i}")
            defect_tags.append("A2_ROUNDING_HINT,C1_CAP_HINT" if (bucket in (8, 9)) else "")
            v_boosts.append(float(rng.uniform(1.8, 4.4)) if (bucket in (8, 9)) else float(rng.uniform(0.4, 1.5)))
            sem_links.append("repay_receipt,pyth_clock_fresh,checked_assert,cap_owner")
        else:
            # Non-noise non-sink helper functions
            hf = helper_fns[i % len(helper_fns)]
            target_keys.append(f"{proto}::{hf}_{i}")
            fn_names.append(f"{hf}_{i}")
            defect_tags.append("")
            v_boosts.append(float(rng.uniform(0.1, 0.8)))
            sem_links.append("internal_helper")

    schema = pa.schema(
        [
            pa.field("target_key", pa.string(), nullable=False),
            pa.field("function_name", pa.string(), nullable=False),
            pa.field("defect_tags", pa.string(), nullable=False),
            pa.field("vector_boost", pa.float32(), nullable=False),
            pa.field("cpg_semantic_links", pa.string(), nullable=False),
        ],
        metadata={b"checkpoint_seq": str(checkpoint_seq).encode("utf-8")},
    )
    table = pa.table(
        {
            "target_key": pa.array(target_keys, type=pa.string()),
            "function_name": pa.array(fn_names, type=pa.string()),
            "defect_tags": pa.array(defect_tags, type=pa.string()),
            "vector_boost": pa.array(v_boosts, type=pa.float32()),
            "cpg_semantic_links": pa.array(sem_links, type=pa.string()),
        },
        schema=schema,
    )
    if as_file:
        with ipc.new_file(str(path), schema) as writer:
            writer.write_table(table)
    else:
        with ipc.new_stream(str(path), schema) as writer:
            writer.write_table(table)
    return path, planted_vuln_keys


def test_op1_orientation_target_from_source_and_guards() -> None:
    """Guard 5 asymmetric 2-node test: directed edge 0 -> 1 sits at A[1, 0]."""
    rows = np.array([1], dtype=np.int64)  # target = 1
    cols = np.array([0], dtype=np.int64)  # source = 0
    vals = np.array([0.5], dtype=np.float64)
    op = _SparseOperator(2, rows, cols, vals, use_cuda=False)

    d = np.array([1.0, 0.0], dtype=np.float64)
    c = np.array([0.0, 1.0], dtype=np.float64)
    x, _, p_l1, p_linf, _, _ = _solve_neumann_sparse(op, d, alpha=0.8, transpose=False, tol=1e-12)
    y, _, a_l1, a_linf, _, _ = _solve_neumann_sparse(op, c, alpha=0.8, transpose=True, tol=1e-12)

    # Exact: x = [1.0, 0.4], y = [0.4, 1.0]
    assert math.isclose(x[0], 1.0, abs_tol=1e-12)
    assert math.isclose(x[1], 0.4, abs_tol=1e-12)
    assert math.isclose(y[0], 0.4, abs_tol=1e-12)
    assert math.isclose(y[1], 1.0, abs_tol=1e-12)
    assert p_l1 <= 1e-12 and p_linf <= 1e-12
    assert a_l1 <= 1e-12 and a_linf <= 1e-12


def test_op2_sparse_supra_diim_matches_dense_reference() -> None:
    """Operator 2 sparse 3-layer Supra-DIIM matches nonlinear_graph_engine.solve_three_layer_supra_diim."""
    rng = np.random.default_rng(7)
    n = 10
    rows = np.array([i for i in range(n) for _ in range(2)], dtype=np.int64)
    cols = np.array([(i - 1) % n if k == 0 else (i - 3) % n for i in range(n) for k in range(2)], dtype=np.int64)
    w1 = rng.uniform(0.05, 0.20, size=rows.size)
    w2 = rng.uniform(0.03, 0.15, size=rows.size)
    w3 = rng.uniform(0.02, 0.12, size=rows.size)

    m1 = np.zeros((n, n), dtype=np.float64)
    m2 = np.zeros((n, n), dtype=np.float64)
    m3 = np.zeros((n, n), dtype=np.float64)
    for r, c, v1, v2, v3 in zip(rows, cols, w1, w2, w3):
        m1[r, c] += v1
        m2[r, c] += v2
        m3[r, c] += v3

    shock = rng.uniform(0.1, 0.8, size=n)
    dense_ref = solve_three_layer_supra_diim(m1, m2, m3, np.concatenate([shock, shock * 0.5, shock * 0.25]), steps=24)
    sparse_res = _solve_sparse_supra_diim_3layer(
        _SparseOperator(n, rows, cols, w1),
        _SparseOperator(n, rows, cols, w2),
        _SparseOperator(n, rows, cols, w3),
        shock,
        steps=24,
    )
    assert np.allclose(sparse_res["protocol_inoperability"], dense_ref["protocol_inoperability"], atol=1e-12)
    assert math.isclose(sparse_res["spectral_radius_supra"], dense_ref["spectral_radius_supra"], abs_tol=1e-4)
    assert sparse_res["gamma_crit"] == pytest.approx(0.5114)


def test_op3_sparse_eisenberg_noe_matches_dense_and_incremental_delta_d() -> None:
    """Operator 3 matches dense clearing, computes incremental Delta D without double-counting, and reports truncated."""
    n = 6
    rows = np.array([1, 2, 3, 4, 5, 0], dtype=np.int64)
    cols = np.array([0, 1, 2, 3, 4, 5], dtype=np.int64)
    vals = np.array([0.9, 0.9, 0.9, 0.9, 0.9, 0.9], dtype=np.float64)
    shock = np.array([0.95, 0.85, 0.90, 0.60, 0.70, 0.80], dtype=np.float64)

    a_raw = np.zeros((n, n), dtype=np.float64)
    a_raw[rows, cols] = vals
    pi_mat = a_raw.T.copy()
    p_bar = np.maximum(1.0, shock * 10.0)
    e_vec = np.maximum(0.5, 5.0 - shock * 4.0)

    dense_ref = solve_eisenberg_noe_clearing(pi_mat, e_vec, p_bar)
    sparse_res = _solve_sparse_eisenberg_noe_clearing(rows, cols, vals, n, shock)
    assert np.allclose(sparse_res["clearing_vector_p"], dense_ref["clearing_vector_p"], atol=1e-9)
    assert np.allclose(sparse_res["deficits"], dense_ref["deficits"], atol=1e-9)
    assert sparse_res["converged"] is True and sparse_res["truncated"] is False

    # Incremental Delta D prevents double-counting pre-existing deficits
    inc = _solve_sparse_eisenberg_noe_clearing(rows, cols, vals, n, shock, prior_deficits=sparse_res["deficits"])
    assert inc["total_incremental_delta_d"] == pytest.approx(0.0, abs=1e-12)

    # Explicit truncated=True when iteration cap prevents convergence
    trunc = _solve_sparse_eisenberg_noe_clearing(rows, cols, vals, n, shock, max_iters=1)
    assert trunc["truncated"] is True and trunc["converged"] is False


def test_op4_woodbury_guard4_and_m16_reanchor() -> None:
    """Operator 4 satisfies norm-consistent L1+Linf Guard 4 and triggers sparse re-solve at M=16."""
    n = 12
    rows = np.array([(i + 1) % n for i in range(n)], dtype=np.int64)
    cols = np.array([i for i in range(n)], dtype=np.int64)
    vals = np.full(n, 0.35, dtype=np.float64)
    op = _SparseOperator(n, rows, cols, vals)
    d = np.linspace(0.5, 1.5, n)
    x0, _, _, _, _, _ = _solve_neumann_sparse(op, d, alpha=0.85, tol=1e-10)

    res_fast = _solve_sparse_woodbury_rank1(op, x0, d, focus_idx=3, neighbor_idx=2, update_count=1, max_rank1_updates=16, tol=1e-9)
    assert res_fast["guard_4_passed"] is True
    assert res_fast["residual_rel_l1"] <= 1e-9
    assert res_fast["residual_rel_linf"] <= 1e-9
    assert res_fast["needs_sparse_resolve"] is False
    assert res_fast["sparse_resolved"] is False

    res_reanchor = _solve_sparse_woodbury_rank1(op, x0, d, focus_idx=3, neighbor_idx=2, update_count=16, max_rank1_updates=16, tol=1e-9)
    assert res_reanchor["guard_4_passed"] is True
    assert res_reanchor["needs_sparse_resolve"] is True
    assert res_reanchor["sparse_resolved"] is True


def test_op5_max_plus_matches_reference_and_non_positive_logs() -> None:
    """Operator 5 sparse Max-Plus matches nonlinear_graph_engine and enforces W_ij < 0."""
    n = 8
    rows = np.array([1, 2, 3, 4, 5, 6, 7, 0, 2, 5], dtype=np.int64)
    cols = np.array([0, 1, 2, 3, 4, 5, 6, 7, 0, 2], dtype=np.int64)
    vals = np.array([0.4, 0.5, 0.3, 0.7, 0.2, 0.6, 0.35, 0.45, 0.8, 0.65], dtype=np.float64)

    ref = solve_sparse_max_plus_tropical(SparseCsrMatrix.from_coo((n, n), rows, cols, vals), max_hops=4, inputs_are_gains=True)
    got = _solve_sparse_max_plus_tropical(rows, cols, vals, n, max_hops=4)
    assert got["all_edges_non_positive"] is True
    assert got["max_edge_log_weight"] < 0.0
    assert np.allclose(got["attenuated_gains"], ref["attenuated_gains"], atol=1e-12)


def test_op6_reverse_bfs_separates_sink_finite_and_unreachable() -> None:
    """Operator 6 reverse BFS assigns 0 to sinks, exact finite hops to upstream callers, and +inf to decoy sinks."""
    # Graph: 0 -> 1 -> 2 (sink), and 2 -> 3 (noise decoy called by sink), 4 isolated
    rows_target = np.array([1, 2, 3], dtype=np.int64)
    cols_source = np.array([0, 1, 2], dtype=np.int64)
    sink_mask = np.array([False, False, True, False, False], dtype=bool)

    dists = _compute_reverse_bfs_sink_distances(rows_target, cols_source, 5, sink_mask)
    assert dists[2] == 0.0
    assert dists[1] == 1.0
    assert dists[0] == 2.0
    assert math.isinf(dists[3])
    assert math.isinf(dists[4])


def test_op8_vectorized_8subset_synergy_matches_scalar_reference() -> None:
    """Operator 8 vectorized 8-subset PTB synergy & Banzhaf matches compute_ordered_8subset_ptb_synergy."""
    liq_s = np.array([0.6, 0.1, 0.85], dtype=np.float64)
    orc_s = np.array([0.4, 0.05, 0.75], dtype=np.float64)
    obj_s = np.array([0.5, 0.02, 0.65], dtype=np.float64)
    supra = np.array([0.55, 0.05, 0.80], dtype=np.float64)
    mg = np.array([0, 0, 1], dtype=np.int32)

    vec = _compute_vectorized_8subset_ptb_synergy(liq_s, orc_s, obj_s, supra, mg)
    for i in range(3):
        gm = 1.35 if mg[i] > 0 else 1.0
        payoffs = {
            0: 0.0,
            1: 0.05 * liq_s[i],
            2: 0.05 * orc_s[i],
            4: 0.05 * obj_s[i],
            3: 0.12 * (liq_s[i] + orc_s[i]),
            5: 0.12 * (liq_s[i] + obj_s[i]),
            6: 0.12 * (orc_s[i] + obj_s[i]),
            7: 0.25 * (liq_s[i] + orc_s[i] + obj_s[i]) + 0.60 * supra[i] * (1.0 + liq_s[i] + orc_s[i]) * gm,
        }
        ref = compute_ordered_8subset_ptb_synergy(payoffs)
        assert math.isclose(vec["delta_012"][i], ref["emergent_three_step_synergy"], abs_tol=1e-12)
        assert math.isclose(vec["bounded_e1_prior"][i], ref["bounded_e1_prior"], abs_tol=1e-12)
        assert math.isclose(vec["banzhaf_flash"][i], ref["banzhaf_attribution"]["flash_loan"], abs_tol=1e-12)
        assert math.isclose(vec["banzhaf_oracle"][i], ref["banzhaf_attribution"]["oracle_or_swap"], abs_tol=1e-12)
        assert math.isclose(vec["banzhaf_liquidate"][i], ref["banzhaf_attribution"]["liquidate_or_repay"], abs_tol=1e-12)
        assert 0.0 <= vec["bounded_e1_prior"][i] <= 0.20


def test_op7_hebbian_unproven_guard_and_fixed_share_hedge_anti_lookahead(tmp_path: pathlib.Path) -> None:
    """Operator 7 blocks Hebbian plasticity on UNPROVEN/TIMEOUT and enforces Fixed-Share Hedge label_time < tick & 30-run gate."""
    arrow_path, planted = _write_synthetic_cpg_arrow(tmp_path / "small_cpg.arrow", 120)
    out_unproven = tmp_path / "out_unproven.json"

    delayed = [
        {"signals": [0.9, 0.2, 0.8], "y": 1, "label_time": 1, "tick": 2},
        {"signals": [0.1, 0.9, 0.2], "y": 0, "label_time": 5, "tick": 5},  # lookahead -> MUST be ignored
    ]
    briers_30 = {
        "direct-only": [0.26] * 30,
        "1-hop": [0.22] * 30,
        "leontief-stage2": [0.14] * 30,
    }
    res = solve_cpg_gpu_leontief(
        arrow_path,
        out_unproven,
        top_k=32,
        evidence_status="UNPROVEN",
        modulatory_signal_g=0.5,
        delayed_labels=delayed,
        channel_briers=briers_30,
        relevant_targets=planted,
    )
    op7 = res["operators_summary"]["op7_sheaf_hebbian_hedge"]
    assert op7["hebbian_effective_g"] == 0.0
    assert op7["hebbian_delta_frobenius"] == 0.0
    assert op7["hedge_updates_applied"] == 1  # only label_time < tick applied
    assert all(w >= 0.05 - 1e-12 for w in op7["hedge_weights"])
    assert math.isclose(sum(op7["hedge_weights"]), 1.0, abs_tol=1e-5)
    assert op7["hedge_promotion_gate_passed"] is True

    # Verified E2 allows non-zero edge-sparse Hebbian update
    res_e2 = solve_cpg_gpu_leontief(
        arrow_path,
        tmp_path / "out_e2.json",
        top_k=32,
        evidence_status="VERIFIED_E2",
        modulatory_signal_g=0.25,
        relevant_targets=planted,
    )
    assert res_e2["operators_summary"]["op7_sheaf_hebbian_hedge"]["hebbian_effective_g"] == pytest.approx(0.25)
    assert res_e2["operators_summary"]["op7_sheaf_hebbian_hedge"]["hebbian_delta_frobenius"] > 0.0


def test_full_29196_node_8op_snapshot_and_honest_baseline_benchmark(tmp_path: pathlib.Path) -> None:
    """Full 29,196-node CPG snapshot executes all 8 operators in O(N) memory and beats Uniform, Degree, and Leontief-Only."""
    arrow_path, planted = _write_synthetic_cpg_arrow(tmp_path / "kuzu_cpg_projection_29k.arrow", 29_196)
    output_path = tmp_path / "domain_gap_hypotheses.json"

    res = solve_cpg_gpu_leontief(
        arrow_path,
        output_path,
        alpha=0.85,
        top_k=64,
        relevant_targets=planted,
    )

    assert res["node_count"] == 29_196
    assert res["all_8_operators_executed"] is True
    assert res["orientation"] == "A[target, source]"
    assert res["evidence_tier"] == "E1_SEARCH_PRIOR_ONLY"
    assert res["checkpoint_seq"] == 341905794
    assert len(res["snapshot_sha256"]) == 64
    assert res["describes_code_at"] == "checkpoint:341905794"
    assert res["modeled_effect_lag"] == "1_tick"
    assert res["total_8op_ms"] < 15_000.0

    # All 8 operators explicitly executed on the same snapshot
    ops = res["operators_summary"]
    expected_ops = (
        "op1_sparse_leontief_primal_adjoint",
        "op2_supra_diim",
        "op3_eisenberg_noe",
        "op4_woodbury_smw",
        "op5_sparse_max_plus",
        "op6_red_herring_barrier",
        "op7_sheaf_hebbian_hedge",
        "op8_ordered_8subset_synergy",
    )
    for op_name in expected_ops:
        assert ops[op_name]["executed"] is True

    # All 5 numerical guards strictly verified
    guards = res["guards"]
    assert guards["all_guards_passed"] is True
    assert 0.0 <= guards["guard1_rho_hat"] < 1.0 - 1e-10
    assert 0.0 < guards["guard2_kappa_cond"] <= 1e12
    assert guards["guard3_nonnegative_finite"] is True
    assert guards["guard4_primal_rel_l1"] <= 1e-9
    assert guards["guard4_primal_rel_linf"] <= 1e-9
    assert guards["guard4_adjoint_rel_l1"] <= 1e-9
    assert guards["guard4_adjoint_rel_linf"] <= 1e-9

    # Output hypotheses strictly bounded <= 0.20 and backward compatible with sync_unified_multi_graph.py
    hyps = res["hypotheses"]
    assert len(hyps) == 64
    for h in hyps:
        assert 0.0 <= h["e1_prior_raw"] <= 0.20
        assert 0.0 <= h["bounded_e1_prior"] <= 0.20
        assert 0.0 <= h["sheaf_e1_prior"] <= 0.20
        assert 0.0 <= h["ptb_synergy_prior"] <= 0.20
        assert h["sink_distance_hops"] >= 0.0
        assert set(h["banzhaf_attribution"].keys()) == {"flash_loan", "oracle_or_swap", "liquidate_or_repay"}

    # Honest offline baseline comparison: Combined 8-Op beats Uniform, Degree, and Leontief-Only
    bc = res["baseline_comparison"]
    assert bc["ground_truth_kind"] == "external_labels"
    assert bc["relevant_count"] == 34
    b = bc["baselines"]
    assert b["combined_8op"]["noise_suppression_rate"] == 1.0
    assert b["combined_8op"]["noise_suppression_rate"] > b["uniform"]["noise_suppression_rate"]
    assert b["combined_8op"]["noise_suppression_rate"] > b["degree"]["noise_suppression_rate"]
    assert b["combined_8op"]["mrr"] > b["uniform"]["mrr"]
    assert b["combined_8op"]["mrr"] > b["degree"]["mrr"]
    assert b["combined_8op"]["mrr"] > b["leontief_only"]["mrr"]
    assert b["combined_8op"]["recall_at_10"] > b["uniform"]["recall_at_10"]
    assert b["combined_8op"]["recall_at_10"] > b["degree"]["recall_at_10"]
    assert b["combined_8op"]["recall_at_10"] > b["leontief_only"]["recall_at_10"]

    # JSON output persisted, valid, and compatible with edge_memory/sync_unified_multi_graph.py:6338-6355
    persisted = json.loads(output_path.read_text(encoding="utf-8"))
    assert persisted["snapshot_sha256"] == res["snapshot_sha256"]
    assert len(persisted["hypotheses"]) == 64
    for item in persisted["hypotheses"]:
        assert item["protocol_slug"]
        assert item["module_fn"]
        assert item["target_key"]
        assert 0.0 <= float(item["coboundary_energy"]) <= 1.0
        assert 0.0 <= float(item["e1_prior_raw"]) <= 0.20
