//! PKG-58 Live Closed-Loop Recombiner & Falsification Persistence Integration Tests (`Slot 12A`).
//!
//! Offline-safe, zero DB mutations, deterministic end-to-end verification of:
//! - Fail-closed IPC loading of `strategy_pivots.jsonl`, `sheaf_tension_hotspots.json`, and
//!   `falsified_recombinations.json` directly through `main.rs` production helpers.
//! - Live recombination trigger on stagnant pivot OR non-empty sheaf hotspots, mutating
//!   grounded `QF_BV` 256-bit SMT2 and atomically emitting both slug-scoped and active
//!   Move-2024 oracle files under `<ipc_dir>/oracles/`.
//! - `UNPROVEN != FALSIFIED` persistence discipline: only `CandidateGateDisposition::Falsified`
//!   writes to `falsified_recombinations.json`, causing subsequent cycles to skip falsified slugs.
//! - `0.0` UCB reward discipline for Timeout, Error, Unproven, and Falsified outcomes.
//! - `F-27` / `F-28` protection: `bound_local_crates_count() == 28`.

#[path = "../src/main.rs"]
mod controller;

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use controller::{
    apply_live_recombination_step, load_falsified_recombination_slugs,
    load_matching_strategy_pivot_signal, load_sheaf_tension_hotspots_for_target,
    record_falsified_recombination_if_applicable, record_falsified_recombination_slug,
    strategy_pivot_should_escalate, CandidateGateDisposition,
};
use shadow_rust_controller::bandit_policy::{
    evaluate_bandit_outcome, AdapterHealthRegistry, BanditOutcomeInput,
};
use shadow_rust_controller::bound_local_crates_count;
use shadow_rust_controller::generated_invariants::synthesize_dynamic_property_spec_for_package;
use shadow_rust_controller::invariant_synthesizer::{
    MarkovInvariantSynthesizer, SheafTensionHotspot, StrategyPivotSignal,
};
use shadow_rust_controller::scheduler::ToolArm;
use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;

fn unique_tmp_dir(label: &str) -> PathBuf {
    let ts = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let dir = std::env::temp_dir().join(format!(
        "shadow_pkg58_{}_{}_{}",
        label,
        std::process::id(),
        ts
    ));
    std::fs::create_dir_all(&dir).expect("create temp test dir");
    dir
}

fn write_demo_move_package(pkg_dir: &Path) {
    let sources_dir = pkg_dir.join("sources");
    std::fs::create_dir_all(&sources_dir).expect("create sources dir");
    std::fs::write(
        sources_dir.join("pool.move"),
        "module scallop_demo::pool {\n\
             public fun swap_fee(amount_in: u64): u64 {\n\
                 (amount_in * 30) / 10000\n\
             }\n\
         }\n",
    )
    .expect("write pool.move");
}

#[test]
fn test_pkg58_bound_local_crates_count_is_28() {
    assert_eq!(
        bound_local_crates_count(),
        28,
        "F-27/F-28 protection law requires all 28 local crates bound"
    );
}

#[test]
fn test_pkg58_fail_closed_loading_pivots_hotspots_and_falsified_slugs() {
    let ipc_dir = unique_tmp_dir("fail_closed_loaders");

    // 1. Missing files -> fail closed with empty / None
    assert!(load_matching_strategy_pivot_signal(&ipc_dir, "cetus_clmm", "cetus").is_none());
    assert!(
        load_sheaf_tension_hotspots_for_target(&ipc_dir, "cetus_clmm", "cetus", "pool").is_empty()
    );
    assert!(load_falsified_recombination_slugs(&ipc_dir).is_empty());

    // 2. strategy_pivots.jsonl with invalid line + older non-stagnant + newer stagnant line
    std::fs::write(
        ipc_dir.join("strategy_pivots.jsonl"),
        "{corrupt_json_line\n\
         {\"target\":\"cetus_clmm\",\"executions\":500,\"abort_rate\":0.15,\"coverage_hits\":40,\"ig_per_sec\":0.05,\"zero_crash_cycles\":0,\"stagnant\":false}\n\
         {\"target\":\"cetus_clmm\",\"executions\":2400,\"abort_rate\":0.97,\"coverage_hits\":3,\"ig_per_sec\":0.00002,\"zero_crash_cycles\":3,\"stagnant\":true,\"active_strategy_label\":\"fn-filter-flash\"}\n\
         {\"target\":\"navi_lending\",\"executions\":100,\"abort_rate\":0.10,\"coverage_hits\":25,\"ig_per_sec\":0.08,\"zero_crash_cycles\":0,\"stagnant\":false}\n",
    )
    .expect("write strategy_pivots.jsonl");

    let cetus_pivot = load_matching_strategy_pivot_signal(&ipc_dir, "cetus_clmm", "cetus")
        .expect("latest cetus pivot should load");
    assert_eq!(cetus_pivot.zero_crash_cycles, 3);
    assert!(cetus_pivot.stagnant);
    assert!(strategy_pivot_should_escalate(&cetus_pivot));

    let navi_pivot = load_matching_strategy_pivot_signal(&ipc_dir, "navi_lending", "navi")
        .expect("navi pivot should load");
    assert!(!strategy_pivot_should_escalate(&navi_pivot));

    // Escalation predicate boundary checks
    let high_abort = StrategyPivotSignal {
        target: "suilend".to_string(),
        executions: 200,
        abort_rate: 0.95,
        coverage_hits: 10,
        ig_per_sec: 0.02,
        zero_crash_cycles: 0,
        stagnant: false,
        active_strategy_label: String::new(),
    };
    assert!(strategy_pivot_should_escalate(&high_abort));

    // 3. sheaf_tension_hotspots.json: wrapper object format + target filtering + unscoped global fallback
    let hotspots_wrapped = serde_json::json!({
        "hotspots": [
            {
                "source_module": "cetus::pool",
                "target_module": "cetus::flash_vault",
                "interface_kind": "FlashLoan-Receipt",
                "tension_score": 0.91,
                "adjoint_sensitivity": 0.62,
                "recommended_defect_classes": ["FLASH_01_HOT_POTATO_EVASION"]
            },
            {
                "source_module": "navi::oracle",
                "target_module": "navi::lending",
                "interface_kind": "Oracle-Timestamp",
                "tension_score": 0.84,
                "adjoint_sensitivity": 0.44,
                "recommended_defect_classes": ["ORACLE_01_CONFIDENCE_LAG"]
            }
        ]
    });
    std::fs::write(
        ipc_dir.join("sheaf_tension_hotspots.json"),
        serde_json::to_string_pretty(&hotspots_wrapped).unwrap(),
    )
    .expect("write wrapped hotspots");

    let cetus_hs = load_sheaf_tension_hotspots_for_target(&ipc_dir, "cetus_clmm", "cetus", "pool");
    assert_eq!(cetus_hs.len(), 1);
    assert_eq!(cetus_hs[0].interface_kind, "FlashLoan-Receipt");

    // Unrelated target with only protocol-scoped hotspots gets empty (does not steal cetus/navi hotspots)
    let suilend_hs =
        load_sheaf_tension_hotspots_for_target(&ipc_dir, "suilend", "suilend", "obligation");
    assert!(suilend_hs.is_empty());

    // Raw Vec<SheafTensionHotspot> format with unscoped global hotspot applies globally
    let global_vec = vec![SheafTensionHotspot {
        source_module: "vault".to_string(),
        target_module: "router".to_string(),
        interface_kind: "Decimals".to_string(),
        tension_score: 0.77,
        adjoint_sensitivity: 0.35,
        recommended_defect_classes: vec!["MATH_01_DECIMAL_DRIFT".to_string()],
    }];
    std::fs::write(
        ipc_dir.join("sheaf_tension_hotspots.json"),
        serde_json::to_string_pretty(&global_vec).unwrap(),
    )
    .expect("write raw array hotspots");
    let global_loaded =
        load_sheaf_tension_hotspots_for_target(&ipc_dir, "suilend", "suilend", "obligation");
    assert_eq!(global_loaded.len(), 1);
    assert_eq!(global_loaded[0].source_module, "vault");

    // 4. falsified_recombinations.json supports both raw array and object with "falsified_slugs"
    std::fs::write(
        ipc_dir.join("falsified_recombinations.json"),
        r#"["slug_alpha", "  ", "slug_beta"]"#,
    )
    .expect("write raw falsified array");
    let loaded_arr = load_falsified_recombination_slugs(&ipc_dir);
    assert_eq!(loaded_arr.len(), 2);
    assert!(loaded_arr.contains("slug_alpha"));
    assert!(loaded_arr.contains("slug_beta"));

    // Atomic append via record_falsified_recombination_slug upgrades to structured JSON object & preserves existing slugs
    let persisted_path =
        record_falsified_recombination_slug(&ipc_dir, "slug_gamma").expect("record falsified slug");
    assert!(persisted_path.is_file());
    let persisted_raw = std::fs::read_to_string(&persisted_path).unwrap();
    assert!(persisted_raw.contains("\"falsified_slugs\""));
    let loaded_obj = load_falsified_recombination_slugs(&ipc_dir);
    assert_eq!(loaded_obj.len(), 3);
    assert!(loaded_obj.contains("slug_alpha"));
    assert!(loaded_obj.contains("slug_beta"));
    assert!(loaded_obj.contains("slug_gamma"));

    // Reject empty slug fail-closed
    assert!(record_falsified_recombination_slug(&ipc_dir, "   ").is_err());

    let _ = std::fs::remove_dir_all(&ipc_dir);
}

#[test]
fn test_pkg58_live_recombiner_emits_oracles_mutates_smt2_and_skips_falsified_slugs() {
    let root = unique_tmp_dir("live_recombiner_loop");
    let pkg_dir = root.join("pkg");
    let ipc_dir = root.join("ipc");
    std::fs::create_dir_all(&ipc_dir).expect("create ipc dir");
    write_demo_move_package(&pkg_dir);

    // Stage stagnant pivot signal + two ranked sheaf tension hotspots
    std::fs::write(
        ipc_dir.join("strategy_pivots.jsonl"),
        "{\"target\":\"scallop_demo\",\"executions\":1800,\"abort_rate\":0.98,\"coverage_hits\":2,\"ig_per_sec\":0.00001,\"zero_crash_cycles\":2,\"stagnant\":true,\"active_strategy_label\":\"fn-filter-swap\"}\n",
    )
    .expect("write pivot");

    let hotspots = vec![
        SheafTensionHotspot {
            source_module: "pool".to_string(),
            target_module: "flash_vault".to_string(),
            interface_kind: "FlashLoan-Receipt".to_string(),
            tension_score: 0.93,
            adjoint_sensitivity: 0.68,
            recommended_defect_classes: vec!["FLASH_01_HOT_POTATO_EVASION".to_string()],
        },
        SheafTensionHotspot {
            source_module: "pool".to_string(),
            target_module: "pyth_adapter".to_string(),
            interface_kind: "Oracle-Timestamp".to_string(),
            tension_score: 0.80,
            adjoint_sensitivity: 0.35,
            recommended_defect_classes: vec!["ORACLE_01_CONFIDENCE_LAG".to_string()],
        },
    ];
    std::fs::write(
        ipc_dir.join("sheaf_tension_hotspots.json"),
        serde_json::to_string_pretty(&hotspots).unwrap(),
    )
    .expect("write hotspots");

    let seed = ConcreteExecutionSeed4D::new_canonical(
        "scallop_demo",
        "pool",
        "swap_fee",
        "0x2222",
        341_905_794,
        1,
        0,
    );
    let mut synth = MarkovInvariantSynthesizer::with_knowledge_root(Path::new("."));

    // Cycle 1: synthesize baseline spec & artifacts, then run live recombiner step
    let (mut spec1, mut artifacts1, mut smt_plan1) =
        synthesize_dynamic_property_spec_for_package(&seed, None, Some(&pkg_dir), &[], &[]);
    let baseline_smt = artifacts1.smtlib2_qf_bv256_theorem.clone();

    let (recomb1, emitted1) = apply_live_recombination_step(
        &ipc_dir,
        &pkg_dir,
        "scallop_demo",
        &seed,
        &mut synth,
        &[],
        &[],
        &mut spec1,
        &mut artifacts1,
        &mut smt_plan1,
        false,
    )
    .expect("stagnant target + hotspots must trigger live recombination");

    assert_eq!(recomb1.selected_interface, "FlashLoan-Receipt");
    assert_eq!(recomb1.tier, "T3_CROSS_PROTOCOL_FLASH_PTB");
    assert_eq!(recomb1.skipped_falsified_count, 0);
    assert!(spec1
        .preconditions
        .iter()
        .any(|p| p == &format!("recombination_slug:{}", recomb1.recombination_slug)));
    assert!(spec1
        .preconditions
        .iter()
        .any(|p| p == &format!("recombination_tier:{}", recomb1.tier)));
    assert!(spec1
        .preconditions
        .iter()
        .any(|p| p == &format!("sheaf_interface:{}", recomb1.selected_interface)));

    assert!(smt_plan1.is_grounded());
    assert!(artifacts1
        .smtlib2_qf_bv256_theorem
        .contains(";; [BYTECODE_GROUNDED_SMT2]"));
    assert!(artifacts1
        .smtlib2_qf_bv256_theorem
        .contains("receipt_pool_id"));
    assert!(
        !shadow_rust_controller::generated_invariants::is_ungrounded_free_var_smt(
            &artifacts1.smtlib2_qf_bv256_theorem
        ),
        "Recombined FlashLoan-Receipt SMT2 must pass groundedness filter for solver staging"
    );
    assert_ne!(
        artifacts1.smtlib2_qf_bv256_theorem, baseline_smt,
        "Recombined grounded SMT2 must override baseline theorem"
    );

    let (slug_oracle_1, active_oracle_1) = emitted1.expect("atomic oracle paths emitted");
    assert!(slug_oracle_1.is_file());
    assert!(active_oracle_1.is_file());
    assert!(slug_oracle_1
        .file_name()
        .unwrap()
        .to_string_lossy()
        .contains(&recomb1.recombination_slug));
    assert_eq!(
        active_oracle_1.file_name().unwrap().to_string_lossy(),
        "shadow_oracle_scallop_demo.move"
    );
    let active_oracle_src_1 = std::fs::read_to_string(&active_oracle_1).unwrap();
    assert!(active_oracle_src_1.contains("receipt_pool_id != expected_pool_id"));
    assert_eq!(
        std::fs::read_to_string(&slug_oracle_1).unwrap(),
        active_oracle_src_1
    );

    // UNPROVEN must NEVER persist to falsified_recombinations.json
    let cand_refs = vec![format!("recombination_slug:{}", recomb1.recombination_slug)];
    assert!(
        record_falsified_recombination_if_applicable(
            &ipc_dir,
            CandidateGateDisposition::Unproven,
            &cand_refs,
            &spec1.preconditions,
        )
        .is_none(),
        "UNPROVEN must never be written into falsified_recombinations.json"
    );
    assert!(!ipc_dir.join("falsified_recombinations.json").exists());

    // FALSIFIED MUST persist slug1 atomically into falsified_recombinations.json
    let falsified_file = record_falsified_recombination_if_applicable(
        &ipc_dir,
        CandidateGateDisposition::Falsified,
        &cand_refs,
        &spec1.preconditions,
    )
    .expect("FALSIFIED disposition must persist recombination slug");
    assert!(falsified_file.is_file());
    assert!(load_falsified_recombination_slugs(&ipc_dir).contains(&recomb1.recombination_slug));

    // Cycle 2: remove pivot so mutation_gen stays aligned with falsified slug1;
    // hotspots alone must trigger recombination AND skip falsified slug1 -> pick Oracle-Timestamp!
    let _ = std::fs::remove_file(ipc_dir.join("strategy_pivots.jsonl"));
    let (mut spec2, mut artifacts2, mut smt_plan2) =
        synthesize_dynamic_property_spec_for_package(&seed, None, Some(&pkg_dir), &[], &[]);
    let (recomb2, emitted2) = apply_live_recombination_step(
        &ipc_dir,
        &pkg_dir,
        "scallop_demo",
        &seed,
        &mut synth,
        &[],
        &[],
        &mut spec2,
        &mut artifacts2,
        &mut smt_plan2,
        false,
    )
    .expect("non-empty hotspots must trigger cycle-2 recombination");

    assert_ne!(
        recomb2.recombination_slug, recomb1.recombination_slug,
        "Falsified slug must be skipped on next cycle"
    );
    assert_eq!(recomb2.selected_interface, "Oracle-Timestamp");
    assert!(recomb2.skipped_falsified_count >= 1);
    assert!(smt_plan2.is_grounded());
    assert!(artifacts2.smtlib2_qf_bv256_theorem.contains("clock_ms"));
    assert_ne!(
        artifacts2.smtlib2_qf_bv256_theorem,
        artifacts1.smtlib2_qf_bv256_theorem
    );

    let (slug_oracle_2, active_oracle_2) = emitted2.expect("cycle-2 atomic oracle paths emitted");
    assert!(slug_oracle_2.is_file());
    assert!(active_oracle_2.is_file());
    let active_oracle_src_2 = std::fs::read_to_string(&active_oracle_2).unwrap();
    assert!(active_oracle_src_2.contains("clock_ms < publish_ms"));

    // Verify no leftover `.tmp` files in oracles directory
    let leftover_tmps = std::fs::read_dir(ipc_dir.join("oracles"))
        .unwrap()
        .filter_map(Result::ok)
        .filter(|e| e.file_name().to_string_lossy().contains(".tmp."))
        .count();
    assert_eq!(leftover_tmps, 0, "atomic rename must leave zero .tmp files");

    let _ = std::fs::remove_dir_all(&root);
}

#[test]
fn test_pkg58_non_stagnant_without_hotspots_does_not_recombine() {
    let root = unique_tmp_dir("no_recombine");
    let pkg_dir = root.join("pkg");
    let ipc_dir = root.join("ipc");
    std::fs::create_dir_all(&ipc_dir).expect("create ipc dir");
    write_demo_move_package(&pkg_dir);

    std::fs::write(
        ipc_dir.join("strategy_pivots.jsonl"),
        "{\"target\":\"scallop_demo\",\"executions\":300,\"abort_rate\":0.12,\"coverage_hits\":85,\"ig_per_sec\":0.12,\"zero_crash_cycles\":0,\"stagnant\":false}\n",
    )
    .expect("write healthy pivot");

    let seed = ConcreteExecutionSeed4D::new_canonical(
        "scallop_demo",
        "pool",
        "swap_fee",
        "0x2222",
        341_905_794,
        1,
        0,
    );
    let mut synth = MarkovInvariantSynthesizer::with_knowledge_root(Path::new("."));
    let (mut spec, mut artifacts, mut smt_plan) =
        synthesize_dynamic_property_spec_for_package(&seed, None, Some(&pkg_dir), &[], &[]);
    let pre_count = spec.preconditions.len();

    let out = apply_live_recombination_step(
        &ipc_dir,
        &pkg_dir,
        "scallop_demo",
        &seed,
        &mut synth,
        &[],
        &[],
        &mut spec,
        &mut artifacts,
        &mut smt_plan,
        false,
    );
    assert!(out.is_none());
    assert_eq!(spec.preconditions.len(), pre_count);
    assert!(!ipc_dir.join("oracles").exists());

    let _ = std::fs::remove_dir_all(&root);
}

#[test]
fn test_pkg58_ucb_reward_is_zero_for_timeout_error_unproven_and_falsified() {
    let mut high_water: HashMap<String, u64> = HashMap::new();
    let mut health = AdapterHealthRegistry::default();

    let cases = [
        ("TIMEOUT", 124, "UNKNOWN", false, 0usize),
        ("ERROR", 1, "ERROR", false, 0usize),
        ("COMPLETED", 0, "UNPROVEN", false, 0usize),
        ("COMPLETED", 0, "REFUTED", true, 1usize),
    ];

    for (idx, (exec_status, exit_code, verdict, fp_rej, fp_cnt)) in cases.iter().enumerate() {
        let input = BanditOutcomeInput {
            arm: ToolArm::Z3Cvc5Smt,
            execution_status: exec_status,
            exit_code: *exit_code,
            formal_verdict: verdict,
            spec_provenance: "BYTECODE_GROUNDED_SMT2",
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: 0,
            target_key: "scallop_demo::pool::swap_fee",
            retroactive_fp_rejected: *fp_rej,
            fp_count: *fp_cnt,
            step: idx as u64 + 1,
            error_reason: exec_status,
        };
        let decision = evaluate_bandit_outcome(&input, &mut high_water, &mut health);
        assert!(
            decision.reward <= 0.0,
            "Case ({exec_status}, {verdict}, fp={fp_rej}) must NEVER yield positive UCB reward; got {}",
            decision.reward
        );
    }
}
