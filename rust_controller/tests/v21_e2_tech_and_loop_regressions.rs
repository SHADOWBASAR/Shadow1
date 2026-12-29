//! Project SHADOW: Track B Safe-Rust Controller Regression Tests
//! Verifies E2_tech decoupling, 9 feedback links, and CodeRabbit PR #3 fixes.

use shadow_rust_controller::bandit_policy::{
    validate_and_cap_leontief_e1_prior_with_cp, LeontiefAtlasPrior,
};
use shadow_rust_controller::framework_adapters::FullForkPtbVerifier;
use shadow_rust_controller::invariant_synthesizer::INVARIANT_ARCHETYPES;
use shadow_rust_controller::result_schema::{
    compute_calibrated_two_witness_posterior, tool_calibrated_likelihoods, StrictGateVerdict,
};
use shadow_rust_controller::storage_router::{HdcDeduplicator, HdcSignature4096};
use shadow_rust_controller::validation_gate::{FullGateEvaluationInput, ValidationGate};

#[test]
fn test_e2_technical_witness_decoupling_passes_strict_gate_without_bounty() {
    // Technical witness with Gates A, B, D passing, but Gate C net extraction is $0.0 (non-monetary bug)
    let verdict = StrictGateVerdict::evaluate(
        None,   // Gate A quarantine = None (passes)
        0.9500, // Gate B posterior >= 0.9346 (passes)
        false,  // Gate D tripped = false (passes)
        0.0,    // net extraction USD = $0.0
        0.0,    // attacker equity = $0.0
    );

    assert!(verdict.gate_a_passed, "Gate A must pass");
    assert!(verdict.gate_b_passed, "Gate B must pass");
    assert!(
        !verdict.gate_d_circuit_breaker_tripped,
        "Gate D must not be tripped"
    );
    assert!(
        !verdict.gate_c_passed,
        "Gate C bounty should be false for $0.0 extraction"
    );

    // E2 technical witness must be verified and confirmed without economic bounty
    assert!(
        verdict.technical_verified,
        "technical_verified must be true"
    );
    assert!(
        !verdict.economic_bounty_eligible,
        "economic_bounty_eligible must be false"
    );
    assert!(
        verdict.overall_verified,
        "overall_verified must be true on technical E2"
    );
    assert_eq!(verdict.classification, "TECHNICAL_WITNESS_CONFIRMED");
    assert!(
        verdict.rejection_reason.is_none(),
        "rejection_reason must be None for verified E2"
    );
    assert!(
        verdict.is_technical_witness_sub_threshold(),
        "must be sub-threshold technical witness"
    );
    assert!(
        !verdict.is_false_positive_rejection(),
        "must NOT be classified as false positive"
    );
}

#[test]
fn test_targeted_defect_move_abort_confirmed_as_e2_technical_witness() {
    // Targeted defect MoveAbort classification
    assert!(
        FullForkPtbVerifier::is_targeted_defect_abort(
            "MoveAbort",
            Some("assert failed at line 42"),
            "A1",
            ""
        ),
        "MoveAbort with assertion failure must be recognized as targeted defect abort"
    );
    assert!(
        FullForkPtbVerifier::is_targeted_defect_abort(
            "ExecutionError",
            Some("access_denied in acl"),
            "ACL",
            ""
        ),
        "ExecutionError with access_denied must be recognized as targeted defect abort"
    );

    // Infra and gas errors must NOT be recognized as defect aborts
    assert!(
        !FullForkPtbVerifier::is_targeted_defect_abort("GasBudgetTooLow", None, "A1", ""),
        "GasBudgetTooLow must not be defect abort"
    );
    assert!(
        !FullForkPtbVerifier::is_targeted_defect_abort("ObjectNotFound", None, "A1", ""),
        "ObjectNotFound must not be defect abort"
    );

    // Fork replay classification: technical witness confirmed with 0.850 reward
    let (tech_ok, bounty_ok, status, reward) =
        FullForkPtbVerifier::classify_fork_replay_outcome(true, false, 2, 0.0);
    assert!(tech_ok, "technical_verified must be true");
    assert!(
        !bounty_ok,
        "economic_bounty_eligible must be false for $0.0"
    );
    assert_eq!(status, "TECHNICAL_WITNESS_CONFIRMED");
    assert!(
        (reward - 0.850).abs() < 1e-6,
        "reward must be 0.850, got {}",
        reward
    );
}

#[test]
fn test_hdc_deduplicator_rolling_hamming_distance_filtering() {
    let mut deduplicator = HdcDeduplicator::new(32);

    let sig_a = HdcSignature4096::from_bytes(b"cetus::pool::swap_exact_in");
    let sig_b = HdcSignature4096::from_bytes(b"cetus::pool::swap_exact_in");

    // First insertion should be accepted as unique
    let dup_first = deduplicator.is_duplicate_or_insert(sig_a, 256);
    assert!(!dup_first, "First insertion must not be duplicate");

    // Identical or near-identical signature must be detected as duplicate within Hamming distance 256
    let dup_second = deduplicator.is_duplicate_or_insert(sig_b, 256);
    assert!(
        dup_second,
        "Second insertion with same signature must be duplicate"
    );

    // Distinct target must NOT be duplicate
    let sig_c = HdcSignature4096::from_bytes(b"navi_prime::lending_market::liquidate_isolated");
    let dist = sig_a.hamming_distance(&sig_c);
    assert!(
        dist > 256,
        "Unrelated signatures should have distance > 256, got {}",
        dist
    );
    let dup_third = deduplicator.is_duplicate_or_insert(sig_c, 256);
    assert!(!dup_third, "Unrelated signature must not be duplicate");
}

#[test]
fn test_leontief_atlas_priors_anti_lookahead_and_three_times_fields() {
    let base_prior = LeontiefAtlasPrior {
        doc_package_key: "cetus-clmm".to_string(),
        move_package_digest: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
            .to_string(),
        module_fn: "pool::swap".to_string(),
        stage_effort_x: 0.288,
        adjoint_y: 1.113,
        bounded_e1_prior: 0.196,
        spectral_radius_hat: 0.102,
        kappa_cond: 1.227,
        truncated: false,
        imported_at_unix: 1733600000,
        describes_code_at_cp: 341_905_794,
        modeled_effect_lag_ticks: 12,
        ..Default::default()
    };

    // Valid checkpoint (active_cp >= describes_code_at_cp) must be accepted
    let valid_cap = validate_and_cap_leontief_e1_prior_with_cp(&base_prior, 0, Some(341_905_794));
    assert!(valid_cap.is_some(), "Valid checkpoint prior must pass");

    // Anti-lookahead: future checkpoint prior (describes_code_at_cp > active_cp) must be rejected
    let lookahead_prior = LeontiefAtlasPrior {
        describes_code_at_cp: 341_905_800,
        ..base_prior.clone()
    };
    let lookahead_res =
        validate_and_cap_leontief_e1_prior_with_cp(&lookahead_prior, 0, Some(341_905_794));
    assert!(
        lookahead_res.is_none(),
        "Future checkpoint prior must be rejected by anti-lookahead"
    );
}

#[test]
fn test_validation_gate_misbound_admin_cap_acl_defect_and_technical_patched_control() {
    let gate = ValidationGate::new();
    let valid_magic = [0xa1, 0x1c, 0xeb, 0x0b];
    let formula_sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855";
    let families = vec!["movy_fuzzer".to_string(), "z3_cvc5_smt".to_string()];

    let base_input = FullGateEvaluationInput {
        source_path: "move_targets/cetus/sources/pool.move",
        package_digest: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        property_id: "DOM080_ACL_CAP_AUTHORIZATION",
        target_module: "pool",
        target_function: "set_fee_rate",
        assumptions: &[],
        trace_text: "Misbound AdminCap allows arbitrary caller to reset fee rate",
        bytecode_bytes: Some(&valid_magic),
        disjoint_witness_families: &families,
        formula_sha256: formula_sha,
        bayes_posterior: 0.950,
        confirmed_non_vacuous: true,
        patched_control_executed: true,
        patched_control_clean: true,
        patched_control_profit_usd: 0.0,
        is_admin_cap_only: true,
        requires_pyth_oracle: false,
        pyth_price_info_bcs_len: None,
        uses_dummy_vaa: false,
        net_extraction_usd: 0.0,
        verifier_signoff: false,
        is_technical_defect_witness: true,
        is_misbound_admin_cap_acl_defect: false,
    };

    // 1. Without is_misbound_admin_cap_acl_defect: Rule 7 rejects admin-cap-only entry
    let res_rejected = gate.evaluate_full_8_rule_phi_filter(&base_input);
    assert!(!res_rejected.all_8_rules_passed);
    assert!(res_rejected
        .failed_rules
        .iter()
        .any(|r| r.contains("R7_GATE_D_ADMIN_CAP_ONLY")));

    // 2. With is_misbound_admin_cap_acl_defect: Rule 7 unblocks misbound ACL defects!
    let mut acl_defect_input = base_input.clone();
    acl_defect_input.is_misbound_admin_cap_acl_defect = true;
    let res_passed = gate.evaluate_full_8_rule_phi_filter(&acl_defect_input);
    assert!(
        res_passed.all_8_rules_passed,
        "Failed rules: {:?}",
        res_passed.failed_rules
    );
    assert_eq!(res_passed.disposition, "VERIFIED_E2");
}

#[test]
fn test_invariant_archetypes_contain_grounded_smt_move_spec_rules() {
    let ids: Vec<&str> = INVARIANT_ARCHETYPES.iter().map(|a| a.id).collect();
    assert!(ids.contains(&"DOM080_ACL_CAP_AUTHORIZATION"));
    assert!(ids.contains(&"DOM081_HOT_POTATO_CONSUMPTION_BARRIER"));
    assert!(ids.contains(&"DOM082_MOVE_ABORT_ASSERT_GUARD"));
    assert!(ids.contains(&"DOM083_IMMUTABLE_FREEZE_OBJECT_PRESERVATION"));
}

#[test]
fn test_tool_calibrated_likelihoods_and_calibrated_posterior() {
    let (tp_movy, fp_movy) = tool_calibrated_likelihoods("movy_fuzzer");
    assert!((tp_movy - 0.90).abs() < 1e-6);
    assert!((fp_movy - 0.08).abs() < 1e-6);

    let (tp_prover, fp_prover) = tool_calibrated_likelihoods("sui_prover");
    assert!((tp_prover - 0.95).abs() < 1e-6);
    assert!((fp_prover - 0.05).abs() < 1e-6);

    // Posterior with prior 0.18 and two corroborating tools
    let posterior = compute_calibrated_two_witness_posterior(0.18, "movy_fuzzer", "sui_prover");
    assert!(
        posterior >= 0.9346,
        "Calibrated posterior must be >= 0.9346, got {}",
        posterior
    );

    // Normalization with dashes, uppercase, and aliases
    let (tp_dash, fp_dash) = tool_calibrated_likelihoods("sui-prover");
    assert_eq!((tp_dash, fp_dash), (0.95, 0.05));
    let (tp_boogie, fp_boogie) = tool_calibrated_likelihoods("boogie");
    assert_eq!((tp_boogie, fp_boogie), (0.95, 0.05));
    let (tp_scan, fp_scan) = tool_calibrated_likelihoods("movescanner");
    assert_eq!((tp_scan, fp_scan), (0.85, 0.12));
}

#[test]
fn test_wave2c_hardening_move_abort_granularity_and_user_validation_rejection() {
    // Generic user validation errors must NOT be recognized as security defects
    assert!(
        !FullForkPtbVerifier::is_targeted_defect_abort(
            "MoveAbort",
            Some("insufficient_balance: balance 10 < 100"),
            "A1",
            ""
        ),
        "insufficient_balance must not be defect abort"
    );
    assert!(
        !FullForkPtbVerifier::is_targeted_defect_abort(
            "MoveAbort",
            Some("slippage exceeded limit"),
            "A1",
            ""
        ),
        "slippage must not be defect abort"
    );
    assert!(
        !FullForkPtbVerifier::is_targeted_defect_abort(
            "MoveAbort",
            Some("zero_amount provided"),
            "A1",
            ""
        ),
        "zero_amount must not be defect abort"
    );
    // Bare MoveAbort without any defect indicator must not be classified as defect abort
    assert!(
        !FullForkPtbVerifier::is_targeted_defect_abort("MoveAbort", Some("code: 101"), "A1", ""),
        "bare MoveAbort must not be defect abort"
    );

    // Genuine defect aborts must be recognized
    assert!(
        FullForkPtbVerifier::is_targeted_defect_abort(
            "MoveAbort",
            Some("arithmetic overflow at sub_internal"),
            "A1",
            ""
        ),
        "arithmetic overflow must be defect abort"
    );
    assert!(
        FullForkPtbVerifier::is_targeted_defect_abort(
            "MoveAbort",
            Some("vector_error: index out of bounds"),
            "A1",
            ""
        ),
        "vector_error must be defect abort"
    );
    assert!(
        FullForkPtbVerifier::is_targeted_defect_abort(
            "MoveAbort",
            Some("frozen object mutation attempted"),
            "A1",
            ""
        ),
        "frozen object mutation must be defect abort"
    );
    assert!(
        FullForkPtbVerifier::is_targeted_defect_abort(
            "MoveAbort",
            Some("hot_potato token not consumed"),
            "A1",
            ""
        ),
        "hot_potato must be defect abort"
    );
}

#[test]
fn test_wave2c_hardening_strict_gate_nan_rejection_fails_closed() {
    // NaN in posterior fails closed
    let v_nan_post = StrictGateVerdict::evaluate(None, f64::NAN, false, 500.0, 0.0);
    assert!(!v_nan_post.overall_verified);
    assert!(!v_nan_post.technical_verified);
    assert!(!v_nan_post.economic_bounty_eligible);
    assert_eq!(v_nan_post.classification, "REJECTED_FP");
    assert_eq!(
        v_nan_post.rejection_reason,
        Some("REJECTED_NON_FINITE_NUMERIC_INPUT".to_string())
    );

    // NaN in net_extraction_usd fails closed
    let v_nan_delta = StrictGateVerdict::evaluate(None, 0.95, false, f64::NAN, 0.0);
    assert!(!v_nan_delta.overall_verified);
    assert!(!v_nan_delta.technical_verified);
    assert!(!v_nan_delta.economic_bounty_eligible);
    assert_eq!(v_nan_delta.classification, "REJECTED_FP");
    assert_eq!(
        v_nan_delta.rejection_reason,
        Some("REJECTED_NON_FINITE_NUMERIC_INPUT".to_string())
    );

    // NaN in attacker_self_equity_usd fails closed
    let v_nan_equity = StrictGateVerdict::evaluate(None, 0.95, false, 500.0, f64::NAN);
    assert!(!v_nan_equity.overall_verified);
    assert!(!v_nan_equity.technical_verified);
    assert!(!v_nan_equity.economic_bounty_eligible);
    assert_eq!(v_nan_equity.classification, "REJECTED_FP");
    assert_eq!(
        v_nan_equity.rejection_reason,
        Some("REJECTED_NON_FINITE_NUMERIC_INPUT".to_string())
    );
}

#[test]
fn test_wave2c_hardening_validation_gate_patched_profit_and_acl_provenance() {
    let gate = ValidationGate::new();
    let valid_magic = [0xa1, 0x1c, 0xeb, 0x0b];
    let formula_sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855";
    let families = vec!["movy_fuzzer".to_string(), "z3_cvc5_smt".to_string()];

    let base = FullGateEvaluationInput {
        source_path: "move_targets/cetus/sources/pool.move",
        package_digest: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        property_id: "DOM001_INTEGER_OVERFLOW",
        target_module: "pool",
        target_function: "set_fee_rate",
        assumptions: &[],
        trace_text: "General integer arithmetic overflow trace in fee calculation",
        bytecode_bytes: Some(&valid_magic),
        disjoint_witness_families: &families,
        formula_sha256: formula_sha,
        bayes_posterior: 0.950,
        confirmed_non_vacuous: true,
        patched_control_executed: true,
        patched_control_clean: true,
        patched_control_profit_usd: 0.0,
        is_admin_cap_only: true,
        requires_pyth_oracle: false,
        pyth_price_info_bcs_len: None,
        uses_dummy_vaa: false,
        net_extraction_usd: 0.0,
        verifier_signoff: false,
        is_technical_defect_witness: true,
        is_misbound_admin_cap_acl_defect: true, // Attempt heuristic bypass without ACL provenance!
    };

    // 1. Unsubstantiated ACL bypass must fail Rule 7!
    let res_unsub = gate.evaluate_full_8_rule_phi_filter(&base);
    assert!(!res_unsub.all_8_rules_passed);
    assert!(res_unsub
        .failed_rules
        .iter()
        .any(|r| r.contains("R7_GATE_D_ADMIN_CAP_ONLY")));

    // 2. Patched control reproducing profit > 0 must fail Rule 6, even for technical defect witness!
    let mut base_profit = base.clone();
    base_profit.is_admin_cap_only = false;
    base_profit.patched_control_profit_usd = 42.50;
    let res_profit = gate.evaluate_full_8_rule_phi_filter(&base_profit);
    assert!(!res_profit.all_8_rules_passed);
    assert!(res_profit
        .failed_rules
        .iter()
        .any(|r| r.contains("R6_GATE_C_PATCHED_CONTROL_REPRODUCED_FP")));
}

#[tokio::test]
async fn test_cap_d_bigquery_disable_guard() {
    use shadow_rust_controller::cloud_sync::{CloudSyncClient, CloudSyncConfig};
    use shadow_rust_controller::storage_router::{StorageRouter, StorageRouterConfig};

    // 1. Explicit disable_bq: true in CloudSyncConfig
    let cfg = CloudSyncConfig {
        disable_bq: true,
        ..Default::default()
    };
    let client = CloudSyncClient::new(cfg);
    assert!(client.is_bq_disabled());

    // 2. Fetching 4D missions immediately returns Ok(empty) without BQ network calls
    let missions = client.fetch_prioritized_4d_missions(0.85, 10, None).await;
    assert!(missions.is_ok());
    assert!(missions.unwrap().is_empty());

    // 3. Streaming rows returns Ok with disabled_by_config status and 0 rows inserted
    let test_row = serde_json::json!({
        "status": "CONFIRMED_GROUND_TRUTH",
        "p_bounty_score": 0.95,
        "job_id": "test_disable_guard"
    });
    let bq_res = client.stream_to_bigquery(&[test_row.clone()], None).await;
    assert!(bq_res.is_ok());
    let res = bq_res.unwrap();
    assert_eq!(res.status, "disabled_by_config");
    assert_eq!(res.rows_inserted, 0);

    // 4. Failover stream also short-circuits to disabled_by_config
    let failover_res = client
        .stream_to_bigquery_with_failover(&[test_row], None)
        .await;
    assert!(failover_res.is_ok());
    assert_eq!(failover_res.unwrap().status, "disabled_by_config");

    // 5. StorageRouter replay_delta_log_to_bigquery returns Ok(0) when disable_bq is active
    let mut storage = StorageRouter::new(StorageRouterConfig::default());
    let replayed = storage.replay_delta_log_to_bigquery(&client, None).await;
    assert_eq!(replayed, Ok(0));

    // 6. Environment variable SHADOW_DISABLE_BQ_STREAM=1 enforces disable
    std::env::set_var("SHADOW_DISABLE_BQ_STREAM", "1");
    let default_client = CloudSyncClient::new(CloudSyncConfig::default());
    assert!(default_client.is_bq_disabled());
    std::env::remove_var("SHADOW_DISABLE_BQ_STREAM");
}

#[test]
fn test_cap_d_concolic_seed_commands_schema_and_no_double_graphql() {
    use shadow_rust_controller::framework_adapters::{
        FrameworkExecutionRequest, UnifiedFrameworkController,
    };
    use shadow_rust_controller::scheduler::ToolArm;
    use shadow_rust_controller::vm_execution_bridge::{
        MovyExecutionOptions, MovySubcommand, VmExecutionBridge,
    };
    use std::path::Path;

    // 1. Generated concolic seed from try_build_movy_fuzz_input_json_seed uses "Call" variant
    let temp_dir = std::env::temp_dir().join(format!("shadow_cap_d_test_{}", std::process::id()));
    let _ = std::fs::create_dir_all(&temp_dir);
    let bcs_path = temp_dir.join("test_seed.bcs");
    let _ = std::fs::write(&bcs_path, b"test_raw_pure_bytes_for_concolic_fuzzing");

    let companion = VmExecutionBridge::try_build_movy_fuzz_input_json_seed(
        &bcs_path,
        Some("0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"),
        Some("pool"),
        Some("swap"),
    )
    .expect("companion seed build failed");

    let companion_content = std::fs::read_to_string(&companion).expect("failed to read companion");
    let val: serde_json::Value = serde_json::from_str(&companion_content).expect("invalid json");
    let cmds = val
        .pointer("/sequence/commands")
        .and_then(|v| v.as_array())
        .expect("missing commands");
    assert!(!cmds.is_empty());
    assert!(
        cmds[0].get("Call").is_some(),
        "Concolic seed must use 'Call' variant for MoveSequenceCall enum"
    );
    assert!(
        cmds[0].get("MoveCall").is_none(),
        "Concolic seed must NOT use 'MoveCall' which causes serde exit 101"
    );

    // 2. In-place normalization: existing seeds with "MoveCall" are normalized to "Call"
    let legacy_seed_path = temp_dir.join("legacy_seed.json");
    let legacy_json = serde_json::json!({
        "sequence": {
            "inputs": [],
            "commands": [
                {
                    "MoveCall": {
                        "package": "0x1eab",
                        "module": "pool",
                        "function": "swap",
                        "type_arguments": [],
                        "arguments": []
                    }
                }
            ]
        }
    });
    std::fs::write(
        &legacy_seed_path,
        serde_json::to_string_pretty(&legacy_json).unwrap(),
    )
    .unwrap();
    let normalized =
        VmExecutionBridge::try_build_movy_fuzz_input_json_seed(&legacy_seed_path, None, None, None)
            .expect("normalization failed");
    let norm_content = std::fs::read_to_string(&normalized).unwrap();
    let norm_val: serde_json::Value = serde_json::from_str(&norm_content).unwrap();
    let norm_cmds = norm_val
        .pointer("/sequence/commands")
        .and_then(|v| v.as_array())
        .unwrap();
    assert!(
        norm_cmds[0].get("Call").is_some(),
        "Legacy seed must be normalized to 'Call'"
    );
    assert!(norm_cmds[0].get("MoveCall").is_none());

    // 3. is_valid_movy_fuzz_input_json validates MoveSequenceCall enum variants
    assert!(VmExecutionBridge::is_valid_movy_fuzz_input_json(
        norm_content.as_bytes()
    ));
    let invalid_junk = br#"{"sequence":{"inputs":[],"commands":[{"InvalidUnknownVariant":{}}]}}"#;
    assert!(!VmExecutionBridge::is_valid_movy_fuzz_input_json(
        invalid_junk
    ));

    // 4. Movy autonomous CLI args: never passes -g and --graphql-deployment simultaneously
    let req = FrameworkExecutionRequest {
        job_id: "test-job-cap-d".to_string(),
        target_protocol: "cetus".to_string(),
        target_package_id: "0x1eab".to_string(),
        target_module: "pool".to_string(),
        tool: ToolArm::MovyFuzzer,
        property_spec_id: "CAP_D".to_string(),
        oracle_harness_path: None,
        msl_spec_path: None,
        timeout_seconds: 10,
        ptb_max_commands: 10,
        simulated_oracle_lag_ms: 0,
        custom_cli_flags: vec![],
    };
    let args_remote = UnifiedFrameworkController::build_movy_autonomous_cli_args(
        &req,
        341905794,
        "https://fullnode.mainnet.sui.io:443",
        &[],
        &[],
    );
    assert!(!args_remote.contains(&"-g".to_string()));
    assert!(args_remote.contains(&"--graphql-deployment".to_string()));

    // 5. Pointing at local 9005: passes neither -g, --graphql, nor --graphql-deployment
    let args_local_9005 = UnifiedFrameworkController::build_movy_autonomous_cli_args(
        &req,
        341905794,
        "http://127.0.0.1:9005",
        &[],
        &[],
    );
    assert!(!args_local_9005.contains(&"-g".to_string()));
    assert!(!args_local_9005.contains(&"--graphql".to_string()));
    assert!(!args_local_9005.contains(&"--graphql-deployment".to_string()));

    // 6. VmExecutionBridge::build_movy_cmd_args: on remote RPC with both flags enabled, passes only --graphql-deployment
    let opts = MovyExecutionOptions {
        rpc_endpoint: Some("https://fullnode.mainnet.sui.io:443".to_string()),
        graphql: true,
        graphql_deployment: true,
        ..Default::default()
    };
    let bridge_args = VmExecutionBridge::build_movy_cmd_args(
        MovySubcommand::SuiFuzz,
        Path::new("/tmp/test_pkg"),
        &opts,
    )
    .unwrap();
    assert!(bridge_args.contains(&"--graphql-deployment".to_string()));
    assert!(!bridge_args.contains(&"--graphql".to_string()));

    // 7. VmExecutionBridge::build_movy_cmd_args: pointing at local forks (:9002 and :9005) passes neither
    for local_fork in &["http://127.0.0.1:9002", "http://127.0.0.1:9005"] {
        let opts_local = MovyExecutionOptions {
            rpc_endpoint: Some(local_fork.to_string()),
            graphql: true,
            graphql_deployment: true,
            ..Default::default()
        };
        let bridge_local_args = VmExecutionBridge::build_movy_cmd_args(
            MovySubcommand::SuiFuzz,
            Path::new("/tmp/test_pkg"),
            &opts_local,
        )
        .unwrap();
        assert!(!bridge_local_args.contains(&"--graphql".to_string()));
        assert!(!bridge_local_args.contains(&"--graphql-deployment".to_string()));
    }

    let _ = std::fs::remove_dir_all(&temp_dir);
}

#[test]
fn test_cap_e1_default_grpc_port_9002_and_disjoint_e2_dispatch_port_9006() {
    // 1. ParallaxForkConfig defaults to 9002
    let fork_cfg = shadow_rust_controller::parallax_fork::ParallaxForkConfig::default();
    assert_eq!(fork_cfg.grpc_endpoint, "http://127.0.0.1:9002");

    // 2. MovySnapshotStoreConfig defaults to 9002
    let movy_cfg = shadow_rust_controller::framework_adapters::MovySnapshotStoreConfig::default();
    assert_eq!(movy_cfg.sui_grpc_client_endpoint, "http://127.0.0.1:9002");

    // 3. VmExecutionBridge CANONICAL_GRPC_DEFAULT is 9002
    assert_eq!(
        shadow_rust_controller::vm_execution_bridge::CANONICAL_GRPC_DEFAULT,
        "http://127.0.0.1:9002"
    );

    // 4. DisjointE2DispatchPlan defaults patched control to 9006
    let engine = shadow_rust_controller::trigger_engine::TriggerEngine::default();
    let plan = engine.build_e1_to_e2_disjoint_dispatch_plan(
        shadow_rust_controller::scheduler::ToolArm::MovyFuzzer,
        "cetus",
        "pool",
        "swap",
        "0x1eab",
        true,
        true,
        true,
        vec![],
    );
    assert_eq!(plan.patched_control_rpc, "http://127.0.0.1:9006");
}

#[test]
fn test_cap_e1_e2_technical_witness_zero_dollar_is_verified_e2_and_overall_verified() {
    use shadow_rust_controller::result_schema::{
        classify_gate_disposition, CandidateGateDisposition, FrameworkValidationResult,
    };

    let verdict = StrictGateVerdict::evaluate(
        None,   // Gate A quarantine = None
        0.9500, // Gate B posterior >= 0.9346
        false,  // Gate D tripped = false
        0.0,    // net extraction = $0.0 (non-monetary technical bug)
        0.0,
    );
    assert!(verdict.technical_verified);
    assert!(verdict.overall_verified);
    assert!(!verdict.economic_bounty_eligible);

    let fw_res = FrameworkValidationResult {
        tier: "E2",
        real_validation_score: 0.95,
        reward: 0.85,
        independent_witnesses: 2,
        parallel_verifier_dispatch: vec!["Movy", "Sui-Prover"],
    };

    let disposition = classify_gate_disposition(&verdict, Some(&fw_res), false);
    assert_eq!(disposition, CandidateGateDisposition::VerifiedE2);
}
