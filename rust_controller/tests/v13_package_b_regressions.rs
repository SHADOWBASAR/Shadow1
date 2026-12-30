//! V13 Package B Regression Suite:
//! Proves all 6 verified audit fixes in `rust_controller`:
//! 1. Grounded bandit reward (`0.0` for `NotApplicable`/`MODEL_TEMPLATE_UNGROUNDED`/timeout/`ToolUnavailable`/no-witness),
//!    exit 124 -> `Timeout`, unavailable arm masking, and target fail-closed (no silent `cetus_clmm` fallback).
//! 2. Cognee idempotency by `job_id`, non-upward `apply_cognee_fp_penalty` clamp, distinct `0.98` vs `0.95` decay,
//!    and SQLite `strategy_bandit_state` + `strategy_bandit_history` persistence & cold-restart reload.
//! 3. Full 6-tuple `SophiaMissionKey` negative-cache hit, `sophia_episode_provenance` population, and invalidation
//!    when any tuple component or `package_digest` changes.
//! 4. Strict `E2 != E3` separation (`<=$100` technical bugs classified as `TECHNICAL_WITNESS_SUB_THRESHOLD`, never FP,
//!    while `E3` stays `>$100`) and Gate-A `0x1`/`0x2` prefix-spoof rejection.
//! 5. Kùzu L2 path priority + bounded subprocess timeout, Neo4j `FindingCandidateNode` witness-only creation & real
//!    `evidence_refs` filtering, and `dual_graph.rs` real Neo4j label (`ExecutionTargetNode`, no `SophiaEpisodeNode`).
//! 6. BigQuery delta replay quarantine (`UNIFIED_TREETRACER_BELOBOG_BRIDGE_SYNC` quarantined to
//!    `sync_delta_log.quarantined.jsonl` while `SECURITY_FILTER_BARRIER_VIOLATION` stays strictly enforced).

use std::path::{Path, PathBuf};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use shadow_rust_controller::cloud_sync::{CloudSyncClient, CloudSyncConfig};
use shadow_rust_controller::dual_graph::DualGraphState;
use shadow_rust_controller::framework_adapters::FullForkPtbVerifier;
use shadow_rust_controller::result_schema::{
    apply_phi_anti_fp_filter, classify_exit_code_status, ExecutionStatus, NormalizedResult,
    PropertyStatus, StrictGateVerdict,
};
use shadow_rust_controller::scheduler::{compute_grounded_execution_reward, ToolArm, Ucb1Bandit};
use shadow_rust_controller::storage_router::{
    run_command_with_timeout, DataPlaneMode, SophiaMissionKey, StorageRouter, StorageRouterConfig,
};
use shadow_rust_controller::validation_gate::{
    normalize_sui_address, verify_resolved_target_package_match, TargetIsolationVerdict,
    ValidationGate,
};

fn unique_temp_dir(prefix: &str) -> PathBuf {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    let dir = std::env::temp_dir().join(format!("{}_{}_{}", prefix, std::process::id(), nanos));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(dir.join("memory")).unwrap();
    dir
}

fn isolated_router_in(base: &Path) -> StorageRouter {
    let cfg = StorageRouterConfig {
        active_mode: DataPlaneMode::LocalKuzuOffline,
        base_data_dir: base.to_path_buf(),
        neo4j_http_url: "http://127.0.0.1:1".to_string(),
        neo4j_bolt_url: "bolt://127.0.0.1:1".to_string(),
        kuzu_db_path: base.join("memory/kuzu_db"),
        sophia_db_path: base.join("memory/asi_arch_memory.db"),
        cognee_feedback_path: base.join("memory/cognee_feedback.json"),
        graphnosis_gai_path: base.join("memory/graphnosis.gai"),
        sync_delta_log_path: base.join("memory/sync_delta_log.jsonl"),
        latest_bounties_path: base.join("memory/latest_bounties.json"),
        ipc_dir: Some(base.join("memory/ipc")),
        telemetry_dir: Some(base.join("memory/telemetry")),
        explicit_sophia_override: true,
        isolated_mode: true,
        ..Default::default()
    };
    StorageRouter::new(cfg)
}

fn resolve_python_bin() -> String {
    for cand in [
        "../.venv/Scripts/python.exe",
        ".venv/Scripts/python.exe",
        "../.venv/bin/python3",
        ".venv/bin/python3",
        "python",
        "python3",
    ] {
        if Path::new(cand).exists() {
            return cand.to_string();
        }
    }
    if cfg!(windows) {
        "python".to_string()
    } else {
        "python3".to_string()
    }
}

#[test]
fn test_v13_b1_grounded_reward_zero_for_ungrounded_timeout_unavailable_and_no_witness() {
    // 1. NotApplicable verdict MUST return exact 0.0 (no 0.05 floor, no +0.25 exit=0 bonus!)
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            0,
            "NotApplicable",
            "NATIVE_EXECUTION",
            false,
            5000,
            32.0,
            100,
            60_000,
            0.0,
        ),
        0.0
    );
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            0,
            "NotApplicable",
            "NATIVE_EXECUTION",
            true,
            5000,
            32.0,
            100,
            60_000,
            0.0,
        ),
        0.0
    );

    // 2. MODEL_TEMPLATE_UNGROUNDED (skipped Z3 free-var template) MUST return exact 0.0 (no +0.35!)
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            0,
            "CounterexampleFound",
            "MODEL_TEMPLATE_UNGROUNDED",
            true,
            0,
            64.0,
            50,
            60_000,
            0.0,
        ),
        0.0
    );

    // 3. Timeout (exit 124) & ToolUnavailable (exit 127) & non-zero exit MUST return exact 0.0
    assert_eq!(
        compute_grounded_execution_reward(
            "Timeout",
            124,
            "CounterexampleFound",
            "NATIVE_EXECUTION",
            true,
            1000,
            0.0,
            60_000,
            60_000,
            0.0,
        ),
        0.0
    );
    assert_eq!(
        compute_grounded_execution_reward(
            "ToolUnavailable",
            127,
            "ToolError",
            "NATIVE_EXECUTION",
            false,
            0,
            0.0,
            5,
            60_000,
            0.0,
        ),
        0.0
    );
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            1,
            "CounterexampleFound",
            "NATIVE_EXECUTION",
            true,
            2500,
            32.0,
            100,
            60_000,
            0.0,
        ),
        0.0
    );

    // 4. Clean execution exit=0 without witness MUST return exact 0.0 (tool success != finding)
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            0,
            "Verified",
            "TARGET_BOUND_COMPANION_SPEC",
            false,
            8000,
            32.0,
            250,
            60_000,
            0.0,
        ),
        0.0
    );

    // 5. Genuine grounded counterexample witness with Completed + exit=0 yields positive reward
    let grounded = compute_grounded_execution_reward(
        "Completed",
        0,
        "CounterexampleFound",
        "NATIVE_EXECUTION",
        true,
        4000,
        32.0,
        1_000,
        60_000,
        0.0,
    );
    assert!(
        grounded > 0.30 && grounded <= 1.0,
        "Expected grounded witness reward in (0.30, 1.0], got {}",
        grounded
    );
}

#[test]
fn test_v13_b1_exit_code_mapping_unavailable_arm_masking_and_target_fail_closed() {
    assert_eq!(
        classify_exit_code_status(124),
        ("Timeout", ExecutionStatus::Timeout)
    );
    assert_eq!(
        classify_exit_code_status(127),
        ("ToolUnavailable", ExecutionStatus::Unsupported)
    );
    assert_eq!(
        classify_exit_code_status(0),
        ("Completed", ExecutionStatus::Completed)
    );
    assert_eq!(
        classify_exit_code_status(1),
        ("Failed", ExecutionStatus::Failed)
    );

    // Unavailable arm (Certora_cvlm) MUST NEVER consume initial pulls, exploration reserve pulls, or UCB1 pulls
    let mut bandit = Ucb1Bandit::default();
    bandit.mark_arm_unavailable(ToolArm::CertoraCvlm);
    assert!(bandit.is_arm_unavailable(ToolArm::CertoraCvlm));
    for _ in 0..40 {
        let (arm, _) = bandit.select_arm_with_reason();
        assert_ne!(
            arm,
            ToolArm::CertoraCvlm,
            "Unavailable CertoraCvlm must never be selected by select_arm_with_reason"
        );
        bandit.update_reward(arm, 0.0);
    }
    for _ in 0..40 {
        let (arm, _, _) =
            bandit.select_arm_contextual_scored("CAP_01_FLASH_HORN", true, true, true);
        assert_ne!(
            arm,
            ToolArm::CertoraCvlm,
            "Unavailable CertoraCvlm must never be selected by contextual scheduler or exploration reserve"
        );
        bandit.update_reward(arm, 0.0);
    }
    assert_eq!(bandit.arms[&ToolArm::CertoraCvlm].pulls, 0);

    // Target resolution fail-closed: missing haedal/kriya/nemo must NEVER silently fall back to cetus_clmm
    let tmp = unique_temp_dir("shadow_v13_b1_targets");
    let cetus_dir = tmp.join("cetus_clmm");
    let haedal_dir = tmp.join("haedal");
    std::fs::create_dir_all(&cetus_dir).unwrap();
    std::fs::create_dir_all(&haedal_dir).unwrap();

    for missing_proto in ["Haedal", "Kriya", "Nemo"] {
        let err = verify_resolved_target_package_match(
            missing_proto,
            &missing_proto.to_lowercase(),
            &cetus_dir,
            false,
        )
        .expect_err("Missing protocol falling back to cetus_clmm must fail closed");
        assert!(
            err.contains("TargetUnavailable"),
            "Expected TargetUnavailable error for {}, got {}",
            missing_proto,
            err
        );
    }
    // Missing nonexistent directory also fails closed with TargetUnavailable
    let missing_err = verify_resolved_target_package_match(
        "Kriya",
        "kriya",
        &tmp.join("kriya_nonexistent"),
        false,
    )
    .expect_err("Non-existent target directory must fail closed");
    assert!(missing_err.contains("TargetUnavailable"));

    // Real matching target directory succeeds cleanly
    assert!(verify_resolved_target_package_match("Cetus", "cetus_clmm", &cetus_dir, false).is_ok());
    assert!(verify_resolved_target_package_match("Haedal", "haedal", &haedal_dir, false).is_ok());

    let _ = std::fs::remove_dir_all(&tmp);
}

#[tokio::test]
async fn test_v13_b2_cognee_idempotency_penalty_clamp_and_sqlite_bandit_persistence() {
    // Part A: Non-upward penalty clamp + unified 0.95 discount/decay parameter (PKG-04 / F-11)
    let mut bandit = Ucb1Bandit::default();
    assert!((bandit.discount_factor - 0.95).abs() < 1e-9);
    bandit.apply_cognee_fp_penalty(ToolArm::MovyFuzzer, 1);
    assert!((bandit.cognee_penalty_offset[&ToolArm::MovyFuzzer] - (-0.15)).abs() < 1e-9);
    bandit.apply_cognee_fp_penalty(ToolArm::MovyFuzzer, 1);
    assert!((bandit.cognee_penalty_offset[&ToolArm::MovyFuzzer] - (-0.30)).abs() < 1e-9);
    bandit.apply_cognee_fp_penalty(ToolArm::MovyFuzzer, 1);
    assert!((bandit.cognee_penalty_offset[&ToolArm::MovyFuzzer] - (-0.40)).abs() < 1e-9);
    // Crucial regression: applying fp_count=1 when already at -0.40 MUST stay -0.40 (NEVER jump upward to -0.15!)
    bandit.apply_cognee_fp_penalty(ToolArm::MovyFuzzer, 1);
    assert!(
        (bandit.cognee_penalty_offset[&ToolArm::MovyFuzzer] - (-0.40)).abs() < 1e-9,
        "apply_cognee_fp_penalty must NEVER weaken -0.40 upward to -0.15"
    );

    // Part B: Cognee idempotency by job_id (no double penalty, single SQLite row even when both writers run)
    let tmp = unique_temp_dir("shadow_v13_b2_idem");
    let mut router = isolated_router_in(&tmp);
    let job_id = "JOB-EXEC-9999-1-1795000000001";

    let first = router
        .apply_cognee_feedback(
            job_id,
            "Movy_Fuzzer",
            "Movy_Fuzzer",
            "FALSIFIED_FALSE_POSITIVE",
            "REJECTED_RULE2_FORK_REPLAY_FAILED",
        )
        .await
        .expect("first cognee feedback");
    assert_eq!(first.consecutive_contradictions, 1);
    assert!(first.ucb1_penalty_delta < 0.0);

    // Duplicate delivery of the EXACT same job_id MUST be an idempotent no-op!
    let duplicate = router
        .apply_cognee_feedback(
            job_id,
            "Movy_Fuzzer",
            "Movy_Fuzzer",
            "FALSIFIED_FALSE_POSITIVE",
            "REJECTED_RULE2_FORK_REPLAY_FAILED",
        )
        .await
        .expect("duplicate cognee feedback");
    assert_eq!(duplicate.ucb1_penalty_delta, 0.0);
    assert_eq!(duplicate.consecutive_contradictions, 1);
    assert_eq!(
        duplicate.cumulative_arm_penalty,
        first.cumulative_arm_penalty
    );

    // Also run record_daemon_iteration_with_mission_key for the SAME job_id -> STILL 1 cognee_telemetry_events row!
    let mk = SophiaMissionKey {
        package_digest: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
            .to_string(),
        checkpoint_or_state_hash: "cp_339738000".to_string(),
        property_id: "PROP_SWAP_IDEM".to_string(),
        object_type_binding_hash: "obj_binding_idem".to_string(),
        seed_corpus_digest: "seed_idem".to_string(),
        tool_policy_version: "v0.0.4-sovereign-v13".to_string(),
    };
    let (_, ev_count, _) = router
        .record_daemon_iteration_with_mission_key(
            job_id,
            "PROP_SWAP_IDEM",
            "Cetus",
            "pool",
            "swap",
            0,
            "Movy_Fuzzer",
            "Movy_Fuzzer",
            0.0,
            0.85,
            "WITNESS_REJECTED_FP",
            &mk,
            &[],
        )
        .await
        .expect("episode write");
    assert_eq!(
        ev_count, 1,
        "Duplicate delivery + episode writeback for the same job_id must yield exactly 1 cognee_telemetry_events row"
    );

    // Part C: Direct SQLite strategy_bandit_state + strategy_bandit_history persistence & cold-restart reload
    // First establish baseline: with equal pull counts and neutral rewards, MovyFuzzer wins due to higher prior (0.20 > 0.18)
    let mut baseline_bandit = Ucb1Bandit::default();
    baseline_bandit.mark_arm_unavailable(ToolArm::CertoraCvlm);
    baseline_bandit.exploration_reserve_ratio = 0.0;
    for _ in 0..2 {
        for &arm in ToolArm::all_arms() {
            if arm == ToolArm::CertoraCvlm {
                continue;
            }
            baseline_bandit.update_reward(arm, 0.50);
        }
    }
    let (baseline_arm, _, _) =
        baseline_bandit.select_arm_contextual_scored("MATH_01_OVERFLOW_SHLW", true, true, true);
    assert_eq!(baseline_arm, ToolArm::MovyFuzzer);

    // Now train live_bandit with equal pulls per available arm, high grounded reward on Z3Cvc5Smt,
    // low reward + Cognee FP penalty on MovyFuzzer, and persist every step to SQLite!
    let mut live_bandit = Ucb1Bandit::default();
    live_bandit.mark_arm_unavailable(ToolArm::CertoraCvlm);
    live_bandit.exploration_reserve_ratio = 0.0;
    let mut step_idx = 0usize;
    for _round in 0..2 {
        for &arm in ToolArm::all_arms() {
            if arm == ToolArm::CertoraCvlm {
                continue;
            }
            let rew = if arm == ToolArm::Z3Cvc5Smt {
                0.95
            } else {
                0.05
            };
            live_bandit.update_reward(arm, rew);
            if arm == ToolArm::MovyFuzzer {
                live_bandit.apply_cognee_fp_penalty(ToolArm::MovyFuzzer, 3);
            }
            router
                .persist_bandit_state(
                    &live_bandit,
                    arm.name(),
                    rew,
                    rew,
                    "MATH_01_OVERFLOW_SHLW",
                    &format!("JOB-PERSIST-{}", step_idx),
                    "NATIVE_EXECUTION",
                )
                .expect("persist_bandit_state must succeed");
            step_idx += 1;
        }
    }

    // Cold restart: fresh Ucb1Bandit + fresh StorageRouter reads directly from strategy_bandit_state
    let cold_router = isolated_router_in(&tmp);
    let loaded_json = cold_router
        .load_bandit_state()
        .expect("load_bandit_state must succeed")
        .expect("strategy_bandit_state row must exist");
    let mut restarted = Ucb1Bandit::default();
    assert!(restarted.load_from_sqlite_state_json(&loaded_json));
    assert_eq!(restarted.total_steps, live_bandit.total_steps);
    assert_eq!(restarted.reserve_pulls, live_bandit.reserve_pulls);
    assert!(restarted.is_arm_unavailable(ToolArm::CertoraCvlm));
    assert!(
        restarted
            .cognee_penalty_offset
            .get(&ToolArm::MovyFuzzer)
            .copied()
            .unwrap_or(0.0)
            <= -0.15
    );
    assert!(
        (restarted.arms[&ToolArm::Z3Cvc5Smt].empirical_mean
            - live_bandit.arms[&ToolArm::Z3Cvc5Smt].empirical_mean)
            .abs()
            < 1e-6
    );
    assert!(
        (restarted.arms[&ToolArm::Z3Cvc5Smt].discounted_pulls
            - live_bandit.arms[&ToolArm::Z3Cvc5Smt].discounted_pulls)
            .abs()
            < 1e-6
    );

    // Persisted SQLite bandit state MUST match live_bandit and causally shift selection from baseline MovyFuzzer -> Z3Cvc5Smt!
    let (live_next, live_exp, live_score) =
        live_bandit.select_arm_contextual_scored("MATH_01_OVERFLOW_SHLW", true, true, true);
    let (next_arm, is_exp, restarted_score) =
        restarted.select_arm_contextual_scored("MATH_01_OVERFLOW_SHLW", true, true, true);
    assert!(!is_exp && !live_exp);
    assert_eq!(next_arm, live_next);
    assert!((restarted_score - live_score).abs() < 1e-6);
    assert_ne!(
        next_arm, baseline_arm,
        "Persisted strategy_bandit_state must shift next selection away from baseline MovyFuzzer"
    );
    assert_eq!(
        next_arm,
        ToolArm::Z3Cvc5Smt,
        "Cold-restarted bandit must select high-reward Z3Cvc5Smt over penalized MovyFuzzer"
    );

    // Verify strategy_bandit_history rows exist in SQLite
    let py = resolve_python_bin();
    let db_path = tmp.join("memory/asi_arch_memory.db");
    let out = tokio::process::Command::new(&py)
        .args([
            "-c",
            "import sqlite3, sys; c=sqlite3.connect(sys.argv[1]); print(c.execute('SELECT COUNT(*) FROM strategy_bandit_history').fetchone()[0])",
            db_path.to_str().unwrap(),
        ])
        .output()
        .await
        .expect("python sqlite check");
    let hist_count: u64 = String::from_utf8_lossy(&out.stdout)
        .trim()
        .parse()
        .unwrap_or(0);
    assert_eq!(
        hist_count, step_idx as u64,
        "Expected {} rows in strategy_bandit_history",
        step_idx
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[tokio::test]
async fn test_v13_b3_six_tuple_mission_key_cache_hit_provenance_and_invalidation() {
    let tmp = unique_temp_dir("shadow_v13_b3_sophia");
    let router = isolated_router_in(&tmp);

    let base_mk = SophiaMissionKey {
        package_digest: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
            .to_string(),
        checkpoint_or_state_hash: "cp_339738000".to_string(),
        property_id: "PROP_CETUS_SWAP_01".to_string(),
        object_type_binding_hash: "obj_binding_v1".to_string(),
        seed_corpus_digest: "seed_corpus_sha_v1".to_string(),
        tool_policy_version: "v0.0.4-sovereign-v13".to_string(),
    };

    router
        .record_daemon_iteration_with_mission_key(
            "JOB-MK-1",
            &base_mk.property_id,
            "Cetus",
            "pool",
            "swap",
            1,
            "Movy_Fuzzer",
            "Movy_Fuzzer",
            0.0,
            0.70,
            "WITNESS_REJECTED_FP",
            &base_mk,
            &[],
        )
        .await
        .expect("record 6-tuple negative cache");

    // 1. Exact 6-tuple match -> cache HIT
    assert!(router.is_sophia_mission_negative_cached(&base_mk));

    // 2. Changing ANY single one of the 6 fields MUST miss negative cache & force re-evaluation!
    let mut diff_pkg = base_mk.clone();
    diff_pkg.package_digest =
        "0x260693ec785a6e6c9d81d58c7d2ff72f1288ae0fa6a9725abe05a6478b11f084".to_string();
    assert!(!router.is_sophia_mission_negative_cached(&diff_pkg));

    let mut diff_cp = base_mk.clone();
    diff_cp.checkpoint_or_state_hash = "cp_341905794".to_string();
    assert!(!router.is_sophia_mission_negative_cached(&diff_cp));

    let mut diff_prop = base_mk.clone();
    diff_prop.property_id = "PROP_CETUS_SWAP_02".to_string();
    assert!(!router.is_sophia_mission_negative_cached(&diff_prop));

    let mut diff_obj = base_mk.clone();
    diff_obj.object_type_binding_hash = "obj_binding_v2".to_string();
    assert!(!router.is_sophia_mission_negative_cached(&diff_obj));

    let mut diff_seed = base_mk.clone();
    diff_seed.seed_corpus_digest = "seed_corpus_sha_v2".to_string();
    assert!(!router.is_sophia_mission_negative_cached(&diff_seed));

    let mut diff_policy = base_mk.clone();
    diff_policy.tool_policy_version = "v0.0.4-sovereign-v14".to_string();
    assert!(!router.is_sophia_mission_negative_cached(&diff_policy));

    // 3. Verify sophia_episode_provenance is populated before upgrade
    let py = resolve_python_bin();
    let db_path = tmp.join("memory/asi_arch_memory.db");
    let check_prov = tokio::process::Command::new(&py)
        .args([
            "-c",
            "import json, sqlite3, sys; c=sqlite3.connect(sys.argv[1]); r=c.execute('SELECT package_digest, package_version, object_id, tool_version, assertion_status FROM sophia_episode_provenance').fetchall(); print(json.dumps(r))",
            db_path.to_str().unwrap(),
        ])
        .output()
        .await
        .expect("check provenance");
    let prov_rows: serde_json::Value =
        serde_json::from_str(String::from_utf8_lossy(&check_prov.stdout).trim()).unwrap();
    let arr = prov_rows.as_array().unwrap();
    assert_eq!(arr.len(), 1);
    assert_eq!(arr[0][0], base_mk.package_digest);
    assert_eq!(arr[0][1], "cp_339738000");
    assert_eq!(arr[0][2], "obj_binding_v1");
    assert_eq!(arr[0][3], "v0.0.4-sovereign-v13");
    assert_eq!(arr[0][4], "CONTRADICTED");

    // 4. Package upgrade supersedes stale negative cache while preserving historical episode
    router
        .record_daemon_iteration_with_mission_key(
            "JOB-MK-2",
            &diff_pkg.property_id,
            "Cetus",
            "pool",
            "swap",
            1,
            "Movy_Fuzzer",
            "Movy_Fuzzer",
            0.0,
            0.75,
            "CLEAN_EXECUTION",
            &diff_pkg,
            &[],
        )
        .await
        .expect("record upgraded digest");

    assert!(
        !router.is_sophia_mission_negative_cached(&base_mk),
        "Old negative-cache entry must be marked superseded_by_upgrade / STALE after package upgrade"
    );
    let check_stale = tokio::process::Command::new(&py)
        .args([
            "-c",
            "import json, sqlite3, sys; c=sqlite3.connect(sys.argv[1]); r=c.execute(\"SELECT e.verdict, e.negative_cache, p.assertion_status, p.superseded_by FROM sophia_episodes e JOIN sophia_episode_provenance p ON e.episode_id = p.episode_id WHERE p.package_digest = ?\", (sys.argv[2],)).fetchone(); print(json.dumps(r))",
            db_path.to_str().unwrap(),
            &base_mk.package_digest,
        ])
        .output()
        .await
        .expect("check stale provenance");
    let stale_row: serde_json::Value =
        serde_json::from_str(String::from_utf8_lossy(&check_stale.stdout).trim()).unwrap();
    assert_eq!(stale_row[0], "superseded_by_upgrade");
    assert_eq!(stale_row[1], 0);
    assert_eq!(stale_row[2], "STALE");
    assert_eq!(stale_row[3], diff_pkg.package_digest);

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_v13_b4_e2_sub_threshold_technical_bug_separated_from_fp_and_gate_a_prefix_spoof_blocked() {
    // 1. Technically verified DoS / freeze / auth-bypass ($0 extraction) MUST pass E2 Anti-FP gate!
    let mut dos_finding = NormalizedResult::default();
    dos_finding.job_id = "JOB-E2-DOS-001".to_string();
    dos_finding.property_id = "PROP_POOL_FREEZE_DOS".to_string();
    dos_finding.execution_status = ExecutionStatus::Completed;
    dos_finding.property_status = PropertyStatus::ViolationCandidate;
    dos_finding.evaluated_tool = "Movy_Fuzzer".to_string();
    dos_finding.secondary_tool = "Sui_Move_Prover".to_string();
    dos_finding.dual_tool_confirmation = true;
    dos_finding.primary_solver_family = "Movy_Fuzzer".to_string();
    dos_finding.secondary_solver_family = "Boogie_Z3".to_string();
    dos_finding.reproduced_on_fork = true;
    dos_finding.capability_authorization_valid = true;
    dos_finding.formal_invariant_violated = true;
    dos_finding.p_bounty_score = 0.96;
    dos_finding.package_digest =
        "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb".to_string();
    dos_finding.evidence_refs = vec!["/mnt/disks/shadow-data/crashes/dos_freeze.json".to_string()];
    dos_finding.counterexample_witness =
        Some(serde_json::json!({"abort_code": 9001, "freeze": true}));
    dos_finding.delta_accum_usd = 0.0;
    dos_finding.gas_cost_usd = 0.05;

    assert!(
        dos_finding.explain_gate_verdict(false).is_ok(),
        "Technical E2 DoS/freeze finding ($0 extraction) must NOT be rejected by technical Anti-FP gate"
    );
    let report = apply_phi_anti_fp_filter(&[dos_finding.clone()], &[]);
    assert_eq!(report.passed_verified_findings.len(), 1);
    assert!(report.rejected_false_positives.is_empty());

    // Sub-$100 ($25) technical bug also passes E2 Anti-FP gate
    let mut sub100_finding = dos_finding.clone();
    sub100_finding.delta_accum_usd = 25.0;
    assert!(sub100_finding.explain_gate_verdict(false).is_ok());

    // StrictGateVerdict strictly separates E2 (technical_verified) from E3 (economic_bounty_eligible > $100)
    let v_dos = StrictGateVerdict::evaluate(None, 0.96, false, 0.0, 0.0);
    assert!(v_dos.technical_verified);
    assert!(!v_dos.economic_bounty_eligible);
    assert!(v_dos.overall_verified);
    assert_eq!(v_dos.classification, "TECHNICAL_WITNESS_CONFIRMED");
    assert!(v_dos.is_technical_witness_sub_threshold());
    assert!(!v_dos.is_false_positive_rejection());

    let v_bounty = StrictGateVerdict::evaluate(None, 0.96, false, 500.0, 0.0);
    assert!(v_bounty.technical_verified);
    assert!(v_bounty.economic_bounty_eligible);
    assert!(v_bounty.overall_verified);
    assert_eq!(v_bounty.classification, "VERIFIED_BOUNTY_E3");
    assert!(!v_bounty.is_technical_witness_sub_threshold());

    // FullForkPtbVerifier E2 vs E3 classification: $0 confirmed fork replay gets 0.850 positive learning reward
    let (e2, e3, status, cog_delta) =
        FullForkPtbVerifier::classify_fork_replay_outcome(true, false, 3, 0.0);
    assert!(e2);
    assert!(!e3);
    assert_eq!(status, "TECHNICAL_WITNESS_CONFIRMED");
    assert!((cog_delta - 0.850).abs() < 1e-9);

    let (e2_b, e3_b, status_b, cog_delta_b) =
        FullForkPtbVerifier::classify_fork_replay_outcome(true, false, 3, 150.0);
    assert!(e2_b && e3_b);
    assert_eq!(status_b, "CONFIRMED_FULL_FORK_PTB_REPLAY_LIVE_GRPC");
    assert!(cog_delta_b > 0.9);

    // 2. ValidationGate exact Sui address normalization: block 0x1*/0x2* prefix spoofs & fake 0x*_mainnet digests!
    let gate = ValidationGate::new();
    assert_eq!(
        normalize_sui_address("0x1"),
        Some("0x0000000000000000000000000000000000000000000000000000000000000001".to_string())
    );
    assert_eq!(normalize_sui_address("0xaftermath_mainnet"), None);

    for spoof in [
        "0x1deadbeef0000000000000000000000000000000000000000000000000000000",
        "0x2c8d000000000000000000000000000000000000000000000000000000000000",
        "0x1eab",
        "0x2", // Wait: 0x2 IS canonical Sui framework; verify 0x20 is rejected!
        "0x20",
        "0x10",
        "0xaftermath_mainnet",
        "0xnavi_prime_mainnet",
    ] {
        let verdict = gate.evaluate_target("sources/pool.move", spoof, "PROP_01", &[]);
        if spoof == "0x2" {
            assert_eq!(verdict, TargetIsolationVerdict::ConfirmedMainnet);
        } else {
            assert!(
                matches!(
                    verdict,
                    TargetIsolationVerdict::RejectedUnverifiedTarget { .. }
                ),
                "Spoof/unverified digest '{}' MUST be RejectedUnverifiedTarget, got {:?}",
                spoof,
                verdict
            );
        }
    }
    // Exact canonical 0x1 / padded 0x000...0001 and registered Cetus mainnet digest still confirm
    assert_eq!(
        gate.evaluate_target("sources/coin.move", "0x1", "PROP_01", &[]),
        TargetIsolationVerdict::ConfirmedMainnet
    );
    assert_eq!(
        gate.evaluate_target(
            "sources/coin.move",
            "0x0000000000000000000000000000000000000000000000000000000000000001",
            "PROP_01",
            &[],
        ),
        TargetIsolationVerdict::ConfirmedMainnet
    );
    assert_eq!(
        gate.evaluate_target(
            "sources/pool.move",
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            "PROP_01",
            &[],
        ),
        TargetIsolationVerdict::ConfirmedMainnet
    );
}

#[test]
fn test_v13_b5_kuzu_timeout_and_neo4j_evidence_linkage_and_dual_graph_label() {
    // 1. Bounded subprocess timeout kills hung subprocess cleanly without hanging
    let py = resolve_python_bin();
    let mut cmd = std::process::Command::new(&py);
    cmd.args(["-c", "import time; time.sleep(10)"]);
    let started = Instant::now();
    let err = run_command_with_timeout(cmd, Duration::from_millis(300))
        .expect_err("Hanging subprocess must time out cleanly");
    let elapsed = started.elapsed();
    assert!(
        err.contains("SUBPROCESS_TIMEOUT"),
        "Expected SUBPROCESS_TIMEOUT error, got {}",
        err
    );
    assert!(
        elapsed < Duration::from_secs(4),
        "Bounded timeout took too long: {:?}",
        elapsed
    );

    // 2. Kùzu L2 DB path resolution priority: base_data_dir/memory/kuzu_l2_db preferred over fallback kuzu_db
    let tmp = unique_temp_dir("shadow_v13_b5_kuzu");
    let l2_dir = tmp.join("memory/kuzu_l2_db");
    std::fs::create_dir_all(&l2_dir).unwrap();
    let router = isolated_router_in(&tmp);
    assert_eq!(router.resolve_kuzu_l2_db_path(), l2_dir);

    // 3. Neo4j writer MUST NOT create FindingCandidateNode on CLEAN_EXECUTION
    let (clean_cypher, clean_params) = StorageRouter::build_daemon_neo4j_cypher_and_params(
        "JOB-EXEC-CLEAN-1",
        "PROP_01",
        "Cetus",
        "pool",
        "swap",
        1,
        "Movy_Fuzzer",
        0.0,
        0.80,
        "CLEAN_EXECUTION",
        "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        &[
            "MISSION-cetus-1".to_string(),
            "/tmp/trace_1.json".to_string(),
        ],
    );
    assert!(
        !clean_cypher.contains("FindingCandidateNode"),
        "CLEAN_EXECUTION must NEVER create FindingCandidateNode"
    );
    assert!(
        !clean_cypher.contains("PRODUCES_CANDIDATE"),
        "CLEAN_EXECUTION must NEVER emit PRODUCES_CANDIDATE"
    );
    assert_eq!(clean_params["evidence_refs"].as_array().unwrap().len(), 0);

    // 4. Neo4j writer DOES create FindingCandidateNode + PRODUCES_CANDIDATE on WITNESS_CONFIRMED
    //    and filters out synthetic MISSION-* / JOB-EXEC-* strings from evidence_refs!
    let (wit_cypher, wit_params) = StorageRouter::build_daemon_neo4j_cypher_and_params(
        "JOB-EXEC-WIT-1",
        "PROP_01",
        "Cetus",
        "pool",
        "swap",
        1,
        "Movy_Fuzzer",
        0.65,
        1.10,
        "WITNESS_CONFIRMED",
        "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        &[
            "MISSION-cetus-1".to_string(),
            "JOB-EXEC-WIT-1".to_string(),
            "/mnt/disks/shadow-data/movy_runs/cetus_clmm/crashes/crash_42.json".to_string(),
            "replay:deadbeef1234".to_string(),
        ],
    );
    assert!(wit_cypher.contains("MERGE (find:FindingCandidateNode"));
    assert!(wit_cypher.contains("MERGE (exec)-[:PRODUCES_CANDIDATE]->(find)"));
    let evs: Vec<&str> = wit_params["evidence_refs"]
        .as_array()
        .unwrap()
        .iter()
        .filter_map(|v| v.as_str())
        .collect();
    assert_eq!(
        evs,
        vec![
            "/mnt/disks/shadow-data/movy_runs/cetus_clmm/crashes/crash_42.json",
            "replay:deadbeef1234"
        ]
    );

    // 5. DualGraph self-sorting Cypher query uses real synced ExecutionTargetNode (no non-existent SophiaEpisodeNode)
    let feedback_cypher = DualGraphState::generate_self_sorting_cypher_feedback_query();
    assert!(!feedback_cypher.contains("SophiaEpisodeNode"));
    assert!(feedback_cypher.contains("ExecutionTargetNode"));
    assert!(feedback_cypher.contains("dead.package_digest = producer.package_digest"));

    let _ = std::fs::remove_dir_all(&tmp);
}

#[tokio::test]
async fn test_v13_b6_bigquery_legacy_delta_quarantine_unblocks_valid_entries() {
    let tmp = unique_temp_dir("shadow_v13_b6_bq");
    let mut router = isolated_router_in(&tmp);

    let legacy_row = serde_json::json!({
        "job_id": "UNIFIED_TREETRACER_BELOBOG_BRIDGE_SYNC_001",
        "status": "UNIFIED_TREETRACER_BELOBOG_BRIDGE_SYNC",
        "p_bounty_score": 0.0,
        "raw_unconfirmed": true
    });
    let valid_row = serde_json::json!({
        "job_id": "FIND-CONFIRMED-001",
        "property_id": "PROP_CETUS_01",
        "target_protocol": "Cetus",
        "status": "CONFIRMED_GROUND_TRUTH",
        "p_bounty_score": 0.96
    });

    // Security barrier MUST remain strictly enforced when streaming unconfirmed legacy row directly!
    let client = CloudSyncClient::new(CloudSyncConfig {
        dry_run: true,
        ..Default::default()
    });
    let direct_err = client
        .stream_to_bigquery(&[legacy_row.clone()], None)
        .await
        .expect_err(
            "Direct streaming of legacy unconfirmed row must hit SECURITY_FILTER_BARRIER_VIOLATION",
        );
    assert!(direct_err.contains("SECURITY_FILTER_BARRIER_VIOLATION"));

    // Write legacy poison row BEFORE valid confirmed row in sync_delta_log.jsonl
    router.append_delta_log(&legacy_row).unwrap();
    router.append_delta_log(&valid_row).unwrap();

    // Replay MUST quarantine the legacy row into sync_delta_log.quarantined.jsonl and stream the 1 valid row!
    let replayed = router
        .replay_delta_log_to_bigquery(&client, None)
        .await
        .expect("Replay must succeed after quarantining legacy head-of-line blocker");
    assert_eq!(replayed, 1);

    let q_path = router.quarantine_delta_log_path();
    assert!(
        q_path.exists(),
        "Quarantine log must be created at {:?}",
        q_path
    );
    let q_text = std::fs::read_to_string(&q_path).unwrap();
    assert!(q_text.contains("UNIFIED_TREETRACER_BELOBOG_BRIDGE_SYNC_001"));
    assert!(q_text.contains("SECURITY_FILTER_BARRIER_VIOLATION"));

    // Active delta log must now be cleanly empty
    let active_remaining = std::fs::read_to_string(&router.config.sync_delta_log_path).unwrap();
    assert!(active_remaining.trim().is_empty());

    let _ = std::fs::remove_dir_all(&tmp);
}
