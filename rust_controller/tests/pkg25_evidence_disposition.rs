use shadow_rust_controller::result_schema::{
    apply_phi_anti_fp_filter, classify_evidence_disposition, EvidenceDisposition, ExecutionStatus,
    NormalizedResult, PropertyStatus,
};

fn candidate() -> NormalizedResult {
    NormalizedResult {
        job_id: "candidate-1".into(),
        property_id: "candidate-invariant".into(),
        target_module: "module-under-test".into(),
        execution_status: ExecutionStatus::Completed,
        property_status: PropertyStatus::ViolationCandidate,
        evaluated_tool: "Movy".into(),
        secondary_tool: "cvc5".into(),
        dual_tool_confirmation: true,
        reproduced_on_fork: true,
        capability_authorization_valid: true,
        formal_invariant_violated: true,
        counterexample_witness: Some(serde_json::json!({"witness": true})),
        p_bounty_score: 0.95,
        ..NormalizedResult::default()
    }
}

#[test]
fn missing_evidence_and_provenance_are_unverified_not_false_positives() {
    let mut missing_evidence = candidate();
    missing_evidence.package_digest = "sha256_bound".into();
    let reason = missing_evidence.explain_gate_verdict(false).unwrap_err();
    assert!(reason.contains("MISSING_EVIDENCE"));
    assert_eq!(
        classify_evidence_disposition(&missing_evidence, &reason),
        EvidenceDisposition::Unverified
    );
    let report = apply_phi_anti_fp_filter(&[missing_evidence.clone()], &[]);
    assert_eq!(
        report.confirmed_false_positive_count(&[missing_evidence]),
        0
    );

    let mut missing_provenance = candidate();
    missing_provenance.evidence_refs.push("receipt".into());
    let reason = missing_provenance.explain_gate_verdict(false).unwrap_err();
    assert!(reason.contains("MISSING_PROVENANCE"));
    assert_eq!(
        classify_evidence_disposition(&missing_provenance, &reason),
        EvidenceDisposition::Unverified
    );
    let report = apply_phi_anti_fp_filter(&[missing_provenance.clone()], &[]);
    assert_eq!(
        report.confirmed_false_positive_count(&[missing_provenance]),
        0
    );
}

#[test]
fn patched_ground_truth_counterexample_is_falsified() {
    let mut patched = candidate();
    patched.patched_gt_false_positives = 1;
    let reason = patched.explain_gate_verdict(false).unwrap_err();
    assert!(reason.contains("PATCHED_GT_FP"));
    assert_eq!(
        classify_evidence_disposition(&patched, &reason),
        EvidenceDisposition::Falsified
    );
    let report = apply_phi_anti_fp_filter(&[patched.clone()], &[]);
    assert_eq!(report.confirmed_false_positive_count(&[patched]), 1);
}

#[test]
fn a_reason_string_cannot_forge_a_patched_control_false_positive() {
    let plain = candidate();
    assert_eq!(
        classify_evidence_disposition(&plain, "REJECTED_RULE5_PATCHED_GT_FP"),
        EvidenceDisposition::Unverified
    );
}
