use shadow_rust_controller::scheduler::{ArmSelectionOutcome, ArmStats, ToolArm, Ucb1Bandit};
use shadow_rust_controller::storage_router::{StorageRouter, StorageRouterConfig};
use std::collections::HashSet;
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

fn seeded_bandit() -> Ucb1Bandit {
    let mut bandit = Ucb1Bandit::new(0.0);
    bandit.total_steps = 20;
    bandit.exploration_reserve_ratio = 0.0;
    bandit.reserve_pulls = 0;
    bandit.arms.insert(
        ToolArm::SuiMoveProver,
        ArmStats {
            pulls: 10,
            total_reward: 8.5,
            empirical_mean: 0.85,
            last_selected_step: 0,
            discounted_pulls: 10.0,
            discounted_reward: 8.5,
        },
    );
    bandit.arms.insert(
        ToolArm::Z3Cvc5Smt,
        ArmStats {
            pulls: 10,
            total_reward: 8.0,
            empirical_mean: 0.80,
            last_selected_step: 0,
            discounted_pulls: 10.0,
            discounted_reward: 8.0,
        },
    );
    bandit
}

fn select_two_arm_scores(bandit: &Ucb1Bandit) -> (ToolArm, f64) {
    let eligible = HashSet::from([ToolArm::SuiMoveProver, ToolArm::Z3Cvc5Smt]);
    match bandit.select_arm_contextual_scored_with_mask_typed(
        "NEUTRAL", false, false, false, &eligible, None,
    ) {
        ArmSelectionOutcome::Selected { arm, score, .. } => (arm, score),
        other => panic!("two-arm fixture unexpectedly closed: {other:?}"),
    }
}

fn unique_fixture_dir() -> PathBuf {
    let nonce = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .expect("clock before epoch")
        .as_nanos();
    std::env::temp_dir().join(format!(
        "shadow_pkg163_cognee_persisted_{}_{nonce}",
        std::process::id()
    ))
}

#[test]
fn pkg163_cumulative_penalty_parity_and_deterministic_warm_alias_selection() {
    let tmp = unique_fixture_dir();
    std::fs::create_dir_all(tmp.join("memory")).expect("create isolated fixture");
    let feedback_path = tmp.join("memory/cognee_feedback.json");
    let feedback = serde_json::json!({
        "strategy_penalties": {
            "sui_prover_pkg163": -0.40,
            "arm_cap-01": -0.15
        },
        "insights": [
            {"strategy_arm": "sui_prover_pkg163", "ucb1_penalty_delta": -0.15},
            {"strategy_arm": "sui_prover_pkg163", "ucb1_penalty_delta": -0.30},
            {"strategy_arm": "sui_prover_pkg163", "ucb1_penalty_delta": 0.0}
        ]
    });
    std::fs::write(
        &feedback_path,
        serde_json::to_vec_pretty(&feedback).unwrap(),
    )
    .expect("write isolated Cognee fixture");

    let router = StorageRouter::new(StorageRouterConfig {
        base_data_dir: tmp.clone(),
        sophia_db_path: tmp.join("memory/missing_asi_arch_memory.db"),
        cognee_feedback_path: feedback_path.clone(),
        ipc_dir: Some(tmp.clone()),
        telemetry_dir: Some(tmp.clone()),
        explicit_sophia_override: true,
        isolated_mode: true,
        ..StorageRouterConfig::default()
    });

    let state = router.load_persisted_feedback_state();
    assert_eq!(state.arm_penalty_offsets["sui_prover_pkg163"], -0.40);
    assert_eq!(state.target_penalty_offsets["sui_prover_pkg163"], -0.40);
    assert_eq!(state.arm_penalty_offsets["arm_cap-01"], -0.15);

    // Repeated fresh states have different HashMap RandomState instances. The
    // final canonical arm penalty must nevertheless always be the deepest one,
    // including when a weaker runtime offset already exists.
    for _ in 0..16 {
        let fresh_state = router.load_persisted_feedback_state();
        let mut warm = seeded_bandit();
        warm.cognee_penalty_offset
            .insert(ToolArm::SuiMoveProver, -0.15);
        assert!(warm.hydrate_from_persisted_feedback(&fresh_state) > 0);
        assert_eq!(warm.cognee_penalty_offset[&ToolArm::SuiMoveProver], -0.40);
    }

    let mut cold = Ucb1Bandit::new(0.0);
    assert!(cold.hydrate_from_persisted_feedback(&state) > 0);
    assert_eq!(cold.cognee_penalty_offset[&ToolArm::SuiMoveProver], -0.40);

    let mut state_sync = seeded_bandit();
    assert!(state_sync.sync_arm_penalties_from_persisted_feedback(&state) >= 2);
    assert_eq!(
        state_sync.cognee_penalty_offset[&ToolArm::SuiMoveProver],
        -0.40
    );

    let mut direct_json = seeded_bandit();
    assert!(direct_json.sync_penalties_from_cognee_json(&feedback_path) >= 2);
    assert_eq!(
        direct_json.cognee_penalty_offset[&ToolArm::SuiMoveProver],
        -0.40
    );

    // Actual A/B decision effect: equal exploration and no contextual prior;
    // the persisted -0.40 penalty moves selection from Prover to Z3.
    let mut ab = seeded_bandit();
    let (baseline_arm, baseline_score) = select_two_arm_scores(&ab);
    assert_eq!(baseline_arm, ToolArm::SuiMoveProver);
    assert!((baseline_score - 0.85).abs() < 1e-12);
    ab.hydrate_from_persisted_feedback(&state);
    assert_eq!(ab.cognee_penalty_offset[&ToolArm::SuiMoveProver], -0.40);
    let (penalized_arm, penalized_score) = select_two_arm_scores(&ab);
    assert_eq!(penalized_arm, ToolArm::Z3Cvc5Smt);
    assert!((penalized_score - 0.80).abs() < 1e-12);
}
