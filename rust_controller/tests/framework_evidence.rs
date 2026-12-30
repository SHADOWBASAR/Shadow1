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
    assert_eq!(
        normalized.property_status,
        PropertyStatus::ViolationCandidate
    );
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
    assert!(normalized
        .limitations
        .iter()
        .any(|s| s.contains("does not match")));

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

#[test]
fn wired_adapters_enforce_real_cli_contracts_and_honest_unavailability() {
    use shadow_adapter_decompiler::RevelaDecompilerAdapter;
    use shadow_adapter_rust_fuzz::{FuzzAdapterStatus, RustFuzzTargetConfig};
    use shadow_adapter_sui_prover::{AdapterExecutionStatus, SuiProverTelemetry};
    use shadow_adapter_sui_simulation::{GrpcEndpointKind, SimulationStatus};
    use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;
    use std::io::{Read, Write};
    use std::net::TcpListener;
    use std::path::Path;

    // 1. SuiProverAdapter contract via UnifiedFrameworkController
    let prover_cmd = UnifiedFrameworkController::build_sui_prover_adapter_cmd(
        "sui-prover",
        "specs/pool.move",
        &["-t", "30"],
    );
    assert_eq!(
        prover_cmd,
        vec!["sui-prover", "--path", "specs/pool.move", "-t", "30"]
    );
    assert!(matches!(
        UnifiedFrameworkController::check_sui_prover_available("/nonexistent/bin/sui-prover"),
        Err(AdapterExecutionStatus::ToolUnavailable(_))
    ));
    let non_vacuous = SuiProverTelemetry {
        annotated_specs_count: 2,
        verified_targets: 2,
        boogie_vc_count: 4,
        vacuous_requires_check: false,
        solver_family: "Z3_BV256".to_string(),
    };
    assert!(UnifiedFrameworkController::is_non_vacuous_prover_telemetry(
        &non_vacuous
    ));
    let vacuous = SuiProverTelemetry {
        vacuous_requires_check: true,
        ..non_vacuous
    };
    assert!(!UnifiedFrameworkController::is_non_vacuous_prover_telemetry(&vacuous));

    // 2. RevelaDecompilerAdapter contract (--bytecode <FILE>, magic 0xA11CEB0B, SHA-256)
    let revela_args = UnifiedFrameworkController::build_revela_adapter_args(
        "revela",
        Path::new("build/cetus/pool.mv"),
    );
    assert_eq!(revela_args, vec!["--bytecode", "build/cetus/pool.mv"]);
    assert!(RevelaDecompilerAdapter::is_valid_move_magic_bytes(&[
        0xa1, 0x1c, 0xeb, 0x0b, 0x06
    ]));
    assert!(!RevelaDecompilerAdapter::is_valid_move_magic_bytes(&[
        0xde, 0xad, 0xc0, 0xde
    ]));

    // 3. SuiCompilerAdapter digest determinism + missing module rejection
    let d1 = UnifiedFrameworkController::compute_compiled_package_digest(&[
        ("pool", &[0xa1, 0x1c, 0xeb, 0x0b][..]),
        ("math", &[0x01, 0x02][..]),
    ]);
    let d2 = UnifiedFrameworkController::compute_compiled_package_digest(&[
        ("math", &[0x01, 0x02][..]),
        ("pool", &[0xa1, 0x1c, 0xeb, 0x0b][..]),
    ]);
    assert_eq!(d1, d2);
    assert!(d1.starts_with("sha256:"));
    assert!(
        VmExecutionBridge::compute_package_bytecode_digest(Path::new("/nonexistent/pkg")).is_err()
    );

    // 4. SuiSimulationClient HTTP/2 endpoint resolution, offline fail-closed & live SETTINGS probe
    assert_eq!(
        VmExecutionBridge::resolve_grpc_endpoint_kind("http://127.0.0.1:9002"),
        GrpcEndpointKind::Checkpoint339738000Port9002
    );
    assert_eq!(
        VmExecutionBridge::resolve_grpc_endpoint_kind("http://127.0.0.1:9005"),
        GrpcEndpointKind::Checkpoint341905794Port9005
    );
    let closed_listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let closed_port = closed_listener.local_addr().unwrap().port();
    drop(closed_listener);
    assert!(matches!(
        UnifiedFrameworkController::probe_simulation_http2_endpoint(
            GrpcEndpointKind::Custom(format!("http://127.0.0.1:{}", closed_port)),
            150
        ),
        Err(SimulationStatus::Offline(_))
    ));

    let live_listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let live_addr = live_listener.local_addr().unwrap();
    let server = std::thread::spawn(move || {
        let (mut sock, _) = live_listener.accept().unwrap();
        let mut buf = [0u8; 64];
        let _ = sock.read(&mut buf);
        let settings_frame: [u8; 9] = [0x00, 0x00, 0x00, 0x04, 0x00, 0x00, 0x00, 0x00, 0x00];
        sock.write_all(&settings_frame).unwrap();
        sock.flush().unwrap();
    });
    let probe =
        VmExecutionBridge::probe_http2_endpoint_via_adapter(&format!("http://{}", live_addr), 400)
            .expect("live HTTP/2 SETTINGS endpoint should probe cleanly");
    assert!(probe.http2_settings_frame_received);
    server.join().unwrap();

    // 5. RustFuzzRunner honest toolchain check
    let fuzz_cfg = RustFuzzTargetConfig {
        target_name: "fuzz_bcs_decoder".to_string(),
        max_len: 1024,
        timeout_secs: 5,
        sanitizers: vec![],
    };
    let fuzz_cmd = UnifiedFrameworkController::build_rust_fuzz_adapter_cmd("cargo", &fuzz_cfg);
    assert_eq!(fuzz_cmd[1], "fuzz");
    assert!(matches!(
        UnifiedFrameworkController::check_rust_fuzz_toolchain("/nonexistent/bin/cargo"),
        Err(FuzzAdapterStatus::ToolUnavailable(_))
    ));
}

#[tokio::test]
async fn cvlm_blocked_stub_and_missing_helpers_fail_honestly_without_false_witnesses() {
    use shadow_rust_controller::search_space_4d::{ArmedSeedDispatcher, ConcreteExecutionSeed4D};
    use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;
    use std::path::Path;

    // 1. CVLM regex stub block marker MUST yield Unsupported (127) and has_genuine_violation = false
    //    even when exit_code == 0 and stdout contains "VIOLATED" or "Counterexample".
    let (code_blk, unsup_blk, viol_blk) = VmExecutionBridge::classify_cvlm_output(
        0,
        "BLOCKED_BY_MISSING_CERTORA_PROVER VIOLATED Counterexample",
        "",
    );
    assert_eq!(code_blk, 127);
    assert!(unsup_blk);
    assert!(!viol_blk);

    let (code_nz, unsup_nz, viol_nz) =
        VmExecutionBridge::classify_cvlm_output(1, "VIOLATED", "error");
    assert_eq!(code_nz, 1);
    assert!(unsup_nz);
    assert!(!viol_nz);

    // 2. Live dispatch of CertoraCvlm without installed certora prover yields Unsupported & has_witness = false
    let seed = ConcreteExecutionSeed4D::new_canonical(
        "Cetus",
        "pool",
        "swap",
        "0x1eabed72",
        339_738_000,
        0,
        0,
    );
    let cvlm_res =
        ArmedSeedDispatcher::dispatch_arm_with_seed(ToolArm::CertoraCvlm, &seed, false).await;
    if cvlm_res.exit_code != 0 || cvlm_res.execution_status == ExecutionStatus::Unsupported {
        assert_eq!(cvlm_res.execution_status, ExecutionStatus::Unsupported);
        assert!(!cvlm_res.has_witness);
        assert!(cvlm_res.counterexample_trace.is_none());
    }

    // 3. run_ityfuzz_cli and run_rust_fuzz_cli fail honestly (exit 127, ToolUnavailable) when absent
    let ity_res = VmExecutionBridge::run_ityfuzz_cli(Path::new("."), Some("pool"), 5)
        .await
        .unwrap();
    if ity_res.exit_code == 127 {
        assert!(ity_res.stderr.contains("ToolUnavailable"));
    }

    let rf_res = VmExecutionBridge::run_rust_fuzz_cli("nonexistent_target", 512, 1, &[], None)
        .await
        .unwrap();
    if rf_res.exit_code == 127 {
        assert!(rf_res.stderr.contains("ToolUnavailable"));
    }
}
