use shadow_rust_controller::mission_filter::resolve_distinct_patched_control_digest;
use shadow_rust_controller::scheduler::{ToolArm, Ucb1Bandit};

#[test]
fn test_pkg92_discounted_ucb1_never_explodes_after_5000_decay_steps() {
    let mut bandit = Ucb1Bandit::new(std::f64::consts::SQRT_2);
    // Seed all arms once so initial exploration finishes
    for &arm in ToolArm::all_arms_with_parallax() {
        bandit.update_reward(arm, 0.0);
    }
    // Repeatedly pull only MovyFuzzer for 5,000 steps while SkryDatalog decays toward 0.0
    for _ in 0..5_000 {
        bandit.update_reward(ToolArm::MovyFuzzer, 0.15);
    }

    let skry_stats = bandit
        .arms
        .get(&ToolArm::SkryDatalog)
        .expect("SkryDatalog must exist");
    assert!(
        skry_stats.discounted_pulls == 0.0 || skry_stats.discounted_pulls >= 1e-9,
        "Subnormal discounted_pulls dust must be cleaned up: {}",
        skry_stats.discounted_pulls
    );

    let bonus = bandit.compute_exploration_bonus(ToolArm::SkryDatalog);
    assert!(
        bonus.is_finite() && bonus <= 5.0,
        "Exploration bonus must stay finite and <= 5.0 (never 3.56e9), got {}",
        bonus
    );

    let eligible: std::collections::HashSet<ToolArm> =
        ToolArm::all_arms_with_parallax().iter().copied().collect();
    let (_chosen, _is_expl, score) = bandit.select_arm_contextual_scored_with_mask(
        "cetus_clmm::pool::swap",
        true,
        true,
        true,
        &eligible,
        None,
    );
    assert!(
        score.is_finite() && score <= 10.0,
        "Contextual UCB1 arm_score must remain finite and <= 10.0 (never 3.56e9), got {}",
        score
    );
}

#[test]
fn test_pkg92_stable_discounted_pulls_handles_sub_epsilon_underflow() {
    let mut bandit = Ucb1Bandit::new(std::f64::consts::SQRT_2);
    bandit.update_reward(ToolArm::SkryDatalog, 0.25);
    bandit.update_reward(ToolArm::MovyFuzzer, 0.10);
    // Simulate legacy corrupted SQLite state with 1e-18 discounted_pulls
    if let Some(stats) = bandit.arms.get_mut(&ToolArm::SkryDatalog) {
        stats.discounted_pulls = 1e-18;
        stats.discounted_reward = 0.0;
    }
    let eligible: std::collections::HashSet<ToolArm> =
        ToolArm::all_arms_with_parallax().iter().copied().collect();
    let (_arm, _expl, score) = bandit.select_arm_contextual_scored_with_mask(
        "cetus_clmm::pool::swap",
        true,
        true,
        true,
        &eligible,
        None,
    );
    assert!(
        score.is_finite() && score <= 10.0,
        "Sub-epsilon legacy state must clamp cleanly (got {})",
        score
    );
    let bonus = bandit.compute_exploration_bonus(ToolArm::SkryDatalog);
    assert!(
        bonus.is_finite() && bonus <= 5.0,
        "Exploration bonus on legacy 1e-18 state must stay <= 5.0 (got {})",
        bonus
    );
}

#[test]
fn test_pkg93_calibration_only_patched_control_distinct_digest_contract() {
    let nanos = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let dir =
        std::env::temp_dir().join(format!("shadow_pkg93_cal_{}_{}", std::process::id(), nanos));
    let ctrl_dir = dir
        .join("patched_controls")
        .join("calibration_checked_shlw");
    std::fs::create_dir_all(&ctrl_dir).unwrap();

    let unpatched = "0x1111111111111111111111111111111111111111111111111111111111111111";
    let patched = "0x2222222222222222222222222222222222222222222222222222222222222222";
    std::fs::write(
        ctrl_dir.join("manifest.json"),
        serde_json::json!({
            "schema_version": "pkg90_patched_control_v1",
            "target": "calibration_checked_shlw",
            "checkpoint": 341905794u64,
            "original_package_digest": unpatched,
            "patched_package_digest": patched,
            "distinct_from_unpatched": true,
            "calibration_only": true
        })
        .to_string(),
    )
    .unwrap();

    let resolved =
        resolve_distinct_patched_control_digest("calibration_checked_shlw", unpatched, &dir);
    assert_eq!(resolved.as_deref(), Some(patched));
    let same_rejected =
        resolve_distinct_patched_control_digest("calibration_checked_shlw", patched, &dir);
    assert!(same_rejected.is_none());

    let _ = std::fs::remove_dir_all(&dir);
}
