use shadow_rust_controller::accumulation_engine::{AccumulationTracker, HiddenAttackPattern, TemporalZoomLevel};
use shadow_rust_controller::dual_graph::{AssertionStatus, DualGraphNode, DualGraphState};
use shadow_rust_controller::generated_invariants::{
    evaluate_multi_bug_combination, verify_a1_cetus_checked_shlw, verify_d1_hot_potato_receipt,
    CetusShlwState, FlashLoanState, HotPotatoReceiptState, LiquidationState, OraclePriceObservation,
};
use shadow_rust_controller::multi_protocol_aggregator::MultiProtocolAggregator;
use shadow_rust_controller::property_spec::{CompilerStatus, PropertySpec};
use shadow_rust_controller::result_schema::{
    apply_phi_anti_fp_filter, ExecutionStatus, NormalizedResult, PropertyStatus,
};
use shadow_rust_controller::scheduler::{AntiLoopCircuitBreaker, CircuitBreakerStatus, ToolArm, Ucb1Bandit};

#[test]
fn test_property_spec_seven_artifact_records() {
    let mut spec = PropertySpec::new(
        "synthetic-property",
        "Synthetic invariant",
        "UNTRUSTED_OBSERVATION_MARKER",
    );
    assert!(spec.target_versions.is_empty());
    assert!(spec.source_refs.is_empty());
    assert!(spec.state_bindings.is_empty());
    let empty_metadata: serde_json::Value =
        serde_json::from_str(&spec.compile_all().parallax_replay_payload).unwrap();
    assert_eq!(empty_metadata["declared_target_versions"], serde_json::json!([]));
    assert_eq!(empty_metadata["declared_source_refs"], serde_json::json!([]));
    assert_eq!(empty_metadata["source_provenance_verified"], false);
    spec.target_versions.push("synthetic-v1".to_string());
    spec.source_refs.push("synthetic/source.move".to_string());
    spec.preconditions.push("UNTRUSTED_PRECONDITION_MARKER".to_string());
    spec.backend_support.insert("Movy".to_string(), CompilerStatus::Supported);

    let mut compiled = spec.compile_all();
    assert_eq!(compiled.property_id, "synthetic-property");
    assert_eq!(compiled.compiler_status, CompilerStatus::Unexpressible);
    assert_eq!(compiled.artifact_statuses.len(), 7);
    for (name, code) in [
        ("concolic_oracle_code", &compiled.concolic_oracle_code),
        ("smt_theorem", &compiled.smt_theorem),
        ("sui_prover_msl_spec", &compiled.sui_prover_msl_spec),
        ("certora_cvlm_rule", &compiled.certora_cvlm_rule),
        ("move_regression_test", &compiled.move_regression_test),
    ] {
        assert_eq!(compiled.artifact_statuses[name], CompilerStatus::Unexpressible);
        assert!(code.is_empty());
    }

    for (name, payload, expected_label) in [
        ("movy_config", &compiled.movy_config, "movy_config"),
        (
            "parallax_replay_payload",
            &compiled.parallax_replay_payload,
            "offline_replay_metadata",
        ),
    ] {
        assert_eq!(compiled.artifact_statuses[name], CompilerStatus::PartiallySupported);
        let metadata: serde_json::Value = serde_json::from_str(payload).unwrap();
        let keys: std::collections::BTreeSet<_> =
            metadata.as_object().unwrap().keys().map(String::as_str).collect();
        assert_eq!(
            keys,
            [
                "schema", "artifact_kind", "mode", "property_id",
                "declared_target_versions", "declared_source_refs", "executable",
                "framework_format_verified", "source_provenance_verified",
                "predicate_semantics_established", "replay_data_present",
            ]
            .into_iter()
            .collect()
        );
        assert_eq!(metadata["artifact_kind"], expected_label);
        assert_eq!(metadata["mode"], "metadata_only");
        assert_eq!(metadata["executable"], false);
        assert_eq!(metadata["replay_data_present"], false);
        assert_eq!(metadata["framework_format_verified"], false);
        assert_eq!(metadata["predicate_semantics_established"], false);
        assert_eq!(metadata["source_provenance_verified"], false);
        assert_eq!(metadata["declared_target_versions"], serde_json::json!(["synthetic-v1"]));
        assert_eq!(metadata["declared_source_refs"], serde_json::json!(["synthetic/source.move"]));
    }

    for observation in [
        "post_val >= pre_val",
        "post_val < pre_val",
        "assert!(true, 0);",
        "UNTRUSTED_OBSERVATION_MARKER\n} /* arbitrary text */",
        "",
    ] {
        spec.observation = observation.to_string();
        let output = spec.compile_all();
        assert_eq!(output.compiler_status, CompilerStatus::Unexpressible);
        assert!(output.concolic_oracle_code.is_empty());
        assert!(output.smt_theorem.is_empty());
        assert!(output.sui_prover_msl_spec.is_empty());
        assert!(output.certora_cvlm_rule.is_empty());
        assert!(output.move_regression_test.is_empty());
        assert!(!serde_json::to_string(&output).unwrap().contains("UNTRUSTED_"));
    }

    let metadata: serde_json::Value = serde_json::from_str(&compiled.movy_config).unwrap();
    compiled.movy_config = serde_json::to_string_pretty(&metadata).unwrap();
    compiled.diagnostics.push("Reviewer note: metadata only.".to_string());
    let serialized = serde_json::to_string(&compiled).unwrap();
    let restored: shadow_rust_controller::property_spec::CompiledArtifacts =
        serde_json::from_str(&serialized).unwrap();
    assert_eq!(
        serde_json::to_value(&restored).unwrap(),
        serde_json::to_value(&compiled).unwrap()
    );
    assert_eq!(restored.compiler_status, CompilerStatus::Unexpressible);
    assert_eq!(restored.artifact_statuses, compiled.artifact_statuses);
    assert_eq!(restored.movy_config, compiled.movy_config);
    assert_eq!(restored.parallax_replay_payload, compiled.parallax_replay_payload);

    let legacy = serde_json::json!({
        "property_id": "legacy",
        "concolic_oracle_code": "post_val >= pre_val",
        "sui_prover_msl_spec": "requires(true); ensures(true);",
        "certora_cvlm_rule": "cvlm_assert!(true);",
        "move_regression_test": "assert!(true, 0);",
        "parallax_replay_payload": "legacy opaque data",
        "compiler_status": "Supported"
    });
    let original = legacy.to_string();
    let error = serde_json::from_str::<shadow_rust_controller::property_spec::CompiledArtifacts>(
        &original,
    )
    .unwrap_err();
    assert!(error.to_string().contains("legacy"));
    assert_eq!(serde_json::from_str::<serde_json::Value>(&original).unwrap(), legacy);

    let valid: serde_json::Value = serde_json::from_str(&serialized).unwrap();
    let mut forged = valid.clone();
    forged["compiler_status"] = serde_json::json!("Supported");
    assert!(serde_json::from_value::<shadow_rust_controller::property_spec::CompiledArtifacts>(forged)
        .unwrap_err()
        .to_string()
        .contains("overall status"));

    let mut forged = valid.clone();
    forged["concolic_oracle_code"] = serde_json::json!("assert!(true, 0);");
    forged["artifact_statuses"]["concolic_oracle_code"] = serde_json::json!("Supported");
    assert!(serde_json::from_value::<shadow_rust_controller::property_spec::CompiledArtifacts>(forged)
        .unwrap_err()
        .to_string()
        .contains("concolic_oracle_code"));

    let mut forged = valid.clone();
    let mut replay: serde_json::Value =
        serde_json::from_str(forged["parallax_replay_payload"].as_str().unwrap()).unwrap();
    replay["artifact_kind"] = serde_json::json!("movy_config");
    forged["parallax_replay_payload"] = serde_json::json!(replay.to_string());
    assert!(serde_json::from_value::<shadow_rust_controller::property_spec::CompiledArtifacts>(forged)
        .unwrap_err()
        .to_string()
        .contains("metadata"));

    let mut forged = valid.clone();
    let mut replay: serde_json::Value =
        serde_json::from_str(forged["parallax_replay_payload"].as_str().unwrap()).unwrap();
    replay["synthetic-sensitive-key"] = serde_json::json!("opaque input");
    forged["parallax_replay_payload"] = serde_json::json!(replay.to_string());
    let error = serde_json::from_value::<shadow_rust_controller::property_spec::CompiledArtifacts>(forged)
        .unwrap_err()
        .to_string();
    assert!(error.contains("metadata"));
    assert!(!error.contains("synthetic-sensitive-key"));

    let mut forged = valid;
    let replay = forged["parallax_replay_payload"]
        .as_str()
        .unwrap()
        .replace("\"executable\":false", "\"executable\":true,\"executable\":false");
    forged["parallax_replay_payload"] = serde_json::json!(replay);
    assert!(serde_json::from_value::<shadow_rust_controller::property_spec::CompiledArtifacts>(forged)
        .unwrap_err()
        .to_string()
        .contains("metadata"));
}

#[test]
fn test_dual_graph_assertion_status_and_upgrade_delta() {
    let mut graph = DualGraphState::new();
    let node = DualGraphNode {
        id: "pkg_0xnavi_v1".to_string(),
        label: "Package".to_string(),
        graph_plane: "PROTOCOL_GRAPH".to_string(),
        assertion_status: AssertionStatus::Extracted,
        source_ref: "sui::framework".to_string(),
        observed_at: 1000,
        package_digest: "sha256_hash_v1".to_string(),
        evidence_refs: vec![],
        properties: Default::default(),
    };
    graph.add_protocol_node(node);
    graph.add_protocol_edge("edge_1", "pkg_0xnavi_v1", "mod_pool", "DECLARES_MODULE");

    // Upgrade delta
    let stales = graph.apply_package_upgrade("pkg_0xnavi_v1", "pkg_0xnavi_v2");
    assert_eq!(stales, 1);
    assert_eq!(graph.protocol_edges[0].assertion_status, AssertionStatus::Stale);
}

#[test]
fn test_accumulation_tracker_net_extraction_and_micro_drain() {
    let mut tracker = AccumulationTracker::new(TemporalZoomLevel::ShortTermCheckpoints, "WINDOW_001");
    tracker.record_step(500_000, 20_000, 10_000, 150_000);
    assert_eq!(tracker.net_accumulated_extraction_mist(), 470_000);
    assert!(tracker.detected_patterns.contains(&HiddenAttackPattern::MicroDrain));
}

#[test]
fn test_normalized_result_ground_truth_gate() {
    let valid_result = NormalizedResult {
        job_id: "JOB-001".to_string(),
        property_id: "PROP-001".to_string(),
        execution_status: ExecutionStatus::Completed,
        property_status: PropertyStatus::ViolationCandidate,
        evaluated_tool: "Movy_Fuzzer".to_string(),
        target_protocol: "NAVI_Prime".to_string(),
        target_module: "cross_margin".to_string(),
        counterexample_witness: Some(serde_json::json!({"pre_debt": 200000, "post_debt": 50000})),
        dual_tool_confirmation: true,
        secondary_tool: "PARALLAX".to_string(),
        p_bounty_score: 0.94,
        target_version: "v1".to_string(),
        package_digest: "0xnavi_prime".to_string(),
        tool_version: "1.0.0".to_string(),
        assumptions: vec![],
        coverage_scope: "pool".to_string(),
        evidence_refs: vec!["REF-01".to_string()],
        reproduction_ref: None,
        limitations: vec![],
        primary_solver_family: "Movy_Fuzzer".to_string(),
        secondary_solver_family: "PARALLAX_Fork_Replay".to_string(),
        vacuous_requires_check: false,
        patched_gt_false_positives: 0,
        telemetry: None,
        reproduced_on_fork: true,
        capability_authorization_valid: true,
        formal_invariant_violated: true,
        ..Default::default()
    };
    assert!(valid_result.passes_ground_truth_gate());

    let invalid_identical_tool = NormalizedResult {
        evaluated_tool: "Z3_SMT".to_string(),
        secondary_tool: "Z3_SMT".to_string(), // Violates Axiom 4: cannot be same backend!
        primary_solver_family: "Z3_BV256".to_string(),
        secondary_solver_family: "Z3_BV256".to_string(),
        ..valid_result.clone()
    };
    assert!(!invalid_identical_tool.passes_ground_truth_gate());
}

#[test]
fn test_anti_fp_phi_filter_and_7_rules() {
    let base_valid = NormalizedResult {
        job_id: "JOB-VALID-01".to_string(),
        property_id: "PROP-VALID-01".to_string(),
        execution_status: ExecutionStatus::Completed,
        property_status: PropertyStatus::ViolationCandidate,
        evaluated_tool: "Sui_Move_Prover".to_string(),
        target_protocol: "Cetus_CLMM".to_string(),
        target_module: "0xcetus::clmm_math".to_string(),
        counterexample_witness: Some(serde_json::json!({"shift": 64, "wrapped": 1})),
        dual_tool_confirmation: true,
        secondary_tool: "Movy_Fuzzer".to_string(),
        p_bounty_score: 0.95,
        target_version: "v1".to_string(),
        package_digest: "sha256_cetus_v1".to_string(),
        tool_version: "1.0.0".to_string(),
        assumptions: vec![],
        coverage_scope: "checked_shlw".to_string(),
        evidence_refs: vec!["EVID-01".to_string()],
        reproduction_ref: Some("checkpoint_54000100".to_string()),
        limitations: vec![],
        primary_solver_family: "Z3_BV256".to_string(),
        secondary_solver_family: "Movy_Fuzzer".to_string(),
        vacuous_requires_check: false,
        patched_gt_false_positives: 0,
        telemetry: None,
        reproduced_on_fork: true,
        capability_authorization_valid: true,
        formal_invariant_violated: true,
        ..Default::default()
    };

    // 1. Single-Tool unconfirmed alarm -> MUST BE REJECTED
    let fp_single_tool = NormalizedResult {
        job_id: "FP-SINGLE".to_string(),
        dual_tool_confirmation: false,
        secondary_tool: "".to_string(),
        ..base_valid.clone()
    };
    assert!(!fp_single_tool.passes_ground_truth_gate());
    assert!(fp_single_tool
        .explain_gate_verdict(false)
        .unwrap_err()
        .contains("REJECTED_RULE4_SINGLE_TOOL_UNCONFIRMED"));

    // 2. Z3 + Z3 Echo behind two scripts -> MUST BE REJECTED
    let fp_z3_echo = NormalizedResult {
        job_id: "FP-Z3-ECHO".to_string(),
        evaluated_tool: "Sui_Move_Prover".to_string(),
        secondary_tool: "Z3_SMT_Solver".to_string(),
        ..base_valid.clone()
    };
    assert!(!fp_z3_echo.passes_ground_truth_gate());
    assert!(fp_z3_echo
        .explain_gate_verdict(false)
        .unwrap_err()
        .contains("REJECTED_RULE5_Z3_SOLVER_ECHO"));

    // 3. Missing counterexample witness -> MUST BE REJECTED
    let fp_no_witness = NormalizedResult {
        job_id: "FP-NO-WITNESS".to_string(),
        counterexample_witness: None,
        ..base_valid.clone()
    };
    assert!(!fp_no_witness.passes_ground_truth_gate());
    assert!(fp_no_witness
        .explain_gate_verdict(false)
        .unwrap_err()
        .contains("REJECTED_RULE3_MISSING_WITNESS"));

    // 4. Static-only tool pair -> MUST BE REJECTED
    let fp_static_only = NormalizedResult {
        job_id: "FP-STATIC".to_string(),
        evaluated_tool: "Skry_TreeSitter_CPG".to_string(),
        secondary_tool: "Revela_Decompiler".to_string(),
        ..base_valid.clone()
    };
    assert!(!fp_static_only.passes_ground_truth_gate());
    assert!(fp_static_only
        .explain_gate_verdict(false)
        .unwrap_err()
        .contains("REJECTED_STATIC_ONLY"));

    // 5. Missing provenance (package_digest) -> MUST BE REJECTED
    let fp_no_digest = NormalizedResult {
        job_id: "FP-NO-DIGEST".to_string(),
        package_digest: "".to_string(),
        ..base_valid.clone()
    };
    assert!(!fp_no_digest.passes_ground_truth_gate());
    assert!(fp_no_digest
        .explain_gate_verdict(false)
        .unwrap_err()
        .contains("REJECTED_RULE7_MISSING_PROVENANCE"));

    // 5b. Rule 3: Vacuous truth -> MUST BE REJECTED
    let fp_vacuous = NormalizedResult {
        job_id: "FP-VACUOUS".to_string(),
        vacuous_requires_check: true,
        ..base_valid.clone()
    };
    assert!(!fp_vacuous.passes_ground_truth_gate());
    assert!(fp_vacuous
        .explain_gate_verdict(false)
        .unwrap_err()
        .contains("REJECTED_RULE3_VACUOUS_PROOF"));

    // 5c. Rule 4: Same solver family -> MUST BE REJECTED
    let fp_same_family = NormalizedResult {
        job_id: "FP-SAME-FAMILY".to_string(),
        primary_solver_family: "Z3_BV256".to_string(),
        secondary_solver_family: "Z3_BV256".to_string(),
        ..base_valid.clone()
    };
    assert!(!fp_same_family.passes_ground_truth_gate());
    assert!(fp_same_family
        .explain_gate_verdict(false)
        .unwrap_err()
        .contains("REJECTED_RULE4_SAME_SOLVER_FAMILY"));

    // 5d. Rule 5: Patched GT false positives -> MUST BE REJECTED
    let fp_patched_gt = NormalizedResult {
        job_id: "FP-PATCHED-GT".to_string(),
        patched_gt_false_positives: 2,
        ..base_valid.clone()
    };
    assert!(!fp_patched_gt.passes_ground_truth_gate());
    assert!(fp_patched_gt
        .explain_gate_verdict(false)
        .unwrap_err()
        .contains("REJECTED_RULE5_PATCHED_GT_FP"));

    // 5e. Rule 6: Missing evidence refs -> MUST BE REJECTED
    let fp_no_evidence = NormalizedResult {
        job_id: "FP-NO-EVIDENCE".to_string(),
        evidence_refs: vec![],
        ..base_valid.clone()
    };
    assert!(!fp_no_evidence.passes_ground_truth_gate());
    assert!(fp_no_evidence
        .explain_gate_verdict(false)
        .unwrap_err()
        .contains("REJECTED_RULE6_MISSING_EVIDENCE"));

    // 5f. Telemetry: Movy harness blocked -> MUST BE REJECTED
    use shadow_rust_controller::result_schema::FrameworkLogicTelemetry;
    let fp_tel_blocked = NormalizedResult {
        job_id: "FP-TEL-BLOCKED".to_string(),
        telemetry: Some(FrameworkLogicTelemetry {
            paths_explored: 1,
            branches_inverted: 0,
            oracle_assertions_checked: 0,
            vacuous_requires_check: false,
            solver_family: "Movy_Fuzzer".to_string(),
            entry_abort_rate: Some(0.99),
            ..Default::default()
        }),
        ..base_valid.clone()
    };
    assert!(!fp_tel_blocked.passes_ground_truth_gate());
    assert!(fp_tel_blocked
        .explain_gate_verdict(false)
        .unwrap_err()
        .contains("REJECTED_TELEMETRY_MOVY_HARNESS_BLOCKED"));

    // 6. Circuit Breaker Loop-Stall -> MUST BE REJECTED by \Phi_{filter}
    let mut cb = AntiLoopCircuitBreaker::new(3, 1e-5);
    assert_eq!(cb.record_step(ToolArm::MovyFuzzer, 0.50, Some("ABORT".to_string())), CircuitBreakerStatus::Warning);
    assert_eq!(cb.record_step(ToolArm::MovyFuzzer, 0.50, Some("ABORT".to_string())), CircuitBreakerStatus::Warning);
    assert_eq!(cb.record_step(ToolArm::MovyFuzzer, 0.50, Some("ABORT".to_string())), CircuitBreakerStatus::Tripped);
    assert!(!cb.can_proceed());

    let stalled_candidate = NormalizedResult {
        job_id: "FP-STALLED-JOB".to_string(),
        ..base_valid.clone()
    };

    let report = apply_phi_anti_fp_filter(
        &[
            base_valid,
            fp_single_tool,
            fp_z3_echo,
            fp_no_witness,
            fp_static_only,
            fp_no_digest,
            stalled_candidate,
        ],
        &["FP-STALLED-JOB".to_string()],
    );
    assert_eq!(report.total_candidates_evaluated, 7);
    assert_eq!(report.passed_verified_findings.len(), 1);
    assert_eq!(report.rejected_false_positives.len(), 6);
    assert_eq!(report.passed_verified_findings[0].job_id, "JOB-VALID-01");
}

#[test]
fn test_multi_bug_domain_combinations_a1_d1_e1_f2_f1() {
    // 1. Clean / Patched state must produce 0 False Positives
    let clean_shlw = CetusShlwState {
        pool_id: "cetus_clmm".to_string(),
        input_val_high_u128: (1u128 << 64) + 99,
        input_val_low_u128: 0,
        shift_bits: 64,
        post_shift_high_u128: 0,
        post_shift_low_u128: 0,
        aborted: true, // Patched Cetus properly aborts on overflow!
    };
    let clean_receipt = HotPotatoReceiptState {
        borrow_pool_id: "0xnavi_sui_pool".to_string(),
        repay_pool_id: "0xnavi_sui_pool".to_string(),
        borrow_asset_type: "0x2::sui::SUI".to_string(),
        repay_asset_type: "0x2::sui::SUI".to_string(),
        receipt_consumed: true,
    };
    let clean_oracle = OraclePriceObservation {
        feed_id: "pyth_sui".to_string(),
        price_usd: 2.15,
        confidence_usd: 0.01,
        publish_time_ms: 1_000_000,
        clock_time_ms: 1_005_000,
    };
    let clean_liq = LiquidationState {
        position_id: "pos_1".to_string(),
        pre_debt_mist: 500_000_000,
        post_debt_mist: 0,
        repaid_amount_mist: 500_000_000,
        collateral_liquidated_mist: 250_000_000,
    };
    let clean_flash = FlashLoanState {
        pool_id: "0xcetus_pool".to_string(),
        pre_reserve_mist: 10_000_000_000,
        post_reserve_mist: 10_000_030_000,
        borrowed_amount_mist: 1_000_000_000,
        protocol_fee_mist: 30_000,
    };

    assert!(verify_a1_cetus_checked_shlw(&clean_shlw).is_ok());
    assert!(verify_d1_hot_potato_receipt(&clean_receipt).is_ok());
    let clean_combo = evaluate_multi_bug_combination(
        &clean_shlw,
        &clean_receipt,
        &clean_oracle,
        &clean_liq,
        &clean_flash,
    );
    assert!(clean_combo.all_invariants_satisfied);
    assert_eq!(clean_combo.active_combination_signature, "CLEAN");

    // 2. Vulnerable 5-Bug Combination (A1 + D1 + E1 + F2 + F1)
    let vuln_shlw = CetusShlwState {
        aborted: false, // Unpatched Cetus silently wraps!
        post_shift_high_u128: 1,
        ..clean_shlw
    };
    let vuln_receipt = HotPotatoReceiptState {
        repay_pool_id: "0xspoofed_pool".to_string(), // Unbound receipt pool substitution!
        ..clean_receipt
    };
    let vuln_oracle = OraclePriceObservation {
        clock_time_ms: 1_030_000, // 30s lag > 15s
        ..clean_oracle
    };
    let vuln_liq = LiquidationState {
        post_debt_mist: 15, // 15 MIST < 100,000 MIST dust threshold
        ..clean_liq
    };
    let vuln_flash = FlashLoanState {
        post_reserve_mist: 9_000_000_000, // Insolvent post-flash reserve
        ..clean_flash
    };

    let vuln_combo = evaluate_multi_bug_combination(
        &vuln_shlw,
        &vuln_receipt,
        &vuln_oracle,
        &vuln_liq,
        &vuln_flash,
    );
    assert!(!vuln_combo.all_invariants_satisfied);
    assert_eq!(vuln_combo.active_combination_signature, "A1xD1xE1xF2xF1");
    assert_eq!(vuln_combo.violated_defect_classes.len(), 5);
}

#[test]
fn test_trigger_engine_and_near_violation() {
    use shadow_rust_controller::trigger_engine::{TriggerEngine, TriggerType};
    let mut engine = TriggerEngine::default();
    
    // Deployment trigger
    let ev = engine.check_deployment("0xnew_defi_pkg", &["0xcetus_clmm".to_string()]);
    assert!(ev.is_some());
    assert_eq!(ev.unwrap().trigger_type, TriggerType::Deployment);

    // Near violation trigger (I_drift = 0.94 >= 0.90)
    let ev2 = engine.check_near_violation("0xnavi_prime", 0.94);
    assert!(ev2.is_some());
    assert_eq!(ev2.unwrap().trigger_type, TriggerType::InvariantNearViolation);

    // Stagnation trigger (#8) & SearchGap trigger (#9)
    let ev8 = engine.check_stagnation("0xnavi_prime", 3, 3);
    assert!(ev8.is_some());
    assert_eq!(ev8.unwrap().trigger_type, TriggerType::Stagnation);

    let ev9 = engine.check_search_gap("0xnavi_prime", &["pyth_expo_bounds".to_string()]);
    assert!(ev9.is_some());
    assert_eq!(ev9.unwrap().trigger_type, TriggerType::SearchGap);
}

#[test]
fn test_search_planner_3_tier_cascade_reduction() {
    use shadow_rust_controller::search_planner::SearchPlanner;
    let (t1, t2, t3, total) = SearchPlanner::compute_cascade_reduction();
    assert_eq!(t1, 96);
    assert_eq!(t2, 300);
    assert_eq!(t3, 400);
    assert_eq!(total, 796);
}

#[test]
fn test_scheduler_mmode_map_elites_and_markov() {
    use shadow_rust_controller::scheduler_mmode::{
        CampaignState, MapElitesArchive, MapElitesFitness, MarkovCampaignMachine, ParetoTrace,
    };

    let mut machine = MarkovCampaignMachine::new("CAMP-001");
    assert_eq!(machine.current_state, CampaignState::S0Idle);
    let s1 = machine.transition(CampaignState::S1Mapped).unwrap();
    assert_eq!(s1, CampaignState::S1Mapped);

    let mut archive = MapElitesArchive::default();
    let trace = ParetoTrace {
        trace_id: "TRACE-01".to_string(),
        ptb_commands: vec!["cetus::swap".to_string(), "navi::deposit".to_string()],
        fitness: MapElitesFitness {
            edge_coverage: 45,
            novel_states: 12,
            invariant_drift: 0.85,
            reproducibility_rate: 1.0,
            gas_cost_inverted: -45000.0,
        },
        scalar_score: 9.2,
    };
    assert!(archive.insert_candidate(trace));
    assert_eq!(archive.total_evaluations, 1);

    // UCB1 Bandit 15% Exploration Reserve check
    let mut bandit = Ucb1Bandit::default();
    for _ in 0..20 {
        let arm = bandit.select_arm();
        bandit.update_reward(arm, 0.9);
    }
    assert!(bandit.reserve_pulls >= 3);
}

#[test]
fn test_vm_bridge_smt2_generation() {
    use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;
    let smt2 = VmExecutionBridge::generate_smt2_content(
        "PROP_DOM_001",
        &["shift == 64".to_string()],
        "post_val >= pre_val",
    );
    assert!(smt2.contains("(set-logic QF_BV)"));
    assert!(smt2.contains("declare-fun post_val"));
    assert!(smt2.contains("(check-sat)"));
}

#[tokio::test]
async fn test_live_prover_smt_and_revela() {
    use shadow_rust_controller::prover_smt::{ProverSmtConfig, ProverSmtRunner};
    use std::path::Path;

    let runner = ProverSmtRunner::new(ProverSmtConfig::default());
    
    // 1. Test SMT2 direct solving
    let smt_formula = "(set-logic QF_BV)\n(declare-fun x () (_ BitVec 64))\n(assert (bvult x (_ bv10 64)))\n(check-sat)\n";
    let res = runner.verify_spec("0xnavi_prime::math", smt_formula).await.unwrap();
    assert!(!res.verification_passed); // sat means counterexample found!
    assert!(res.counterexample_trace.is_some());

    // 2. Test live package verification if packages/navi_prime_mock_specs exists
    let specs_pkg = Path::new("../packages/navi_prime_mock_specs");
    if specs_pkg.exists() {
        let pkg_res = runner.verify_package(specs_pkg).await.unwrap();
        // Counterexamples exist in vulnerable function checked_shlw
        assert!(!pkg_res.verification_passed);
        assert!(pkg_res.counterexample_trace.is_some());
    }
}

#[tokio::test]
async fn test_multi_strategy_audit_blocks_unexpressible_property() {
    let error =
        MultiProtocolAggregator::execute_multi_strategy_audit("synthetic", "synthetic", true)
            .await
            .expect_err("an unexpressible property must not reach execution");
    assert!(error.contains("Unexpressible"));
    assert!(error.contains("no simulated or framework execution occurred"));
}

#[test]
fn test_cvlm_ityfuzz_4layer_10d_pareto_6stores_and_upgrade_diff() {
    use shadow_rust_controller::accumulation_engine::TemporalAccumulationStoreCluster;
    use shadow_rust_controller::dual_graph::DualGraphState;
    use shadow_rust_controller::framework_adapters::{CertoraCvlmAdapterHook, ItyFuzzSuiAdapterHook};
    use shadow_rust_controller::scheduler_mmode::{MapElitesArchive, MapElitesFitness10D, ParetoTrace10D};
    use shadow_rust_controller::search_planner::SearchPlanner;

    // 1. Certora CVLM (cvl-move-proto) & ItyFuzz / Sui-Fuzzer adapter hooks
    let cvlm = CertoraCvlmAdapterHook::new(
        "PROP-ARITH-03-70b711f0",
        "0xcetus::clmm_math",
        "cvlm_assert!(post_val >= pre_val);",
    );
    assert!(cvlm.cli_invocation.contains("cvl-move-proto prove"));
    assert!(cvlm.parametric_rule_manifest.contains("#[cvlm::manifest::rule"));

    let ityfuzz = ItyFuzzSuiAdapterHook::new(
        "PROP-ARITH-03-70b711f0",
        vec!["Cetus_CLMM".to_string(), "NAVI_Prime".to_string(), "DeepBook_v3".to_string()],
        "Betrag",
        "A1xD1xE1xF2xF1",
    );
    assert!(ityfuzz.cli_invocation.contains("ityfuzz sui"));
    assert!(ityfuzz.flashloan_oracle_hook.contains("A1xD1xE1xF2xF1"));

    // 2. Cross-Package Upgrade Diffing (v_old vs v_new)
    let mut graph = DualGraphState::new();
    graph.add_protocol_edge("e1", "pkg_0xnavi_v1", "mod_market", "DECLARES");
    let diff = graph.diff_cross_package_upgrade(
        "pkg_0xnavi_v1",
        "pkg_0xnavi_v2",
        "sha256_v1",
        "sha256_v2",
        &["liquidate_without_version_guard".to_string()],
        &["liquidate_without_version_guard".to_string(), "new_public_pkg_helper".to_string()],
        &["0xshared_reserve_pool".to_string()],
        &["0xcetus_router".to_string()],
    );
    assert_eq!(diff.stale_edges_marked, 1);
    assert_eq!(diff.missing_version_guards.len(), 1);
    assert_eq!(diff.visibility_widened_functions.len(), 1);
    assert!(diff.regression_risk_score >= 0.70);

    // 3. 4-Layer SearchPlanner (1,188 findings + 20 templates + 16 calibration pairs + 485 combos)
    let plan = SearchPlanner::compute_4layer_search_plan();
    assert_eq!(plan.focused_3tier_total, 796);
    assert_eq!(plan.layer4_multi_defect_485, 485);
    assert_eq!(plan.group1_findings_indexed, 1188);
    assert_eq!(plan.group2_templates_compiled, 20);
    assert_eq!(plan.group3_calibration_pairs_anchored, 16);
    assert!(!plan.top_4d_missions.is_empty());

    // 4. 10D M-Mode Pareto Archive
    let mut archive = MapElitesArchive::default();
    let t1 = ParetoTrace10D {
        trace_id: "T10D-1".to_string(),
        mission_id: "MISSION-4D-MD-MEGA-01".to_string(),
        cross_protocol_chain: "Cetus_CLMM + NAVI_Prime + DeepBook_v3 + Pyth/Supra".to_string(),
        ptb_commands: vec!["cetus::flash_swap".to_string(), "navi::liquidate".to_string()],
        fitness_10d: MapElitesFitness10D {
            d1_edge_coverage: 42.0,
            d2_novel_states: 15.0,
            d3_invariant_drift: 0.96,
            d4_reproducibility_rate: 1.0,
            d5_gas_efficiency_inverted: -35000.0,
            d6_causal_graph_reach: 4.0,
            d7_cross_protocol_hops: 3.0,
            d8_oracle_lag_deviation: 22.0,
            d9_rounding_remainder_bias: 150000.0,
            d10_anti_fp_independence_score: 1.0,
        },
        hypervolume_score: 98.4,
    };
    assert!(archive.insert_10d_pareto_candidate(t1));
    assert_eq!(archive.pareto_front_10d.len(), 1);

    // 5. 6 Temporal Accumulation Stores
    let stores = TemporalAccumulationStoreCluster::new();
    assert_eq!(stores.active_store_count(), 6);
}

#[tokio::test]
async fn test_storage_router_neo4j_kuzu_cognee_and_failover() {
    use shadow_rust_controller::cloud_sync::{CloudSyncClient, CloudSyncConfig};
    use shadow_rust_controller::storage_router::{DataPlaneMode, StorageRouter, StorageRouterConfig};

    let mut cfg = StorageRouterConfig::default();
    cfg.active_mode = DataPlaneMode::Neo4jFailover;
    let mut router = StorageRouter::new(cfg);

    // 1. Verify KùzuDB real Cypher query against populated Dual-Graph
    if router.config.kuzu_db_path.exists() {
        let kuzu_res = router
            .query_kuzu_cypher("MATCH (n:DomainPatternNode) RETURN count(n)")
            .expect("KùzuDB query should succeed");
        let count = kuzu_res["rows"][0][0].as_i64().unwrap_or(0);
        assert_eq!(count, 68, "KùzuDB must contain 68 DomainPatternNodes");

        let combo_res = router
            .query_kuzu_cypher("MATCH (c:MultiDefectComboNode) RETURN count(c)")
            .expect("KùzuDB combo query should succeed");
        assert_eq!(combo_res["rows"][0][0].as_i64().unwrap_or(0), 485);
    }

    // 2. Verify Neo4j real Cypher query (:7474 HTTP transactional API)
    if let Ok(neo_res) = router
        .query_neo4j_cypher(
            "MATCH (n:DomainPatternNode) RETURN count(n) AS c",
            serde_json::json!({}),
        )
        .await
    {
        let c = neo_res["results"][0]["data"][0]["row"][0].as_i64().unwrap_or(0);
        assert_eq!(c, 68, "Neo4j must contain 68 DomainPatternNodes");
    }

    // 3. Test Cognee ECL Feedback (`apply_cognee_feedback`) with 3x CONTRADICTED amplification
    let cog1 = router
        .apply_cognee_feedback(
            "TEST-COG-01",
            "test_pause_arm_rust",
            "sui_prover",
            "CONTRADICTED",
            "Counterexample: emergency pause state active",
        )
        .await
        .expect("Cognee ECL feedback 1 should succeed");
    assert_eq!(cog1.failure_category, "ADMIN_PAUSE_CAP_FP");

    let _ = router
        .apply_cognee_feedback(
            "TEST-COG-02",
            "test_pause_arm_rust",
            "sui_prover",
            "CONTRADICTED",
            "Counterexample: emergency pause state active",
        )
        .await
        .unwrap();

    let cog3 = router
        .apply_cognee_feedback(
            "TEST-COG-03",
            "test_pause_arm_rust",
            "sui_prover",
            "CONTRADICTED",
            "Counterexample: emergency pause state active",
        )
        .await
        .unwrap();
    assert!(cog3.consecutive_contradictions >= 3);
    assert_eq!(cog3.ucb1_penalty_delta, -0.25); // -0.10 * 2.5x amplification

    // 4. Test Failover Writeback (`Neo4jFailover` / `KuzuEmbedded`)
    let sample_finding = NormalizedResult {
        job_id: "FIND-RUST-ROUTER-TEST-01".to_string(),
        property_id: "PROP-ECON-11".to_string(),
        execution_status: ExecutionStatus::Completed,
        property_status: PropertyStatus::ViolationCandidate,
        evaluated_tool: "Movy_Fuzzer".to_string(),
        target_protocol: "NAVI_Prime".to_string(),
        target_module: "lending".to_string(),
        counterexample_witness: Some(serde_json::json!({"profit": 1000})),
        dual_tool_confirmation: true,
        secondary_tool: "CVC5".to_string(),
        p_bounty_score: 0.968,
        target_version: "v2.0.0".to_string(),
        package_digest: "0xnavi_prime_v17".to_string(),
        tool_version: "1.0".to_string(),
        assumptions: vec![],
        coverage_scope: "execute_liquidation".to_string(),
        evidence_refs: vec!["REF-E1F2F1".to_string()],
        reproduction_ref: Some("checkpoint_98504120".to_string()),
        limitations: vec![],
        primary_solver_family: "MOVY_FUZZER".to_string(),
        secondary_solver_family: "CVC5_SMT".to_string(),
        vacuous_requires_check: false,
        patched_gt_false_positives: 0,
        telemetry: None,
        ..Default::default()
    };

    let cloud_sync = CloudSyncClient::new(CloudSyncConfig {
        dry_run: true,
        ..Default::default()
    });
    let write_res = router
        .write_verified_finding(&sample_finding, &cloud_sync, None)
        .await
        .expect("Failover write should succeed");
    assert!(
        write_res.contains("Neo4jFailover") || write_res.contains("KuzuEmbedded"),
        "Unexpected write status: {}",
        write_res
    );
}
