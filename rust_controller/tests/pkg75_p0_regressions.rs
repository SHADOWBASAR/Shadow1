use shadow_graph_projection::BitVectorProjection;
use shadow_rust_controller::accumulation_engine::{
    FiveWindowAccumulator, SignedU256, TemporalAccumulationStoreCluster, TemporalZoomLevel,
};
use shadow_rust_controller::scheduler::{AntiLoopCircuitBreaker, CircuitBreakerStatus, ToolArm};
use shadow_rust_controller::scheduler_mmode::{
    BehaviorDescriptor, MapElitesArchive, MapElitesFitness, MissionDimensions, ParetoTrace,
};

#[test]
fn test_circuit_breaker_does_not_trip_on_first_abort_or_tool_switch() {
    let mut cb = AntiLoopCircuitBreaker::new(3, 1e-5);
    let st1 = cb.record_step(ToolArm::MovyFuzzer, 0.0, Some("ABORT_CODE_1".to_string()));
    assert_eq!(st1, CircuitBreakerStatus::Normal);
    assert_eq!(cb.consecutive_stagnant_steps, 1);

    // Switching tool must reset stagnation instead of counting cross-tool aborts
    let st2 = cb.record_step(ToolArm::Z3Cvc5Smt, 0.0, Some("ABORT_CODE_1".to_string()));
    assert_eq!(st2, CircuitBreakerStatus::Normal);
    assert_eq!(cb.consecutive_stagnant_steps, 1);

    // Same tool + identical abort consecutively must escalate Warning -> Tripped
    let st3 = cb.record_step(ToolArm::Z3Cvc5Smt, 0.0, Some("ABORT_CODE_1".to_string()));
    assert_eq!(st3, CircuitBreakerStatus::Warning);
    assert_eq!(cb.consecutive_stagnant_steps, 2);

    let st4 = cb.record_step(ToolArm::Z3Cvc5Smt, 0.0, Some("ABORT_CODE_1".to_string()));
    assert_eq!(st4, CircuitBreakerStatus::Tripped);
    assert!(!cb.can_proceed());
}

#[test]
fn test_five_window_accumulator_subtracts_evicted_pop_front() {
    let mut acc = FiveWindowAccumulator::new(5);
    acc.try_record_step_u256(TemporalZoomLevel::IntraPtb, SignedU256::from_i128(100))
        .unwrap();
    for _ in 0..4 {
        acc.try_record_step_u256(TemporalZoomLevel::IntraPtb, SignedU256::from_i128(10))
            .unwrap();
    }
    assert_eq!(
        acc.get_window_total(TemporalZoomLevel::IntraPtb),
        SignedU256::from_i128(140)
    );
    // Sixth entry evicts 100 -> sliding window total must be 40 + 50 = 90
    acc.try_record_step_u256(TemporalZoomLevel::IntraPtb, SignedU256::from_i128(50))
        .unwrap();
    assert_eq!(
        acc.get_window_total(TemporalZoomLevel::IntraPtb),
        SignedU256::from_i128(90)
    );
}

#[test]
fn test_multi_window_records_reserve_delta_once_per_round() {
    let mut eng = TemporalAccumulationStoreCluster::new();
    let mut fw = FiveWindowAccumulator::new(16);
    eng.evaluate_five_windows_and_10d(
        &mut fw,
        &[10, 20, 30, 40],
        1,
        1_000,
        0.01,
        0.02,
        0.05,
        0,
        1,
        1,
        true,
    );
    assert_eq!(
        fw.get_window_total(TemporalZoomLevel::MediumTermEpochs),
        SignedU256::from_i128(1_000)
    );
}

#[test]
fn test_map_elites_persists_missions_4d_roundtrip() {
    let mut arch = MapElitesArchive::default();
    let dims = MissionDimensions {
        protocol_version: "v2".to_string(),
        defect_triplet: ["A1".to_string(), "E1".to_string(), "F1".to_string()],
        object_mapping_digest: "obj_digest_1".to_string(),
        type_seed_digest: "type_seed_1".to_string(),
    };
    let desc = BehaviorDescriptor {
        state_channel: 2,
        object_depth: 1,
        temporal_window: 0,
    };
    let trace = ParetoTrace {
        trace_id: "TRACE-PKG75".to_string(),
        ptb_commands: vec!["pool::swap".to_string()],
        fitness: MapElitesFitness {
            edge_coverage: 42,
            novel_states: 5,
            invariant_drift: 0.1,
            reproducibility_rate: 1.0,
            gas_cost_inverted: -100.0,
        },
        scalar_score: 0.75,
    };
    arch.insert_4d_mission(dims.clone(), desc, trace);
    let snap = arch.to_top_k_json(8);
    let restored = MapElitesArchive::from_json(&snap).expect("restore archive");
    assert_eq!(restored.pareto_frontier_for_mission(&dims).len(), 1);
    assert_eq!(
        restored.pareto_frontier_for_mission(&dims)[0].trace_id,
        "TRACE-PKG75"
    );
}

#[test]
fn test_bit_vector_projection_edges_and_reachability() {
    let mut bv = BitVectorProjection::new(5);
    assert!(bv.set_edge(0, 1));
    assert!(bv.set_edge(1, 3));
    assert!(bv.set_edge(3, 4));
    assert_eq!(bv.edge_count, 3);
    assert!(bv.has_edge(0, 1));
    assert!(bv.is_reachable(0, 4));
    assert!(!bv.is_reachable(4, 0));
    assert!(!bv.is_reachable(0, 2));
}

#[test]
fn test_skry_severity_tag_exit1_classified_as_completed_rule_hit() {
    use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;
    let sample_out = "\n[LOW][orphan-event][/srv/shadow/ref/move_targets/cetus_clmm/sources/partner.move:53:5] in function 'cetusclmm::partner::CreatePartnerEvent'\n";
    assert!(VmExecutionBridge::skry_output_has_rule_violations(sample_out, ""));
    let tmp = std::env::temp_dir();
    assert_eq!(
        VmExecutionBridge::classify_skry_exit_with_stdout(1, &tmp, sample_out, ""),
        0
    );
}

#[test]
fn test_pkg78b_live_checkpoint_fallback_and_movy_fuzzer_onchain_scoping() {
    use shadow_rust_controller::vm_execution_bridge::{
        ResolvedTargetContext, VmExecutionBridge, LIVE_FORK_FALLBACK_CHECKPOINT,
    };

    assert_eq!(LIVE_FORK_FALLBACK_CHECKPOINT, 337_017_592);
    assert_eq!(VmExecutionBridge::effective_live_checkpoint(0), 337_017_592);
    assert_eq!(VmExecutionBridge::effective_live_checkpoint(341_905_794), 341_905_794);

    // Named selectors must be filtered out when running onchain-scoped targets (prevents exit 101)
    let filtered = VmExecutionBridge::filter_named_package_selectors_for_onchain(vec![
        "cetus_clmm::pool::swap/1500".to_string(),
        "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb::pool::swap/2000"
            .to_string(),
        "navi::lending::borrow".to_string(),
    ]);
    assert_eq!(filtered.len(), 1);
    assert!(filtered[0].starts_with("0x1eabed72"));

    let base = std::env::temp_dir().join(format!("shadow_pkg78b_fuzz_{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&base);
    std::fs::create_dir_all(&base).unwrap();

    let ctx = ResolvedTargetContext {
        target_name: "cetus_clmm".to_string(),
        package_path: base.clone(),
        snapshot_dir: None,
        env_bin_path: None,
        fuzz_meta_path: None,
        seed_path: None,
        parallax_rpc: "http://127.0.0.1:9005".to_string(),
        checkpoint: 0,
    };
    let args = VmExecutionBridge::build_movy_fuzzer_args_for_context(&ctx, 30, None)
        .expect("build_movy_fuzzer_args_for_context should succeed");

    assert!(args.windows(2).any(|w| w == ["--checkpoint", "337017592"]));
    assert!(args.iter().any(|a| a == "--graphql"));
    assert!(args.iter().any(|a| a == "--graphql-deployment"));
    assert!(args.windows(2).any(|w| {
        w[0] == "--onchains"
            && w[1].contains("0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb")
            && !w[1].split(',').any(|p| matches!(p, "0x1" | "0x2" | "0x3"))
    }));
    assert!(args.windows(2).any(|w| w == ["--exclude-packages", "0x1,0x2,0x3"]));
    assert!(args.windows(2).any(|w| w == ["--exclude-modules", "0x2::object_bag,0x2::kiosk"]));
    // Without Move.toml in package_path and with onchains populated, omit broken `-l`
    assert!(!args.iter().any(|a| a == "-l"));

    let _ = std::fs::remove_dir_all(&base);
}

#[test]
fn test_pkg78b_concolic_seed_schema_filter_and_fuzz_one_exit_101_normalization() {
    use shadow_rust_controller::vm_execution_bridge::{
        ProcessRunResult, ResolvedTargetContext, VmExecutionBridge,
    };

    let base = std::env::temp_dir().join(format!("shadow_pkg78b_concolic_{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&base);
    let crashes = base.join("snap").join("crashes");
    let nested_pkg = base.join("repo").join("packages").join("isolated_unit_test_clmm");
    std::fs::create_dir_all(&crashes).unwrap();
    std::fs::create_dir_all(&nested_pkg).unwrap();
    std::fs::write(
        nested_pkg.join("Move.toml"),
        "[package]\nname = \"isolated_unit_test_clmm\"\n",
    )
    .unwrap();

    // Non-MoveFuzzInput files must be rejected so replay-seed never panics with exit 101
    std::fs::write(
        crashes.join("fuzz_meta.json"),
        r#"{"target_functions":["pool::swap"],"checkpoint":337017592,"pad":"1234567890"}"#,
    )
    .unwrap();
    std::fs::write(
        crashes.join("crash_summary.json"),
        r#"{"module":"pool","function":"swap","summary":"not a MoveFuzzInput"}"#,
    )
    .unwrap();
    std::fs::write(
        crashes.join("not_json.txt"),
        "pool swap arbitrary plain text trace longer than 32 bytes",
    )
    .unwrap();
    assert!(
        VmExecutionBridge::find_compact_replay_seed_for_target(&base.join("snap"), "pool", "swap")
            .is_none(),
        "Invalid non-MoveFuzzInput files must be rejected"
    );

    // Valid MoveFuzzInput JSON must be accepted
    std::fs::write(
        crashes.join("valid_seed.json"),
        r#"{"sequence":{"inputs":[],"commands":[]},"display":"pool::swap"}"#,
    )
    .unwrap();
    let matched =
        VmExecutionBridge::find_compact_replay_seed_for_target(&base.join("snap"), "pool", "swap")
            .expect("Valid MoveFuzzInput JSON must match");
    assert_eq!(matched.file_name().and_then(|s| s.to_str()), Some("valid_seed.json"));

    // fuzz-one fallback must resolve nested Move.toml root & attach --graphql-deployment
    let ctx = ResolvedTargetContext {
        target_name: "isolated_unit_test_clmm".to_string(),
        package_path: base.join("repo"),
        snapshot_dir: None,
        env_bin_path: None,
        fuzz_meta_path: None,
        seed_path: None,
        parallax_rpc: "http://127.0.0.1:9005".to_string(),
        checkpoint: 0,
    };
    let (fuzz_one_args, _) =
        VmExecutionBridge::resolve_concolic_invocation_for_target(&ctx, "pool", "swap");
    assert_eq!(fuzz_one_args.get(1).map(|s| s.as_str()), Some("fuzz-one"));
    assert!(fuzz_one_args.iter().any(|a| a == "--graphql-deployment"));
    assert!(fuzz_one_args.windows(2).any(|w| w == ["--checkpoint", "337017592"]));
    assert!(fuzz_one_args
        .windows(2)
        .any(|w| w[0] == "-l" && w[1].ends_with("isolated_unit_test_clmm")));

    // fuzz-one exit 101 on ExecutionFailure / OracleCrash normalizes to E1 trace diagnostic
    let exec_fail = VmExecutionBridge::normalize_movy_fuzz_one_exit_101(ProcessRunResult {
        exit_code: 101,
        stdout: "Trace:\n  pool::swap\n".to_string(),
        stderr: "thread 'main' panicked at sui command failed: pool::swap: execution failed (status: MoveAbort(1))".to_string(),
        duration_ms: 42,
    });
    assert_eq!(exec_fail.exit_code, 0);
    assert!(exec_fail.stdout.contains("[E1_MOVY_FUZZ_ONE_DIAGNOSTIC] kind=ExecutionFailure"));
    assert!(exec_fail.stdout.contains("promote_e2_e3=false"));

    let oracle_crash = VmExecutionBridge::normalize_movy_fuzz_one_exit_101(ProcessRunResult {
        exit_code: 101,
        stdout: "Trace:\n".to_string(),
        stderr: "sui command failed: pool::swap: oracle crash: OverflowOracle".to_string(),
        duration_ms: 55,
    });
    assert_eq!(oracle_crash.exit_code, 0);
    assert!(oracle_crash.stdout.contains("[E1_MOVY_FUZZ_ONE_DIAGNOSTIC] kind=OracleCrash"));

    // Setup/build panics MUST stay exit 101 (0 positive UCB reward)
    let build_panic = VmExecutionBridge::normalize_movy_fuzz_one_exit_101(ProcessRunResult {
        exit_code: 101,
        stdout: String::new(),
        stderr: "sui command failed: Unknown package name cetus_clmm".to_string(),
        duration_ms: 15,
    });
    assert_eq!(build_panic.exit_code, 101);
    assert!(!build_panic.stdout.contains("[E1_MOVY_FUZZ_ONE_DIAGNOSTIC]"));

    let _ = std::fs::remove_dir_all(&base);
}
