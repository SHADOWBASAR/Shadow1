"""Unit tests for Phase 2A: AntiFpGate non-monetary E2 technical witness preservation and Sophia cache protection."""

import hashlib
from typing import Any, Dict

import pytest

from src.sui_audit_workflow.anti_fp_gate import AntiFpGate, AntiFpEvaluationResult


def _make_candidate(**overrides: Any) -> Dict[str, Any]:
    smt_spec = "(declare-const amount Int)\n(assert (> amount 0))"
    formula_sha = hashlib.sha256(smt_spec.encode("utf-8")).hexdigest()

    candidate: Dict[str, Any] = {
        "finding_id": "TEST-FINDING-001",
        "package_norm": "0x42",
        "package_digest": "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890",
        "target_module": "test_mod::sub",
        "target_function": "test_mod::sub::target",
        "root_cause_ast_sink": "test_mod::sub::sink",
        "defect_class": "MOVE_ABORT_DOS",
        "property_id": "PROP_TEST_01",
        "oracle_triggered": "MoveAbortOracle",
        "pc": 10,
        "compiler_supported": True,
        "primary_solver_family": "Z3",
        "secondary_solver_family": "cvc5",
        "requires_spec_smt": smt_spec,
        "primary_formula_sha256": formula_sha,
        "secondary_formula_sha256": formula_sha,
        "formula_sha256": formula_sha,
        "non_vacuous_state": "CONFIRMED_NON_VACUOUS",
        "entry_abort_rate": 0.05,
        "delta_accum_net": -0.05,  # Pure gas cost for technical exploit
        "fork_reproducibility": 1.0,
        "concrete_witness": True,
        "has_prover_counterexample": True,
        "has_admin_cap_guard": False,
        "vacuous_requires": False,
        "patched_control": "ZERO_LOSS_PASS",
        "is_non_monetary": True,
    }
    candidate.update(overrides)
    return candidate


class TestAntiFpGateNonMonetaryE2:
    def test_non_monetary_move_abort_negative_delta_preserved_e2_no_sophia_poison(self) -> None:
        """Technical MoveAbort defect with negative delta (pure gas fee) must pass E2 and not poison Sophia."""
        gate = AntiFpGate()
        cand = _make_candidate(
            finding_id="E2-MOVE-ABORT-01",
            defect_class="MOVE_ABORT_DOS",
            is_non_monetary=True,
            delta_accum_net=-0.045,
        )
        res: AntiFpEvaluationResult = gate.evaluate_candidate(cand)

        assert res.passed is True
        assert res.is_true_positive is True
        assert res.gate_stage_failed is None
        assert res.details["e2_technical_verified"] is True
        assert res.details["e3_bounty_eligible"] is False
        assert res.details["economic_tier"] == "E2_TECHNICAL_WITNESS_SUB_THRESHOLD"
        assert res.details["poison_negative_cache"] is False
        assert res.details["is_non_monetary"] is True
        assert res.reward >= 0.85
        assert res.should_record_pull is True
        assert res.bounty_score > 0.0

    def test_non_monetary_protocol_freeze_negative_delta_preserved(self) -> None:
        """Protocol freeze / invariant violation with delta < 0 preserves E2 verification."""
        gate = AntiFpGate()
        cand = _make_candidate(
            finding_id="E2-FREEZE-02",
            defect_class="PROTOCOL_FREEZE_LIVENESS_FAILURE",
            oracle_triggered="LivenessFreezeOracle",
            is_non_monetary=False,
            delta_accum_net=-1.50,
        )
        res = gate.evaluate_candidate(cand)

        assert res.passed is True
        assert res.details["e2_technical_verified"] is True
        assert res.details["e3_bounty_eligible"] is False
        assert res.details["economic_tier"] == "E2_TECHNICAL_WITNESS_SUB_THRESHOLD"
        assert res.details["poison_negative_cache"] is False

    def test_non_monetary_invariant_violation_flag_preserved(self) -> None:
        """Candidate with has_invariant_violation=True preserves E2 verification."""
        gate = AntiFpGate()
        cand = _make_candidate(
            finding_id="E2-INVARIANT-03",
            defect_class="ARITHMETIC_INVARIANT_BROKEN",
            has_invariant_violation=True,
            delta_accum_net=-0.02,
        )
        res = gate.evaluate_candidate(cand)

        assert res.passed is True
        assert res.details["e2_technical_verified"] is True
        assert res.details["poison_negative_cache"] is False

    def test_monetary_exploit_negative_profit_rejected_as_gate_c(self) -> None:
        """Pure monetary exploit without technical defect that loses money fails Gate C and poisons cache."""
        gate = AntiFpGate()
        cand = _make_candidate(
            finding_id="MONETARY-NEG-01",
            defect_class="ARBITRAGE_EXTRACTION",
            oracle_triggered="ArbitrageProfitOracle",
            is_non_monetary=False,
            delta_accum_net=-10.0,
        )
        res = gate.evaluate_candidate(cand)

        assert res.passed is False
        assert res.is_true_positive is False
        assert res.gate_stage_failed == "Gate_C"
        assert res.details["economic_tier"] == "NEGATIVE_NET_PROFIT"
        assert res.details["e2_technical_verified"] is False
        assert res.details["poison_negative_cache"] is True
        assert res.reward == 0.0

    def test_genuine_false_positive_rejected_and_poisons_sophia_gate_b(self) -> None:
        """Single solver bypass must fail Gate B, fail E2 verification, and poison Sophia negative cache."""
        gate = AntiFpGate()
        cand = _make_candidate(
            finding_id="FP-SINGLE-SOLVER",
            secondary_solver_family=None,
            is_non_monetary=True,
        )
        res = gate.evaluate_candidate(cand)

        assert res.passed is False
        assert res.is_true_positive is False
        assert res.gate_stage_failed == "Gate_B"
        assert res.details["e2_technical_verified"] is False
        assert res.details["poison_negative_cache"] is True

    def test_genuine_false_positive_vacuous_spec_poisons_sophia_gate_c(self) -> None:
        """Vacuous spec must fail Gate C and poison Sophia negative cache."""
        gate = AntiFpGate()
        cand = _make_candidate(
            finding_id="FP-VACUOUS-SPEC",
            vacuous_requires=True,
            is_non_monetary=True,
        )
        res = gate.evaluate_candidate(cand)

        assert res.passed is False
        assert res.gate_stage_failed == "Gate_C"
        assert res.details["e2_technical_verified"] is False
        assert res.details["poison_negative_cache"] is True

    def test_genuine_false_positive_failed_patched_control_poisons_sophia(self) -> None:
        """Failed patched control must fail Gate C and poison Sophia negative cache."""
        gate = AntiFpGate()
        cand = _make_candidate(
            finding_id="FP-PATCHED-CTRL-FAIL",
            patched_control="FAILED",
            is_non_monetary=True,
        )
        res = gate.evaluate_candidate(cand)

        assert res.passed is False
        assert res.gate_stage_failed == "Gate_C"
        assert res.details["e2_technical_verified"] is False
        assert res.details["poison_negative_cache"] is True

    def test_genuine_false_positive_admin_cap_poisons_sophia_gate_d(self) -> None:
        """Privileged admin cap path must fail Gate D and poison Sophia negative cache."""
        gate = AntiFpGate()
        cand = _make_candidate(
            finding_id="FP-ADMIN-CAP",
            has_admin_cap_guard=True,
            is_non_monetary=True,
        )
        res = gate.evaluate_candidate(cand)

        assert res.passed is False
        assert res.gate_stage_failed == "Gate_D"
        assert res.details["e2_technical_verified"] is False
        assert res.details["poison_negative_cache"] is True

    def test_timeout_and_error_never_poison_sophia(self) -> None:
        """Timeout or runtime error must fail closed with 0 reward, but must NEVER poison Sophia cache."""
        gate = AntiFpGate()
        cand_timeout = _make_candidate(
            finding_id="TIMEOUT-01",
            is_timeout=True,
        )
        res_timeout = gate.evaluate_candidate(cand_timeout)
        assert res_timeout.passed is False
        assert res_timeout.reward == 0.0
        assert res_timeout.details["poison_negative_cache"] is False

        cand_error = _make_candidate(
            finding_id="ERROR-01",
            is_error=True,
        )
        res_error = gate.evaluate_candidate(cand_error)
        assert res_error.passed is False
        assert res_error.reward == 0.0
        assert res_error.details["poison_negative_cache"] is False
