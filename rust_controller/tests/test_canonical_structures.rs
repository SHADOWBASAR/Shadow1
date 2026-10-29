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
fn test_property_spec_4_artifact_compiler() {
    let spec = PropertySpec::new(
        "PROP_CETUS_CHECKED_SHLW_001",
        "Bit-shift overflow in Q64.64 math must abort before wrapping",
        "post_val >= pre_val",
    );
    let compiled = spec.compile_all();
    assert_eq!(compiled.property_id, "PROP_CETUS_CHECKED_SHLW_001");
    assert_eq!(compiled.compiler_status, CompilerStatus::Supported);
    assert!(compiled.belobog_oracle_code.contains("shadow_oracles"));
    assert!(compiled.sui_prover_msl_spec.contains("#[ext(spec(prove"));
    assert!(compiled.certora_cvlm_rule.contains("cvlm_assert!"));
    assert!(compiled.move_regression_test.contains("#[test]"));
    assert!(compiled.parallax_replay_payload.contains("PROP_CETUS_CHECKED_SHLW_001"));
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
        evaluated_tool: "Belobog".to_string(),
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
    };
    assert!(valid_result.passes_ground_truth_gate());

    let invalid_identical_tool = NormalizedResult {
        evaluated_tool: "Z3_SMT".to_string(),
        secondary_tool: "Z3_SMT".to_string(), // Violates Axiom 4: cannot be same backend!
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
        secondary_tool: "Belobog_Concolic".to_string(),
        p_bounty_score: 0.95,
        target_version: "v1".to_string(),
        package_digest: "sha256_cetus_v1".to_string(),
        tool_version: "1.0.0".to_string(),
        assumptions: vec![],
        coverage_scope: "checked_shlw".to_string(),
        evidence_refs: vec!["EVID-01".to_string()],
        reproduction_ref: Some("checkpoint_54000100".to_string()),
        limitations: vec![],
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
async fn test_live_belobog_runner() {
    use shadow_rust_controller::belobog_runner::{BelobogRunner, BelobogRunnerConfig};

    let runner = BelobogRunner::new(BelobogRunnerConfig::default());
    let report = runner.run_concolic_campaign("MISSION-4D-001", "commit_abc123").await.unwrap();
    assert_eq!(report.status, "completed_on_vm1");
    assert!(!report.invariant_breaches.is_empty());
}

#[tokio::test]
async fn test_end_to_end_multi_strategy_audit_pipeline() {
    let report = MultiProtocolAggregator::execute_multi_strategy_audit(
        "MISSION-4D-001",
        "shadow-9cd16",
        true,
    )
    .await
    .unwrap();

    assert_eq!(report.search_space_reduction, (96, 300, 400, 796));
    assert_eq!(report.markov_final_state, "S8_Accepted_Bounty");
    assert_eq!(report.multi_bug_combination.active_combination_signature, "A1xD1xE1xF2xF1");
    assert_eq!(report.synthesis_report.novel_exploits_discovered.len(), 3);
    assert!(report.circuit_breaker_tripped_on_stagnant_job);
    assert_eq!(report.anti_fp_filter_report.total_candidates_evaluated, 8);
    assert_eq!(report.anti_fp_filter_report.passed_verified_findings.len(), 3);
    assert_eq!(report.anti_fp_filter_report.rejected_false_positives.len(), 5);
    assert_eq!(report.dual_graph_confirmed_nodes, 3);
    assert_eq!(report.dual_graph_contradicted_nodes, 5);
    assert_eq!(report.bigquery_sync_result.rows_inserted, 3);
    assert_eq!(
        report.bigquery_sync_result.destination_table,
        "shadow-9cd16.shadow_asi_arch.verified_invariants"
    );
}
