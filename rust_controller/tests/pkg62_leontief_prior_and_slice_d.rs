use shadow_rust_controller::bandit_policy::LeontiefAtlasPrior;
use shadow_rust_controller::mission_filter::{
    encode_leontief_atlas_priors_sbf, load_leontief_atlas_priors, lookup_bounded_leontief_e1_prior,
    match_leontief_prior_for_seed_with_fn, normalize_leontief_doc_key, to_leontief_prior_snapshot,
};
use shadow_rust_controller::search_planner::SearchPlanner;
use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;
use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;
use std::path::PathBuf;

fn unique_temp_dir(tag: &str) -> PathBuf {
    let nanos = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let dir = std::env::temp_dir().join(format!(
        "shadow_pkg62_{}_{}_{}",
        tag,
        std::process::id(),
        nanos
    ));
    std::fs::create_dir_all(&dir).expect("create temp dir");
    dir
}

fn sample_live_sbf_priors() -> Vec<LeontiefAtlasPrior> {
    vec![
        LeontiefAtlasPrior {
            doc_package_key: "cetus-clmm".to_string(),
            move_package_digest:
                "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb".to_string(),
            module_fn: "pool::swap".to_string(),
            stage_effort_x: 0.288506,
            adjoint_y: 1.113586,
            bounded_e1_prior: 0.196528,
            spectral_radius_hat: 0.102,
            kappa_cond: 1.2272,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        },
        LeontiefAtlasPrior {
            doc_package_key: "deepbook-v3".to_string(),
            move_package_digest:
                "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809".to_string(),
            module_fn: "pool::borrow_flashloan_base".to_string(),
            stage_effort_x: 0.279145,
            adjoint_y: 1.113586,
            bounded_e1_prior: 0.2000,
            spectral_radius_hat: 0.102,
            kappa_cond: 1.2272,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        },
        LeontiefAtlasPrior {
            doc_package_key: "suilend".to_string(),
            move_package_digest:
                "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf".to_string(),
            module_fn: "lending_market::borrow_request".to_string(),
            stage_effort_x: 0.279008,
            adjoint_y: 1.113586,
            bounded_e1_prior: 0.19692,
            spectral_radius_hat: 0.102,
            kappa_cond: 1.2272,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        },
        LeontiefAtlasPrior {
            doc_package_key: "scallop".to_string(),
            move_package_digest:
                "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf".to_string(),
            module_fn: "borrow::borrow".to_string(),
            stage_effort_x: 0.279003,
            adjoint_y: 1.113586,
            bounded_e1_prior: 0.195698,
            spectral_radius_hat: 0.102,
            kappa_cond: 1.2272,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        },
        LeontiefAtlasPrior {
            doc_package_key: "navi-prime".to_string(),
            move_package_digest:
                "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca".to_string(),
            module_fn: "incentive_v2::entry_borrow".to_string(),
            stage_effort_x: 0.303735,
            adjoint_y: 1.113586,
            bounded_e1_prior: 0.195152,
            spectral_radius_hat: 0.102,
            kappa_cond: 1.2272,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        },
    ]
}

#[test]
fn test_pkg62_protocol_level_sbf_leontief_prior_for_cetus_and_deepbook() {
    let tmp_ipc = unique_temp_dir("sbf_prior");
    let priors = sample_live_sbf_priors();
    let sbf_bytes = encode_leontief_atlas_priors_sbf(&priors, &[0x42u8; 32], 341_905_794, 1);
    std::fs::write(tmp_ipc.join("leontief_atlas_priors.sbf"), sbf_bytes).expect("write sbf");

    let loaded = load_leontief_atlas_priors(&tmp_ipc);
    assert_eq!(loaded.len(), 5, "all 5 valid SBF priors must load");

    // 1. Cetus::clmm_math::get_next_sqrt_price_a_up (SBF only has cetus-clmm::pool::swap)
    let cetus_seed = ConcreteExecutionSeed4D::new_canonical(
        "Cetus",
        "clmm_math",
        "get_next_sqrt_price_a_up",
        "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        341_905_794,
        1,
        0,
    );
    let cetus_prior = lookup_bounded_leontief_e1_prior(&loaded, &cetus_seed, 0);
    assert!(
        cetus_prior > 0.19,
        "Cetus::clmm_math::get_next_sqrt_price_a_up must receive SBF protocol prior > 0.19, got {cetus_prior}"
    );
    assert!((cetus_prior - 0.196528).abs() < 1e-6);

    // Even with an empty or different package digest, protocol-level fallback resolves cetus-clmm
    let cetus_seed_alt_digest = ConcreteExecutionSeed4D::new_canonical(
        "Cetus",
        "clmm_math",
        "get_next_sqrt_price_a_up",
        "",
        341_905_794,
        1,
        0,
    );
    let cetus_alt_prior = lookup_bounded_leontief_e1_prior(&loaded, &cetus_seed_alt_digest, 0);
    assert!(
        (cetus_alt_prior - 0.196528).abs() < 1e-6,
        "protocol-level fallback must work even without exact digest, got {cetus_alt_prior}"
    );

    let cetus_snap = to_leontief_prior_snapshot(
        match_leontief_prior_for_seed_with_fn(&loaded, &cetus_seed)
            .expect("cetus seed must match SBF prior"),
    );
    assert_eq!(cetus_snap.doc_package_key, "cetus-clmm");
    let (cetus_cfg, cetus_eff_0, _) = SearchPlanner::evaluate_atlas_leontief_mission_prior(
        "cetus_clmm_math",
        &cetus_snap.doc_package_key,
        &cetus_seed.package_digest,
        cetus_snap.stage_effort_x,
        cetus_snap.adjoint_y,
        cetus_snap.bounded_e1_prior,
        0,
        0,
    );
    assert_eq!(cetus_cfg.doc_package_key, "cetus-clmm");
    assert!(
        cetus_eff_0 > 0.19,
        "visits=0 atlas_eff_prior must be > 0.19, got {cetus_eff_0}"
    );

    // 2. DeepBook_v3::balance_manager::mint_deposit_cap (SBF has deepbook-v3::pool::borrow_flashloan_base)
    assert_eq!(normalize_leontief_doc_key("DeepBook_v3"), "deepbook-v3");
    let deepbook_seed = ConcreteExecutionSeed4D::new_canonical(
        "DeepBook_v3",
        "balance_manager",
        "mint_deposit_cap",
        "0xdead0000_different_version",
        341_905_794,
        2,
        0,
    );
    let deepbook_prior = lookup_bounded_leontief_e1_prior(&loaded, &deepbook_seed, 0);
    assert!(
        deepbook_prior > 0.19,
        "DeepBook_v3::balance_manager::mint_deposit_cap must receive SBF prior > 0.19, got {deepbook_prior}"
    );
    assert!((deepbook_prior - 0.2000).abs() < 1e-6);

    let deepbook_matched = match_leontief_prior_for_seed_with_fn(&loaded, &deepbook_seed)
        .expect("DeepBook_v3 seed must match deepbook-v3");
    assert_eq!(deepbook_matched.doc_package_key, "deepbook-v3");

    // 3. Suilend, Scallop, NAVI_Prime non-representative functions also receive > 0.19
    for (proto, module, func, expected_min) in [
        ("Suilend", "obligation", "liquidate", 0.196),
        ("Scallop_Protocol", "mint", "mint_s_coin", 0.195),
        ("NAVI_Prime", "lending", "flash_loan_with_ctx", 0.195),
    ] {
        let s = ConcreteExecutionSeed4D::new_canonical(proto, module, func, "", 341_905_794, 3, 0);
        let p = lookup_bounded_leontief_e1_prior(&loaded, &s, 0);
        assert!(
            p >= expected_min,
            "{proto}::{module}::{func} expected prior >= {expected_min}, got {p}"
        );
    }

    // 4. Function-specific SBF entry takes precedence over protocol-level representative
    let mut with_fn_override = loaded.clone();
    with_fn_override.push(LeontiefAtlasPrior {
        doc_package_key: "cetus-clmm".to_string(),
        move_package_digest: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
            .to_string(),
        module_fn: "clmm_math::get_next_sqrt_price_a_up".to_string(),
        stage_effort_x: 0.31,
        adjoint_y: 1.15,
        bounded_e1_prior: 0.1995,
        spectral_radius_hat: 0.102,
        kappa_cond: 1.2272,
        truncated: false,
        imported_at_unix: 0,
        describes_code_at_cp: 0,
        modeled_effect_lag_ticks: 0,
        ..Default::default()
    });
    let specific_prior = lookup_bounded_leontief_e1_prior(&with_fn_override, &cetus_seed, 0);
    assert!(
        (specific_prior - 0.1995).abs() < 1e-6,
        "function-specific entry must take precedence over protocol fallback, got {specific_prior}"
    );

    // 5. Unknown protocol fails closed to 0.0
    let unknown_seed = ConcreteExecutionSeed4D::new_canonical(
        "UnregisteredProto",
        "vault",
        "withdraw",
        "0x00001234",
        341_905_794,
        4,
        0,
    );
    assert_eq!(
        lookup_bounded_leontief_e1_prior(&loaded, &unknown_seed, 0),
        0.0
    );

    let _ = std::fs::remove_dir_all(&tmp_ipc);
}

#[tokio::test]
async fn test_pkg62_parallel_slice_d_avoids_exit_101_panic() {
    let base = unique_temp_dir("slice_d");
    let db_path = base.join("movy_analysis.sqlite3");

    // 1. Manifest-less monorepo root with no .mv files must cleanly skip (never exit=101)
    let empty_repo = base.join("empty_monorepo");
    std::fs::create_dir_all(&empty_repo).expect("create empty repo");
    assert!(VmExecutionBridge::resolve_move_package_root_with_manifest(&empty_repo).is_none());

    let direct_export = VmExecutionBridge::run_movy_analysis_export_repo_info(
        &empty_repo,
        &VmExecutionBridge::format_sqlite_rwc_url(&db_path),
    )
    .await
    .expect("export repo info must not io-error");
    assert_ne!(
        direct_export.exit_code, 101,
        "manifest-less repo must never trigger movy panic exit=101"
    );
    assert!(direct_export.stderr.contains("NoMoveManifestFound"));

    for iter in [5u64, 6u64] {
        let out = VmExecutionBridge::run_parallel_slice_d_repo_export_or_revela(
            &empty_repo,
            &db_path,
            iter,
        )
        .await;
        assert_ne!(
            out.exit_code, 101,
            "Parallel Slice D iter={iter} must never exit=101"
        );
        assert_eq!(out.exit_code, 0);
        assert!(out.skipped, "empty repo should report structured skip");
        assert!(out.skip_reason.is_some());
    }

    // 2. Corrupt/non-Move .mv file must be filtered out by discover_move_bytecode_files (no BAD_MAGIC exit=101)
    let bad_mv_repo = base.join("bad_mv_repo");
    let bad_mv_dir = bad_mv_repo
        .join("build")
        .join("pkg")
        .join("bytecode_modules");
    std::fs::create_dir_all(&bad_mv_dir).expect("create bad mv dir");
    let bad_mv_file = bad_mv_dir.join("corrupt.mv");
    std::fs::write(&bad_mv_file, b"NOT_VALID_MOVE_MAGIC_BYTES").expect("write bad mv");

    assert!(
        VmExecutionBridge::discover_move_bytecode_files(&bad_mv_repo).is_empty(),
        "invalid-magic .mv files must never be returned by discover_move_bytecode_files"
    );
    let revela_bad_file = VmExecutionBridge::decompile_bytecode_revela(&bad_mv_file)
        .await
        .expect("revela on bad file must not io-error");
    assert_ne!(
        revela_bad_file.exit_code, 101,
        "revela on invalid-magic .mv file must not exit=101"
    );

    let out_bad_mv =
        VmExecutionBridge::run_parallel_slice_d_repo_export_or_revela(&bad_mv_repo, &db_path, 5)
            .await;
    assert_ne!(out_bad_mv.exit_code, 101);
    assert_eq!(out_bad_mv.exit_code, 0);
    assert!(out_bad_mv.skipped);

    // 3. Monorepo nested Move.toml resolution (e.g. deepbookv3/packages/deepbook/Move.toml)
    let monorepo = base.join("deepbookv3");
    let nested_pkg = monorepo.join("packages").join("deepbook");
    std::fs::create_dir_all(&nested_pkg).expect("create nested pkg");
    std::fs::write(
        nested_pkg.join("Move.toml"),
        "[package]\nname = \"deepbook\"\nedition = \"2024.beta\"\n",
    )
    .expect("write Move.toml");

    let resolved = VmExecutionBridge::resolve_move_package_root_with_manifest(&monorepo)
        .expect("nested Move.toml must be resolved");
    assert_eq!(resolved, nested_pkg);

    // 4. SQLite URL formatting must always be absolute with forward slashes and ?mode=rwc
    let sql_url = VmExecutionBridge::format_sqlite_rwc_url(&db_path);
    assert!(
        sql_url.starts_with("sqlite:///"),
        "unexpected sqlite url: {sql_url}"
    );
    assert!(
        sql_url.ends_with("?mode=rwc"),
        "missing mode=rwc: {sql_url}"
    );
    assert!(
        !sql_url.contains('\\'),
        "sqlite url must not contain backslashes: {sql_url}"
    );

    let _ = std::fs::remove_dir_all(&base);
}

#[test]
fn test_pkg62_bound_local_crates_count_preserved_28() {
    assert_eq!(
        shadow_rust_controller::bound_local_crates_count(),
        28,
        "F-27/F-28 invariant: all 28 local crates must remain bound"
    );
}
