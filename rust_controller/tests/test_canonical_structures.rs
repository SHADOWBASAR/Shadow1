use shadow_rust_controller::accumulation_engine::{AccumulationTracker, HiddenAttackPattern, TemporalZoomLevel};
use shadow_rust_controller::dual_graph::{AssertionStatus, DualGraphNode, DualGraphState};
use shadow_rust_controller::property_spec::{CompilerStatus, PropertySpec, TransitionScope};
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
    assert!(compiled.sui_prover_msl_spec.contains("spec module"));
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
    };
    assert!(valid_result.passes_ground_truth_gate());

    let invalid_identical_tool = NormalizedResult {
        evaluated_tool: "Z3_SMT".to_string(),
        secondary_tool: "Z3_SMT".to_string(), // Violates Axiom 4: cannot be same backend!
        ..valid_result.clone()
    };
    assert!(!invalid_identical_tool.passes_ground_truth_gate());
}

