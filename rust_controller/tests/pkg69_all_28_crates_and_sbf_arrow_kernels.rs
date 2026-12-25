//! PKG-69 (Stufe 16 / Slot 16B):
//! End-to-End Verification of all 28 Bound Local Rust Crates, SBF-v1 / Arrow-IPC-v2 Readers,
//! Prequential Hedge / Discounted UCB1 / E1 Decay, Sink-Distance Damping, Call-Graph Reachability,
//! 4096-Bit HDC Deduplication, 4D MAP-Elites + 10D Pareto Frontier, Grounded QF_BV 256-Bit SMT2
//! Synthesis, and Quantitative Rust-Kernel Selection Advantage (`Recall@5 == 1.00` vs FIFO `<= 0.20`).

use std::collections::{HashMap, HashSet};
use std::path::PathBuf;

use shadow_rust_controller::bandit_policy::LeontiefAtlasPrior;
use shadow_rust_controller::bound_local_crates_count;
use shadow_rust_controller::invariant_synthesizer::{
    synthesize_grounded_smt2_from_source, synthesize_grounded_smt2_from_source_with_mutation,
    AdaptiveInvariantFamily, AdaptiveInvariantMutationState,
};
use shadow_rust_controller::mission_filter::{
    encode_leontief_atlas_priors_sbf, load_graph_action_context,
    load_leontief_atlas_priors_with_generation, parse_leontief_atlas_priors_arrow_ipc,
    parse_leontief_atlas_priors_sbf, select_next_adaptive_mission_idx_with_graph_action,
};
use shadow_rust_controller::scheduler_mmode::{
    MapElitesFitness, MapElitesFitness10D, MapElitesGrid4D, ParetoTrace,
};
use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;
use shadow_rust_controller::storage_router::{
    HdcDeduplicator, HdcSignature4096, PersistedFeedbackState,
};

fn unique_temp_dir(label: &str) -> PathBuf {
    let nanos = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let dir = std::env::temp_dir().join(format!(
        "shadow_pkg69_{}_{}_{}",
        label,
        std::process::id(),
        nanos
    ));
    std::fs::create_dir_all(&dir).expect("create temp dir");
    dir
}

fn make_seed(
    proto: &str,
    module: &str,
    func: &str,
    digest: &str,
    dt_id: usize,
) -> ConcreteExecutionSeed4D {
    ConcreteExecutionSeed4D::new_canonical(proto, module, func, digest, 341_905_794, dt_id, 0)
}

#[test]
fn test_pkg69_01_bound_28_crates_and_direct_kernel_invocations() {
    assert_eq!(
        bound_local_crates_count(),
        28,
        "F-27/F-28: all 28 local crates must remain bound"
    );

    // shadow_graph_projection
    let bv = shadow_graph_projection::BitVectorProjection::new(16);
    assert_eq!(bv.node_count, 16);
    assert_eq!(bv.adjacency_bits.len(), 4);

    // shadow_scheduler
    assert!((shadow_scheduler::MANDATORY_EXPLORATION_RESERVE - 0.15).abs() < 1e-12);
    let e1 = shadow_scheduler::E1PriorWeight::clamped(0.18, 0);
    assert!((e1.0 - 0.18).abs() < 1e-12);

    // shadow_search_planner
    assert_eq!(shadow_search_planner::FOCUSED_MISSION_SPACE, 796);
    let reach = shadow_search_planner::CallGraphReachability::resolve(
        "cetus::pool::swap",
        shadow_search_planner::MoveFunctionVisibility::Entry,
        &[],
    );
    assert!(reach.is_externally_callable);

    // shadow_domain
    let defect_classes = shadow_domain::canonical_30_defect_classes();
    assert_eq!(defect_classes.len(), 30);

    // shadow_validators
    let mut gate = shadow_validators::AntiFpGateCheck {
        compiler_supported: true,
        primary_completed: true,
        secondary_completed: true,
        independent_solver_families: true,
        vacuous_requires_check_false: true,
        patched_ground_truth_zero_fp: true,
        fork_reproducibility_score: 0.99,
        delta_accum_net: 250.0,
        package_digest_matches: true,
        reproduced_on_fork: true,
        capability_authorization_valid: true,
        negative_cache_hit: false,
        formal_invariant_violated: true,
    };
    assert!(gate.passes_all_7_rules());
    gate.patched_ground_truth_zero_fp = false;
    assert!(!gate.passes_all_7_rules());

    // shadow_replay
    let net = shadow_replay::compute_net_accumulation(500.0, 0.25, 1.75);
    assert!((net - 498.0).abs() < 1e-12);

    // movy_adapter_oracles
    let oracle_src = movy_adapter_oracles::generate_extra_sources_oracle_module(None);
    assert!(oracle_src.contains("module 0xdeadbeef::oracle"));
    assert!(!movy_adapter_oracles::is_true_back_edge(
        10,
        1,
        "wit_table",
        "new"
    ));
    assert!(movy_adapter_oracles::is_true_back_edge(
        10, 2, "pool", "swap"
    ));

    // movy_adapter_smt
    let smt = movy_adapter_smt::QfBv256RaceWitness::build_cetus_checked_shlw_qf_bv256();
    assert!(smt.contains("(set-logic QF_BV)"));
    assert!(smt.contains("(_ BitVec 256)"));
    let words = movy_adapter_smt::parse_bv256_literal("#x0000000000000001")
        .expect("must parse 256-bit hex literal");
    assert_eq!(words, [1, 0, 0, 0]);
}

#[test]
fn test_pkg69_02_csr_matvec_bitvector_and_leontief_five_guards() {
    use shadow_graph_projection::{BitVectorProjection, CsrMatrixF64, LeontiefPriorSnapshot};

    // A[target, source] orientation:
    // row 0 (target=0): empty
    // row 1 (target=1): 0.4 * x[0]
    // row 2 (target=2): 0.5 * x[0] + 0.25 * x[1]
    let csr = CsrMatrixF64 {
        nrows: 3,
        ncols: 3,
        indptr: vec![0, 0, 1, 3],
        indices: vec![0, 0, 1],
        data: vec![0.4, 0.5, 0.25],
    };
    let y = csr.matvec(&[2.0, 4.0, 1.0]);
    assert!((y[0] - 0.0).abs() < 1e-12);
    assert!((y[1] - 0.8).abs() < 1e-12);
    assert!((y[2] - 2.0).abs() < 1e-12);

    let bv = BitVectorProjection::new(17);
    assert_eq!(bv.node_count, 17);
    assert_eq!(bv.adjacency_bits.len(), 5);

    let valid = LeontiefPriorSnapshot {
        doc_package_key: "typus-vault".to_string(),
        move_package_digest: "0xabc123def456".to_string(),
        module_fn: "typus::vault::deposit".to_string(),
        stage_effort_x: 1.45,
        adjoint_y: 0.92,
        bounded_e1_prior: 0.18,
        spectral_radius_hat: 0.68,
        kappa_cond: 42.0,
        truncated: false,
    };
    assert!(valid.passes_five_guards());

    // Guard 1: doc_package_key == move_package_digest must fail closed
    let mut bad_same_key = valid.clone();
    bad_same_key.doc_package_key = bad_same_key.move_package_digest.clone();
    assert!(!bad_same_key.passes_five_guards());

    // Guard 2: spectral_radius_hat >= 1.0 must fail closed
    let mut bad_rho = valid.clone();
    bad_rho.spectral_radius_hat = 1.0;
    assert!(!bad_rho.passes_five_guards());

    // Guard 3: kappa_cond > 1e12 must fail closed
    let mut bad_kappa = valid.clone();
    bad_kappa.kappa_cond = 2e12;
    assert!(!bad_kappa.passes_five_guards());

    // Guard 4: negative stage_effort_x / adjoint_y must fail closed
    let mut bad_neg_x = valid.clone();
    bad_neg_x.stage_effort_x = -0.05;
    assert!(!bad_neg_x.passes_five_guards());

    let mut bad_neg_y = valid.clone();
    bad_neg_y.adjoint_y = -0.01;
    assert!(!bad_neg_y.passes_five_guards());

    // Guard 5: bounded_e1_prior > 0.20 must fail closed
    let mut bad_prior = valid.clone();
    bad_prior.bounded_e1_prior = 0.21;
    assert!(!bad_prior.passes_five_guards());
}

#[test]
fn test_pkg69_03_native_sbf_v1_and_arrow_ipc_v2_readers_and_fail_closed_guards() {
    let tmp_sbf_dir = unique_temp_dir("sbf_v1");
    let priors = vec![
        LeontiefAtlasPrior {
            doc_package_key: "typus-vault".to_string(),
            move_package_digest: "0x1111aaaa".to_string(),
            module_fn: "typus::vault::deposit".to_string(),
            stage_effort_x: 2.1,
            adjoint_y: 0.95,
            bounded_e1_prior: 0.19,
            spectral_radius_hat: 0.62,
            kappa_cond: 35.0,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        },
        LeontiefAtlasPrior {
            doc_package_key: "suilend-core".to_string(),
            move_package_digest: "0x2222bbbb".to_string(),
            module_fn: "suilend::lending_market::borrow".to_string(),
            stage_effort_x: 1.8,
            adjoint_y: 0.88,
            bounded_e1_prior: 0.17,
            spectral_radius_hat: 0.58,
            kappa_cond: 24.0,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        },
        // Guard violation (spectral_radius_hat >= 1.0): must be filtered fail-closed by loader
        LeontiefAtlasPrior {
            doc_package_key: "invalid-rho".to_string(),
            move_package_digest: "0x3333cccc".to_string(),
            module_fn: "bad::mod::fn".to_string(),
            stage_effort_x: 1.0,
            adjoint_y: 0.5,
            bounded_e1_prior: 0.15,
            spectral_radius_hat: 1.05,
            kappa_cond: 10.0,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        },
    ];
    let sha = [0xab_u8; 32];
    let expected_sha_hex = "ab".repeat(32);
    let sbf_bytes = encode_leontief_atlas_priors_sbf(&priors, &sha, 341_905_794, 1_700_000_000);
    let (hdr, parsed_sbf) =
        parse_leontief_atlas_priors_sbf(&sbf_bytes).expect("parse valid SBF-v1 payload");
    assert_eq!(hdr.checkpoint_seq, 341_905_794);
    assert_eq!(parsed_sbf.len(), 3);
    assert_eq!(parsed_sbf[0].module_fn, "typus::vault::deposit");
    assert_eq!(parsed_sbf[1].module_fn, "suilend::lending_market::borrow");

    // Corrupt SBF magic fails closed with Err
    let mut bad_sbf = sbf_bytes.clone();
    bad_sbf[0] = b'X';
    assert!(parse_leontief_atlas_priors_sbf(&bad_sbf).is_err());

    // High-level SBF loader enforces guards & SHA generation check
    std::fs::write(tmp_sbf_dir.join("leontief_atlas_priors.sbf"), &sbf_bytes).unwrap();
    let loaded_sbf = load_leontief_atlas_priors_with_generation(
        &tmp_sbf_dir,
        Some(341_905_794),
        Some(&expected_sha_hex),
    );
    assert_eq!(
        loaded_sbf.len(),
        2,
        "guard-violating 3rd row must be filtered fail-closed"
    );
    let tampered_sha_sbf = load_leontief_atlas_priors_with_generation(
        &tmp_sbf_dir,
        Some(341_905_794),
        Some(&"cd".repeat(32)),
    );
    assert!(
        tampered_sha_sbf.is_empty(),
        "tampered expected SHA-256 must reject SBF fail-closed"
    );
    let _ = std::fs::remove_dir_all(&tmp_sbf_dir);

    // Arrow IPC v2 multi-row function-granular test
    let tmp_arrow_dir = unique_temp_dir("arrow_v2");
    let arrow_file = tmp_arrow_dir.join("leontief_atlas_priors.arrow");
    let py_bin = [
        "../.venv/Scripts/python.exe",
        "../.venv/bin/python",
        "../.venv/bin/python3",
        ".venv/Scripts/python.exe",
        ".venv/bin/python",
        "/mnt/disks/shadow-data/Shadow1/.venv/bin/python",
        "python3",
        "python",
    ]
    .into_iter()
    .find(|p| std::path::Path::new(p).exists())
    .unwrap_or("python");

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
], metadata={'snapshot_sha256': 'deadbeef0123456789abcdef', 'checkpoint_seq': '341905794'})

batch = pa.RecordBatch.from_arrays([
    pa.array(['typus-vault', 'suilend-core', 'bad-rho-row']),
    pa.array(['0x1111aaaa', '0x2222bbbb', '0x3333cccc']),
    pa.array(['typus::vault::deposit', 'suilend::lending_market::borrow', 'bad::m::f']),
    pa.array([2.4, 3.1, 1.0]),
    pa.array([0.92, 0.87, 0.4]),
    pa.array([0.19, 0.16, 0.15]),
    pa.array([0.65, 0.71, 1.05]),
    pa.array([120.0, 95.0, 10.0]),
    pa.array([341905794, 341905794, 341905794]),
    pa.array([False, False, True])
], schema=schema)

with open(sys.argv[1], 'wb') as f:
    writer = ipc.new_file(f, schema)
    writer.write_batch(batch)
    writer.close()
"#;
    let out = std::process::Command::new(py_bin)
        .args(["-c", py_script, &arrow_file.to_string_lossy()])
        .output()
        .expect("invoke python pyarrow to build Arrow IPC v2 test fixture");
    assert!(
        out.status.success(),
        "PyArrow fixture build failed: {}",
        String::from_utf8_lossy(&out.stderr)
    );

    let arrow_bytes = std::fs::read(&arrow_file).expect("read arrow file");
    let (sha_opt, cp_opt, arrow_rows) =
        parse_leontief_atlas_priors_arrow_ipc(&arrow_bytes).expect("parse Arrow IPC v2");
    assert_eq!(sha_opt.as_deref(), Some("deadbeef0123456789abcdef"));
    assert_eq!(cp_opt, Some(341_905_794));
    assert_eq!(arrow_rows.len(), 3);
    assert_eq!(arrow_rows[0].module_fn, "typus::vault::deposit");
    assert_eq!(arrow_rows[1].module_fn, "suilend::lending_market::borrow");

    // Loader filters out 3rd row (spectral_radius_hat = 1.05 >= 1.0) & enforces SHA check
    let loaded_arrow = load_leontief_atlas_priors_with_generation(
        &tmp_arrow_dir,
        Some(341_905_794),
        Some("deadbeef0123456789abcdef"),
    );
    assert_eq!(
        loaded_arrow.len(),
        2,
        "Arrow row violating spectral_radius_hat < 1.0 must be dropped fail-closed"
    );
    let wrong_sha_arrow = load_leontief_atlas_priors_with_generation(
        &tmp_arrow_dir,
        Some(341_905_794),
        Some("tampered_sha_9999"),
    );
    assert!(
        wrong_sha_arrow.is_empty(),
        "Arrow loader must reject mismatched SHA-256 fail-closed"
    );
    let _ = std::fs::remove_dir_all(&tmp_arrow_dir);
}

#[test]
fn test_pkg69_04_prequential_hedge_discounted_ucb_and_e1_visit_decay() {
    use shadow_scheduler::{
        DiscountedUcbArmState, E1PriorWeight, PrequentialHedgeCalibrator, DEFAULT_DISCOUNT_GAMMA,
    };

    // Prequential Hedge: K=4 experts, floor w_min=0.05 <= 1/4
    let mut hedge = PrequentialHedgeCalibrator::new(4, 0.95, 2.0, 0.04, 0.05);
    let w_min_floor = hedge.w_min;
    assert_eq!(hedge.weights.len(), 4);
    for _ in 0..8 {
        // Expert 0 predicts outcome 1.0 accurately; experts 1..3 predict 0.0
        let w = hedge.update(&[0.98, 0.05, 0.02, 0.01], 1.0);
        let sum: f64 = w.iter().sum();
        assert!(
            (sum - 1.0).abs() < 1e-9,
            "Hedge weights must always sum to 1.0, got {sum}"
        );
        for &wi in w {
            assert!(
                wi + 1e-12 >= w_min_floor,
                "Hedge weight {wi} violated excess-mass floor {w_min_floor}"
            );
        }
    }
    assert!(
        hedge.weights[0] > hedge.weights[1] && hedge.weights[0] > 0.50,
        "accurate expert must dominate post-update weights: {:?}",
        hedge.weights
    );

    // Discounted UCB1 arm state with gamma = 0.95
    let mut arm = DiscountedUcbArmState::new("Movy_Fuzzer");
    assert!(arm.score(10.0, 1.4).is_infinite());
    arm.record_step(true, 1.0, DEFAULT_DISCOUNT_GAMMA);
    assert_eq!(arm.raw_pulls, 1);
    assert!((arm.discounted_pulls - 1.0).abs() < 1e-12);
    arm.record_step(false, 0.0, DEFAULT_DISCOUNT_GAMMA);
    assert_eq!(arm.raw_pulls, 1);
    assert!((arm.discounted_pulls - 0.95).abs() < 1e-12);
    assert!((arm.discounted_reward - 0.95).abs() < 1e-12);
    let score = arm.score(10.0, 1.4);
    assert!(score.is_finite() && score > 1.0);

    // E1PriorWeight visit decay: 0.20 / (1 + visits)
    assert!((E1PriorWeight::clamped(0.99, 0).0 - 0.20).abs() < 1e-12);
    assert!((E1PriorWeight::clamped(0.20, 1).0 - 0.10).abs() < 1e-12);
    assert!((E1PriorWeight::clamped(0.20, 3).0 - 0.05).abs() < 1e-12);
    assert_eq!(E1PriorWeight::clamped(f64::NAN, 0).0, 0.0);
    assert_eq!(E1PriorWeight::clamped(-0.1, 0).0, 0.0);
}

#[test]
fn test_pkg69_05_sink_distance_damping_and_call_graph_reachability() {
    use shadow_search_planner::{
        AtlasLeontiefMissionPrior, CallGraphReachability, MoveFunctionVisibility,
    };

    let near_sink = AtlasLeontiefMissionPrior {
        mission_id: "M-NEAR".to_string(),
        doc_package_key: "typus-vault".to_string(),
        move_package_digest: "0x1111".to_string(),
        stage_effort_x: 1.5,
        adjoint_y: 0.9,
        bounded_e1_prior: 0.18,
        sink_distance_hops: 0,
    };
    let far_red_herring = AtlasLeontiefMissionPrior {
        mission_id: "M-FAR".to_string(),
        sink_distance_hops: 6,
        ..near_sink.clone()
    };

    let p_near = near_sink.effective_prior(0.5, 0);
    let p_far = far_red_herring.effective_prior(0.5, 0);
    assert!((p_near - 0.18).abs() < 1e-12);
    assert!(
        p_far < p_near * 0.06,
        "sink_distance_hops=6 must exponentially suppress RedHerring: near={p_near} vs far={p_far}"
    );

    // Public / Entry reachability
    let r_pub = CallGraphReachability::resolve(
        "typus::vault::deposit",
        MoveFunctionVisibility::Public,
        &[],
    );
    assert!(r_pub.is_externally_callable);
    assert_eq!(r_pub.hop_distance, 0);

    let r_entry = CallGraphReachability::resolve(
        "suilend::lending_market::borrow",
        MoveFunctionVisibility::Entry,
        &[],
    );
    assert!(r_entry.is_externally_callable);
    assert_eq!(r_entry.hop_distance, 0);

    // Reachable internal helper via call path from outer entry
    let r_helper = CallGraphReachability::resolve(
        "integer_mate::math_u256::checked_shlw",
        MoveFunctionVisibility::PublicPackage,
        &[
            "cetus_clmm::pool::swap".to_string(),
            "integer_mate::math_u256::checked_shlw".to_string(),
        ],
    );
    assert!(r_helper.is_externally_callable);
    assert_eq!(r_helper.outer_entrypoint, "cetus_clmm::pool::swap");
    assert_eq!(r_helper.hop_distance, 1);

    // Unreachable private helper with empty call path
    let r_priv = CallGraphReachability::resolve(
        "internal::util::dead_private_fn",
        MoveFunctionVisibility::Private,
        &[],
    );
    assert!(!r_priv.is_externally_callable);
}

#[test]
fn test_pkg69_06_hdc_4096_deduplicator_and_map_elites_4d_pareto_10d() {
    assert_eq!(HdcSignature4096::TOTAL_BITS, 4096);
    assert_eq!(HdcSignature4096::WORDS, 64);

    let sig_a = HdcSignature4096::from_bytes(b"ptb:scallop::flash_loan->cetus::swap->navi::liquidate");
    let sig_a_copy =
        HdcSignature4096::from_bytes(b"ptb:scallop::flash_loan->cetus::swap->navi::liquidate");
    let sig_b = HdcSignature4096::from_bytes(b"ptb:typus::vault::deposit->aftermath::pool::swap");

    assert_eq!(sig_a.hamming_distance(&sig_a_copy), 0);
    assert!((sig_a.similarity(&sig_a_copy) - 1.0).abs() < 1e-12);
    assert!(sig_a.hamming_distance(&sig_b) > 512);
    assert!(sig_a.similarity(&sig_b) < 0.85);

    // 1-bit perturbed near-duplicate detected by HdcDeduplicator
    let mut near_dup = sig_a;
    near_dup.0[0] ^= 1u64;
    let mut dedup = HdcDeduplicator::new(64);
    assert!(!dedup.is_duplicate_or_insert(sig_a, 8));
    assert!(dedup.is_duplicate_or_insert(near_dup, 8));
    assert!(!dedup.is_duplicate_or_insert(sig_b, 8));

    // 4D MAP-Elites 16x16x16x16 grid & 10D Pareto dominance
    let mut grid = MapElitesGrid4D::new();
    let trace_cell = ParetoTrace {
        trace_id: "TRACE-PKG69-01".to_string(),
        ptb_commands: vec![
            "scallop::flash_loan".to_string(),
            "cetus::pool::swap".to_string(),
        ],
        fitness: MapElitesFitness {
            edge_coverage: 420,
            novel_states: 31,
            invariant_drift: 0.77,
            reproducibility_rate: 1.0,
            gas_cost_inverted: 0.91,
        },
        scalar_score: 0.89,
    };
    grid.insert((15usize, 12usize, 8usize, 14usize), trace_cell);
    assert_eq!(grid.len(), 1);
    assert!(grid.contains_key(&(15usize, 12usize, 8usize, 14usize)));

    let p10_crate = shadow_scheduler::ParetoFitness10D {
        dimensions: [0.9, 0.8, 0.85, 1.0, 0.9, 0.92, 0.88, 0.75, 0.8, 0.95],
    };
    assert_eq!(p10_crate.dimensions.len(), 10);

    let dom_hi = MapElitesFitness10D {
        d1_edge_coverage: 0.92,
        d2_novel_states: 0.85,
        d3_invariant_drift: 0.80,
        d4_reproducibility_rate: 1.0,
        d5_gas_efficiency_inverted: 0.90,
        d6_causal_graph_reach: 0.95,
        d7_cross_protocol_hops: 0.90,
        d8_oracle_lag_deviation: 0.75,
        d9_rounding_remainder_bias: 0.70,
        d10_anti_fp_independence_score: 0.95,
    };
    let dom_lo = MapElitesFitness10D {
        d1_edge_coverage: 0.60,
        d6_causal_graph_reach: 0.40,
        ..dom_hi.clone()
    };
    assert!(dom_hi.dominates_10d(&dom_lo));
    assert!(!dom_lo.dominates_10d(&dom_hi));
}

#[test]
fn test_pkg69_07_grounded_smt2_synthesis_and_adaptive_mutation() {
    let pkg_dir = unique_temp_dir("smt2_grounded");
    let sources_dir = pkg_dir.join("sources");
    std::fs::create_dir_all(&sources_dir).unwrap();
    std::fs::write(
        pkg_dir.join("Move.toml"),
        "[package]\nname = \"cetus_math_pkg\"\nedition = \"2024.beta\"\n",
    )
    .unwrap();
    std::fs::write(
        sources_dir.join("math_u256.move"),
        r#"
module cetus_math_pkg::math_u256 {
    public fun checked_shlw(n: u256): (u256, bool) {
        let mask = 1 << 192;
        if (n > mask) {
            (0, true)
        } else {
            ((n << 64), false)
        }
    }
}
"#,
    )
    .unwrap();

    let base_plan = synthesize_grounded_smt2_from_source(
        &pkg_dir,
        "math_u256",
        "checked_shlw",
        &["W2_ARITHMETIC_SHIFT".to_string()],
        &[],
    );
    assert!(
        base_plan.is_grounded(),
        "grounded SMT2 must succeed on real Move shift source"
    );
    let base_smt = base_plan.smt2_str().expect("base SMT2 string");
    assert!(base_smt.contains("(set-logic QF_BV)"));
    assert!(base_smt.contains("(_ BitVec 256)"));
    assert!(base_smt.contains("BYTECODE_GROUNDED_SMT2"));
    assert!(base_smt.contains("source_sha256:"));
    assert!(!base_smt.contains("MODEL_TEMPLATE_UNGROUNDED"));

    let mut_state = AdaptiveInvariantMutationState {
        target_name: "cetus_math_pkg".to_string(),
        zero_crash_cycles: 3,
        oracle_mutation_generation: 2,
        active_family: AdaptiveInvariantFamily::ArithmeticRounding,
        mutated_predicates: vec!["(bvugt n (_ bv0 256))".to_string()],
    };
    let mutated_plan = synthesize_grounded_smt2_from_source_with_mutation(
        &pkg_dir,
        "math_u256",
        "checked_shlw",
        &["W2_ARITHMETIC_SHIFT".to_string()],
        &[],
        Some(&mut_state),
    );
    assert!(mutated_plan.is_grounded());
    let mut_smt = mutated_plan.smt2_str().expect("mutated SMT2 string");
    assert!(mut_smt.contains("(_ BitVec 256)"));
    assert!(!mut_smt.contains("MODEL_TEMPLATE_UNGROUNDED"));

    // Missing source/function must fail closed (NotApplicable)
    let missing_plan = synthesize_grounded_smt2_from_source(
        &pkg_dir,
        "nonexistent_mod",
        "missing_fn",
        &[],
        &[],
    );
    assert!(!missing_plan.is_grounded());

    let _ = std::fs::remove_dir_all(&pkg_dir);
}

#[test]
fn test_pkg69_08_quantitative_rust_kernel_advantage_recall_at_5() {
    use shadow_search_planner::AtlasLeontiefMissionPrior;

    let ipc_dir = unique_temp_dir("quant_advantage");

    // 25 noisy/unconnected low-risk helper targets at indices 0..25 (so FIFO picks ONLY noise in Top-5!)
    let mut missions: Vec<ConcreteExecutionSeed4D> = Vec::with_capacity(30);
    let mut atlas_priors: Vec<LeontiefAtlasPrior> = Vec::new();
    for i in 0..25usize {
        let proto = format!("noise_proto_{:02}", i);
        let module = format!("util_mod_{:02}", i);
        let func = format!("helper_op_{:02}", i);
        let digest = format!("0x{:08x}", 0x1000 + i);
        missions.push(make_seed(&proto, &module, &func, &digest, i + 1));

        // High sink distance (>= 5 hops) suppresses their Atlas effective_prior exponentially
        let noisy_atlas = AtlasLeontiefMissionPrior {
            mission_id: format!("NOISE-{:02}", i),
            doc_package_key: proto.clone(),
            move_package_digest: digest.clone(),
            stage_effort_x: 0.2,
            adjoint_y: 0.1,
            bounded_e1_prior: 0.12,
            sink_distance_hops: 5 + (i as u32 % 3),
        };
        let eff = noisy_atlas.effective_prior(0.6, 0);
        assert!(eff < 0.01, "noisy seed must be damped < 0.01, got {eff}");
        atlas_priors.push(LeontiefAtlasPrior {
            doc_package_key: proto,
            move_package_digest: digest,
            module_fn: format!("{module}::{func}"),
            stage_effort_x: 0.2,
            adjoint_y: 0.1,
            bounded_e1_prior: eff,
            spectral_radius_hat: 0.45,
            kappa_cond: 5.0,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        });
    }

    // 5 true cross-protocol risk targets placed at the VERY BACK (indices 25..30)
    let true_targets = [
        ("typus", "vault", "deposit", "0xaaaa0001", 0.19),
        ("suilend", "lending_market", "borrow", "0xaaaa0002", 0.185),
        ("aftermath", "pool", "swap", "0xaaaa0003", 0.18),
        ("kriya", "spot_dex", "swap_exact_in", "0xaaaa0004", 0.175),
        ("navi_prime", "lending", "liquidate", "0xaaaa0005", 0.19),
    ];
    let mut true_target_indices: HashSet<usize> = HashSet::new();
    for (offset, &(proto, module, func, digest, prior_val)) in true_targets.iter().enumerate() {
        let idx = 25 + offset;
        true_target_indices.insert(idx);
        missions.push(make_seed(proto, module, func, digest, 100 + offset));

        let real_atlas = AtlasLeontiefMissionPrior {
            mission_id: format!("REAL-{:02}", offset),
            doc_package_key: proto.to_string(),
            move_package_digest: digest.to_string(),
            stage_effort_x: 2.5,
            adjoint_y: 1.4,
            bounded_e1_prior: prior_val,
            sink_distance_hops: 0,
        };
        let eff = real_atlas.effective_prior(0.6, 0);
        atlas_priors.push(LeontiefAtlasPrior {
            doc_package_key: proto.to_string(),
            move_package_digest: digest.to_string(),
            module_fn: format!("{module}::{func}"),
            stage_effort_x: 2.5,
            adjoint_y: 1.4,
            bounded_e1_prior: eff,
            spectral_radius_hat: 0.62,
            kappa_cond: 18.0,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            ..Default::default()
        });
    }
    assert_eq!(missions.len(), 30);

    // Publish real GraphActionLoop analytics + Knowdit static flags for the 5 true targets
    let analytics_json = serde_json::json!({
        "top_katz_nodes": [
            {"rank": 1, "module_key": "typus::vault", "protocol": "typus", "katz_score": 3.2},
            {"rank": 2, "module_key": "suilend::lending_market", "protocol": "suilend", "katz_score": 2.9},
            {"rank": 3, "module_key": "aftermath::pool", "protocol": "aftermath", "katz_score": 2.7},
            {"rank": 4, "module_key": "kriya::spot_dex", "protocol": "kriya", "katz_score": 2.5},
            {"rank": 5, "module_key": "navi_prime::lending", "protocol": "navi", "katz_score": 2.8}
        ],
        "shortest_attack_paths": [
            {
                "source": "scallop::flash_loan",
                "target": "navi_prime::lending",
                "hop_count": 2,
                "path": ["scallop::flash_loan", "aftermath::pool", "navi_prime::lending"],
                "path_risk_score": 0.94
            }
        ],
        "knn_transfer_targets": [
            {"target_module": "typus::vault", "protocol": "typus", "knn_transfer_score": 0.95, "is_graph_neighbor": true},
            {"target_module": "suilend::lending_market", "protocol": "suilend", "knn_transfer_score": 0.91, "is_graph_neighbor": true},
            {"target_module": "aftermath::pool", "protocol": "aftermath", "knn_transfer_score": 0.89, "is_graph_neighbor": true},
            {"target_module": "kriya::spot_dex", "protocol": "kriya", "knn_transfer_score": 0.86, "is_graph_neighbor": false}
        ]
    });
    let knowdit_json = serde_json::json!({
        "flagged_modules": {
            "typus::vault": 3,
            "suilend::lending_market": 2,
            "aftermath::pool": 2,
            "kriya::spot_dex": 2,
            "navi::lending": 3
        }
    });
    std::fs::write(
        ipc_dir.join("graph_analytics_summary.json"),
        serde_json::to_string(&analytics_json).unwrap(),
    )
    .unwrap();
    std::fs::write(
        ipc_dir.join("knowdit_facts.json"),
        serde_json::to_string(&knowdit_json).unwrap(),
    )
    .unwrap();
    let graph_ctx = load_graph_action_context(&ipc_dir, None);

    // Baseline Uniform/FIFO Top-5 selection (indices 0, 1, 2, 3, 4)
    let fifo_hits = (0..5usize)
        .filter(|idx| true_target_indices.contains(idx))
        .count();
    let fifo_recall_at_5 = fifo_hits as f64 / 5.0;
    assert!(
        fifo_recall_at_5 <= 0.20,
        "FIFO baseline Recall@5 expected <= 0.20, got {fifo_recall_at_5}"
    );

    // Coupled SHADOW Rust selection over 5 iterations (with visit tracking after each pick)
    let pool_indices: Vec<usize> = (0..30).collect();
    let persisted_fb = PersistedFeedbackState::default();
    let mut visits: HashMap<usize, u64> = HashMap::new();
    let mut last_idx: Option<usize> = None;
    let mut shadow_top5: Vec<usize> = Vec::with_capacity(5);

    for iter in 1..=5u64 {
        let sel = select_next_adaptive_mission_idx_with_graph_action(
            &missions,
            &[("All30", &pool_indices)],
            iter,
            last_idx,
            false,
            &persisted_fb,
            &visits,
            &[],
            "PKG69-V1",
            None,
            &atlas_priors,
            Some(&graph_ctx),
        );
        shadow_top5.push(sel.mission_idx);
        *visits.entry(sel.mission_idx).or_insert(0) += 1;
        last_idx = Some(sel.mission_idx);
    }

    let unique_true_hits = shadow_top5
        .iter()
        .copied()
        .filter(|idx| true_target_indices.contains(idx))
        .collect::<HashSet<_>>()
        .len();
    let shadow_recall_at_5 = unique_true_hits as f64 / 5.0;
    assert!(
        (shadow_recall_at_5 - 1.0).abs() < 1e-12,
        "Coupled SHADOW Rust selection must achieve Recall@5 == 1.00, got {shadow_recall_at_5} (selected={shadow_top5:?})"
    );

    let _ = std::fs::remove_dir_all(&ipc_dir);
}
