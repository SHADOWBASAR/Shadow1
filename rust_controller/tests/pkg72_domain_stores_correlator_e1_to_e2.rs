//! Regression Suite (`#91`): All 5 `data/knowledge_stores/*`, `DOM-001..101`,
//! `codex_model_router_8_couplings_specs.json` (8 couplings), 10 `SignedU256` micro-drain metrics,
//! non-vacuous Move 2024 `#[spec(prove)]`, bytecode-grounded `QF_BV256`, stateful Movy harnesses,
//! and automatic `E1 -> E2` disjoint second-family + coupled `:9005` Patched-Negative-Control dispatch.

use shadow_rust_controller::accumulation_engine::TenAccumulationMetrics;
use shadow_rust_controller::cross_protocol_correlator::{
    CorrelationSlice, RollingCrossProtocolWindow,
};
use shadow_rust_controller::invariant_synthesizer::{
    synthesize_grounded_smt2_with_accumulation_and_couplings,
    synthesize_stateful_movy_oracle_harness, DomainKnowledgeIndex,
};
use shadow_rust_controller::prover_smt::ProverSmtRunner;
use shadow_rust_controller::scheduler::ToolArm;
use shadow_rust_controller::trigger_engine::TriggerEngine;
use std::path::Path;

#[test]
fn test_f27_bound_local_crates_is_28() {
    assert_eq!(shadow_rust_controller::bound_local_crates_count(), 28);
}

#[test]
fn test_all_5_knowledge_stores_dom101_and_8_couplings_loaded_from_repo() {
    let repo_root = Path::new(env!("CARGO_MANIFEST_DIR")).parent().unwrap();
    let idx = DomainKnowledgeIndex::load_from_root(repo_root);

    // All 5 knowledge stores loaded with real records
    for store in [
        "dokuwissen",
        "codewissen",
        "laufzeitwissen",
        "verifikationswissen",
        "graphwissen",
    ] {
        assert!(
            idx.loaded_knowledge_stores.iter().any(|s| s == store),
            "missing knowledge store: {}",
            store
        );
        let cnt = idx
            .knowledge_store_record_counts
            .get(store)
            .copied()
            .unwrap_or(0);
        assert!(cnt > 0, "knowledge store '{}' must have >0 records", store);
    }
    assert!(
        idx.verification_rules.len() >= 10,
        "expected >=10 KNOW-SUI-* rules from verifikationswissen, got {}",
        idx.verification_rules.len()
    );
    assert!(
        idx.verification_rules
            .iter()
            .any(|r| r.record_id == "KNOW-SUI-DEFI-ACCOUNTING-001"),
        "KNOW-SUI-DEFI-ACCOUNTING-001 must be loaded"
    );

    // All 8 cross-protocol couplings loaded from codex_model_router_8_couplings_specs.json
    assert_eq!(
        idx.couplings.len(),
        8,
        "all 8 canonical couplings must be loaded"
    );

    // Valid DOM-001..101 patterns loaded (excluding placeholder stubs 83..94)
    assert!(
        idx.valid_catalog_patterns_count() >= 50,
        "expected >=50 valid DOM patterns, got {}",
        idx.valid_catalog_patterns_count()
    );

    // Match against real NAVI/Oracle target pulls coupling + KNOW-SUI verification rules
    let m = idx.match_for_target(
        "NAVI_Prime",
        "oracle_router",
        "get_dual_oracle_price",
        &["W4:LAG_WINDOW".to_string()],
    );
    assert!(
        !m.matched_verification_rule_ids.is_empty(),
        "expected KNOW-SUI-* verification rules matched for NAVI oracle target"
    );
    assert!(
        !m.matched_coupling_ids.is_empty(),
        "expected coupling match from codex_model_router_8_couplings_specs.json"
    );
}

#[test]
fn test_ten_accumulation_metrics_signed_u256_vector_and_dominant_signal() {
    let m = TenAccumulationMetrics {
        cumulative_value_delta: 250_000_000,
        cumulative_reserve_delta: -250_000_000,
        cumulative_share_drift: 0.0025,
        cumulative_debt_drift: 0.0,
        oracle_age_and_deviation: 18_500.0,
        rounding_remainder_sum: 420_000,
        unique_state_transitions: 12,
        version_mix: 2,
        cross_protocol_path_count: 3,
        reproducibility_score: 1.0,
    };
    let vec = m.to_signed_u256_vector();
    assert_eq!(vec.len(), 10);
    assert_eq!(vec[0].limbs[0], 250_000_000);
    assert!(vec[1].negative);
    assert_eq!(vec[5].limbs[0], 420_000);
    assert_eq!(vec[7].limbs[0], 2);
    assert_eq!(vec[8].limbs[0], 3);

    let (sig_name, sig_val) = m.dominant_micro_drain_signal().expect("dominant signal");
    assert_eq!(sig_name, "M6_ROUNDING_REMAINDER_MICRO_DRAIN");
    assert_eq!(sig_val.limbs[0], 420_000);

    let m_ver = TenAccumulationMetrics {
        version_mix: 2,
        ..Default::default()
    };
    assert_eq!(
        m_ver.dominant_micro_drain_signal().map(|(k, _)| k),
        Some("M8_VERSION_MIX_UPGRADE")
    );
}

#[test]
fn test_grounded_move2024_spec_prove_qf_bv256_and_stateful_movy_harness() {
    let tmp = std::env::temp_dir().join(format!("pkg72_domain_synth_{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&tmp);
    let src_dir = tmp.join("sources");
    std::fs::create_dir_all(&src_dir).unwrap();
    std::fs::write(
        src_dir.join("pool.move"),
        "module cetus::pool {\n\
         \x20   public struct Pool<phantom A, phantom B> has key {\n\
         \x20       id: UID,\n\
         \x20       reserve_a: u64,\n\
         \x20       fee_bps: u64,\n\
         \x20   }\n\
         \x20   public fun swap_exact_in(pool: &mut Pool<u64, u64>, amount_in: u64): u64 {\n\
         \x20       let fee = (amount_in * 30) / 10000;\n\
         \x20       pool.reserve_a = pool.reserve_a + amount_in;\n\
         \x20       amount_in - fee\n\
         \x20   }\n\
         }\n",
    )
    .unwrap();

    let acc = TenAccumulationMetrics {
        rounding_remainder_sum: 150_000,
        cumulative_value_delta: 50_000_000,
        cross_protocol_path_count: 2,
        ..Default::default()
    };

    // 1. Non-vacuous Move 2024 #[spec(prove)]
    let spec_prove = ProverSmtRunner::synthesize_move2024_spec_prove_module(
        &tmp,
        "pool",
        "swap_exact_in",
        "PROP_CETUS_ROUND_01",
        "fee_rounded_up_and_reserve_non_decreasing",
        Some("COUPLING-02-CETUS-DEEPBOOK"),
        Some("KNOW-SUI-DEFI-ACCOUNTING-001"),
        Some(&acc),
    )
    .expect("Move 2024 #[spec(prove)] synthesized");
    assert!(spec_prove.contains("#[spec(prove)]"));
    assert!(spec_prove.contains("cetus::pool::Pool"));
    assert!(spec_prove.contains("COUPLING-02-CETUS-DEEPBOOK"));
    assert!(spec_prove.contains("KNOW-SUI-DEFI-ACCOUNTING-001"));
    assert!(spec_prove.contains("M6_ROUNDING_REMAINDER_MICRO_DRAIN"));
    assert!(!spec_prove.contains("ensures(true)"));

    // 2. Stateful Movy --extra-sources harness
    let harness = synthesize_stateful_movy_oracle_harness(
        "Cetus_CLMM",
        "pool",
        "swap_exact_in",
        &tmp,
        "M2_MUL_DIV_ROUNDING_FEE_ASYMMETRY",
        "post_reserve + fee_paid >= pre_reserve",
        Some("COUPLING-02-CETUS-DEEPBOOK"),
        Some("KNOW-SUI-DEFI-ACCOUNTING-001"),
        Some(&acc),
    )
    .expect("stateful Movy harness synthesized");
    assert!(harness.contains("STATEFUL_MUTABLE_SHARED_OBJECT"));
    assert!(harness.contains("assert_post_swap_exact_in_solvency"));
    assert!(harness.contains("SHADOW_MAX_ROUNDING_DUST: u64 = 150000"));
    assert!(harness.contains("oracle::crash_because"));
    // PKG161 P1-8: the stateful oracle is PROTOCOL-BOUND -- it names the
    // target's real mutable state object (pool) and its actually accessed
    // fields (reserve_a, fee_bps) instead of generic free parameters.
    assert!(harness.contains("state_object=pool"));
    assert!(harness.contains("bound_fields=[reserve_a,fee_bps]"));
    assert!(harness.contains("classification=[reserve_a=solvency,fee_bps=fee]"));
    assert!(harness.contains("assert_post_swap_exact_in_protocol_bound"));
    assert!(harness.contains("pre_pool_reserve_a: u128"));
    assert!(harness.contains("protocol-bound solvency on the real state field pool.reserve_a"));

    // 3. Bytecode-grounded QF_BV256 with coupling + rule + SignedU256 accumulation
    let smt_plan = synthesize_grounded_smt2_with_accumulation_and_couplings(
        &tmp,
        "pool",
        "swap_exact_in",
        &["W3:ROUNDING_FARM".to_string()],
        &["10000".to_string()],
        Some("COUPLING-02-CETUS-DEEPBOOK"),
        Some("KNOW-SUI-DEFI-ACCOUNTING-001"),
        Some(&acc),
    );
    let smt2 = smt_plan.smt2_str().expect("grounded QF_BV256 SMT2");
    assert!(smt2.contains(";; [BYTECODE_GROUNDED_SMT2]"));
    assert!(smt2.contains(";; [COUPLING_BOUND] coupling_id=COUPLING-02-CETUS-DEEPBOOK"));
    assert!(smt2.contains(";; [VERIFICATION_STORE_RULE] rule_id=KNOW-SUI-DEFI-ACCOUNTING-001"));
    assert!(smt2
        .contains(";; [ACCUMULATION_10D_SIGNED_U256] dominant=M6_ROUNDING_REMAINDER_MICRO_DRAIN"));

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_cross_protocol_correlator_and_trigger_engine_e1_to_e2_disjoint_dispatch() {
    let mut win = RollingCrossProtocolWindow::default();
    let shared_oracle =
        "0x1568865ed9a0b5edaa22f702461804f314a37f2c235774a4387ded36ddb61a33".to_string();
    win.record_slice(CorrelationSlice {
        checkpoint: 341_905_794,
        protocol: "Cetus_CLMM".to_string(),
        module_id: "cetus::pool".to_string(),
        parallax_report: None,
        prover_report: None,
        static_taint_warnings: vec!["W4:LAG_WINDOW".to_string()],
        shared_objects: vec![shared_oracle.clone()],
        executed_cross_protocol_ptb: false,
        recorded_at_utc: String::new(),
    });
    win.record_slice(CorrelationSlice {
        checkpoint: 341_905_794,
        protocol: "NAVI_Prime".to_string(),
        module_id: "navi::lending".to_string(),
        parallax_report: None,
        prover_report: None,
        static_taint_warnings: vec![],
        shared_objects: vec![shared_oracle.clone()],
        executed_cross_protocol_ptb: false,
        recorded_at_utc: String::new(),
    });

    let te = TriggerEngine::default();
    for primary in [
        ToolArm::MovyFuzzer,
        ToolArm::Z3Cvc5Smt,
        ToolArm::SkryDatalog,
    ] {
        let plan = win.plan_e1_corroboration_for_anchor(
            &te,
            primary,
            "NAVI_Prime",
            "lending",
            "borrow_coin",
            "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
            &[shared_oracle.clone()],
            true,
            true,
            true,
        );
        assert!(
            plan.families_strictly_disjoint,
            "E1->E2 dispatch for {:?} must pick a strictly disjoint family (got {:?})",
            primary, plan.secondary_arm
        );
        assert_ne!(plan.primary_family, plan.secondary_family);
        assert!(plan.require_patched_negative_control);
        assert_eq!(plan.patched_control_rpc, "http://127.0.0.1:9006");
        assert!(plan.partner_protocols.iter().any(|p| p == "Cetus_CLMM"));

        // Gate-B honesty regression (#101): initial E1 job MUST carry ONLY 1-bit primary family mask!
        let job = plan.to_initial_e1_validation_job(
            format!("E1-DISJOINT-TEST-{:?}", primary),
            "PROP_TEST_01".to_string(),
            341_905_794,
            primary.name(),
            &plan.primary_family,
            1u64 << 2,
        );
        assert_eq!(
            job.witness_families_mask.count_ones(),
            1,
            "initial uncorroborated E1 job must never pre-populate a 2-bit witness_families_mask"
        );
        assert!(!job.non_vacuous_verified);
        assert_eq!(job.bayes_confidence, 0.0);
    }

    // 8-link live synthesis path regression (#101): MarkovInvariantSynthesizer::synthesize_next_plan
    // must populate stateful_movy_harness_move, move2024_spec_prove_module, matched_verification_rule_ids,
    // and accumulation-enriched QF_BV256 SMT2 directly in live src/ synthesis.
    let tmp = std::env::temp_dir().join(format!("pkg72_synth_live_8link_{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&tmp);
    let src_dir = tmp.join("sources");
    std::fs::create_dir_all(&src_dir).unwrap();
    std::fs::write(
        src_dir.join("pool.move"),
        "module cetus::pool {\n\
         \x20   public struct Pool<phantom A, phantom B> has key { id: UID, reserve_a: u64 }\n\
         \x20   public fun swap_exact_in(pool: &mut Pool<u64, u64>, amount_in: u64): u64 {\n\
         \x20       let fee = (amount_in * 30) / 10000;\n\
         \x20       pool.reserve_a = pool.reserve_a + amount_in;\n\
         \x20       amount_in - fee\n\
         \x20   }\n\
         }\n",
    )
    .unwrap();
    let repo_root = Path::new(env!("CARGO_MANIFEST_DIR")).parent().unwrap();
    let mut synth = shadow_rust_controller::invariant_synthesizer::MarkovInvariantSynthesizer::with_knowledge_root(repo_root);
    let seed = shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D::new_canonical(
        "Cetus_CLMM",
        "pool",
        "swap_exact_in",
        "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        341_905_794,
        1,
        1,
    );
    let markov_policy = shadow_rust_controller::scheduler_mmode::DirichletMarkovPolicy::default();
    let archive = shadow_rust_controller::scheduler_mmode::MapElitesArchive::default();
    let live_plan = synth.synthesize_next_plan(
        &tmp,
        &seed,
        &markov_policy,
        &archive,
        &[],
        &["W3:ROUNDING_FARM".to_string()],
        &[],
    );
    assert!(
        !live_plan.matched_verification_rule_ids.is_empty(),
        "live synthesize_next_plan must match KNOW-SUI-* verification rules"
    );
    assert!(
        live_plan
            .stateful_movy_harness_move
            .as_deref()
            .is_some_and(|s| s.contains("STATEFUL_MUTABLE_SHARED_OBJECT")),
        "live synthesize_next_plan must emit stateful_movy_harness_move"
    );
    assert!(
        live_plan
            .move2024_spec_prove_module
            .as_deref()
            .is_some_and(|s| s.contains("#[spec(prove)]")),
        "live synthesize_next_plan must emit non-vacuous move2024_spec_prove_module"
    );
    assert!(
        live_plan
            .smt_plan
            .smt2_str()
            .is_some_and(|s| s.contains(";; [ACCUMULATION_10D_SIGNED_U256]")),
        "live synthesize_next_plan must emit accumulation-enriched QF_BV256 SMT2"
    );
    let _ = std::fs::remove_dir_all(&tmp);
}
