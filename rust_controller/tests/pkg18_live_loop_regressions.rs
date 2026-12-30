//! PKG-18A Live-Loop Regression Suite (`F-41..F-45`, `F-52a/b`, `F-53`, `F-54`).
//! Offline-safe, zero DB mutations, deterministic verification of all PKG-18A Rust fixes.

use std::collections::HashMap;
use std::path::Path;

use shadow_rust_controller::bandit_policy::{
    evaluate_bandit_outcome, AdapterHealthRegistry, BanditOutcomeClass, BanditOutcomeInput,
};
use shadow_rust_controller::framework_adapters::{
    FullForkPtbVerificationRecord, FullForkPtbVerifier, MovySnapshotStoreConfig,
};
use shadow_rust_controller::mission_filter::select_next_adaptive_mission_idx_with_neo4j;
use shadow_rust_controller::multi_protocol_aggregator::{MovyCrashRecord, MultiProtocolAggregator};
use shadow_rust_controller::parallax_fork::{
    ParallaxForkRunner, ParallaxReplayReport, PARALLAX_VM2_GRPC_ENDPOINT,
};
use shadow_rust_controller::result_schema::{compute_two_witness_posterior, StrictGateVerdict};
use shadow_rust_controller::scheduler::{StrategyFamilyBandit, ToolArm, Ucb1Bandit};
use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;
use shadow_rust_controller::storage_router::{
    PersistedFeedbackState, StorageRouter, StorageRouterConfig,
};
use shadow_rust_controller::vm_execution_bridge::{
    VmExecutionBridge, CANONICAL_GRPC_DEFAULT, CANONICAL_GRPC_PORT_9002, CANONICAL_GRPC_PORT_9005,
};

fn unique_tmp_dir(label: &str) -> std::path::PathBuf {
    let ts = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let dir = std::env::temp_dir().join(format!(
        "shadow_pkg18_{}_{}_{}",
        label,
        std::process::id(),
        ts
    ));
    std::fs::create_dir_all(&dir).expect("create temp dir");
    dir
}

#[test]
fn test_pkg18_f52a_level1_bandit_breaks_monoculture_after_cooldown_and_legacy_decay() {
    let mut sfb = StrategyFamilyBandit::new();
    // 1 TP + 4 FP => precision 0.20 < 0.60 => paused during bounded cooldown
    sfb.record_outcome("oracle_lag_liquidation_dust_flash", 0.75, true, true, false);
    for _ in 0..4 {
        sfb.record_outcome("oracle_lag_liquidation_dust_flash", 0.0, true, false, true);
    }
    assert!(
        sfb.is_strategy_deactivated("oracle_lag_liquidation_dust_flash"),
        "Family should pause immediately after 1 TP / 4 FP drop below 0.60"
    );

    // Advance cooldown window via other families -> cooled family must automatically reactivate
    for _ in 0..StrategyFamilyBandit::STRATEGY_DEACTIVATION_COOLDOWN_STEPS {
        sfb.record_outcome("single_property_direct", 0.20, true, false, false);
    }
    assert!(
        !sfb.is_strategy_deactivated("oracle_lag_liquidation_dust_flash"),
        "F-52a: Family must reactivate after STRATEGY_DEACTIVATION_COOLDOWN_STEPS (never lifetime lockout)"
    );

    // Legacy live-VM monoculture snapshot: 5/6 families decayed to 1e-104 with old FP rejections and no cooldown field
    let legacy_json = serde_json::json!({
        "total_steps": 4000,
        "discount_gamma": 0.95,
        "exploration_c": 1.41421356,
        "families": {
            "single_property_direct": {
                "raw_pulls": 3950,
                "discounted_pulls": 19.9,
                "discounted_reward": 2.0,
                "confirmed_hits": 10,
                "fp_rejections": 2
            },
            "oracle_lag_liquidation_dust_flash": {
                "raw_pulls": 10,
                "discounted_pulls": 1e-104,
                "discounted_reward": 0.0,
                "confirmed_hits": 0,
                "fp_rejections": 10
            },
            "package_upgrade_legacy_object_diff": {
                "raw_pulls": 10,
                "discounted_pulls": 1e-104,
                "discounted_reward": 0.0,
                "confirmed_hits": 0,
                "fp_rejections": 10
            },
            "micro_drain_rounding_accumulation": {
                "raw_pulls": 10,
                "discounted_pulls": 1e-104,
                "discounted_reward": 0.0,
                "confirmed_hits": 0,
                "fp_rejections": 10
            },
            "hot_potato_cross_pool_substitution": {
                "raw_pulls": 10,
                "discounted_pulls": 1e-104,
                "discounted_reward": 0.0,
                "confirmed_hits": 0,
                "fp_rejections": 10
            },
            "wrapper_decimal_collateral_desync": {
                "raw_pulls": 10,
                "discounted_pulls": 1e-104,
                "discounted_reward": 0.0,
                "confirmed_hits": 0,
                "fp_rejections": 10
            }
        }
    });
    let restored =
        StrategyFamilyBandit::from_json(&legacy_json).expect("parse legacy StrategyFamilyBandit");
    assert!(
        !restored.is_strategy_deactivated("oracle_lag_liquidation_dust_flash"),
        "F-52a: Legacy 1e-104 decayed family must reactivate immediately"
    );
    let (picked, score, _) = restored.select_strategy();
    assert_ne!(
        picked, "single_property_direct",
        "F-52a: Decayed families must be pulled again instead of monoculture single_property_direct"
    );
    assert!(score.is_finite());
}

#[test]
fn test_pkg18_f52b_level2_ucb1_restart_cooldown_clamp_unlocks_arms() {
    let state_json = serde_json::json!({
        "schema_version": 3,
        "total_steps": 120,
        "reserve_pulls": 18,
        "arms": {
            "Movy_Fuzzer": { "pulls": 30, "total_reward": 6.0, "empirical_mean": 0.2 },
            "Movy_Concolic": { "pulls": 30, "total_reward": 6.0, "empirical_mean": 0.2 },
            "Sui_Move_Prover": { "pulls": 30, "total_reward": 6.0, "empirical_mean": 0.2 },
            "Z3_cvc5_SMT": { "pulls": 30, "total_reward": 6.0, "empirical_mean": 0.2 }
        },
        "adapter_health": {
            "Movy_Fuzzer": { "consecutive_failures": 3, "total_failures": 10, "cooldown_until_step": 4500, "permanently_unavailable": false },
            "Movy_Concolic": { "consecutive_failures": 3, "total_failures": 10, "cooldown_until_step": 4500, "permanently_unavailable": false },
            "Sui_Move_Prover": { "consecutive_failures": 3, "total_failures": 10, "cooldown_until_step": 4500, "permanently_unavailable": false },
            "Z3_cvc5_SMT": { "consecutive_failures": 3, "total_failures": 10, "cooldown_until_step": 4500, "permanently_unavailable": false }
        }
    });
    let mut bandit = Ucb1Bandit::default();
    assert!(bandit.load_from_sqlite_state_json(&state_json));
    for arm in [
        ToolArm::MovyFuzzer,
        ToolArm::MovyConcolic,
        ToolArm::SuiMoveProver,
        ToolArm::Z3Cvc5Smt,
    ] {
        let entry = bandit
            .adapter_health
            .entry(arm)
            .expect("health entry present");
        assert!(
            entry.cooldown_until_step <= bandit.total_steps,
            "F-52b: stale cooldown for {:?} must be clamped to total_steps ({}), got {}",
            arm,
            bandit.total_steps,
            entry.cooldown_until_step
        );
        assert!(
            bandit.adapter_health.is_eligible(arm, bandit.total_steps),
            "F-52b: {:?} must be immediately eligible after SQLite restore",
            arm
        );
    }

    // Valid short cooldown (step + 4) remains enforced; impossible post-restart future cooldown (step + 200) unlocks
    let mut health = AdapterHealthRegistry::new();
    health.record_failure(ToolArm::MovyFuzzer, 100, 1, "transient");
    assert!(!health.is_eligible(ToolArm::MovyFuzzer, 100));
    assert!(health.is_eligible(ToolArm::MovyFuzzer, 102));
    assert!(
        health.is_eligible(ToolArm::MovyFuzzer, 1),
        "F-52b: pre-restart cooldown > step+64 must never permanently lock out arm at step=1"
    );
}

#[test]
fn test_pkg18_f53_skry_exit_1_with_found_violations_is_completed_structural_hint() {
    let tmp = unique_tmp_dir("skry_exit1");
    let empty_facts = tmp.join("facts");
    std::fs::create_dir_all(&empty_facts).unwrap();

    assert!(VmExecutionBridge::skry_output_has_rule_violations(
        "Analyzed 40 rules.\nFound 21 violation(s) in package.\n",
        ""
    ));
    assert_eq!(
        VmExecutionBridge::classify_skry_exit_with_stdout(
            1,
            &empty_facts,
            "Found 21 violation(s)\n[HIGH] unchecked_oracle_staleness\n",
            ""
        ),
        0,
        "F-53: Skry exit=1 with `Found 21 violation(s)` must normalize to exit=0"
    );
    assert_eq!(
        VmExecutionBridge::classify_skry_exit_with_stdout(
            1,
            &empty_facts,
            "Found 21 violation(s)",
            "Traceback (most recent call last):\nRuntimeError: crash"
        ),
        1,
        "Real Python traceback must remain exit=1"
    );

    let mut hw = HashMap::new();
    let mut health = AdapterHealthRegistry::new();
    let input = BanditOutcomeInput {
        arm: ToolArm::SkryDatalog,
        execution_status: "Completed",
        exit_code: 1,
        formal_verdict: "StructuralHintOnly",
        spec_provenance: "STATIC_CPG_SKRY",
        witness_present: false,
        is_e3_bounty: false,
        is_e2_technical_witness: false,
        non_vacuous_proof_verified: false,
        is_first_refutation_for_mission_key: false,
        current_unique_edges: 0,
        target_key: "cetus_clmm@@digest",
        retroactive_fp_rejected: false,
        fp_count: 0,
        step: 10,
        error_reason: "",
    };
    let decision = evaluate_bandit_outcome(&input, &mut hw, &mut health);
    assert_ne!(
        decision.outcome_class,
        BanditOutcomeClass::TechnicalErrorOrTimeout,
        "F-53: Skry Completed+StructuralHintOnly exit=1 must NEVER be TechnicalErrorOrTimeout"
    );
    assert!(!decision.health_degraded);
    assert!(!decision.counts_as_witness);
    assert!(decision.should_record_pull);
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_pkg18_f41_f42_f43_autocombo_call_schema_real_bcs_and_fail_closed_gate() {
    let autocombo_seed = serde_json::json!({
        "sender": "0x000000000000000000000000000000000000000000000000000000000000000a",
        "sequence": {
            "inputs": [
                {
                    "SharedObject": {
                        "id": "0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab",
                        "initial_shared_version": 234567,
                        "mutable": true
                    }
                }
            ],
            "commands": [
                {
                    "Call": {
                        "module_id": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                        "module_name": "pool",
                        "function": "flash_swap",
                        "arguments": [{"Input": 0}]
                    }
                },
                {
                    "Call": {
                        "module_id": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                        "module_name": "pool",
                        "function": "repay_flash_swap",
                        "arguments": [{"Input": 0}]
                    }
                }
            ]
        },
        "outcome": {
            "findings": [
                {
                    "oracle": "ProceedsOracle",
                    "extra": {
                        "balance_changes": [{"amount": "500000000000"}]
                    }
                }
            ]
        }
    });
    let raw = serde_json::to_vec(&autocombo_seed).unwrap();
    let eval = ParallaxForkRunner::evaluate_movy_json_seed_payload(&raw);
    assert!(
        eval.rejected_reason.is_none(),
        "Valid AutoCombo seed must not be rejected"
    );
    assert_eq!(
        eval.move_call_targets.len(),
        2,
        "F-41: Call {{module_id, module_name, function}} schema must populate move_call_targets"
    );
    assert!(eval.move_call_targets[0].contains("pool::flash_swap"));

    // F-42: Real unsigned BCS TransactionData::V1 bytes produced from AutoCombo JSON
    let bcs = ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(&raw)
        .expect("F-42: Must synthesize valid unsigned BCS TransactionData::V1 from AutoCombo seed");
    assert!(
        ParallaxForkRunner::is_structural_transaction_data_v1(&bcs),
        "Generated BCS must satisfy is_structural_transaction_data_v1 (>=50B, [0x00, 0x00], binary)"
    );

    // F-43: FullForkPtbVerifier unconfirmed record downgrades E3 to E2 sub-threshold (fail-closed, never FP)
    let posterior = compute_two_witness_posterior(0.15, 0.90, 0.10, 0.90, 0.10);
    let mut strict = StrictGateVerdict::evaluate(None, posterior, false, 500.0, 0.0);
    assert!(strict.economic_bounty_eligible);
    let unconfirmed_fork = FullForkPtbVerificationRecord {
        candidate_id: "CAND-1".to_string(),
        fork_endpoint: CANONICAL_GRPC_PORT_9005.to_string(),
        defect_class_id: "A1_BitShift_Precision_Loss".to_string(),
        execution_status: "REJECTED_UNVERIFIED_FORK_REPLAY".to_string(),
        net_balance_delta_usd: 0.0,
        ptb_commands_executed: 2,
        kuzu_cfg_edge_updated: false,
        cognee_feedback_delta: -0.15,
        verified_at_checkpoint: 341_905_794,
        technical_verified: false,
        economic_bounty_eligible: false,
        grpc_status: "vm_failed".to_string(),
        vm_error_detail: Some("MoveAbort(0)".to_string()),
        gas_computation_cost: 0,
        events_count: 0,
    };
    FullForkPtbVerifier::enforce_on_strict_gate_verdict(&mut strict, &unconfirmed_fork);
    assert!(
        !strict.economic_bounty_eligible && strict.overall_verified && strict.technical_verified,
        "F-43: E3 bounty MUST stay fail-closed when FullForkPtbVerifier did not confirm"
    );
    assert!(
        strict.technical_verified && strict.is_technical_witness_sub_threshold(),
        "F-43: Technically verified E2 candidate must downgrade to TECHNICAL_WITNESS_CONFIRMED (not FP)"
    );
}

#[test]
fn test_pkg18_f44_f45_two_witness_posterior_and_9005_default_routing() {
    let post = compute_two_witness_posterior(0.15, 0.90, 0.10, 0.90, 0.10);
    assert!(
        post >= 0.9346,
        "Canonical two-witness posterior must clear Gate B >= 0.9346: {}",
        post
    );

    let crash = MovyCrashRecord {
        crash_id: "CRASH-PKG18".to_string(),
        campaign: "cetus_clmm".to_string(),
        oracle_type: "ProceedsOracle".to_string(),
        module_name: "pool".to_string(),
        function_name: "swap".to_string(),
        abort_code: None,
        revela_decompiled_cfg: None,
        movescanner_template: Some("A1".to_string()),
        smt_verified: true,
        raw_path: "/tmp/crash.json".to_string(),
    };
    let parallax_ok = ParallaxReplayReport {
        mission_id: "M-1".to_string(),
        fork_snapshot_sha256: "abc123".to_string(),
        checkpoints_replayed: 10,
        protocols_evaluated: vec!["cetus_clmm".to_string()],
        oracles_evaluated: vec!["Pyth".to_string()],
        simulated_oracle_lag_ms: 0,
        total_anomalous_extraction_usd: 450.0,
        observations: vec![],
        reproduced_on_fork: true,
        temporal_window: "ShortTermCheckpoints".to_string(),
        status: "replayed_candidate_ptb_via_tonic_grpc_extraction_observed;has_concrete_candidate_ptb=true;grpc_status=OK".to_string(),
        grpc_streaming_active: false,
        grpc_endpoint_used: CANONICAL_GRPC_PORT_9005.to_string(),
        timestamp: "2026-11-22T00:00:00Z".to_string(),
    };
    let results = MultiProtocolAggregator::convert_live_movy_crashes_with_parallax(
        &[crash],
        Some(&parallax_ok),
    );
    assert_eq!(results.len(), 1);
    assert!(
        results[0].p_bounty_score >= 0.9346,
        "F-44: Gate-B deadlock must be fixed (got {:.6})",
        results[0].p_bounty_score
    );

    // F-45: Default PARALLAX gRPC routing unified on :9002 / cp=341905794
    assert_eq!(CANONICAL_GRPC_DEFAULT, CANONICAL_GRPC_PORT_9002);
    assert_eq!(PARALLAX_VM2_GRPC_ENDPOINT, "http://127.0.0.1:9002");
    if std::env::var("SHADOW_PARALLAX_GRPC_URL").is_err()
        && std::env::var("SHADOW_PARALLAX_GRPC_ENDPOINT").is_err()
    {
        assert_eq!(
            MovySnapshotStoreConfig::default().sui_grpc_client_endpoint,
            "http://127.0.0.1:9002"
        );
        let cetus_ctx = VmExecutionBridge::resolve_target_package_and_snapshot(
            "cetus_clmm",
            Path::new("packages/cetus_clmm"),
        );
        assert_eq!(cetus_ctx.parallax_rpc, "http://127.0.0.1:9002");
        assert_eq!(cetus_ctx.checkpoint, 341_905_794);
    }
}

#[test]
fn test_pkg18_f54_closed_feedback_loop_neo4j_ucb1_cognee_filter_nonlinear_and_project_id() {
    // 1. ACTIVE_GCP_PROJECT_ID updated to shadow-511912
    assert_eq!(shadow_graph_store::ACTIVE_GCP_PROJECT_ID, "shadow-511912");

    // 2. neo4j_ucb1 influences select_next_adaptive_mission_idx_with_neo4j
    let digest = "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb";
    let m0 =
        ConcreteExecutionSeed4D::new_canonical("cetus", "pool", "swap", digest, 341_905_794, 1, 0);
    let m1 = ConcreteExecutionSeed4D::new_canonical(
        "navi",
        "lending",
        "borrow",
        digest,
        341_905_794,
        2,
        0,
    );
    let missions = vec![m0, m1];
    let mut neo4j_map = HashMap::new();
    neo4j_map.insert("navi::lending::borrow".to_string(), (0u64, 2.0f64));
    let sel = select_next_adaptive_mission_idx_with_neo4j(
        &missions,
        &[("Tier1", &[0, 1])],
        1,
        None,
        false,
        &PersistedFeedbackState::default(),
        &HashMap::new(),
        &[],
        "v0.0.4-pkg18",
        Some(&neo4j_map),
    );
    assert_eq!(
        sel.mission_idx, 1,
        "F-54: Higher neo4j_ucb1 score must boost mission 1 ahead of mission 0"
    );

    // 3. Cognee FP penalties skip legacy test_* keys and still apply real arms after SQLite hydration
    let mut bandit = Ucb1Bandit::default();
    let mut fb = PersistedFeedbackState::default();
    fb.arm_penalty_offsets
        .insert("test_movy_arm".to_string(), -0.35);
    fb.arm_penalty_offsets
        .insert("Z3_cvc5_SMT".to_string(), -0.25);
    let applied = bandit.sync_arm_penalties_from_persisted_feedback(&fb);
    assert_eq!(
        applied, 1,
        "F-54: Must skip test_movy_arm and apply real Z3_cvc5_SMT penalty"
    );
    assert!(!bandit
        .cognee_penalty_offset
        .contains_key(&ToolArm::MovyFuzzer));
    assert!(bandit
        .cognee_penalty_offset
        .contains_key(&ToolArm::Z3Cvc5Smt));

    // 4. StorageRouter preserves nonlinear_metrics + nonlinear_boost_factor + nonlinear_loop_centrality
    let tmp = unique_tmp_dir("ipc_nonlinear");
    let cfg = StorageRouterConfig {
        base_data_dir: tmp.clone(),
        sophia_db_path: tmp.join("sophia.db"),
        cognee_feedback_path: tmp.join("cognee.json"),
        ipc_dir: Some(tmp.clone()),
        isolated_mode: true,
        explicit_sophia_override: true,
        ..StorageRouterConfig::default()
    };
    let router = StorageRouter::new(cfg);
    let existing = serde_json::json!({
        "nonlinear_metrics": {
            "nonlinear_boost_factor": 1.42,
            "nonlinear_loop_centrality": 0.87
        },
        "nonlinear_boost_factor": 1.42,
        "nonlinear_loop_centrality": 0.87,
        "non_triplet_mode": true
    });
    std::fs::write(
        tmp.join("movy_control_cetus_clmm.json"),
        serde_json::to_string_pretty(&existing).unwrap(),
    )
    .unwrap();
    let seed = ConcreteExecutionSeed4D::new_canonical(
        "cetus_clmm",
        "pool",
        "swap",
        digest,
        341_905_794,
        1,
        0,
    );
    let written = router
        .write_movy_ipc_control_with_graph_weights(
            "cetus_clmm",
            &seed,
            "Movy_Fuzzer",
            0.8,
            0.5,
            0.0,
            &[],
            &[],
            1,
            0.5,
            &[],
            0.0,
        )
        .expect("write movy control");
    let merged: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(&written).unwrap()).unwrap();
    assert_eq!(merged["nonlinear_boost_factor"].as_f64(), Some(1.42));
    assert_eq!(merged["nonlinear_loop_centrality"].as_f64(), Some(0.87));
    assert_eq!(
        merged["nonlinear_metrics"]["nonlinear_boost_factor"].as_f64(),
        Some(1.42)
    );
    let _ = std::fs::remove_dir_all(&tmp);
}
