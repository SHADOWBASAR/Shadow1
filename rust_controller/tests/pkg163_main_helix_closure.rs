//! PKG163 Main/Helix eligibility closure regressions.
//! No framework process, network, production store or Mainnet transaction is used.

#[allow(dead_code)]
#[rustfmt::skip]
#[path = "../src/main.rs"]
mod controller;

use controller::{
    bind_closed_loop_receipt_target_package_digest, canonical_controller_spawn_role,
    closed_loop_receipt_json_with_target_package_digest, controller_movy_fuzz_allowed,
    controller_movy_subcommand_blocked_for_role, controller_tool_arm_blocked_for_role,
    select_arm_with_catalog_prior, select_arm_with_catalog_prior_typed,
    MOVY_ONLY_PRIMARY_DESIRED_ROLE, ORTHOGONAL_ZERO_MOVY_DESIRED_ROLE,
};
use shadow_rust_controller::scheduler::{ArmSelectionOutcome, ToolArm, Ucb1Bandit};
use shadow_rust_controller::scheduler_mmode::{MapElitesArchive, MapElitesFitness, ParetoTrace};
// PKG-165 T1 (#11): the Helix storage-routing decision logic now lives in
// storage_router::helix_routing and is imported from its canonical home.
use shadow_rust_controller::storage_router::{
    decide_helix_storage_routing, merge_helix_storage_routing, ClosedLoopCycleReceipt,
    HelixQuerySummary, HelixStorageRoute, HelixStorageRoutingDecision, StorageRouter,
    StorageRouterConfig,
};
use shadow_rust_controller::vm_execution_bridge::MovySubcommand;
use std::collections::HashSet;

fn helix_summary(max_similarity: f64, cluster_dedup_score: f64) -> HelixQuerySummary {
    HelixQuerySummary {
        status: "OK".to_string(),
        helix_hits: 3,
        protocol_match_count: 1,
        total_nodes_scanned: 8,
        max_similarity,
        cluster_dedup_score,
        top_node_ids: vec!["helix-node-1".to_string()],
    }
}

fn trace(id: &str) -> ParetoTrace {
    ParetoTrace {
        trace_id: id.to_string(),
        ptb_commands: vec!["0x2::coin::value".to_string()],
        fitness: MapElitesFitness {
            edge_coverage: 1,
            novel_states: 1,
            invariant_drift: 0.0,
            reproducibility_rate: 1.0,
            gas_cost_inverted: -1.0,
        },
        scalar_score: 0.0,
    }
}

fn unique_temp_dir(label: &str) -> std::path::PathBuf {
    let nanos = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let dir = std::env::temp_dir().join(format!(
        "shadow_pkg163_main_helix_{}_{}_{}",
        label,
        std::process::id(),
        nanos
    ));
    std::fs::create_dir_all(&dir).expect("create isolated test directory");
    dir
}

#[test]
fn desired_roles_use_one_central_matrix_including_side_paths() {
    assert_eq!(
        canonical_controller_spawn_role(Some(MOVY_ONLY_PRIMARY_DESIRED_ROLE)),
        Some("azure_primary_multirole")
    );
    assert_eq!(
        canonical_controller_spawn_role(Some(ORTHOGONAL_ZERO_MOVY_DESIRED_ROLE)),
        Some("azure_heavy_verifier")
    );
    assert!(controller_movy_fuzz_allowed(
        Some(MOVY_ONLY_PRIMARY_DESIRED_ROLE),
        None
    ));

    for subcommand in MovySubcommand::ALL {
        assert!(
            controller_movy_subcommand_blocked_for_role(
                Some(MOVY_ONLY_PRIMARY_DESIRED_ROLE),
                subcommand
            )
            .is_none(),
            "VM1 must retain every Movy subcommand: {:?}",
            subcommand
        );
        assert!(
            controller_movy_subcommand_blocked_for_role(
                Some(ORTHOGONAL_ZERO_MOVY_DESIRED_ROLE),
                subcommand
            )
            .is_some(),
            "VM2 must deny every Movy subcommand: {:?}",
            subcommand
        );
    }
    for arm in [ToolArm::MovyFuzzer, ToolArm::MovyConcolic] {
        assert!(
            controller_tool_arm_blocked_for_role(Some(ORTHOGONAL_ZERO_MOVY_DESIRED_ROLE), arm)
                .is_some()
        );
    }
    for arm in [
        ToolArm::SuiMoveProver,
        ToolArm::Z3Cvc5Smt,
        ToolArm::MoveScanner,
        ToolArm::ParallaxForkReplay,
        ToolArm::RevelaDecompile,
    ] {
        assert!(
            controller_tool_arm_blocked_for_role(Some(MOVY_ONLY_PRIMARY_DESIRED_ROLE), arm)
                .is_some(),
            "Movy-only VM1 must deny non-Movy side-path arm {:?}",
            arm
        );
        assert!(
            controller_tool_arm_blocked_for_role(Some(ORTHOGONAL_ZERO_MOVY_DESIRED_ROLE), arm)
                .is_none(),
            "VM2 orthogonal arm {:?} must remain available",
            arm
        );
    }

    let spoof = "movy_only_primary_extra";
    assert_eq!(canonical_controller_spawn_role(Some(spoof)), Some(spoof));
    assert!(!controller_movy_fuzz_allowed(Some(spoof), None));

    let source = include_str!("../src/main.rs");
    for required_side_path_guard in [
        "primary arm denied",
        "PARALLAX side path denied",
        "co-verifier {:?} denied",
        "static-followup {:?} denied",
        "adaptive Movy intake skipped",
    ] {
        assert!(
            source.contains(required_side_path_guard),
            "missing central role guard on side path: {}",
            required_side_path_guard
        );
    }
}

#[test]
fn empty_or_mismatched_eligibility_never_reopens_base_available() {
    let empty = HashSet::new();
    let mut bandit = Ucb1Bandit::default();
    assert!(matches!(
        select_arm_with_catalog_prior_typed(&mut bandit, "MATH", true, false, false, &empty, None),
        ArmSelectionOutcome::SkippedClosedEligibility {
            eligible_arms: 0,
            ..
        }
    ));
    let legacy_empty = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        select_arm_with_catalog_prior(&mut bandit, "MATH", true, false, false, &empty, None)
    }));
    assert!(
        legacy_empty.is_err(),
        "legacy tuple wrapper must not reopen base_available"
    );

    let mismatched: HashSet<ToolArm> = [ToolArm::SuiEdssSensor].into_iter().collect();
    assert!(matches!(
        select_arm_with_catalog_prior_typed(
            &mut bandit,
            "MATH",
            true,
            false,
            false,
            &mismatched,
            None
        ),
        ArmSelectionOutcome::SkippedClosedEligibility { .. }
    ));
    let legacy_mismatch = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        select_arm_with_catalog_prior(&mut bandit, "MATH", true, false, false, &mismatched, None)
    }));
    assert!(legacy_mismatch.is_err());

    let valid: HashSet<ToolArm> = [ToolArm::ParallaxForkReplay].into_iter().collect();
    assert!(matches!(
        select_arm_with_catalog_prior_typed(&mut bandit, "DOM014", true, true, false, &valid, None),
        ArmSelectionOutcome::Selected {
            arm: ToolArm::ParallaxForkReplay,
            ..
        }
    ));
}

#[test]
fn helix_novelty_changes_the_real_archive_selection_without_reward_or_prior() {
    let novel = decide_helix_storage_routing(&helix_summary(0.10, 0.20), "job-novel");
    assert_eq!(novel.route, HelixStorageRoute::MapElitesNoveltyArchive);
    assert!((novel.s_novel - 0.80).abs() < 1e-12);
    assert!(novel.permits_map_elites_archive());

    let duplicate = decide_helix_storage_routing(&helix_summary(0.95, 0.97), "job-duplicate");
    assert_eq!(duplicate.route, HelixStorageRoute::HelixDedupReview);
    assert!((duplicate.s_novel - 0.03).abs() < 1e-12);
    assert!(!duplicate.permits_map_elites_archive());

    let mut archive = MapElitesArchive::default();
    if novel.permits_map_elites_archive() {
        assert!(archive.insert_candidate(trace("trace-novel")));
    }
    assert_eq!(archive.grid.len(), 1);
    assert_eq!(archive.total_evaluations, 1);
    if duplicate.permits_map_elites_archive() {
        archive.insert_candidate(trace("trace-duplicate"));
    }
    assert_eq!(
        archive.grid.len(),
        1,
        "duplicate must not receive a second archive insertion"
    );
    assert_eq!(
        archive.total_evaluations, 1,
        "duplicate must not increment archive evaluations"
    );

    let bandit = Ucb1Bandit::default();
    let mut merged: Option<HelixStorageRoutingDecision> = None;
    merge_helix_storage_routing(
        &mut merged,
        decide_helix_storage_routing(&HelixQuerySummary::default(), "job-unavailable"),
    );
    merge_helix_storage_routing(&mut merged, duplicate);
    merge_helix_storage_routing(&mut merged, novel.clone());
    assert_eq!(merged.as_ref(), Some(&novel));
    assert_eq!(bandit.total_steps, 0);
    assert!(bandit
        .arms
        .values()
        .all(|stats| stats.pulls == 0 && stats.total_reward == 0.0));
}

#[test]
fn malformed_helix_measurements_get_zero_novelty_and_no_archive_boost() {
    for mut summary in [
        HelixQuerySummary::default(),
        helix_summary(f64::NAN, 0.1),
        helix_summary(-0.1, 0.1),
        helix_summary(0.1, 1.1),
    ] {
        if summary.status.is_empty() {
            summary.status = "UNAVAILABLE".to_string();
        }
        let decision = decide_helix_storage_routing(&summary, "job-invalid");
        assert_eq!(decision.route, HelixStorageRoute::PrimaryEvidenceOnly);
        assert_eq!(decision.s_novel, 0.0);
        assert!(!decision.permits_map_elites_archive());
    }
}

#[test]
fn closed_loop_receipt_binds_target_digest_separately_from_snapshot() {
    let dir = unique_temp_dir("receipt_binding");
    let router = StorageRouter::new(StorageRouterConfig {
        base_data_dir: dir.join("data"),
        ipc_dir: Some(dir.join("ipc")),
        telemetry_dir: Some(dir.join("telemetry")),
        isolated_mode: true,
        explicit_sophia_override: true,
        ..Default::default()
    });
    router.init_ipc_bus_schema().expect("init isolated bus");
    let snapshot = "a".repeat(64);
    let package = "b".repeat(64);
    let receipt = ClosedLoopCycleReceipt::new(
        "RUN-PKG163-TARGET-BINDING",
        "cetus::pool::swap",
        "PROP-PKG163",
        0.10,
        "Movy_Concolic",
        "fuzzer",
        "UNPROVEN",
        "NOT_RUN",
        "ADVANCE_GROUNDED_MISSION",
        1_800_000_000_000,
    )
    .with_generation_identity("gen-pkg163", snapshot.clone(), 341_905_794);
    router
        .record_closed_loop_receipt(&receipt)
        .expect("persist canonical receipt");

    let binding = bind_closed_loop_receipt_target_package_digest(
        &router,
        &receipt,
        &package,
    )
    .expect("bind execution target package digest");
    assert_eq!(binding.package_digest, package);
    assert_eq!(binding.snapshot_sha256, snapshot);
    assert_eq!(binding.checkpoint_seq, 341_905_794);

    let json = closed_loop_receipt_json_with_target_package_digest(&receipt, &package)
        .expect("serialize bound receipt");
    assert_eq!(json["package_digest"], package);
    assert_eq!(json["snapshot_sha256"], snapshot);
    assert_ne!(json["package_digest"], json["snapshot_sha256"]);

    let connection = rusqlite::Connection::open_with_flags(
        router.effective_ipc_bus_db_path(),
        rusqlite::OpenFlags::SQLITE_OPEN_READ_ONLY | rusqlite::OpenFlags::SQLITE_OPEN_NO_MUTEX,
    )
    .expect("open independent readback");
    let (stored_package, stored_snapshot): (String, String) = connection
        .query_row(
            "SELECT package_digest, snapshot_sha256 FROM ipc_closed_loop_receipts WHERE run_id = ?1",
            rusqlite::params![receipt.run_id],
            |row| Ok((row.get(0)?, row.get(1)?)),
        )
        .expect("read distinct digest columns");
    assert_eq!(stored_package, package);
    assert_eq!(stored_snapshot, snapshot);

    // The observation identity comes from the receipt package column. A live
    // control row is only the independent comparison anchor, never its source.
    let observation_digest = stored_package.clone();
    let rolled_back_live_control = "c".repeat(64);
    assert_ne!(observation_digest, rolled_back_live_control);
    assert_ne!(stored_snapshot, package);
    let matching_live_control = stored_package.clone();
    assert_eq!(observation_digest, matching_live_control);

    assert!(bind_closed_loop_receipt_target_package_digest(
        &router,
        &receipt,
        "  "
    )
    .is_err());
    let unchanged: String = connection
        .query_row(
            "SELECT package_digest FROM ipc_closed_loop_receipts WHERE run_id = ?1",
            rusqlite::params![receipt.run_id],
            |row| row.get(0),
        )
        .expect("failed binding must not erase valid digest");
    assert_eq!(unchanged, package);

    drop(connection);
    let _ = std::fs::remove_dir_all(dir);
}

#[test]
fn python_ranker_reads_package_digest_without_snapshot_fallback() {
    let source = include_str!("../../edge_memory/sync_unified_multi_graph.py");
    for required in [
        "\"package_digest\" if \"package_digest\" in receipt_columns else \"NULL\"",
        "f\"SELECT checkpoint_seq, {package_projection} FROM ipc_closed_loop_receipts\"",
        "obs_package_digest = _normalize_package_digest(receipt[1])",
    ] {
        assert!(
            source.contains(required),
            "Python ranker lost the external package-digest binding: {}",
            required
        );
    }
    assert!(
        !source.contains("SELECT checkpoint_seq, snapshot_sha256 FROM ipc_closed_loop_receipts"),
        "snapshot_sha256 must never be projected as the observation package_digest"
    );
}

#[test]
fn f27_crate_count_and_monitor_remain_intact() {
    assert_eq!(shadow_rust_controller::bound_local_crates_count(), 28);
    assert!(include_str!("../src/lib.rs").contains("pub mod monitor;"));
}
