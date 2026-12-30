//! PKG163 Rust-Controller review fixes: regressions for the seven confirmed
//! review findings (VM1 Movy export role gate, cooldown deadlock, blocking
//! SQLite binding on the async worker, silent routing-receipt drops,
//! staging/prod separation, cumulative state load, adapter validation panics).
//! No process spawn, network access, production store or Mainnet transaction.

#[allow(dead_code)]
#[rustfmt::skip]
#[path = "../src/main.rs"]
mod controller;

use controller::{
    controller_movy_subcommand_blocked_for_role, controller_slice_d_export_role_decision,
    controller_tool_arm_blocked_for_role, tick_closed_round_transient_cooldowns,
    SliceDExportRoleDecision, MOVY_ONLY_PRIMARY_DESIRED_ROLE,
    ORTHOGONAL_ZERO_MOVY_DESIRED_ROLE,
};
use shadow_rust_controller::bandit_policy::build_arm_eligibility_mask;
use shadow_rust_controller::framework_adapters::{
    FrameworkExecutionRequest, UnifiedFrameworkController,
};
use shadow_rust_controller::scheduler::{ToolArm, Ucb1Bandit};
// PKG-165 T1 (#11): the Helix routing-receipt writer now lives in
// storage_router::helix_routing and is imported from its canonical home.
use shadow_rust_controller::storage_router::{
    append_helix_storage_routing_receipt, is_canonical_prod_data_root, StorageRouter,
    StorageRouterConfig,
};
use shadow_rust_controller::vm_execution_bridge::{MovyObjectMapping, MovySubcommand};

fn unique_temp_dir(label: &str) -> std::path::PathBuf {
    let nanos = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let dir = std::env::temp_dir().join(format!(
        "shadow_pkg163_review_fixes_{}_{}_{}",
        label,
        std::process::id(),
        nanos
    ));
    std::fs::create_dir_all(&dir).expect("isolated test directory");
    dir
}

fn review_req(custom_cli_flags: Vec<String>) -> FrameworkExecutionRequest {
    FrameworkExecutionRequest {
        job_id: "job-pkg163-review-fixes".to_string(),
        target_protocol: "cetus".to_string(),
        target_package_id: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
            .to_string(),
        target_module: "clmm".to_string(),
        tool: ToolArm::MovyFuzzer,
        property_spec_id: "M1".to_string(),
        oracle_harness_path: None,
        msl_spec_path: None,
        timeout_seconds: 60,
        ptb_max_commands: 15,
        simulated_oracle_lag_ms: 0,
        custom_cli_flags,
    }
}

fn valid_mapping() -> MovyObjectMapping {
    MovyObjectMapping {
        move_type: "0x2::sui::SUI".to_string(),
        object_id: "0x9990000000000000000000000000000000000000000000000000000000000009".to_string(),
    }
}

#[test]
fn vm1_slice_d_role_keeps_the_intended_movy_export() {
    // VM1 (dedicated Movy engine) keeps its intended Movy export; only the
    // Revela fallback arm is denied by the role contract.
    assert!(matches!(
        controller_slice_d_export_role_decision(Some(MOVY_ONLY_PRIMARY_DESIRED_ROLE)),
        SliceDExportRoleDecision::ExportOnlyRevelaBlocked { .. }
    ));
    assert!(matches!(
        controller_slice_d_export_role_decision(Some("azure_primary_multirole")),
        SliceDExportRoleDecision::ExportOnlyRevelaBlocked { .. }
    ));
    assert!(
        controller_movy_subcommand_blocked_for_role(
            Some(MOVY_ONLY_PRIMARY_DESIRED_ROLE),
            MovySubcommand::AnalysisExportRepoInfo
        )
        .is_none(),
        "VM1 must keep the intended Movy export subcommand"
    );

    // VM2 (ZERO ALL Movy) skips the whole export slice, fail-closed.
    assert!(matches!(
        controller_slice_d_export_role_decision(Some(ORTHOGONAL_ZERO_MOVY_DESIRED_ROLE)),
        SliceDExportRoleDecision::MovyExportRoleBlocked { .. }
    ));
    assert!(matches!(
        controller_slice_d_export_role_decision(Some("azure_heavy_verifier")),
        SliceDExportRoleDecision::MovyExportRoleBlocked { .. }
    ));

    // Unmanaged nodes keep the historical export + Revela fallback path.
    assert_eq!(
        controller_slice_d_export_role_decision(None),
        SliceDExportRoleDecision::ExportWithRevelaFallback
    );

    // Source contract: the daemon side path uses the export-role decision, the
    // export-only runner exists, and the old Revela-only whole-slice gate
    // (mode "role_blocked_movy_only_primary") is gone.
    let source = include_str!("../src/main.rs");
    assert!(source.contains("role_blocked_movy_export"));
    assert!(source.contains("run_slice_d_movy_export_only("));
    assert!(!source.contains("role_blocked_movy_only_primary"));
}

#[test]
fn role_tool_guards_remain_fail_closed_for_both_vm_contracts() {
    // PKG-163 protection: the central role matrix is NOT weakened by the fixes.
    for arm in [
        ToolArm::SuiMoveProver,
        ToolArm::RevelaDecompile,
        ToolArm::ParallaxForkReplay,
        ToolArm::Z3Cvc5Smt,
    ] {
        assert!(
            controller_tool_arm_blocked_for_role(Some(MOVY_ONLY_PRIMARY_DESIRED_ROLE), arm)
                .is_some(),
            "VM1 must keep denying non-Movy arm {arm:?}"
        );
    }
    for arm in [ToolArm::MovyFuzzer, ToolArm::MovyConcolic] {
        assert!(
            controller_tool_arm_blocked_for_role(Some(ORTHOGONAL_ZERO_MOVY_DESIRED_ROLE), arm)
                .is_some(),
            "VM2 must keep denying Movy arm {arm:?}"
        );
    }
    for subcommand in MovySubcommand::ALL {
        assert!(
            controller_movy_subcommand_blocked_for_role(
                Some(ORTHOGONAL_ZERO_MOVY_DESIRED_ROLE),
                subcommand
            )
            .is_some(),
            "VM2 must deny every Movy subcommand: {subcommand:?}"
        );
        assert!(
            controller_movy_subcommand_blocked_for_role(
                Some(MOVY_ONLY_PRIMARY_DESIRED_ROLE),
                subcommand
            )
            .is_none(),
            "VM1 must keep every Movy subcommand: {subcommand:?}"
        );
    }
}

#[test]
fn closed_rounds_tick_transient_cooldowns_but_never_permanent_lockouts() {
    let mut bandit = Ucb1Bandit::new(0.0);
    // Both Movy arms fail transiently at step 0: cooldown_until_step = 2.
    bandit
        .adapter_health
        .record_failure(ToolArm::MovyFuzzer, 0, 1, "probe_timeout");
    bandit
        .adapter_health
        .record_failure(ToolArm::MovyConcolic, 0, 1, "probe_timeout");
    assert!(!bandit
        .adapter_health
        .is_eligible(ToolArm::MovyFuzzer, bandit.total_steps));
    assert!(!bandit
        .adapter_health
        .is_eligible(ToolArm::MovyConcolic, bandit.total_steps));
    let mask = build_arm_eligibility_mask(
        true,
        true,
        true,
        false,
        &bandit.adapter_health,
        bandit.total_steps,
    );
    assert!(!mask.contains(&ToolArm::MovyFuzzer));
    assert!(!mask.contains(&ToolArm::MovyConcolic));

    // Two closed rounds tick both bounded transient cooldowns to expiry, so
    // the daemon can never wedge into a permanent no-dispatch skip loop.
    assert_eq!(tick_closed_round_transient_cooldowns(&mut bandit), 2);
    assert_eq!(tick_closed_round_transient_cooldowns(&mut bandit), 2);
    assert_eq!(tick_closed_round_transient_cooldowns(&mut bandit), 0);
    assert!(bandit
        .adapter_health
        .is_eligible(ToolArm::MovyFuzzer, bandit.total_steps));
    assert!(bandit
        .adapter_health
        .is_eligible(ToolArm::MovyConcolic, bandit.total_steps));
    let mask = build_arm_eligibility_mask(
        true,
        true,
        true,
        false,
        &bandit.adapter_health,
        bandit.total_steps,
    );
    assert!(mask.contains(&ToolArm::MovyFuzzer));
    assert!(mask.contains(&ToolArm::MovyConcolic));

    // No pull, reward or step is fabricated for the UCB1 statistics.
    assert_eq!(bandit.total_steps, 0);

    // Permanent unavailability (exit 127) stays fail-closed across closed rounds.
    let mut locked = Ucb1Bandit::new(0.0);
    locked
        .adapter_health
        .record_failure(ToolArm::MovyFuzzer, 0, 127, "binary_missing");
    assert!(!locked
        .adapter_health
        .is_eligible(ToolArm::MovyFuzzer, locked.total_steps));
    for _ in 0..16 {
        assert_eq!(tick_closed_round_transient_cooldowns(&mut locked), 0);
    }
    assert!(!locked
        .adapter_health
        .is_eligible(ToolArm::MovyFuzzer, locked.total_steps));
    assert_eq!(locked.total_steps, 0);
}

#[test]
fn closed_loop_target_binding_runs_on_the_blocking_pool() {
    let source = include_str!("../src/main.rs");
    assert!(
        source.contains("let bind_result = tokio::task::spawn_blocking"),
        "the extra target-package-digest SQLite binding must run on the blocking pool"
    );
    assert!(source.contains("closed-loop binding worker join"));
    assert!(source.contains("[ClosedLoopReceipt][TARGET_BINDING_ERROR]"));
}

#[test]
fn helix_routing_receipt_appends_real_lines_and_reports_failures() {
    let tmp = unique_temp_dir("helix_receipt");
    let record = serde_json::json!({
        "trace_id": "TRACE-PKG163-REVIEW-1",
        "route": "HELIX_DEDUP_REVIEW",
        "s_novel": 0.125,
        "archive_inserted": false
    });

    append_helix_storage_routing_receipt(&tmp, &record)
        .expect("first routing receipt append must succeed");
    append_helix_storage_routing_receipt(&tmp, &record)
        .expect("second routing receipt append must succeed");
    let raw =
        std::fs::read_to_string(tmp.join("helix_storage_routing.jsonl")).expect("receipt file");
    assert_eq!(raw.lines().count(), 2, "both receipt lines must persist");
    let first: serde_json::Value =
        serde_json::from_str(raw.lines().next().expect("first line")).expect("receipt JSON");
    assert_eq!(first["trace_id"], "TRACE-PKG163-REVIEW-1");
    assert_eq!(first["route"], "HELIX_DEDUP_REVIEW");

    // A blocked receipt path is REPORTED as an error instead of being dropped.
    let blocker = tmp.join("blocked_as_file");
    std::fs::write(&blocker, b"not a directory").expect("blocker fixture");
    let error = append_helix_storage_routing_receipt(&blocker, &record)
        .expect_err("append into a file path must fail");
    assert!(!error.is_empty(), "failure must carry a diagnostic");

    let source = include_str!("../src/main.rs");
    assert!(source.contains("[HelixStorageRouting][RECEIPT_ERROR]"));
}

#[test]
fn staging_roots_are_not_canonical_prod_data_roots() {
    assert!(!is_canonical_prod_data_root(std::path::Path::new(
        "/srv/shadow/staging"
    )));
    assert!(!is_canonical_prod_data_root(std::path::Path::new(
        "/srv/shadow/staging/data"
    )));
    assert!(is_canonical_prod_data_root(std::path::Path::new(
        "/srv/shadow/prod"
    )));
    assert!(is_canonical_prod_data_root(std::path::Path::new(
        "/srv/shadow/prod/data"
    )));
    assert!(is_canonical_prod_data_root(std::path::Path::new(
        "/srv/shadow/data"
    )));
    assert!(is_canonical_prod_data_root(std::path::Path::new("data")));
    assert!(is_canonical_prod_data_root(std::path::Path::new(
        "/home/or/shadow1/data"
    )));

    let source = include_str!("../src/storage_router/mod.rs");
    assert!(source.contains("a staging-rooted Sophia path is"));
    assert!(!source.contains("| \"/srv/shadow/staging\""));
    assert!(!source.contains("| \"/srv/shadow/staging/data\""));
}

#[test]
fn cognee_load_keeps_cumulative_state_without_reapplying_insight_deltas() {
    let tmp = unique_temp_dir("cognee_cumulative");
    std::fs::create_dir_all(tmp.join("memory")).expect("fixture memory dir");
    let feedback_path = tmp.join("memory/cognee_feedback.json");
    // The cumulative writer state has already decayed to -0.20; the historical
    // insight deltas (-0.40) are evidence for that state, not extra penalties.
    let feedback = serde_json::json!({
        "strategy_penalties": { "Movy_Fuzzer": -0.20 },
        "target_penalties": { "cetus::clmm::swap": -0.18 },
        "insights": [
            {"strategy_arm": "Movy_Fuzzer", "ucb1_penalty_delta": -0.40},
            {"strategy_arm": "Movy_Fuzzer", "ucb1_penalty_delta": -0.30},
            {"strategy_arm": "cetus::clmm::swap", "ucb1_penalty_delta": -0.40},
            {"strategy_arm": "knowdit_insight_only", "ucb1_penalty_delta": -0.30},
            {"strategy_arm": "knowdit_insight_only", "ucb1_penalty_delta": -0.15}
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

    // Cumulative values win; historical deltas are NOT re-applied on top.
    assert_eq!(state.arm_penalty_offsets["Movy_Fuzzer"], -0.20);
    assert_eq!(state.target_penalty_offsets["Movy_Fuzzer"], -0.20);
    assert_eq!(state.target_penalty_offsets["cetus::clmm::swap"], -0.18);
    // Keys the cumulative maps do not cover still seed from their historical
    // insights (legacy files without strategy_penalties), deepest-first.
    assert_eq!(state.arm_penalty_offsets["knowdit_insight_only"], -0.30);
    assert_eq!(state.target_penalty_offsets["knowdit_insight_only"], -0.30);
    // Episode counts keep counting every insight.
    assert_eq!(state.target_episode_counts["Movy_Fuzzer"], 2);
    assert_eq!(state.target_episode_counts["knowdit_insight_only"], 2);
}

#[test]
fn adapter_validation_errors_return_result_instead_of_panic() {
    let bad = review_req(vec!["-f".to_string()]);
    for error in [
        UnifiedFrameworkController::build_movy_cli_args(&bad)
            .expect_err("movy builder must return Err instead of panicking"),
        UnifiedFrameworkController::build_sui_prover_cli_args(&bad)
            .expect_err("prover builder must return Err instead of panicking"),
        UnifiedFrameworkController::build_cvl_move_proto_cli_args(&bad, "rule8")
            .expect_err("cvlm builder must return Err instead of panicking"),
        UnifiedFrameworkController::build_ityfuzz_sui_cli_args(&bad, "channel_a")
            .expect_err("ityfuzz builder must return Err instead of panicking"),
    ] {
        assert!(error.contains("force-removal"), "unexpected error: {error}");
    }

    let mapping = vec![valid_mapping()];
    // The legacy Vec API fails closed to its empty "no spawnable command"
    // sentinel instead of panicking (both the fuzz and the sui test paths).
    let legacy_fuzz = UnifiedFrameworkController::build_movy_autonomous_cli_args(
        &bad,
        341905794,
        "default",
        &[],
        &[],
    );
    assert!(legacy_fuzz.is_empty(), "legacy fuzz path must fail closed");
    let legacy_sui_test = UnifiedFrameworkController::build_movy_autonomous_cli_args(
        &bad,
        341905794,
        "default",
        &mapping,
        &[],
    );
    assert!(
        legacy_sui_test.is_empty(),
        "legacy sui test path must fail closed"
    );

    // The typed R4 API keeps the real diagnostic instead of masking a
    // fail-closed legacy sentinel as Ok(empty).
    let typed_fuzz = UnifiedFrameworkController::build_movy_autonomous_cli_args_r4(
        &bad,
        341905794,
        "default",
        &[],
        &[],
        None,
    )
    .expect_err("r4 fuzz path must surface the validation error");
    assert!(
        typed_fuzz.contains("force-removal"),
        "unexpected error: {typed_fuzz}"
    );
    let typed_sui_test = UnifiedFrameworkController::build_movy_autonomous_cli_args_r4(
        &bad,
        341905794,
        "default",
        &mapping,
        &[],
        None,
    )
    .expect_err("r4 sui test path must fail closed on -f");
    assert!(
        typed_sui_test.contains("force-removal"),
        "unexpected error: {typed_sui_test}"
    );

    // Valid requests still build the exact historical argument sets.
    let good = review_req(vec![]);
    let args =
        UnifiedFrameworkController::build_movy_cli_args(&good).expect("valid movy args must build");
    assert!(args.contains(&"sui".to_string()));
    assert!(!args.contains(&"-f".to_string()));
    let legacy_good = UnifiedFrameworkController::build_movy_autonomous_cli_args(
        &good,
        341905794,
        "default",
        &[],
        &[],
    );
    assert!(!legacy_good.is_empty());
    assert!(!legacy_good.contains(&"-f".to_string()));

    // Source contract: no snapshot-safety expect() panic remains in the builders.
    let source = include_str!("../src/framework_adapters.rs");
    assert!(!source.contains(".expect(\"Movy CLI arguments violated snapshot safety rule"));
}
