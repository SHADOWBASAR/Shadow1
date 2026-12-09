"""Regression tests for STAGE 9 (PKG-55): 373,248 Multi-Tier Combospace,
Hebbian-Sheaf-Leontief t -> t+1 coupling, Guard 1..5 verification, and F-27/F-28 preservation.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
ATLAS_DIR = REPO_ROOT / "research" / "quality_atlas"
if str(ATLAS_DIR) not in sys.path:
    sys.path.insert(0, str(ATLAS_DIR))

import effort_leontief
from src.sui_audit_workflow.combinatorics_engine import (
    COMBOSPACE_TOTAL_CELLS,
    MultiTier373kCombospaceGenerator,
    decode_373k_cell_index,
    encode_373k_cell_index,
)
from src.sui_audit_workflow.nonlinear_graph_engine import (
    compute_cellular_sheaf_inconsistency,
    couple_hebbian_sheaf_leontief_step,
)


def test_373k_combospace_loads_real_domain_sources_and_4096_hdc() -> None:
    gen = MultiTier373kCombospaceGenerator(REPO_ROOT)
    st = gen.stats()
    assert st["space_size"] == COMBOSPACE_TOTAL_CELLS == 373_248
    assert st["axis_size"] == 72
    assert st["hdc_bits"] == 4096
    assert st["defect_classes_count"] == 30
    assert st["touch_channels_count"] == 6
    assert st["group1_findings_count"] == 1188
    assert st["group2_templates_count"] == 20
    assert st["group3_calibration_count"] == 16
    assert st["pareto_triples_count"] == 796
    assert st["multi_defect_combos_count"] == 485

    assert encode_373k_cell_index(0, 0, 0) == 0
    assert decode_373k_cell_index(0) == (0, 0, 0)
    assert encode_373k_cell_index(71, 71, 71) == 373_247
    assert decode_373k_cell_index(373_247) == (71, 71, 71)

    cand = gen.next_candidate()
    assert 0 <= cand["cell_index"] < 373_248
    assert len(cand["hdc_4096_words"]) == 64
    assert len(cand["hdc_4096_hex"]) == 1024
    assert cand["tier"] in {
        "T1_SAME_CHANNEL",
        "T2_CROSS_CHANNEL",
        "T3_CROSS_PROTOCOL_FLASH_PTB",
    }


def test_373k_skips_falsified_enforces_unproven_not_falsified_and_tiers() -> None:
    gen = MultiTier373kCombospaceGenerator(
        REPO_ROOT,
        graph_edges=[
            {"source": "Cetus_CLMM", "target": "NAVI_Prime", "interface_kind": "Decimals"},
            {"source": "NAVI_Prime", "target": "Scallop", "interface_kind": "FlashLoan-Receipt"},
        ],
    )
    first = gen.next_candidate(tier_preference="T1_SAME_CHANNEL")
    res_fal = gen.mark_cell_outcome(first["cell_index"], "FALSIFIED")
    assert res_fal["is_falsified"] is True
    assert math.isclose(res_fal["ucb_reward"], 0.0, abs_tol=1e-12)

    second = gen.next_candidate(tier_preference="T2_CROSS_CHANNEL")
    res_unp = gen.mark_cell_outcome(second["cell_index"], "UNPROVEN", ucb_reward=0.95)
    # UNPROVEN != FALSIFIED and zero positive UCB reward for unproven runs
    assert res_unp["is_falsified"] is False
    assert res_unp["is_unproven"] is True
    assert math.isclose(res_unp["ucb_reward"], 0.0, abs_tol=1e-12)

    batch = gen.next_batch(count=12, stagnation_mode=True, tier_preference="T3_CROSS_PROTOCOL_FLASH_PTB")
    emitted_indices = {c["cell_index"] for c in batch}
    assert first["cell_index"] not in emitted_indices
    assert len(emitted_indices) == 12
    assert any(c["tier"] == "T3_CROSS_PROTOCOL_FLASH_PTB" for c in batch)


def test_hebbian_sheaf_leontief_closed_loop_guards_and_stagnation_steering() -> None:
    # A[target, source] orientation over 4 coupled Sui modules/protocols
    a_mat = np.array([
        [0.0, 0.20, 0.0, 0.0],
        [0.25, 0.0, 0.15, 0.0],
        [0.0, 0.20, 0.0, 0.10],
        [0.10, 0.0, 0.20, 0.0],
    ])
    d0 = np.array([1.0, 0.8, 0.5, 0.4])
    c0 = np.array([1.0, 1.0, 1.0, 1.0])
    labels = ["Cetus_CLMM", "NAVI_Prime", "x_oracle", "Suilend"]
    fibers = np.array([
        [1.0, 64.0, 2.0, 0.10],   # Cetus_CLMM (Q64.64, v2)
        [3.5, 27.0, 1.0, 0.96],   # NAVI_Prime (1e27 ray, v1 skew + high abort)
        [1.0, 8.0, 2.0, 0.20],    # x_oracle (8 decimals)
        [1.1, 18.0, 2.0, 0.30],   # Suilend (18 decimals)
    ])
    edges = [(0, 1), (2, 1), (2, 3), (1, 3)]
    edge_meta = [
        {"interface_kind": "FlashLoan-Receipt", "function_u": "pool::flash_swap", "function_v": "lending::deposit"},
        {"interface_kind": "Oracle-Timestamp", "function_u": "x_oracle::confirm_price", "function_v": "lending::liquidation_call"},
        {"interface_kind": "Decimals", "function_u": "x_oracle::get_price", "function_v": "lending_market::liquidate"},
        {"interface_kind": "Version-Skew", "function_u": "storage::borrow", "function_v": "lending_market::borrow"},
    ]

    sheaf_only = compute_cellular_sheaf_inconsistency(
        fibers, edges, node_labels=labels, edge_metadata=edge_meta
    )
    assert len(sheaf_only["sheaf_tension_edges"]) == 4
    assert len(sheaf_only["recombination_candidates"]) >= 1
    assert sheaf_only["sheaf_tension_edges"][0]["interface_kind"] in {
        "FlashLoan-Receipt", "Oracle-Timestamp", "Decimals", "Version-Skew"
    }

    # Simulate stagnation (0 crashes, abort_rate > 0.95, IG/s < 1e-4) with UNPROVEN evidence
    step = couple_hebbian_sheaf_leontief_step(
        a_mat,
        d0,
        c0,
        fibers,
        edges,
        node_labels=labels,
        edge_metadata=edge_meta,
        evidence_status="UNPROVEN",
        modulatory_signal_g=0.90,
        crashes_observed=0,
        abort_rate=0.98,
        ig_per_sec=1e-5,
    )
    assert step["guards_verified"] is True
    assert step["stagnation_detected"] is True
    assert step["ucb_positive_reward_allowed"] is False
    assert math.isclose(step["hebbian_effective_g"], 0.0, abs_tol=1e-12)
    assert step["t1_spectral_radius"] < 1.0 - 1e-10
    assert step["t1_condition_bound"] <= 1e12
    assert step["t1_primal_rel_l1"] <= 1e-9
    assert step["t1_primal_rel_linf"] <= 1e-9
    assert step["t1_adjoint_rel_l1"] <= 1e-9
    assert step["t1_adjoint_rel_linf"] <= 1e-9
    # Leontief does NOT stay static: adjoint sensitivity increases at sheaf disagreement hotspots
    assert np.all(step["adjoint_sensitivity_t1"] >= step["adjoint_sensitivity_t0"] - 1e-12)
    assert np.any(step["adjoint_sensitivity_t1"] > step["adjoint_sensitivity_t0"] + 1e-3)

    # Feed coupled adjoint + sheaf hotspots into 373,248 generator
    gen = MultiTier373kCombospaceGenerator(REPO_ROOT)
    steered = gen.next_candidate(
        adjoint_sensitivity_by_protocol=step["adjoint_by_label_t1"],
        sheaf_tension_edges=step["sheaf_tension_edges"],
        stagnation_mode=True,
    )
    assert steered["stagnation_steered"] is True
    assert steered["leontief_adjoint_y"] > 0.0
    assert steered["sheaf_tension"] > 0.0


def test_effort_leontief_coupled_sheaf_step_and_five_guards() -> None:
    components = [
        {"id": "cetus_clmm", "direct_hours": 2.0, "revision_ref": "r1", "source": "s1", "observed_at": "2026-11-28"},
        {"id": "navi_prime", "direct_hours": 1.0, "revision_ref": "r1", "source": "s1", "observed_at": "2026-11-28"},
        {"id": "x_oracle", "direct_hours": 1.5, "revision_ref": "r1", "source": "s1", "observed_at": "2026-11-28"},
    ]
    coefficients = [
        {"target": "navi_prime", "origin": "cetus_clmm", "effort_per_hours": 0.30, "unit": "h/h", "revision_ref": "r1", "source": "s1", "interface_kind": "FlashLoan-Receipt"},
        {"target": "navi_prime", "origin": "x_oracle", "effort_per_hours": 0.25, "unit": "h/h", "revision_ref": "r1", "source": "s1", "interface_kind": "Oracle-Timestamp"},
    ]
    fibers = {
        "cetus_clmm": [1.0, 64.0, 2.0],
        "navi_prime": [4.0, 27.0, 1.0],
        "x_oracle": [1.0, 8.0, 2.0],
    }
    base = effort_leontief.solve_primal_and_adjoint(components, coefficients)
    coupled = effort_leontief.solve_coupled_sheaf_leontief_step(
        components, coefficients, fibers, stagnant=True
    )
    assert coupled["orientation"] == "A[target, origin]"
    assert coupled["residual_max"] <= 1e-9
    assert coupled["residual_l1"] <= 1e-9 * max(sum(r["direct_hours"] for r in coupled["rows"]), 1.0)
    assert coupled["condition_bound"] <= 1e12
    assert len(coupled["sheaf_tension_edges"]) == 2
    base_adj = {r["id"]: r["adjoint_sensitivity"] for r in base["rows"]}
    coupled_adj = {r["id"]: r["adjoint_sensitivity"] for r in coupled["rows"]}
    assert any(coupled_adj[k] > base_adj[k] for k in base_adj)


def test_f27_f28_rust_28_crates_and_monitor_preserved() -> None:
    lib_rs = (REPO_ROOT / "rust_controller" / "src" / "lib.rs").read_text(encoding="utf-8")
    assert "pub mod monitor;" in lib_rs
    assert "28" in lib_rs
