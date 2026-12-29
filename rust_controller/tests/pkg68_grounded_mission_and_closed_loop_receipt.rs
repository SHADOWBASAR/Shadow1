//! PKG-68 Regression Suite:
//! 1. Grounded `MissionSelection` strictly prioritizes SMT-grounded DeFi/Oracle targets
//!    (`grounded_smt=true` + Sophia/Cognee experience + bounded Leontief prior <= 0.20)
//!    ahead of ungrounded admin/setup targets (`Switchboard::admin::create_aggregator`).
//! 2. Hard UCB1 invariant guardrails (`apply_invariant_guardrails_to_mask_and_prior` &
//!    `enforce_ucb1_invariant_guardrails`) prevent ungrounded/unverified runs from
//!    earning positive bandit rewards or steering outside verified invariant bounds.
//! 3. Deterministic Run-ID `ClosedLoopCycleReceipt` end-to-end persistence and readback
//!    in `shadow_ipc_bus.sqlite3` (`ipc_closed_loop_receipts` STRICT WAL) with SHA-256 verification.
//! 4. Protection (`F-27`): `bound_local_crates_count() == 28`.

use std::collections::{HashMap, HashSet};
use std::path::PathBuf;

use shadow_rust_controller::bandit_policy::{
    apply_bandit_outcome_decision, apply_invariant_guardrails_to_mask_and_prior,
    build_arm_eligibility_mask, catalog_arm_prior, enforce_ucb1_invariant_guardrails,
    evaluate_bandit_outcome, AdapterHealthRegistry, BanditOutcomeClass, BanditOutcomeInput,
    LeontiefAtlasPrior,
};
use shadow_rust_controller::bound_local_crates_count;
use shadow_rust_controller::kuzu_cache::{
    encode_arrow_ipc_utf8_stream, parse_arrow_ipc_string_table, KuzuHintCache, KuzuReadOutcome,
};
use shadow_rust_controller::mission_filter::{
    build_grounded_mission_key, is_admin_or_setup_non_defi_target,
    is_high_value_defi_or_oracle_target, is_zero_value_migration_or_event_stub,
    lookup_bounded_leontief_e1_prior, select_next_adaptive_mission_idx_with_grounding,
};
use shadow_rust_controller::monitor::LiveTelemetryConfig;
use shadow_rust_controller::scheduler::{ToolArm, Ucb1Bandit};
use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;
use shadow_rust_controller::storage_router::{
    configure_sqlite_wal_connection, resolve_move_targets_dir, resolve_shadow_memory_dir,
    ClosedLoopCycleReceipt, PersistedFeedbackState, StorageRouter, StorageRouterConfig,
};
use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;

fn unique_temp_dir(label: &str) -> PathBuf {
    let nanos = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let dir = std::env::temp_dir().join(format!(
        "shadow_pkg68_{}_{}_{}",
        label,
        std::process::id(),
        nanos
    ));
    std::fs::create_dir_all(&dir).expect("create temp dir");
    dir
}

#[test]
fn test_pkg68_grounded_defi_mission_beats_switchboard_admin_create_aggregator() {
    assert_eq!(bound_local_crates_count(), 28);
    assert!(is_admin_or_setup_non_defi_target(
        "switchboard",
        "admin",
        "create_aggregator"
    ));
    assert!(is_high_value_defi_or_oracle_target(
        "navi_prime",
        "lending",
        "liquidate"
    ));

    let admin_seed = ConcreteExecutionSeed4D::new_canonical(
        "switchboard",
        "admin",
        "create_aggregator",
        "0xswb_digest",
        341_905_794,
        10,
        100,
    );
    let defi_seed = ConcreteExecutionSeed4D::new_canonical(
        "navi_prime",
        "lending",
        "liquidate",
        "0xnavi_digest",
        341_905_794,
        11,
        101,
    );
    let missions = vec![admin_seed.clone(), defi_seed.clone()];
    let pool = [0usize, 1usize];
    let ordered_pools = [("Tier1_SameChannel", pool.as_slice())];

    let mut persisted_fb = PersistedFeedbackState::default();
    persisted_fb
        .target_episode_counts
        .insert("navi_prime::lending::liquidate".to_string(), 1);
    persisted_fb
        .target_penalty_offsets
        .insert("navi_prime::lending::liquidate".to_string(), 0.05);

    let leontief_priors = vec![LeontiefAtlasPrior {
        doc_package_key: "navi_prime".to_string(),
        move_package_digest: "0xnavi_digest".to_string(),
        module_fn: "lending::liquidate".to_string(),
        stage_effort_x: 0.42,
        adjoint_y: 0.31,
        bounded_e1_prior: 0.35, // intentionally > 0.20 to verify cap
        spectral_radius_hat: 0.72,
        kappa_cond: 3.1,
        truncated: false,
        imported_at_unix: 0,
        describes_code_at_cp: 0,
        modeled_effect_lag_ticks: 0,
        ..Default::default()
    }];
    let capped = lookup_bounded_leontief_e1_prior(&leontief_priors, &defi_seed, 1);
    assert!(
        capped <= 0.20 / 2.0 + 1e-12,
        "Leontief prior must remain <= 0.20/(1+visits)"
    );

    let mut grounded_keys = HashSet::new();
    grounded_keys.insert(build_grounded_mission_key(
        &defi_seed.target_protocol,
        &defi_seed.target_module,
        &defi_seed.target_function,
    ));

    // Even when `switchboard` is boosted via Cypher and iter_count=90 hits index 0,
    // grounded DeFi/Oracle target must strictly win over ungrounded `admin::create_aggregator`.
    let sel = select_next_adaptive_mission_idx_with_grounding(
        &missions,
        &ordered_pools,
        90,
        None,
        false,
        &persisted_fb,
        &HashMap::new(),
        &["switchboard".to_string()],
        "FOCUSED_EXP_WEIGHTED",
        None,
        &leontief_priors,
        None,
        Some(&grounded_keys),
    );
    assert_eq!(sel.mission_idx, 1);
    assert!(sel.grounded_smt_capable);
    assert!(!sel.admin_setup_filtered);
}

#[test]
fn test_pkg68_ucb1_invariant_guardrails_block_ungrounded_and_admin_rewards() {
    let health = AdapterHealthRegistry::default();
    let mut eligible = build_arm_eligibility_mask(false, true, false, true, &health, 1);
    let mut prior = catalog_arm_prior(Some("Z3_cvc5_SMT"), 0.25, &[]);

    apply_invariant_guardrails_to_mask_and_prior(&mut eligible, &mut prior, false, false, true);
    assert!(!eligible.contains(&ToolArm::Z3Cvc5Smt));
    assert!(!eligible.contains(&ToolArm::SuiMoveProver));
    assert!(!eligible.contains(&ToolArm::CertoraCvlm));
    assert!(
        prior.is_none(),
        "Admin/ungrounded target must receive zero catalog prior boost"
    );

    let mut bandit = Ucb1Bandit::new(1.414);
    let mut high_water = HashMap::new();
    let mut adapter_health = AdapterHealthRegistry::default();
    let input = BanditOutcomeInput {
        arm: ToolArm::MovyFuzzer,
        execution_status: "Completed",
        exit_code: 0,
        formal_verdict: "Unknown",
        spec_provenance: "NATIVE_EXECUTION",
        witness_present: false,
        is_e3_bounty: false,
        is_e2_technical_witness: false,
        non_vacuous_proof_verified: false,
        is_first_refutation_for_mission_key: false,
        current_unique_edges: 24,
        target_key: "switchboard::admin::create_aggregator@0xswb",
        retroactive_fp_rejected: false,
        fp_count: 0,
        step: 1,
        error_reason: "",
    };
    let mut decision = evaluate_bandit_outcome(&input, &mut high_water, &mut adapter_health);
    assert!(
        decision.reward > 0.0,
        "Raw coverage delta before guardrail would have given positive reward"
    );

    let engaged = enforce_ucb1_invariant_guardrails(
        &mut bandit,
        ToolArm::MovyFuzzer,
        false,
        true,
        false,
        &mut decision,
    );
    assert!(engaged);
    assert_eq!(decision.reward, 0.0);
    assert!(!decision.should_record_pull);
    assert_eq!(decision.outcome_class, BanditOutcomeClass::StagnantRepeat);

    let pulls_before = bandit.arms[&ToolArm::MovyFuzzer].pulls;
    apply_bandit_outcome_decision(&mut bandit, ToolArm::MovyFuzzer, &decision, 0);
    assert_eq!(bandit.arms[&ToolArm::MovyFuzzer].pulls, pulls_before);
}

#[test]
fn test_pkg68_closed_loop_receipt_sha256_and_sqlite_wal_roundtrip() {
    let dir = unique_temp_dir("receipt");
    let cfg = StorageRouterConfig {
        base_data_dir: dir.join("data"),
        ipc_dir: Some(dir.join("ipc")),
        telemetry_dir: Some(dir.join("telem")),
        isolated_mode: true,
        explicit_sophia_override: true,
        ..Default::default()
    };
    let router = StorageRouter::new(cfg);
    router
        .init_ipc_bus_schema()
        .expect("init SQLite WAL bus schema");

    let receipt = ClosedLoopCycleReceipt::new(
        "RUN-000090-navi_prime-PROP_DYN_NAVI_LENDING_011",
        "navi_prime::lending::liquidate",
        "PROP_DYN_NAVI_LENDING_011",
        0.45, // clamped to 0.20
        "Z3_cvc5_SMT",
        "smt",
        "VERIFIED_E2",
        "ZERO_LOSS_PASS",
        "PRESERVE_E2_AND_SKIP_FP_PENALTY",
        1_795_999_000_000,
    );
    assert!((receipt.leontief_prior - 0.20).abs() < 1e-12);
    assert!(receipt.verify_payload_sha256());

    let mut tampered = receipt.clone();
    tampered.verdict = "VERIFIED_E3".to_string();
    assert!(!tampered.verify_payload_sha256());
    assert!(router.record_closed_loop_receipt(&tampered).is_err());

    router
        .record_closed_loop_receipt(&receipt)
        .expect("persist valid ClosedLoopCycleReceipt");

    let fetched = router
        .get_closed_loop_receipt(&receipt.run_id)
        .expect("query receipt")
        .expect("receipt present");
    assert_eq!(fetched.run_id, receipt.run_id);
    assert_eq!(fetched.target, "navi_prime::lending::liquidate");
    assert_eq!(fetched.invariant_id, "PROP_DYN_NAVI_LENDING_011");
    assert_eq!(fetched.ucb_arm, "Z3_cvc5_SMT");
    assert_eq!(fetched.verifier_family, "smt");
    assert_eq!(fetched.verdict, "VERIFIED_E2");
    assert_eq!(fetched.patched_control, "ZERO_LOSS_PASS");
    assert_eq!(fetched.next_decision, "PRESERVE_E2_AND_SKIP_FP_PENALTY");
    assert_eq!(fetched.payload_sha256, receipt.payload_sha256);

    let recent = router
        .list_recent_closed_loop_receipts(4)
        .expect("list recent receipts");
    assert_eq!(recent.len(), 1);
    assert_eq!(recent[0].payload_sha256, receipt.payload_sha256);

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn test_pkg68_pyth_migrate_event_and_supra_lose_to_hydrated_defi_hotspots() {
    assert!(is_zero_value_migration_or_event_stub(
        "Pyth", "migrate", "migrate"
    ));
    assert!(is_zero_value_migration_or_event_stub(
        "Pyth",
        "event",
        "emit_price_feed_update"
    ));
    assert!(is_zero_value_migration_or_event_stub(
        "Supra",
        "rule",
        "set_price"
    ));
    assert!(is_high_value_defi_or_oracle_target(
        "cetus_clmm",
        "pool",
        "flash_swap"
    ));
    assert!(is_high_value_defi_or_oracle_target(
        "kriya", "spot_dex", "swap"
    ));
    assert!(is_high_value_defi_or_oracle_target(
        "navi_prime",
        "lending",
        "withdraw"
    ));

    let pyth_migrate = ConcreteExecutionSeed4D::new_canonical(
        "Pyth",
        "migrate",
        "migrate",
        "0xpyth",
        341_905_794,
        10,
        10,
    );
    let pyth_event = ConcreteExecutionSeed4D::new_canonical(
        "Pyth",
        "event",
        "emit_price_feed_update",
        "0xpyth",
        341_905_794,
        11,
        11,
    );
    let supra_set = ConcreteExecutionSeed4D::new_canonical(
        "Supra",
        "rule",
        "set_price",
        "0xsupra",
        341_905_794,
        12,
        12,
    );
    let cetus_flash = ConcreteExecutionSeed4D::new_canonical(
        "cetus_clmm",
        "pool",
        "flash_swap",
        "0xcetus",
        341_905_794,
        13,
        13,
    );
    let kriya_swap = ConcreteExecutionSeed4D::new_canonical(
        "kriya",
        "spot_dex",
        "swap",
        "0xkriya",
        341_905_794,
        14,
        14,
    );
    let navi_withdraw = ConcreteExecutionSeed4D::new_canonical(
        "navi_prime",
        "lending",
        "withdraw",
        "0xnavi",
        341_905_794,
        15,
        15,
    );

    let missions = vec![
        pyth_migrate,
        pyth_event,
        supra_set,
        cetus_flash,
        kriya_swap,
        navi_withdraw,
    ];
    let pool = [0usize, 1, 2, 3, 4, 5];
    let leontief_priors = vec![
        LeontiefAtlasPrior {
            doc_package_key: "cetus_clmm".to_string(),
            move_package_digest: "0xcetus".to_string(),
            module_fn: "pool::flash_swap".to_string(),
            stage_effort_x: 0.40,
            adjoint_y: 0.35,
            bounded_e1_prior: 0.14,
            spectral_radius_hat: 0.65,
            kappa_cond: 2.0,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        },
        LeontiefAtlasPrior {
            doc_package_key: "kriya".to_string(),
            move_package_digest: "0xkriya".to_string(),
            module_fn: "spot_dex::swap".to_string(),
            stage_effort_x: 0.45,
            adjoint_y: 0.50,
            bounded_e1_prior: 0.20,
            spectral_radius_hat: 0.60,
            kappa_cond: 2.1,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        },
        LeontiefAtlasPrior {
            doc_package_key: "navi_prime".to_string(),
            move_package_digest: "0xnavi".to_string(),
            module_fn: "lending::withdraw".to_string(),
            stage_effort_x: 0.38,
            adjoint_y: 0.40,
            bounded_e1_prior: 0.16,
            spectral_radius_hat: 0.62,
            kappa_cond: 2.2,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        },
    ];
    let mut grounded = HashSet::new();
    // Even if a caller accidentally puts a stub into grounded_keys, stub exclusion must hold!
    grounded.insert(build_grounded_mission_key("Pyth", "migrate", "migrate"));
    grounded.insert(build_grounded_mission_key(
        "cetus_clmm",
        "pool",
        "flash_swap",
    ));
    grounded.insert(build_grounded_mission_key("kriya", "spot_dex", "swap"));
    grounded.insert(build_grounded_mission_key(
        "navi_prime",
        "lending",
        "withdraw",
    ));

    let sel = select_next_adaptive_mission_idx_with_grounding(
        &missions,
        &[("Tier1", pool.as_slice())],
        1,
        None,
        false,
        &PersistedFeedbackState::default(),
        &HashMap::new(),
        &["pyth".to_string(), "supra".to_string()],
        "FOCUSED_EXP_WEIGHTED",
        None,
        &leontief_priors,
        None,
        Some(&grounded),
    );
    assert!(
        matches!(sel.mission_idx, 3..=5),
        "Stub targets (0..=2) must never beat hydrated DeFi targets (3..=5), got idx={}",
        sel.mission_idx
    );
    assert_eq!(
        sel.mission_idx, 4,
        "Highest Leontief prior (kriya::spot_dex::swap) should win"
    );
    assert!(!sel.admin_setup_filtered);
}

#[test]
fn test_pkg68_azure_cloud_target_and_memory_dir_resolution() {
    let prev_cloud = std::env::var_os("SHADOW_CLOUD_TARGET");
    let prev_mem = std::env::var_os("SHADOW_MEMORY_DIR");

    std::env::set_var("SHADOW_CLOUD_TARGET", "azure");
    let cfg = LiveTelemetryConfig::default();
    assert_eq!(cfg.cloud_target, "azure");
    assert_eq!(cfg.gcp_project_vm1, "SHADOW-CONTROL_GROUP");

    std::env::remove_var("SHADOW_MEMORY_DIR");
    let base = PathBuf::from("/srv/shadow/prod/data");
    assert_eq!(resolve_shadow_memory_dir(&base), base.join("memory"));

    let custom_mem = PathBuf::from("/srv/shadow/prod/custom_mem");
    std::env::set_var("SHADOW_MEMORY_DIR", &custom_mem);
    assert_eq!(resolve_shadow_memory_dir(&base), custom_mem);

    match prev_cloud {
        Some(v) => std::env::set_var("SHADOW_CLOUD_TARGET", v),
        None => std::env::remove_var("SHADOW_CLOUD_TARGET"),
    }
    match prev_mem {
        Some(v) => std::env::set_var("SHADOW_MEMORY_DIR", v),
        None => std::env::remove_var("SHADOW_MEMORY_DIR"),
    }
}

#[test]
fn test_pkg68_phase3_util_filter_azure_move_targets_sqlite_wal_and_arrow_reader() {
    // 1. Move-Vector / Util helpers must lose against real DeFi / Oracle targets
    assert!(!is_high_value_defi_or_oracle_target(
        "Switchboard",
        "switchboard::utils",
        "swap_remove"
    ));
    assert!(!is_high_value_defi_or_oracle_target(
        "Pyth",
        "pyth::hot_potato_vector",
        "borrow"
    ));
    assert!(!is_high_value_defi_or_oracle_target(
        "Pyth",
        "pyth::parser",
        "take_u8"
    ));
    assert!(!is_high_value_defi_or_oracle_target(
        "Pyth",
        "pyth::channel",
        "new_real_time"
    ));
    assert!(is_zero_value_migration_or_event_stub(
        "Switchboard",
        "utils",
        "swap_remove"
    ));
    assert!(is_zero_value_migration_or_event_stub(
        "Pyth",
        "hot_potato_vector",
        "borrow"
    ));

    let swap_remove = ConcreteExecutionSeed4D::new_canonical(
        "Switchboard",
        "utils",
        "swap_remove",
        "0xswitch",
        341_905_794,
        1,
        1,
    );
    let hpv_borrow = ConcreteExecutionSeed4D::new_canonical(
        "Pyth",
        "hot_potato_vector",
        "borrow",
        "0xpyth",
        341_905_794,
        2,
        2,
    );
    let real_navi = ConcreteExecutionSeed4D::new_canonical(
        "navi_prime",
        "lending",
        "borrow",
        "0xnavi",
        341_905_794,
        3,
        3,
    );
    let missions = vec![swap_remove, hpv_borrow, real_navi];
    let pool = [0usize, 1, 2];
    let sel = select_next_adaptive_mission_idx_with_grounding(
        &missions,
        &[("Tier1", pool.as_slice())],
        1,
        None,
        false,
        &PersistedFeedbackState::default(),
        &HashMap::new(),
        &["switchboard".to_string(), "pyth".to_string()],
        "FOCUSED_EXP_WEIGHTED",
        None,
        &[],
        None,
        None,
    );
    assert_eq!(
        sel.mission_idx, 2,
        "navi_prime::lending::borrow must beat Move-Vector/Util helpers"
    );

    // 2. Central Azure-first move_targets resolver overrides SHADOW_DATA_ROOT/move_targets
    let tmp = unique_temp_dir("phase3_e2e");
    let custom_targets = tmp.join("ref_move_targets");
    let custom_cetus = custom_targets.join("cetus_clmm");
    std::fs::create_dir_all(&custom_cetus).unwrap();
    std::fs::write(
        custom_cetus.join("Move.toml"),
        "[package]\nname = \"cetus_clmm\"\n",
    )
    .unwrap();
    let wrong_data_root = tmp.join("prod_data_without_targets");
    std::fs::create_dir_all(&wrong_data_root).unwrap();

    let prev_mt = std::env::var_os("SHADOW_MOVE_TARGETS_DIR");
    let prev_dr = std::env::var_os("SHADOW_DATA_ROOT");
    std::env::set_var("SHADOW_DATA_ROOT", &wrong_data_root);
    std::env::set_var("SHADOW_MOVE_TARGETS_DIR", &custom_targets);

    assert_eq!(resolve_move_targets_dir(), custom_targets);
    let resolved_ctx =
        VmExecutionBridge::resolve_target_package_and_snapshot("cetus_clmm", &wrong_data_root);
    assert_eq!(resolved_ctx.package_path, custom_cetus);

    match prev_mt {
        Some(v) => std::env::set_var("SHADOW_MOVE_TARGETS_DIR", v),
        None => std::env::remove_var("SHADOW_MOVE_TARGETS_DIR"),
    }
    match prev_dr {
        Some(v) => std::env::set_var("SHADOW_DATA_ROOT", v),
        None => std::env::remove_var("SHADOW_DATA_ROOT"),
    }

    // 3. SQLite WAL hardening verifies synchronous=NORMAL (1) + wal_autocheckpoint=0
    let wal_db = tmp.join("wal_check.sqlite3");
    let (jm, sync, ckpt) =
        configure_sqlite_wal_connection(&wal_db).expect("WAL PRAGMA configuration must succeed");
    assert_eq!(jm, "wal");
    assert_eq!(sync, 1, "PRAGMA synchronous=NORMAL must report 1");
    assert_eq!(ckpt, 0, "PRAGMA wal_autocheckpoint=0 must report 0");

    // 4. Native Safe-Rust Arrow IPC v2 Stream reader in KuzuHintCache
    let arrow_path = tmp.join("kuzu_l2_w1_w10.arrow");
    let json_path = tmp.join("kuzu_l2_w1_w10_index.json");
    let stream = encode_arrow_ipc_utf8_stream(
        &[
            "target",
            "module",
            "protocol",
            "defect_class",
            "w_predicate",
        ],
        &[vec![
            "lending::borrow",
            "navi_prime::lending",
            "navi_prime",
            "oracle_staleness_window",
            "W4:missing_freshness_check",
        ]],
    );
    let parsed_tbl = parse_arrow_ipc_string_table(&stream).expect("Arrow IPC stream must parse");
    assert_eq!(parsed_tbl.rows.len(), 1);
    std::fs::write(&arrow_path, &stream).unwrap();

    let router = StorageRouter::new(StorageRouterConfig {
        isolated_mode: true,
        ipc_dir: Some(tmp.clone()),
        ..Default::default()
    });
    let mut cache = KuzuHintCache::new(json_path).with_arrow_path(arrow_path);
    let res = cache.lookup_w1_w10_hints(&router, "lending", "borrow");
    assert_eq!(res.outcome, KuzuReadOutcome::FreshIndex);
    assert!(
        res.source_detail.starts_with("shm_arrow:"),
        "expected shm_arrow source detail, got {}",
        res.source_detail
    );
    assert!(res
        .hints
        .iter()
        .any(|h| h.contains("W4:missing_freshness_check")));

    let _ = std::fs::remove_dir_all(&tmp);
}
