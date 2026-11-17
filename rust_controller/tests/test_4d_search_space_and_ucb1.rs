use shadow_rust_controller::result_schema::{
    ExecutionStatus, NormalizedResult, PropertyStatus,
};
use shadow_rust_controller::scheduler::{ToolArm, Ucb1Bandit};
use shadow_rust_controller::search_planner::SearchPlanner;
use shadow_rust_controller::search_space_4d::{
    ArmedSeedDispatcher, ConcreteExecutionSeed4D, DefectTriple3D, FunctionDefectPoint,
    CANONICAL_30_DEFECT_PREDICATES, TOTAL_DEFECT_PREDICATES, TOTAL_EVAL_FUNCTIONS,
    TOTAL_FUNCTION_DEFECT_EVAL_SPACE, TOTAL_PARETO_DEFECT_TRIPLES,
    TOTAL_UNCONSTRAINED_DEFECT_TRIPLES,
};

#[test]
fn test_3d_defect_triples_combinatorics() {
    // 1. Unconstrained 3-defect combinations from 30 predicates: \binom{30}{3} = 4,060
    let n = 30usize;
    let k = 3usize;
    let unconstrained = (n * (n - 1) * (n - 2)) / (k * (k - 1) * 1);
    assert_eq!(unconstrained, 4060);
    assert_eq!(TOTAL_UNCONSTRAINED_DEFECT_TRIPLES, 4060);

    // 2. Pareto-filtered 3D Defect Triples: 796
    assert_eq!(TOTAL_PARETO_DEFECT_TRIPLES, 796);
    let (t1, t2, t3, total) = SearchPlanner::compute_cascade_reduction();
    assert_eq!(t1, 96);
    assert_eq!(t2, 300);
    assert_eq!(t3, 400);
    assert_eq!(total, 796);

    // 3. DefectTriple3D bounds checks
    assert!(DefectTriple3D::is_valid_unconstrained_index(4059));
    assert!(!DefectTriple3D::is_valid_unconstrained_index(4060));
    assert!(DefectTriple3D::is_valid_pareto_index(795));
    assert!(!DefectTriple3D::is_valid_pareto_index(796));

    let triple = DefectTriple3D::new(
        42,
        "MATH_01_OVERFLOW_SHLW",
        "LIQ_01_COLLATERAL_TRUNCATION",
        "FLASH_01_HOT_POTATO_EVASION",
        "Amount",
    );
    assert_eq!(triple.triple_id, 42);
    assert!(triple.causal_chain_valid);
}

#[test]
fn test_function_defect_eval_space_373740() {
    // 1. Function-Defect space: 12,458 Move functions x 30 defect predicates = 373,740 points
    assert_eq!(TOTAL_EVAL_FUNCTIONS, 12458);
    assert_eq!(TOTAL_DEFECT_PREDICATES, 30);
    assert_eq!(CANONICAL_30_DEFECT_PREDICATES.len(), 30);
    assert_eq!(TOTAL_EVAL_FUNCTIONS * TOTAL_DEFECT_PREDICATES, 373740);
    assert_eq!(TOTAL_FUNCTION_DEFECT_EVAL_SPACE, 373740);

    // 2. Bijective linearization test
    let test_indices = [0, 1, 29, 30, 1337, 42000, 373739];
    for &eval_id in &test_indices {
        let (f_idx, p_idx) = FunctionDefectPoint::decompose_eval_id(eval_id);
        assert!(f_idx < TOTAL_EVAL_FUNCTIONS);
        assert!(p_idx < TOTAL_DEFECT_PREDICATES);
        let reconstructed = FunctionDefectPoint::compute_eval_id(f_idx, p_idx);
        assert_eq!(reconstructed, eval_id);
    }

    // 3. Point generation test
    let point = FunctionDefectPoint::generate_canonical_point(1337);
    assert_eq!(point.eval_id, 1337);
    assert_eq!(point.function_idx, 1337 / 30);
    assert_eq!(point.predicate_idx, 1337 % 30);
    assert_eq!(
        point.defect_predicate,
        CANONICAL_30_DEFECT_PREDICATES[1337 % 30]
    );
}

#[test]
fn test_concrete_execution_seed_4d_and_movy_cli() {
    let seed = ConcreteExecutionSeed4D::new_canonical(
        "NAVI_Prime",
        "market",
        "handle_liquidation_v2",
        "0x1eabed72c53feb38_vuln_v1",
        341905794,
        42,
        1337,
    );

    // 1. Physical execution validation
    assert!(seed.validate_execution_prerequisites().is_ok());

    // 2. Movy fuzz-one CLI construction
    let fuzz_cmd = seed.build_movy_fuzz_cmd(0);
    assert_eq!(fuzz_cmd[0], "movy");
    assert_eq!(fuzz_cmd[1], "sui");
    assert_eq!(fuzz_cmd[2], "fuzz-one");
    assert!(fuzz_cmd.contains(&"--trace".to_string()));
    assert!(fuzz_cmd.contains(&"341905794".to_string()));
    assert!(fuzz_cmd.contains(&"0x1eabed72c53feb38_vuln_v1".to_string()));
    assert!(fuzz_cmd.contains(&"market::handle_liquidation_v2".to_string()));

    // 3. Movy replay-seed CLI construction
    let replay_cmd = seed.build_movy_replay_cmd();
    assert_eq!(replay_cmd[0], "movy");
    assert_eq!(replay_cmd[1], "sui");
    assert_eq!(replay_cmd[2], "replay-seed");
    assert!(replay_cmd.contains(&"--concolic-inversion".to_string()));

    // 4. Pyth Hermes 4-step PTB prefix
    assert_eq!(seed.ptb_commands.len(), 5);
    assert_eq!(seed.ptb_commands[0], "wormhole::parse_and_verify");
    assert_eq!(seed.ptb_commands[1], "pyth::create_price_infos_hot_potato");
    assert_eq!(seed.ptb_commands[2], "pyth::update_single_price_feed");
    assert_eq!(seed.ptb_commands[3], "pyth::destroy");
}

#[tokio::test]
async fn test_armed_seed_dispatcher_all_8_canonical_arms() {
    let seed = ConcreteExecutionSeed4D::new_canonical(
        "NAVI_Prime",
        "market",
        "execute_ptb_call",
        "0x1eabed72c53feb38_vuln_v1",
        341905794,
        42,
        1337,
    );

    let canonical_arms = ToolArm::all_arms();
    assert_eq!(canonical_arms.len(), 9);

    for &arm in canonical_arms {
        let result = ArmedSeedDispatcher::dispatch_arm_with_seed(arm, &seed, true).await;
        assert_eq!(result.arm, arm);
        assert_eq!(result.execution_status, ExecutionStatus::Completed);
        assert!(!result.raw_output_sha256.is_empty());
        assert!(!result.executed_cmd.is_empty());
        assert!(result.coverage_estimate > 0.0);
        assert!(result.telemetry.paths_explored > 0);
    }
}

#[test]
fn test_ucb1_bandit_penalty_clamp_and_temporal_decay() {
    let mut bandit = Ucb1Bandit::default();

    // 1. Ensure initial pulls cover all 9 canonical arms
    for _ in 0..9 {
        let arm = bandit.select_arm();
        bandit.update_reward(arm, 0.80);
    }
    assert_eq!(bandit.total_steps, 9);

    // 2. Test clamping of Cognee FP penalty to [-0.40, -0.15]
    // Under-magnitude input: 0.05 -> clamped to 0.15 -> offset = -0.15
    bandit.penalize_arm(ToolArm::MovyFuzzer, 0.05);
    assert_eq!(bandit.cognee_penalty_offset[&ToolArm::MovyFuzzer], -0.15);

    // Over-magnitude input: 0.85 -> clamped to 0.40 -> offset = -0.40
    bandit.penalize_arm(ToolArm::SuiMoveProver, 0.85);
    assert_eq!(bandit.cognee_penalty_offset[&ToolArm::SuiMoveProver], -0.40);

    // Standard 3-contradiction penalty
    bandit.apply_cognee_fp_penalty(ToolArm::CertoraCvlm, 3);
    assert_eq!(bandit.cognee_penalty_offset[&ToolArm::CertoraCvlm], -0.40);

    // 3. Test temporal decay (gamma = 0.95) on penalty offsets during reward updates
    let initial_penalty = bandit.cognee_penalty_offset[&ToolArm::SuiMoveProver];
    bandit.update_reward(ToolArm::MovyFuzzer, 0.90);
    let decayed_penalty = bandit.cognee_penalty_offset[&ToolArm::SuiMoveProver];
    assert!((decayed_penalty - (initial_penalty * 0.95)).abs() < 1e-6);
    assert!(decayed_penalty.abs() < initial_penalty.abs());

    // 4. Test target switch clears penalties without losing pull counts
    bandit.reset_feedback_for_new_target();
    assert!(bandit.cognee_penalty_offset.is_empty());
    assert_eq!(bandit.total_steps, 10);
}

#[test]
fn test_anti_markdown20_guard_rule9() {
    // 1. Synthetic Markdown-20 catalog row with Tool: None and Module: N/A
    let static_catalog_row = NormalizedResult {
        job_id: "JOB-TRUE-041".to_string(),
        property_id: "None".to_string(),
        execution_status: ExecutionStatus::Completed,
        property_status: PropertyStatus::ViolationCandidate,
        evaluated_tool: "None".to_string(),
        target_protocol: "System".to_string(),
        target_module: "N/A".to_string(),
        counterexample_witness: None,
        dual_tool_confirmation: false,
        secondary_tool: "".to_string(),
        p_bounty_score: 0.95,
        target_version: "v1".to_string(),
        package_digest: "sha256_placeholder".to_string(),
        evidence_refs: vec!["EVID-001".to_string()],
        ..Default::default()
    };

    assert!(static_catalog_row.is_markdown20_static_catalog_row());
    assert!(!static_catalog_row.passes_ground_truth_gate());

    let verdict = static_catalog_row.explain_gate_verdict(false);
    assert!(verdict.is_err());
    let err_msg = verdict.unwrap_err();
    assert!(err_msg.contains("REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG"));

    // 2. Belobog row rejection
    let mut belobog_row = static_catalog_row.clone();
    belobog_row.evaluated_tool = "Belobog".to_string();
    belobog_row.target_module = "navi::market".to_string();
    belobog_row.property_id = "PROP-ECON-01".to_string();
    assert!(belobog_row.is_markdown20_static_catalog_row());
    let belobog_verdict = belobog_row.explain_gate_verdict(false);
    assert!(belobog_verdict.is_err());
    assert!(belobog_verdict
        .unwrap_err()
        .contains("REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG"));

    // 3. Genuine dual-tool finding passes Rule 9
    let valid_finding = NormalizedResult {
        job_id: "JOB-TRUE-001-CANONICAL".to_string(),
        property_id: "PROP_CANONICAL_001".to_string(),
        execution_status: ExecutionStatus::Completed,
        property_status: PropertyStatus::ViolationCandidate,
        evaluated_tool: "Movy_Fuzzer".to_string(),
        target_protocol: "NAVI_Prime".to_string(),
        target_module: "market".to_string(),
        counterexample_witness: Some(serde_json::json!({"state_divergence": true})),
        dual_tool_confirmation: true,
        secondary_tool: "PARALLAX_Fork_Replay".to_string(),
        primary_solver_family: "Movy_Fuzzer".to_string(),
        secondary_solver_family: "PARALLAX_Fork_Replay".to_string(),
        p_bounty_score: 0.95,
        target_version: "v2".to_string(),
        package_digest: "sha256_canonical_digest".to_string(),
        evidence_refs: vec!["EVID-REAL-001".to_string()],
        reproduced_on_fork: true,
        capability_authorization_valid: true,
        formal_invariant_violated: true,
        delta_accum_usd: 1500.0,
        gas_cost_usd: 0.15,
        ..Default::default()
    };

    assert!(!valid_finding.is_markdown20_static_catalog_row());
    assert!(valid_finding.explain_gate_verdict(false).is_ok());
    assert!(valid_finding.passes_ground_truth_gate());
}
