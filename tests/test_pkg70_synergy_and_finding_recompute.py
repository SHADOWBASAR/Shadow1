"""Regression tests for PKG-70 v15: Ordered 8-Subset PTB Synergy & non-empty DualGraph reload."""

from __future__ import annotations

from pathlib import Path
import tempfile

import pytest

from edge_memory.sync_unified_multi_graph import ingest_verified_finding_and_recompute_priors
from sui_audit_workflow.nonlinear_graph_engine import (
    compute_ordered_8subset_ptb_synergy,
    project_decoupled_verifier_search_parameters,
)


def test_ordered_8subset_ptb_synergy_detects_emergent_composition_break_and_caps_e1() -> None:
    # Single steps (0b001, 0b010, 0b100) and pairs yield 0; only full ordered 3-step PTB (0b111=7) breaks invariant!
    payoffs = {0: 0.0, 1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0, 5: 0.0, 6: 0.0, 7: 250.0}
    res = compute_ordered_8subset_ptb_synergy(
        payoffs,
        step_labels=("deepbook_flash", "pyth_oracle_lag", "navi_liquidate"),
    )
    assert res["subset_count"] == 8
    assert res["emergent_three_step_synergy"] == pytest.approx(250.0)
    assert res["is_emergent_composition_break"] is True
    assert 0.0 < res["bounded_e1_prior"] <= 0.20
    assert res["evidence_class"] == "E1_SEARCH_PRIOR_ONLY"
    assert res["banzhaf_attribution"]["deepbook_flash"] == pytest.approx(62.5)


def test_ordered_8subset_ptb_synergy_rejects_wrong_arity_or_nan() -> None:
    with pytest.raises(ValueError):
        compute_ordered_8subset_ptb_synergy({0: 0.0}, step_labels=("a", "b"))
    with pytest.raises(ValueError):
        compute_ordered_8subset_ptb_synergy({0: float("nan")})


def test_verifier_projection_exposes_all_10_movy_subcommands_and_parallax_handoff() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        out = project_decoupled_verifier_search_parameters(Path(tmp))
        verifiers = out["verifiers"]
        assert len(verifiers["movy"]["subcommands_active"]) == 10
        assert "sui fuzz-one --trace" in verifiers["movy"]["subcommands_active"]
        assert "sui replay-seed --trace" in verifiers["movy"]["subcommands_active"]
        assert verifiers["parallax"]["inline_patched_control_required"] is True
        assert verifiers["parallax"]["patched_control_endpoint"] == "127.0.0.1:9005"


def test_ingest_verified_finding_reloads_non_empty_dual_graph_instead_of_empty_lists() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        mem_dir = Path(tmp) / "memory"
        res = ingest_verified_finding_and_recompute_priors(
            mem_dir,
            {
                "protocol": "navi_prime",
                "module": "incentive_v2",
                "function": "entry_borrow",
                "detector": "unit_test_non_mock_probe",
                "evidence_tier": "E2_TECHNICAL",
                "frameworks": ["sui-prover", "z3"],
                "net_extraction_usd": 0.0,
                "simulated_or_mock": False,
            },
        )
        assert res["graph_load_state"] in ("persisted_dual_graph_state", "canonical_dual_graph_rehydrated")
        assert res["loaded_nodes_count"] >= 17
        assert res["loaded_edges_count"] > 0
