use shadow_rust_controller::accumulation_engine::{AccumulationTracker, HiddenAttackPattern, TemporalZoomLevel};
use shadow_rust_controller::dual_graph::{AssertionStatus, DualGraphNode, DualGraphState};
use shadow_rust_controller::property_spec::{CompilerStatus, PropertySpec};
use shadow_rust_controller::result_schema::{ExecutionStatus, NormalizedResult, PropertyStatus};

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

