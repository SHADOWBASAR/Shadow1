//! PKG-65 (Stufe 15 / Slot 15A) Regression Tests:
//! - Fix 1: `Knowdit_Semantics` resolves nested `Move.toml` packages via
//!   `resolve_move_package_root_with_manifest` and runs Python Knowdit engine
//!   (`scripts/knowdit_rex_ityfuzz_graph_engine.py --package <resolved_pkg> --no-neo4j --run-live-gate`)
//!   with `exit_code == 0` (eliminating Rust `knowdit-parser` `exit=101` panics), extracting
//!   real `modules`, `functions`, `call_edges`, `defi_shared_objects`, and `skry` live-gate fields,
//!   while reporting honest `Completed/NoWitness` with `reward == 0.0` when `0` real witnesses exist.
//! - Fix 2: Closed GraphActionLoop (`graph_analytics_summary.json` + `knowdit_facts.json` +
//!   `DomainKnowledge` -> bounded `graph_action_boost` in `0.0..=0.15` -> mission selection & log).
//! - Protection (`F-27`/`F-28`): `bound_local_crates_count() == 28`.

use std::collections::HashMap;
use std::path::PathBuf;

use shadow_rust_controller::bandit_policy::{
    evaluate_bandit_outcome, AdapterHealthRegistry, BanditOutcomeClass, BanditOutcomeInput,
};
use shadow_rust_controller::bound_local_crates_count;
use shadow_rust_controller::mission_filter::{
    compute_graph_action_boost, format_graph_action_loop_log, load_graph_action_context,
    load_graph_analytics_summary, load_knowdit_facts_summary,
    select_next_adaptive_mission_idx_with_graph_action, GraphActionContext, MAX_GRAPH_ACTION_BOOST,
};
use shadow_rust_controller::scheduler::ToolArm;
use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;
use shadow_rust_controller::storage_router::PersistedFeedbackState;
use shadow_rust_controller::vm_execution_bridge::{KnowditEngineSummary, VmExecutionBridge};

fn unique_temp_dir(label: &str) -> PathBuf {
    let nanos = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let dir = std::env::temp_dir().join(format!(
        "shadow_pkg65_{}_{}_{}",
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

#[tokio::test]
async fn test_pkg65_knowdit_nested_monorepo_runs_exit_zero_without_101() {
    let root = unique_temp_dir("wormhole_nested");
    let nested_pkg = root.join("sui").join("wormhole");
    let sources_dir = nested_pkg.join("sources");
    std::fs::create_dir_all(&sources_dir).unwrap();

    // Intentionally NO Move.toml at monorepo root (reproduces Wormhole::bytes::push_u32_be on GCP).
    std::fs::write(
        nested_pkg.join("Move.toml"),
        "[package]\nname = \"Wormhole\"\nedition = \"2024.beta\"\n\n[addresses]\nwormhole = \"0x5306f64e\"\n",
    )
    .unwrap();
    std::fs::write(
        sources_dir.join("bytes.move"),
        r#"
module wormhole::bytes {
    use wormhole::state::State;

    public struct State has key {
        id: UID,
        balance: u64,
    }

    public fun push_u32_be(buf: &mut vector<u8>, value: u32) {
        let _ = buf;
        let _ = value;
        wormhole::state::check_version();
    }

    public fun helper_call() {
        wormhole::bytes::push_u32_be(&mut vector::empty(), 1);
    }
}
"#,
    )
    .unwrap();

    // 1. Verify resolve_move_package_root_with_manifest & build_knowdit_engine_args resolve nested pkg.
    let resolved = VmExecutionBridge::resolve_move_package_root_with_manifest(&root)
        .expect("must resolve nested sui/wormhole/Move.toml");
    assert_eq!(resolved, nested_pkg);

    let (arg_pkg, engine_args) = VmExecutionBridge::build_knowdit_engine_args(&root, true);
    assert_eq!(arg_pkg, nested_pkg);
    assert!(engine_args.iter().any(|a| a == "--no-neo4j"));
    assert!(engine_args.iter().any(|a| a == "--run-live-gate"));

    // 2. Execute real Knowdit CLI via Python engine against monorepo root (must exit 0, NEVER 101).
    let res = VmExecutionBridge::run_knowdit_cli(&root)
        .await
        .expect("run_knowdit_cli should not fail IO");
    assert_ne!(
        res.exit_code, 101,
        "Knowdit_Semantics must NEVER panic with exit=101; stderr={}",
        res.stderr
    );
    assert_eq!(
        res.exit_code, 0,
        "Knowdit Python engine must exit 0 on nested Move package; stderr={} stdout={}",
        res.stderr, res.stdout
    );

    let summary = KnowditEngineSummary::parse_from_output(&res.stdout);
    assert_eq!(summary.status, "OK");
    assert!(
        summary.modules_count >= 1,
        "expected >=1 extracted module, got {:?}",
        summary
    );
    assert!(
        summary.functions_count >= 2,
        "expected >=2 extracted functions, got {:?}",
        summary
    );
    assert!(
        summary.call_edges_count >= 1,
        "expected >=1 extracted call edge, got {:?}",
        summary
    );
    assert!(
        summary.shared_objects_count >= 1,
        "expected >=1 extracted DeFi shared object struct with key, got {:?}",
        summary
    );

    let _ = std::fs::remove_dir_all(&root);
}

#[test]
fn test_pkg65_knowdit_completed_no_witness_gives_zero_ucb_reward_and_healthy_status() {
    let mut high_water: HashMap<String, u64> = HashMap::new();
    let mut health = AdapterHealthRegistry::new();

    // Clean Knowdit run: exit=0, Completed, verdict=NoWitness, 0 real witnesses -> reward=0.0, NOT TechnicalErrorOrTimeout
    let clean_input = BanditOutcomeInput {
        arm: ToolArm::Knowdit,
        execution_status: "Completed",
        exit_code: 0,
        formal_verdict: "NoWitness",
        spec_provenance: "NATIVE_EXECUTION",
        witness_present: false,
        is_e3_bounty: false,
        is_e2_technical_witness: false,
        non_vacuous_proof_verified: false,
        is_first_refutation_for_mission_key: false,
        current_unique_edges: 0,
        target_key: "Wormhole::bytes::push_u32_be@0x5306",
        retroactive_fp_rejected: false,
        fp_count: 0,
        step: 1,
        error_reason: "Completed",
    };
    let clean_decision = evaluate_bandit_outcome(&clean_input, &mut high_water, &mut health);
    assert_ne!(
        clean_decision.outcome_class,
        BanditOutcomeClass::TechnicalErrorOrTimeout,
        "exit=0 Completed/NoWitness must NEVER be classified as TechnicalErrorOrTimeout"
    );
    assert_eq!(
        clean_decision.reward, 0.0,
        "0 real witnesses must yield strictly 0.0 UCB reward"
    );
    assert!(!clean_decision.counts_as_witness);
    assert!(!clean_decision.health_degraded);

    // Contrast: legacy exit=101 panic is TechnicalErrorOrTimeout and degrades health.
    let panic_input = BanditOutcomeInput {
        arm: ToolArm::Knowdit,
        execution_status: "Failed",
        exit_code: 101,
        formal_verdict: "ToolError",
        spec_provenance: "NATIVE_EXECUTION",
        witness_present: false,
        is_e3_bounty: false,
        is_e2_technical_witness: false,
        non_vacuous_proof_verified: false,
        is_first_refutation_for_mission_key: false,
        current_unique_edges: 0,
        target_key: "Wormhole::bytes::push_u32_be@0x5306",
        retroactive_fp_rejected: false,
        fp_count: 0,
        step: 2,
        error_reason: "Failed",
    };
    let panic_decision = evaluate_bandit_outcome(&panic_input, &mut high_water, &mut health);
    assert_eq!(panic_decision.outcome_class, BanditOutcomeClass::CrashPanic);
    assert_eq!(panic_decision.reward, 0.0);
    assert!(panic_decision.health_degraded);
}

#[test]
fn test_pkg65_fail_closed_parsing_of_graph_analytics_and_knowdit_facts() {
    let ipc_dir = unique_temp_dir("ipc_parse");

    // 1. Missing files -> fail-closed empty defaults.
    let empty_g = load_graph_analytics_summary(&ipc_dir);
    let empty_k = load_knowdit_facts_summary(&ipc_dir);
    assert!(empty_g.top_katz_nodes.is_empty());
    assert!(empty_g.knn_transfer_targets.is_empty());
    assert!(empty_k.flagged_modules.is_empty());
    assert_eq!(empty_k.total_static_flags, 0);

    // 2. Corrupt JSON -> fail-closed empty defaults (no panic).
    std::fs::write(
        ipc_dir.join("graph_analytics_summary.json"),
        "{not-valid-json",
    )
    .unwrap();
    std::fs::write(ipc_dir.join("knowdit_facts.json"), "[[broken").unwrap();
    assert!(load_graph_analytics_summary(&ipc_dir)
        .top_katz_nodes
        .is_empty());
    assert_eq!(load_knowdit_facts_summary(&ipc_dir).total_static_flags, 0);

    // 3. Valid production schema matching live_graph_analytics_and_sheaf_mutator.py + knowdit_facts.json.
    let analytics_json = serde_json::json!({
        "ok": true,
        "top_katz_nodes": [
            {"rank": 1, "module_key": "typus::vault", "protocol": "typus", "katz_score": 2.45},
            {"rank": 2, "module_key": "suilend::lending_market", "protocol": "suilend", "katz_score": 1.92}
        ],
        "shortest_attack_paths": [
            {
                "source": "scallop::flash_loan",
                "target": "navi_prime::lending",
                "hop_count": 2,
                "path": ["scallop::flash_loan", "cetus::pool", "navi_prime::lending"],
                "path_risk_score": 0.91
            }
        ],
        "knn_transfer_targets": [
            {
                "target_module": "typus::vault",
                "protocol": "typus",
                "knn_transfer_score": 0.94,
                "is_graph_neighbor": true,
                "suggested_defect_classes": ["SHARE-08", "ORACLE-06"]
            },
            {
                "target_module": "kriya::spot_dex",
                "protocol": "kriya",
                "knn_transfer_score": 0.81,
                "is_graph_neighbor": false,
                "suggested_defect_classes": ["CLMM-07"]
            }
        ],
        "bridge_hubs": [
            {
                "module_key": "cetus::pool",
                "protocol": "cetus",
                "bridge_articulation_score": 3.4,
                "is_articulation_point": true
            }
        ]
    });
    let knowdit_json = serde_json::json!({
        "flagged_modules": {
            "typus::vault": 3,
            "aftermath::pool": 2
        },
        "static_flags": [
            {"protocol": "scallop", "module": "flash_loan", "rule_id": "FLASH-05", "count": 2}
        ]
    });
    std::fs::write(
        ipc_dir.join("graph_analytics_summary.json"),
        serde_json::to_string_pretty(&analytics_json).unwrap(),
    )
    .unwrap();
    std::fs::write(
        ipc_dir.join("knowdit_facts.json"),
        serde_json::to_string_pretty(&knowdit_json).unwrap(),
    )
    .unwrap();

    let ctx = load_graph_action_context(&ipc_dir, None);
    assert_eq!(ctx.analytics.top_katz_nodes.len(), 2);
    assert_eq!(ctx.analytics.shortest_attack_paths.len(), 1);
    assert_eq!(ctx.analytics.knn_transfer_targets.len(), 2);
    assert_eq!(ctx.analytics.bridge_hubs.len(), 1);
    assert_eq!(
        ctx.knowdit_facts.flagged_modules.get("typus::vault"),
        Some(&3)
    );
    assert_eq!(
        ctx.knowdit_facts.flagged_modules.get("scallop::flash_loan"),
        Some(&2)
    );
    assert_eq!(ctx.knowdit_facts.total_static_flags, 7);

    let _ = std::fs::remove_dir_all(&ipc_dir);
}

#[test]
fn test_pkg65_graph_action_boost_prioritizes_typus_vault_and_attack_paths_within_015_cap() {
    let ipc_dir = unique_temp_dir("prioritization");
    let analytics_json = serde_json::json!({
        "top_katz_nodes": [
            {"rank": 1, "module_key": "typus::vault", "protocol": "typus", "katz_score": 3.10},
            {"rank": 2, "module_key": "navi_prime::lending", "protocol": "navi", "katz_score": 2.40}
        ],
        "shortest_attack_paths": [
            {
                "source": "scallop::borrow",
                "target": "navi_prime::lending",
                "hop_count": 2,
                "path": ["scallop::borrow", "cetus::pool", "navi_prime::lending"],
                "path_risk_score": 0.96
            }
        ],
        "knn_transfer_targets": [
            {
                "target_module": "typus::vault",
                "protocol": "typus",
                "knn_transfer_score": 0.95,
                "is_graph_neighbor": true,
                "suggested_defect_classes": ["SHARE-08"]
            }
        ],
        "bridge_hubs": [
            {
                "module_key": "cetus::pool",
                "protocol": "cetus",
                "bridge_articulation_score": 4.2,
                "is_articulation_point": true
            }
        ]
    });
    let knowdit_json = serde_json::json!({
        "flagged_modules": {
            "typus::vault": 4,
            "navi::lending": 2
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

    let mut domain_hits = HashMap::new();
    domain_hits.insert("typus::vault::deposit".to_string(), 5);
    domain_hits.insert("navi_prime::lending::liquidate".to_string(), 3);
    let ctx = load_graph_action_context(&ipc_dir, Some(domain_hits));

    // Mission 0: neutral protocol not in kNN / Katz / attack paths / Knowdit flags.
    // Mission 1: typus::vault (unvisited #1 kNN + #1 Katz + 4 Knowdit flags + 5 domain hits).
    // Mission 2: navi_prime::lending (on shortest attack path scallop -> cetus -> navi_prime).
    let missions = vec![
        make_seed("pyth", "price_info", "get_price", "0x1111", 1),
        make_seed("typus", "vault", "deposit", "0x2222", 2),
        make_seed("navi_prime", "lending", "liquidate", "0x3333", 3),
    ];

    let b_neutral = compute_graph_action_boost(&ctx, &missions[0], 0, None);
    let b_typus = compute_graph_action_boost(&ctx, &missions[1], 0, None);
    let b_navi = compute_graph_action_boost(&ctx, &missions[2], 0, None);

    assert_eq!(b_neutral.graph_action_boost, 0.0);
    assert!(
        b_typus.graph_action_boost > 0.0 && b_typus.graph_action_boost <= MAX_GRAPH_ACTION_BOOST,
        "typus::vault boost must be in (0.0, 0.15], got {}",
        b_typus.graph_action_boost
    );
    assert!(
        b_navi.attack_path > 0.0
            && b_navi.graph_action_boost > 0.0
            && b_navi.graph_action_boost <= MAX_GRAPH_ACTION_BOOST,
        "scallop -> cetus -> navi_prime path target must receive bounded positive boost, got {:?}",
        b_navi
    );

    // Even when mission 0 is at position 0 (higher base_prior), GraphActionLoop must pull typus::vault forward!
    let pool_indices = [0usize, 1, 2];
    let persisted_fb = PersistedFeedbackState::default();
    let visits = HashMap::new();
    let sel = select_next_adaptive_mission_idx_with_graph_action(
        &missions,
        &[("Tier1", &pool_indices)],
        1,
        None,
        false,
        &persisted_fb,
        &visits,
        &[],
        "V1",
        None,
        &[],
        Some(&ctx),
    );
    assert_eq!(
        sel.mission_idx, 1,
        "unvisited kNN + Katz + Knowdit target typus::vault must be selected ahead of neutral index 0"
    );
    assert!(sel.graph_action_boost > 0.0 && sel.graph_action_boost <= MAX_GRAPH_ACTION_BOOST);

    // Once typus::vault is visited (visits=1), unvisited attack-path target navi_prime::lending rises to the top!
    let mut visits_after = HashMap::new();
    visits_after.insert(1usize, 1u64);
    let sel_next = select_next_adaptive_mission_idx_with_graph_action(
        &missions,
        &[("Tier1", &pool_indices)],
        2,
        Some(1),
        false,
        &persisted_fb,
        &visits_after,
        &[],
        "V1",
        None,
        &[],
        Some(&ctx),
    );
    assert_eq!(
        sel_next.mission_idx, 2,
        "unvisited attack-path target navi_prime::lending (scallop -> cetus -> navi_prime) must be prioritized next"
    );

    let _ = std::fs::remove_dir_all(&ipc_dir);
}

#[test]
fn test_pkg65_graph_action_loop_log_format_and_visit_decay() {
    let ipc_dir = unique_temp_dir("log_format");
    let analytics_json = serde_json::json!({
        "top_katz_nodes": [
            {"rank": 1, "module_key": "suilend::lending_market", "protocol": "suilend", "katz_score": 2.0}
        ],
        "shortest_attack_paths": [
            {"path": ["scallop", "cetus", "suilend::lending_market"], "hop_count": 2, "path_risk_score": 0.85}
        ],
        "knn_transfer_targets": [
            {"target_module": "suilend::lending_market", "protocol": "suilend", "knn_transfer_score": 0.88, "is_graph_neighbor": true}
        ]
    });
    let knowdit_json = serde_json::json!({
        "static_flags": [
            {"module_key": "suilend::lending_market", "rule_id": "ORACLE-06", "count": 2}
        ]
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

    let ctx: GraphActionContext = load_graph_action_context(&ipc_dir, None);
    let seed = make_seed("suilend", "lending_market", "borrow", "0x4444", 7);

    let b0 = compute_graph_action_boost(&ctx, &seed, 0, Some(3));
    let b3 = compute_graph_action_boost(&ctx, &seed, 3, Some(3));
    assert!(
        b0.graph_action_boost > b3.graph_action_boost,
        "boost must decay monotonically with visits: v0={} vs v3={}",
        b0.graph_action_boost,
        b3.graph_action_boost
    );
    assert!(b0.graph_action_boost <= MAX_GRAPH_ACTION_BOOST);

    let line = format_graph_action_loop_log(&seed, 0.1420, &b0);
    assert!(line.starts_with("[GraphActionLoop] target=suilend::lending_market::borrow "));
    assert!(line.contains("sbf_prior=0.1420"));
    assert!(line.contains("katz="));
    assert!(line.contains("knn="));
    assert!(line.contains("attack_path="));
    assert!(line.contains("knowdit_flags=2"));
    assert!(line.contains("domain_hits=3"));
    assert!(line.contains("-> graph_action_boost="));

    let _ = std::fs::remove_dir_all(&ipc_dir);
}

#[test]
fn test_pkg65_bound_local_crates_count_preserved_at_28() {
    assert_eq!(
        bound_local_crates_count(),
        28,
        "F-27/F-28 protection invariant: all 28 local workspace/adapter crates must remain bound"
    );
}
