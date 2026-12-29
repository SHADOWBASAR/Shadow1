//! Regression & Integration Suite for PKG-30 & PKG-39:
//! - Blocker #1: Grounded SMT2 witness binding (`verify_causal_witness_match` accepts
//!   `BYTECODE_GROUNDED_SMT2` + `formula_sha256` + `target_module::target_function`/`source_sha256`,
//!   while rejecting ungrounded templates and bare solver JSON).
//! - Blocker #2: Real `FrameworkValidationEvidence` & `StrictGateVerdict` (`E2`/`E3`) +
//!   strict `UNPROVEN != FALSIFIED` separation via `classify_gate_disposition`.
//! - Movy Oracles (`ProceedsOracle` with `!has_testing_mint`, `OverflowOracle`, `PrecisionLossOracle`).
//! - Bandit 0-pull guard on `StructuralFallbackIncomplete` & bounded Leontief/Atlas E1 priors.
//! - Dual-Cloud topology (`Azure 40.90.237.97` + `GCP shadow-511912`), Foundry-only allowlist,
//!   platform-neutral SSH telemetry args.
//! - Canonical SQLite WAL Zero-JSON IPC Bus (`shadow_ipc_bus.sqlite3` STRICT constraints).

#[path = "../src/main.rs"]
mod controller;

use controller::{
    aggregate_framework_validation, classify_gate_disposition, compute_sha256_hex,
    extract_smt_theorem_source_sha256, format_grounded_smt_witness_report,
    movy_output_has_real_oracle_witness, verify_causal_witness_match, CandidateGateDisposition,
    FrameworkValidationEvidence,
};
use shadow_rust_controller::bandit_policy::{
    apply_structural_fallback_zero_pull_guard, validate_and_cap_leontief_e1_prior,
    BanditOutcomeClass, BanditOutcomeDecision, LeontiefAtlasPrior,
};
use shadow_rust_controller::bound_local_crates_count;
use shadow_rust_controller::kuzu_cache::KuzuReadOutcome;
use shadow_rust_controller::mission_filter::{
    load_leontief_atlas_priors, lookup_bounded_leontief_e1_prior,
};
use shadow_rust_controller::monitor::{LiveMonitor, LiveTelemetryConfig};
use shadow_rust_controller::prover_smt::ProverVerificationReport;
use shadow_rust_controller::result_schema::StrictGateVerdict;
use shadow_rust_controller::scheduler::{ToolArm, Ucb1Bandit};
use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;
use shadow_rust_controller::storage_router::{
    IpcControllerHeartbeat, IpcKuzuWritebackEdge, IpcSmtWitnessRecord, IpcValidationJobInput,
    IpcValidationJobOutcome, StorageRouter, StorageRouterConfig,
};
use std::path::PathBuf;

fn unique_temp_dir(label: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!(
        "shadow_pkg30_{}_{}_{}",
        label,
        std::process::id(),
        chrono::Utc::now().timestamp_nanos_opt().unwrap_or(0)
    ));
    let _ = std::fs::create_dir_all(&dir);
    dir
}

#[test]
fn test_blocker1_verify_causal_witness_match_grounded_smt_vs_ungrounded() {
    let grounded_theorem = "\
;; [BYTECODE_GROUNDED_SMT2] target=cetus::pool::swap archetype=A1_Q64_64_SHLW_OVERFLOW
;; source_sha256: 0xdeadbeefcafebabe1234567890abcdef1234567890abcdef1234567890abcd
(set-logic QF_BV)
(declare-const pre_val (_ BitVec 256))
(declare-const post_val (_ BitVec 256))
(assert (= post_val (bvshl pre_val (_ bv64 256))))
(assert (bvult post_val pre_val))
(check-sat)";

    let report = ProverVerificationReport {
        module_id: "cetus::pool::swap".to_string(),
        spec_name: "a1_shlw_overflow".to_string(),
        prover_backend: "z3".to_string(),
        verification_passed: false,
        counterexample_trace: Some(
            "sat\n(model (define-fun pre_val () (_ BitVec 256) #x01))".to_string(),
        ),
        z3_resource_units: 42,
        duration_ms: 15,
        timestamp: "2026-11-24T12:00:00Z".to_string(),
    };

    let formatted = format_grounded_smt_witness_report(
        &report,
        grounded_theorem,
        "cetus",
        "pool",
        "swap",
        "0xpkgdigest1234",
    );

    assert_eq!(
        extract_smt_theorem_source_sha256(grounded_theorem, "0xfallback"),
        "0xdeadbeefcafebabe1234567890abcdef1234567890abcdef1234567890abcd"
    );
    assert_eq!(compute_sha256_hex(grounded_theorem).len(), 64);

    // Grounded SMT report bound to target passes causal witness match
    assert!(verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &formatted,
        "Z3_cvc5_SMT"
    ));

    // Wrong module/function target is rejected
    assert!(!verify_causal_witness_match(
        "suilend",
        "lending",
        "borrow",
        &formatted,
        "Z3_cvc5_SMT"
    ));

    // Ungrounded template report is strictly rejected even if verification_passed=false
    let ungrounded_theorem = ";; [UNGROUNDED_FREE_VAR_TEMPLATE] cetus::pool::swap\n(check-sat)";
    let ungrounded_formatted = format_grounded_smt_witness_report(
        &report,
        ungrounded_theorem,
        "cetus",
        "pool",
        "swap",
        "0xpkgdigest1234",
    );
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &ungrounded_formatted,
        "Z3_cvc5_SMT"
    ));

    // Legacy JSON without bytecode_grounded/formula_sha256 remains rejected
    let legacy_json = r#"{"module_id":"cetus::pool::swap","verification_passed":false,"counterexample_trace":"sat\n(model (define-fun x () Int 1))"}"#;
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        legacy_json,
        "Z3_cvc5_SMT"
    ));
}

#[test]
fn test_blocker2_real_framework_evidence_e2_e3_and_unproven_separation() {
    let mut ev = FrameworkValidationEvidence {
        target_digest: "0xabc123def456".to_string(),
        witness_digests: vec![("Movy_Concolic".to_string(), "0xabc123def456".to_string())],
        patched_profit_usd: None,
        unpatched_profit_usd: Some(250.0),
        parallax_mainnet_fork_reproduced: false,
        verifier_signed_off: false,
        checkpoint: Some(98_000_111),
        provenance: "BYTECODE_GROUNDED_SMT2".to_string(),
        synthetic: false,
    };

    // Single witness without patched control stays E1
    let r1 = aggregate_framework_validation(true, &ev);
    assert_eq!(r1.tier, "E1");

    // Two disjoint witness families + measured zero-loss patched control => E2
    ev.witness_digests
        .push(("Z3_cvc5_SMT".to_string(), "0xabc123def456".to_string()));
    ev.patched_profit_usd = Some(0.0);
    let r2 = aggregate_framework_validation(true, &ev);
    assert_eq!(r2.tier, "E2");
    assert_eq!(r2.independent_witnesses, 2);

    // Add PARALLAX mainnet fork replay + unpatched > $100 + @verifier signoff => E3
    ev.parallax_mainnet_fork_reproduced = true;
    ev.verifier_signed_off = true;
    let r3 = aggregate_framework_validation(true, &ev);
    assert_eq!(r3.tier, "E3");

    // Verify UNPROVEN != FALSIFIED gate disposition
    let base_verdict = StrictGateVerdict {
        gate_a_passed: true,
        gate_a_quarantine_reason: None,
        gate_b_posterior: 0.935,
        gate_b_passed: true,
        gate_d_circuit_breaker_tripped: false,
        gate_c_net_extraction_usd: 250.0,
        gate_c_passed: true,
        technical_verified: true,
        economic_bounty_eligible: true,
        classification: "E3_VERIFIED_BOUNTY".to_string(),
        overall_verified: true,
        rejection_reason: None,
    };
    assert_eq!(
        classify_gate_disposition(&base_verdict, Some(&r1), false),
        CandidateGateDisposition::Unproven,
        "E1 (missing second witness or patched control) must be Unproven, NEVER Falsified"
    );
    assert_eq!(
        classify_gate_disposition(&base_verdict, Some(&r2), false),
        CandidateGateDisposition::VerifiedE2
    );
    assert_eq!(
        classify_gate_disposition(&base_verdict, Some(&r3), false),
        CandidateGateDisposition::VerifiedE3
    );
    assert_eq!(
        classify_gate_disposition(&base_verdict, Some(&r3), true),
        CandidateGateDisposition::Falsified,
        "Only measured REPRODUCED_FP patched control falsifies a candidate"
    );
}

#[test]
fn test_movy_oracles_real_witness_vs_testing_mint() {
    assert!(!movy_output_has_real_oracle_witness(
        "ProceedsOracle triggered with has_testing_mint=true amount=1000"
    ));
    assert!(movy_output_has_real_oracle_witness(
        "ProceedsOracle net_gain=50000 has_testing_mint=false"
    ));
    assert!(movy_output_has_real_oracle_witness(
        "OverflowOracle detected arithmetic wrap in checked_shlw"
    ));
    assert!(movy_output_has_real_oracle_witness(
        "PrecisionLossOracle detected rounding truncation delta=1500"
    ));
    assert!(!movy_output_has_real_oracle_witness(
        "MoveAbort(6001) clean defensive slippage guard"
    ));
}

#[test]
fn test_bandit_zero_pull_guard_and_leontief_priors() {
    let mut bandit = Ucb1Bandit::default();
    let mut mask = std::collections::HashSet::new();
    mask.insert(ToolArm::MovyFuzzer);
    let (arm, _reason, _score) = controller::select_arm_with_catalog_prior(
        &mut bandit,
        "MATH",
        false,
        false,
        false,
        &mask,
        None,
    );
    assert_eq!(arm, ToolArm::MovyFuzzer);
    let before_pulls = bandit.arms[&arm].pulls;

    let mut decision = BanditOutcomeDecision {
        outcome_class: BanditOutcomeClass::NewRelevantCoverage,
        should_record_pull: true,
        reward: 0.25,
        net_new_unique_edges_delta: 42,
        counts_as_witness: false,
        trigger_sophia_negative_cache: false,
        trigger_anti_loop_stagnation: false,
        cognee_penalty_delta: 0.0,
        health_degraded: false,
    };
    let guarded = apply_structural_fallback_zero_pull_guard(
        &mut bandit,
        arm,
        KuzuReadOutcome::StructuralFallbackIncomplete,
        &mut decision,
    );
    assert!(guarded);
    assert!(!decision.should_record_pull);
    assert_eq!(decision.reward, 0.0);
    assert_eq!(bandit.arms[&arm].pulls, before_pulls);
    assert_eq!(bandit.cancel_pending_selections(arm), 0);

    // Leontief/Atlas E1 prior validation & decay
    let valid_prior = LeontiefAtlasPrior {
        doc_package_key: "doc_cetus_clmm_v1".to_string(),
        move_package_digest: "0x1eab000011112222".to_string(),
        module_fn: "pool::swap".to_string(),
        stage_effort_x: 0.4,
        adjoint_y: 0.3,
        bounded_e1_prior: 0.99,
        spectral_radius_hat: 0.72,
        kappa_cond: 12.5,
        truncated: false,
        imported_at_unix: 0,
        describes_code_at_cp: 0,
        modeled_effect_lag_ticks: 0,
        ..Default::default()
    };
    assert!((validate_and_cap_leontief_e1_prior(&valid_prior, 0).unwrap() - 0.20).abs() < 1e-9);
    assert!((validate_and_cap_leontief_e1_prior(&valid_prior, 3).unwrap() - 0.05).abs() < 1e-9);

    // Identity conflation (doc_key == move_digest) must be rejected
    let mut bad_identity = valid_prior.clone();
    bad_identity.doc_package_key = bad_identity.move_package_digest.clone();
    assert!(validate_and_cap_leontief_e1_prior(&bad_identity, 0).is_none());

    // Unstable spectral radius >= 1 - 1e-10 must be rejected
    let mut bad_rho = valid_prior.clone();
    bad_rho.spectral_radius_hat = 1.0;
    assert!(validate_and_cap_leontief_e1_prior(&bad_rho, 0).is_none());

    let tmp_ipc = unique_temp_dir("priors");
    std::fs::write(
        tmp_ipc.join("leontief_atlas_priors.json"),
        serde_json::to_string(&vec![&valid_prior, &bad_identity]).unwrap(),
    )
    .unwrap();
    assert!(
        load_leontief_atlas_priors(&tmp_ipc).is_empty(),
        "0 JSON-Fallback: JSON-only prior file must be ignored"
    );
    let sbf_bytes = shadow_rust_controller::mission_filter::encode_leontief_atlas_priors_sbf(
        &[valid_prior.clone(), bad_identity.clone()],
        &[0x11u8; 32],
        1,
        1_700_000_000,
    );
    std::fs::write(tmp_ipc.join("leontief_atlas_priors.sbf"), &sbf_bytes).unwrap();
    let loaded = load_leontief_atlas_priors(&tmp_ipc);
    assert_eq!(loaded.len(), 1);
    let seed = ConcreteExecutionSeed4D::new_canonical(
        "cetus",
        "pool",
        "swap",
        "0x1eab000011112222",
        100,
        1,
        1,
    );
    assert!((lookup_bounded_leontief_e1_prior(&loaded, &seed, 1) - 0.10).abs() < 1e-9);
    let _ = std::fs::remove_dir_all(&tmp_ipc);
}

#[test]
fn test_monitor_dual_cloud_azure_and_gcp_topology() {
    let gcp_cfg = LiveTelemetryConfig {
        cloud_target: "gcp".to_string(),
        vm1_ip: "10.156.0.2".to_string(),
        gcp_project_vm1: "shadow-511912".to_string(),
        gcp_zone_vm1: "europe-west3-a".to_string(),
        subagent_model: "shadow-foundry/model-router".to_string(),
        ..LiveTelemetryConfig::default()
    };
    assert!(LiveMonitor::new(gcp_cfg).validate_master_topology().is_ok());

    let azure_cfg = LiveTelemetryConfig {
        cloud_target: "azure".to_string(),
        vm1_ip: "40.90.237.97".to_string(),
        gcp_project_vm1: "SHADOW-CONTROL_GROUP".to_string(),
        gcp_zone_vm1: "eastus-1".to_string(),
        subagent_model: "shadow-foundry/gpt-6.2-astra".to_string(),
        ..LiveTelemetryConfig::default()
    };
    assert!(LiveMonitor::new(azure_cfg.clone())
        .validate_master_topology()
        .is_ok());

    let (ssh_key, ssh_target, remote_cmd) =
        LiveMonitor::build_ssh_telemetry_command_args(&azure_cfg);
    assert!(!ssh_key.as_os_str().is_empty());
    assert!(ssh_target.contains("40.90.237.97"));
    assert!(remote_cmd.contains("telemetry_agent.py"));

    // Non-Foundry model must be rejected
    let bad_model_cfg = LiveTelemetryConfig {
        subagent_model: "gemini-3.5-pro".to_string(),
        ..azure_cfg
    };
    assert!(LiveMonitor::new(bad_model_cfg)
        .validate_master_topology()
        .is_err());
}

#[test]
fn test_storage_router_sqlite_wal_bus_strict_constraints_and_lifecycle() {
    assert_eq!(bound_local_crates_count(), 28);

    let tmp_dir = unique_temp_dir("sqlite_bus");
    let cfg = StorageRouterConfig {
        base_data_dir: tmp_dir.join("data"),
        ipc_dir: Some(tmp_dir.join("ipc")),
        telemetry_dir: Some(tmp_dir.join("telemetry")),
        kuzu_db_path: tmp_dir.join("kuzu_db"),
        sophia_db_path: tmp_dir.join("sophia.db"),
        cognee_feedback_path: tmp_dir.join("cognee.json"),
        graphnosis_gai_path: tmp_dir.join("graphnosis.gai"),
        sync_delta_log_path: tmp_dir.join("sync_delta.jsonl"),
        latest_bounties_path: tmp_dir.join("latest_bounties.json"),
        ..StorageRouterConfig::default()
    };
    let router = StorageRouter::new(cfg);

    let bus_path = router.init_ipc_bus_schema().expect("init_ipc_bus_schema");
    assert!(bus_path.ends_with("shadow_ipc_bus.sqlite3"));
    assert!(bus_path.is_file());

    // Enqueue + Claim + Grounded SMT witness + Heartbeat + Kuzu Writeback Edge
    let job = IpcValidationJobInput {
        job_id: "JOB-PKG30-001".to_string(),
        property_id: "PROP_A1_SHLW".to_string(),
        target_protocol: "cetus".to_string(),
        target_module: "pool".to_string(),
        target_function: "swap".to_string(),
        package_digest: "0x1eab000011112222".to_string(),
        checkpoint: 99_123_456,
        primary_tool: "Movy".to_string(),
        primary_family: "fuzzer".to_string(),
        witness_families_mask: 1 << 6,
        non_vacuous_verified: false,
        net_delta_usd: 0.0,
        bayes_confidence: 0.35,
    };
    assert!(router
        .enqueue_validation_job(&job)
        .expect("enqueue_validation_job"));
    let claimed = router
        .claim_pending_validation_jobs("pkg30-test-worker", 4)
        .expect("claim_pending_validation_jobs");
    assert_eq!(claimed.len(), 1);
    assert_eq!(claimed[0].job_id, "JOB-PKG30-001");

    // SQL CHECK constraint must reject E2 without patched_control_executed=1 & disjoint 2nd witness
    let invalid_e2 = IpcValidationJobOutcome {
        job_id: "JOB-PKG30-001".to_string(),
        secondary_tool: None,
        secondary_family: None,
        witness_families_mask: 1 << 6,
        non_vacuous_verified: true,
        status: "VERIFIED_E2".to_string(),
        patched_control_executed: false,
        patched_control: "NOT_RUN".to_string(),
        evidence_tier: "E2".to_string(),
        net_delta_usd: 50.0,
        patched_profit_usd: None,
        bayes_confidence: 0.94,
        verifier_signoff: false,
    };
    assert!(
        router.complete_validation_job(&invalid_e2).is_err(),
        "SQLite CHECK constraint must reject unverified E2 promotion"
    );

    // Valid E3 promotion with disjoint 2nd witness + ZERO_LOSS_PASS + signoff passes STRICT constraints
    let valid_e3 = IpcValidationJobOutcome {
        job_id: "JOB-PKG30-001".to_string(),
        secondary_tool: Some("Z3".to_string()),
        secondary_family: Some("smt".to_string()),
        witness_families_mask: (1 << 6) | (1 << 1),
        non_vacuous_verified: true,
        status: "VERIFIED_E3".to_string(),
        patched_control_executed: true,
        patched_control: "ZERO_LOSS_PASS".to_string(),
        evidence_tier: "E3".to_string(),
        net_delta_usd: 500.0,
        patched_profit_usd: Some(0.0),
        bayes_confidence: 0.945,
        verifier_signoff: true,
    };
    router
        .complete_validation_job(&valid_e3)
        .expect("valid E3 outcome must pass SQL CHECK constraints");
    assert_eq!(
        router.get_measured_patched_control_profit("JOB-PKG30-001"),
        Some(0.0)
    );
    assert!(router.has_verifier_signoff("JOB-PKG30-001"));

    // Grounded SMT witness write/readback
    router
        .record_smt_witness(&IpcSmtWitnessRecord {
            witness_id: "SMT-PKG30-1".to_string(),
            property_id: "PROP_A1_SHLW".to_string(),
            target_module: "pool".to_string(),
            target_function: "swap".to_string(),
            package_digest: "0x1eab000011112222".to_string(),
            formula_sha256: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
                .to_string(),
            source_sha256: "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
                .to_string(),
            bytecode_grounded: true,
            non_vacuous_state: "CONFIRMED_NON_VACUOUS".to_string(),
            solver_family: "z3".to_string(),
            sat_status: "SAT".to_string(),
            witness_bcs: Some(b"SAMPLE_WITNESS_BCS_BYTES".to_vec()),
            rlimit_units: 120,
            duration_ms: 8,
        })
        .expect("record_smt_witness");
    assert!(router
        .has_grounded_smt_witness(
            "0x1eab000011112222",
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        )
        .expect("has_grounded_smt_witness"));

    router
        .enqueue_kuzu_writeback_edge(&IpcKuzuWritebackEdge {
            job_id: "JOB-PKG30-001".to_string(),
            edge_type: "SUPPORTS".to_string(),
            src_node_id: "Z3".to_string(),
            dst_node_id: "PROP_A1_SHLW".to_string(),
            package_digest: "0x1eab000011112222".to_string(),
            disposition: "E3_VERIFIED".to_string(),
        })
        .expect("enqueue_kuzu_writeback_edge");

    router
        .update_ipc_controller_heartbeat(&IpcControllerHeartbeat {
            instance_id: "test-inst".to_string(),
            cloud_target: "azure".to_string(),
            total_iterations: 7,
            bound_local_crates: 28,
            monitor_topology_ok: true,
            e1_candidates_seen: 3,
            e2_witnesses_total: 1,
            e3_bounties_total: 1,
            falsified_fp_total: 0,
            unproven_total: 1,
            last_validation_score: 0.95,
        })
        .expect("update_ipc_controller_heartbeat");

    let _ = std::fs::remove_dir_all(&tmp_dir);
}

#[test]
fn test_track_b_sbf_binary_prior_encoding_decoding_and_generation_guard() {
    use shadow_rust_controller::mission_filter::{
        encode_leontief_atlas_priors_sbf, load_leontief_atlas_priors_with_generation,
        parse_leontief_atlas_priors_sbf,
    };

    let tmp_dir = unique_temp_dir("sbf_test");
    let priors = vec![
        LeontiefAtlasPrior {
            doc_package_key: "DOC-CETUS-V1".to_string(),
            move_package_digest: "0x1eab000011112222".to_string(),
            module_fn: "pool::swap".to_string(),
            stage_effort_x: 2.5,
            adjoint_y: 0.8,
            bounded_e1_prior: 0.15,
            spectral_radius_hat: 0.72,
            kappa_cond: 450.0,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        },
        LeontiefAtlasPrior {
            doc_package_key: "DOC-DEEPBOOK-V2".to_string(),
            move_package_digest: "0x2222333344445555".to_string(),
            module_fn: "clob_v2::place_limit_order".to_string(),
            stage_effort_x: 1.8,
            adjoint_y: 0.4,
            bounded_e1_prior: 0.10,
            spectral_radius_hat: 0.65,
            kappa_cond: 320.0,
            truncated: true,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        },
    ];

    let sha = [0xabu8; 32];
    let checkpoint_seq = 42u64;
    let published_at = 1700000000_000_000_000u64;
    let sbf_bytes = encode_leontief_atlas_priors_sbf(&priors, &sha, checkpoint_seq, published_at);

    // 1. Exact roundtrip verification
    let (header, decoded) = parse_leontief_atlas_priors_sbf(&sbf_bytes).expect("parse SBF");
    assert_eq!(header.snapshot_sha256, sha);
    assert_eq!(header.checkpoint_seq, 42);
    assert_eq!(header.published_at_ns, published_at);
    assert_eq!(header.record_count, 2);
    assert_eq!(decoded.len(), 2);
    assert_eq!(decoded[0].doc_package_key, "DOC-CETUS-V1");
    assert_eq!(decoded[0].move_package_digest, "0x1eab000011112222");
    assert_eq!(decoded[0].module_fn, "pool::swap");
    assert!((decoded[0].bounded_e1_prior - 0.15).abs() < 1e-9);
    assert!(!decoded[0].truncated);
    assert!(decoded[1].truncated);

    // 2. Write to SBF file and test generation checking
    let sbf_file = tmp_dir.join("leontief_atlas_priors.sbf");
    std::fs::write(&sbf_file, &sbf_bytes).unwrap();

    // Matching generation passes
    let loaded = load_leontief_atlas_priors_with_generation(&tmp_dir, Some(40), None);
    assert_eq!(
        loaded.len(),
        1,
        "truncated prior rows must fail the numerical guard"
    );
    assert!(!loaded[0].truncated);

    // Newer expected checkpoint rejects stale generation (fail-closed)
    let stale_rejected = load_leontief_atlas_priors_with_generation(&tmp_dir, Some(50), None);
    assert!(
        stale_rejected.is_empty(),
        "Stale generation must be rejected fail-closed"
    );

    // Corrupt SBF file rejects fail-closed and does NOT fall back
    std::fs::write(&sbf_file, b"CORRUPT_SBF_PAYLOAD_NOT_ENOUGH_BYTES").unwrap();
    let corrupt_rejected = load_leontief_atlas_priors_with_generation(&tmp_dir, None, None);
    assert!(
        corrupt_rejected.is_empty(),
        "Corrupt SBF file must fail-closed with empty priors"
    );

    let _ = std::fs::remove_dir_all(&tmp_dir);
}

#[test]
fn test_track_b_hdc_4096_sketch_and_popcount_xor_deduplication() {
    use shadow_rust_controller::storage_router::{HdcDeduplicator, HdcSignature4096};

    let sample_a = b"PTB_TX_MOVE_CALL_CETUS_SWAP_RESERVE_A_TO_B_CHECKPOINT_12345";
    let sample_b = b"PTB_TX_MOVE_CALL_CETUS_SWAP_RESERVE_A_TO_B_CHECKPOINT_12345"; // identical
    let sample_c = b"PTB_TX_MOVE_CALL_CETUS_SWAP_RESERVE_A_TO_B_CHECKPOINT_12346"; // slightly altered
    let sample_d = b"COMPLETELY_DIFFERENT_BYTECODE_INVARIANT_THEOREM_QF_BV256_Z3";

    let sig_a = HdcSignature4096::from_bytes(sample_a);
    let sig_b = HdcSignature4096::from_bytes(sample_b);
    let sig_c = HdcSignature4096::from_bytes(sample_c);
    let sig_d = HdcSignature4096::from_bytes(sample_d);

    // Identical bytes produce 0 Hamming distance and 1.0 similarity
    assert_eq!(sig_a.hamming_distance(&sig_b), 0);
    assert!((sig_a.similarity(&sig_b) - 1.0).abs() < 1e-9);

    // Small changes produce bounded distance
    let dist_ac = sig_a.hamming_distance(&sig_c);
    assert!(dist_ac > 0);

    // Distant inputs have near ~0.5 orthogonal similarity
    let dist_ad = sig_a.hamming_distance(&sig_d);
    assert!(dist_ad > 1000);

    // Deduplicator correctly filters exact or near duplicates
    let mut dedup = HdcDeduplicator::new(128);
    assert!(!dedup.is_duplicate_or_insert(sig_a, 0)); // first seen -> false
    assert!(dedup.is_duplicate_or_insert(sig_b, 0)); // exact duplicate -> true
    assert!(!dedup.is_duplicate_or_insert(sig_d, 64)); // distinct -> false
}

#[test]
fn test_track_b_ipc_stream_telemetry_metrics_collector_and_sqlite_bus() {
    use shadow_rust_controller::storage_router::{
        IpcStreamMetricsCollector, StorageRouter, StorageRouterConfig,
    };

    let tmp_dir = unique_temp_dir("stream_telem_test");
    let mut cfg = StorageRouterConfig::default();
    cfg.base_data_dir = tmp_dir.clone();
    cfg.isolated_mode = true;
    cfg.explicit_sophia_override = true;
    let router = StorageRouter::new(cfg);

    router
        .init_ipc_bus_schema()
        .expect("init schema with ipc_stream_telemetry");

    let mut collector = IpcStreamMetricsCollector::new(
        "STREAM-KUZU-001",
        "kuzu_l2_w1_w10.arrow",
        "shadow_movy_l0_l9_engine",
        "shadow_rust_controller",
    );

    collector.record_batch(100, 4096, 25.0);
    collector.record_batch(200, 8192, 35.0);
    collector.record_batch(150, 6144, 18.0);

    let snapshot = collector.snapshot();
    assert_eq!(snapshot.rows_transferred, 450);
    assert_eq!(snapshot.bytes_transferred, 18432);
    assert!(snapshot.p50_us > 0.0);
    assert!(snapshot.p99_us >= snapshot.p50_us);

    router
        .record_stream_telemetry(&snapshot)
        .expect("record_stream_telemetry");

    let latest = router
        .get_latest_stream_telemetry("kuzu_l2_w1_w10.arrow")
        .expect("get_latest_stream_telemetry")
        .expect("must exist");

    assert_eq!(latest.stream_id, "STREAM-KUZU-001");
    assert_eq!(latest.rows_transferred, 450);
    assert_eq!(latest.bytes_transferred, 18432);

    let _ = std::fs::remove_dir_all(&tmp_dir);
}

#[test]
fn test_track_b_calibration_and_patched_target_quarantine() {
    use shadow_rust_controller::mission_filter::is_known_calibration_or_patched_historical_target;

    // Calibration IDs must be quarantined
    assert!(is_known_calibration_or_patched_historical_target(
        "cetus",
        "pool",
        "DOM-CETUS-002",
        "0xdigest1"
    ));
    assert!(is_known_calibration_or_patched_historical_target(
        "cetus",
        "pool",
        "DOM-CETUS-SHLW-001",
        "0xdigest1"
    ));
    assert!(is_known_calibration_or_patched_historical_target(
        "cetus",
        "pool",
        "DOM-MOVE-VERIF-CFG-002",
        "0xdigest1"
    ));
    assert!(is_known_calibration_or_patched_historical_target(
        "cetus",
        "pool",
        "CALIB-01",
        "0xdigest1"
    ));
    assert!(is_known_calibration_or_patched_historical_target(
        "cetus",
        "pool",
        "calib-16",
        "0xdigest1"
    ));
    assert!(is_known_calibration_or_patched_historical_target(
        "cetus",
        "pool_vuln_v1",
        "PROP_ANY",
        "0xdigest1"
    ));

    // Fresh live targets must NOT be quarantined
    assert!(!is_known_calibration_or_patched_historical_target(
        "cetus_clmm",
        "clmm_pool",
        "PROP_LIVE_FLASH_LOAN_001",
        "0xdeadbeef1234"
    ));
    assert!(!is_known_calibration_or_patched_historical_target(
        "deepbook",
        "clob_v2",
        "PROP_LIVE_SPREAD_OVERFLOW",
        "0xfeedface5678"
    ));
}

#[test]
fn test_track_b_blob_query_and_null_witness_bcs_zero_mock() {
    use shadow_rust_controller::storage_router::{
        IpcSmtWitnessRecord, StorageRouter, StorageRouterConfig,
    };

    let tmp_dir = unique_temp_dir("blob_null_test");
    let mut cfg = StorageRouterConfig::default();
    cfg.base_data_dir = tmp_dir.clone();
    cfg.isolated_mode = true;
    cfg.explicit_sophia_override = true;
    let router = StorageRouter::new(cfg);

    router.init_ipc_bus_schema().expect("init schema");

    // 1. None witness_bcs must store NULL, never fabricated string bytes
    router
        .record_smt_witness(&IpcSmtWitnessRecord {
            witness_id: "SMT-NULL-1".to_string(),
            property_id: "PROP_N1".to_string(),
            target_module: "pool".to_string(),
            target_function: "swap".to_string(),
            package_digest: "0xdead001".to_string(),
            formula_sha256: "1111111111111111111111111111111111111111111111111111111111111111"
                .to_string(),
            source_sha256: "2222222222222222222222222222222222222222222222222222222222222222"
                .to_string(),
            bytecode_grounded: true,
            non_vacuous_state: "CONFIRMED_NON_VACUOUS".to_string(),
            solver_family: "z3".to_string(),
            sat_status: "SAT".to_string(),
            witness_bcs: None,
            rlimit_units: 50,
            duration_ms: 5,
        })
        .expect("record null witness");

    let rows = router
        .ipc_bus_query(
            "SELECT witness_id, witness_bcs FROM ipc_smt_witnesses WHERE witness_id = 'SMT-NULL-1'",
            serde_json::json!([]),
        )
        .expect("query null witness");
    assert_eq!(rows.len(), 1);
    assert!(rows[0].get("witness_bcs").unwrap().is_null());

    // 2. Querying actual BLOB returns {"__blob_hex__": ...} without python json.dumps TypeError crash
    router
        .record_smt_witness(&IpcSmtWitnessRecord {
            witness_id: "SMT-BLOB-1".to_string(),
            property_id: "PROP_B1".to_string(),
            target_module: "pool".to_string(),
            target_function: "swap".to_string(),
            package_digest: "0xdead002".to_string(),
            formula_sha256: "3333333333333333333333333333333333333333333333333333333333333333"
                .to_string(),
            source_sha256: "4444444444444444444444444444444444444444444444444444444444444444"
                .to_string(),
            bytecode_grounded: true,
            non_vacuous_state: "CONFIRMED_NON_VACUOUS".to_string(),
            solver_family: "z3".to_string(),
            sat_status: "SAT".to_string(),
            witness_bcs: Some(b"TEST_BLOB_ROUNDTRIP".to_vec()),
            rlimit_units: 50,
            duration_ms: 5,
        })
        .expect("record real blob witness");

    let rows2 = router
        .ipc_bus_query(
            "SELECT witness_id, witness_bcs FROM ipc_smt_witnesses WHERE witness_id = 'SMT-BLOB-1'",
            serde_json::json!([]),
        )
        .expect("query blob witness");
    assert_eq!(rows2.len(), 1);
    let blob_obj = rows2[0].get("witness_bcs").unwrap();
    let hex_val = blob_obj
        .get("__blob_hex__")
        .and_then(|v| v.as_str())
        .expect("must contain __blob_hex__");
    assert_eq!(hex_val, "544553545f424c4f425f524f554e4454524950");

    let _ = std::fs::remove_dir_all(&tmp_dir);
}

#[test]
fn test_track_b_arrow_ipc_v2_native_reader_and_fail_closed_guard() {
    use shadow_rust_controller::mission_filter::{
        load_leontief_atlas_priors_with_generation, parse_leontief_atlas_priors_arrow_ipc,
    };

    let tmp_dir = unique_temp_dir("arrow_ipc_test");
    let arrow_file = tmp_dir.join("leontief_atlas_priors.arrow");

    let py_bin = [
        "../.venv/Scripts/python.exe",
        "../.venv/bin/python",
        "../.venv/bin/python3",
        ".venv/Scripts/python.exe",
        ".venv/bin/python",
        "/mnt/disks/shadow-data/Shadow1/.venv/bin/python",
        "/srv/shadow/prod/venv/bin/python",
        "python3",
    ]
    .into_iter()
    .find(|p| std::path::Path::new(p).exists())
    .unwrap_or("python3");

    let py_script = r#"
import sys, pyarrow as pa, pyarrow.ipc as ipc
schema = pa.schema([
    ('doc_package_key', pa.string()),
    ('move_package_digest', pa.string()),
    ('module_fn', pa.string()),
    ('stage_effort_x', pa.float64()),
    ('adjoint_y', pa.float64()),
    ('bounded_e1_prior', pa.float64()),
    ('spectral_radius_hat', pa.float64()),
    ('kappa_cond', pa.float64()),
    ('checkpoint_seq', pa.int64()),
    ('truncated', pa.bool_())
], metadata={'snapshot_sha256': 'abc123sha', 'checkpoint_seq': '341905794'})

batch = pa.RecordBatch.from_arrays([
    pa.array(['DOC_CETUS_V1', 'DOC_NAVI_PRIME']),
    pa.array(['0x1111222233334444', '0x5555666677778888']),
    pa.array(['pool::swap', 'incentive::claim']),
    pa.array([2.5, 4.2]),
    pa.array([0.8, 1.1]),
    pa.array([0.15, 0.19]),
    pa.array([0.72, 0.81]),
    pa.array([450.0, 180.0]),
    pa.array([341905794, 341905794]),
    pa.array([False, True])
], schema=schema)

with open(sys.argv[1], 'wb') as f:
    writer = ipc.new_file(f, schema)
    writer.write_batch(batch)
    writer.close()
"#;

    let out = std::process::Command::new(py_bin)
        .args(["-c", py_script, &arrow_file.to_string_lossy()])
        .output()
        .expect("generate test arrow IPC file");
    assert!(
        out.status.success(),
        "PyArrow failed creating test IPC file: {}",
        String::from_utf8_lossy(&out.stderr)
    );

    let bytes = std::fs::read(&arrow_file).expect("read arrow file");

    // 1. Pure Rust parser verification
    let (sha_opt, cp_opt, records) =
        parse_leontief_atlas_priors_arrow_ipc(&bytes).expect("parse Arrow IPC v2");
    assert_eq!(sha_opt.as_deref(), Some("abc123sha"));
    assert_eq!(cp_opt, Some(341905794));
    assert_eq!(records.len(), 2);
    assert_eq!(records[0].doc_package_key, "DOC_CETUS_V1");
    assert_eq!(records[0].move_package_digest, "0x1111222233334444");
    assert_eq!(records[0].module_fn, "pool::swap");
    assert!((records[0].stage_effort_x - 2.5).abs() < 1e-9);
    assert!((records[0].adjoint_y - 0.8).abs() < 1e-9);
    assert!((records[0].bounded_e1_prior - 0.15).abs() < 1e-9);
    assert!(!records[0].truncated);
    assert!(records[1].truncated);

    // 2. High-level loader integration with generation checks (Zero Python subprocess)
    let loaded =
        load_leontief_atlas_priors_with_generation(&tmp_dir, Some(341905000), Some("abc123sha"));
    // Truncated cascade rows fail the five-guard contract and must not become priors.
    assert_eq!(loaded.len(), 1);
    assert_eq!(loaded[0].doc_package_key, "DOC_CETUS_V1");

    // Stale checkpoint rejected fail-closed
    let stale_cp =
        load_leontief_atlas_priors_with_generation(&tmp_dir, Some(341905900), Some("abc123sha"));
    assert!(
        stale_cp.is_empty(),
        "Stale checkpoint in Arrow must reject fail-closed"
    );

    // Mismatched SHA rejected fail-closed
    let wrong_sha = load_leontief_atlas_priors_with_generation(
        &tmp_dir,
        Some(341905000),
        Some("wrong_sha_hash"),
    );
    assert!(
        wrong_sha.is_empty(),
        "Mismatched SHA in Arrow must reject fail-closed"
    );

    // Corrupt Arrow file rejects fail-closed even if JSON exists beside it
    let json_file = tmp_dir.join("leontief_atlas_priors.json");
    std::fs::write(&json_file, r#"[{"doc_package_key":"LEGACY_DOC","move_package_digest":"0x1","module_fn":"f","stage_effort_x":1.0,"adjoint_y":1.0,"bounded_e1_prior":0.1,"spectral_radius_hat":0.5,"kappa_cond":10.0,"truncated":false}]"#).unwrap();

    std::fs::write(
        &arrow_file,
        b"ARROW1\0\0CORRUPT_FRAME_DATA_GARBAGE_BYTES_ARROW1",
    )
    .unwrap();
    let corrupt_loaded = load_leontief_atlas_priors_with_generation(&tmp_dir, None, None);
    assert!(
        corrupt_loaded.is_empty(),
        "Corrupt Arrow file must fail-closed and NEVER fall back to legacy JSON"
    );

    let _ = std::fs::remove_dir_all(&tmp_dir);
}

#[test]
fn test_arrow_ipc_missing_stability_columns_fail_closed() {
    use shadow_rust_controller::mission_filter::{
        load_leontief_atlas_priors_with_generation, parse_leontief_atlas_priors_arrow_ipc,
    };

    let tmp_dir = unique_temp_dir("arrow_ipc_missing_guards");
    let arrow_file = tmp_dir.join("leontief_atlas_priors.arrow");
    let py_bin = [
        "../.venv/Scripts/python.exe",
        "../.venv/bin/python",
        "../.venv/bin/python3",
        ".venv/Scripts/python.exe",
        ".venv/bin/python",
        "/mnt/disks/shadow-data/Shadow1/.venv/bin/python",
        "/srv/shadow/prod/venv/bin/python",
        "python3",
    ]
    .into_iter()
    .find(|p| std::path::Path::new(p).exists())
    .unwrap_or("python3");

    let py_script = r#"
import sys, pyarrow as pa, pyarrow.ipc as ipc
schema = pa.schema([
    ('doc_package_key', pa.string()),
    ('move_package_digest', pa.string()),
    ('module_fn', pa.string()),
    ('stage_effort_x', pa.float64()),
    ('adjoint_y', pa.float64()),
    ('bounded_e1_prior', pa.float64()),
    ('truncated', pa.bool_())
], metadata={'snapshot_sha256': 'abc123sha', 'checkpoint_seq': '341905794'})
batch = pa.RecordBatch.from_arrays([
    pa.array(['DOC_CETUS_V1']),
    pa.array(['0x1111222233334444']),
    pa.array(['pool::swap']),
    pa.array([2.5]),
    pa.array([0.8]),
    pa.array([0.15]),
    pa.array([False])
], schema=schema)
with open(sys.argv[1], 'wb') as f:
    writer = ipc.new_file(f, schema)
    writer.write_batch(batch)
    writer.close()
"#;
    let out = std::process::Command::new(py_bin)
        .args(["-c", py_script, &arrow_file.to_string_lossy()])
        .output()
        .expect("generate test arrow IPC file");
    assert!(
        out.status.success(),
        "PyArrow failed: {}",
        String::from_utf8_lossy(&out.stderr)
    );

    let bytes = std::fs::read(&arrow_file).expect("read arrow file");
    let (_, _, records) =
        parse_leontief_atlas_priors_arrow_ipc(&bytes).expect("parse Arrow IPC v2");
    assert_eq!(records.len(), 1);
    assert!(
        records[0].spectral_radius_hat.is_nan(),
        "missing rho must not default to a passing value"
    );
    assert!(
        records[0].kappa_cond.is_nan(),
        "missing kappa must not default to a passing value"
    );

    let loaded = load_leontief_atlas_priors_with_generation(&tmp_dir, None, Some("abc123sha"));
    assert!(
        loaded.is_empty(),
        "rows without stability guards must be rejected fail-closed"
    );

    let effort_script = r#"
import sys, pyarrow as pa, pyarrow.ipc as ipc
columns = {
    'doc_package_key': pa.array(['DOC_SYNTHETIC']),
    'move_package_digest': pa.array(['0x11112222']),
    'module_fn': pa.array(['pool::swap']),
    'stage_effort_x': pa.array([0.0]),
    'adjoint_y': pa.array([0.0]),
    'bounded_e1_prior': pa.array([0.1]),
    'spectral_radius_hat': pa.array([0.5]),
    'kappa_cond': pa.array([10.0]),
    'truncated': pa.array([False])
}
if sys.argv[2] != 'complete':
    del columns[sys.argv[2]]
table = pa.table(columns).replace_schema_metadata({
    'snapshot_sha256': 'abc123sha', 'checkpoint_seq': '341905794'
})
with ipc.new_file(sys.argv[1], table.schema) as writer:
    writer.write_table(table)
"#;
    for missing in ["complete", "stage_effort_x", "adjoint_y"] {
        let out = std::process::Command::new(py_bin)
            .args(["-c", effort_script, &arrow_file.to_string_lossy(), missing])
            .output()
            .expect("generate effort guard fixture");
        assert!(
            out.status.success(),
            "PyArrow failed: {}",
            String::from_utf8_lossy(&out.stderr)
        );
        let loaded = load_leontief_atlas_priors_with_generation(&tmp_dir, None, Some("abc123sha"));
        assert_eq!(
            loaded.len(),
            usize::from(missing == "complete"),
            "{missing}"
        );
    }

    let _ = std::fs::remove_dir_all(&tmp_dir);
}
