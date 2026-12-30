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
    assert!(VmExecutionBridge::skry_output_has_rule_violations(
        sample_out, ""
    ));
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

    assert_eq!(LIVE_FORK_FALLBACK_CHECKPOINT, 341_905_794);
    assert_eq!(VmExecutionBridge::effective_live_checkpoint(0), 341_905_794);
    assert_eq!(
        VmExecutionBridge::effective_live_checkpoint(341_905_794),
        341_905_794
    );
    assert_eq!(
        VmExecutionBridge::effective_live_checkpoint(337_017_592),
        337_017_592
    );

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
        parallax_rpc: "http://127.0.0.1:9002".to_string(),
        checkpoint: 0,
    };
    let args = VmExecutionBridge::build_movy_fuzzer_args_for_context(&ctx, 30, None)
        .expect("build_movy_fuzzer_args_for_context should succeed");

    assert!(args.windows(2).any(|w| w == ["--checkpoint", "341905794"]));
    // On local fork (:9002/:9005/:9006), --graphql and --graphql-deployment are omitted to prevent exit 101
    assert!(!args.iter().any(|a| a == "--graphql"));
    assert!(!args.iter().any(|a| a == "--graphql-deployment"));

    // On remote RPC, --graphql-deployment is passed cleanly
    let mut remote_ctx = ctx.clone();
    remote_ctx.parallax_rpc = "https://fullnode.mainnet.sui.io:443".to_string();
    let remote_args = VmExecutionBridge::build_movy_fuzzer_args_for_context(&remote_ctx, 30, None)
        .expect("build_movy_fuzzer_args_for_context remote should succeed");
    assert!(remote_args.iter().any(|a| a == "--graphql-deployment"));
    assert!(!remote_args.iter().any(|a| a == "--graphql"));
    assert!(args.windows(2).any(|w| {
        w[0] == "--onchains"
            && w[1].contains("0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb")
            && !w[1].split(',').any(|p| matches!(p, "0x1" | "0x2" | "0x3"))
    }));
    assert!(args
        .windows(2)
        .any(|w| w == ["--exclude-packages", "0x1,0x2,0x3"]));
    assert!(args
        .windows(2)
        .any(|w| w == ["--exclude-modules", "0x2::object_bag,0x2::kiosk"]));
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
    let nested_pkg = base
        .join("repo")
        .join("packages")
        .join("isolated_unit_test_clmm");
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

    // JSON seeds must also be skipped for movy sui replay-seed (requires binary LibAFL seeds)
    std::fs::write(
        crashes.join("json_sat_seed.json"),
        r#"{"sequence":{"inputs":[],"commands":[]},"display":"pool::swap"}"#,
    )
    .unwrap();
    assert!(
        VmExecutionBridge::find_compact_replay_seed_for_target(&base.join("snap"), "pool", "swap")
            .is_none(),
        "JSON seeds must be rejected for binary movy sui replay-seed"
    );

    // Valid binary LibAFL seed matching target module & function must be accepted
    std::fs::write(
        crashes.join("valid_seed.bin"),
        b"LIBAFL\x00\x01module=pool;fn=swap;tag=prod;pad=1234567890",
    )
    .unwrap();
    let matched =
        VmExecutionBridge::find_compact_replay_seed_for_target(&base.join("snap"), "pool", "swap")
            .expect("Valid binary LibAFL seed must match");
    assert_eq!(
        matched.file_name().and_then(|s| s.to_str()),
        Some("valid_seed.bin")
    );

    // fuzz-one fallback must resolve nested Move.toml root & omit --graphql-deployment on local fork
    let ctx = ResolvedTargetContext {
        target_name: "isolated_unit_test_clmm".to_string(),
        package_path: base.join("repo"),
        snapshot_dir: None,
        env_bin_path: None,
        fuzz_meta_path: None,
        seed_path: None,
        parallax_rpc: "http://127.0.0.1:9002".to_string(),
        checkpoint: 0,
    };
    let (fuzz_one_args, _) =
        VmExecutionBridge::resolve_concolic_invocation_for_target(&ctx, "pool", "swap");
    assert_eq!(fuzz_one_args.get(1).map(|s| s.as_str()), Some("fuzz-one"));
    assert!(!fuzz_one_args.iter().any(|a| a == "--graphql-deployment"));
    assert!(fuzz_one_args
        .windows(2)
        .any(|w| w == ["--checkpoint", "341905794"]));
    assert!(fuzz_one_args
        .windows(2)
        .any(|w| w[0] == "-l" && w[1].ends_with("isolated_unit_test_clmm")));

    // fuzz-one on remote RPC attaches --graphql-deployment
    let mut remote_ctx = ctx.clone();
    remote_ctx.parallax_rpc = "https://fullnode.mainnet.sui.io:443".to_string();
    let (fuzz_one_remote_args, _) =
        VmExecutionBridge::resolve_concolic_invocation_for_target(&remote_ctx, "pool", "swap");
    assert!(fuzz_one_remote_args
        .iter()
        .any(|a| a == "--graphql-deployment"));

    // fuzz-one exit 101 on ExecutionFailure / OracleCrash normalizes to E1 trace diagnostic
    let exec_fail = VmExecutionBridge::normalize_movy_fuzz_one_exit_101(ProcessRunResult {
        exit_code: 101,
        stdout: "Trace:\n  pool::swap\n".to_string(),
        stderr: "thread 'main' panicked at sui command failed: pool::swap: execution failed (status: MoveAbort(1))".to_string(),
        duration_ms: 42,
    });
    assert_eq!(exec_fail.exit_code, 0);
    assert!(exec_fail
        .stdout
        .contains("[E1_MOVY_FUZZ_ONE_DIAGNOSTIC] kind=ExecutionFailure"));
    assert!(exec_fail.stdout.contains("promote_e2_e3=false"));

    let oracle_crash = VmExecutionBridge::normalize_movy_fuzz_one_exit_101(ProcessRunResult {
        exit_code: 101,
        stdout: "Trace:\n".to_string(),
        stderr: "sui command failed: pool::swap: oracle crash: OverflowOracle".to_string(),
        duration_ms: 55,
    });
    assert_eq!(oracle_crash.exit_code, 0);
    assert!(oracle_crash
        .stdout
        .contains("[E1_MOVY_FUZZ_ONE_DIAGNOSTIC] kind=OracleCrash"));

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

#[test]
fn test_pkg80_parallax_movy_object_array_tuple_vector_pure_and_sanitized_classifier() {
    use shadow_rust_controller::parallax_fork::ParallaxForkRunner;

    // 1. Exact Movy/AutoCombo serde array-tuple Object schema + Vector + Call + MoveStructTag("tys")
    let autocombo_array_seed = serde_json::json!({
        "sender": "0x000000000000000000000000000000000000000000000000000000000000cafe",
        "sequence": {
            "inputs": [
                {
                    "Object": [
                        {
                            "Struct": {
                                "address": "0xa0eba10b173538c8fecca1dff298e4854029cc5b149b537ba731dd20964803bc",
                                "module": "spot_dex",
                                "name": "Pool",
                                "tys": [
                                    {
                                        "Struct": {
                                            "address": "0x0000000000000000000000000000000000000000000000000000000000000002",
                                            "module": "sui",
                                            "name": "SUI",
                                            "tys": []
                                        }
                                    }
                                ]
                            }
                        },
                        {
                            "SharedObject": {
                                "id": "0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab",
                                "initial_shared_version": 234567,
                                "mutable": true
                            }
                        }
                    ]
                },
                {
                    "Object": [
                        {
                            "Struct": {
                                "address": "0x0000000000000000000000000000000000000000000000000000000000000002",
                                "module": "coin",
                                "name": "Coin",
                                "tys": []
                            }
                        },
                        {
                            "ImmOrOwnedObject": [
                                "0x1111111111111111111111111111111111111111111111111111111111111111",
                                42,
                                "0x2222222222222222222222222222222222222222222222222222222222222222"
                            ]
                        }
                    ]
                },
                {
                    "Object": [
                        {
                            "Receiving": [
                                "0x3333333333333333333333333333333333333333333333333333333333333333",
                                7,
                                "0x4444444444444444444444444444444444444444444444444444444444444444"
                            ]
                        }
                    ]
                },
                {
                    "Vector": [
                        "U8",
                        [
                            { "U8": 1 },
                            { "U8": 2 },
                            { "U8": 3 }
                        ]
                    ]
                },
                { "U64": 1000 }
            ],
            "commands": [
                {
                    "Call": {
                        "module_id": "0xa0eba10b173538c8fecca1dff298e4854029cc5b149b537ba731dd20964803bc",
                        "module_name": "spot_dex",
                        "function": "swap_token_x",
                        "type_arguments": [
                            {
                                "Struct": {
                                    "address": "0x0000000000000000000000000000000000000000000000000000000000000002",
                                    "module": "sui",
                                    "name": "SUI",
                                    "tys": []
                                }
                            }
                        ],
                        "arguments": [
                            { "Input": 0 },
                            { "Input": 1 },
                            { "Input": 2 },
                            { "Input": 3 },
                            { "Input": 4 }
                        ]
                    }
                }
            ]
        }
    });

    assert_eq!(
        ParallaxForkRunner::classify_seed_bcs_rejection_reason(&autocombo_array_seed),
        "ok"
    );
    let raw = serde_json::to_vec(&autocombo_array_seed).unwrap();
    let eval = ParallaxForkRunner::evaluate_movy_json_seed_payload(&raw);
    assert!(eval.rejected_reason.is_none());
    assert_eq!(
        eval.shared_object_ids.len(),
        3,
        "array-tuple Object inputs (SharedObject, ImmOrOwnedObject, Receiving) must populate object IDs"
    );

    let bcs = ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(&raw)
        .expect(
            "Movy array-tuple Object + Vector + Call seed must encode to TransactionData::V1 BCS",
        );
    assert!(ParallaxForkRunner::is_structural_transaction_data_v1(&bcs));
    // Verify ProgrammableTransaction.inputs count == 5 (byte index 2 right after [0x00, 0x00])
    assert_eq!(
        bcs[2], 5,
        "all 5 sequence.inputs must be encoded without shifting indices"
    );
    // Verify swap_token_x encoded with all 5 explicit Input arguments
    let fn_needle = b"swap_token_x";
    let fn_pos = bcs
        .windows(fn_needle.len())
        .position(|w| w == fn_needle)
        .expect("swap_token_x function name must appear in BCS");
    // Ensure Input(4) ([0x01, 0x04, 0x00]) is preserved inside the command args
    assert!(
        bcs[fn_pos..].windows(3).any(|w| w == [0x01, 0x04, 0x00]),
        "Input(4) must survive bounds check when all 5 inputs are encoded"
    );

    // 2. Legacy object-map form {"Object": {"SharedObject": ...}} remains supported
    let legacy_map_seed = serde_json::json!({
        "sequence": {
            "inputs": [
                {
                    "Object": {
                        "SharedObject": {
                            "id": "0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab",
                            "initial_shared_version": 1,
                            "mutable": true
                        }
                    }
                }
            ],
            "commands": [
                {
                    "Call": {
                        "module_id": "0xa0eba10b173538c8fecca1dff298e4854029cc5b149b537ba731dd20964803bc",
                        "module_name": "spot_dex",
                        "function": "swap_token_y",
                        "type_arguments": [],
                        "arguments": [{ "Input": 0 }]
                    }
                }
            ]
        }
    });
    assert_eq!(
        ParallaxForkRunner::classify_seed_bcs_rejection_reason(&legacy_map_seed),
        "ok"
    );
    let legacy_bcs = ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(
        &serde_json::to_vec(&legacy_map_seed).unwrap(),
    )
    .expect("legacy Object map form must keep working");
    assert_eq!(legacy_bcs[2], 1);

    // 3. Sanitized classifier returns ONLY short static category tags (never raw payload values)
    let missing_seq = serde_json::json!({ "meta": "sensitive_token_xyz" });
    assert_eq!(
        ParallaxForkRunner::classify_seed_bcs_rejection_reason(&missing_seq),
        "missing_sequence"
    );

    let hook_only = serde_json::json!({
        "sequence": {
            "inputs": [],
            "commands": [
                {
                    "Call": {
                        "module_id": "0x00000000000000000000000000000000000000000000000000000000deadbeef",
                        "module_name": "hook",
                        "function": "pre_call",
                        "type_arguments": [],
                        "arguments": []
                    }
                }
            ]
        }
    });
    assert_eq!(
        ParallaxForkRunner::classify_seed_bcs_rejection_reason(&hook_only),
        "hook_filtered_empty"
    );

    let unsupported_inp = serde_json::json!({
        "sequence": {
            "inputs": [
                { "UnknownSecretVariant": "0xdead_secret_payload" }
            ],
            "commands": [
                {
                    "Call": {
                        "module_id": "0xa0eba10b173538c8fecca1dff298e4854029cc5b149b537ba731dd20964803bc",
                        "module_name": "spot_dex",
                        "function": "swap_token_x",
                        "type_arguments": [],
                        "arguments": [{ "Input": 0 }]
                    }
                }
            ]
        }
    });
    assert_eq!(
        ParallaxForkRunner::classify_seed_bcs_rejection_reason(&unsupported_inp),
        "unsupported_input_variant"
    );
    assert!(
        ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(
            &serde_json::to_vec(&unsupported_inp).unwrap()
        )
        .is_none(),
        "unsupported input variant must fail closed instead of shifting Input(idx)"
    );

    let unsupported_cmd = serde_json::json!({
        "sequence": {
            "inputs": [],
            "commands": [
                { "MakeMoveVec": ["U8", []] }
            ]
        }
    });
    assert_eq!(
        ParallaxForkRunner::classify_seed_bcs_rejection_reason(&unsupported_cmd),
        "unsupported_command_variant"
    );
}

#[test]
fn test_pkg82_parallax_strips_deadbeef_create_context_and_omits_tx_context_result_arg() {
    use shadow_rust_controller::parallax_fork::ParallaxForkRunner;
    // Exact real Movy crash/queue pattern from Azure (`cetus_clmm/output_latest/crashes/1.json`):
    // Command 0 is `0x0000...deadbeef::context::create_context()` producing synthetic `&mut TxContext`
    // at Result(0), which subsequent real DeFi MoveCalls pass as `{ "Result": 0 }`.
    let real_movy_crash_seed = serde_json::json!({
        "sequence": {
            "inputs": [
                {
                    "Object": [
                        {
                            "Struct": {
                                "address": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                                "module": "config",
                                "name": "GlobalConfig",
                                "tys": []
                            }
                        },
                        {
                            "SharedObject": {
                                "id": "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f",
                                "initial_shared_version": 1574190,
                                "mutable": true
                            }
                        }
                    ]
                },
                { "U64": 5000 }
            ],
            "commands": [
                {
                    "Call": {
                        "module_id": "0x00000000000000000000000000000000000000000000000000000000deadbeef",
                        "module_name": "context",
                        "function": "create_context",
                        "type_arguments": [],
                        "arguments": []
                    }
                },
                {
                    "Call": {
                        "module_id": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                        "module_name": "pool",
                        "function": "flash_swap",
                        "type_arguments": [],
                        "arguments": [
                            { "Input": 0 },
                            { "Input": 1 },
                            { "Result": 0 }
                        ]
                    }
                },
                {
                    "Call": {
                        "module_id": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                        "module_name": "pool",
                        "function": "repay_flash_swap",
                        "type_arguments": [],
                        "arguments": [
                            { "Input": 0 },
                            { "Result": 1 },
                            { "Result": 0 }
                        ]
                    }
                }
            ]
        }
    });

    let cmds = real_movy_crash_seed["sequence"]["commands"]
        .as_array()
        .unwrap();
    let stripped = ParallaxForkRunner::strip_hooks_only_checked(cmds)
        .expect("0xdeadbeef::context::create_context must be stripped cleanly without rejecting real MoveCalls");
    assert_eq!(stripped.len(), 2, "only the 2 real DeFi MoveCalls survive");
    // Command 1 (now index 0) must drop `{Result: 0}` (auto-injected TxContext)
    assert_eq!(
        stripped[0]["Call"]["arguments"].as_array().unwrap().len(),
        2
    );
    // Command 2 (now index 1) must remap `{Result: 1}` -> `{Result: 0}` and drop old TxContext `{Result: 0}`
    let repay_args = stripped[1]["Call"]["arguments"].as_array().unwrap();
    assert_eq!(repay_args.len(), 2);
    assert_eq!(repay_args[1]["Result"], serde_json::json!(0));

    let raw = serde_json::to_vec(&real_movy_crash_seed).unwrap();
    let bcs = ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(&raw)
        .expect("real Movy crash seed with create_context hook must encode to non-empty TransactionData::V1 BCS");
    assert!(ParallaxForkRunner::is_structural_transaction_data_v1(&bcs));
    assert!(bcs.len() > 64);

    // Non-context synthetic hook (e.g. fake coin mint) must STILL fail closed if referenced
    let bad_hook_cmds = vec![
        serde_json::json!({
            "Call": {
                "module_id": "0x00000000000000000000000000000000000000000000000000000000deadbeef",
                "module_name": "fake_mint",
                "function": "mint_unlimited",
                "type_arguments": [],
                "arguments": []
            }
        }),
        serde_json::json!({
            "Call": {
                "module_id": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                "module_name": "pool",
                "function": "swap",
                "type_arguments": [],
                "arguments": [{ "Result": 0 }]
            }
        }),
    ];
    assert!(
        ParallaxForkRunner::strip_hooks_only_checked(&bad_hook_cmds).is_err(),
        "non-TxContext stripped 0xdeadbeef hook references must still fail closed"
    );
}

#[test]
fn test_pkg83_parallax_resolves_symbolic_protocol_slugs_in_smt_seeds() {
    use shadow_rust_controller::parallax_fork::ParallaxForkRunner;

    assert!(ParallaxForkRunner::resolve_symbolic_or_hex_package_32("deepbook").is_some());
    assert!(ParallaxForkRunner::resolve_symbolic_or_hex_package_32("cetus_clmm").is_some());
    assert!(ParallaxForkRunner::resolve_symbolic_or_hex_package_32("x_oracle").is_some());
    assert!(ParallaxForkRunner::resolve_symbolic_or_hex_package_32("unknown_fake_proto").is_none());

    let smt_seed = serde_json::json!({
        "sequence": {
            "inputs": [
                { "U64": 1000 }
            ],
            "commands": [
                {
                    "MoveCall": {
                        "package": "deepbook",
                        "module": "pool",
                        "function": "borrow_flashloan_base",
                        "type_arguments": [],
                        "arguments": [{ "Input": 0 }]
                    }
                }
            ]
        }
    });
    assert_eq!(
        ParallaxForkRunner::classify_seed_bcs_rejection_reason(&smt_seed),
        "ok"
    );
    let raw = serde_json::to_vec(&smt_seed).unwrap();
    let bcs = ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(&raw)
        .expect("SMT seed with symbolic 'deepbook' package slug must encode to valid TransactionData::V1 BCS");
    assert!(ParallaxForkRunner::is_structural_transaction_data_v1(&bcs));
    assert!(bcs.len() > 64);
}
