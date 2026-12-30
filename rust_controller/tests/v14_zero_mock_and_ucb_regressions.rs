//! Paket A (V14) Regression Suite:
//! 1. DeFi Mission Filter & Zero Stdlib / Calibration Contamination (`mission_filter.rs`, `search_space_4d.rs`)
//! 2. §12.6 6-Class Bandit Reward Policy, `AdapterHealthRegistry`, Eligibility Mask & V13 Backward Compat
//! 3. Bytecode-Grounded SMT2 Always-SAT Closure, `MarkovInvariantSynthesizer`, Target-Bound Companion Specs & MAP-Elites Grid
//! 4. PARALLAX Strict BCS Classification & Zero-Mock Adapter Isolation (`parallax_fork.rs`, `framework_adapters.rs`, `vm_execution_bridge.rs`)
//! 5. Cognee Non-Contradiction Zero-Penalty Fix, Real Dual-Graph Upgrade Diff & Honest BigQuery Failover
//! 6. Rolling Cross-Protocol Correlator, Lock-Free `KuzuHintCache`, `OfflinePocBundle.v1` & Unified `MinimalAiContextPacket`

use std::collections::HashSet;
use std::path::Path;

use shadow_rust_controller::bandit_policy::{
    apply_bandit_outcome_decision, build_arm_eligibility_mask, evaluate_bandit_outcome,
    AdapterHealthRegistry, BanditOutcomeClass, BanditOutcomeInput,
};
use shadow_rust_controller::cloud_sync::{CloudSyncClient, CloudSyncConfig};
use shadow_rust_controller::cross_protocol_correlator::{
    CorrelationSlice, RollingCrossProtocolWindow,
};
use shadow_rust_controller::dual_graph::{AutoComboCandidate, DualGraphState};
use shadow_rust_controller::framework_adapters::FullForkPtbVerifier;
use shadow_rust_controller::generated_invariants::{
    is_ungrounded_free_var_smt, synthesize_dynamic_property_spec,
    synthesize_dynamic_property_spec_for_package,
};
use shadow_rust_controller::invariant_synthesizer::{
    synthesize_grounded_smt2_from_source, GroundedSmtPlan, MarkovInvariantSynthesizer,
};
use shadow_rust_controller::kuzu_cache::{KuzuHintCache, KuzuReadOutcome};
use shadow_rust_controller::mission_filter::{
    is_sui_stdlib_or_compiler_test_package, is_verified_defi_module_id_hint,
    is_verified_production_defi_target,
};
use shadow_rust_controller::offline_poc_bundle::{EvidenceTier, OfflinePocBundleV1};
use shadow_rust_controller::parallax_fork::{
    CandidatePtbEncoding, DynamicFieldIsolationState, OracleProviderState, ParallaxForkRunner,
    ParallaxReplayReport, ProtocolReplayObservation,
};
use shadow_rust_controller::property_spec::PropertySpec;
use shadow_rust_controller::prover_smt::ProverVerificationReport;
use shadow_rust_controller::result_schema::{ExecutionStatus, NormalizedResult, PropertyStatus};
use shadow_rust_controller::scheduler::{compute_grounded_execution_reward, ToolArm, Ucb1Bandit};
use shadow_rust_controller::scheduler_mmode::{
    BehaviorDescriptor, DirichletMarkovPolicy, MapElitesArchive, MapElitesFitness,
    MissionDimensions, ParetoTrace,
};
use shadow_rust_controller::search_planner::MinimalAiContextPacket;
use shadow_rust_controller::search_space_4d::{is_production_defi_target, ConcreteExecutionSeed4D};
use shadow_rust_controller::storage_router::{DataPlaneMode, StorageRouter, StorageRouterConfig};
use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;

fn unique_tmp_dir(tag: &str) -> std::path::PathBuf {
    let p = std::env::temp_dir().join(format!(
        "shadow_v14_{}_{}_{}",
        tag,
        std::process::id(),
        chrono::Utc::now().timestamp_nanos_opt().unwrap_or(0)
    ));
    let _ = std::fs::remove_dir_all(&p);
    std::fs::create_dir_all(&p).unwrap();
    p
}

#[test]
fn test_v14_mission_filter_rejects_stdlib_and_defensive_audit_accepts_defi() {
    // Sui stdlib / system / compiler-test addresses (short + 64-hex padded + test suffixes)
    for bad_pkg in [
        "0x1",
        "0x2",
        "0x3",
        "0x6",
        "0x8",
        "0x0000000000000000000000000000000000000000000000000000000000000001",
        "0x0000000000000000000000000000000000000000000000000000000000000002",
        "0x0000000000000000000000000000000000000000000000000000000000000003",
        "0x42",
        "0xdeadbeef",
        "pkg::0x6",
        "pkg::0x7",
        "pkg::specs",
    ] {
        assert!(
            is_sui_stdlib_or_compiler_test_package(bad_pkg),
            "expected stdlib/test package rejection for {bad_pkg}"
        );
        assert!(
            !is_verified_production_defi_target(bad_pkg, "pool", "swap"),
            "stdlib/test package {bad_pkg} must not pass production DeFi filter"
        );
    }

    // Rejected module patterns & boilerplate & test functions
    let cetus_pkg = "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb";
    for (m, f) in [
        ("navi_prime_defensive_audit", "borrow"),
        ("pool_mock", "swap"),
        ("test_fixture", "run"),
        ("test_helper", "mint"),
        ("returnrefs", "check"),
        ("bit_vector", "shift"),
        ("display", "new"),
        ("display_registry", "register"),
        ("sui_system", "request_add_stake"),
        ("errors", "invalid_amount"),
        ("version", "assert_current"),
        ("events", "emit_swap"),
        ("pool", "test_flash_swap"),
        ("pool", "mint_for_testing"),
    ] {
        assert!(
            !is_verified_production_defi_target(cetus_pkg, m, f),
            "expected rejection for {m}::{f}"
        );
    }

    // Verified production DeFi targets MUST pass (including real DeFi `acl` and `constants`)
    assert!(is_verified_production_defi_target(
        cetus_pkg, "acl", "has_role"
    ));
    assert!(is_verified_production_defi_target(
        cetus_pkg,
        "constants",
        "max_bps"
    ));
    assert!(is_verified_production_defi_target(
        "external_frameworks::deepbook",
        "constants",
        "max_bps"
    ));
    assert!(is_verified_production_defi_target(
        "external_frameworks::deepbook",
        "utils",
        "calc_spread"
    ));
    assert!(is_verified_production_defi_target(
        "external_frameworks::cetusclmm",
        "factory",
        "create_pool"
    ));
    assert!(is_verified_production_defi_target(
        "shadow_packages::scallop",
        "config",
        "set_fee"
    ));
    assert!(is_verified_production_defi_target(
        cetus_pkg, "pool", "swap"
    ));
    assert!(is_production_defi_target(
        "external_frameworks::cetusclmm",
        "clmm_math",
        "checked_shlw"
    ));
    assert!(is_verified_production_defi_target(
        "0x000000000000000000000000000000000000000000000000000000000000dee9",
        "pool",
        "place_limit_order"
    ));
    assert!(is_verified_production_defi_target(
        "shadow_packages::navi_prime",
        "lending",
        "borrow"
    ));

    // Unmapped defensive audit module_id must be rejected; genuine DeFi hint passes
    assert!(!is_verified_defi_module_id_hint(
        "MOD_NAVI_PRIME_DEFENSIVE_AUDIT"
    ));
    assert!(!is_verified_defi_module_id_hint("0x2::display"));
    assert!(is_verified_defi_module_id_hint("cetus_clmm::pool"));
}

#[test]
fn test_v14_bandit_policy_all_6_classes_adapter_health_and_v13_compat() {
    // 0. V13 backward compatibility: compute_grounded_execution_reward stays intact
    assert_eq!(
        compute_grounded_execution_reward(
            "ToolUnavailable",
            127,
            "ToolError",
            "NATIVE_EXECUTION",
            false,
            0,
            0.0,
            50,
            60_000,
            0.0
        ),
        0.0
    );
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            0,
            "CounterexampleFound",
            "MODEL_TEMPLATE_UNGROUNDED",
            true,
            0,
            64.0,
            100,
            60_000,
            0.0
        ),
        0.0
    );
    let grounded_reward = compute_grounded_execution_reward(
        "Completed",
        0,
        "CounterexampleFound",
        "BYTECODE_GROUNDED_SMT2",
        true,
        1500,
        32.0,
        1000,
        60_000,
        0.0,
    );
    assert!(
        grounded_reward > 0.45 && grounded_reward <= 1.0,
        "expected positive grounded reward in (0.45, 1.0], got {grounded_reward}"
    );

    let mut bandit = Ucb1Bandit::new(std::f64::consts::SQRT_2);
    // Pre-select an arm to test Class 1 cancel_pending_selections
    let all_arms: HashSet<ToolArm> = ToolArm::all_arms().iter().copied().collect();
    let _ = bandit
        .select_arm_contextual_scored_with_mask("MATH_01", true, false, false, &all_arms, None);
    let pulls_before_err = bandit
        .arms
        .get(&ToolArm::Z3Cvc5Smt)
        .map(|s| s.pulls)
        .unwrap_or(0);

    // Class 1a: Timeout (exit 124) -> reward 0.0, should_record_pull = false, exponential cooldown
    let d_timeout = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::Z3Cvc5Smt,
            execution_status: "Timeout",
            exit_code: 124,
            formal_verdict: "ToolError",
            spec_provenance: "BYTECODE_GROUNDED_SMT2",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: 0,
            target_key: "Cetus::clmm_math::checked_shlw",
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 10,
            error_reason: "timeout_60s",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(
        d_timeout.outcome_class,
        BanditOutcomeClass::TechnicalErrorOrTimeout
    );
    assert_eq!(d_timeout.reward, 0.0);
    assert!(!d_timeout.should_record_pull);
    assert!(d_timeout.health_degraded);
    apply_bandit_outcome_decision(&mut bandit, ToolArm::Z3Cvc5Smt, &d_timeout, 0);
    assert_eq!(
        bandit
            .arms
            .get(&ToolArm::Z3Cvc5Smt)
            .map(|s| s.pulls)
            .unwrap_or(0),
        pulls_before_err,
        "Class 1 error must NOT increment arm pulls"
    );
    assert!(!bandit.adapter_health.is_eligible(ToolArm::Z3Cvc5Smt, 10));
    assert!(!bandit.adapter_health.is_eligible(ToolArm::Z3Cvc5Smt, 11));
    assert!(bandit.adapter_health.is_eligible(ToolArm::Z3Cvc5Smt, 12)); // 2^1 = 2 steps cooldown

    // Class 1b: exit 127 -> permanently unavailable until probe succeeds
    let d_127 = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::CertoraCvlm,
            execution_status: "ToolUnavailable",
            exit_code: 127,
            formal_verdict: "ToolError",
            spec_provenance: "NATIVE_EXECUTION",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: 0,
            target_key: "Cetus::pool::swap",
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 10,
            error_reason: "cvlm_missing",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(
        d_127.outcome_class,
        BanditOutcomeClass::TechnicalErrorOrTimeout
    );
    apply_bandit_outcome_decision(&mut bandit, ToolArm::CertoraCvlm, &d_127, 0);
    assert!(!bandit
        .adapter_health
        .is_eligible(ToolArm::CertoraCvlm, 999_999));
    assert!(bandit.unavailable_arms.contains(&ToolArm::CertoraCvlm));

    // Class 2: NewRelevantCoverage -> strictly net-new unique edges [0.10, 0.25]; repeat -> StagnantRepeat 0.0
    let d_cov1 = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::MovyFuzzer,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "NotFound",
            spec_provenance: "NATIVE_EXECUTION",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: 32,
            target_key: "Cetus::pool::swap",
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 11,
            error_reason: "",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(
        d_cov1.outcome_class,
        BanditOutcomeClass::NewRelevantCoverage
    );
    assert!(d_cov1.reward >= 0.10 && d_cov1.reward <= 0.25);
    assert!(!d_cov1.counts_as_witness);
    assert_eq!(d_cov1.net_new_unique_edges_delta, 32);

    // Repeating exact same cumulative 32 edges -> Class 5 StagnantRepeat (0.0)
    let d_stag = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::MovyFuzzer,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "NotFound",
            spec_provenance: "NATIVE_EXECUTION",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: 32,
            target_key: "Cetus::pool::swap",
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 12,
            error_reason: "",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(d_stag.outcome_class, BanditOutcomeClass::StagnantRepeat);
    assert_eq!(d_stag.reward, 0.0);
    assert!(d_stag.trigger_anti_loop_stagnation);

    // Class 3: RefutedByProofOrTrace -> 0.30 ONCE per 6-tuple SophiaMissionKey, repeat -> StagnantRepeat 0.0
    let d_refute1 = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::SuiMoveProver,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "Verified",
            spec_provenance: "TARGET_BOUND_COMPANION_SPEC",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: true,
            is_first_refutation_for_mission_key: true,
            current_unique_edges: 0,
            target_key: "Cetus::clmm_math::checked_shlw",
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 13,
            error_reason: "",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(
        d_refute1.outcome_class,
        BanditOutcomeClass::RefutedByProofOrTrace
    );
    assert!((d_refute1.reward - 0.30).abs() < 1e-9);
    assert!(d_refute1.trigger_sophia_negative_cache);

    let d_refute_repeat = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::SuiMoveProver,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "Verified",
            spec_provenance: "TARGET_BOUND_COMPANION_SPEC",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: true,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: 0,
            target_key: "Cetus::clmm_math::checked_shlw",
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 14,
            error_reason: "",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(
        d_refute_repeat.outcome_class,
        BanditOutcomeClass::StagnantRepeat
    );
    assert_eq!(d_refute_repeat.reward, 0.0);

    // Class 4: ConfirmedWitness (E2 = 0.85, E3 = 1.00)
    let d_e2 = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::MovyConcolic,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "CounterexampleFound",
            spec_provenance: "NATIVE_EXECUTION",
            witness_present: true,
            is_e3_bounty: false,
            is_e2_technical_witness: true,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: 0,
            target_key: "NAVI::lending::borrow",
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 15,
            error_reason: "",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(d_e2.outcome_class, BanditOutcomeClass::ConfirmedWitness);
    assert!((d_e2.reward - 0.85).abs() < 1e-9);
    assert!(d_e2.counts_as_witness);

    let d_e3 = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::ParallaxForkReplay,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "CounterexampleFound",
            spec_provenance: "NATIVE_EXECUTION",
            witness_present: true,
            is_e3_bounty: true,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: 0,
            target_key: "Cetus::clmm_math::checked_shlw",
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 16,
            error_reason: "",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(d_e3.outcome_class, BanditOutcomeClass::ConfirmedWitness);
    assert!((d_e3.reward - 1.00).abs() < 1e-9);

    // Class 6: RetroactiveFpRejection -> 0.0 + Cognee offset [-0.40, -0.15]
    let d_fp = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::MoveScanner,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "CounterexampleFound",
            spec_provenance: "NATIVE_EXECUTION",
            witness_present: true,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: 0,
            target_key: "Cetus::pool::swap",
            retroactive_fp_rejected: true,
            fp_count: 1,
            step: 17,
            error_reason: "REJECTED_RULE1",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(
        d_fp.outcome_class,
        BanditOutcomeClass::RetroactiveFpRejection
    );
    assert_eq!(d_fp.reward, 0.0);
    assert!(d_fp.cognee_penalty_delta >= -0.40 && d_fp.cognee_penalty_delta <= -0.15);
    apply_bandit_outcome_decision(&mut bandit, ToolArm::MoveScanner, &d_fp, 1);

    // Eligibility mask gating
    let mut health = AdapterHealthRegistry::new();
    health.record_failure(ToolArm::MovyFuzzer, 5, 124, "timeout");
    let mask = build_arm_eligibility_mask(false, true, false, false, &health, 5);
    assert!(
        !mask.contains(&ToolArm::Z3Cvc5Smt),
        "ungrounded SMT must mask Z3Cvc5Smt"
    );
    assert!(
        !mask.contains(&ToolArm::SuiMoveProver),
        "missing companion spec must mask SuiMoveProver"
    );
    assert!(
        !mask.contains(&ToolArm::ParallaxForkReplay),
        "no live fork must mask ParallaxForkReplay"
    );
    assert!(
        !mask.contains(&ToolArm::MovyFuzzer),
        "cooldown must mask MovyFuzzer at step 5"
    );

    // Selected arm MUST respect mask
    let (picked, _, _) =
        bandit.select_arm_contextual_scored_with_mask("MATH_01", true, false, false, &mask, None);
    assert!(
        mask.contains(&picked),
        "selected arm {picked:?} must belong to eligibility mask"
    );

    // SQLite JSON schema_version 3 roundtrip + schema_version 2 backward-compat load
    let v3_json = bandit.to_sqlite_state_json();
    assert_eq!(v3_json["schema_version"], 3);
    let mut restored = Ucb1Bandit::new(std::f64::consts::SQRT_2);
    assert!(restored.load_from_sqlite_state_json(&v3_json));
    assert_eq!(
        restored
            .target_coverage_high_water
            .get("Cetus::pool::swap")
            .copied(),
        Some(32)
    );
    assert!(!restored
        .adapter_health
        .is_eligible(ToolArm::CertoraCvlm, 100));

    let v2_legacy = serde_json::json!({
        "schema_version": 2,
        "total_steps": 4,
        "reserve_pulls": 1,
        "arms": {},
        "cognee_penalty_offset": {},
        "unavailable_arms": []
    });
    let mut restored_v2 = Ucb1Bandit::new(std::f64::consts::SQRT_2);
    assert!(restored_v2.load_from_sqlite_state_json(&v2_legacy));
    assert_eq!(restored_v2.total_steps, 4);
}

#[test]
fn test_pkg145_exit101_crash_panic_permanent_until_successful_probe_reset() {
    let arm = ToolArm::MovyConcolic;
    let mut bandit = Ucb1Bandit::new(std::f64::consts::SQRT_2);
    let pulls_before = bandit.arms.get(&arm).map(|s| s.pulls).unwrap_or(0);

    for panic_idx in 0..10u32 {
        let step = 100 + u64::from(panic_idx);
        let decision = evaluate_bandit_outcome(
            &BanditOutcomeInput {
                arm,
                execution_status: "Completed",
                exit_code: 101,
                formal_verdict: "CounterexampleFound",
                spec_provenance: "NATIVE_EXECUTION",
                // Deliberately misleading witness flags: a Rust panic must never become E2/reward.
                witness_present: true,
                is_e3_bounty: false,
                is_e2_technical_witness: true,
                non_vacuous_proof_verified: false,
                is_first_refutation_for_mission_key: false,
                current_unique_edges: 64,
                target_key: "Cetus::pool::swap",
                retroactive_fp_rejected: false,
                fp_count: 0,
                step,
                error_reason: "rust panic: panicked in movy_concolic",
            },
            &mut bandit.target_coverage_high_water,
            &mut bandit.adapter_health,
        );

        assert_eq!(decision.outcome_class, BanditOutcomeClass::CrashPanic);
        assert_eq!(decision.outcome_class.as_str(), "CrashPanic");
        assert_eq!(decision.reward, 0.0);
        assert!(!decision.should_record_pull);
        assert!(!decision.counts_as_witness);
        assert_eq!(decision.net_new_unique_edges_delta, 0);
        assert!(decision.health_degraded);
        apply_bandit_outcome_decision(&mut bandit, arm, &decision, 0);
        assert_eq!(
            bandit.arms.get(&arm).map(|s| s.pulls).unwrap_or(0),
            pulls_before,
            "CrashPanic must not increment pulls at panic {}",
            panic_idx + 1
        );

        let entry = bandit.adapter_health.entry(arm).unwrap();
        assert_eq!(entry.consecutive_failures, panic_idx + 1);
        assert_eq!(entry.consecutive_panics, panic_idx + 1);
        assert!(entry
            .degraded_reason
            .as_deref()
            .is_some_and(|reason| reason.starts_with("CrashPanic:")));
        if panic_idx < 2 {
            assert!(!entry.permanently_unavailable);
        } else {
            assert!(entry.permanently_unavailable);
            assert_eq!(entry.cooldown_until_step, u64::MAX);
            assert!(!bandit.adapter_health.is_eligible(arm, step + 9));
            assert!(bandit.unavailable_arms.contains(&arm));
        }
    }

    let entry = bandit.adapter_health.entry(arm).unwrap();
    assert_eq!(entry.consecutive_failures, 10);
    assert_eq!(entry.consecutive_panics, 10);
    assert_eq!(entry.total_failures, 10);
    assert!(entry.permanently_unavailable);
    assert!(!bandit.adapter_health.is_eligible(arm, u64::MAX));
    assert_eq!(bandit.adapter_health.clamp_stale_cooldowns(1_000), 0);
    assert!(bandit.target_coverage_high_water.is_empty());
    let mask = build_arm_eligibility_mask(false, true, false, false, &bandit.adapter_health, 1_000);
    assert!(!mask.contains(&arm));

    // A different arm with a missing binary must remain permanently masked throughout the reset.
    let missing_arm = ToolArm::MovyFuzzer;
    let missing_decision = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: missing_arm,
            execution_status: "ToolUnavailable",
            exit_code: 127,
            formal_verdict: "ToolError",
            spec_provenance: "NATIVE_EXECUTION",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: 0,
            target_key: "",
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 200,
            error_reason: "missing binary",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    apply_bandit_outcome_decision(&mut bandit, missing_arm, &missing_decision, 0);
    assert!(
        bandit
            .adapter_health
            .entry(missing_arm)
            .unwrap()
            .permanently_unavailable
    );
    assert!(bandit.unavailable_arms.contains(&missing_arm));

    // Retroactive FP feedback is not a successful probe and must not reopen the exit-127 lock.
    let fp_decision = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: missing_arm,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "CounterexampleFound",
            spec_provenance: "NATIVE_EXECUTION",
            witness_present: true,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: 0,
            target_key: "Cetus::pool::swap",
            retroactive_fp_rejected: true,
            fp_count: 1,
            step: 201,
            error_reason: "retroactive rejection",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    apply_bandit_outcome_decision(&mut bandit, missing_arm, &fp_decision, 1);
    assert!(
        bandit
            .adapter_health
            .entry(missing_arm)
            .unwrap()
            .permanently_unavailable
    );
    assert!(bandit.unavailable_arms.contains(&missing_arm));

    // Explicit successful probe through the production evaluate/apply path: both health and the
    // independent selection mask must reset, without opening the other arm's permanent lock.
    let probe_decision = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "StructuralHintOnly",
            spec_provenance: "NATIVE_EXECUTION",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: 0,
            target_key: "Cetus::pool::swap",
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 202,
            error_reason: "",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(
        probe_decision.outcome_class,
        BanditOutcomeClass::StagnantRepeat
    );
    assert!(probe_decision.should_record_pull);
    apply_bandit_outcome_decision(&mut bandit, arm, &probe_decision, 0);
    let entry = bandit.adapter_health.entry(arm).unwrap();
    assert_eq!(entry.consecutive_failures, 0);
    assert_eq!(entry.consecutive_panics, 0);
    assert_eq!(entry.cooldown_until_step, 0);
    assert!(!entry.permanently_unavailable);
    assert_eq!(entry.degraded_reason, None);
    assert!(bandit.adapter_health.is_eligible(arm, 1_000));
    assert!(!bandit.unavailable_arms.contains(&arm));
    assert!(bandit.unavailable_arms.contains(&missing_arm));
    assert!(
        bandit
            .adapter_health
            .entry(missing_arm)
            .unwrap()
            .permanently_unavailable
    );
    assert_eq!(
        bandit.arms.get(&arm).map(|s| s.pulls).unwrap_or(0),
        pulls_before + 1
    );
    let mask = build_arm_eligibility_mask(false, true, false, false, &bandit.adapter_health, 1_000);
    assert!(mask.contains(&arm));
    assert!(!mask.contains(&missing_arm));
}

#[test]
fn test_pkg145_panic_streak_ignores_other_failures_and_json_roundtrip() {
    let arm = ToolArm::MovyConcolic;
    let mut health = AdapterHealthRegistry::new();

    // Two timeouts must not contribute to the CrashPanic threshold.
    health.record_failure(arm, 10, 124, "timeout_1");
    health.record_failure(arm, 11, 124, "timeout_2");
    health.record_failure(arm, 12, 101, "panic_after_timeouts");
    let entry = health.entry(arm).unwrap();
    assert_eq!(entry.consecutive_failures, 3);
    assert_eq!(entry.consecutive_panics, 1);
    assert!(!entry.permanently_unavailable);

    // Three genuinely consecutive panics are permanent and survive JSON roundtrip.
    health.record_failure(arm, 13, 101, "panic_2");
    health.record_failure(arm, 14, 101, "panic_3");
    let entry = health.entry(arm).unwrap();
    assert_eq!(entry.consecutive_panics, 3);
    assert!(entry.permanently_unavailable);
    let json = health.to_json();
    assert_eq!(json[arm.name()]["consecutive_panics"], 3);
    let restored = AdapterHealthRegistry::from_json(&json);
    let restored_entry = restored.entry(arm).unwrap();
    assert_eq!(restored_entry.consecutive_panics, 3);
    assert!(restored_entry.permanently_unavailable);

    health.record_success(arm);
    let entry = health.entry(arm).unwrap();
    assert_eq!(entry.consecutive_failures, 0);
    assert_eq!(entry.consecutive_panics, 0);
    assert!(!entry.permanently_unavailable);
    assert_eq!(entry.degraded_reason, None);

    // A non-panic error breaks the panic streak without resetting the general failure streak.
    let mut interrupted = AdapterHealthRegistry::new();
    interrupted.record_failure(arm, 20, 101, "panic_1");
    interrupted.record_failure(arm, 21, 101, "panic_2");
    interrupted.record_failure(arm, 22, 124, "timeout_resets_panics");
    let entry = interrupted.entry(arm).unwrap();
    assert_eq!(entry.consecutive_failures, 3);
    assert_eq!(entry.consecutive_panics, 0);
    assert!(!entry.permanently_unavailable);
    interrupted.record_failure(arm, 23, 101, "new_panic_1");
    interrupted.record_failure(arm, 24, 101, "new_panic_2");
    let entry = interrupted.entry(arm).unwrap();
    assert_eq!(entry.consecutive_panics, 2);
    assert!(!entry.permanently_unavailable);
    interrupted.record_failure(arm, 25, 101, "new_panic_3");
    assert!(interrupted.entry(arm).unwrap().permanently_unavailable);

    // Legacy schema_version-3 health JSON without the new field defaults to zero.
    let legacy_json = serde_json::json!({
        "Movy_Concolic": {
            "consecutive_failures": 2,
            "total_failures": 2,
            "cooldown_until_step": 8,
            "permanently_unavailable": false,
            "degraded_reason": "legacy_timeout"
        }
    });
    let legacy = AdapterHealthRegistry::from_json(&legacy_json);
    let legacy_entry = legacy.entry(arm).unwrap();
    assert_eq!(legacy_entry.consecutive_failures, 2);
    assert_eq!(legacy_entry.consecutive_panics, 0);
    assert_eq!(legacy_entry.total_failures, 2);
    assert_eq!(legacy_entry.cooldown_until_step, 8);
    assert!(!legacy_entry.permanently_unavailable);
    assert_eq!(legacy.to_json()[arm.name()]["consecutive_panics"], 0);
}

#[test]
fn test_v14_grounded_smt2_always_sat_closure_markov_synthesizer_and_companion_spec() {
    // 1. Legacy [CONCRETE_TARGET_SMT2] with unconstrained post_val MUST be rejected
    let legacy_bypass = ";; [CONCRETE_TARGET_SMT2] target=Cetus::clmm_math::checked_shlw\n\
        (set-logic QF_BV)\n\
        (declare-const pre_val (_ BitVec 256))\n\
        (declare-const post_val (_ BitVec 256))\n\
        (assert (bvult post_val pre_val))\n\
        (check-sat)\n";
    assert!(is_ungrounded_free_var_smt(legacy_bypass));

    // 2. Real Move package with checked_shlw vs pure getter (no arithmetic transition)
    let pkg_dir = unique_tmp_dir("grounded_smt_pkg");
    std::fs::create_dir_all(pkg_dir.join("sources")).unwrap();
    std::fs::write(
        pkg_dir.join("Move.toml"),
        "[package]\nname = \"cetus_clmm\"\nversion = \"0.1.0\"\nedition = \"2024.beta\"\n\n[addresses]\ncetus_clmm = \"0x0\"\n",
    )
    .unwrap();
    std::fs::write(
        pkg_dir.join("sources/clmm_math.move"),
        r#"
module cetus_clmm::clmm_math {
    public fun checked_shlw(n: u256): (u256, bool) {
        let mask = 0xffffffffffffffff << 192;
        if (n > mask) {
            (0, true)
        } else {
            (n << 64, false)
        }
    }

    public fun get_version(): u64 {
        1
    }
}
"#,
    )
    .unwrap();

    // Grounded SMT2 for checked_shlw
    let plan_ok = synthesize_grounded_smt2_from_source(
        &pkg_dir,
        "clmm_math",
        "checked_shlw",
        &["kuzu_rel:CALLS".to_string()],
        &["64".to_string()],
    );
    assert!(plan_ok.is_grounded());
    let smt_str = plan_ok.smt2_str().unwrap();
    assert!(smt_str.contains("[BYTECODE_GROUNDED_SMT2]"));
    assert!(smt_str.contains("source_sha256:"));
    assert!(!is_ungrounded_free_var_smt(smt_str));

    // Pure getter with no arithmetic transition MUST return NotApplicable (never fake SAT!)
    let plan_na =
        synthesize_grounded_smt2_from_source(&pkg_dir, "clmm_math", "get_version", &[], &[]);
    assert!(matches!(plan_na, GroundedSmtPlan::NotApplicable { .. }));

    // synthesize_dynamic_property_spec without source stays [MODEL_SPEC_TEMPLATE], with source -> [BYTECODE_GROUNDED_SMT2]
    let seed = ConcreteExecutionSeed4D::new_canonical(
        "Cetus",
        "clmm_math",
        "checked_shlw",
        "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        341_905_794,
        0,
        1,
    );
    let (_s1, art_no_src) = synthesize_dynamic_property_spec(&seed, None);
    assert!(is_ungrounded_free_var_smt(
        &art_no_src.smtlib2_qf_bv256_theorem
    ));

    let (_s2, art_with_src, grounded_plan) =
        synthesize_dynamic_property_spec_for_package(&seed, None, Some(&pkg_dir), &[], &[]);
    assert!(grounded_plan.is_grounded());
    assert!(!is_ungrounded_free_var_smt(
        &art_with_src.smtlib2_qf_bv256_theorem
    ));

    // 3. Restored MarkovInvariantSynthesizer + MAP-Elites grid indexing + JSON roundtrips
    let mut policy = DirichletMarkovPolicy::default();
    policy.record_transition(0, 1);
    policy.record_transition(3, 4);
    let p_json = policy.to_json();
    let policy_restored = DirichletMarkovPolicy::from_json(&p_json).unwrap();
    assert_eq!(policy_restored.counts[0][1], policy.counts[0][1]);
    assert_eq!(policy_restored.counts[3][4], policy.counts[3][4]);

    let mut archive = MapElitesArchive::default();
    let dims = MissionDimensions::new(
        "Cetus".to_string(),
        [
            "DT_0".to_string(),
            "clmm_math".to_string(),
            "checked_shlw".to_string(),
        ],
        seed.package_digest.clone(),
        "341905794".to_string(),
    );
    let desc = BehaviorDescriptor {
        state_channel: 3,
        object_depth: 2,
        temporal_window: 1,
    };
    let trace = ParetoTrace {
        trace_id: "TRACE-V14-1".to_string(),
        ptb_commands: vec!["cetus::clmm_math::checked_shlw".to_string()],
        fitness: MapElitesFitness {
            edge_coverage: 42,
            novel_states: 12,
            invariant_drift: 0.4,
            reproducibility_rate: 1.0,
            gas_cost_inverted: -1000.0,
        },
        scalar_score: 0.75,
    };
    assert!(archive.insert_4d_mission(dims, desc, trace));
    assert!(
        archive.grid.contains_key(&(3, 2, 1)),
        "insert_4d_mission MUST index BehaviorDescriptor into MapElitesArchive::grid"
    );
    let arch_json = archive.to_top_k_json(5);
    let arch_restored = MapElitesArchive::from_json(&arch_json).unwrap();
    assert_eq!(arch_restored.grid.len(), 1);

    let combos = vec![AutoComboCandidate {
        producer_id: "cetus::clmm_math::checked_shlw".to_string(),
        propagator_id: "cetus::pool::flash_swap".to_string(),
        monetizer_id: "deepbook::pool::swap".to_string(),
        seed_evidence: vec!["EVID-1".to_string()],
        priority_hint: 0.9,
    }];
    let mut synth = MarkovInvariantSynthesizer::new();
    let p1 = synth.synthesize_next_plan(&pkg_dir, &seed, &policy, &archive, &combos, &[], &[]);
    assert!(p1.smt_plan.is_grounded());
    assert!(p1.steered_by_auto_combo.is_some());

    // 4. Target-bound companion spec generation
    let spec_dir = VmExecutionBridge::generate_dynamic_companion_spec_package(
        &pkg_dir,
        "Cetus",
        "clmm_math",
        "checked_shlw",
        "PROP_SHLW_01",
        "upper 64 bits zero iff no overflow",
    )
    .unwrap();
    assert!(VmExecutionBridge::companion_spec_is_target_bound(&spec_dir));
    let spec_toml = std::fs::read_to_string(spec_dir.join("Move.toml")).unwrap();
    assert!(spec_toml.contains("[TARGET_BOUND_COMPANION_SPEC]"));
    assert!(spec_toml.contains("cetus_clmm = { local ="));
    let spec_move =
        std::fs::read_to_string(spec_dir.join("sources/spec_prop_shlw_01.move")).unwrap();
    assert!(spec_move.contains("ext(spec(prove, target = cetus_clmm::clmm_math::checked_shlw))"));

    let _ = std::fs::remove_dir_all(&spec_dir);
    let _ = std::fs::remove_dir_all(&pkg_dir);
}

#[tokio::test]
async fn test_v14_parallax_bcs_classification_and_zero_mock_adapters() {
    // 1. Movy human-readable trace text & ASCII labels -> MovyTraceText (NEVER ValidBcsTransaction)
    assert_eq!(
        ParallaxForkRunner::classify_candidate_ptb(Some(
            b"Inputs:\n  Pure([1,2])\nCommands:\n  MoveCall(...)"
        ))
        .1,
        CandidatePtbEncoding::MovyTraceText
    );
    assert_eq!(
        ParallaxForkRunner::classify_candidate_ptb(Some(b"candidate_ptb_CAND-001")).1,
        CandidatePtbEncoding::MovyTraceText
    );

    // 2. Raw 32-byte & 16-byte SMT scalars and non-V1 >=50B binary blobs -> RawScalarOrMalformedBcs
    assert_eq!(
        ParallaxForkRunner::classify_candidate_ptb(Some(&[0x11u8; 32])).1,
        CandidatePtbEncoding::RawScalarOrMalformedBcs
    );
    assert_eq!(
        ParallaxForkRunner::classify_candidate_ptb(Some(&[0xAAu8; 16])).1,
        CandidatePtbEncoding::RawScalarOrMalformedBcs
    );
    assert_eq!(
        ParallaxForkRunner::classify_candidate_ptb(Some(&[0xFFu8; 64])).1,
        CandidatePtbEncoding::RawScalarOrMalformedBcs
    );

    // 3. Structural BCS TransactionData::V1 ([0x00, 0x00, ...], >=50 bytes, non-ASCII) -> ValidBcsTransaction
    let mut valid_tx = vec![0x00u8, 0x00u8, 0x01u8, 0xde, 0xad, 0xbe, 0xef];
    valid_tx.resize(64, 0x42);
    assert!(ParallaxForkRunner::is_structural_transaction_data_v1(
        &valid_tx
    ));
    assert_eq!(
        ParallaxForkRunner::classify_candidate_ptb_strict(Some(&valid_tx)).1,
        CandidatePtbEncoding::ValidBcsTransaction
    );
    // Strict variant rejects 8-byte non-structural binary frames
    assert_eq!(
        ParallaxForkRunner::classify_candidate_ptb_strict(Some(&[
            0x00, 0x00, 0xde, 0xad, 0xbe, 0xef, 0x01, 0x02
        ]))
        .1,
        CandidatePtbEncoding::RawScalarOrMalformedBcs
    );

    // 4. FullForkPtbVerifier fails closed on ASCII payload (never synthesizes candidate_ptb_*)
    let rec = FullForkPtbVerifier::verify_candidate_in_full_fork_with_bcs(
        "CAND-ASCII-1",
        "PROP_ARITH_001",
        "A1xD1",
        3,
        500.0,
        "http://127.0.0.1:59999",
        Some(b"candidate_ptb_ascii_not_bcs"),
    )
    .await;
    assert_eq!(rec.execution_status, "REJECTED_UNVERIFIED_FORK_REPLAY");
    assert!(!rec.technical_verified);

    // 5. VmExecutionBridge never silently remaps production targets to *_defensive_audit or unknown -> cetus_clmm
    let empty_vm_root = unique_tmp_dir("empty_vm_targets");
    let navi = VmExecutionBridge::resolve_target_package_and_snapshot_with_vm_root(
        "NAVI_Prime",
        Path::new("packages/navi_prime_mock"),
        &empty_vm_root,
    );
    assert!(
        !navi
            .package_path
            .to_string_lossy()
            .contains("defensive_audit"),
        "production NAVI must never remap to defensive_audit: {:?}",
        navi.package_path
    );
    let unknown = VmExecutionBridge::resolve_target_package_and_snapshot_with_vm_root(
        "mystery_dex_v9",
        Path::new("packages/navi_prime_mock"),
        &empty_vm_root,
    );
    assert_eq!(unknown.target_name, "mystery_dex_v9");
    assert_ne!(unknown.target_name, "cetus_clmm");

    // 6. try_build_movy_fuzz_input_json_seed refuses empty commands without target, builds MoveCall with target
    let raw_bcs = empty_vm_root.join("witness.bcs");
    std::fs::write(&raw_bcs, [0x42u8; 32]).unwrap();
    assert!(
        VmExecutionBridge::try_build_movy_fuzz_input_json_seed(&raw_bcs, None, None, None).is_err()
    );
    let concrete = VmExecutionBridge::try_build_movy_fuzz_input_json_seed(
        &raw_bcs,
        Some("0x1eab"),
        Some("clmm_math"),
        Some("checked_shlw"),
    )
    .unwrap();
    let parsed: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(&concrete).unwrap()).unwrap();
    assert!(
        !parsed["sequence"]["commands"]
            .as_array()
            .unwrap()
            .is_empty(),
        "targeted MoveCall seed must have non-empty commands"
    );

    let _ = std::fs::remove_dir_all(&empty_vm_root);
}

#[tokio::test]
async fn test_v14_cognee_non_contradiction_dual_graph_upgrade_and_bq_failover() {
    // 1. Cognee non-contradiction MUST apply 0.0 penalty (never -0.15!)
    let tmp = unique_tmp_dir("cognee_zero_pen");
    let mut cfg = StorageRouterConfig::default();
    cfg.base_data_dir = tmp.clone();
    cfg.sophia_db_path = tmp.join("sophia.db");
    cfg.cognee_feedback_path = tmp.join("cognee_feedback.json");
    cfg.isolated_mode = true;
    cfg.explicit_sophia_override = true;
    cfg.active_mode = DataPlaneMode::LocalKuzuOffline;
    let mut router = StorageRouter::new(cfg);

    let ok_res = router
        .apply_cognee_feedback(
            "RUN-CONFIRMED-001",
            "Movy_Fuzzer",
            "Movy_Fuzzer",
            "CONFIRMED",
            "clean verified execution",
        )
        .await
        .unwrap();
    assert_eq!(
        ok_res.ucb1_penalty_delta, 0.0,
        "non-contradicted outcome must NEVER incur negative Cognee penalty"
    );
    assert_eq!(ok_res.cumulative_arm_penalty, 0.0);

    // Contradiction still incurs [-0.40, -0.15] penalty
    let fp_res = router
        .apply_cognee_feedback(
            "RUN-FP-002",
            "Movy_Fuzzer",
            "Movy_Fuzzer",
            "CONTRADICTED",
            "REJECTED_RULE1 single-tool echo",
        )
        .await
        .unwrap();
    assert!(fp_res.ucb1_penalty_delta >= -0.40 && fp_res.ucb1_penalty_delta <= -0.15);

    // 2. DualGraphState::query_d2_d5_c3_upgrade_bypass returns empty on empty graph (no hardcoded strings!)
    let mut dg = DualGraphState::new();
    assert!(dg.query_d2_d5_c3_upgrade_bypass().is_empty());
    let old_eps = vec![
        "pool::legacy_swap_v1".to_string(),
        "pool::assert_version_swap".to_string(),
    ];
    let new_eps = vec![
        "pool::assert_version_swap".to_string(),
        "pool::new_flash_entry".to_string(),
    ];
    let shared_objs = vec!["0xpool_shared_1".to_string()];
    let report = dg.diff_cross_package_upgrade(
        "cetus_v1",
        "cetus_v2",
        "0xold_digest",
        "0xnew_digest",
        &old_eps,
        &new_eps,
        &shared_objs,
        &[],
    );
    assert!(report
        .missing_version_guards
        .iter()
        .any(|s| s.contains("legacy_swap_v1")));
    let hits = dg.query_d2_d5_c3_upgrade_bypass();
    assert!(!hits.is_empty());
    assert!(hits
        .iter()
        .all(|h| !h.legacy_entrypoint.contains("v1::lending::legacy_borrow")));

    // 3. BigQuery failover writes rows to real JSONL file on disk (never drops silently with rows_inserted > 0)
    let mut bq_cfg = CloudSyncConfig::default();
    bq_cfg.gcp_project = "nonexistent-test-project-v14".to_string();
    bq_cfg.fallback_gcp_project = "nonexistent-fallback-v14".to_string();
    bq_cfg.dry_run = false;
    let bq_client = CloudSyncClient::new(bq_cfg);
    let failover_path = tmp.join("bq_failover.jsonl");
    std::env::set_var("SHADOW_BQ_FAILOVER_LOG_PATH", &failover_path);
    let row = serde_json::json!({
        "mission_id": "M-V14-1",
        "target_package": "0x1eab",
        "target_module": "pool",
        "target_function": "swap",
        "defect_class": "MATH-01",
        "status": "VERIFIED",
        "severity_score": 0.95,
        "estimated_loss_usd": 150.0,
        "reproduced_on_fork": true,
        "timestamp": chrono::Utc::now().to_rfc3339(),
    });
    let bq_res = bq_client
        .stream_to_bigquery_with_failover(&[row], Some("invalid_offline_token_v14"))
        .await
        .unwrap();
    std::env::remove_var("SHADOW_BQ_FAILOVER_LOG_PATH");
    assert_eq!(bq_res.rows_inserted, 0);
    assert!(bq_res.status.contains("persisted_to_local_failover_delta"));
    assert!(failover_path.is_file());
    let persisted_txt = std::fs::read_to_string(&failover_path).unwrap();
    assert!(persisted_txt.contains("M-V14-1"));

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_v14_cross_protocol_correlator_kuzu_cache_offline_poc_and_context_packet() {
    let tmp = unique_tmp_dir("corr_kuzu_poc");

    // 1. RollingCrossProtocolWindow correlates Cetus + NAVI with non-None ProverVerificationReport
    let mut window = RollingCrossProtocolWindow::default();
    let parallax_cetus = ParallaxReplayReport {
        mission_id: "M-CETUS-1".to_string(),
        fork_snapshot_sha256: "sha_fork_1".to_string(),
        checkpoints_replayed: 1,
        protocols_evaluated: vec!["Cetus_CLMM".to_string()],
        oracles_evaluated: vec!["Pyth".to_string()],
        simulated_oracle_lag_ms: 20_000,
        total_anomalous_extraction_usd: 250.0,
        observations: vec![ProtocolReplayObservation {
            protocol: "Cetus_CLMM".to_string(),
            checkpoint_seq: 341_905_794,
            oracle_price_usd: 2.0,
            spot_price_usd: 2.1,
            price_divergence_pct: 5.0,
            share_ratio_delta: 0.02,
            anomalous_dust_extracted: 0.0,
            dynamic_field_check: DynamicFieldIsolationState {
                parent_object_id: "0xshared_pool_1".to_string(),
                dynamic_field_count: 4,
                has_orphaned_keys: false,
                has_type_collision: false,
            },
            oracle_states: vec![OracleProviderState {
                provider: "Pyth".to_string(),
                price_usd: 2.0,
                confidence_usd: 0.05,
                staleness_ms: 20_000,
                is_stale: true,
            }],
            invariant_passed: false,
        }],
        reproduced_on_fork: true,
        temporal_window: "live_grpc_window".to_string(),
        status: "replayed_candidate_ptb_via_tonic_grpc_extraction_observed;has_concrete_candidate_ptb=true;bcs_encoding_status=valid_bcs_transaction".to_string(),
        grpc_streaming_active: false,
        grpc_endpoint_used: "http://127.0.0.1:9002".to_string(),
        timestamp: chrono::Utc::now().to_rfc3339(),
    };
    let prover_rep = ProverVerificationReport {
        module_id: "Cetus::clmm_math::checked_shlw".to_string(),
        spec_name: "PROP_SHLW".to_string(),
        prover_backend: "Z3_cvc5_SMT".to_string(),
        verification_passed: false,
        counterexample_trace: Some("sat (n = 0xffffffffffffffff << 192)".to_string()),
        z3_resource_units: 120,
        duration_ms: 45,
        timestamp: chrono::Utc::now().to_rfc3339(),
    };

    window.record_slice(CorrelationSlice {
        checkpoint: 341_905_794,
        protocol: "Cetus_CLMM".to_string(),
        module_id: "Cetus::clmm_math::checked_shlw".to_string(),
        parallax_report: Some(parallax_cetus),
        prover_report: Some(prover_rep),
        static_taint_warnings: vec!["checked_shlw bit-shift overflow".to_string()],
        shared_objects: vec!["0xshared_pool_1".to_string()],
        executed_cross_protocol_ptb: false,
        recorded_at_utc: String::new(),
    });
    window.record_slice(CorrelationSlice {
        checkpoint: 341_905_794,
        protocol: "NAVI_Prime".to_string(),
        module_id: "NAVI::lending::liquidate".to_string(),
        parallax_report: None,
        prover_report: None,
        static_taint_warnings: vec!["oracle lag liquidation dust".to_string()],
        shared_objects: vec!["0xshared_pool_1".to_string()],
        executed_cross_protocol_ptb: false,
        recorded_at_utc: String::new(),
    });

    let summary =
        window.correlate_for_anchor(341_905_794, "Cetus_CLMM", &["0xshared_pool_1".to_string()]);
    assert!(
        summary.prover_report_passed,
        "non-None ProverVerificationReport must be passed into aggregator"
    );
    assert!(
        summary.knowledge_correlation,
        "linked NAVI partner should trigger knowledge_correlation"
    );
    assert!(
        !summary.executed_cross_protocol_ptb,
        "knowledge correlation must remain strictly distinct from executed_cross_protocol_ptb"
    );
    assert!(summary.partner_protocols.iter().any(|p| p == "NAVI_Prime"));

    // 2. Lock-free KuzuHintCache reads SHM JSON index with zero subprocesses -> FreshIndex then CachedL2
    let idx_path = tmp.join("kuzu_l2_w1_w10_index.json");
    std::fs::write(
        &idx_path,
        r#"{"stats":{"index_complete":true,"query_pages_truncated":[]},"by_target":{"clmm_math::checked_shlw":{"hints":["kuzu_rel:CALLS","W1:writes_shared"]}}}"#,
    )
    .unwrap();
    let mut kuzu_cache = KuzuHintCache::new(idx_path.clone());
    let r1 = kuzu_cache
        .lookup_index_only("clmm_math", "checked_shlw")
        .unwrap();
    assert_eq!(r1.outcome, KuzuReadOutcome::FreshIndex);
    assert!(r1.hints.iter().any(|h| h == "kuzu_rel:CALLS"));
    let r2 = kuzu_cache
        .lookup_index_only("clmm_math", "checked_shlw")
        .unwrap();
    assert_eq!(r2.outcome, KuzuReadOutcome::CachedL2);
    assert_eq!(r2.hints, r1.hints);

    // A page-truncated W query must not be cached as a complete no-hint answer.
    let incomplete_idx = tmp.join("kuzu_l2_w1_w10_incomplete.json");
    std::fs::write(
        &incomplete_idx,
        r#"{"stats":{"index_complete":true,"query_pages_truncated":["W2_VERSION_SKEW"]},"by_target":{"clmm_math::checked_shlw":{"hints":["W2_VERSION_SKEW:page-1"]}}}"#,
    )
    .unwrap();
    let mut incomplete_cache = KuzuHintCache::new(incomplete_idx.clone());
    assert!(
        incomplete_cache.lookup_index_only("clmm_math", "checked_shlw").is_none(),
        "truncated query index falls through to live L2 query rather than presenting a partial cache hit"
    );
    // Replacement of a previously incomplete generation must refresh promptly.
    std::fs::write(
        &incomplete_idx,
        r#"{"stats":{"index_complete":true,"query_pages_truncated":[]} ,"by_target":{"clmm_math::checked_shlw":{"hints":["W2_VERSION_SKEW:complete"]}}}"#,
    )
    .unwrap();
    let refreshed = incomplete_cache
        .lookup_index_only("clmm_math", "checked_shlw")
        .unwrap();
    assert!(refreshed
        .hints
        .iter()
        .any(|h| h == "W2_VERSION_SKEW:complete"));

    let complete_idx = tmp.join("kuzu_l2_w1_w10_complete.json");
    std::fs::write(
        &complete_idx,
        r#"{"stats":{"index_complete":true,"query_pages_truncated":[]},"by_target":{"clmm_math::checked_shlw":{"hints":["W2_VERSION_SKEW:full"]}}}"#,
    )
    .unwrap();
    let mut complete_cache = KuzuHintCache::new(complete_idx);
    assert_eq!(
        complete_cache
            .lookup_index_only("clmm_math", "checked_shlw")
            .unwrap()
            .hints,
        vec!["W2_VERSION_SKEW:full"]
    );

    // 3. OfflinePocBundle.v1 writes manifest.json + all 10 numbered part JSON files & validates E2 vs E3
    let mut res_e3 = NormalizedResult::default();
    res_e3.job_id = "JOB-V14-E3".to_string();
    res_e3.property_id = "PROP_SHLW_V14".to_string();
    res_e3.execution_status = ExecutionStatus::Completed;
    res_e3.property_status = PropertyStatus::ViolationCandidate;
    res_e3.target_protocol = "Cetus".to_string();
    res_e3.target_module = "Cetus::clmm_math::checked_shlw".to_string();
    res_e3.package_digest =
        "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb".to_string();
    res_e3.dual_tool_confirmation = true;
    res_e3.reproduced_on_fork = true;
    res_e3.delta_accum_usd = 500.0;
    res_e3.gas_cost_usd = 0.05;
    res_e3.p_bounty_score = 0.96;

    let bundle_e3 = OfflinePocBundleV1::from_verified_result(
        &res_e3,
        341_905_794,
        1302,
        vec!["cetus::clmm_math::checked_shlw".to_string()],
        "BYTECODE_GROUNDED_SMT2",
        "upper 64 bits zero iff no overflow",
        ";; [BYTECODE_GROUNDED_SMT2]",
        0,
        "deadbeef1234",
        "v0.0.4-sovereign-v13",
        true,
    );
    assert!(bundle_e3.validate().is_ok());
    assert_eq!(
        bundle_e3.causal_and_economic_verdict.evidence_tier,
        EvidenceTier::E3
    );
    let bundle_dir = tmp.join("poc_e3");
    let manifest_path = bundle_e3.write_bundle_dir(&bundle_dir).unwrap();
    assert!(manifest_path.is_file());
    for part in [
        "01_bytecode_modules.json",
        "02_pinned_object_state.json",
        "03_seed_or_ptb.json",
        "04_type_arguments.json",
        "05_oracle_and_clock_inputs.json",
        "06_tool_and_policy_versions.json",
        "07_invariant_spec.json",
        "08_execution_trace.json",
        "09_countercheck_control.json",
        "10_causal_and_economic_verdict.json",
    ] {
        assert!(
            bundle_dir.join(part).is_file(),
            "missing mandatory OfflinePocBundle.v1 part {part}"
        );
    }

    // Sub-threshold E2 technical witness (<= $100) stays E2, NOT E3
    let mut res_e2 = res_e3.clone();
    res_e2.job_id = "JOB-V14-E2".to_string();
    res_e2.delta_accum_usd = 0.0;
    let bundle_e2 = OfflinePocBundleV1::from_verified_result(
        &res_e2,
        341_905_794,
        1302,
        vec![],
        "TARGET_BOUND_COMPANION_SPEC",
        "no permanent DoS",
        "spec",
        0,
        "cafebabe",
        "v0.0.4-sovereign-v13",
        false,
    );
    assert!(bundle_e2.validate().is_ok());
    assert_eq!(
        bundle_e2.causal_and_economic_verdict.evidence_tier,
        EvidenceTier::E2
    );

    // 4. Unified MinimalAiContextPacket roundtrip between search_planner and crates/context-builder
    let pkt = MinimalAiContextPacket {
        task_type: "SEMANTIC_SPEC_SYNTHESIS".to_string(),
        target_slice_ast: "public fun checked_shlw(n: u256): (u256, bool)".to_string(),
        relevant_graph_neighborhood: vec!["kuzu_rel:CALLS".to_string()],
        candidate_property_spec: Some(PropertySpec::new("P1", "shift bound", "(n >> 192) == 0")),
        sophia_trajectory_and_negative_cache: vec!["sophia_skipped=0".to_string()],
        strict_output_schema: "PropertySpecJSON".to_string(),
    };
    let canonical = pkt.to_canonical_context_packet();
    assert!(canonical.is_within_token_budget());
    let roundtripped = MinimalAiContextPacket::from_canonical_context_packet(&canonical);
    assert_eq!(roundtripped.task_type, pkt.task_type);
    assert_eq!(
        roundtripped
            .candidate_property_spec
            .as_ref()
            .unwrap()
            .property_id,
        "P1"
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_kuzu_same_second_atomic_replacement_refreshes_cached_generation() {
    let tmp = unique_tmp_dir("kuzu_atomic_generation");
    let index = tmp.join("index.json");
    let first = r#"{"stats":{"index_complete":true,"query_pages_truncated":[]},"by_target":{"pool::swap":{"hints":["W1:old"]}}}"#;
    let second = first.replace("W1:old", "W1:new"); // identical byte length
    std::fs::write(&index, first).unwrap();
    let mut cache = KuzuHintCache::new(index.clone());
    assert_eq!(
        cache.lookup_index_only("pool", "swap").unwrap().hints,
        ["W1:old"]
    );
    assert_eq!(
        cache.lookup_index_only("pool", "swap").unwrap().outcome,
        KuzuReadOutcome::CachedL2
    );
    let staging = tmp.join("next.json");
    std::fs::write(&staging, &second).unwrap();
    // Force identical modification time and byte length; this catches both
    // whole-second and nanosecond mtime cache keys.
    let old_mtime = std::fs::metadata(&index).unwrap().modified().unwrap();
    std::fs::OpenOptions::new()
        .write(true)
        .open(&staging)
        .unwrap()
        .set_times(std::fs::FileTimes::new().set_modified(old_mtime))
        .unwrap();
    std::fs::remove_file(&index).unwrap();
    std::fs::rename(&staging, &index).unwrap();
    assert_eq!(
        std::fs::metadata(&index).unwrap().modified().unwrap(),
        old_mtime
    );
    let fresh = cache.lookup_index_only("pool", "swap").unwrap();
    assert_eq!(fresh.outcome, KuzuReadOutcome::FreshIndex);
    assert_eq!(fresh.hints, ["W1:new"]);
    assert_eq!(
        cache.lookup_index_only("pool", "swap").unwrap().outcome,
        KuzuReadOutcome::CachedL2
    );
    std::fs::remove_dir_all(tmp).unwrap();
}

#[test]
fn test_kuzu_truncated_index_fallback_is_not_complete_without_live_db() {
    let tmp = unique_tmp_dir("kuzu_incomplete_fallback");
    let index = tmp.join("index.json");
    std::fs::write(&index, r#"{"stats":{"index_complete":true,"query_pages_truncated":["W2"]},"by_target":{"pool::swap":{"hints":["W2:partial"]}}}"#).unwrap();
    let mut cfg = StorageRouterConfig::default();
    cfg.base_data_dir = tmp.clone();
    cfg.isolated_mode = true;
    cfg.explicit_sophia_override = true;
    cfg.active_mode = DataPlaneMode::LocalKuzuOffline;
    cfg.kuzu_db_path = tmp.join("absent_kuzu_l2_db");
    let router = StorageRouter::new(cfg);
    let mut cache = KuzuHintCache::new(index);
    assert!(cache.lookup_index_only("pool", "swap").is_none());
    let degraded = cache.lookup_w1_w10_hints(&router, "pool", "swap");
    assert!(
        degraded.outcome == KuzuReadOutcome::IndexUnavailableFailClosed
            || degraded.outcome == KuzuReadOutcome::LockedDegraded
    );
    assert!(degraded.hints.is_empty());
    assert!(
        degraded
            .source_detail
            .contains("kuzu_index_query_pages_truncated")
            || degraded.source_detail.contains("kuzu_db_not_found")
    );
    let backoff = cache.lookup_w1_w10_hints(&router, "pool", "swap");
    assert!(
        backoff.outcome == KuzuReadOutcome::IndexUnavailableFailClosed
            || backoff.outcome == KuzuReadOutcome::LockedDegraded
    );
    assert!(backoff.hints.is_empty());
    std::fs::remove_dir_all(tmp).unwrap();
}

#[test]
fn test_movy_code_fb_failed_tool_does_not_advance_target_digest_baseline() {
    use shadow_rust_controller::bandit_policy::{
        build_target_coverage_key, parse_movy_eval_metrics_file,
    };

    let temp = unique_tmp_dir("movy_failed_tool_coverage");
    let path = temp.join("eval.jsonl");
    std::fs::write(
        &path,
        concat!(
            "{\"coverage_hits\":0,\"code_fb_edges_hit\":73,\"code_fb_edges_total\":16384,\"executions_total\":900000}\n",
            "{\"code_fb_edges_h" // interrupted write: parser uses last complete record
        ),
    )
    .unwrap();
    let parsed = parse_movy_eval_metrics_file(&path).expect("complete Movy row");
    assert_eq!(parsed.validated_unique_edges, 73);
    assert_eq!(parsed.executions_total, 900_000);
    let cetus_v1 = build_target_coverage_key("cetus_clmm", "0xdigest_a");
    let cetus_v2 = build_target_coverage_key("cetus_clmm", "0xdigest_b");
    let deepbook_v1 = build_target_coverage_key("deepbook", "0xdigest_a");
    let mut bandit = Ucb1Bandit::new(std::f64::consts::SQRT_2);

    for (status, exit_code) in [("Timeout", 124), ("ToolUnavailable", 127)] {
        let decision = evaluate_bandit_outcome(
            &BanditOutcomeInput {
                arm: ToolArm::MovyFuzzer,
                execution_status: status,
                exit_code,
                formal_verdict: "CounterexampleFound",
                spec_provenance: "NATIVE_EXECUTION",
                witness_present: true, // failed tool cannot create a rewardable witness
                is_e3_bounty: true,
                is_e2_technical_witness: false,
                non_vacuous_proof_verified: false,
                is_first_refutation_for_mission_key: false,
                current_unique_edges: parsed.validated_unique_edges,
                target_key: &cetus_v1,
                retroactive_fp_rejected: false,
                fp_count: 0,
                step: 1,
                error_reason: status,
            },
            &mut bandit.target_coverage_high_water,
            &mut bandit.adapter_health,
        );
        assert_eq!(
            decision.outcome_class,
            BanditOutcomeClass::TechnicalErrorOrTimeout
        );
        assert_eq!(decision.reward, 0.0);
        assert!(!decision.should_record_pull);
        assert_eq!(decision.net_new_unique_edges_delta, 0);
        apply_bandit_outcome_decision(&mut bandit, ToolArm::MovyFuzzer, &decision, 0);
        assert!(!bandit.target_coverage_high_water.contains_key(&cetus_v1));
    }
    assert_eq!(bandit.arms.get(&ToolArm::MovyFuzzer).unwrap().pulls, 0);

    for (key, edges, expected_delta) in [
        (&cetus_v1, 73, 73),
        (&cetus_v1, 73, 0),
        (&deepbook_v1, 73, 73),
        (&cetus_v2, 73, 73),
    ] {
        let decision = evaluate_bandit_outcome(
            &BanditOutcomeInput {
                arm: ToolArm::MovyFuzzer,
                execution_status: "Completed",
                exit_code: 0,
                formal_verdict: "Inconclusive",
                spec_provenance: "NATIVE_EXECUTION",
                witness_present: false,
                is_e3_bounty: false,
                is_e2_technical_witness: false,
                non_vacuous_proof_verified: false,
                is_first_refutation_for_mission_key: false,
                current_unique_edges: edges,
                target_key: key,
                retroactive_fp_rejected: false,
                fp_count: 0,
                step: 2,
                error_reason: "",
            },
            &mut bandit.target_coverage_high_water,
            &mut bandit.adapter_health,
        );
        assert_eq!(decision.net_new_unique_edges_delta, expected_delta);
        assert_eq!(decision.reward > 0.0, expected_delta > 0);
    }
    assert_eq!(bandit.target_coverage_high_water.len(), 3);
    let _ = std::fs::remove_dir_all(temp);
}

#[test]
fn test_v14_p0_eval_jsonl_code_fb_net_delta_refutation_and_sqlite_parity() {
    use shadow_rust_controller::bandit_policy::{
        build_target_coverage_key, parse_movy_eval_metrics_file, parse_movy_eval_metrics_str,
    };
    use shadow_rust_controller::scheduler::Ucb1BiTelemetryRow;
    use shadow_rust_controller::storage_router::SophiaMissionKey;

    let tmp = unique_tmp_dir("p0_eval_sqlite_parity");
    let eval_jsonl = tmp.join("eval.jsonl");
    let telem_jsonl = tmp.join("ucb1_bi_telemetry.jsonl");
    let db_path = tmp.join("asi_arch_memory.db");

    // 1. Live-like eval.jsonl without code_fb and with huge cumulative executions_total -> 0 validated edges, 0.0 reward!
    std::fs::write(
        &eval_jsonl,
        r#"{"instructions_sum":104013354,"coverage_hits":0,"executions_total":713195,"seeds_counts":315,"abort_seeds":711574,"crashes_count":3,"cycle":8030,"timestamp":1795123338601}
"#,
    )
    .unwrap();
    let parsed_legacy =
        parse_movy_eval_metrics_file(&eval_jsonl).expect("legacy eval.jsonl must parse");
    assert_eq!(parsed_legacy.executions_total, 713_195);
    assert!(!parsed_legacy.code_fb_valid);
    assert_eq!(
        parsed_legacy.validated_unique_edges, 0,
        "cumulative executions_total MUST NEVER be used as unique edge coverage"
    );

    // 2. Corrupted code_fb metrics (hit > total or hit > 0 with total == 0) MUST be rejected -> 0 edges
    let corrupted_gt = parse_movy_eval_metrics_str(
        r#"{"code_fb_edges_hit":99999,"code_fb_edges_total":16384,"executions_total":500}"#,
        false,
    )
    .unwrap();
    assert!(!corrupted_gt.code_fb_valid);
    assert_eq!(corrupted_gt.validated_unique_edges, 0);

    let corrupted_zero_tot = parse_movy_eval_metrics_str(
        r#"{"code_fb_edges_hit":12,"code_fb_edges_total":0,"executions_total":500}"#,
        false,
    )
    .unwrap();
    assert!(!corrupted_zero_tot.code_fb_valid);
    assert_eq!(corrupted_zero_tot.validated_unique_edges, 0);

    // Corrupted negative code_fb_edges_hit must NOT silently fall back to coverage_hits
    let corrupted_neg = parse_movy_eval_metrics_str(
        r#"{"code_fb_edges_hit":-5,"code_fb_edges_total":16384,"coverage_hits":99,"executions_total":500}"#,
        false,
    )
    .unwrap();
    assert!(!corrupted_neg.code_fb_valid);
    assert_eq!(corrupted_neg.validated_unique_edges, 0);

    // Truncated partial final line in eval.jsonl must recover the previous valid JSON object
    let truncated_jsonl = concat!(
        r#"{"instructions_sum":1000,"coverage_hits":88,"code_fb_edges_hit":88,"code_fb_edges_total":16384,"executions_total":5000,"timestamp":1795123100}"#,
        "\n",
        r#"{"instructions_sum":1200,"code_fb_edges_h"#
    );
    let recovered = parse_movy_eval_metrics_str(truncated_jsonl, true)
        .expect("truncated tail must recover last valid line");
    assert!(recovered.code_fb_valid);
    assert_eq!(recovered.validated_unique_edges, 88);

    // 3. Per-(worker_target, code_fingerprint) net-new Class 2 coverage delta + anti-cross-function-farming + upgrade reset
    let mut bandit = Ucb1Bandit::new(std::f64::consts::SQRT_2);
    let key_v1 = build_target_coverage_key("cetus_clmm", "0xdigest_v1");
    let key_v2 = build_target_coverage_key("cetus_clmm", "0xdigest_v2");
    assert_ne!(key_v1, key_v2);

    // Step 1: legacy zero-coverage eval with 713,195 execs -> StagnantRepeat (0.0)
    let d_zero = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::MovyFuzzer,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "CounterexampleFound",
            spec_provenance: "NATIVE_EXECUTION",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: parsed_legacy.validated_unique_edges,
            target_key: &key_v1,
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 1,
            error_reason: "",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(d_zero.outcome_class, BanditOutcomeClass::StagnantRepeat);
    assert_eq!(d_zero.reward, 0.0);
    apply_bandit_outcome_decision(&mut bandit, ToolArm::MovyFuzzer, &d_zero, 0);

    // Step 2: Movy writes real code_fb_edges_hit=120, code_fb_edges_total=16384 -> Class 2 [0.10, 0.25]
    std::fs::OpenOptions::new()
        .append(true)
        .open(&eval_jsonl)
        .and_then(|mut f| {
            use std::io::Write;
            writeln!(
                f,
                r#"{{"instructions_sum":110000000,"coverage_hits":120,"code_fb_edges_hit":120,"code_fb_edges_total":16384,"executions_total":750000,"cycle":8040,"timestamp":1795123348601}}"#
            )
        })
        .unwrap();
    let parsed_cov1 = parse_movy_eval_metrics_file(&eval_jsonl).unwrap();
    assert!(parsed_cov1.code_fb_valid);
    assert_eq!(parsed_cov1.code_fb_edges_hit, Some(120));
    assert_eq!(parsed_cov1.code_fb_edges_total, Some(16384));
    assert_eq!(parsed_cov1.validated_unique_edges, 120);

    let d_cov1 = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::MovyFuzzer,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "Inconclusive",
            spec_provenance: "NATIVE_EXECUTION",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: parsed_cov1.validated_unique_edges,
            target_key: &key_v1,
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 2,
            error_reason: "",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(
        d_cov1.outcome_class,
        BanditOutcomeClass::NewRelevantCoverage
    );
    assert_eq!(d_cov1.net_new_unique_edges_delta, 120);
    assert!(d_cov1.reward >= 0.10 && d_cov1.reward <= 0.25);
    apply_bandit_outcome_decision(&mut bandit, ToolArm::MovyFuzzer, &d_cov1, 0);

    // Step 3: Executions jump to 1,200,000, but code_fb_edges_hit stays 120 -> delta == 0 -> StagnantRepeat (0.0)
    std::fs::OpenOptions::new()
        .append(true)
        .open(&eval_jsonl)
        .and_then(|mut f| {
            use std::io::Write;
            writeln!(
                f,
                r#"{{"instructions_sum":190000000,"coverage_hits":120,"code_fb_edges_hit":120,"code_fb_edges_total":16384,"executions_total":1200000,"cycle":8100,"timestamp":1795123398601}}"#
            )
        })
        .unwrap();
    let parsed_stag = parse_movy_eval_metrics_file(&eval_jsonl).unwrap();
    assert_eq!(parsed_stag.executions_total, 1_200_000);
    assert_eq!(parsed_stag.validated_unique_edges, 120);
    let d_stag = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::MovyFuzzer,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "Inconclusive",
            spec_provenance: "NATIVE_EXECUTION",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: parsed_stag.validated_unique_edges,
            target_key: &key_v1,
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 3,
            error_reason: "",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(d_stag.outcome_class, BanditOutcomeClass::StagnantRepeat);
    assert_eq!(d_stag.reward, 0.0);
    assert_eq!(d_stag.net_new_unique_edges_delta, 0);

    // Step 4: Package upgrade (new code_fingerprint key_v2) starts fresh baseline for code_fb_edges_hit=40
    let d_v2 = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::MovyFuzzer,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "Inconclusive",
            spec_provenance: "NATIVE_EXECUTION",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: 40,
            target_key: &key_v2,
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 4,
            error_reason: "",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(d_v2.outcome_class, BanditOutcomeClass::NewRelevantCoverage);
    assert_eq!(d_v2.net_new_unique_edges_delta, 40);

    // 4. First grounded 6-tuple SophiaMissionKey refutation -> Class 3 (0.30) ONCE; repeat/calibration/ungrounded -> 0.0
    let seed = ConcreteExecutionSeed4D::new_canonical(
        "Cetus",
        "clmm_math",
        "checked_shlw",
        "0xdigest_v1",
        341_905_794,
        1,
        0,
    );
    let mk = SophiaMissionKey::from_seed(&seed, Some("PROP_SHLW_01"), "v0.0.4-sovereign-v13");
    let mk_hash = mk.compute_hash();
    let mut refuted_keys: HashSet<String> = HashSet::new();

    let d_ref1 = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::SuiMoveProver,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "Verified",
            spec_provenance: "TARGET_BOUND_COMPANION_SPEC",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: true,
            is_first_refutation_for_mission_key: !refuted_keys.contains(&mk_hash),
            current_unique_edges: 0,
            target_key: &key_v1,
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 5,
            error_reason: "",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(
        d_ref1.outcome_class,
        BanditOutcomeClass::RefutedByProofOrTrace
    );
    assert_eq!(d_ref1.reward, 0.30);
    assert!(d_ref1.trigger_sophia_negative_cache);
    refuted_keys.insert(mk_hash.clone());
    apply_bandit_outcome_decision(&mut bandit, ToolArm::SuiMoveProver, &d_ref1, 0);

    // Second refutation on identical 6-tuple -> 0.0
    let d_ref2 = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::SuiMoveProver,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: "Verified",
            spec_provenance: "TARGET_BOUND_COMPANION_SPEC",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: true,
            is_first_refutation_for_mission_key: !refuted_keys.contains(&mk_hash),
            current_unique_edges: 0,
            target_key: &key_v1,
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 6,
            error_reason: "",
        },
        &mut bandit.target_coverage_high_water,
        &mut bandit.adapter_health,
    );
    assert_eq!(d_ref2.outcome_class, BanditOutcomeClass::StagnantRepeat);
    assert_eq!(d_ref2.reward, 0.0);

    // Calibrated & ungrounded runs MUST stay at 0.0
    for (prov, tgt) in [
        (
            "CALIBRATION_HARNESS",
            "Cetus::clmm_math::checked_shlw@@0xdigest_v1",
        ),
        (
            "TARGET_BOUND_COMPANION_SPEC",
            "navi_prime_defensive_audit::borrow@@0x1111",
        ),
        (
            "MODEL_TEMPLATE_UNGROUNDED",
            "Cetus::pool::swap@@0xdigest_v1",
        ),
    ] {
        let d_guard = evaluate_bandit_outcome(
            &BanditOutcomeInput {
                arm: ToolArm::SuiMoveProver,
                execution_status: "Completed",
                exit_code: 0,
                formal_verdict: "Verified",
                spec_provenance: prov,
                witness_present: false,
                is_e3_bounty: false,
                is_e2_technical_witness: false,
                non_vacuous_proof_verified: true,
                is_first_refutation_for_mission_key: true,
                current_unique_edges: 500,
                target_key: tgt,
                retroactive_fp_rejected: false,
                fp_count: 0,
                step: 7,
                error_reason: "",
            },
            &mut bandit.target_coverage_high_water,
            &mut bandit.adapter_health,
        );
        assert_eq!(
            d_guard.reward, 0.0,
            "calibrated/ungrounded ({prov}, {tgt}) must get 0.0"
        );
    }

    // 5. End-to-End parity: eval metric -> class -> Ucb1BiTelemetryRow -> SQLite strategy_bandit_history + state reload
    let mut cfg = StorageRouterConfig::default();
    cfg.base_data_dir = tmp.clone();
    cfg.sophia_db_path = db_path.clone();
    cfg.cognee_feedback_path = tmp.join("cognee_feedback.json");
    cfg.isolated_mode = true;
    cfg.telemetry_dir = Some(tmp.clone());
    let router = StorageRouter::new(cfg);

    let bonus = bandit.compute_exploration_bonus(ToolArm::MovyFuzzer);
    assert!(bonus.is_finite() && bonus >= 0.0);

    let row_cov = Ucb1BiTelemetryRow {
        run_id: "RUN-P0-COV1".to_string(),
        source_revision: "v0.0.4-sovereign".to_string(),
        mission_id: "M-P0-COV1".to_string(),
        d1_protocol: "Cetus".to_string(),
        d2_triplet: "DT_1_MATH".to_string(),
        arm_name: ToolArm::MovyFuzzer.name().to_string(),
        discounted_pulls: bandit
            .arms
            .get(&ToolArm::MovyFuzzer)
            .unwrap()
            .discounted_pulls,
        empirical_mean: bandit
            .arms
            .get(&ToolArm::MovyFuzzer)
            .unwrap()
            .empirical_mean,
        exploration_bonus: bonus,
        cognee_penalty: 0.0,
        ucb_score: 0.85,
        measured_reward: d_cov1.reward,
        coverage_delta_bps: ((d_cov1.net_new_unique_edges_delta as f64 / 16384.0) * 10_000.0)
            .round() as u32,
        witness_status: "CLEAN_EXECUTION".to_string(),
        duration_ms: 1200,
        timestamp_utc: chrono::Utc::now().to_rfc3339(),
        // PKG-165 T1: real-execution binding fields (legacy raw writer path;
        // the checked writer is covered by the pkg165_t1_rust_track suite).
        generation: 1,
        package_digest: "0xv14-parity-test-package".to_string(),
        real_execution: true,
        exit_code: Some(0),
    };
    row_cov.append_bi_telemetry_jsonl(&telem_jsonl).unwrap();

    router
        .persist_bandit_state(
            &bandit,
            ToolArm::MovyFuzzer.name(),
            d_cov1.reward,
            d_cov1.reward.clamp(0.0, 1.0),
            "MATH",
            "JOB-P0-COV1",
            "NATIVE_EXECUTION",
        )
        .expect("persist Class 2 state to SQLite");
    router
        .persist_bandit_state(
            &bandit,
            ToolArm::SuiMoveProver.name(),
            d_ref1.reward,
            d_ref1.reward.clamp(0.0, 1.0),
            "MATH",
            "JOB-P0-REF1",
            "TARGET_BOUND_COMPANION_SPEC",
        )
        .expect("persist Class 3 state to SQLite");

    // Read back persisted SQLite history & compare exact reward parity against telemetry
    let py = ["python3", "python"]
        .into_iter()
        .find(|p| {
            std::process::Command::new(p)
                .arg("--version")
                .output()
                .is_ok()
        })
        .unwrap_or("python3");
    let out = std::process::Command::new(py)
        .args([
            "-c",
            "import json, sqlite3, sys; c=sqlite3.connect(sys.argv[1]); rows=c.execute('SELECT arm_id, mission_key, raw_reward, clipped_reward FROM strategy_bandit_history ORDER BY id').fetchall(); st=c.execute(\"SELECT state_json FROM strategy_bandit_state WHERE state_id='rust_ucb1_bandit'\").fetchone()[0]; print(json.dumps({'rows': rows, 'state': json.loads(st)}))",
            db_path.to_str().unwrap(),
        ])
        .output()
        .expect("read back SQLite bandit history");
    assert!(
        out.status.success(),
        "sqlite check failed: {}",
        String::from_utf8_lossy(&out.stderr)
    );
    let db_json: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    let rows = db_json["rows"].as_array().unwrap();
    assert_eq!(rows.len(), 2);
    assert_eq!(rows[0][0].as_str().unwrap(), "Movy_Fuzzer");
    assert_eq!(rows[0][1].as_str().unwrap(), "JOB-P0-COV1");
    let telem_txt = std::fs::read_to_string(&telem_jsonl).expect("telemetry jsonl must exist");
    let telem_parsed: serde_json::Value =
        serde_json::from_str(telem_txt.lines().next().unwrap()).unwrap();
    let telem_reward = telem_parsed["measured_reward"].as_f64().unwrap();
    assert!((rows[0][3].as_f64().unwrap() - telem_reward).abs() < 1e-9);
    assert!((telem_reward - d_cov1.reward).abs() < 1e-9);
    assert_eq!(rows[1][0].as_str().unwrap(), "Sui_Move_Prover");
    assert!((rows[1][3].as_f64().unwrap() - 0.30).abs() < 1e-9);

    // Cold-restart reload restores target_coverage_high_water keyed by (target_id, code_fingerprint)
    let mut reloaded = Ucb1Bandit::new(std::f64::consts::SQRT_2);
    assert!(reloaded.load_from_sqlite_state_json(&db_json["state"]));
    assert_eq!(
        reloaded.target_coverage_high_water.get(&key_v1).copied(),
        Some(120)
    );
    assert_eq!(
        reloaded.target_coverage_high_water.get(&key_v2).copied(),
        Some(40)
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[tokio::test]
async fn test_v14_p0_dead_end_refuted_sets_sophia_negative_cache_without_cognee_fp_penalty() {
    use shadow_rust_controller::storage_router::SophiaMissionKey;

    let tmp = unique_tmp_dir("p0_dead_end_no_cognee_fp");
    let db_path = tmp.join("asi_arch_memory.db");
    let mut cfg = StorageRouterConfig::default();
    cfg.base_data_dir = tmp.clone();
    cfg.sophia_db_path = db_path.clone();
    cfg.cognee_feedback_path = tmp.join("cognee_feedback.json");
    cfg.isolated_mode = true;
    cfg.telemetry_dir = Some(tmp.clone());
    let router = StorageRouter::new(cfg);

    let seed = ConcreteExecutionSeed4D::new_canonical(
        "Cetus",
        "clmm_math",
        "checked_shlw",
        "0xdigest_ref_v1",
        341_905_794,
        1,
        0,
    );
    let mk = SophiaMissionKey::from_seed(&seed, Some("PROP_SHLW_REF_01"), "v0.0.4-sovereign-v13");

    let (ep_cnt, ev_cnt, _neo_ok) = router
        .record_daemon_iteration_with_mission_key(
            "JOB-P0-REF-01",
            "PROP_SHLW_REF_01",
            "Cetus",
            "clmm_math",
            "checked_shlw",
            1,
            "Sui_Move_Prover",
            "Sui_Move_Prover",
            0.30,
            1.10,
            "DEAD_END_REFUTED",
            &mk,
            &[],
        )
        .await
        .expect("record DEAD_END_REFUTED episode");
    assert!(ep_cnt >= 1 && ev_cnt >= 1);

    let mut py = "python3";
    for cand in ["python3", "python"] {
        if tokio::process::Command::new(cand)
            .arg("--version")
            .output()
            .await
            .is_ok()
        {
            py = cand;
            break;
        }
    }
    let out = tokio::process::Command::new(py)
        .args([
            "-c",
            "import json, sqlite3, sys; c=sqlite3.connect(sys.argv[1]); ep=c.execute('SELECT verdict, negative_cache FROM sophia_episodes').fetchall(); ev=c.execute('SELECT property_status, is_false_positive FROM cognee_telemetry_events').fetchall(); print(json.dumps({'ep': ep, 'ev': ev}))",
            db_path.to_str().unwrap(),
        ])
        .output()
        .await
        .expect("query SQLite");
    assert!(out.status.success());
    let j: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(j["ep"][0][0].as_str().unwrap(), "DEAD_END_REFUTED");
    assert_eq!(
        j["ep"][0][1].as_i64().unwrap(),
        1,
        "DEAD_END_REFUTED must populate Sophia negative_cache"
    );
    assert_eq!(j["ev"][0][0].as_str().unwrap(), "DEAD_END_REFUTED");
    assert_eq!(
        j["ev"][0][1].as_i64().unwrap(),
        0,
        "Valid Class 3 DEAD_END_REFUTED must NOT set cognee_telemetry_events.is_false_positive = 1"
    );

    // Reload feedback state: topology IS in refuted_topologies, and Sui_Move_Prover has ZERO Cognee FP penalty!
    let fb = router.load_persisted_feedback_state();
    assert!(fb.refuted_topologies.contains(&mk.compute_hash()));
    assert_eq!(
        fb.arm_penalty_offsets
            .get("Sui_Move_Prover")
            .copied()
            .unwrap_or(0.0),
        0.0,
        "Sui_Move_Prover must receive 0.0 Cognee FP penalty after valid grounded refutation"
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_v14_p1_domain_knowledge_graphnosis_movy_oracle_and_19b9e17_crates() {
    use shadow_rust_controller::dual_graph::AssertionStatus;
    use shadow_rust_controller::invariant_synthesizer::{
        DomainKnowledgeIndex, MarkovInvariantSynthesizer,
    };
    use shadow_rust_controller::mission_filter::{
        collect_live_movy_hotspots, expand_hotspot_and_coupling_priorities,
        select_next_adaptive_mission_idx,
    };
    use shadow_rust_controller::storage_router::PersistedFeedbackState;

    // 1. Load real repo DomainKnowledgeIndex (`94` catalog via shadow_domain + `12` seeds +
    //    `8` domain_sources + `8` couplings + Graphnosis `.gai` 160n/92e/16a)
    let root = DomainKnowledgeIndex::resolve_workspace_root(std::path::Path::new("."));
    let idx = DomainKnowledgeIndex::load_from_root(&root);
    assert!(
        idx.catalog_patterns.len() >= 90,
        "Expected >=90 real catalog patterns from shadow_domain, got {}",
        idx.catalog_patterns.len()
    );
    assert_eq!(
        idx.defect_classes.len(),
        30,
        "canonical_30_defect_classes must return 30"
    );
    assert_eq!(
        idx.canonical_protocols.len(),
        14,
        "canonical_14_protocols must return 14"
    );
    assert!(
        idx.seed_records.len() >= 10,
        "Expected >=10 local seed records, got {}",
        idx.seed_records.len()
    );
    assert!(
        idx.domain_sources.len() >= 8,
        "Expected >=8 domain_sources benchmarks, got {}",
        idx.domain_sources.len()
    );
    assert_eq!(
        idx.couplings.len(),
        8,
        "Expected 8 cross-protocol couplings"
    );
    assert!(
        idx.graphnosis_nodes_count >= 150
            && idx.graphnosis_edges_count >= 90
            && idx.graphnosis_assertions_count >= 16,
        "Expected Graphnosis .gai >=150n/90e/16a, got {}n/{}e/{}a",
        idx.graphnosis_nodes_count,
        idx.graphnosis_edges_count,
        idx.graphnosis_assertions_count
    );

    // 2. MarkovInvariantSynthesizer matches real Cetus pattern + Graphnosis + emits custom Movy oracle
    let tmp = unique_tmp_dir("p1_domain_oracle");
    let pkg_dir = tmp.join("cetus_pkg");
    std::fs::create_dir_all(pkg_dir.join("sources")).unwrap();
    std::fs::write(
        pkg_dir.join("sources/clmm_math.move"),
        "module cetus_clmm::clmm_math {\n    public fun checked_shlw(n: u256): (u256, bool) {\n        let mask = 0xffffffffffffffff << 192;\n        if (n > mask) { return (0, true) };\n        (n << 64, false)\n    }\n}\n",
    )
    .unwrap();
    let seed = ConcreteExecutionSeed4D::new_canonical(
        "Cetus",
        "clmm_math",
        "checked_shlw",
        "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        341_905_794,
        1,
        0,
    );
    let mut synth = MarkovInvariantSynthesizer::with_knowledge_root(&root);
    let policy = DirichletMarkovPolicy::default();
    let archive = MapElitesArchive::default();
    let plan = synth.synthesize_next_plan(
        &pkg_dir,
        &seed,
        &policy,
        &archive,
        &[],
        &["kuzu_rel:WRITES_SHARED->Pool".to_string()],
        &[],
    );
    assert!(plan.smt_plan.is_grounded());
    assert!(
        plan.matched_domain_pattern_ids
            .iter()
            .any(|p| p == "DOM-CETUS-SHLW-001"),
        "Expected DOM-CETUS-SHLW-001 in {:?}",
        plan.matched_domain_pattern_ids
    );
    assert!(
        !plan.matched_graphnosis_props.is_empty(),
        "Expected Graphnosis property match for Cetus::clmm_math::checked_shlw"
    );
    assert!(
        !plan.matched_coupling_partners.is_empty(),
        "Expected coupled partner protocols for Cetus"
    );
    let oracle_src = plan
        .custom_movy_oracle_move
        .as_deref()
        .expect("custom Movy --extra-sources oracle must be synthesized");
    assert!(oracle_src.contains("module 0xdeadbeef::shadow_oracle_clmm_math;"));
    assert!(oracle_src.contains("movy_pre_checked_shlw"));
    assert!(oracle_src.contains("movy_post_checked_shlw"));
    assert!(oracle_src.contains("oracle::crash_because"));

    // 3. Live Movy hotspot collection + coupling expansion steers mission selector onto hot targets
    let runs_dir = tmp.join("movy_runs");
    let navi_out = runs_dir.join("navi_prime/output_latest");
    let cold_out = runs_dir.join("deepbook/output_latest");
    let corrupt_out = runs_dir.join("x_oracle/output_latest");
    std::fs::create_dir_all(&navi_out).unwrap();
    std::fs::create_dir_all(&cold_out).unwrap();
    std::fs::create_dir_all(&corrupt_out).unwrap();
    std::fs::write(
        navi_out.join("eval.json"),
        r#"{"cycles":60,"executions_total":5970,"code_fb_edges_hit":380,"code_fb_edges_total":16384,"crashes_count":1}"#,
    )
    .unwrap();
    std::fs::write(
        cold_out.join("eval.json"),
        r#"{"cycles":10,"executions_total":999999,"code_fb_edges_hit":0,"code_fb_edges_total":16384,"crashes_count":0}"#,
    )
    .unwrap();
    std::fs::write(
        corrupt_out.join("eval.json"),
        r#"{"cycles":5,"executions_total":500,"code_fb_edges_hit":99999,"code_fb_edges_total":16384,"crashes_count":0}"#,
    )
    .unwrap();
    let hotspots = collect_live_movy_hotspots(&runs_dir);
    assert_eq!(
        hotspots.len(),
        1,
        "Zero-edge and corrupted hit>total workers must not become hotspots"
    );
    assert_eq!(hotspots[0].worker_target, "navi_prime");
    assert_eq!(hotspots[0].code_fb_edges_hit, 380);
    assert_eq!(hotspots[0].crashes_count, 1);

    let expanded = expand_hotspot_and_coupling_priorities(&hotspots, &idx);
    assert!(expanded.iter().any(|x| x.eq_ignore_ascii_case("navi")));
    assert!(
        expanded
            .iter()
            .any(|x| x.to_ascii_lowercase().contains("pyth")
                || x.to_ascii_lowercase().contains("cetus")),
        "Coupling expansion for navi_prime must pull in partner protocols: {:?}",
        expanded
    );

    let missions = vec![
        ConcreteExecutionSeed4D::new_canonical(
            "DeepBook_v3",
            "pricing_config",
            "get_fee",
            "0xdee9",
            341_905_794,
            1,
            0,
        ),
        ConcreteExecutionSeed4D::new_canonical(
            "NAVI_Prime",
            "lending",
            "borrow",
            "0xd899",
            341_905_794,
            2,
            0,
        ),
    ];
    let sel = select_next_adaptive_mission_idx(
        &missions,
        &[("Tier1", &[0, 1])],
        1,
        None,
        false,
        &PersistedFeedbackState::default(),
        &std::collections::HashMap::new(),
        &expanded,
        "v0.0.4-sovereign-v13",
    );
    assert_eq!(
        sel.mission_idx, 1,
        "Hotspot + coupling priority must steer selector onto NAVI_Prime over cold DeepBook getter"
    );

    // 4. DualGraph Kuzu SHM v2 ingestion + finding/coverage feedback -> derived AutoComboCandidates
    let mut dg = DualGraphState::new();
    let added = dg.ingest_kuzu_hints_as_protocol_edges(
        "NAVI_Prime",
        "lending",
        "borrow",
        &[
            "kuzu_rel:WRITES_SHARED->Storage".to_string(),
            "kuzu_rel:READS_FEED->PriceOracle".to_string(),
        ],
        "0xd899",
    );
    assert_eq!(added, 2);
    let derived = dg.record_finding_or_coverage_feedback(
        "NAVI_Prime",
        "lending",
        "borrow",
        "0xd899",
        "Movy_Concolic",
        AssertionStatus::Confirmed,
        &["sha256:abc123".to_string()],
        &["Pyth Oracle".to_string(), "Cetus".to_string()],
        0.90,
        1_795_128_000,
    );
    assert_eq!(derived.len(), 2);
    assert!(dg
        .execution_nodes
        .contains_key("EXEC::Movy_Concolic::NAVI_Prime::lending::borrow"));
    assert!(dg
        .execution_edges
        .iter()
        .any(|e| e.relation == "CONFIRMED_WITNESS_ON"));
    assert!(dg
        .execution_edges
        .iter()
        .any(|e| e.relation == "COUPLED_PARTNER_STEER"));

    // 5. Original 19b9e17 crates (`shadow_campaign_controller`, `shadow_replay`, `shadow_validators`) active API check
    let mk_stats = shadow_campaign_controller::markov::AbsorbingMarkovSystem::compute_statistics();
    assert!((mk_stats.base_expected_steps - 3.529).abs() < 0.01);
    assert!((shadow_replay::compute_net_accumulation(250.0, 0.25, 0.75) - 249.0).abs() < 1e-9);
    let wit = shadow_validators::seed_feedback::Z3BitVectorWitness::new_u256(
        "pre_val",
        "0x0000000000000001000000000000000000000000000000000000000000000000",
        "shlw_boundary",
    );
    let concolic_seeds =
        shadow_validators::seed_feedback::Z3SeedFeedbackTransmuter::transmute_to_concolic_seeds(&[
            wit,
        ]);
    assert_eq!(concolic_seeds.len(), 3);

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_v14_p2_rev_domain_groups_smt_fixes_bayes_markov_ucb1_and_rule7() {
    use shadow_rust_controller::bandit_policy::{
        build_arm_eligibility_mask, AdapterHealthRegistry,
    };
    use shadow_rust_controller::invariant_synthesizer::{
        synthesize_grounded_smt2_from_source, DomainKnowledgeIndex,
    };
    use shadow_rust_controller::mission_filter::{
        collect_live_movy_hotspots, select_next_adaptive_mission_idx,
    };
    use shadow_rust_controller::result_schema::{
        compute_two_witness_posterior, ExecutionStatus, NormalizedResult, PropertyStatus,
    };
    use shadow_rust_controller::scheduler::{StrategyFamilyBandit, ToolArm, Ucb1Bandit};
    use shadow_rust_controller::storage_router::{
        PersistedFeedbackState, StorageRouter, StorageRouterConfig,
    };

    // 1. DomainKnowledgeIndex: all 3 Groups + 796 missions + 167 clean advisories + 5 stores + stub filtering
    let root = DomainKnowledgeIndex::resolve_workspace_root(std::path::Path::new("."));
    let idx = DomainKnowledgeIndex::load_from_root(&root);
    assert_eq!(idx.catalog_patterns.len(), 94);
    assert_eq!(idx.valid_catalog_patterns_count(), 82);
    assert_eq!(idx.placeholder_stub_patterns_count(), 12);
    assert!(
        idx.group1_findings.len() >= 1100,
        "Expected >=1100 Group-1 findings from domain_group1_move_findings.json, got {}",
        idx.group1_findings.len()
    );
    assert_eq!(
        idx.group2_templates.len(),
        20,
        "Expected 20 Group-2 PropertySpec templates"
    );
    assert_eq!(
        idx.group3_calibration_pairs.len(),
        16,
        "Expected 16 Group-3 calibration pairs"
    );
    assert_eq!(
        idx.triplet_missions_796.len(),
        796,
        "Expected 796 3-tier missions"
    );
    assert!(
        idx.clean_move_advisories_count >= 150,
        "Expected >=150 clean Move/Sui advisories, got {}",
        idx.clean_move_advisories_count
    );
    assert_eq!(
        idx.loaded_knowledge_stores.len(),
        5,
        "Expected all 5 knowledge_stores manifests loaded: {:?}",
        idx.loaded_knowledge_stores
    );

    // 2. No protocol-only blind match & zero DOM-INV-DOMAIN-83..94 stub pollution + Kuzu W1..W10 mapping
    let blind_match = idx.match_for_target("Cetus", "unrelated_mod", "unrelated_fn", &[]);
    assert!(
        !blind_match
            .matched_pattern_ids
            .iter()
            .any(|p| p == "DOM-CETUS-SHLW-001"),
        "Protocol-only match must NOT blind-match DOM-CETUS-SHLW-001: {:?}",
        blind_match.matched_pattern_ids
    );
    let real_match = idx.match_for_target(
        "Cetus",
        "clmm_math",
        "checked_shlw",
        &[
            "W1:arithmetic_shift".to_string(),
            "W4:oracle_lag".to_string(),
        ],
    );
    assert!(real_match
        .matched_pattern_ids
        .iter()
        .any(|p| p == "DOM-CETUS-SHLW-001"));
    assert!(
        !real_match
            .matched_pattern_ids
            .iter()
            .any(|p| p.starts_with("DOM-INV-DOMAIN-8") || p.starts_with("DOM-INV-DOMAIN-9")),
        "Corrupt stub patterns DOM-INV-DOMAIN-83..94 must never match: {:?}",
        real_match.matched_pattern_ids
    );
    assert!(!real_match.matched_template_ids.is_empty());
    assert!(!real_match.matched_template_intents.is_empty());
    assert!(!real_match.matched_calibration_ids.is_empty());
    assert!(!real_match.matched_796_combo_ids.is_empty());
    let kuzu_tids = DomainKnowledgeIndex::map_kuzu_w_hints_to_template_ids(&[
        "W1:writes_shared".to_string(),
        "W2:upgrade_cap".to_string(),
        "W3:rounding_farm_mul_div".to_string(),
        "W4:pyth_oracle".to_string(),
    ]);
    assert!(kuzu_tids.contains(&"CAP-01"));
    assert!(kuzu_tids.contains(&"UPG-09"));
    assert!(kuzu_tids.contains(&"ORAC-05"));
    assert!(kuzu_tids.contains(&"ARITH-04"));

    // Unavailable Kuzu DB must return honest empty hints (zero fabricated function-name guesses!)
    let tmp = unique_tmp_dir("p2rev_all");
    let mut router_cfg = StorageRouterConfig::default();
    router_cfg.isolated_mode = true;
    router_cfg.kuzu_db_path = tmp.join("nonexistent_kuzu_db");
    router_cfg.sophia_db_path = tmp.join("test_asi.db");
    router_cfg.cognee_feedback_path = tmp.join("test_cognee_fb.json");
    let router = StorageRouter::new(router_cfg);
    let no_kuzu =
        router.query_kuzu_w1_w10_structural_hints("pool_admin", "flash_loan_oracle_price");
    assert!(
        no_kuzu.is_empty(),
        "Unavailable Kuzu DB must never fabricate W1..W4 hints, got {:?}",
        no_kuzu
    );

    // 3. Fixed SMT2 formulas: DOM014 (non-tautological), M8 RAY drift, M2 min_lot>=1000, P8 2-hop, M3 share inflation
    let smt_pkg = tmp.join("smt_pkg");
    std::fs::create_dir_all(smt_pkg.join("sources")).unwrap();
    std::fs::write(
        smt_pkg.join("sources/oracle.move"),
        "module demo::oracle {\n    public fun read_pyth_price(price: u64, conf: u64, publish_time: u64, clock_timestamp: u64): u64 {\n        let lag = clock_timestamp - publish_time;\n        price + lag - conf\n    }\n}\n",
    )
    .unwrap();
    let dom014 =
        synthesize_grounded_smt2_from_source(&smt_pkg, "oracle", "read_pyth_price", &[], &[]);
    let dom014_smt = dom014.smt2_str().expect("DOM014 must ground");
    assert!(
        dom014_smt.contains("bvugt")
            && !dom014_smt.contains("(assert (bvule post_val max_allowed_lag))"),
        "DOM014 without assert! must NOT emit contradictory tautological UNSAT constraints"
    );

    std::fs::write(
        smt_pkg.join("sources/ray.move"),
        "module demo::ray {\n    public fun accrue_ray_index(index: u256, rate: u256): u256 {\n        let ray_scale = 1000000000000000000000000000u256;\n        (index * rate) / ray_scale\n    }\n}\n",
    )
    .unwrap();
    let m8 = synthesize_grounded_smt2_from_source(&smt_pkg, "ray", "accrue_ray_index", &[], &[]);
    let m8_smt = m8.smt2_str().expect("M8 RAY drift must ground");
    assert!(m8_smt.contains("M8_RAY_INDEX_DRIFT"));

    std::fs::write(
        smt_pkg.join("sources/swap.move"),
        "module demo::swap {\n    public fun swap_exact_in(amount_in: u64, reserve_in: u64, reserve_out: u64, fee_bps: u64): u64 {\n        let eff = amount_in * (10000 - fee_bps) / 10000;\n        (eff * reserve_out) / (reserve_in + eff)\n    }\n    public fun multi_hop_route_swap(amount_in: u64, pool_balance: u64, fee_bps: u64): u64 {\n        let fee1 = (amount_in * fee_bps) / 10000;\n        let hop1 = pool_balance + amount_in - fee1;\n        let amount_out = hop1 - fee1;\n        amount_out\n    }\n}\n",
    )
    .unwrap();
    let m2 = synthesize_grounded_smt2_from_source(&smt_pkg, "swap", "swap_exact_in", &[], &[]);
    let m2_smt = m2.smt2_str().expect("M2 swap must ground");
    assert!(
        m2_smt.contains("M2_MUL_DIV_ROUNDING_FEE_ASYMMETRY")
            && (m2_smt.contains("min_lot") || m2_smt.contains("(_ bv1000")),
        "M2 must match generic mul/div and enforce non-dust min_lot >= 1000"
    );
    let p8 =
        synthesize_grounded_smt2_from_source(&smt_pkg, "swap", "multi_hop_route_swap", &[], &[]);
    let p8_smt = p8.smt2_str().expect("P8 2-hop swap must ground");
    assert!(
        p8_smt.contains("P8_MULTIPOOL_FLASH_CONSERVATION")
            && p8_smt.contains("hop1_out")
            && p8_smt.contains("bal_out")
            && p8_smt.contains("bvugt"),
        "P8 must reach P8_MULTIPOOL_FLASH_CONSERVATION and not be shadowed by M2"
    );

    std::fs::write(
        smt_pkg.join("sources/vault.move"),
        "module demo::vault {\n    public fun deposit_mint_shares(amount: u64, total_shares: u64, total_assets: u64): u64 {\n        (amount * total_shares) / total_assets\n    }\n}\n",
    )
    .unwrap();
    let m3 =
        synthesize_grounded_smt2_from_source(&smt_pkg, "vault", "deposit_mint_shares", &[], &[]);
    let m3_smt = m3.smt2_str().expect("M3 vault share inflation must ground");
    assert!(
        m3_smt.contains("M3_SHARE_INFLATION_FIRST_DEPOSITOR")
            && m3_smt.contains("direct_donation_d"),
        "M3 must reach canonical first-depositor share inflation formula and not be shadowed by M2"
    );

    // 4. Rule 7 full 66-char digest parity + real mismatch rejection
    let full_digest = "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb";
    let canonical_seed = ConcreteExecutionSeed4D::new_canonical(
        "Cetus",
        "clmm_math",
        "checked_shlw",
        full_digest,
        341_905_794,
        1,
        0,
    );
    assert_eq!(
        canonical_seed.target_version,
        format!("cp_341905794@{}", full_digest)
    );
    let make_candidate = |tv: String| NormalizedResult {
        job_id: "JOB-P2REV-1".to_string(),
        property_id: "PROP-SHLW-01".to_string(),
        execution_status: ExecutionStatus::Completed,
        property_status: PropertyStatus::ViolationCandidate,
        evaluated_tool: "Movy_Concolic".to_string(),
        target_protocol: "Cetus".to_string(),
        target_module: "clmm_math::checked_shlw".to_string(),
        counterexample_witness: Some(serde_json::json!({"witness": "0x10000000000000000"})),
        dual_tool_confirmation: true,
        secondary_tool: "PARALLAX_Fork_Replay".to_string(),
        p_bounty_score: 0.9346,
        target_version: tv,
        package_digest: full_digest.to_string(),
        tool_version: "v0.0.4".to_string(),
        coverage_scope: "clmm_math".to_string(),
        evidence_refs: vec!["sha256:abcdef0123456789".to_string()],
        reproduction_ref: Some("ptb:0x1234".to_string()),
        primary_solver_family: "movy_concolic".to_string(),
        secondary_solver_family: "parallax_fork_vm".to_string(),
        reproduced_on_fork: true,
        capability_authorization_valid: true,
        formal_invariant_violated: true,
        delta_accum_usd: 250.0,
        gas_cost_usd: 0.05,
        ..Default::default()
    };
    assert!(make_candidate(canonical_seed.target_version.clone())
        .explain_gate_verdict(false)
        .is_ok());
    let bad_err = make_candidate("cp_341905794@0x1eabed72c53f".to_string())
        .explain_gate_verdict(false)
        .unwrap_err();
    assert!(bad_err.contains("REJECTED_RULE7_DIGEST_MISMATCH"));

    // 5. Canonical Bayes Gate B prior 0.15
    let p_dual = compute_two_witness_posterior(0.15, 0.90, 0.10, 0.90, 0.10);
    let p_single = compute_two_witness_posterior(0.15, 0.78, 0.25, 0.50, 0.50);
    assert!((p_dual - 0.9346153846).abs() < 1e-4, "p_dual={}", p_dual);
    assert!(p_single < 0.40 && p_single > 0.30, "p_single={}", p_single);

    // 6. DirichletMarkovPolicy: zero illegal transition probability + exact canonical docs/12 baseline
    let mut mp = DirichletMarkovPolicy::default();
    mp.record_transition(0, 8); // illegal jump must be ignored
    mp.record_transition(4, 1); // illegal backward jump must be ignored
    let pmat = mp.transition_matrix();
    assert_eq!(pmat[0][8], 0.0, "Illegal jump S0->S8 must stay 0.0");
    assert_eq!(
        pmat[4][1], 0.0,
        "Illegal backward jump S4->S1 must stay 0.0"
    );
    let steps = mp.expected_steps_to_absorption().expect("E[T] must exist");
    let abs_b = mp.absorption_probabilities_b().expect("B must exist");
    assert!((steps[0] - 3.529).abs() < 0.02, "E[T_S0]={}", steps[0]);
    assert!(
        (abs_b[0][1] - 0.07433).abs() < 0.002,
        "P(S8|S0)={}",
        abs_b[0][1]
    );

    // 7. PARALLAX arm eligibility + Level-1 StrategyFamilyBandit (gamma=0.95, L9 < 0.60 deactivation, SQLite schema v3)
    let health = AdapterHealthRegistry::new();
    let mask_with_fork = build_arm_eligibility_mask(true, true, true, true, &health, 1);
    let mask_no_fork = build_arm_eligibility_mask(true, true, true, false, &health, 1);
    assert!(mask_with_fork.contains(&ToolArm::ParallaxForkReplay));
    assert!(!mask_no_fork.contains(&ToolArm::ParallaxForkReplay));
    assert_eq!(ToolArm::all_arms().len(), 9);
    assert_eq!(ToolArm::all_arms_with_parallax().len(), 10);

    let mut bandit = Ucb1Bandit::default();
    assert!(
        (bandit.discount_factor - 0.95).abs() < 1e-9,
        "Level-2 discount_factor must be unified at 0.95 (PKG-04 / F-11)"
    );
    let mut only_parallax = std::collections::HashSet::new();
    only_parallax.insert(ToolArm::ParallaxForkReplay);
    let (picked_arm, _, _) = bandit.select_arm_contextual_scored_with_mask(
        "DOM014",
        true,
        true,
        false,
        &only_parallax,
        None,
    );
    assert_eq!(picked_arm, ToolArm::ParallaxForkReplay);

    assert!((bandit.strategy_family_bandit.discount_gamma - 0.95).abs() < 1e-9);
    // 1 TP + 4 FP => precision = 0.20 < 0.60 after 5 verdicts => deactivated under docs/64 L9
    bandit.strategy_family_bandit.record_outcome(
        "oracle_lag_liquidation_dust_flash",
        0.9,
        true,
        true,
        false,
    );
    for _ in 0..4 {
        bandit.strategy_family_bandit.record_outcome(
            "oracle_lag_liquidation_dust_flash",
            -0.5,
            true,
            false,
            true,
        );
    }
    assert!(bandit
        .strategy_family_bandit
        .is_strategy_deactivated("oracle_lag_liquidation_dust_flash"));
    assert_eq!(
        StrategyFamilyBandit::resolve_domain_recommended_strategy("flash_loan_receipt"),
        Some("hot_potato_cross_pool_substitution")
    );
    let state_json = bandit.to_sqlite_state_json();
    assert_eq!(state_json["schema_version"].as_u64(), Some(3));
    assert!(state_json.get("strategy_family_bandit").is_some());
    let mut restored = Ucb1Bandit::default();
    assert!(restored.load_from_sqlite_state_json(&state_json));
    assert!(restored
        .strategy_family_bandit
        .is_strategy_deactivated("oracle_lag_liquidation_dust_flash"));

    // 8. mission_filter: deprioritize trivial boilerplate & use fresh eval.json.crashes_count
    let missions_bp = vec![
        ConcreteExecutionSeed4D::new_canonical(
            "Cetus",
            "pool",
            "init",
            full_digest,
            341_905_794,
            1,
            0,
        ),
        ConcreteExecutionSeed4D::new_canonical(
            "Cetus",
            "pool",
            "liquidate",
            full_digest,
            341_905_794,
            2,
            0,
        ),
    ];
    let sel_bp = select_next_adaptive_mission_idx(
        &missions_bp,
        &[("Tier1", &[0, 1])],
        1,
        None,
        false,
        &PersistedFeedbackState::default(),
        &std::collections::HashMap::new(),
        &[],
        "v0.0.4-sovereign-v13",
    );
    assert_eq!(
        sel_bp.mission_idx, 1,
        "Financial liquidate must outscore boilerplate init"
    );

    let runs_fresh = tmp.join("runs_fresh");
    let worker_out = runs_fresh.join("cetus_clmm/output_latest");
    let stale_crashes = worker_out.join("crashes");
    std::fs::create_dir_all(&stale_crashes).unwrap();
    for i in 0..5 {
        std::fs::write(stale_crashes.join(format!("old_crash_{}.json", i)), "{}").unwrap();
    }
    std::fs::write(
        worker_out.join("eval.json"),
        r#"{"cycles":12,"executions_total":1000,"code_fb_edges_hit":220,"code_fb_edges_total":16384,"crashes_count":0}"#,
    )
    .unwrap();
    let fresh_hs = collect_live_movy_hotspots(&runs_fresh);
    assert_eq!(fresh_hs.len(), 1);
    assert_eq!(
        fresh_hs[0].crashes_count, 0,
        "Hotspot collector must read fresh eval.json.crashes_count=0 instead of 5 stale crashes/ files"
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_v14_phase_p25_security_witness_honesty_w_hints_dual_graph_and_2026_detectors() {
    use shadow_rust_controller::dual_graph::{AssertionStatus, AutoComboCandidate, DualGraphState};
    use shadow_rust_controller::invariant_synthesizer::{
        synthesize_grounded_smt2_from_source, DomainKnowledgeIndex,
    };
    use shadow_validators::anti_fp_gate::{AntiFp5StageGateReport, AntiFpEvaluationInput};

    let tmp = unique_tmp_dir("p25_all");

    // 1. Kuzu L2 live W1_..W10_ underscore tags (and W11_PUBLIC_PACKAGE_ENTRY) must map to Group-2 templates
    let live_w_tids = DomainKnowledgeIndex::map_kuzu_w_hints_to_template_ids(&[
        "W1_UNCHECKED_SHARED_OBJECT:pool::deposit:Pool".to_string(),
        "W2_VERSION_SKEW:pkg_v2:pkg_v1".to_string(),
        "W3_ROUNDING_FARM:math::mul_div".to_string(),
        "W4_LAG_WINDOW_BREAKER:oracle::update_price:PythFeed".to_string(),
        "W5_SHARE_INFLATION:vault::mint".to_string(),
        "W6_CAPABILITY_LEAK:admin::set_fee:AdminCap".to_string(),
        "W7_SPONSORED_TX_ASSUMPTION:router::execute".to_string(),
        "W8_TYPE_CONFUSION:pool::borrow_generic".to_string(),
        "W9_DYNAMIC_FIELD_COLLISION:registry::add_df".to_string(),
        "W10_OBJECT_WRAPPING_UNVERIFIED:wrapper::wrap".to_string(),
        "W11_PUBLIC_PACKAGE_ENTRY:perps::settle_internal".to_string(),
    ]);
    for expected in [
        "CAP-01", "UPG-09", "ARITH-04", "ORAC-05", "ECON-11", "TIME-12", "TYPE-06", "OBJ-07",
        "HP-02",
    ] {
        assert!(
            live_w_tids.contains(&expected),
            "Missing template {} from live W1_..W11_ mapping: {:?}",
            expected,
            live_w_tids
        );
    }

    // 2. AntiFpEvaluationInput must fail CLOSED when omitted in JSON or Default::default()
    let empty_json_input: AntiFpEvaluationInput = serde_json::from_str("{}").unwrap();
    assert!(!empty_json_input.reproduced_on_fork);
    assert!(!empty_json_input.capability_authorization_valid);
    assert!(!empty_json_input.formal_invariant_violated);
    let empty_report = AntiFp5StageGateReport::evaluate(&empty_json_input);
    assert!(!empty_report.is_released_for_bounty);
    let default_report = AntiFp5StageGateReport::evaluate(&AntiFpEvaluationInput::default());
    assert!(!default_report.is_released_for_bounty);

    // 3. DualGraph: no fabricated `::pool::liquidate`, merge never clobbers, atomic save+load persists
    let mut dg = DualGraphState::new();
    let derived = dg.record_finding_or_coverage_feedback(
        "Cetus",
        "pool",
        "flash_swap",
        "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        "Movy_Concolic",
        AssertionStatus::Tested,
        &["ev_1".to_string()],
        &["NAVI_Prime".to_string()],
        0.75,
        1_795_140_000,
    );
    assert_eq!(derived.len(), 1);
    assert!(
        !derived[0].monetizer_id.contains("::pool::liquidate"),
        "DualGraph must never fabricate nonexistent ::pool::liquidate function: {:?}",
        derived[0]
    );
    assert_eq!(derived[0].monetizer_id, "NAVI_Prime");

    let mut combined = derived.clone();
    DualGraphState::merge_auto_combo_candidates(
        &mut combined,
        vec![AutoComboCandidate {
            producer_id: "Scallop::lending::borrow".to_string(),
            propagator_id: "Pyth".to_string(),
            monetizer_id: "DeepBook".to_string(),
            seed_evidence: vec!["neo4j_cypher_1".to_string()],
            priority_hint: 0.85,
        }],
        64,
    );
    assert_eq!(
        combined.len(),
        2,
        "Neo4j refresh must merge, never clobber DualGraph combos"
    );
    assert_eq!(combined[0].producer_id, "Scallop::lending::borrow");

    let dg_path = tmp.join("dual_graph_state.json");
    dg.save_atomic(&dg_path)
        .expect("DualGraph atomic save must succeed");
    let reloaded = DualGraphState::load_from_file(&dg_path);
    assert_eq!(reloaded.execution_nodes.len(), dg.execution_nodes.len());
    assert_eq!(reloaded.execution_edges.len(), dg.execution_edges.len());

    // 4. Online 2025-2026 Sui Move Detectors: P9 `public(package) entry` & P10 Pyth/generic <T> binding
    let pkg = tmp.join("move_2026_pkg");
    std::fs::create_dir_all(pkg.join("sources")).unwrap();
    std::fs::write(
        pkg.join("sources/perps.move"),
        "module demo::perps {\n    public(package) entry fun settle_position(pool: &mut Pool, amt: u64) {\n        pool.settled = pool.settled + amt;\n    }\n    public fun update_pyth_feed(pool: &mut Pool, price_info_object: &PriceInfoObject) {\n        pool.last_price = pyth::get_price_unsafe(price_info_object);\n    }\n    public fun borrow_generic<T>(pool: &mut LendingPool, amt: u64) {\n        pool.debt = pool.debt + amt;\n    }\n}\n",
    )
    .unwrap();
    let p9 = synthesize_grounded_smt2_from_source(&pkg, "perps", "settle_position", &[], &[]);
    let p9_smt = p9
        .smt2_str()
        .expect("P9 public(package) entry trap must ground");
    assert!(
        p9_smt.contains("P9_PUBLIC_PACKAGE_ENTRY_VISIBILITY")
            && p9_smt.contains("caller_authorized (_ bv0 8)"),
        "Expected P9 unguarded public(package) entry SMT2: {}",
        p9_smt
    );

    let p10_pyth =
        synthesize_grounded_smt2_from_source(&pkg, "perps", "update_pyth_feed", &[], &[]);
    let p10_pyth_smt = p10_pyth
        .smt2_str()
        .expect("P10 Pyth unchecked feed_id must ground");
    assert!(p10_pyth_smt.contains("P10_FEED_OR_GENERIC_TYPE_BINDING"));

    let p10_gen = synthesize_grounded_smt2_from_source(&pkg, "perps", "borrow_generic", &[], &[]);
    let p10_gen_smt = p10_gen
        .smt2_str()
        .expect("P10 generic <T> pool mismatch must ground");
    assert!(p10_gen_smt.contains("P10_FEED_OR_GENERIC_TYPE_BINDING"));

    // 5. Source guardrail: no Python format! interpolation in record_sophia_episode_cli & no raw witness inflation in Skry/Knowdit
    let sr_src =
        std::fs::read_to_string("src/storage_router/mod.rs").expect("read storage_router/mod.rs");
    let sr_idx = sr_src.find("pub fn record_sophia_episode_cli").unwrap();
    let sr_slice = &sr_src[sr_idx..(sr_idx + 2200).min(sr_src.len())];
    assert!(
        sr_slice.contains("json.loads(sys.argv[1])") && !sr_slice.contains("topology_hash=r\"{}\""),
        "record_sophia_episode_cli must pass JSON via argv without Python format! code interpolation"
    );

    let main_src = std::fs::read_to_string("src/main.rs").expect("read main.rs");
    assert!(
        main_src.contains("[SkryStructuralHint]") && main_src.contains("[KnowditStructuralHint]"),
        "SkryDatalog and Knowdit static hits must downgrade to structural hints instead of claiming CounterexampleFound"
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_v14_defect_variant_packages_and_drop_counters() {
    use shadow_rust_controller::mission_filter::{
        check_production_defi_target, get_filter_drop_stats, FilterDropReason,
    };
    use shadow_rust_controller::search_space_4d::{
        get_search_space_drop_stats, record_search_space_drop, SearchSpaceDropReason,
        SearchSpaceDropStats,
    };

    // 1. Generic defect-class tokens (overflow, variant, precision_loss, etc.) must NOT reject a real package
    for defect_pkg in [
        "cetus_overflow_variant",
        "deepbook_precision_loss",
        "cetus_variant_pool",
        "scallop_overflow_test_case_patch",
        "cetusclmm_oracle_sets",
        "navi_transfer_vector",
        "bucket_vector_ref",
    ] {
        assert!(
            !is_sui_stdlib_or_compiler_test_package(defect_pkg),
            "defect-variant package {defect_pkg} must NOT be classified as stdlib or compiler test"
        );
        assert!(
            is_verified_production_defi_target(defect_pkg, "pool", "swap"),
            "defect-variant package {defect_pkg} must pass production DeFi filter"
        );
    }

    // 2. Real DeFi modules (acl, constants, utils, factory, config) must NOT be rejected by name
    assert!(is_verified_production_defi_target(
        "cetus_clmm",
        "acl",
        "has_role"
    ));
    assert!(is_verified_production_defi_target(
        "deepbook",
        "constants",
        "fee_rate"
    ));
    assert!(is_verified_production_defi_target(
        "deepbook",
        "utils",
        "calc_spread"
    ));
    assert!(is_verified_production_defi_target(
        "cetus",
        "factory",
        "create_pool"
    ));
    assert!(is_verified_production_defi_target(
        "scallop", "config", "set_fee"
    ));

    // 3. Genuine test fixtures / calibration / 0x1..0x8 / belobog remain rejected
    assert!(is_sui_stdlib_or_compiler_test_package(
        "tests/fixtures/synthetic_pkg"
    ));
    assert!(is_sui_stdlib_or_compiler_test_package(
        "fixtures/calibration_harness"
    ));
    assert!(is_sui_stdlib_or_compiler_test_package("pkg::mock_vault"));
    assert!(is_sui_stdlib_or_compiler_test_package(
        "calibration::runner"
    ));
    assert!(is_sui_stdlib_or_compiler_test_package("belobog_runner"));

    // 4. Drop counters increment with correct reason
    let base_drops = get_filter_drop_stats().total_drops;

    // Empty target
    assert_eq!(
        check_production_defi_target("cetus", "", "swap"),
        Err(FilterDropReason::EmptyTarget)
    );
    assert!(!is_verified_production_defi_target("cetus", "", "swap"));

    // System address
    assert_eq!(
        check_production_defi_target("0x2", "coin", "transfer"),
        Err(FilterDropReason::SystemOrTestAddress)
    );
    assert!(!is_verified_production_defi_target(
        "0x2", "coin", "transfer"
    ));

    // Stdlib / test package
    assert!(!is_verified_production_defi_target(
        "tests/fixtures/mock_pkg",
        "vault",
        "borrow"
    ));

    // Belobog target
    assert_eq!(
        check_production_defi_target("belobog_harness", "vault", "borrow"),
        Err(FilterDropReason::BelobogTarget)
    );
    assert!(!is_verified_production_defi_target(
        "belobog_harness",
        "vault",
        "borrow"
    ));

    // Rejected module substring (mock, fixture, etc.)
    assert_eq!(
        check_production_defi_target("cetus", "pool_mock", "swap"),
        Err(FilterDropReason::RejectedModuleSubstring)
    );
    assert!(!is_verified_production_defi_target(
        "cetus",
        "pool_mock",
        "swap"
    ));

    // Test module
    assert_eq!(
        check_production_defi_target("cetus", "pool_tests", "swap"),
        Err(FilterDropReason::TestModule)
    );
    assert!(!is_verified_production_defi_target(
        "cetus",
        "pool_tests",
        "swap"
    ));

    // Test function
    assert_eq!(
        check_production_defi_target("cetus", "pool", "test_swap"),
        Err(FilterDropReason::TestFunction)
    );
    assert!(!is_verified_production_defi_target(
        "cetus",
        "pool",
        "test_swap"
    ));

    let stats_after = get_filter_drop_stats();
    assert!(stats_after.total_drops > base_drops);
    assert!(stats_after.empty_target >= 1);
    assert!(stats_after.system_or_test_address >= 1);
    assert!(stats_after.belobog_target >= 1);
    assert!(stats_after.rejected_module_substring >= 1);
    assert!(stats_after.test_module >= 1);
    assert!(stats_after.test_function >= 1);
    assert!(stats_after.total_drops >= 6);

    // 5. Search space drop counters increment correctly
    SearchSpaceDropStats::reset();
    let ss_before = get_search_space_drop_stats();
    assert_eq!(ss_before.total_drops, 0);

    record_search_space_drop(SearchSpaceDropReason::UnmappedNonDefiModuleHint);
    record_search_space_drop(SearchSpaceDropReason::NonProductionDefiTarget);
    record_search_space_drop(SearchSpaceDropReason::UnmatchedProtocolTuple);

    let ss_after = get_search_space_drop_stats();
    assert_eq!(ss_after.unmapped_non_defi_module_hint, 1);
    assert_eq!(ss_after.non_production_defi_target, 1);
    assert_eq!(ss_after.unmatched_protocol_tuple, 1);
    assert_eq!(ss_after.total_drops, 3);
}
