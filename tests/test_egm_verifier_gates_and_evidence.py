"""Project SHADOW — Elephant-Goldfish & Gate A-D Independent Verification Suite.

Validates the uncompromised invariants:
1. Strict evidence hierarchy: E1 (Candidate/Prior) != E2 (Dual-Witness Technical Proof) != E3 (Mainnet Replay Bounty).
2. No E2/E3 bounty without >= 2 independent witness families AND coupled Patched-Negative-Controls.
3. Full Gate A (Syntax/Compiler), Gate B (Z3+cvc5 93.46%), Gate C (Economic Profit/Reachability/Non-Vacuity/Anti-Heuristic),
   and Gate D (Privileged Access AdminCap/TreasuryCap & Canonical RFC-8785 SHA-256 Deduplication).
"""

from __future__ import annotations

import hashlib
import pytest
from typing import Any, Dict

from src.sui_audit_workflow.anti_false_positive_validator import (
    AntiFalsePositiveValidator,
    EvidenceEvidenceItem,
    FindingCandidate,
    PolicyGateAction,
    TruthSourceType,
    ValidationVerdict,
)
from src.sui_audit_workflow.anti_fp_gate import AntiFpGate, AntiFpEvaluationResult
from src.sui_audit_workflow.defensive_math_and_antifp_guard import NonVacuityStatus
from src.sui_audit_workflow.scheduler import CANONICAL_GATE_B_THRESHOLD, compute_two_witness_posterior


def _make_e2_valid_candidate(**overrides: Any) -> Dict[str, Any]:
    """Create a fully valid baseline E2 technical witness candidate."""
    smt_spec = "(declare-const amount Int)\n(assert (> amount 0))"
    formula_sha = hashlib.sha256(smt_spec.encode("utf-8")).hexdigest()
    
    candidate: Dict[str, Any] = {
        "finding_id": "SHADOW-TEST-E2-001",
        "package_norm": "0x1234abcd",
        "package_digest": "3a4b5c6d7e8f901234567890abcdef1234567890abcdef1234567890abcdef12",
        "target_module": "cetus_clmm::pool",
        "target_function": "cetus_clmm::pool::swap",
        "root_cause_ast_sink": "cetus_clmm::pool::swap_exact_in",
        "defect_class": "PRECISION_LOSS_ARITHMETIC",
        "property_id": "PROP_INVARIANT_SOLVENCY_01",
        "oracle_triggered": "SolvencyOracle",
        "pc": 12,
        "compiler_supported": True,
        "primary_solver_family": "Z3",
        "secondary_solver_family": "cvc5",
        "requires_spec_smt": smt_spec,
        "primary_formula_sha256": formula_sha,
        "secondary_formula_sha256": formula_sha,
        "formula_sha256": formula_sha,
        "non_vacuous_state": "CONFIRMED_NON_VACUOUS",
        "entry_abort_rate": 0.05,
        "delta_accum_net": 75.0,  # <= $100 -> valid E2 technical witness, sub-threshold for E3 bounty
        "fork_reproducibility": 1.0,
        "concrete_witness": True,
        "has_prover_counterexample": True,
        "has_admin_cap_guard": False,
        "vacuous_requires": False,
        "patched_control": "ZERO_LOSS_PASS",
        "patched_control_passed": True,
        "patched_ground_truth_fp_count": 0,
        "require_patched_control": True,
    }
    candidate.update(overrides)
    return candidate


class TestElephantGoldfishEvidenceHierarchy:
    """Task 1: Verify strict evidence hierarchy E1 != E2 != E3."""

    def test_e1_candidate_cannot_pass_gate_b_without_dual_solvers(self) -> None:
        """E1 static analysis or single-tool candidate must fail Gate B."""
        gate = AntiFpGate()
        e1_candidate = _make_e2_valid_candidate(
            finding_id="E1-CANDIDATE-01",
            primary_solver_family="Skry_Datalog",
            secondary_solver_family="",  # single tool only
        )
        res = gate.evaluate_candidate(e1_candidate)
        assert res.is_true_positive is False
        assert res.passed is False
        assert res.gate_stage_failed == "Gate_B"
        assert res.bounty_score == 0.0
        assert any("Single-tool bypass blocked" in r for r in res.rejection_reasons)

    def test_e2_technical_witness_sub_threshold_is_true_positive_but_no_e3_bounty(self) -> None:
        """E2 technical findings (delta <= $100) are True Positives, NEVER false positives, but NOT E3."""
        gate = AntiFpGate()
        e2_sub_threshold = _make_e2_valid_candidate(
            finding_id="E2-TECH-01",
            delta_accum_net=50.0,  # Sub-threshold
        )
        res = gate.evaluate_candidate(e2_sub_threshold)
        assert res.is_true_positive is True
        assert res.passed is True  # Decoupled: technical verification passes (E2), while e3_bounty_eligible tracks >$100 bounty
        assert res.details["e2_technical_verified"] is True
        assert res.details["e3_bounty_eligible"] is False
        assert res.details["economic_tier"] == "E2_TECHNICAL_WITNESS_SUB_THRESHOLD"
        assert any("Sub-threshold E3 economic delta" in r for r in res.rejection_reasons)

    def test_e3_bounty_eligibility_requires_delta_net_over_100_usd(self) -> None:
        """E3 bounty requires all E2 requirements PLUS delta_accum_net > $100.0."""
        gate = AntiFpGate()
        e3_candidate = _make_e2_valid_candidate(
            finding_id="E3-BOUNTY-01",
            delta_accum_net=150.0,  # > $100.0 threshold
        )
        res = gate.evaluate_candidate(e3_candidate)
        assert res.is_true_positive is True
        assert res.passed is True
        assert res.gate_stage_failed is None
        assert res.details["e2_technical_verified"] is True
        assert res.details["e3_bounty_eligible"] is True
        assert res.details["economic_tier"] == "E3_BOUNTY_ELIGIBLE"
        assert res.bounty_score > 0.5


class TestElephantGoldfishIndependentWitnessesAndNegativeControl:
    """Task 2: Ensure no E2/E3 bounty without independent witness families and coupled patched-negative controls."""

    def test_same_solver_echo_is_strictly_rejected(self) -> None:
        """Same-solver echo (Z3 == Z3 or cvc5 == cvc5) must fail Gate B."""
        gate = AntiFpGate()
        echo_candidate = _make_e2_valid_candidate(
            finding_id="ECHO-SOLVER-01",
            primary_solver_family="Z3",
            secondary_solver_family="Z3",
        )
        res = gate.evaluate_candidate(echo_candidate)
        assert res.is_true_positive is False
        assert res.passed is False
        assert res.gate_stage_failed == "Gate_B"
        assert any("Same-solver echo rejection" in r for r in res.rejection_reasons)

    def test_mismatched_formula_sha256_fails_gate_b(self) -> None:
        """Dual solvers evaluating different SMT formulas must fail Gate B."""
        gate = AntiFpGate()
        tampered_candidate = _make_e2_valid_candidate(
            finding_id="TAMPERED-SHA-01",
            primary_formula_sha256="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            secondary_formula_sha256="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        )
        res = gate.evaluate_candidate(tampered_candidate)
        assert res.is_true_positive is False
        assert res.passed is False
        assert res.gate_stage_failed == "Gate_B"
        assert any("Dual-solver formula_sha256 check failed" in r for r in res.rejection_reasons)

    def test_coupled_patched_negative_control_failure_blocks_e2_and_e3(self) -> None:
        """If bug reproduces on patched bytecode (patched_control_passed=False or status=REPRODUCED_FP), reject."""
        gate = AntiFpGate()
        failing_ctrl_candidate = _make_e2_valid_candidate(
            finding_id="PATCHED-FAIL-01",
            delta_accum_net=250.0,
            patched_control_passed=False,
            patched_control="REPRODUCED_FP",
            patched_ground_truth_fp_count=1,
        )
        res = gate.evaluate_candidate(failing_ctrl_candidate)
        assert res.is_true_positive is False
        assert res.passed is False
        assert res.gate_stage_failed == "Gate_C"
        assert res.bounty_score == 0.0
        assert any("Coupled Patched-Negative-Control failed" in r for r in res.rejection_reasons)

    def test_missing_verified_patched_control_when_required_is_rejected(self) -> None:
        """Missing ZERO_LOSS_PASS or UNSAT when require_patched_control=True must fail Gate C."""
        gate = AntiFpGate()
        unverified_ctrl_candidate = _make_e2_valid_candidate(
            finding_id="PATCHED-UNVERIFIED-01",
            delta_accum_net=500.0,
            require_patched_control=True,
            patched_control="UNVERIFIED",
            patched_control_passed=None,
        )
        res = gate.evaluate_candidate(unverified_ctrl_candidate)
        assert res.is_true_positive is False
        assert res.passed is False
        assert res.gate_stage_failed == "Gate_C"
        assert any("missing ZERO_LOSS_PASS/UNSAT" in r for r in res.rejection_reasons)


class TestElephantGoldfishGateACriteria:
    """Task 3a: Gate A — Syntax and Compiler Validity."""

    def test_unsupported_compiler_or_corrupt_bytecode_rejected(self) -> None:
        """Bytecode deserialization or compiler failure must fail Gate A."""
        gate = AntiFpGate()
        bad_bytecode_candidate = _make_e2_valid_candidate(
            finding_id="GATE-A-CORRUPT",
            compiler_supported=False,
        )
        res = gate.evaluate_candidate(bad_bytecode_candidate)
        assert res.is_true_positive is False
        assert res.passed is False
        assert res.gate_stage_failed == "Gate_A"
        assert any("Compiler unsupported" in r for r in res.rejection_reasons)


class TestElephantGoldfishGateBCriteria:
    """Task 3b: Gate B — Multi-Solver Bayesian Consensus (93.46%)."""

    def test_canonical_bayesian_posterior_matches_canonical_threshold(self) -> None:
        """Two independent witnesses must yield posterior >= 0.9346."""
        posterior = compute_two_witness_posterior()
        assert posterior >= CANONICAL_GATE_B_THRESHOLD
        assert round(posterior, 4) == 0.9346


class TestElephantGoldfishGateCCriteria:
    """Task 3c: Gate C — Reachability, Profit, Non-Vacuity, Anti-Heuristic."""

    def test_unreachable_state_high_abort_rate_rejected(self) -> None:
        """Abort rate >= 50% indicates unreachable execution state on-chain."""
        gate = AntiFpGate()
        unreachable = _make_e2_valid_candidate(
            finding_id="GATE-C-UNREACHABLE",
            entry_abort_rate=0.55,
        )
        res = gate.evaluate_candidate(unreachable)
        assert res.is_true_positive is False
        assert res.gate_stage_failed == "Gate_C"
        assert any("entry abort rate 55.0% >= 50%" in r for r in res.rejection_reasons)

    def test_vacuous_spec_rejected(self) -> None:
        """Requires condition evaluating to False is vacuous and must be rejected."""
        gate = AntiFpGate()
        vacuous = _make_e2_valid_candidate(
            finding_id="GATE-C-VACUOUS",
            vacuous_requires=True,
        )
        res = gate.evaluate_candidate(vacuous)
        assert res.is_true_positive is False
        assert res.gate_stage_failed == "Gate_C"
        assert any("Vacuous specification" in r for r in res.rejection_reasons)

    def test_unconfirmed_non_vacuous_state_rejected(self) -> None:
        """Tri-state non-vacuous state must be CONFIRMED_NON_VACUOUS; UNCHECKED or VACUOUS rejected."""
        gate = AntiFpGate()
        unchecked = _make_e2_valid_candidate(
            finding_id="GATE-C-UNCHECKED",
            non_vacuous_state="UNCHECKED",
        )
        res = gate.evaluate_candidate(unchecked)
        assert res.is_true_positive is False
        assert res.gate_stage_failed == "Gate_C"
        assert any("SMT Non-Vacuity guard failed" in r for r in res.rejection_reasons)

    def test_infinite_loop_heuristic_artifact_blocked(self) -> None:
        """InfiniteLoopOracle in wit_table::new at pc <= 2 is an initialization artifact."""
        gate = AntiFpGate()
        loop_artifact = _make_e2_valid_candidate(
            finding_id="GATE-C-LOOP-ARTIFACT",
            oracle_triggered="InfiniteLoopOracle",
            target_function="wit_table::new",
            pc=1,
        )
        res = gate.evaluate_candidate(loop_artifact)
        assert res.is_true_positive is False
        assert res.gate_stage_failed == "Gate_C"
        assert any("Heuristic loop counter artifact blocked" in r for r in res.rejection_reasons)

    def test_static_linter_artifact_without_profit_blocked(self) -> None:
        """0x2::balance::join without economic profit is a static linter false positive."""
        gate = AntiFpGate()
        lint_fp = _make_e2_valid_candidate(
            finding_id="GATE-C-LINT-FP",
            target_function="0x2::balance::join",
            root_cause_ast_sink="0x2::balance::join",
            delta_accum_net=0.0,
        )
        res = gate.evaluate_candidate(lint_fp)
        assert res.is_true_positive is False
        assert res.gate_stage_failed == "Gate_C"
        assert any("Static linter artifact blocked" in r for r in res.rejection_reasons)

    def test_utility_precision_loss_fp_blocked(self) -> None:
        """PrecisionLoss in string_tools, hex formatting, etc. are utility artifacts."""
        gate = AntiFpGate()
        utility_fp = _make_e2_valid_candidate(
            finding_id="GATE-C-UTIL-FP",
            oracle_triggered="PrecisionLossOracle",
            target_function="string_tools::u64_to_string",
            root_cause_ast_sink="string_tools::u64_to_string",
        )
        res = gate.evaluate_candidate(utility_fp)
        assert res.is_true_positive is False
        assert res.gate_stage_failed == "Gate_C"
        assert any("PrecisionLossOracle stdlib/utility false positive blocked" in r for r in res.rejection_reasons)

    def test_negative_net_profit_fails_gate_c_and_blocks_bounty(self) -> None:
        """Negative net economic profit (gas exceeds profit) fails Gate C and blocks bounty."""
        gate = AntiFpGate()
        neg_profit = _make_e2_valid_candidate(
            finding_id="GATE-C-NEG-PROFIT",
            delta_accum_net=-10.0,
        )
        res = gate.evaluate_candidate(neg_profit)
        assert res.passed is False
        assert res.gate_stage_failed == "Gate_C"
        assert res.details["economic_tier"] == "NEGATIVE_NET_PROFIT"
        assert any("Negative net economic profit" in r for r in res.rejection_reasons)


class TestElephantGoldfishGateDCriteria:
    """Task 3d: Gate D — Privileged Access Control & SHA-256 Deduplication."""

    def test_admin_cap_privileged_execution_rejected(self) -> None:
        """Execution paths protected by AdminCap/TreasuryCap are rejected from public bounty."""
        gate = AntiFpGate()
        admin_cap_candidate = _make_e2_valid_candidate(
            finding_id="GATE-D-ADMIN-CAP",
            has_admin_cap_guard=True,
            delta_accum_net=1000.0,
        )
        res = gate.evaluate_candidate(admin_cap_candidate)
        assert res.is_true_positive is False
        assert res.passed is False
        assert res.gate_stage_failed == "Gate_D"
        assert res.bounty_score == 0.0
        assert any("AdminCap/TreasuryCap" in r for r in res.rejection_reasons)

    def test_duplicate_sha256_detection_blocked(self) -> None:
        """Duplicate findings matching existing canonical key SHA-256 must be rejected."""
        gate = AntiFpGate()
        first_candidate = _make_e2_valid_candidate(
            finding_id="DEDUP-001",
            delta_accum_net=500.0,
        )
        res1 = gate.evaluate_candidate(first_candidate)
        assert res1.passed is True

        # Second candidate with same package, module, function, defect_class, root_cause
        dup_candidate = _make_e2_valid_candidate(
            finding_id="DEDUP-002",
            delta_accum_net=500.0,
        )
        res2 = gate.evaluate_candidate(dup_candidate)
        assert res2.is_true_positive is False
        assert res2.passed is False
        assert res2.gate_stage_failed == "Gate_D"
        assert any("Duplicate finding detected" in r for r in res2.rejection_reasons)


class TestElephantGoldfishTruthHierarchyAndBatchSeparation:
    """Truth Source Hierarchy and Batch Separation metrics."""

    def test_truth_hierarchy_rejects_ungrounded_llm_and_unverified_poc(self) -> None:
        """Low-trust ungrounded sources must be blocked with RESTRICT_TO_READONLY_SANDBOX."""
        validator = AntiFalsePositiveValidator(min_truth_threshold=0.85)

        llm_candidate = FindingCandidate(
            candidate_id="LLM-01",
            target_protocol="cetus",
            target_module="pool",
            target_function="swap",
            hypothesis_summary="Unverified LLM defect candidate",
            evidence_items=[
                EvidenceEvidenceItem(
                    source_type=TruthSourceType.LLM_HYPOTHESIS_UNGROUNDED,
                    identifier="LLM-PROMPT-1",
                    description="Unverified LLM hallucination",
                    verified_at="2026-12-09T00:00:00Z",
                    confidence=0.10,
                )
            ],
        )
        report = validator.evaluate_finding(llm_candidate)
        assert report.verdict == ValidationVerdict.FALSE_POSITIVE_OR_UNVERIFIED
        assert report.policy_action == PolicyGateAction.RESTRICT_TO_READONLY_SANDBOX
        assert report.is_actionable_by_swarm is False

    def test_truth_hierarchy_accepts_formal_prover_counterexample(self) -> None:
        """Formal prover + onchain tx satisfies hard truth requirement (weight 0.99)."""
        validator = AntiFalsePositiveValidator(min_truth_threshold=0.85)

        prover_candidate = FindingCandidate(
            candidate_id="PROVER-01",
            target_protocol="cetus",
            target_module="pool",
            target_function="swap",
            hypothesis_summary="Formal Z3 counterexample verified on-chain",
            has_prover_counterexample=True,
            evidence_items=[
                EvidenceEvidenceItem(
                    source_type=TruthSourceType.FORMAL_PROVER_AND_ONCHAIN_TX,
                    identifier="Z3-COUNTEREXAMPLE-1",
                    description="Formal Z3 SMT counterexample",
                    verified_at="2026-12-09T00:00:00Z",
                    confidence=0.99,
                )
            ],
        )
        report = validator.evaluate_finding(prover_candidate)
        assert report.verdict == ValidationVerdict.TRUE_POSITIVE_VERIFIED
        assert report.policy_action == PolicyGateAction.PERMIT_PRODUCTION_PIPELINE
        assert report.is_actionable_by_swarm is True
        assert report.truth_confidence >= 0.95

    def test_batch_summarize_gate_metrics_cleanly_separates_e2_from_e3(self) -> None:
        """Batch metrics must distinguish e2_technical_verified from e3_bounty_eligible."""
        gate = AntiFpGate()
        batch = [
            _make_e2_valid_candidate(finding_id="batch-e3", target_function="cetus::pool::swap", root_cause_ast_sink="cetus::pool::swap", delta_accum_net=500.0),
            _make_e2_valid_candidate(finding_id="batch-e2", target_function="cetus::pool::flash_swap", root_cause_ast_sink="cetus::pool::flash_swap", delta_accum_net=40.0),
            _make_e2_valid_candidate(finding_id="batch-gate-a", target_function="cetus::pool::deposit", root_cause_ast_sink="cetus::pool::deposit", compiler_supported=False),
            _make_e2_valid_candidate(finding_id="batch-gate-b", target_function="cetus::pool::withdraw", root_cause_ast_sink="cetus::pool::withdraw", secondary_solver_family=""),
            _make_e2_valid_candidate(finding_id="batch-gate-c", target_function="cetus::pool::collect_fee", root_cause_ast_sink="cetus::pool::collect_fee", entry_abort_rate=0.75),
            _make_e2_valid_candidate(finding_id="batch-gate-d", target_function="cetus::pool::set_pause", root_cause_ast_sink="cetus::pool::set_pause", has_admin_cap_guard=True),
        ]
        results = gate.evaluate_batch(batch)
        metrics = gate.summarize_gate_metrics(results)

        assert metrics["total"] == 6
        assert metrics["e2_technical_verified"] == 2  # batch-e3 and batch-e2
        assert metrics["e3_bounty_eligible"] == 1      # only batch-e3
        assert metrics["rejected"] == 4                # gate-a, gate-b, gate-c, gate-d
        assert metrics["gate_failures"] == {
            "Gate_A": 1,
            "Gate_B": 1,
            "Gate_C": 1,
            "Gate_D": 1,
        }

