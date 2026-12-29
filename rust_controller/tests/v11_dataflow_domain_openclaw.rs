//! Integration Tests: v11 Dataflow Domain & OpenClaw Sol Bridge
//!
//! Verifies:
//! 1. SMT BitVector model extraction -> 32-Byte Little-Endian Move BCS seed generation.
//! 2. Canonical 30 Defect Classes (A1..F5) & 14 Protocols in `shadow-domain`.
//! 3. 75 Domain Patterns from `data/knowledge/advanced_domain_catalog.json`.
//! 4. Generated invariants for DOM-069 through DOM-075 and 75-pattern dispatcher.
//! 5. 14-Protocol & 5-Oracle/Bridge Cross-Protocol Detection in `search_planner`.
//! 6. 4-step Pyth Hermes Pull-Oracle PTB Prefix compilation in `PropertySpec`.
//! 7. OpenClaw Gateway Port Probing and Puma context hygiene in `shadow-model-router`.

use std::path::{Path, PathBuf};

use shadow_domain::{
    canonical_14_protocols, canonical_30_defect_classes, load_domain_catalog_from_path,
};
use shadow_model_router::{verify_puma_context_hygiene, OpenClawSolBridge};
use shadow_rust_controller::cluster_coordinator::ClusterCoordinator;
use shadow_rust_controller::framework_adapters::MovyConcolicOp;
use shadow_rust_controller::generated_invariants::*;
use shadow_rust_controller::property_spec::{PropertySpec, TransitionScope};
use shadow_rust_controller::prover_smt::generate_bcs_seed_from_smt_model;
use shadow_rust_controller::search_planner::{
    is_cross_protocol_link, AdaptiveDefectCombination, MoveScannerTemplate, SearchPlanner,
    SkryDatalogEdge, StateChannel, TreeSitterAstPattern, TreeTracerBranchCandidate,
};
use shadow_rust_controller::storage_router::read_resolved_bq_project;
use shadow_rust_controller::vm_execution_bridge::{
    VmExecutionBridge, CANONICAL_GRPC_DEFAULT, CANONICAL_GRPC_PORT_9002, CANONICAL_GRPC_PORT_9005,
};

#[test]
fn test_canonical_30_defect_classes() {
    let classes = canonical_30_defect_classes();
    assert_eq!(
        classes.len(),
        30,
        "Must have exactly 30 canonical defect classes (A1..F5)"
    );
    assert_eq!(classes[0].code, "A1");
    assert_eq!(classes[29].code, "F5");

    let codes: Vec<&str> = classes.iter().map(|c| c.code.as_str()).collect();
    assert!(codes.contains(&"A1")); // Unchecked Arithmetic Return
    assert!(codes.contains(&"B1")); // Flash Loan Fee Bypassing
    assert!(codes.contains(&"C1")); // Stale Oracle Feed Window
    assert!(codes.contains(&"D1")); // Missing Capability Transfer Guard
    assert!(codes.contains(&"E1")); // Unbounded Vector / Table Iteration
    assert!(codes.contains(&"F5")); // Ephemeral Balance Leak
}

#[test]
fn test_canonical_14_protocols() {
    let protocols = canonical_14_protocols();
    assert_eq!(
        protocols.len(),
        14,
        "Must register exactly 14 canonical DeFi/infra protocols"
    );

    let names: Vec<&str> = protocols.iter().map(|p| p.name.as_str()).collect();
    assert!(names.contains(&"NAVI_Prime"));
    assert!(names.contains(&"Cetus_CLMM"));
    assert!(names.contains(&"DeepBook_v3"));
    assert!(names.contains(&"Suilend"));
    assert!(names.contains(&"Scallop"));
    assert!(names.contains(&"Bucket"));
    assert!(names.contains(&"Aftermath"));
    assert!(names.contains(&"Bluefin"));
    assert!(names.contains(&"Typus"));
    assert!(names.contains(&"Turbos"));
    assert!(names.contains(&"Kriya"));
    assert!(names.contains(&"Haedal_Volo"));
    assert!(names.contains(&"Sui_Bridge"));
    assert!(names.contains(&"Pyth_Supra_Switchboard_xOracle_Wormhole"));
}

#[test]
fn test_advanced_domain_catalog_75_patterns() {
    let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let catalog_path = manifest_dir.join("../data/knowledge/advanced_domain_catalog.json");
    assert!(
        catalog_path.exists(),
        "advanced_domain_catalog.json must exist at {}",
        catalog_path.display()
    );

    let patterns = load_domain_catalog_from_path(&catalog_path)
        .expect("Catalog must load and parse valid JSON array of patterns");
    assert!(
        patterns.len() >= 75,
        "Catalog must contain at least 75 patterns (DOM-001..DOM-075+)"
    );

    let p1 = patterns
        .iter()
        .find(|p| p.pattern_id == "DOM-CETUS-SHLW-001")
        .expect("DOM-001 must exist");
    assert_eq!(p1.pattern_id, "DOM-CETUS-SHLW-001");
    let p75_found = patterns
        .iter()
        .find(|p| p.pattern_id == "DOM-INDEXER-EVENT-MUTATION-DESYNC-075")
        .expect("DOM-075 must exist");
    assert_eq!(
        p75_found.pattern_id,
        "DOM-INDEXER-EVENT-MUTATION-DESYNC-075"
    );

    // Spot-check DOM-069 through DOM-075
    let p69 = patterns
        .iter()
        .find(|p| p.pattern_id.contains("069"))
        .expect("DOM-069 exists");
    assert_eq!(p69.move_defect_class, "C1");
    let p75 = patterns
        .iter()
        .find(|p| p.pattern_id.contains("075"))
        .expect("DOM-075 exists");
    assert_eq!(p75.move_defect_class, "F5");
}

#[test]
fn test_dom_069_volo_lst_exchange_rate() {
    // Normal small jump within threshold
    let state = VoloLstEpochJumpState {
        epoch_pre: 100,
        epoch_post: 101,
        exchange_rate_pre: 1.0,
        exchange_rate_post: 1.01,
        max_allowed_jump_pct: 2.0,
        withdrawal_amount: 1000,
        max_single_withdrawal_quota: 5000,
        operator_cap_id: "0xcap".to_string(),
    };
    assert!(verify_dom_069_volo_lst_epoch_jump(&state).is_ok());

    // Excess jump beyond threshold (e.g. 5% jump when max allowed is 2%)
    let manipulated = VoloLstEpochJumpState {
        exchange_rate_post: 1.06,
        ..state
    };
    assert!(verify_dom_069_volo_lst_epoch_jump(&manipulated).is_err());
}

#[test]
fn test_dom_070_aftermath_perp_clearinghouse() {
    let valid_state = AftermathPerpClearinghouseState {
        builder_fee_rate: 0.001,
        max_allowed_fee: 0.05,
        deposited_collateral: 10_000,
        credited_margin: 10_000,
        fee_credit_rebate: 0.0,
    };
    assert!(verify_dom_070_aftermath_free_collateral(&valid_state).is_ok());

    let negative_fee = AftermathPerpClearinghouseState {
        builder_fee_rate: -0.01,
        ..valid_state
    };
    assert!(verify_dom_070_aftermath_free_collateral(&negative_fee).is_err());
}

#[test]
fn test_dom_071_bluefin_isolated_margin() {
    let valid_isolated = BluefinSubAccountMarginState {
        caller: "0xowner".to_string(),
        primary_account_owner: "0xowner".to_string(),
        is_trade_dispatch_only: true,
        withdrawal_amount: 0,
        margin_bank_balance: 100_000,
        isolated_position_margin: 50_000,
        liquidation_threshold_margin: 20_000,
    };
    assert!(verify_dom_071_bluefin_subaccount_margin(&valid_isolated).is_ok());

    let unauthorized_drain = BluefinSubAccountMarginState {
        caller: "0xdelegate".to_string(),
        withdrawal_amount: 50_000,
        ..valid_isolated
    };
    assert!(verify_dom_071_bluefin_subaccount_margin(&unauthorized_drain).is_err());
}

#[test]
fn test_dom_072_typus_bid_vault() {
    let valid_bid = TypusBidVaultStrikeState {
        strike_price_usd: 2.50,
        spot_price_usd: 2.60,
        expiration_timestamp_ms: 1700010000,
        current_timestamp_ms: 1700000000,
        bid_amount: 1000,
        liquidator_bonus: 50,
        protocol_penalty: 20,
        liquidated_collateral_value: 1000,
        position_debt: 800,
    };
    assert!(verify_dom_072_typus_strike_guard(&valid_bid).is_ok());

    let expired_bid = TypusBidVaultStrikeState {
        current_timestamp_ms: 1700020000,
        ..valid_bid
    };
    assert!(verify_dom_072_typus_strike_guard(&expired_bid).is_err());
}

#[test]
fn test_dom_073_move2024_macro_balance_conservation() {
    let conserved = Move2024MacroNonLocalReturnState {
        lambda_has_non_local_return: false,
        pre_balance: 1000,
        post_balance: 1500,
        lock_acquired: true,
        lock_released: true,
        post_assertion_executed: true,
    };
    assert!(verify_dom_073_macro_non_local_return(&conserved).is_ok());

    let bypassed = Move2024MacroNonLocalReturnState {
        lambda_has_non_local_return: true,
        lock_released: false,
        post_assertion_executed: false,
        ..conserved
    };
    assert!(verify_dom_073_macro_non_local_return(&bypassed).is_err());
}

#[test]
fn test_dom_074_move2024_enum_variant_deserialization() {
    let valid_enum = Move2024EnumVariantDesyncState {
        old_package_variant_count: 5,
        new_package_variant_count: 7,
        stored_variant_tag: 2,
        dynamic_field_bcs_bytes: vec![2, 0, 0, 0],
        deserialization_successful: true,
        fallback_wildcard_triggered: false,
    };
    assert!(verify_dom_074_enum_variant_desync(&valid_enum).is_ok());

    let failed_desync = Move2024EnumVariantDesyncState {
        deserialization_successful: false,
        ..valid_enum
    };
    assert!(verify_dom_074_enum_variant_desync(&failed_desync).is_err());
}

#[test]
fn test_dom_075_graphql_indexer_consistency() {
    let consistent = IndexerEventMutationDesyncState {
        dynamic_field_mutated: true,
        shared_object_mutated: false,
        balance_delta: 500,
        event_emitted: true,
        event_type_tag: Some("0xpkg::mod::Event".to_string()),
    };
    assert!(verify_dom_075_indexer_event_desync(&consistent).is_ok());

    let desynced = IndexerEventMutationDesyncState {
        event_emitted: false,
        ..consistent
    };
    assert!(verify_dom_075_indexer_event_desync(&desynced).is_err());
}

#[test]
fn test_domain_pattern_dispatcher_75() {
    let res69 = verify_domain_pattern_invariant(
        "DOM-069",
        &serde_json::json!({
            "epoch_pre": 10,
            "epoch_post": 11,
            "exchange_rate_pre": 1.0,
            "exchange_rate_post": 1.005,
            "max_allowed_jump_pct": 2.0,
            "withdrawal_amount": 100,
            "max_single_withdrawal_quota": 5000,
            "operator_cap_id": "0xcap"
        }),
    );
    assert_eq!(res69, Ok(true));

    // Test a generic pattern from the catalog
    let res_generic = verify_domain_pattern_invariant(
        "DOM-GENERIC-999",
        &serde_json::json!({
            "is_valid": true
        }),
    );
    assert_eq!(res_generic, Ok(true));

    // Test DOM-001 with valid CetusShlwState
    let res01 = verify_domain_pattern_invariant(
        "DOM-001",
        &serde_json::json!({
            "pool_id": "0xpool",
            "input_val_high_u128": 0,
            "input_val_low_u128": 100,
            "shift_bits": 2,
            "post_shift_high_u128": 0,
            "post_shift_low_u128": 400,
            "aborted": false
        }),
    );
    assert_eq!(res01, Ok(true));
}

#[test]
fn test_search_planner_cross_protocol_link() {
    // 14 DeFi protocols pairwise tests
    assert!(is_cross_protocol_link("navi::market", "cetus::pool"));
    assert!(is_cross_protocol_link("deepbook::clob", "suilend::lending"));
    assert!(is_cross_protocol_link(
        "scallop::protocol",
        "bucket::protocol"
    ));
    assert!(is_cross_protocol_link(
        "aftermath::clearinghouse",
        "bluefin::isolated_margin"
    ));
    assert!(is_cross_protocol_link("typus::bid_vault", "turbos::clmm"));
    assert!(is_cross_protocol_link("kriya::amm", "haedal_volo::staking"));
    assert!(is_cross_protocol_link("sui_bridge::bridge", "navi::market"));

    // 5 Oracle / Bridge providers
    assert!(is_cross_protocol_link("cetus::swap", "pyth::price_feed"));
    assert!(is_cross_protocol_link("suilend::reserve", "supra::oracle"));
    assert!(is_cross_protocol_link(
        "scallop::borrow",
        "switchboard::aggregator"
    ));
    assert!(is_cross_protocol_link(
        "bucket::fountain",
        "xoracle::feeder"
    ));
    assert!(is_cross_protocol_link("turbos::pool", "wormhole::vaa"));

    // Intra-protocol (same prefix) should be false
    assert!(!is_cross_protocol_link("cetus::pool", "cetus::math"));
    assert!(!is_cross_protocol_link("navi::lending", "navi::incentives"));
}

#[test]
fn test_property_spec_pyth_4step_ptb_prefix() {
    let spec = PropertySpec {
        property_id: "PROP-ORACLE-001".to_string(),
        intent: "Test Pyth Hermes Pull-Oracle PTB prefix injection".to_string(),
        target_versions: vec!["v1".to_string()],
        state_bindings: Default::default(),
        preconditions: vec!["price_is_fresh".to_string()],
        transition_scope: TransitionScope::TransactionBlock,
        observation: "Pyth oracle staleness window test".to_string(),
        source_refs: vec!["pyth::price_feed".to_string()],
        assumptions: vec![],
        backend_support: Default::default(),
    };

    let ptb_prefix = spec
        .compile_pyth_pull_ptb_prefix()
        .expect("Must generate 4-step PTB");
    assert_eq!(
        ptb_prefix.len(),
        4,
        "Must contain exactly 4 canonical PTB steps"
    );

    assert_eq!(ptb_prefix[0].module_name, "vaa");
    assert_eq!(ptb_prefix[0].function_name, "parse_and_verify");
    assert_eq!(ptb_prefix[1].module_name, "pyth");
    assert_eq!(ptb_prefix[1].function_name, "create_price_infos_hot_potato");
    assert_eq!(ptb_prefix[2].module_name, "pyth");
    assert_eq!(ptb_prefix[2].function_name, "update_single_price_feed");
    assert_eq!(ptb_prefix[3].module_name, "hot_potato_vector");
    assert_eq!(ptb_prefix[3].function_name, "destroy");

    // Check compilation into artifacts
    let artifacts = spec.compile_all();
    assert!(artifacts.parallax_replay_payload.contains("wormhole"));
    assert!(artifacts.parallax_replay_payload.contains("destroy"));
}

#[test]
fn test_smt_bitvector_to_bcs_seed_generation() {
    let temp_dir = std::env::temp_dir().join(format!("shadow_test_smt_{}", std::process::id()));
    let _ = std::fs::create_dir_all(&temp_dir);

    // Simulate SMT solver output with 256-bit bitvector definitions
    let smt2_model = r#"
(
  (define-fun x () (_ BitVec 256) #x000000000000000000000000000000000000000000000000000000000000002a)
  (define-fun y () (_ BitVec 256) #x0000000000000000000000000000000000000000000000000000000000000100)
)
"#;

    let seed = generate_bcs_seed_from_smt_model("TEST-PROP-001", smt2_model, &temp_dir)
        .expect("Must generate BCS seed from valid SMT2 model");

    assert_eq!(seed.property_id, "TEST-PROP-001");
    assert!(Path::new(&seed.bcs_path).exists());
    assert!(Path::new(&seed.json_path).exists());

    let bcs_bytes = std::fs::read(&seed.bcs_path).expect("read bcs");
    assert_eq!(bcs_bytes.len(), 64, "2 variables * 32 bytes = 64 bytes");

    // First word should be 42 (0x2a) in Little-Endian
    assert_eq!(bcs_bytes[0], 0x2a);
    assert_eq!(bcs_bytes[1], 0x00);

    // Read back JSON
    let json_str = std::fs::read_to_string(&seed.json_path).expect("Read seed json");
    let parsed: serde_json::Value = serde_json::from_str(&json_str).expect("Valid JSON");
    assert_eq!(parsed["property_id"], "TEST-PROP-001");

    // Cleanup
    let _ = std::fs::remove_dir_all(&temp_dir);
}

#[test]
fn test_openclaw_sol_bridge_ports_and_puma_hygiene() {
    let status = OpenClawSolBridge::probe_gateway_ports();

    // Verification of probe structure
    let _ = (
        status.port_18790_active_clean,
        status.port_18789_legacy,
        status.port_18766_foundry_bridge,
        status.primary_port,
    );

    // Puma hygiene check
    let clean_prompt = "Verify balance conservation for DOM-073 in Move 2024 macro expansion.";
    assert!(verify_puma_context_hygiene(clean_prompt, 1500));

    let huge_prompt = "a".repeat(10000);
    assert!(!verify_puma_context_hygiene(&huge_prompt, 1500));
}

#[test]
fn test_canonical_grpc_ports_and_storage_router() {
    assert_eq!(CANONICAL_GRPC_PORT_9002, "http://127.0.0.1:9002");
    assert_eq!(CANONICAL_GRPC_PORT_9005, "http://127.0.0.1:9005");
    assert_eq!(CANONICAL_GRPC_DEFAULT, CANONICAL_GRPC_PORT_9002);

    let proj = read_resolved_bq_project();
    assert!(
        proj == "shadow-511912"
            || proj == "shadow-9cd16-513712"
            || proj == "project-6edb9a2f-24f9-4dec-a8c"
            || proj == "cs-poc-ztew0bop6s0tpsplajemt7d",
        "Resolved GCP Project must match target config (got {})",
        proj
    );
}

#[test]
fn test_live_movy_and_parallax_signatures() {
    use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;

    // 1. Movy replay-seed signature: -s <SEED> -e <ENV> -m <META> -l <LOCALS> --trace
    let seed = Path::new("/tmp/test.bcs");
    let env = Path::new("/tmp/env.json");
    let meta = Path::new("/tmp/meta.json");
    let pkg = Path::new("/tmp/package");
    let replay_args =
        VmExecutionBridge::build_movy_replay_seed_args(seed, Some(env), Some(meta), Some(pkg));
    assert_eq!(
        replay_args,
        vec![
            "sui",
            "replay-seed",
            "-s",
            "/tmp/test.bcs",
            "-e",
            "/tmp/env.json",
            "-m",
            "/tmp/meta.json",
            "-l",
            "/tmp/package",
            "--trace",
        ]
    );

    // 2. Movy analysis signatures
    let export_args = VmExecutionBridge::build_movy_analysis_export_repo_info_args(
        pkg,
        "sqlite:////tmp/repo_info.db?mode=rwc",
    );
    assert_eq!(
        export_args,
        vec![
            "analysis",
            "export-repo-info",
            "--package",
            "/tmp/package",
            "--database-url",
            "sqlite:////tmp/repo_info.db?mode=rwc",
        ]
    );

    let call_args = VmExecutionBridge::build_movy_analysis_call_graph_args(
        "cetus,navi",
        Path::new("/tmp/callgraph.dot"),
    );
    assert_eq!(
        call_args,
        vec![
            "analysis",
            "call-graph",
            "--modules",
            "cetus,navi",
            "--output",
            "/tmp/callgraph.dot",
        ]
    );

    let type_args = VmExecutionBridge::build_movy_analysis_type_graph_args(
        "cetus,navi",
        Path::new("/tmp/typegraph.dot"),
    );
    assert_eq!(
        type_args,
        vec![
            "analysis",
            "type-graph",
            "--modules",
            "cetus,navi",
            "--output",
            "/tmp/typegraph.dot",
        ]
    );

    // 3. PARALLAX sui-fork-real signature: start --network mainnet --checkpoint <CP> --data-dir <DIR> --rpc-addr <ADDR>
    let fork_args_9002 = VmExecutionBridge::build_sui_fork_real_start_args(
        339738000,
        Path::new("/mnt/disks/shadow-data/sui_fork_data"),
        "127.0.0.1:9002",
    );
    assert_eq!(
        fork_args_9002,
        vec![
            "start",
            "--network",
            "mainnet",
            "--checkpoint",
            "339738000",
            "--data-dir",
            "/mnt/disks/shadow-data/sui_fork_data",
            "--rpc-addr",
            "127.0.0.1:9002",
        ]
    );

    let fork_args_9005 = VmExecutionBridge::build_sui_fork_real_start_args(
        341905794,
        Path::new("/mnt/disks/shadow-data/sui_fork_data"),
        "127.0.0.1:9005",
    );
    assert_eq!(
        fork_args_9005,
        vec![
            "start",
            "--network",
            "mainnet",
            "--checkpoint",
            "341905794",
            "--data-dir",
            "/mnt/disks/shadow-data/sui_fork_data",
            "--rpc-addr",
            "127.0.0.1:9005",
        ]
    );
}

#[test]
fn test_cluster_coordinator_real_topology() {
    let coordinator = ClusterCoordinator::new();
    let summary = coordinator.get_cluster_status_summary();

    // 5 physical/cloud nodes: Spot-VM 1, Spot-VM 2, Jetson, PC Ubuntu, Windows Control Plane
    assert_eq!(
        summary.len(),
        5,
        "Hardware cluster must report exactly 5 nodes"
    );

    let jetson = summary.get("JetsonEdgeSupervisor").expect("Jetson exists");
    assert_eq!(jetson["ip"], "192.168.178.36");

    let pc_ubuntu = summary
        .get("UbuntuPcGraphServer")
        .expect("Ubuntu PC exists");
    assert_eq!(pc_ubuntu["ip"], "192.168.178.41");

    let control_plane = summary
        .get("GcpVm1HeavyFuzzer")
        .expect("VM 1 heavy fuzzer exists");
    assert_eq!(control_plane["vpc_ip"], "10.156.0.2");
}

#[test]
fn test_adaptive_open_combinations_and_defensive_harness() {
    // 1. MoveScanner 12 Templates & Skry 8 Datalog Relational Edges
    assert_eq!(
        MoveScannerTemplate::ALL.len(),
        12,
        "Must register exactly 12 MoveScanner templates"
    );
    assert_eq!(
        SkryDatalogEdge::ALL.len(),
        8,
        "Must register exactly 8 Skry Datalog relational edges"
    );

    assert_eq!(MoveScannerTemplate::Cap01AdminBypass.code(), "CAP-01");
    assert_eq!(MoveScannerTemplate::Math01OverflowShlw.code(), "MATH-01");
    assert_eq!(
        MoveScannerTemplate::Time12ClockDriftManipulation.code(),
        "TIME-12"
    );

    assert_eq!(SkryDatalogEdge::RequiresCap.relation_name(), "RequiresCap");
    assert_eq!(
        SkryDatalogEdge::MutatesShared.relation_name(),
        "MutatesShared"
    );
    assert_eq!(
        SkryDatalogEdge::CrossMarginDrift.relation_name(),
        "CrossMarginDrift"
    );

    // 2. Synthesize Adaptive Multi-Defect Combinations
    let adaptive_combos = SearchPlanner::synthesize_adaptive_defect_combinations(None);
    assert!(
        !adaptive_combos.is_empty(),
        "Must synthesize adaptive defect combinations"
    );
    assert_eq!(
        adaptive_combos.len(),
        4,
        "Default adaptive suite synthesizes 4 multi-protocol combinations"
    );

    // Check first combo: Cetus + NAVI + Pyth cross-protocol
    let combo1 = &adaptive_combos[0];
    assert_eq!(combo1.combo_id, "ADAPTIVE-COMBO-001");
    assert_eq!(combo1.producer_defect, "MATH-02");
    assert_eq!(combo1.propagator_edge, SkryDatalogEdge::CrossMarginDrift);
    assert_eq!(combo1.state_channel, StateChannel::Amount);
    assert!(combo1.cross_protocol_target.contains("cetus"));
    assert!(
        combo1.monetizer_branch.is_some(),
        "Combo 1 must feature concolic branch candidate"
    );

    let branch = combo1.monetizer_branch.as_ref().unwrap();
    assert_eq!(branch.concolic_op, MovyConcolicOp::CompareValue);
    assert_eq!(branch.inverted_outcome, true);

    let sample_ast = TreeSitterAstPattern {
        node_type: "function_definition".to_string(),
        target_symbol: "execute_ptb".to_string(),
        has_capability_guard: true,
        has_dynamic_field: true,
        unpacks_hot_potato: true,
        ast_depth: 5,
    };
    assert!(sample_ast.unpacks_hot_potato);

    let sample_candidate = TreeTracerBranchCandidate {
        branch_id: "BRANCH_001".to_string(),
        condition_expr: "x > 0".to_string(),
        original_outcome: false,
        inverted_outcome: true,
        concolic_op: MovyConcolicOp::CompareValue,
        target_instruction_offset: 0x42,
    };
    assert!(sample_candidate.inverted_outcome);

    // 3. NoveltyScore Evaluation
    assert!(combo1.novelty_score >= 0.80, "Unexplored cross-protocol combo with branch inversion must achieve high novelty score (>= 0.80), got {}", combo1.novelty_score);

    // Known fixture test: verify clamping to low score
    let known_score = AdaptiveDefectCombination::compute_novelty_score(
        "MATH-01",
        SkryDatalogEdge::CallsRel,
        "MATH-02",
        StateChannel::Amount,
        "single_pool",
        false,
        true, // is_known_fixture
        &[],
    );
    assert!(
        known_score <= 0.20,
        "Known fixture must yield low novelty (<= 0.20), got {}",
        known_score
    );

    // 4. Defensive Move #[test] Harness Generation
    let test_harness = combo1.generate_defensive_test_harness();
    assert!(
        test_harness.contains("#[test_only]"),
        "Harness must contain #[test_only]"
    );
    assert!(
        test_harness.contains("module shadow_audit::defensive_repro_adaptive_combo_001"),
        "Harness must declare matching test module"
    );
    assert!(
        test_harness.contains("#[test]"),
        "Harness must contain #[test] attribute"
    );
    assert!(
        test_harness.contains("fun test_adaptive_combination_mitigation"),
        "Harness must define test function"
    );
    assert!(
        test_harness.contains("clock::create_for_testing"),
        "Harness must initialize testing clock"
    );
    assert!(
        test_harness.contains("assert!(invariant_preserved, E_INVARIANT_BREACH);"),
        "Harness must assert defensive invariant preservation"
    );
    assert!(
        test_harness.contains("CrossMarginDrift"),
        "Harness must reference Skry CPG relational edge"
    );

    // 5. VmExecutionBridge CLI Argument Builders
    let skry_args = VmExecutionBridge::build_skry_datalog_cpg_args(
        Path::new("/dummy/sources/navi_prime.move"),
        Some("CrossMarginDrift"),
    );
    assert!(
        skry_args[0].ends_with("skry/src/main.py"),
        "Skry path must point to the deployed skry/src/main.py independent of host root (got {})",
        skry_args[0]
    );
    assert_eq!(skry_args[1], "--dump-ast");
    assert_eq!(skry_args[3], "--relation-filter");
    assert_eq!(skry_args[4], "CrossMarginDrift");

    let ts_args = VmExecutionBridge::build_tree_sitter_ast_args(Path::new("/dummy/cetus.move"));
    assert_eq!(
        ts_args,
        vec!["tree-sitter-move", "parse", "/dummy/cetus.move"]
    );

    let tt_args = VmExecutionBridge::build_treetracer_branch_inversion_args(
        Path::new("/dummy/navi_pkg"),
        0x01A4,
        Some(Path::new("/tmp/navi_install")),
    );
    assert_eq!(tt_args[0], "sui");
    assert_eq!(tt_args[1], "test");
    assert_eq!(tt_args[4], "--trace");
    assert_eq!(tt_args[5], "--disable-dependency-checks");
    assert_eq!(tt_args[6], "--install-dir");
    assert_eq!(tt_args[7], "/tmp/navi_install");
    assert!(!tt_args.contains(&"--branch-inversion-offset".to_string()));
}
