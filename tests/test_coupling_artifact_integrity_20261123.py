"""Historical coupling specs are E1 references, never passing execution tests."""

import json
from pathlib import Path

from src.sui_audit_workflow.property_spec import PropertySpec, TransitionScope

ROOT = Path(__file__).resolve().parents[1]
SPECS = ROOT / "data/knowledge/codex_model_router_8_couplings_specs.json"


def _records():
    data = json.loads(SPECS.read_text(encoding="utf-8"))
    assert data["total_couplings"] == len(data["couplings"]) == 8
    return data["couplings"]


def test_historical_true_assertions_are_not_executed_evidence():
    records = _records()
    assert all(record["two_worlds_gate"]["passed"] for record in records)
    assert all("assert!(true, 0)" in record["compiled_artifacts"]["regression_test"]["test_code"]
               for record in records)
    assert all(record["requires_human_approval"] and record["needs_sandbox_validation"]
               for record in records)


def test_current_compiler_does_not_accept_literal_true_even_if_historical_gate_passed():
    for record in _records():
        spec = PropertySpec(
            property_id=record["coupling_id"],
            intent=record["coupling_name"],
            target_versions=[],
            state_bindings={},
            preconditions=[],
            transition_scope=TransitionScope.TRANSACTION_BLOCK,
            observation="true",
        )
        try:
            spec.compile_move_regression_test()
        except ValueError as exc:
            assert "non-vacuous" in str(exc)
        else:
            raise AssertionError("tautological historical coupling was accepted")
