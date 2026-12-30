"""PKG-159 Math-/Graph-Faehigkeitsmatrix: dynamische und statische Vertraege.

Verifiziert die im Report
docs/reports/2026-12-27-pkg159-leontief-ucb-ladybug-capability-matrix.md
dokumentierten Leontief-/UCB-/Ladybug-Faehigkeiten gegen den tatsaechlichen
Worktree-Code. Oeffnet keine Projektdatenbank und schreibt keine Graph- oder
Produktivdaten (F-27/F-28): alle dynamischen Tests laufen auf deterministischen
Synthetika, alle Live-Zahlen (VM1/VM2-Readbacks) werden ausschliesslich als
Textvertraege in Quell- und Kanon-Dokumenten geprueft.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

import edge_memory.ladybug_graph_engine as ladybug
import src.sui_audit_workflow.unified_math_prob_core as core
from research.quality_atlas.atlas import AtlasError
from research.quality_atlas.effort_leontief import (
    CONDITION_BOUND_MAX,
    RESIDUAL_TOLERANCE,
    _verify_five_leontief_guards,
)
from src.sui_audit_workflow.nonlinear_graph_engine import (
    SparseCsrMatrix,
    compute_ordered_8subset_ptb_synergy,
    sherman_morrison_woodbury_update,
    solve_sparse_leontief_and_adjoint,
    solve_sparse_max_plus_tropical,
    solve_three_layer_supra_diim,
)
from src.sui_audit_workflow.scheduler import (
    CANONICAL_GATE_B_THRESHOLD,
    CANONICAL_UCB_GAMMA,
    EventResetUcbBandit,
    ToolArm,
    Ucb1Bandit,
    compute_defensive_leontief_prior,
    compute_two_witness_posterior,
    rank_targets_with_leontief_and_event_reset_ucb,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
REPORT_PATH = (
    REPO_ROOT
    / "docs"
    / "reports"
    / "2026-12-27-pkg159-leontief-ucb-ladybug-capability-matrix.md"
)


def _read(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8", errors="replace")


def _stable_csr() -> SparseCsrMatrix:
    return SparseCsrMatrix.from_coo(
        (3, 3),
        [0, 0, 1, 1, 2, 2],
        [1, 2, 0, 2, 0, 1],
        [0.20, 0.10, 0.10, 0.15, 0.05, 0.10],
    )


# ---------------------------------------------------------------------------
# 1. Leontief: Sparse Primal/Adjoint, Supra-DIIM, Woodbury, Max-Plus
# ---------------------------------------------------------------------------


def test_sparse_leontief_primal_adjoint_with_five_guards() -> None:
    csr = _stable_csr()
    direct = np.ones(3)
    result = solve_sparse_leontief_and_adjoint(csr, direct, direct, alpha=0.85)

    assert result["orientation"] == "A[target, source]"
    assert result["spectral_radius"] < 1.0
    assert result["condition_bound"] <= 1e12
    x = np.asarray(result["total_effort"], dtype=float)
    y = np.asarray(result["adjoint_sensitivity"], dtype=float)
    assert float(x.min()) >= -1e-9
    assert float(y.min()) >= -1e-9
    assert result["primal_rel_linf"] <= 1e-9
    assert result["adjoint_rel_linf"] <= 1e-9

    np.testing.assert_allclose(x - 0.85 * csr.matvec(x) - direct, 0.0, atol=1e-9)
    np.testing.assert_allclose(y - 0.85 * csr.rmatvec(y) - direct, 0.0, atol=1e-9)

    decomposition = (
        np.asarray(result["direct"], dtype=float)
        + np.asarray(result["first_order"], dtype=float)
        + np.asarray(result["second_order"], dtype=float)
        + np.asarray(result["higher_order"], dtype=float)
    )
    np.testing.assert_allclose(decomposition, x, atol=1e-12)


def test_sparse_leontief_guards_fail_closed() -> None:
    unstable = SparseCsrMatrix.from_coo((2, 2), [0, 1], [1, 0], [1.0, 1.0])
    with pytest.raises(ValueError, match="Guard 1"):
        solve_sparse_leontief_and_adjoint(unstable, [1.0, 1.0])
    with pytest.raises(ValueError, match="alpha"):
        solve_sparse_leontief_and_adjoint(_stable_csr(), [1.0, 1.0, 1.0], alpha=1.5)


def test_supra_diim_three_layer_phase_transition() -> None:
    calm = solve_three_layer_supra_diim(
        np.zeros((2, 2)),
        np.zeros((2, 2)),
        np.zeros((2, 2)),
        np.zeros(6),
        inter_layer_omega=0.05,
    )
    assert calm["gamma_crit"] == pytest.approx(0.5114)
    assert calm["supercritical_cascade"] is False
    assert set(calm["q_layers"]) == {"L_liq", "L_orc", "L_obj"}
    assert calm["q_supra"].shape == (6,)
    assert calm["protocol_inoperability"].shape == (2,)

    hot = solve_three_layer_supra_diim(
        0.5 * np.eye(2),
        0.5 * np.eye(2),
        0.5 * np.eye(2),
        0.5 * np.ones(6),
        inter_layer_omega=0.35,
    )
    assert hot["spectral_radius_supra"] >= 0.5114
    assert hot["supercritical_cascade"] is True


def test_sherman_morrison_woodbury_rank1_update() -> None:
    result = sherman_morrison_woodbury_update(
        _stable_csr(),
        np.full(3, 1.0),
        np.full(3, 0.01),
        np.full(3, 0.02),
        alpha=0.85,
        rhs_d=np.full(3, 1.0),
    )
    assert result["guard_4_passed"] is True
    assert result["residual_rel_linf"] <= 1e-9
    assert abs(float(result["woodbury_denom"])) >= 1e-6
    assert np.asarray(result["x_updated"], dtype=float).shape == (3,)


def test_sparse_max_plus_tropical_non_positive_guard() -> None:
    gains = np.array([[0.0, 0.5, 0.2], [0.3, 0.0, 0.1], [0.1, 0.2, 0.0]])
    result = solve_sparse_max_plus_tropical(gains, source_indices=[0], max_hops=4)
    assert result["all_edges_non_positive"] is True
    assert result["max_edge_log_weight"] < 0.0
    assert result["n_nodes"] == 3
    assert result["nnz_edges"] == 6
    assert 0 <= result["hops_evaluated"] <= 4
    assert len(result["row_max_log"]) == 3
    attenuated = np.asarray(result["attenuated_gains"], dtype=float)
    assert np.all((attenuated >= 0.0) & (attenuated < 1.0))


def test_ordered_8subset_ptb_synergy_is_e1_only() -> None:
    payoffs = {
        0b000: 0.0,
        0b001: 0.0,
        0b010: 0.0,
        0b100: 0.0,
        0b011: 0.10,
        0b101: 0.05,
        0b110: 0.05,
        0b111: 0.90,
    }
    result = compute_ordered_8subset_ptb_synergy(payoffs)
    assert result["subset_count"] == 8
    assert result["emergent_three_step_synergy"] == pytest.approx(0.70)
    assert result["is_emergent_composition_break"] is True
    assert 0.0 <= result["bounded_e1_prior"] <= 0.20
    assert result["evidence_class"] == "E1_SEARCH_PRIOR_ONLY"
    assert set(result["banzhaf_attribution"]) == {
        "flash_loan",
        "oracle_or_swap",
        "liquidate_or_repay",
    }
    assert len(result["pairwise_interactions"]) == 6
    with pytest.raises(ValueError, match="Non-finite"):
        compute_ordered_8subset_ptb_synergy({0: float("nan")})


def test_effort_leontief_five_guards_pass_and_fail_closed() -> None:
    stable = [[0.0, 0.2], [0.1, 0.0]]
    direct = [1.0, 1.0]
    total = [1.2 / 0.98, 1.0 + 0.12 / 0.98]
    radius_bound, residual_linf, residual_l1, cond_bound = _verify_five_leontief_guards(
        stable, direct, total
    )
    assert radius_bound == pytest.approx(0.2)
    assert residual_linf <= RESIDUAL_TOLERANCE
    assert residual_l1 <= RESIDUAL_TOLERANCE
    assert cond_bound <= CONDITION_BOUND_MAX

    with pytest.raises(AtlasError, match="unstable"):
        _verify_five_leontief_guards([[0.0, 1.0], [1.0, 0.0]], direct, [2.0, 2.0])
    with pytest.raises(AtlasError, match="negative"):
        _verify_five_leontief_guards(stable, direct, [-1.0, -1.0])
    with pytest.raises(AtlasError, match="residual"):
        _verify_five_leontief_guards(stable, direct, [1.0, 1.0])


# ---------------------------------------------------------------------------
# 2. UCB: Discounted UCB1, Event-Reset, Gate B, Thompson-Spread
# ---------------------------------------------------------------------------


def test_ucb1_bandit_gamma_095_and_isolated_penalty_offset() -> None:
    assert CANONICAL_UCB_GAMMA == pytest.approx(0.95)
    bandit = Ucb1Bandit()
    assert bandit.DEFAULT_GAMMA == pytest.approx(0.95)

    arm = bandit.select_arm()
    bandit.update_reward(arm, 0.8)
    pulls = bandit.arms[arm].pulls
    steps = bandit.total_steps

    # F-12 behoben: penalize_arm inkrementiert weder pulls noch total_steps.
    offset = bandit.penalize_arm(arm, 0.30)
    assert offset == pytest.approx(-0.30)
    assert bandit.arms[arm].pulls == pulls
    assert bandit.total_steps == steps

    # Kumulativer Cognee-Offset klemmt auf [-0.40, 0.0].
    assert bandit.penalize_arm(arm, 0.30) == pytest.approx(-0.40)
    assert -0.40 <= bandit.arms[arm].penalty_offset <= 0.0

    bandit.update_reward(arm, 1.0)
    assert bandit.arms[arm].discounted_pulls == pytest.approx(0.95 * 1.0 + 1.0)


def test_event_reset_ucb_bandit_soft_reset_and_prior_cap() -> None:
    bandit = EventResetUcbBandit()
    state = bandit.register_arm("target_a", package_digest="d1", adjoint_leverage=0.5)
    assert state.e1_leontief_prior == pytest.approx(0.20)

    bandit.record_grounded_step("target_a", 1.0)
    bandit.record_grounded_step("target_a", 1.0)
    assert bandit.arms["target_a"].raw_pulls == 2
    assert bandit.arms["target_a"].e1_leontief_prior <= 0.20 / 3 + 1e-12

    assert bandit.apply_event_soft_reset("target_a", old_digest="d1", new_digest="d2")
    assert bandit.arms["target_a"].reset_count == 1
    assert bandit.arms["target_a"].pulls == pytest.approx(0.8 * 2.0)
    assert bandit.arms["target_a"].total_reward == pytest.approx(0.8 * 2.0)

    # Retention-Klemme [0.10, 0.95] haelt auch ungueltige 0.05 fail-closed.
    assert bandit.apply_event_soft_reset(
        "target_a", old_digest="d2", new_digest="d3", retention_gamma=0.05
    )
    assert bandit.arms["target_a"].pulls == pytest.approx(0.16)
    assert not bandit.apply_event_soft_reset(
        "target_a", old_digest="d3", new_digest="d3"
    )

    bandit.register_arm("target_b", adjoint_leverage=0.1)
    unvisited_score = bandit.score_arm("target_b")
    assert 1_000_000.0 <= unvisited_score <= 1_000_000.2
    assert isinstance(bandit.select_arm(), str)


def test_defensive_leontief_prior_cap() -> None:
    assert compute_defensive_leontief_prior(0.5, visits=0) == pytest.approx(0.20)
    assert compute_defensive_leontief_prior(0.5, visits=4) == pytest.approx(0.04)
    assert compute_defensive_leontief_prior(-1.0) == 0.0
    assert compute_defensive_leontief_prior(float("nan")) == 0.0


def test_rank_targets_with_leontief_and_event_reset_ucb() -> None:
    matrix = [[0.0, 0.2, 0.1], [0.1, 0.0, 0.15], [0.05, 0.1, 0.0]]
    result = rank_targets_with_leontief_and_event_reset_ucb(
        matrix, [1.0, 1.0, 1.0], ["n0", "n1", "n2"]
    )
    assert set(result["guards"]) == {
        "radius_bound",
        "residual_linf",
        "residual_l1",
        "cond_bound",
        "adjoint_residual_linf",
        "adjoint_residual_l1",
    }
    assert result["guards"]["radius_bound"] < 1.0
    ranked = result["ranked"]
    assert len(ranked) == 3
    scores = [row["ucb_score"] for row in ranked]
    assert scores == sorted(scores, reverse=True)
    for row in ranked:
        assert row["e1_prior_clamped"] <= 0.20 + 1e-9
        assert row["primal"] >= -1e-9
        assert row["adjoint_leverage"] >= -1e-9

    with pytest.raises(ValueError, match="matching non-zero length"):
        rank_targets_with_leontief_and_event_reset_ucb([[0.1]], [1.0, 2.0], ["a", "b"])


def test_gate_b_two_witness_posterior_threshold() -> None:
    posterior = compute_two_witness_posterior()
    assert posterior == pytest.approx(0.9346153846153846, abs=1e-9)
    assert posterior >= CANONICAL_GATE_B_THRESHOLD
    assert CANONICAL_GATE_B_THRESHOLD == pytest.approx(0.9346)
    unfiltered = compute_two_witness_posterior(prior=0.01)
    assert unfiltered == pytest.approx(0.45, abs=1e-9)
    assert unfiltered < CANONICAL_GATE_B_THRESHOLD


def test_nine_tool_arms_route_to_four_knowledge_store_classes() -> None:
    from src.sui_audit_workflow.scheduler import resolve_knowledge_store

    assert len(list(ToolArm)) == 9
    stores = {resolve_knowledge_store(arm) for arm in ToolArm}
    assert len(stores) == 4  # CODE/LAUFZEIT/VERIFIKATION + GRAPH (Default)


def test_defect_cluster_flag_profile_w1_to_w11_and_a_to_f() -> None:
    for index in range(1, 12):
        profile = core.defect_cluster_flag_profile(f"W{index}")
        assert profile["cluster"] == f"W{index}"
        assert (
            profile["parallax_ptb_synthesizer_status"]
            == "DECLARATIVE_ONLY_NO_EXECUTION_CONTRACT"
        )
    assert "--include-packages" in core.defect_cluster_flag_profile("W11")["movy_flags"]
    for letter in "ABCDEF":
        assert core.defect_cluster_flag_profile(letter)["cluster"] == letter
    with pytest.raises(ValueError):
        core.defect_cluster_flag_profile("G1")
    with pytest.raises(ValueError):
        core.defect_cluster_flag_profile("W12")


def test_parallel_worker_thompson_spread() -> None:
    candidates = [
        {"arm_id": "a", "pulls": 10, "mean": 0.8, "std": 0.05},
        {"arm_id": "b", "pulls": 5, "mean": 0.6, "std": 0.1},
        {"arm_id": "c", "pulls": 8, "mean": 0.7},
        {"arm_id": "d", "pulls": 2, "mean": 0.4, "std": 0.2},
    ]
    picked = core.select_parallel_worker_arms_thompson(candidates, 3, rng_seed=42)
    assert len(picked) == 3
    assert picked[0]["mode"] == "event_reset_ucb"
    assert picked[0]["arm_id"] == "a"
    assert picked[0]["sampled_score"] is None
    for row in picked[1:]:
        assert row["mode"] == "thompson_posterior_sample"
        assert row["sampled_score"] is not None
    assert len({row["arm_id"] for row in picked}) == 3


def test_unified_math_prob_cycle_green() -> None:
    from tests.test_pkg163_algebra_ac_live_wiring import _explicit_math_fixture

    result = core.run_unified_math_prob_cycle(_explicit_math_fixture())
    assert result["schema_version"] == "pkg150_unified_math_prob_v1"
    assert result["status"] == "SUCCESS"
    for key in (
        "hodge",
        "supra_diim",
        "leontief",
        "woodbury",
        "max_plus",
        "copula",
        "eckhardt_lee",
        "poisson",
        "markov",
        "bellman",
        "fixed_share_hedge",
        "event_reset_ucb",
    ):
        assert key in result, key
    supra = result["supra_diim"]
    for key in (
        "rho_supra",
        "rho_supra_effective",
        "protocol_inoperability",
        "supercritical_cascade",
    ):
        assert key in supra, key
    assert isinstance(supra["supercritical_cascade"], bool)
    assert result["guards"]["all_numeric_guards_passed"] is True
    for row in result["event_reset_ucb"]["arms"]:
        assert row["e1_leontief_prior"] <= row["e1_cap"] + 1e-12


# ---------------------------------------------------------------------------
# 3. Rust-Vertraege (statisch): UCB-Konstanten, Outcome-Policy, Bus, Mission Filter
# ---------------------------------------------------------------------------


def test_rust_ucb_constants_single_sourced() -> None:
    lib_rs = _read("crates/scheduler/src/lib.rs")
    assert "MANDATORY_EXPLORATION_RESERVE: f64 = 0.15" in lib_rs
    assert "DEFAULT_DISCOUNT_GAMMA: f64 = 0.95" in lib_rs
    assert "pub struct DiscountedUcbArmState" in lib_rs
    assert "pub struct EventResetUcbArmState" in lib_rs
    assert "pub fn apply_event_soft_reset" in lib_rs
    assert "pub struct PrequentialHedgeCalibrator" in lib_rs

    scheduler_rs = _read("rust_controller/src/scheduler.rs")
    assert "CANONICAL_UCB_GAMMA: f64 = 0.95" in scheduler_rs
    assert "pub struct StrategyFamilyBandit" in scheduler_rs
    assert "pub struct Ucb1Bandit" in scheduler_rs

    mmode = _read("rust_controller/src/scheduler_mmode.rs")
    assert "UCB1_DISCOUNT_GAMMA: f64 = crate::scheduler::CANONICAL_UCB_GAMMA" in mmode
    assert (
        "UCB1_EXPLORATION_RESERVE_RATIO: f64 = shadow_scheduler::MANDATORY_EXPLORATION_RESERVE"
        in mmode
    )
    assert "SPARSE_LEONTIEF_RESIDUUM_TOLERANCE: f64 = 1e-9" in mmode


def test_bandit_outcome_policy_six_canonical_classes() -> None:
    policy = _read("rust_controller/src/bandit_policy.rs")
    assert "The 6 canonical" in policy
    assert "Bandit Outcome Classes" in policy
    for variant in (
        "CrashPanic",
        "TechnicalErrorOrTimeout",
        "NewRelevantCoverage",
        "RefutedByProofOrTrace",
        "ConfirmedWitness",
        "StagnantRepeat",
        "RetroactiveFpRejection",
    ):
        assert f"BanditOutcomeClass::{variant}" in policy, variant
    assert "pub fn evaluate_bandit_outcome" in policy
    assert "pub fn apply_bandit_outcome_decision" in policy
    # Reward-Leiter: E3=1.00, E2<=100 USD=0.85, Zeuge=0.75, Widerlegung=0.30.
    # Reward-Leiter: E3=1.00, E2<=100 USD=0.85, Zeuge=0.75, Widerlegung=0.30.
    assert "let reward = if input.is_e3_bounty {" in policy
    assert "is_e2_technical_witness {" in policy
    for reward_value in ("1.00", "0.85", "0.75"):
        assert reward_value in policy, reward_value
    assert "reward: 0.30" in policy
    assert ".clamp(0.10, 0.25)" in policy
    assert "(0.15 * input.fp_count.max(1) as f64).clamp(0.15, 0.40)" in policy
    # Leontief-Prioren mit Daempfung/Cap.
    assert "pub fn leontief_arm_prior" in policy
    assert "pub fn damped_subcap_leontief_prior" in policy
    assert "pub fn validate_and_cap_leontief_e1_prior" in policy


def test_mission_filter_leontief_ucb1_bus_writer_reader_effect_contract() -> None:
    mod = _read("rust_controller/src/mission_filter/mod.rs")
    assert "LEONTIEF_UCB1_BUS_SCHEMA_VERSION: i64 = 1" in mod
    assert "LEONTIEF_UCB1_MAX_LIVE_CANDIDATES: usize = 24" in mod
    assert "LEONTIEF_UCB1_GENERATION_TTL_SECS: u64 = 240" in mod
    assert "LEONTIEF_UCB1_GENERATION_FUTURE_TOLERANCE_SECS: u64 = 30" in mod
    for column in (
        "effect_sequences_differ",
        "effect_improved_boosted_targets",
        "effect_boosted_target_count",
        "effect_mean_boosted_rank_delta",
        "effect_exploitation_selections",
        "effect_distinct_exploitation_targets",
    ):
        assert f'col("{column}"' in mod, column
    assert "pub fn load_verified_leontief_ucb1_next_assignments" in mod
    assert "pub struct LeontiefUcb1EffectSummary" in mod
    assert "pub struct LeontiefUcb1LiveAssignments" in mod
    assert "leontief_ucb1_receipt" in mod
    assert "reader_id" in mod
    assert "fn verify_leontief_ucb1_bus_table" in mod
    assert "LEONTIEF_UCB1_LIVE_RANK0_BONUS: f64 = 0.30" in mod

    leontief_match = _read("rust_controller/src/mission_filter/leontief_match.rs")
    assert "pub fn match_leontief_prior_for_seed" in leontief_match
    assert "pub fn normalize_leontief_doc_key" in leontief_match

    cpg_boost = _read("rust_controller/src/mission_filter/cpg_boost.rs")
    assert "pub struct KatzNodeEntry" in cpg_boost
    assert "pub struct BridgeHubEntry" in cpg_boost
    assert "pub fn load_graph_analytics_summary" in cpg_boost


def test_ucb_combination_feedback_csv_to_arrow_chain() -> None:
    main_rs = _read("rust_controller/src/main.rs")
    assert "fn append_ucb_combination_feedback" in main_rs
    assert 'ipc_dir.join("ipc_ucb_combination_feedback.csv")' in main_rs
    for reward_class in (
        "CLASS2_COVERAGE",
        "CLASS3_REFUTED",
        "CLASS4_CONFIRMED",
        "CLASS6_FALSIFIED_FP",
    ):
        assert reward_class in main_rs, reward_class

    sync = _read("edge_memory/sync_unified_multi_graph.py")
    assert 'combo_fb_path = resolved_ipc_dir / "ipc_ucb_combination_feedback.csv"' in sync
    assert 'arrow_path = resolved_ipc_dir / "ucb_combination_feedback.arrow"' in sync
    assert "source_generation_sha256" in sync
    assert "source_format" in sync
    assert "Unstable or incomplete CSV generation" in sync
    assert "CSV changed during validation" in sync
    # Graph-Store-Klassifikation: DuckPGQ READ-ONLY, ArcadeDB-Bridge, ehrlicher Falkor-Hook.
    assert "SHADOW_DUCKPGQ_READ_ONLY" in sync
    assert "shadow_pgq.duckdb" in sync
    assert 'FALKORDB_EXPECTED_VERSION = "6.2.1"' in sync
    assert "NOT_PROVISIONED" in sync
    assert "ArcadeDbMultiModelBridge" in sync

    release = _read("research/quality_atlas/release_learning.py")
    for guard in (
        "missing_receipt_coverage",
        "receipt_coverage_overlap",
        "exploration_reserve_undercounted",
    ):
        assert guard in release, guard


def test_kuzu_to_ladybug_function_map_and_python_feedback() -> None:
    kuzu_engine = _read("edge_memory/kuzu_cpg_engine.py")
    assert "def resolve_l2_graph_backend" in kuzu_engine
    assert "def open_l2_graph_store" in kuzu_engine
    assert "SHADOW_L2_GRAPH_BACKEND" in kuzu_engine
    assert "def _extract_ast_cfg_cpg_bundle" in kuzu_engine
    assert "def quarantine_torn_kuzu_wal_if_sigsegv" in kuzu_engine
    assert "< 5 ms" in kuzu_engine

    for method in (
        "def upsert_ast_node",
        "def upsert_cfg_block",
        "def upsert_taint_flow",
        "def link_cfg_next",
        "def link_data_dep",
        "def link_taint_reaches",
        "def query_active_nodes_for_version",
        "def mark_stale_on_upgrade",
        "def query_similar_cpg_nodes",
        "def query_wcoj_oracle_shared_cycles",
        "def query_multi_hop_exploit_chains",
        "def ingest_movy_repo_graph",
        "def ensure_cross_layer_bridges",
    ):
        assert method in _read("edge_memory/ladybug_graph_engine.py"), method

    nonlinear = _read("src/sui_audit_workflow/nonlinear_graph_engine.py")
    for reader in (
        "def _load_decoupled_ipc_priors",
        "def _load_decoupled_sheaf_hotspots",
        "def project_decoupled_verifier_search_parameters",
    ):
        assert reader in nonlinear, reader

    matrix = _read("src/sui_audit_workflow/framework_execution_matrix.py")
    assert "def build_nonlinear_verification_plan" in matrix
    assert "project_decoupled_verifier_search_parameters" in matrix

    orchestrator = _read("scripts/movy_dual_solver_sync_orchestrator.py")
    assert "project_decoupled_verifier_search_parameters" in orchestrator

    sync = _read("edge_memory/sync_unified_multi_graph.py")
    assert "def resolve_standalone_bolt_endpoint" in sync
    assert "load_native_bq_offline_tables_into_duckpgq_and_neo4j" in sync

    mission_filter = _read("rust_controller/src/mission_filter/mod.rs")
    assert "neo4j_visit_and_ucb1_map" in mission_filter

    plan = _read("docs/00-MASTER-ARCHITECTURE-PLAN.md")
    assert "1.152" in plan


def test_w_measurements_separate_legacy_summary_and_ladybug_arrow_stores() -> None:
    report = REPORT_PATH.read_text(encoding="utf-8")

    # Beide Stores sind getrennt mit Quelle, Zeitpunkt und Run dokumentiert.
    assert "kuzu_l2_summary.json" in report
    assert "lbug_l2_w1_w10.arrow" in report
    assert "d15cdb70" in report
    assert "7b78ea17" in report
    assert "2026-12-27T05:14-05:33Z" in report
    assert "gelten NUR fuer den Legacy-Kuzu-Summary-Store" in report
    assert "nodes=178/edges=101" in report

    # Positive Ladybug-Arrow-Werte (Owner-Readback 7b78ea17, VM1/VM2).
    for value in (
        "20.740",
        "25.360",
        "983",
        "1.920",
        "3.213",
        "3.448",
        "6.774",
        "10.478",
        "2.664",
        "3.566",
        "4.437",
        "5.230",
        "1.710",
        "3.823",
        "17.578",
        "21.640",
    ):
        assert value in report, value

    # Anti-FP: Die pauschale Vermischung darf nicht als Vertrag bleiben.
    for banned in ("W5..W10=0", "W5..W10 = 0", "W5..W10 0"):
        assert banned not in report, banned

    # Store-Provenienz im Code verankert (Writer und lock-free Reader).
    engine = _read("scripts/shadow_movy_l0_l9_engine.py")
    assert "kuzu_l2_summary.json" in engine
    generator = _read("scripts/ops/generate_rich_kuzu_l2_arrow_and_index.py")
    assert "kuzu_l2_summary.json" in generator
    orchestrator = _read("scripts/movy_dual_solver_sync_orchestrator.py")
    assert "kuzu_l2_summary.json" in orchestrator


def test_triplet_matrix_contextual_bandit_uses_gamma_095() -> None:
    triplet = _read("src/sui_audit_workflow/triplet_matrix_and_control.py")
    assert "_SCHED_UCB_GAMMA = 0.95" in triplet
    assert "STRATEGY_ARM_SPECS" in triplet
    assert "prior_pulls" in triplet
    assert "ContextualBanditScheduler" in triplet


def test_movy_f09_dead_code_branches_fixed() -> None:
    movy_sched = _read("external_frameworks/movy/crates/movy-fuzz/src/sched.rs")
    first = movy_sched.index("if mcs >= 8")
    second = movy_sched.index("else if mcs >= 4")
    third = movy_sched.index("else if mcs >= 2")
    assert first < second < third


# ---------------------------------------------------------------------------
# 4. Ladybug-Schema (Import) + Sync-Paritaet + Kanon-Deklarationen (statisch)
# ---------------------------------------------------------------------------


def test_ladybug_schema_contract() -> None:
    assert len(ladybug.CANONICAL_DATALOG_EDGES) == 8
    assert "UPGRADED_FROM" in ladybug.CANONICAL_DATALOG_EDGES
    assert set(ladybug.AST_CFG_CPG_EDGE_TYPES) >= {
        "AST_CHILD",
        "CFG_NEXT",
        "DATA_DEP",
        "TAINT_SOURCE_OF",
        "TAINT_SINKS_INTO",
    }
    assert len(ladybug.CANONICAL_W1_TO_W10_KEYS) == 10
    assert not any(key.startswith("W11") for key in ladybug.CANONICAL_W1_TO_W10_KEYS)
    assert ladybug.CANONICAL_W1_TO_W10_KEYS[0] == "W1_UNCHECKED_SHARED_OBJECT"
    assert ladybug.CANONICAL_W1_TO_W10_KEYS[-1] == "W10_UPGRADE_STORAGE_MISMATCH"
    for table in (
        "VerifiedBounty",
        "SophiaEpisode",
        "CogneeFeedbackNode",
        "DualGraphNode",
        "MultiDefectComboNode",
        "DomainPatternNode",
        "MovyFunctionNode",
        "MigrationReceiptNode",
        "L2WTargetNode",
        "AstNode",
        "CfgBlock",
        "TaintFlow",
        "DefectClass30",
        "MissionTripletNode",
    ):
        assert table in ladybug.ALL_NODE_TABLES, table
    for rel in (
        "CausalChainEdge",
        "MovyCallsEdge",
        "PATTERN_MATCHES_CPG",
        "DualGraphEdge",
    ):
        assert rel in ladybug.ALL_REL_TABLES, rel
    assert ladybug.L2_MIGRATION_KIND == "kuzu_l2_w1_w10_to_ladybug"


def test_ladybug_writer_reader_effect_receipt_and_guards() -> None:
    engine = _read("edge_memory/ladybug_graph_engine.py")
    assert "MigrationReceiptNode" in engine
    assert "Writer->Reader->Effect" in engine
    assert "pybind11" in engine.lower()
    assert "read-only connection can verify" in engine


def test_sync_unified_multi_graph_parity_and_bridge_writers() -> None:
    sync = _read("edge_memory/sync_unified_multi_graph.py")
    assert "CANONICAL_W1_TO_W10_KEYS: tuple[str, ...] = (" in sync
    for merge in (
        "MERGE (dp:DomainPatternNode",
        "MERGE (mc:MultiDefectComboNode",
        "MERGE (cf:CogneeFeedbackNode",
        "MERGE (d:DualGraphNode",
    ):
        assert merge in sync, merge
    assert "bounded to latest 256 insights" in sync
    assert "MissionTripletNode" in sync
    assert "SophiaEpisode" in sync
    assert "ArcadeDbMultiModelBridge" in sync


def test_canonical_plans_declare_six_ucb_variants_and_open_gaps() -> None:
    plan = _read("docs/00-MASTER-ARCHITECTURE-PLAN.md")
    assert "Die 6 UCB1-/Bandit-Varianten im System" in plan
    assert "Event-Reset Contextual C2UCB" in plan
    assert "W11 OFFEN" in plan
    assert "CFG_NEXT" in plan
    assert "TAINT_" in plan

    capsule = json.loads(_read("docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json"))
    stack = capsule["pkg157_live_architecture_sync_2026_12_27"]["cognitive_stack"]
    gaps = stack["proven_live_gaps_to_close"]
    assert "CFG_NEXT=0" in gaps[0]
    assert "DualGraphNode=0" in gaps[0]
    assert "W2 (33-44 rows)" in gaps[0]
    assert "W9 (0-10 rows)" in gaps[0]
    assert "W1..W11" in stack["primary_l2_graph"]
    pkg158 = capsule["pkg158_current_2026_12_27"]
    assert any("W11-Schema/Writer/Reader" in blocker for blocker in pkg158["open_blockers"])
    assert pkg158["E2"] == 0
    assert pkg158["E3"] == 0
    assert pkg158["full_loop_accepted"] is False
    sync_block = capsule["pkg157_live_architecture_sync_2026_12_27"]
    assert sync_block["evidence_boundary"].startswith("E2=0, E3=0")


def test_report_documents_live_readback_gaps() -> None:
    assert REPORT_PATH.is_file(), (
        "Faehigkeitsmatrix-Report fehlt: "
        "docs/reports/2026-12-27-pkg159-leontief-ucb-ladybug-capability-matrix.md"
    )
    report = REPORT_PATH.read_text(encoding="utf-8")
    required_tokens = (
        "919.155",
        "919.183",
        "CFG_NEXT=0",
        "DATA_DEP=0",
        "TAINT_SOURCE_OF=0",
        "TAINT_REACHES=0",
        "TAINT_SINKS_INTO=0",
        "TaintFlow=0",
        "VerifiedBounty",
        "SophiaEpisode",
        "CogneeFeedbackNode",
        "DualGraphNode",
        "MultiDefectComboNode",
        "DomainPatternNode",
        "PATTERN_MATCHES_CPG",
        "UPGRADED_FROM=0",
        "CausalChainEdge",
        "MovyFunctionNode",
        "MovyCallsEdge",
        "33-44",
        "W9",
        "VM1 10",
        "VM2 0",
        "W5",
        "W11",
        "6,95",
        "1,66",
        "12,6",
        "240",
        "143",
        "2,25",
        "71 Tabellen",
        "DefectClass30=0",
        "ipc_movy_control",
        "ipc_framework_observations=0",
        "ipc_ucb_combination_feedback.csv",
        "ucb_combination_feedback.arrow",
        "source_generation_sha256",
        "missing_receipt_coverage",
        "CLASS4_CONFIRMED",
        "knowledge_stores_active=2/5",
        "DuckPGQ",
        "ArcadeDB",
        "FalkorDB",
        "NOT_PROVISIONED",
        "1.152",
        "resolve_l2_graph_backend",
        "project_decoupled_verifier_search_parameters",
        "framework_execution_matrix",
        "query_wcoj_oracle_shared_cycles",
        "0,01",
        "<200",
        "Writer->Reader->Effect",
    )
    for token in required_tokens:
        assert token in report, f"Report enthaelt nicht den Pflicht-Token: {token!r}"
