use shadow_rust_controller::framework_adapters::{
    FrameworkExecutionOutput, FrameworkExecutionRequest, KnowledgeStoreClass,
    UnifiedFrameworkController,
};
use shadow_rust_controller::result_schema::{ExecutionStatus, NormalizedResult, PropertyStatus};
use shadow_rust_controller::scheduler::ToolArm;

fn request() -> FrameworkExecutionRequest {
    FrameworkExecutionRequest {
        job_id: "synthetic-job".into(),
        target_protocol: "synthetic".into(),
        target_package_id: "synthetic-package".into(),
        target_module: "fixture".into(),
        tool: ToolArm::MovyFuzzer,
        property_spec_id: "fixture-invariant".into(),
        oracle_harness_path: None,
        msl_spec_path: None,
        timeout_seconds: 1,
        ptb_max_commands: 0,
        simulated_oracle_lag_ms: 0,
        custom_cli_flags: vec![],
    }
}

fn output(req: &FrameworkExecutionRequest) -> FrameworkExecutionOutput {
    FrameworkExecutionOutput {
        job_id: req.job_id.clone(),
        tool: req.tool,
        raw_stdout: String::new(),
        raw_stderr: String::new(),
        exit_code: 0,
        duration_ms: 1,
        gas_consumed: None,
        counterexample_trace: Some(serde_json::json!({"synthetic": true})),
        violated_invariants: vec!["fixture-invariant".into()],
        target_knowledge_store: KnowledgeStoreClass::Verifikationswissen,
        state_divergence_detected: false,
        execution_timestamp: String::new(),
    }
}

#[test]
fn secondary_name_is_not_independent_evidence() {
    let req = request();
    let normalized = UnifiedFrameworkController::default().normalize_output(
        &req,
        &output(&req),
        Some(ToolArm::SuiMoveProver),
    );

    assert_eq!(normalized.execution_status, ExecutionStatus::Completed);
    assert_eq!(normalized.property_status, PropertyStatus::ViolationCandidate);
    assert!(!normalized.dual_tool_confirmation);
    assert!(normalized.secondary_tool.is_empty());
    assert!(normalized.package_digest.is_empty());
    assert!(normalized.tool_version.is_empty());
    assert!(normalized.evidence_refs.is_empty());
    assert!(!normalized.reproduced_on_fork);
    assert!(!normalized.capability_authorization_valid);
    assert!(!normalized.formal_invariant_violated);
    assert!(normalized.explain_gate_verdict(false).is_err());
}

#[test]
fn successful_exit_without_observations_is_inconclusive() {
    let req = request();
    let mut out = output(&req);
    out.counterexample_trace = None;
    out.violated_invariants.clear();

    let normalized = UnifiedFrameworkController::default().normalize_output(&req, &out, None);

    assert_eq!(normalized.execution_status, ExecutionStatus::Completed);
    assert_eq!(normalized.property_status, PropertyStatus::Inconclusive);
}

#[test]
fn mismatched_or_failed_output_cannot_be_a_candidate() {
    let req = request();
    let mut out = output(&req);
    out.job_id = "another-job".into();

    let normalized = UnifiedFrameworkController::default().normalize_output(&req, &out, None);
    assert_eq!(normalized.execution_status, ExecutionStatus::Failed);
    assert_eq!(normalized.property_status, PropertyStatus::Inconclusive);
    assert!(normalized.counterexample_witness.is_none());
    assert!(normalized.limitations.iter().any(|s| s.contains("does not match")));

    out.job_id = req.job_id.clone();
    out.exit_code = 1;
    out.duration_ms = 2_000;
    let normalized = UnifiedFrameworkController::default().normalize_output(&req, &out, None);
    assert_eq!(normalized.execution_status, ExecutionStatus::Failed);
    assert_eq!(normalized.property_status, PropertyStatus::Inconclusive);
    assert!(normalized.counterexample_witness.is_none());
}

#[test]
fn missing_confirmation_fields_are_rejected() {
    let value = serde_json::to_value(NormalizedResult::default()).unwrap();
    for field in [
        "reproduced_on_fork",
        "capability_authorization_valid",
        "formal_invariant_violated",
    ] {
        let mut incomplete = value.clone();
        incomplete.as_object_mut().unwrap().remove(field);
        let error = serde_json::from_value::<NormalizedResult>(incomplete).unwrap_err();
        assert!(error.to_string().contains(field));
    }
}

#[test]
fn default_result_does_not_claim_completed_execution_or_confirmation() {
    let result = NormalizedResult::default();
    assert_eq!(result.execution_status, ExecutionStatus::Unknown);
    assert!(!result.reproduced_on_fork);
    assert!(!result.capability_authorization_valid);
    assert!(!result.formal_invariant_violated);
}
