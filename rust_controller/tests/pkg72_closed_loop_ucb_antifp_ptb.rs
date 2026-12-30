//! PKG-72 Regression Suite: Full Closed-Loop UCB1/Leontief Steering, 17-Protocol Grounding,
//! 8-Rule `Phi_filter` (Gates A-D + `string_tools` PrecisionLoss Anti-FP), HDC-4096 Cross-Protocol
//! PTB Deduplication, Deterministic `OfflinePocBundleV1` SHA-256 Verification, and Movy Azure Paths.

use shadow_rust_controller::bandit_policy::{
    damped_subcap_leontief_prior, leontief_arm_prior, snapshot_grounded_leontief_arm_prior,
};
use shadow_rust_controller::mission_filter::{
    resolve_canonical_17_protocol_grounding, CANONICAL_17_PROTOCOL_GROUNDING,
};
use shadow_rust_controller::multi_protocol_aggregator::{
    MultiProtocolAggregator, SynthesizedCrossProtocolPtbSeed,
};
use shadow_rust_controller::offline_poc_bundle::OfflinePocBundleV1;
use shadow_rust_controller::result_schema::{ExecutionStatus, NormalizedResult, PropertyStatus};
use shadow_rust_controller::scheduler::ToolArm;
use shadow_rust_controller::validation_gate::{FullGateEvaluationInput, ValidationGate};

#[test]
fn test_pkg72_f27_bound_local_crates_preserved_at_28() {
    assert_eq!(shadow_rust_controller::bound_local_crates_count(), 28);
}

#[test]
fn test_pkg72_leontief_subcap_prior_and_arm_steering_primal_vs_adjoint() {
    // 1. Sub-0.20 differentiation preserved even with non-zero CSR boost (never clamped to 0.2000!)
    let p_low = damped_subcap_leontief_prior(0.1031, 0.08);
    let p_mid = damped_subcap_leontief_prior(0.1789, 0.08);
    let p_high = damped_subcap_leontief_prior(0.1950, 0.08);
    assert!(p_low < p_mid && p_mid < p_high);
    assert!(
        p_high < 0.2000,
        "must never flatten to 0.2000, got {}",
        p_high
    );
    assert!(p_low > 0.1031);

    // 2. High adjoint_y steers toward formal/concolic verification
    let pareto_high = [0.4, 0.88, 0.19, 0.18, 0.80, 0.0, 0.0, 0.0, 0.0, 0.0];
    let (arm_prover, bonus_prover) =
        leontief_arm_prior(0.40, 0.88, &pareto_high, true, true, true, false)
            .expect("high adjoint with companion spec");
    assert_eq!(arm_prover, ToolArm::SuiMoveProver);
    assert!(bonus_prover > 0.0 && bonus_prover <= 0.15);

    let (arm_smt, _) = leontief_arm_prior(0.40, 0.85, &pareto_high, true, false, true, false)
        .expect("high adjoint with grounded SMT");
    assert_eq!(arm_smt, ToolArm::Z3Cvc5Smt);

    let (arm_concolic, _) = leontief_arm_prior(0.40, 0.85, &pareto_high, false, false, true, false)
        .expect("high adjoint fallback to MovyConcolic");
    assert_eq!(arm_concolic, ToolArm::MovyConcolic);

    // 3. High stage_effort_x (primal_x) steers toward MovyFuzzer / ParallaxForkReplay
    let pareto_mod = [0.90, 0.30, 0.18, 0.17, 0.50, 0.0, 0.0, 0.0, 0.0, 0.0];
    let (arm_fuzz, _) = leontief_arm_prior(0.90, 0.30, &pareto_mod, true, true, false, false)
        .expect("high primal_x without live fork");
    assert_eq!(arm_fuzz, ToolArm::MovyFuzzer);

    let pareto_fork = [0.95, 0.60, 0.70, 0.70, 0.85, 0.0, 0.0, 0.0, 0.0, 0.0];
    let (arm_fork, _) = leontief_arm_prior(0.95, 0.60, &pareto_fork, true, true, true, false)
        .expect("high primal_x + high pareto + live fork");
    assert_eq!(arm_fork, ToolArm::ParallaxForkReplay);

    // 4. Admin/setup targets receive None (strict guardrail)
    assert!(leontief_arm_prior(0.95, 0.95, &pareto_fork, true, true, true, true).is_none());
}

#[test]
fn test_pkg72_leontief_arm_prior_requires_validated_snapshot() {
    let pareto = [0.0; 10];
    // Without a guard-passing snapshot the neutral 0.5/0.5 placeholders must not steer the bandit.
    assert!(snapshot_grounded_leontief_arm_prior(None, &pareto, true, true, true, false).is_none());

    let grounded =
        snapshot_grounded_leontief_arm_prior(Some((0.40, 0.88)), &pareto, true, true, true, false);
    assert_eq!(
        grounded,
        leontief_arm_prior(0.40, 0.88, &pareto, true, true, true, false)
    );
    assert!(grounded.is_some());
}

#[test]
fn leontief_json_requires_both_effort_and_adjoint() {
    use shadow_rust_controller::bandit_policy::LeontiefAtlasPrior;
    use shadow_rust_controller::mission_filter::to_leontief_prior_snapshot;

    let complete = serde_json::json!({
        "doc_package_key": "DOC_SYNTHETIC",
        "move_package_digest": "0x11112222",
        "module_fn": "pool::swap",
        "stage_effort_x": 0.0,
        "adjoint_y": 0.0,
        "bounded_e1_prior": 0.1,
        "spectral_radius_hat": 0.5,
        "kappa_cond": 10.0,
        "truncated": false
    });
    let prior: LeontiefAtlasPrior = serde_json::from_value(complete.clone()).unwrap();
    assert!(to_leontief_prior_snapshot(&prior).passes_five_guards());

    for missing in ["stage_effort_x", "adjoint_y"] {
        let mut row = complete.clone();
        row.as_object_mut().unwrap().remove(missing);
        let prior: LeontiefAtlasPrior = serde_json::from_value(row).unwrap();
        assert!(
            !to_leontief_prior_snapshot(&prior).passes_five_guards(),
            "{missing}"
        );
    }
}

#[test]
fn test_pkg72_canonical_17_protocol_grounding_and_knowdit_enrichment() {
    assert_eq!(CANONICAL_17_PROTOCOL_GROUNDING.len(), 17);
    let tmp = std::env::temp_dir().join(format!("pkg72_grounding_{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&tmp);
    let ipc_dir = tmp.join("ipc");
    let data_dir = tmp.join("data");
    std::fs::create_dir_all(&ipc_dir).unwrap();
    std::fs::create_dir_all(data_dir.join("knowledge")).unwrap();

    std::fs::write(
        ipc_dir.join("knowdit_facts.json"),
        serde_json::json!({
            "targets": {
                "kriya_dex": {
                    "functions": ["0xa0eba10b::spot_dex::swap_token_x"]
                }
            }
        })
        .to_string(),
    )
    .unwrap();

    for &(proto, _, _, _, _) in CANONICAL_17_PROTOCOL_GROUNDING {
        let g = resolve_canonical_17_protocol_grounding(proto, &ipc_dir, &data_dir)
            .unwrap_or_else(|| panic!("canonical protocol '{}' must resolve", proto));
        assert!(g.package_digest.starts_with("0x"));
        assert_eq!(g.package_digest.len(), 66);
        assert!(g.checkpoint > 0);
        assert!(!g.module_name.is_empty());
        assert!(!g.function_name.is_empty());
    }

    let kriya = resolve_canonical_17_protocol_grounding("kriya", &ipc_dir, &data_dir).unwrap();
    assert_eq!(
        kriya.package_digest,
        "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66"
    );
    assert_eq!(kriya.module_name, "spot_dex");
    assert_eq!(kriya.function_name, "swap_token_x");
    assert!(kriya.source_origin.contains("knowdit_facts"));

    // Empty / short / unknown aliases must return None (fail-closed)
    assert!(resolve_canonical_17_protocol_grounding("", &ipc_dir, &data_dir).is_none());
    assert!(resolve_canonical_17_protocol_grounding("ab", &ipc_dir, &data_dir).is_none());
    assert!(
        resolve_canonical_17_protocol_grounding("unregistered_proto", &ipc_dir, &data_dir)
            .is_none()
    );

    // `facts` array format in knowdit_facts.json must also enrich concrete module::function
    std::fs::write(
        ipc_dir.join("knowdit_facts.json"),
        serde_json::json!({
            "facts": [
                { "target": "navi_prime", "module": "lending", "function": "liquidate_position" }
            ]
        })
        .to_string(),
    )
    .unwrap();
    let navi = resolve_canonical_17_protocol_grounding("navi", &ipc_dir, &data_dir).unwrap();
    assert_eq!(navi.module_name, "lending");
    assert_eq!(navi.function_name, "liquidate_position");
    assert!(navi.source_origin.contains("knowdit_facts"));

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_pkg72_full_8_rule_phi_filter_gates_a_to_d_and_string_tools_fp_rejection() {
    let gate = ValidationGate::new();
    let valid_magic = [0xa1u8, 0x1c, 0xeb, 0x0b, 0x06, 0x00];
    let bad_magic = [0x00u8, 0x01, 0x02, 0x03];
    let formula_sha = "a".repeat(64);
    let families = vec!["movy_fuzzer".to_string(), "z3_cvc5_smt".to_string()];

    let base = FullGateEvaluationInput {
        source_path: "move_targets/kriya/sources/spot_dex.move",
        package_digest: "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66",
        property_id: "PROP_TYPE_CONV_001",
        target_module: "spot_dex",
        target_function: "swap_token_x",
        assumptions: &[],
        trace_text: "TypeConversion on Pool<SUI, USDC>",
        bytecode_bytes: Some(&valid_magic),
        disjoint_witness_families: &families,
        formula_sha256: &formula_sha,
        bayes_posterior: 0.934615,
        confirmed_non_vacuous: true,
        patched_control_executed: true,
        patched_control_clean: true,
        patched_control_profit_usd: 0.0,
        is_admin_cap_only: false,
        requires_pyth_oracle: true,
        pyth_price_info_bcs_len: Some(149),
        uses_dummy_vaa: false,
        net_extraction_usd: 450.0,
        verifier_signoff: true,
        is_technical_defect_witness: false,
        is_misbound_admin_cap_acl_defect: false,
    };

    // 1. All 8 rules pass + >$100 + @verifier signoff -> VERIFIED_E3
    let v_e3 = gate.evaluate_full_8_rule_phi_filter(&base);
    assert!(
        v_e3.all_8_rules_passed,
        "expected pass, got {:?}",
        v_e3.failed_rules
    );
    assert_eq!(v_e3.disposition, "VERIFIED_E3");

    // 2. Without @verifier signoff (or <= $100) -> VERIFIED_E2 (strict E2 != E3)
    let mut e2_in = base.clone();
    e2_in.verifier_signoff = false;
    assert_eq!(
        gate.evaluate_full_8_rule_phi_filter(&e2_in).disposition,
        "VERIFIED_E2"
    );

    // 3. Benign string_tools PrecisionLoss (#69 Azure 413/424 crash class) -> REJECTED_FP
    let mut str_fp = base.clone();
    str_fp.property_id = "PrecisionLoss";
    str_fp.target_module = "string_tools";
    str_fp.target_function = "u64_to_string";
    str_fp.trace_text = "PrecisionLoss in string_tools::u64_to_string (/10 formatting)";
    let v_str = gate.evaluate_full_8_rule_phi_filter(&str_fp);
    assert_eq!(v_str.disposition, "REJECTED_FP");
    assert!(v_str.is_false_positive);

    // 4. Bad Move magic -> REJECTED_FP
    let mut bad_m = base.clone();
    bad_m.bytecode_bytes = Some(&bad_magic);
    assert_eq!(
        gate.evaluate_full_8_rule_phi_filter(&bad_m).disposition,
        "REJECTED_FP"
    );

    // 5. Coupled Patched-Negative-Control reproduced profit > $0 OR NaN/Inf -> REJECTED_FP
    let mut patched_fp = base.clone();
    patched_fp.patched_control_profit_usd = 25.0;
    assert_eq!(
        gate.evaluate_full_8_rule_phi_filter(&patched_fp)
            .disposition,
        "REJECTED_FP"
    );

    let mut patched_nan = base.clone();
    patched_nan.patched_control_profit_usd = f64::NAN;
    assert_eq!(
        gate.evaluate_full_8_rule_phi_filter(&patched_nan)
            .disposition,
        "REJECTED_FP",
        "NaN patched_control_profit_usd must fail closed as REJECTED_FP"
    );

    // 6. Dummy Pyth VAA -> REJECTED_FP; wrong Pyth BCS len (not 149B) -> UNPROVEN_E1
    let mut dummy_vaa = base.clone();
    dummy_vaa.uses_dummy_vaa = true;
    assert_eq!(
        gate.evaluate_full_8_rule_phi_filter(&dummy_vaa).disposition,
        "REJECTED_FP"
    );

    let mut short_pyth = base.clone();
    short_pyth.pyth_price_info_bcs_len = Some(64);
    assert_eq!(
        gate.evaluate_full_8_rule_phi_filter(&short_pyth)
            .disposition,
        "UNPROVEN_E1"
    );
}

#[test]
fn test_pkg72_offline_poc_bundle_deterministic_sha256_binding_and_tamper_detection() {
    let mut res = NormalizedResult::default();
    res.job_id = "JOB-PKG72-001".to_string();
    res.property_id = "PROP_KRIYA_001".to_string();
    res.target_module = "spot_dex".to_string();
    res.package_digest =
        "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66".to_string();
    res.execution_status = ExecutionStatus::Completed;
    res.property_status = PropertyStatus::ViolationCandidate;
    res.dual_tool_confirmation = true;
    res.reproduced_on_fork = true;
    res.delta_accum_usd = 250.0;
    res.gas_cost_usd = 0.05;

    let mut bundle = OfflinePocBundleV1::from_verified_result(
        &res,
        341_905_794,
        1302,
        vec!["spot_dex::swap_token_x".to_string()],
        "BYTECODE_GROUNDED_SMT2",
        "type_conversion_invariant",
        "(check-sat)",
        0,
        "0",
        "v0.0.4",
        true,
    );

    let artifact_bytes = b"deterministic_ptb_and_witness_trace_payload_v1";
    let digest = bundle.bind_artifact_bytes_sha256(artifact_bytes);
    assert_eq!(digest.len(), 64);
    assert!(bundle.verify_artifact_bytes_sha256(artifact_bytes));
    assert!(!bundle.verify_artifact_bytes_sha256(b"deterministic_ptb_and_witness_trace_payload_v2"));
}

#[test]
fn test_pkg72_hdc4096_popcnt_dedup_before_ipc_cross_protocol_ptb_seeds() {
    let s1 = SynthesizedCrossProtocolPtbSeed {
        seed_id: "seed_1".to_string(),
        file_path: "/tmp/s1.json".to_string(),
        protocols: vec!["cetus_clmm".to_string(), "navi_prime".to_string()],
        checkpoint: 341_905_794,
        command_count: 2,
        shared_object_ids: vec!["0xabc".to_string()],
        bcs_ready: true,
    };
    let s1_dup = SynthesizedCrossProtocolPtbSeed {
        seed_id: "seed_1_dup".to_string(),
        ..s1.clone()
    };
    let s2 = SynthesizedCrossProtocolPtbSeed {
        seed_id: "seed_2".to_string(),
        file_path: "/tmp/s2.json".to_string(),
        protocols: vec![
            "kriya_dex".to_string(),
            "flowx_clmm".to_string(),
            "bluefin_spot".to_string(),
        ],
        checkpoint: 341_905_794,
        command_count: 3,
        shared_object_ids: vec!["0xdef".to_string()],
        bcs_ready: true,
    };

    let deduped =
        MultiProtocolAggregator::deduplicate_ptb_seeds_with_hdc4096(vec![s1, s1_dup, s2], 640);
    assert_eq!(
        deduped.len(),
        2,
        "exact duplicate must be dropped by HdcSignature4096 POPCNT"
    );
    assert_eq!(deduped[0].seed_id, "seed_1");
    assert_eq!(deduped[1].seed_id, "seed_2");
}

#[test]
fn test_pkg72_movy_azure_snapshot_paths_prioritized_in_fuzz_and_prepare() {
    let manifest_dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
    let fuzz_rs = std::fs::read_to_string(
        manifest_dir.join("../external_frameworks/movy/crates/movy/src/sui/fuzz.rs"),
    )
    .expect("read movy fuzz.rs");
    let prepare_rs = std::fs::read_to_string(
        manifest_dir.join("../external_frameworks/movy/crates/movy/src/sui/prepare.rs"),
    )
    .expect("read movy prepare.rs");

    let azure_idx_fuzz = fuzz_rs
        .find("/srv/shadow/prod/movy_runs/cetus_clmm/output_latest/env.bin")
        .expect("Azure prod snapshot path present in fuzz.rs");
    let gcp_idx_fuzz = fuzz_rs
        .find("/mnt/disks/shadow-data/movy_runs/cetus_clmm/output_latest/env.bin")
        .expect("GCP legacy fallback present in fuzz.rs");
    assert!(
        azure_idx_fuzz < gcp_idx_fuzz,
        "Azure path must precede legacy GCP path in fuzz.rs"
    );
    assert!(
        fuzz_rs.contains("has_shm_master"),
        "short-slice master snapshot pre-seeding must be enabled when shm master exists"
    );

    let azure_idx_prep = prepare_rs
        .find("/srv/shadow/prod/movy_runs/cetus_clmm/output_latest/env.bin")
        .expect("Azure prod snapshot path present in prepare.rs");
    let gcp_idx_prep = prepare_rs
        .find("/mnt/disks/shadow-data/movy_runs/cetus_clmm/output_latest/env.bin")
        .expect("GCP legacy fallback present in prepare.rs");
    assert!(
        azure_idx_prep < gcp_idx_prep,
        "Azure path must precede legacy GCP path in prepare.rs"
    );
}
