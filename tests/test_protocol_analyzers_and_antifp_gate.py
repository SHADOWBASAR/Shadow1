"""PKG-23 deterministic protocol/anomaly fixtures and anti-FP Bayes/E2/E3 separation."""
import pytest

from src.sui_audit_workflow.anti_fp_gate import AntiFpGate
from src.sui_audit_workflow.protocol_analyzers import CetusAnalyzer, DeepBookAnalyzer, NaviAnalyzer
from src.sui_audit_workflow.scheduler import CANONICAL_GATE_B_THRESHOLD, compute_two_witness_posterior


def _candidate(**changes):
    candidate = {"finding_id": "f1", "target_function": "pool::swap", "root_cause_ast_sink": "pool::swap",
                 "oracle_triggered": "PrecisionLossOracle", "primary_solver_family": "Z3",
                 "secondary_solver_family": "cvc5", "delta_accum_net": 150.0,
                 "fork_reproducibility": 1.0, "concrete_witness": True,
                 "non_vacuous_state": "CONFIRMED_NON_VACUOUS"}
    candidate.update(changes)
    return candidate


def test_canonical_two_witness_bayes_threshold():
    assert compute_two_witness_posterior() >= CANONICAL_GATE_B_THRESHOLD == 0.9346
    result = AntiFpGate().evaluate_candidate(_candidate())
    assert result.details["bayes_posterior"] == pytest.approx(0.9346153846153846)
    assert result.passed and result.is_true_positive


@pytest.mark.parametrize("fn", ["0x1::string::append", "0x2::balance::join", "app::string_tools::parse", "app::ymd_from_unix_ms"])
def test_precision_loss_utility_false_positives_are_rejected(fn):
    result = AntiFpGate().evaluate_candidate(_candidate(target_function=fn, root_cause_ast_sink=fn))
    assert not result.passed and not result.is_true_positive
    assert result.gate_stage_failed == "Gate_C"
    assert result.bounty_score == 0.0


def test_two_distinct_witnesses_required_and_batch_metrics_separate_e2_e3():
    gate = AntiFpGate()
    results = gate.evaluate_batch([_candidate(finding_id="e3", target_function="pool::swap"),
                                   _candidate(finding_id="e2", target_function="pool::repay", delta_accum_net=15),
                                   _candidate(finding_id="bad", target_function="0x1::string::append"),
                                   _candidate(finding_id="same", target_function="pool::borrow", secondary_solver_family="Z3")])
    metrics = gate.summarize_gate_metrics(results)
    assert metrics == {"total": 4, "e2_technical_verified": 2, "e3_bounty_eligible": 1,
                       "rejected": 2, "gate_failures": {"Gate_A": 0, "Gate_B": 1, "Gate_C": 1, "Gate_D": 0}}
    assert results[1].is_true_positive and results[1].passed and not results[1].details["e3_bounty_eligible"]
    assert results[3].details["bayes_posterior"] == 0.0


def test_protocol_analyzers_numeric_boundaries_not_exploit_claims():
    assert CetusAnalyzer.verify_clmm_shift_and_liquidity(1, 1 << 192, 1)["has_overflow_risk"]
    assert not CetusAnalyzer.verify_clmm_shift_and_liquidity(1, (1 << 192) - 1, 1)["has_overflow_risk"]
    assert DeepBookAnalyzer.verify_margin_depth_overflow(1 << 127, 3)["overflows_u128"]
    assert NaviAnalyzer.verify_ray_math_and_oracle_lag(20000, 1000)["is_stale"]
