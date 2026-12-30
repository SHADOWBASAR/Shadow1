//! P3 regressions for target binding in secondary SMT evidence.
#[path = "../src/main.rs"]
mod controller_binary;
use controller_binary::verify_causal_witness_match;

fn report_json(
    module_id: &str,
    verification_passed: bool,
    counterexample_trace: Option<&str>,
) -> String {
    serde_json::json!({
        "module_id": module_id,
        "spec_name": "spec_test",
        "prover_backend": "Z3",
        "verification_passed": verification_passed,
        "counterexample_trace": counterexample_trace,
        "z3_resource_units": 0,
        "duration_ms": 1,
        "timestamp": "2026-11-21T00:00:00Z"
    })
    .to_string()
}

#[test]
fn unbound_smt_model_is_rejected_even_when_caller_supplies_target() {
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        "sat\n(model (define-fun x () Int 1))",
        "Z3_cvc5_SMT",
    ));
}

#[test]
fn matching_report_label_and_model_do_not_establish_formula_provenance() {
    let report = report_json(
        "cetus::pool::swap",
        false,
        Some("sat\n(model (define-fun x () Int 1))"),
    );
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &report,
        "Z3_cvc5_SMT"
    ));
}

#[test]
fn conflicting_module_id_is_rejected_even_when_other_report_field_mentions_target() {
    let mut report = serde_json::from_str::<serde_json::Value>(&report_json(
        "suilend::lending::borrow",
        false,
        Some("sat\n(model (define-fun x () Int 1))"),
    ))
    .unwrap();
    report["note"] = serde_json::json!("requested cetus::pool::swap");
    let report = report.to_string();
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &report,
        "Z3_cvc5_SMT"
    ));
}

#[test]
fn helper_identity_sharing_target_suffix_is_rejected() {
    let report = report_json(
        "helper::pool::swap",
        false,
        Some("sat\n(model (define-fun x () Int 1))"),
    );
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &report,
        "Z3_cvc5_SMT"
    ));
}

#[test]
fn model_with_conflicting_identity_cannot_pass_on_requested_target_text_alone() {
    let report = report_json(
        "cetus::pool::swap",
        false,
        Some("sat\n(model (define-fun target () String \"cetus::pool::swap\") (define-fun helper () String \"helper::pool::swap\"))"),
    );
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &report,
        "Z3_cvc5_SMT"
    ));
}

#[test]
fn noncanonical_identity_with_extra_path_segments_is_rejected() {
    let report = report_json(
        "helper::cetus::pool::swap",
        false,
        Some("sat\n(model (define-fun x () Int 1))"),
    );
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &report,
        "Z3_cvc5_SMT"
    ));
}

#[test]
fn exact_report_label_and_model_do_not_establish_formula_provenance() {
    let report = report_json(
        "cetus::pool::swap",
        false,
        Some("sat\n(model (define-fun x () Int 1))"),
    );
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &report,
        "Z3_cvc5_SMT"
    ));
}

#[test]
fn missing_counterexample_trace_is_rejected_even_with_bound_module_id() {
    let report = report_json("cetus::pool::swap", false, None);
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &report,
        "Z3_cvc5_SMT"
    ));
}

#[test]
fn misleading_report_suffix_is_rejected() {
    let report = report_json("cetus::pool::swap", false, None);
    let report = format!(
        "{report} {forged}",
        forged = r#""counterexample_trace":"sat\n(model fake)""#
    );
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &report,
        "Z3_cvc5_SMT"
    ));
}

#[test]
fn full_report_marked_verified_is_rejected_by_smt_secondary_guard() {
    let report = report_json("cetus::pool::swap", true, None);
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &report,
        "Z3_cvc5_SMT"
    ));
}

#[test]
fn malformed_report_with_missing_required_fields_is_rejected() {
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        r#"{"module_id":"cetus::pool::swap","verification_passed":false,"counterexample_trace":"sat\n(model x)"}"#,
        "Z3_cvc5_SMT",
    ));
}

#[test]
fn model_marker_outside_counterexample_trace_is_not_enough() {
    let mut report = serde_json::from_str::<serde_json::Value>(&report_json(
        "cetus::pool::swap",
        false,
        Some("sat without a model"),
    ))
    .unwrap();
    report["note"] = serde_json::json!("(model forged text)");
    let report = report.to_string();
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &report,
        "Z3_cvc5_SMT"
    ));
}
