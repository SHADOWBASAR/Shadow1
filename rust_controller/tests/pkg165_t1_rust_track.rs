//! PKG-165 T1 (Rust Controller) regressions for the assigned scope.
//!
//! Covers the T1 closures:
//! 1. R2 finding #11: Helix storage routing is delegated to
//!    storage_router::helix_routing (moved out of the orchestrator
//!    binary), with fail-closed decision semantics, negative receipt
//!    tests and a real writer -> reader -> effect proof.
//! 2. Architecture plan 12.3 direction 4: Beam Search over Producer ->
//!    Propagator -> Monetizer paths with verified-only scoring, honest
//!    budget accounting and solver-infeasible pruning.
//! 3. Architecture plan 12.3 direction 1: CEGIS loop with add-only
//!    refinement, immutable assertion text, false-positive protection
//!    and honest budget/unknown handling.
//! 4. F-06 wiring (collect_coupled_replay_protocols) semantics,
//!    ring_resonance control staging into movy_control_<target>.json
//!    (writer -> reader -> effect, including the cross-target negative),
//!    and F-27 (28 bound local crates + public monitor module).
//!
//! No framework process, network, production store or Mainnet transaction
//! is used. All fixtures are temporary local directories.

#[allow(dead_code)]
#[rustfmt::skip]
#[path = "../src/main.rs"]
mod controller;

use controller::{
    collect_coupled_replay_protocols, stage_ipc_movy_control_json, IpcMovyControlRow,
    RingControlStageInput,
};
use shadow_rust_controller::dual_graph::AutoComboCandidate;
use shadow_rust_controller::prover_smt::{
    cegis_verdict_from_prover_report, run_cegis_loop, CegisCandidate, CegisCheckVerdict,
    CegisStatus, ProverVerificationReport,
};
use shadow_rust_controller::search_planner::{
    SearchPlanner, BeamSearchStatus, BeamStageCandidate, BeamStageVerifiedSignals, CausalRole,
};
use shadow_rust_controller::storage_router::{
    append_helix_storage_routing_receipt, decide_helix_storage_routing,
    merge_helix_storage_routing, HelixQuerySummary, HelixStorageRoute,
};
use std::collections::HashMap;

fn unique_temp_dir(label: &str) -> std::path::PathBuf {
    let dir = std::env::temp_dir().join(format!(
        "shadow_pkg165_t1_{}_{}_{}",
        label,
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap_or_default()
            .as_nanos()
    ));
    std::fs::create_dir_all(&dir).expect("isolated test directory");
    dir
}

// ============================================================================
// 1. R2 finding #11: Helix storage routing delegated to storage_router
// ============================================================================

fn helix_summary(status: &str, max_similarity: f64, cluster_dedup_score: f64) -> HelixQuerySummary {
    HelixQuerySummary {
        status: status.to_string(),
        helix_hits: 2,
        protocol_match_count: 1,
        total_nodes_scanned: 6,
        max_similarity,
        cluster_dedup_score,
        top_node_ids: vec!["helix-node-1".to_string()],
    }
}

#[test]
fn helix_routing_delegated_decisions_are_fail_closed() {
    // The decision logic is consumed from its canonical library home
    // (storage_router::helix_routing); these imports compile only because
    // the module boundary move happened (#11).
    let novel = decide_helix_storage_routing(&helix_summary("OK", 0.10, 0.20), "job-novel");
    assert_eq!(novel.route, HelixStorageRoute::MapElitesNoveltyArchive);
    assert!((novel.s_novel - 0.80).abs() < 1e-12);
    assert!(novel.permits_map_elites_archive());
    assert_eq!(novel.source_job_id, "job-novel");
    assert_eq!(novel.top_node_ids, vec!["helix-node-1".to_string()]);

    let duplicate = decide_helix_storage_routing(&helix_summary("OK", 0.95, 0.97), "job-dup");
    assert_eq!(duplicate.route, HelixStorageRoute::HelixDedupReview);
    assert!(!duplicate.permits_map_elites_archive());
    assert!((duplicate.s_novel - 0.03).abs() < 1e-12);

    // Negative/fail-closed: non-finite, out-of-range and unavailable
    // measurements receive zero novelty credit and never archive-insert.
    for (label, summary) in [
        ("non-finite", helix_summary("OK", f64::NAN, 0.5)),
        ("out-of-range", helix_summary("OK", 1.5, 0.5)),
        ("unavailable", helix_summary("UNAVAILABLE", 0.1, 0.2)),
    ] {
        let decision = decide_helix_storage_routing(&summary, label);
        assert_eq!(decision.route, HelixStorageRoute::PrimaryEvidenceOnly, "{label}");
        assert_eq!(decision.s_novel, 0.0, "{label}");
        assert!(!decision.permits_map_elites_archive(), "{label}");
    }

    // Merge semantics: a real reading supersedes an unavailable one; among
    // real readings the most novel candidate wins.
    let mut merged: Option<shadow_rust_controller::storage_router::HelixStorageRoutingDecision> =
        None;
    merge_helix_storage_routing(
        &mut merged,
        decide_helix_storage_routing(&helix_summary("UNAVAILABLE", 0.0, 0.0), "job-unavailable"),
    );
    assert_eq!(merged.as_ref().unwrap().route, HelixStorageRoute::PrimaryEvidenceOnly);
    merge_helix_storage_routing(&mut merged, duplicate.clone());
    assert_eq!(merged.as_ref().unwrap().route, HelixStorageRoute::HelixDedupReview);
    merge_helix_storage_routing(&mut merged, novel);
    assert_eq!(merged.as_ref().unwrap().route, HelixStorageRoute::MapElitesNoveltyArchive);
    assert_eq!(merged.as_ref().unwrap().source_job_id, "job-novel");
    // A later unavailable reading never supersedes a real one.
    merge_helix_storage_routing(
        &mut merged,
        decide_helix_storage_routing(&helix_summary("UNAVAILABLE", 0.0, 0.0), "job-late"),
    );
    assert_eq!(merged.as_ref().unwrap().source_job_id, "job-novel");
}

#[test]
fn helix_routing_receipt_writer_reader_effect_and_negative() {
    let dir = unique_temp_dir("helix_receipt");
    // Writer -> decision -> effect: the routing decision gates the archive
    // insertion, and the receipt records exactly that effect.
    let decision = decide_helix_storage_routing(&helix_summary("OK", 0.10, 0.20), "job-wre");
    let archive_inserted = decision.permits_map_elites_archive();
    let record = serde_json::json!({
        "trace_id": "TRACE-WRE-1",
        "source_job_id": decision.source_job_id,
        "route": decision.route.as_str(),
        "s_novel": decision.s_novel,
        "archive_inserted": archive_inserted,
    });
    append_helix_storage_routing_receipt(&dir, &record).expect("first receipt append");
    let duplicate = decide_helix_storage_routing(&helix_summary("OK", 0.95, 0.97), "job-wre-dup");
    let record2 = serde_json::json!({
        "trace_id": "TRACE-WRE-2",
        "source_job_id": duplicate.source_job_id,
        "route": duplicate.route.as_str(),
        "s_novel": duplicate.s_novel,
        "archive_inserted": duplicate.permits_map_elites_archive(),
    });
    append_helix_storage_routing_receipt(&dir, &record2).expect("second receipt append");

    // Reader: both receipt lines are readable back in write order.
    let raw = std::fs::read_to_string(dir.join("helix_storage_routing.jsonl"))
        .expect("receipt file readable");
    let lines: Vec<&str> = raw.lines().collect();
    assert_eq!(lines.len(), 2);
    let first: serde_json::Value = serde_json::from_str(lines[0]).expect("first receipt is JSON");
    assert_eq!(first["route"], "MAP_ELITES_NOVELTY_ARCHIVE");
    assert_eq!(first["archive_inserted"], true);
    assert_eq!(first["source_job_id"], "job-wre");
    assert!((first["s_novel"].as_f64().unwrap() - 0.80).abs() < 1e-12);
    let second: serde_json::Value = serde_json::from_str(lines[1]).expect("second receipt is JSON");
    assert_eq!(second["route"], "HELIX_DEDUP_REVIEW");
    assert_eq!(second["archive_inserted"], false);

    // Negative: a blocked receipt directory (a file where a directory is
    // required) must surface an explicit error, never a silent drop.
    let blocked_root = unique_temp_dir("helix_receipt_block");
    let blocker_file = blocked_root.join("blocker");
    std::fs::write(&blocker_file, b"not a directory").expect("blocker file");
    let error = append_helix_storage_routing_receipt(&blocker_file.join("sub"), &record)
        .expect_err("blocked directory must fail");
    assert!(
        error.contains("create helix routing receipt dir"),
        "unexpected error: {error}"
    );
    let _ = std::fs::remove_dir_all(&dir);
    let _ = std::fs::remove_dir_all(&blocked_root);
}

// ============================================================================
// 2. 12.3 direction 4: Beam Search (verified-only scoring)
// ============================================================================

fn beam_stage(id: &str, role: CausalRole, protocol: &str, field: &str) -> BeamStageCandidate {
    BeamStageCandidate {
        mission_id: id.to_string(),
        role,
        protocol: protocol.to_string(),
        defect_class: "A1".to_string(),
        shared_object_field: field.to_string(),
    }
}

#[test]
fn beam_search_scores_only_verified_signals_and_orders_deterministically() {
    let candidates = vec![
        beam_stage("P1", CausalRole::Producer, "cetus", "pool"),
        beam_stage("P2", CausalRole::Producer, "navi", "pool"),
        beam_stage("G1", CausalRole::Propagator, "navi", "pool"),
        beam_stage("G2", CausalRole::Propagator, "pyth", ""),
        beam_stage("M1", CausalRole::Monetizer, "deepbook", "pool"),
        beam_stage("M2", CausalRole::Monetizer, "pyth", ""),
    ];
    let mut signals = HashMap::new();
    signals.insert(
        "P1".to_string(),
        BeamStageVerifiedSignals {
            verified_finding_count: 25,
            ..Default::default()
        },
    );
    signals.insert(
        "P2".to_string(),
        BeamStageVerifiedSignals {
            verified_finding_count: 0,
            calibrated_prior: Some(0.8),
            solver_path_feasible: None,
        },
    );
    signals.insert(
        "G1".to_string(),
        BeamStageVerifiedSignals {
            verified_finding_count: 50,
            ..Default::default()
        },
    );
    signals.insert(
        "M1".to_string(),
        BeamStageVerifiedSignals {
            verified_finding_count: 10,
            solver_path_feasible: Some(true),
            ..Default::default()
        },
    );

    let outcome = SearchPlanner::beam_search_causal_mission_paths(
        &candidates,
        &signals,
        4,
        1000,
    );
    assert_eq!(outcome.status, BeamSearchStatus::Completed);
    assert_eq!(outcome.expansions, 14);
    assert_eq!(outcome.completed_paths, 4);
    assert_eq!(outcome.pruned_invalid_links, 2, "G2 -> M2 is unlinked");
    assert_eq!(outcome.pruned_solver_infeasible, 0);
    assert_eq!(outcome.pruned_nonfinite_signals, 0);

    let top = &outcome.paths[0];
    assert_eq!(
        (top.producer_mission_id.as_str(), top.propagator_mission_id.as_str(), top.monetizer_mission_id.as_str()),
        ("P2", "G1", "M1")
    );
    assert!((top.verified_score - 2.0).abs() < 1e-12);
    assert!((top.score_breakdown.verified_finding_score - 1.2).abs() < 1e-12);
    assert!((top.score_breakdown.calibrated_prior_score - 0.8).abs() < 1e-12);
    // P2/G1 have no solver pre-check -> no feasibility bonus (never fabricated).
    assert_eq!(top.score_breakdown.solver_feasibility_bonus, 0.0);
    assert!(top.cross_protocol);
    assert_eq!(top.protocols, vec!["navi".to_string(), "deepbook".to_string()]);
    let last = outcome.paths.last().unwrap();
    assert_eq!(last.monetizer_mission_id, "M2");
    assert!((last.verified_score - 1.5).abs() < 1e-12);

    // Unverified-only universe: every score is exactly 0.0 (no fabricated
    // evidence) and the deterministic id tie-break orders the beam.
    let empty_signals: HashMap<String, BeamStageVerifiedSignals> = HashMap::new();
    let zero = SearchPlanner::beam_search_causal_mission_paths(&candidates, &empty_signals, 4, 1000);
    assert_eq!(zero.status, BeamSearchStatus::Completed);
    assert!(zero.paths.iter().all(|p| p.verified_score == 0.0));
    assert!(zero
        .paths
        .iter()
        .all(|p| p.score_breakdown == Default::default()));
    assert_eq!(zero.paths[0].producer_mission_id, "P1");
    assert_eq!(zero.paths[0].propagator_mission_id, "G1");
    assert_eq!(zero.paths[0].monetizer_mission_id, "M1");
}

#[test]
fn beam_search_prunes_solver_infeasible_and_reports_budget_honestly() {
    // Solver-infeasible (Some(false) = UNSAT path pre-check) stages are
    // discarded immediately and accounted.
    let candidates = vec![
        beam_stage("P-BAD", CausalRole::Producer, "cetus", "pool"),
        beam_stage("P-OK", CausalRole::Producer, "navi", "pool"),
        beam_stage("G1", CausalRole::Propagator, "navi", "pool"),
        beam_stage("M1", CausalRole::Monetizer, "deepbook", "pool"),
    ];
    let mut signals = HashMap::new();
    signals.insert(
        "P-BAD".to_string(),
        BeamStageVerifiedSignals {
            solver_path_feasible: Some(false),
            ..Default::default()
        },
    );
    let outcome = SearchPlanner::beam_search_causal_mission_paths(&candidates, &signals, 4, 1000);
    assert_eq!(outcome.pruned_solver_infeasible, 1);
    assert_eq!(outcome.completed_paths, 1);
    assert_eq!(outcome.paths[0].producer_mission_id, "P-OK");

    // Budget exhaustion is reported, never silently truncated to a wrong
    // ranking: with a budget of 2 the single P -> G expansion consumes the
    // budget before M can expand, so no completed path exists.
    let small = vec![
        beam_stage("P", CausalRole::Producer, "navi", "pool"),
        beam_stage("G", CausalRole::Propagator, "navi", "pool"),
        beam_stage("M", CausalRole::Monetizer, "navi", "pool"),
    ];
    let no_signals: HashMap<String, BeamStageVerifiedSignals> = HashMap::new();
    let budgeted =
        SearchPlanner::beam_search_causal_mission_paths(&small, &no_signals, 4, 2);
    assert_eq!(budgeted.status, BeamSearchStatus::BudgetExhausted);
    assert_eq!(budgeted.expansions, 2);
    assert_eq!(budgeted.completed_paths, 0);
    assert!(budgeted.paths.is_empty());
}

#[test]
fn beam_search_enforces_role_chain_and_real_links_only() {
    let no_signals: HashMap<String, BeamStageVerifiedSignals> = HashMap::new();

    // Missing propagator stage: no complete path can exist.
    let no_propagator = vec![
        beam_stage("P1", CausalRole::Producer, "navi", "pool"),
        beam_stage("M1", CausalRole::Monetizer, "deepbook", "pool"),
    ];
    let outcome =
        SearchPlanner::beam_search_causal_mission_paths(&no_propagator, &no_signals, 4, 100);
    assert_eq!(outcome.status, BeamSearchStatus::Completed);
    assert_eq!(outcome.completed_paths, 0);

    // Empty shared-object fields on the SAME protocol never link (unknown
    // field is not a proxy for a shared state field).
    let same_proto_empty_fields = vec![
        beam_stage("P1", CausalRole::Producer, "navi", ""),
        beam_stage("G1", CausalRole::Propagator, "navi", ""),
        beam_stage("M1", CausalRole::Monetizer, "navi", ""),
    ];
    let outcome = SearchPlanner::beam_search_causal_mission_paths(
        &same_proto_empty_fields,
        &no_signals,
        4,
        100,
    );
    assert_eq!(outcome.completed_paths, 0);
    assert!(outcome.pruned_invalid_links >= 1);

    // Cross-protocol topology (Filter 3) links unknown-field stages.
    let cross = vec![
        beam_stage("P1", CausalRole::Producer, "cetus", ""),
        beam_stage("G1", CausalRole::Propagator, "pyth", ""),
        beam_stage("M1", CausalRole::Monetizer, "deepbook", ""),
    ];
    let outcome = SearchPlanner::beam_search_causal_mission_paths(&cross, &no_signals, 4, 100);
    assert_eq!(outcome.completed_paths, 1);
    assert!(outcome.paths[0].cross_protocol);
    assert_eq!(
        outcome.paths[0].protocols,
        vec!["cetus".to_string(), "pyth".to_string(), "deepbook".to_string()]
    );
}

// ============================================================================
// 3. 12.3 direction 1: CEGIS (add-only refinement, immutable assertion)
// ============================================================================

#[test]
fn cegis_refines_from_counterexample_then_verifies() {
    let initial = CegisCandidate::new("PROP-CEGIS-1", "assert x <= 100");
    let assertion_before = initial.assertion_text.clone();
    let mut calls = 0usize;
    let outcome = run_cegis_loop(
        initial,
        |candidate| {
            calls += 1;
            if candidate.refinement_constraints.is_empty() {
                CegisCheckVerdict::Counterexample {
                    model_text: "x = 101".to_string(),
                }
            } else {
                CegisCheckVerdict::Verified
            }
        },
        5,
        None::<fn(&str) -> bool>,
    );
    assert_eq!(outcome.status, CegisStatus::Verified);
    assert_eq!(outcome.iterations, 2);
    assert_eq!(calls, 2);
    // Refinement is add-only and the assertion text never changes.
    assert_eq!(outcome.final_candidate.assertion_text, assertion_before);
    assert_eq!(
        outcome.final_candidate.refinement_constraints,
        vec!["x = 101".to_string()]
    );
    assert_eq!(outcome.final_candidate.generation, 1);
    assert_eq!(outcome.steps.len(), 2);
    assert_eq!(outcome.steps[0].verdict, "COUNTEREXAMPLE");
    assert_eq!(
        outcome.steps[0].refinement_constraint_added.as_deref(),
        Some("x = 101")
    );
    assert_eq!(outcome.steps[1].verdict, "VERIFIED");
    assert_eq!(outcome.steps[1].refinement_constraint_added, None);
}

#[test]
fn cegis_false_positive_never_weakens_or_deletes_the_assertion() {
    let initial = CegisCandidate::new("PROP-CEGIS-FP", "assert total_supply == cap");
    let assertion_before = initial.assertion_text.clone();
    let outcome = run_cegis_loop(
        initial,
        |_| CegisCheckVerdict::Counterexample {
            model_text: "model-patched-control-reproduces".to_string(),
        },
        5,
        Some(|model: &str| model.contains("patched-control")),
    );
    assert_eq!(outcome.status, CegisStatus::FalsePositiveSuspected);
    assert_eq!(outcome.iterations, 1);
    assert_eq!(outcome.final_candidate.assertion_text, assertion_before);
    assert!(outcome.final_candidate.refinement_constraints.is_empty());
    assert_eq!(outcome.steps[0].verdict, "COUNTEREXAMPLE_FP_SUSPECTED");
}

#[test]
fn cegis_repeat_counterexample_refutes_without_progress() {
    let outcome = run_cegis_loop(
        CegisCandidate::new("PROP-CEGIS-REP", "assert r >= dust"),
        |_| CegisCheckVerdict::Counterexample {
            model_text: "same-model".to_string(),
        },
        5,
        None::<fn(&str) -> bool>,
    );
    assert_eq!(outcome.status, CegisStatus::Refuted);
    assert_eq!(outcome.iterations, 2);
    assert_eq!(
        outcome.final_candidate.refinement_constraints,
        vec!["same-model".to_string()]
    );
    assert_eq!(outcome.steps[1].verdict, "COUNTEREXAMPLE_REPEAT_NO_PROGRESS");
}

#[test]
fn cegis_budget_unknown_and_prover_adapter_are_honest() {
    // Distinct counterexamples each refine once; the budget stops the loop
    // honestly after exactly max_iterations checks.
    let mut counter = 0u32;
    let outcome = run_cegis_loop(
        CegisCandidate::new("PROP-CEGIS-BUDGET", "assert a < b"),
        |_| {
            counter += 1;
            CegisCheckVerdict::Counterexample {
                model_text: format!("model-{counter}"),
            }
        },
        3,
        None::<fn(&str) -> bool>,
    );
    assert_eq!(outcome.status, CegisStatus::BudgetExhausted);
    assert_eq!(outcome.iterations, 3);
    assert_eq!(outcome.final_candidate.refinement_constraints.len(), 3);
    assert_eq!(outcome.final_candidate.generation, 3);

    // Unknown is never upgraded to Verified.
    let unknown = run_cegis_loop(
        CegisCandidate::new("PROP-CEGIS-UNK", "assert p"),
        |_| CegisCheckVerdict::Unknown {
            reason: "solver timeout".to_string(),
        },
        4,
        None::<fn(&str) -> bool>,
    );
    assert_eq!(unknown.status, CegisStatus::Unknown);
    assert_eq!(unknown.iterations, 1);
    assert!(unknown.steps[0].verdict.starts_with("UNKNOWN: solver timeout"));

    // Real ProverVerificationReport adapter mapping.
    let base = ProverVerificationReport {
        module_id: "m".to_string(),
        spec_name: "s".to_string(),
        prover_backend: "b".to_string(),
        verification_passed: true,
        counterexample_trace: None,
        z3_resource_units: 0,
        duration_ms: 10,
        timestamp: "t".to_string(),
    };
    assert!(matches!(
        cegis_verdict_from_prover_report(&base),
        CegisCheckVerdict::Verified
    ));
    let failed_with_trace = ProverVerificationReport {
        verification_passed: false,
        counterexample_trace: Some("cex-line-1".to_string()),
        ..base.clone()
    };
    assert!(matches!(
        cegis_verdict_from_prover_report(&failed_with_trace),
        CegisCheckVerdict::Counterexample { .. }
    ));
    let failed_without_trace = ProverVerificationReport {
        verification_passed: false,
        counterexample_trace: None,
        ..base
    };
    assert!(matches!(
        cegis_verdict_from_prover_report(&failed_without_trace),
        CegisCheckVerdict::Unknown { .. }
    ));
}

// ============================================================================
// 4. F-06 wiring, ring_resonance -> movy_control*.json, F-27
// ============================================================================

#[test]
fn f06_collect_coupled_replay_protocols_target_first_dedup_and_combos() {
    let combos = vec![
        AutoComboCandidate {
            producer_id: "cetus_clmm::clmm::swap".to_string(),
            propagator_id: "navi::pool::supply".to_string(),
            monetizer_id: "deepbook::book::flash".to_string(),
            seed_evidence: vec![],
            priority_hint: 0.5,
        },
        AutoComboCandidate {
            producer_id: "scallop::market::borrow".to_string(),
            propagator_id: "suilend::lend::deposit".to_string(),
            monetizer_id: "kriya::perp::open".to_string(),
            seed_evidence: vec![],
            priority_hint: 0.1,
        },
    ];
    let protos = collect_coupled_replay_protocols(
        "cetus_clmm",
        &[
            "navi::pool::supply".to_string(),
            "PYTH".to_string(),
            "   ".to_string(),
            "CETUS_CLMM".to_string(),
        ],
        &combos,
    );
    // Target first, partner ::-prefix stripped, case-insensitive dedup,
    // blank partners skipped, matching auto-combo protocols appended,
    // non-matching combos excluded.
    assert_eq!(
        protos,
        vec![
            "cetus_clmm".to_string(),
            "navi".to_string(),
            "PYTH".to_string(),
            "deepbook".to_string(),
        ]
    );
}

#[test]
fn ring_resonance_control_stages_into_movy_control_json() {
    // Real source-grounded M2 rate fixture: (amount * 30) / 100.
    let pkg = unique_temp_dir("ring_stage_pkg");
    std::fs::create_dir_all(pkg.join("sources")).expect("sources dir");
    std::fs::write(
        pkg.join("Move.toml"),
        "[package]\nname = \"pkg165t1ring\"\nedition = \"2024.beta\"\n",
    )
    .expect("Move.toml");
    std::fs::write(
        pkg.join("sources").join("rate_math.move"),
        "module pkg165t1ring::rate_math {\n    public fun scale_basis_points(amount: u256): u256 {\n        (amount * 30) / 100\n    }\n}\n",
    )
    .expect("rate_math.move");

    let ipc_dir = unique_temp_dir("ring_stage_ipc");
    let control = IpcMovyControlRow {
        target_name: "cetus_clmm".to_string(),
        checkpoint: 341_905_794,
        package_digest: "0xreal-package".to_string(),
        privilege_functions: vec!["pool::swap".to_string()],
        include_modules: vec!["pool".to_string()],
        include_functions: vec!["pool::swap".to_string()],
        pyth_status: "VERIFIED_149B".to_string(),
        pyth_freshness_ms: 149,
        pyth_vaa_verified: true,
        pyth_feed_count: 1,
        mutation_policy_bcs: Some(vec![1, 2, 255]),
        updated_at_ms: 1_000,
    };
    let control_path = ipc_dir.join("movy_control_cetus_clmm.json");
    std::fs::write(
        &control_path,
        serde_json::json!({
            "target_name": "cetus_clmm",
            "target_module": "rate_math",
            "target_function": "scale_basis_points",
            "pyth_feed_ids": ["real-feed-id"],
            "preserved_adapter_field": "retained"
        })
        .to_string(),
    )
    .expect("legacy control document");

    // Writer: stage the control with a REAL source-grounded ring analysis.
    let ring_input = RingControlStageInput::new(
        pkg.clone(),
        "rate_math".to_string(),
        "scale_basis_points".to_string(),
        7,
    );
    let effect = stage_ipc_movy_control_json(&control, &control_path, Some(&ring_input))
        .expect("source-grounded ring staging");
    assert_eq!(effect.status, "applied_source_bound_ring_control");
    assert!(effect.magic_numbers_added >= 1);
    assert_eq!(effect.source_sha256.as_deref().unwrap_or("").len(), 64);

    // Reader: the published movy_control_<target>.json carries the nested
    // integrity-checked ring artifact, the Movy-compatible numeric magic
    // numbers at top level, and preserves the legacy adapter fields.
    let staged: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(&control_path).unwrap()).unwrap();
    let artifact = &staged["ring_divergence_artifact"];
    assert_eq!(artifact["control_channel"], "ipc_movy_control");
    assert_eq!(artifact["target_module"], "rate_math");
    assert_eq!(artifact["target_function"], "scale_basis_points");
    assert_eq!(artifact["generation"], 7);
    assert!(artifact["artifact_sha256"].as_str().is_some());
    assert_eq!(artifact["production_activation"], false);
    assert!(!staged["magic_numbers"].as_array().unwrap().is_empty());
    assert_eq!(staged["preserved_adapter_field"], "retained");
    assert_eq!(staged["target_name"], "cetus_clmm");

    // Negative: a cross-target legacy document refuses magic-number
    // injection (target mismatch fails closed AFTER analysis succeeds).
    let mismatch_path = ipc_dir.join("movy_control_cetus_clmm_mismatch.json");
    std::fs::write(
        &mismatch_path,
        serde_json::json!({
            "target_name": "cetus_clmm",
            "target_module": "other_module",
            "target_function": "other_function",
            "pyth_feed_ids": ["real-feed-id"]
        })
        .to_string(),
    )
    .expect("mismatched control document");
    let mismatch_effect =
        stage_ipc_movy_control_json(&control, &mismatch_path, Some(&ring_input));
    assert!(mismatch_effect.is_err());
    assert!(mismatch_effect
        .unwrap_err()
        .contains("ring stage target mismatch"));

    let _ = std::fs::remove_dir_all(&pkg);
    let _ = std::fs::remove_dir_all(&ipc_dir);
}

#[test]
fn f27_bound_local_crates_and_monitor_module_remain_public() {
    // The path access compiles only while pub mod monitor stays public in
    // lib.rs (F-27); the canonical framework catalog is a real pub item.
    assert_eq!(
        shadow_rust_controller::monitor::CANONICAL_FRAMEWORKS_13.len(),
        13
    );
    assert_eq!(shadow_rust_controller::bound_local_crates_count(), 28);
}

// ============================================================================
// 5. PKG-165 T1 follow-up: UCB1 BI telemetry writer closure (real runs only)
// ============================================================================

fn ucb1_row(
    arm: &str,
    generation: u32,
    pulls: f64,
    timestamp_utc: &str,
) -> shadow_rust_controller::scheduler::Ucb1BiTelemetryRow {
    shadow_rust_controller::scheduler::Ucb1BiTelemetryRow {
        run_id: format!("RUN-PKG165-T1-{timestamp_utc}"),
        source_revision: "v0.0.4-sovereign".to_string(),
        mission_id: "M-PKG165-T1".to_string(),
        d1_protocol: "cetus".to_string(),
        d2_triplet: "DT_1".to_string(),
        arm_name: arm.to_string(),
        discounted_pulls: pulls,
        empirical_mean: 0.5,
        exploration_bonus: 0.1,
        cognee_penalty: 0.0,
        ucb_score: 0.6,
        measured_reward: 0.55,
        coverage_delta_bps: 100,
        witness_status: "CLEAN_EXECUTION".to_string(),
        duration_ms: 250,
        timestamp_utc: timestamp_utc.to_string(),
        generation,
        package_digest: "0xpkg165t1realpackage".to_string(),
        real_execution: true,
        exit_code: Some(0),
    }
}

#[test]
fn ucb1_bi_telemetry_writer_requires_real_execution_binding() {
    let dir = unique_temp_dir("ucb1_writer");
    let jsonl = dir.join("ucb1_bi_telemetry.jsonl");

    // Positive: a really executed, fully bound row is appended and read back.
    let valid = ucb1_row("Movy", 7, 3.5, "2026-12-30T10:00:00Z");
    valid
        .append_bi_telemetry_jsonl_checked(&jsonl)
        .expect("real-execution-bound row must append");
    let raw = std::fs::read_to_string(&jsonl).expect("jsonl readable");
    assert_eq!(raw.lines().count(), 1);
    let read_back: shadow_rust_controller::scheduler::Ucb1BiTelemetryRow =
        serde_json::from_str(raw.trim()).expect("row round-trips");
    assert_eq!(read_back.arm_name, "Movy");
    assert_eq!(read_back.generation, 7);
    assert_eq!(read_back.package_digest, "0xpkg165t1realpackage");
    assert!(read_back.real_execution);
    assert_eq!(read_back.exit_code, Some(0));
    assert!((read_back.measured_reward - 0.55).abs() < 1e-12);

    // Negative matrix: every synthetic / unbound variant is refused BEFORE
    // any write (fail-closed, no partial line) with an explicit error.
    let mut synthetic = valid.clone();
    synthetic.real_execution = false;
    let err = synthetic
        .append_bi_telemetry_jsonl_checked(&jsonl)
        .expect_err("synthetic row must be refused");
    assert!(err.contains("not marked as a real execution"), "{err}");

    let mut no_generation = valid.clone();
    no_generation.generation = 0;
    let err = no_generation
        .append_bi_telemetry_jsonl_checked(&jsonl)
        .expect_err("generation-0 row must be refused");
    assert!(err.contains("no generation binding"), "{err}");

    let mut no_digest = valid.clone();
    no_digest.package_digest = "   ".to_string();
    let err = no_digest
        .append_bi_telemetry_jsonl_checked(&jsonl)
        .expect_err("digest-less row must be refused");
    assert!(err.contains("no package digest binding"), "{err}");

    let mut non_finite = valid.clone();
    non_finite.measured_reward = f64::NAN;
    let err = non_finite
        .append_bi_telemetry_jsonl_checked(&jsonl)
        .expect_err("non-finite reward row must be refused");
    assert!(err.contains("non-finite measured reward"), "{err}");

    // No refused row reached the file: still exactly the one real line.
    let raw = std::fs::read_to_string(&jsonl).expect("jsonl readable");
    assert_eq!(raw.lines().count(), 1);

    // Legacy compatibility: an old line WITHOUT the binding fields still
    // deserializes (serde defaults), but parses as unbound and is rejected
    // by the validator - legacy rows are never silently treated as real.
    let legacy_json = concat!(
        "{\"run_id\":\"r\",\"source_revision\":\"v\",\"mission_id\":\"m\",",
        "\"d1_protocol\":\"p\",\"d2_triplet\":\"t\",\"arm_name\":\"a\",",
        "\"discounted_pulls\":1.0,\"empirical_mean\":0.1,\"exploration_bonus\":0.0,",
        "\"cognee_penalty\":0.0,\"ucb_score\":0.2,\"measured_reward\":0.3,",
        "\"coverage_delta_bps\":1,\"witness_status\":\"w\",\"duration_ms\":1,",
        "\"timestamp_utc\":\"ts\"}"
    );
    let legacy: shadow_rust_controller::scheduler::Ucb1BiTelemetryRow =
        serde_json::from_str(legacy_json).expect("legacy line stays deserializable");
    assert_eq!(legacy.generation, 0);
    assert!(!legacy.real_execution);
    assert!(legacy.package_digest.is_empty());
    assert!(legacy.validate_real_execution_binding().is_err());

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn ucb1_bi_telemetry_writer_reader_effect_matches_exporter_contract() {
    let dir = unique_temp_dir("ucb1_wre");
    let jsonl = dir.join("ucb1_bi_telemetry.jsonl");

    // Writer: only real-execution-bound rows reach the file.
    let rows = vec![
        ucb1_row("Movy", 1, 3.5, "2026-12-30T10:00:00Z"),
        ucb1_row("Movy", 2, 4.0, "2026-12-30T11:00:00Z"),
        ucb1_row("SkryDatalog", 1, 2.0, "2026-12-30T11:30:00Z"),
    ];
    for row in &rows {
        row.append_bi_telemetry_jsonl_checked(&jsonl)
            .expect("real-execution-bound row must append");
    }

    // Reader: mirror the Prometheus exporter contract
    // (scripts/monitoring/shadow_prometheus_exporter.py::get_ucb1_arm_metrics):
    // per arm, the row with the LATEST timestamp_utc wins; pulls from
    // discounted_pulls; reward EMA from empirical_mean (fallback
    // measured_reward); penalty from cognee_penalty.
    let raw = std::fs::read_to_string(&jsonl).expect("jsonl readable");
    let mut latest: std::collections::HashMap<String, serde_json::Value> =
        std::collections::HashMap::new();
    for line in raw.lines() {
        let row: serde_json::Value = serde_json::from_str(line).expect("row is JSON");
        let arm = row["arm_name"].as_str().unwrap_or("").to_string();
        let ts = row["timestamp_utc"].as_str().unwrap_or("").to_string();
        let keep = match latest.get(&arm) {
            None => true,
            Some(prev) => {
                let prev_ts = prev["timestamp_utc"].as_str().unwrap_or("");
                ts.as_str() >= prev_ts
            }
        };
        if keep {
            latest.insert(arm, row);
        }
    }

    // Effect: shadow_ucb1_arm_pulls == discounted_pulls of the latest
    // per-arm row; it is non-zero ONLY because real rows were written.
    let movy = &latest["Movy"];
    assert!((movy["discounted_pulls"].as_f64().unwrap() - 4.0).abs() < 1e-12);
    assert!((movy["empirical_mean"].as_f64().unwrap() - 0.5).abs() < 1e-12);
    assert_eq!(movy["generation"], 2);
    assert_eq!(movy["package_digest"], "0xpkg165t1realpackage");
    assert_eq!(movy["real_execution"], true);
    let skry = &latest["SkryDatalog"];
    assert!((skry["discounted_pulls"].as_f64().unwrap() - 2.0).abs() < 1e-12);
    // Binding invariant: EVERY written line carries the real-execution
    // binding (no synthetic pull can satisfy the exporter reader).
    for line in raw.lines() {
        let row: serde_json::Value = serde_json::from_str(line).expect("row is JSON");
        assert_eq!(row["real_execution"], true);
        assert!(row["generation"].as_u64().unwrap_or(0) > 0);
        assert!(!row["package_digest"].as_str().unwrap_or("").trim().is_empty());
        assert!(row["measured_reward"].as_f64().unwrap_or(f64::NAN).is_finite());
    }

    let _ = std::fs::remove_dir_all(&dir);
}

