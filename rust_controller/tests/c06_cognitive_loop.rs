//! C06 Operational Acceptance Integration Tests (Original-06: Erkenntnis / Ausfuehrung / Vertrauen & Graph-/Gedaechtnisvermittlung)
//!
//! Covers WP-COGNITIVE-E2E-CONTROLS (§31.9.2, §31.10 / C-ARGON-DIRECT-20261117-01) + WP-VM-MOVY-REF-RUN (54873116):
//! (a) Known property resolved deterministically via Graph/Recall + existing PropertySpec without unnecessary LLM re-synthesis
//!     (reproducible artifacts, bindings, and solver outputs for identical version/inputs).
//! (b) Targeted contradiction / semantic gap -> 6-field MinimalAiContextPacket (< 1,500 tokens, PUMA hygiene)
//!     + honest model availability/escalation check via `OpenClawSolBridge` (`ToolUnavailable`/`Offline`, zero fabricated reply).
//! (c) Graph / Version / Object context concretely alters `PropertySpec`, compiled artifacts, CLI inputs, and IPC control
//!     between two distinct missions (Cetus math overflow vs NAVI Pyth pull-oracle lag across original/mainnet Pyth IDs).
//! (d) Real backends (`ProverSmtRunner` / `VmExecutionBridge::run_solver_command` / `UnifiedFrameworkController` / `StorageRouter` /
//!     `shadow-rust-controller` `daemon` & `audit`), `argv`/version/input-digest/exit/timeout/malformed/`ToolUnavailable`/`Unexpressible`,
//!     `CALIBRATION_HARNESS` (`suilend_defensive_audit::vulnerable_borrow`, `checked_shlw`) vs patched negative control (`checked_shlw_safe`),
//!     Gate A..D, Non-Dry-Run `negative_cache=1` (`sophia_skipped=1`), SQLite/JSON/Delta persistence + cold restart selection shift.

use sha2::Digest;
use std::collections::HashMap;
use std::io::ErrorKind;
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use shadow_domain::load_domain_catalog_from_path;
use shadow_model_router::{
    verify_puma_context_hygiene, OpenClawSolBridge, SolConsultationRequest,
    PROFILE_SHADOW_FOUNDRY_SOL,
};
use shadow_rust_controller::cloud_sync::{CloudSyncClient, CloudSyncConfig};
use shadow_rust_controller::dual_graph::{AssertionStatus, DualGraphNode, DualGraphState};
use shadow_rust_controller::framework_adapters::UnifiedFrameworkController;
use shadow_rust_controller::generated_invariants::synthesize_dynamic_property_spec;
use shadow_rust_controller::property_spec::{
    ArtifactContext, CompilerStatus, PropertySpec, StateBinding, TransitionScope,
    TypedPredicateAst, SUI_MAINNET_PYTH_PACKAGE_ID, SUI_ORIGINAL_PYTH_PACKAGE_ID,
};
use shadow_rust_controller::prover_smt::{
    generate_bcs_seed_from_smt_model, ProverSmtConfig, ProverSmtRunner,
};
use shadow_rust_controller::result_schema::{
    apply_phi_anti_fp_filter, compute_two_witness_posterior, ExecutionStatus,
    FrameworkLogicTelemetry, GateAQuarantineReason, NormalizedExecutionResult, PropertyStatus,
    StrictGateVerdict,
};
use shadow_rust_controller::scheduler::{compute_measured_reward, Ucb1Bandit};
use shadow_rust_controller::search_planner::{MinimalAiContextPacket, SearchPlanner};
use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;
use shadow_rust_controller::storage_router::{DataPlaneMode, StorageRouter, StorageRouterConfig};
use shadow_rust_controller::trigger_engine::{TriggerEngine, TriggerType};
use shadow_rust_controller::validation_gate::{TargetIsolationVerdict, ValidationGate};
use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;

fn make_temp_dir(prefix: &str) -> PathBuf {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let dir = std::env::temp_dir().join(format!("{}_{}_{}", prefix, std::process::id(), nanos));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create isolated temp dir");
    dir
}

fn repo_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("rust_controller parent is repo root")
        .to_path_buf()
}

fn resolve_test_python() -> String {
    let root = repo_root();
    for rel in [
        ".venv/Scripts/python.exe",
        ".venv/bin/python3",
        ".venv/bin/python",
    ] {
        let cand = root.join(rel);
        if cand.is_file() {
            return cand.display().to_string();
        }
    }
    "python".to_string()
}

fn resolve_test_z3() -> String {
    let root = repo_root();
    for rel in [".venv/bin/z3.exe", ".venv/bin/z3", ".venv/Scripts/z3.exe"] {
        let cand = root.join(rel);
        if cand.is_file() {
            return cand.display().to_string();
        }
    }
    "z3".to_string()
}

fn isolated_router_config(base: &Path) -> StorageRouterConfig {
    let mem_dir = base.join("memory");
    std::fs::create_dir_all(&mem_dir).expect("create isolated memory dir");
    StorageRouterConfig {
        base_data_dir: base.to_path_buf(),
        bq_project: "shadow-511912".to_string(),
        bq_dataset: "shadow_asi_arch".to_string(),
        neo4j_bolt_url: "bolt://127.0.0.1:1".to_string(),
        neo4j_http_url: "http://127.0.0.1:1".to_string(),
        neo4j_user: "neo4j".to_string(),
        neo4j_password: "isolated-test-password".to_string(),
        kuzu_db_path: mem_dir.join("kuzu_db"),
        sophia_db_path: mem_dir.join("asi_arch_memory.db"),
        cognee_feedback_path: mem_dir.join("cognee_feedback.json"),
        graphnosis_gai_path: mem_dir.join("graphnosis.gai"),
        sync_delta_log_path: mem_dir.join("sync_delta_log.jsonl"),
        latest_bounties_path: mem_dir.join("latest_verified_bounties.json"),
        active_mode: DataPlaneMode::LocalKuzuOffline,
        ipc_dir: Some(mem_dir.join("shadow_ipc")),
        telemetry_dir: Some(mem_dir.join("telemetry")),
        explicit_sophia_override: true,
        isolated_mode: true,
    }
}

#[tokio::test]
async fn c06_a_b_c_d_graph_recall_escalation_context_diff_and_restart_shift() {
    let tmp = make_temp_dir("shadow_c06_full_loop");
    let root = repo_root();

    // =========================================================================
    // (a) Erkenntnis via Graph/Recall + existing PropertySpec WITHOUT LLM re-synthesis
    // =========================================================================
    let catalog_path = root.join("data/knowledge/advanced_domain_catalog.json");
    let patterns =
        load_domain_catalog_from_path(&catalog_path).expect("domain catalog must load cleanly");
    let dom_shlw = patterns
        .iter()
        .find(|p| p.pattern_id == "DOM-CETUS-SHLW-001")
        .expect("DOM-CETUS-SHLW-001 present");

    let cetus_digest = "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb";
    let mut graph = DualGraphState::new();
    graph.add_protocol_node(DualGraphNode {
        id: "pkg:cetus_clmm:v1".to_string(),
        label: "PackageVersion".to_string(),
        graph_plane: "PROTOCOL_GRAPH".to_string(),
        assertion_status: AssertionStatus::Extracted,
        source_ref: dom_shlw.pattern_id.clone(),
        observed_at: 1_794_938_000,
        package_digest: cetus_digest.to_string(),
        evidence_refs: vec![dom_shlw.pattern_id.clone()],
        properties: HashMap::from([("channel".to_string(), "Betrag".to_string())]),
    });
    graph.add_protocol_edge(
        "edge:cetus:contains_shlw",
        "pkg:cetus_clmm:v1",
        "cetus::clmm_math::checked_shlw",
        "CONTAINS_FN",
    );
    graph.add_protocol_edge(
        "edge:unrelated:navi",
        "pkg:navi_prime:v1",
        "navi::lending::borrow",
        "CONTAINS_FN",
    );

    let cfg = isolated_router_config(&tmp);
    let mut router = StorageRouter::new(cfg.clone());
    let ring_specs = router.load_all_dynamic_invariants_from_ring();
    assert!(!ring_specs.is_empty());

    let seed_cetus = ConcreteExecutionSeed4D::new_canonical(
        "Cetus_CLMM",
        "clmm_math",
        "checked_shlw",
        cetus_digest,
        341_905_794,
        0,
        1337,
    );
    let (t1, _t2, _t3) = SearchPlanner::partition_into_3tiers(&[seed_cetus.clone()]);
    assert_eq!(t1.len(), 1);

    // Deterministic recall + synthesis twice on identical version/inputs -> identical PropertySpec & CompiledArtifacts
    let (dyn_spec_1, dyn_art_1) = synthesize_dynamic_property_spec(&seed_cetus, None);
    let (dyn_spec_2, dyn_art_2) = synthesize_dynamic_property_spec(&seed_cetus, None);
    assert_eq!(dyn_spec_1.property_id, dyn_spec_2.property_id);
    assert_eq!(dyn_spec_1.observation, dyn_spec_2.observation);
    assert_eq!(dyn_art_1.sui_prover_msl_spec, dyn_art_2.sui_prover_msl_spec);
    assert_eq!(
        dyn_art_1.smtlib2_qf_bv256_theorem,
        dyn_art_2.smtlib2_qf_bv256_theorem
    );

    // Checked target validation + all 4 CompilerStatus variants
    let mut spec = PropertySpec::new(
        "C06_CETUS_CHECKED_SHLW",
        "Verify checked_shlw detects u256 left-shift overflow whenever (n >> 192) != 0",
        "((n >> 192) == 0) || aborts_with_overflow",
    );
    spec.target_versions = vec!["pkg:v1".to_string(), cetus_digest.to_string()];
    spec.transition_scope = TransitionScope::TransactionBlock;
    spec.source_refs = vec![dom_shlw.pattern_id.clone()];
    spec.state_bindings.insert(
        "pool_config".to_string(),
        StateBinding {
            object_id: "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f"
                .to_string(),
            object_type: "cetus_clmm::config::GlobalConfig".to_string(),
            is_shared: true,
            lock_contention_ms: 42.5,
            field_keys: vec!["liquidity".to_string()],
        },
    );
    spec.backend_support
        .insert("Z3_cvc5_SMT".to_string(), CompilerStatus::Supported);
    spec.backend_support.insert(
        "Movy_Fuzzer".to_string(),
        CompilerStatus::PartiallySupported,
    );
    spec.backend_support.insert(
        "Sui_Move_Prover".to_string(),
        CompilerStatus::RequiresAssumptions,
    );
    spec.backend_support
        .insert("Certora_cvlm".to_string(), CompilerStatus::Unexpressible);

    assert!(spec.compile_all_for_target_checked("").is_err());
    assert!(spec
        .compile_all_for_target_checked("clmm_math::checked_shlw")
        .is_err());
    assert!(spec
        .compile_all_for_target_checked(PropertySpec::PLACEHOLDER_TARGET_FUNCTION)
        .is_err());
    let checked_cetus = spec
        .compile_all_for_target_checked("cetus_clmm::clmm_math::checked_shlw")
        .expect("qualified Move target compiles");
    assert_eq!(
        checked_cetus.compiler_status,
        CompilerStatus::PartiallySupported
    );
    assert!(checked_cetus.movy_autonomous_oracle_code.is_empty());

    let ctx_cetus = ArtifactContext {
        target_function: "cetus_clmm::clmm_math::checked_shlw".to_string(),
        local_package: tmp.join("pkg_cetus").display().to_string(),
        rpc_endpoint: "http://127.0.0.1:9002".to_string(),
        checkpoint: seed_cetus.checkpoint,
        output_directory: tmp.join("out_cetus").display().to_string(),
        patched_source_build: false,
    };
    let typed_cetus = spec
        .compile_typed(
            TypedPredicateAst::M8BitShift256Overflow { shift_bits: 64 },
            &ctx_cetus,
        )
        .expect("typed M8BitShift256Overflow compiles");
    assert_eq!(
        typed_cetus.compiler_status,
        CompilerStatus::RequiresAssumptions
    );

    // =========================================================================
    // (c) Graph / Version / Object context concretely changes PropertySpec & framework inputs
    // =========================================================================
    let seed_navi_oracle = ConcreteExecutionSeed4D::new_canonical(
        "NAVI_Prime",
        "oracle_adapter",
        "check_pyth_price_lag",
        "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
        342_500_111,
        12,
        2048,
    );
    let mut spec_oracle_mainnet = PropertySpec::new(
        "C06_NAVI_PYTH_ORACLE_MAINNET",
        "Verify Pyth pull oracle staleness guard <= 15000ms",
        "clock_ms - publish_ms <= 15000",
    );
    spec_oracle_mainnet.target_versions = vec![SUI_MAINNET_PYTH_PACKAGE_ID.to_string()];
    let mut spec_oracle_legacy = spec_oracle_mainnet.clone();
    spec_oracle_legacy.property_id = "C06_NAVI_PYTH_ORACLE_LEGACY".to_string();
    spec_oracle_legacy.observation = format!(
        "clock_ms - publish_ms <= 15000 && pkg == {}",
        SUI_ORIGINAL_PYTH_PACKAGE_ID
    );

    let checked_oracle_mainnet = spec_oracle_mainnet
        .compile_all_for_target_checked("navi_prime::oracle_adapter::check_pyth_price_lag")
        .expect("oracle target compiles");
    let checked_oracle_legacy = spec_oracle_legacy
        .compile_all_for_target_checked("navi_prime::oracle_adapter::check_pyth_price_lag")
        .expect("legacy oracle target compiles");

    assert!(!checked_oracle_mainnet
        .movy_autonomous_oracle_code
        .is_empty());
    assert!(checked_oracle_mainnet
        .parallax_replay_payload
        .contains(SUI_MAINNET_PYTH_PACKAGE_ID));
    assert!(checked_oracle_legacy
        .parallax_replay_payload
        .contains(SUI_ORIGINAL_PYTH_PACKAGE_ID));
    assert_ne!(
        checked_oracle_mainnet.parallax_replay_payload,
        checked_cetus.parallax_replay_payload
    );

    let ctx_oracle = ArtifactContext {
        target_function: "navi_prime::oracle_adapter::check_pyth_price_lag".to_string(),
        local_package: tmp.join("pkg_navi").display().to_string(),
        rpc_endpoint: "http://127.0.0.1:9005".to_string(),
        checkpoint: seed_navi_oracle.checkpoint,
        output_directory: tmp.join("out_navi").display().to_string(),
        patched_source_build: true,
    };
    let typed_oracle = spec_oracle_mainnet
        .compile_typed(
            TypedPredicateAst::M1OracleLagWindow {
                max_staleness_secs: 15,
                max_conf_bps: 200,
            },
            &ctx_oracle,
        )
        .expect("typed M1OracleLagWindow compiles");

    assert_ne!(
        typed_cetus.smtlib2_qf_bv256_theorem,
        typed_oracle.smtlib2_qf_bv256_theorem
    );
    assert_ne!(
        typed_cetus.sui_prover_msl_spec,
        typed_oracle.sui_prover_msl_spec
    );
    assert_ne!(
        typed_cetus.movy_cartesian_cli_matrix,
        typed_oracle.movy_cartesian_cli_matrix
    );
    assert!(typed_oracle.movy_cartesian_cli_matrix[0].contains(&"--flash".to_string()));
    assert!(!typed_cetus.movy_cartesian_cli_matrix[0].contains(&"--flash".to_string()));

    // IPC control emitted by StorageRouter::write_movy_ipc_control differs concretely by mission seed
    router
        .write_movy_ipc_control(
            "cetus_clmm",
            &seed_cetus,
            "Movy_Fuzzer",
            1.10,
            1.20,
            0.0,
            &["cetus_clmm::clmm_math::checked_shlw/1000".to_string()],
            &["0x00010000000000000000".to_string()],
        )
        .expect("write cetus ipc control");
    router
        .write_movy_ipc_control(
            "navi_prime",
            &seed_navi_oracle,
            "Z3_cvc5_SMT",
            0.95,
            1.15,
            -0.15,
            &["navi_prime::oracle_adapter::check_pyth_price_lag/850".to_string()],
            &[],
        )
        .expect("write navi ipc control");
    let ipc_dir = router.effective_ipc_dir();
    let ipc_cetus = tokio::fs::read_to_string(ipc_dir.join("movy_control_cetus_clmm.json"))
        .await
        .unwrap();
    let ipc_navi = tokio::fs::read_to_string(ipc_dir.join("movy_control_navi_prime.json"))
        .await
        .unwrap();
    assert_ne!(ipc_cetus, ipc_navi);
    assert!(ipc_cetus.contains("cetus_clmm::clmm_math::checked_shlw/1000"));
    assert!(ipc_navi.contains("navi_prime::oracle_adapter::check_pyth_price_lag/850"));

    // =========================================================================
    // (b) Contradiction / Semantic Gap -> 6-Field MinimalAiContextPacket + Honest Escalation Check
    // =========================================================================
    let trigger_engine = TriggerEngine::default();
    let contra_evt = trigger_engine
        .check_contradiction(
            "cetus_clmm",
            "Z3_cvc5_SMT",
            "VIOLATION_CANDIDATE",
            "Sui_Move_Prover",
            "VERIFIED",
        )
        .expect("contradiction trigger must fire");
    assert_eq!(contra_evt.trigger_type, TriggerType::Contradiction);
    let gap_evt = trigger_engine
        .check_search_gap(
            "cetus_clmm",
            &["missing_tick_range_precondition".to_string()],
        )
        .expect("search gap trigger must fire");
    assert_eq!(gap_evt.trigger_type, TriggerType::SearchGap);

    let packet: MinimalAiContextPacket = trigger_engine.build_minimal_ai_context_packet(
        "RESOLVE_CONTRADICTION",
        "public fun checked_shlw(n: u256): (u256, bool) { let mask = 0xffffffffffffffff << 192; if (n > mask) { (0, true) } else { ((n << 64), false) } }",
        vec![
            "pkg:cetus_clmm:v1 -> CONTAINS_FN -> cetus::clmm_math::checked_shlw".to_string(),
            "cetus::pool::add_liquidity -> CALLS -> cetus::clmm_math::checked_shlw".to_string(),
        ],
        Some(spec.clone()),
        vec![
            "CONTRADICTION: Z3_BV256=SAT vs Sui_Move_Prover=VERIFIED".to_string(),
            "NEGATIVE_CACHE: vacuous_u64_precondition".to_string(),
        ],
        r#"{"type":"ValidationDecision","required":["assertion_status","assumptions"]}"#,
    );
    assert!(packet.is_within_token_budget());
    let packet_json = serde_json::to_string(&packet).expect("serialize MinimalAiContextPacket");
    assert!(verify_puma_context_hygiene(&packet_json, 1500));

    let sol_bridge =
        OpenClawSolBridge::with_custom_script(tmp.join("nonexistent_openclaw_mcp.ps1"));
    let sol_err = sol_bridge
        .consult_via_openclaw_mcp(&SolConsultationRequest {
            role: "shadow-coordinator".to_string(),
            profile: PROFILE_SHADOW_FOUNDRY_SOL.to_string(),
            prompt: packet_json,
            thread_id: None,
            max_tokens_approx: Some(1500),
        })
        .expect_err("missing MCP script must fail honestly without fabricated reply");
    assert!(
        sol_err.starts_with("ToolUnavailable:") || sol_err.starts_with("Offline:"),
        "unexpected error format: {}",
        sol_err
    );

    // =========================================================================
    // (d) Execution + Input Digest + BCS Seed + NormalizedExecutionResult vs Validation + Restart Shift
    // =========================================================================
    let mut bandit = Ucb1Bandit::default();
    let tracked_sel = bandit.select_arm_tracked();
    let initial_arm = tracked_sel.arm;

    let z3_bin = resolve_test_z3();
    let vuln_smt2 = "\
(set-logic QF_BV)
(declare-const n (_ BitVec 256))
(define-fun mask () (_ BitVec 256) (bvshl (_ bv18446744073709551615 256) (_ bv192 256)))
(define-fun reported_ov () Bool (bvugt n mask))
(define-fun expected_ov () Bool (not (= (bvlshr n (_ bv192 256)) (_ bv0 256))))
(assert (not (= reported_ov expected_ov)))
(check-sat)
(get-model)
";
    let smt2_path = tmp.join("checked_shlw_vuln.smt2");
    tokio::fs::write(&smt2_path, vuln_smt2)
        .await
        .expect("write vuln smt2");
    let input_digest = VmExecutionBridge::compute_file_sha256(&smt2_path);
    assert_ne!(input_digest, "unreadable_or_missing");

    let prover_argv = UnifiedFrameworkController::build_sui_prover_adapter_cmd(
        "sui-prover",
        "specs/checked_shlw.move",
        &["-t", "30"],
    );
    assert_eq!(
        prover_argv,
        vec![
            "sui-prover",
            "--path",
            "specs/checked_shlw.move",
            "-t",
            "30"
        ]
    );

    let prover_runner = ProverSmtRunner::new(ProverSmtConfig {
        z3_path: z3_bin.clone(),
        ..Default::default()
    });
    let prover_report = prover_runner
        .verify_spec("cetus_clmm::clmm_math::checked_shlw", vuln_smt2)
        .await
        .expect("real Z3 verify_spec must run");
    assert!(!prover_report.verification_passed);
    let model_stdout = prover_report
        .counterexample_trace
        .clone()
        .expect("SAT model stdout");
    assert!(model_stdout.contains("define-fun n"));

    let solver_res = VmExecutionBridge::run_solver_command(
        &z3_bin,
        &["-smt2"],
        &smt2_path,
        Duration::from_secs(15),
    )
    .await
    .expect("run_solver_command with Z3 must succeed");
    assert!(solver_res.is_sat);

    // Note: Z3 emits `#x...` hex literals parsed by `movy_adapter_smt::parse_qf_bv256_model`
    // (cvc5 emits `#b...` binary literals which `parse_bv256_literal` does not yet decode).
    let bcs_seed = generate_bcs_seed_from_smt_model(
        &typed_cetus.property_id,
        &solver_res.model_output,
        &tmp.join("smt_seeds"),
    )
    .unwrap_or_else(|e| {
        panic!(
            "generate 32-byte BCS seed failed: {e}; model_output={:?}",
            solver_res.model_output
        )
    });
    let bcs_bytes = tokio::fs::read(&bcs_seed.bcs_path).await.unwrap();
    assert!(!bcs_bytes.is_empty() && bcs_bytes.len() % 32 == 0);
    assert!(bcs_seed.bcs_hex.contains_key("n"));

    let mut exec_result = NormalizedExecutionResult::default();
    exec_result.job_id = "JOB-C06-SHLW-001".to_string();
    exec_result.property_id = typed_cetus.property_id.clone();
    exec_result.execution_status = ExecutionStatus::Completed;
    exec_result.property_status = PropertyStatus::ViolationCandidate;
    exec_result.evaluated_tool = "Z3_cvc5_SMT".to_string();
    exec_result.secondary_tool = "Movy_Fuzzer".to_string();
    exec_result.dual_tool_confirmation = true;
    exec_result.primary_solver_family = "Z3_BV256".to_string();
    exec_result.secondary_solver_family = "Movy_Concolic_VM".to_string();
    exec_result.target_protocol = "Cetus_CLMM".to_string();
    exec_result.target_module = "cetus_clmm::clmm_math::checked_shlw".to_string();
    exec_result.target_version = format!("cp_{}", seed_cetus.checkpoint);
    exec_result.package_digest = cetus_digest.to_string();
    exec_result.tool_version = "z3-5.3.1+movy-0.0.4".to_string();
    exec_result.evidence_refs = vec![input_digest.clone(), bcs_seed.bcs_path.clone()];
    exec_result.reproduction_ref = Some(bcs_seed.json_path.clone());
    exec_result.reproduced_on_fork = true;
    exec_result.capability_authorization_valid = true;
    exec_result.formal_invariant_violated = true;
    exec_result.delta_accum_usd = 500.0;
    exec_result.gas_cost_usd = 0.05;
    exec_result.p_bounty_score = compute_two_witness_posterior(0.25, 0.96, 0.01, 0.94, 0.02);
    exec_result.counterexample_witness = Some(serde_json::json!({
        "smt_model": model_stdout,
        "bcs_path": bcs_seed.bcs_path,
        "input_digest": input_digest,
    }));
    exec_result.telemetry = Some(FrameworkLogicTelemetry {
        paths_explored: 128,
        branches_inverted: 14,
        oracle_assertions_checked: 1,
        vacuous_requires_check: false,
        solver_family: "Z3_BV256".to_string(),
        hot_potato_paired: Some(true),
        entry_abort_rate: Some(0.02),
        boogie_vc_count: Some(1),
        cvlm_assert_hit_count: None,
    });

    assert_eq!(
        ValidationGate::new().evaluate_target(
            "external_frameworks/cetus/sources/clmm_math.move",
            cetus_digest,
            &exec_result.property_id,
            &exec_result.assumptions,
        ),
        TargetIsolationVerdict::ConfirmedExternalFramework
    );
    let gate_report = apply_phi_anti_fp_filter(&[exec_result.clone()], &[]);
    assert_eq!(gate_report.passed_verified_findings.len(), 1);
    let strict_decision = StrictGateVerdict::evaluate(
        None,
        exec_result.p_bounty_score,
        false,
        exec_result.delta_accum_usd,
        exec_result.gas_cost_usd,
    );
    assert!(strict_decision.overall_verified);

    let reward = compute_measured_reward(
        8000,
        64.0,
        true,
        solver_res.duration_ms.max(10),
        15_000,
        0.0,
    );
    assert!(bandit.update_tracked_reward(tracked_sel, reward));
    assert!(!bandit.update_tracked_reward(tracked_sel, reward));

    let cloud_sync = CloudSyncClient::new(CloudSyncConfig {
        dry_run: true,
        ..Default::default()
    });
    let write_status = router
        .write_verified_finding(&exec_result, &cloud_sync, None)
        .await
        .expect("isolated write_verified_finding must succeed");
    assert!(write_status.contains("delta_log"));
    assert!(router
        .dump_latest_verified_bounties(&gate_report.passed_verified_findings)
        .expect("dump_latest_verified_bounties")
        .is_file());

    let (ep_cnt, ev_cnt, _) = router
        .record_daemon_iteration_memory_and_graph_with_digest(
            "MISSION-C06-SHLW-001",
            &exec_result.property_id,
            &seed_cetus.target_protocol,
            &seed_cetus.target_module,
            &seed_cetus.target_function,
            seed_cetus.defect_triple_id,
            initial_arm.name(),
            "Z3_BV256",
            0.15,
            1.18,
            "WITNESS_REJECTED_FP",
            cetus_digest,
        )
        .await
        .expect("record_daemon_iteration_memory_and_graph_with_digest");
    assert!(ep_cnt >= 1 && ev_cnt >= 1);

    let cognee_summary = router
        .apply_cognee_feedback(
            "RUN-C06-001",
            initial_arm.name(),
            initial_arm.name(),
            "FALSIFIED_FALSE_POSITIVE",
            "REJECTED_RULE2_FORK_REPLAY: calibration probe feedback",
        )
        .await
        .expect("apply_cognee_feedback");
    assert!(cognee_summary.ucb1_penalty_delta < 0.0);

    // SQLite / JSON / Delta readback
    let py = resolve_test_python();
    let py_check = tokio::process::Command::new(&py)
        .args([
            "-c",
            "import json, sqlite3, sys; c=sqlite3.connect(sys.argv[1]); print(json.dumps({'ep': c.execute('SELECT COUNT(*) FROM sophia_episodes').fetchone()[0], 'ev': c.execute('SELECT COUNT(*) FROM cognee_telemetry_events').fetchone()[0]}))",
            &cfg.sophia_db_path.display().to_string(),
        ])
        .output()
        .await
        .expect("sqlite readback");
    assert!(py_check.status.success());
    let db_counts: serde_json::Value = serde_json::from_slice(&py_check.stdout).unwrap();
    assert!(db_counts["ep"].as_u64().unwrap_or(0) >= 1);
    assert!(db_counts["ev"].as_u64().unwrap_or(0) >= 1);
    assert!(tokio::fs::read_to_string(&cfg.sync_delta_log_path)
        .await
        .unwrap()
        .contains("JOB-C06-SHLW-001"));

    // Cold reload -> UCB1 selection shifts away from penalized initial arm
    let restarted_router = StorageRouter::new(cfg.clone());
    let persisted = restarted_router.load_persisted_feedback_state();
    assert!(persisted.sophia_episodes_loaded >= 1);
    assert!(!persisted.refuted_topologies.is_empty());

    let mut restarted_bandit = Ucb1Bandit::default();
    assert!(restarted_bandit.hydrate_from_persisted_feedback(&persisted) >= 1);
    assert!(restarted_bandit.sync_penalties_from_cognee_json(&cfg.cognee_feedback_path) >= 1);
    let (next_arm, _, _) =
        restarted_bandit.select_arm_contextual_scored("MATH_01_OVERFLOW_SHLW", true, false, true);
    assert_ne!(next_arm, initial_arm);

    // Upgrade delta marks old package edges STALE while leaving unrelated package edges Extracted
    assert_eq!(
        graph.apply_package_upgrade("pkg:cetus_clmm:v1", "pkg:cetus_clmm:v2"),
        1
    );
    assert_eq!(
        graph.protocol_edges[0].assertion_status,
        AssertionStatus::Stale
    );
    assert_eq!(
        graph.protocol_edges[1].assertion_status,
        AssertionStatus::Extracted
    );

    let _ = tokio::fs::remove_dir_all(&tmp).await;
}

#[tokio::test]
async fn c06_calibration_harness_vs_patched_negative_control_and_gate_a_to_d() {
    let tmp = make_temp_dir("shadow_c06_gates");
    let z3_bin = resolve_test_z3();

    let suilend_digest = "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf";
    let gate = ValidationGate::new();
    let calib_iso = gate.evaluate_target(
        "packages/suilend_defensive_audit/sources/suilend_isolated.move",
        suilend_digest,
        "SUILEND_VULNERABLE_BORROW",
        &[],
    );
    assert!(matches!(
        calib_iso,
        TargetIsolationVerdict::CalibrationOnly { .. }
    ));
    assert_ne!(calib_iso, TargetIsolationVerdict::ConfirmedMainnet);
    assert_eq!(
        VmExecutionBridge::classify_prover_spec_provenance(
            Path::new("packages/suilend_defensive_audit"),
            Path::new("packages/navi_prime_mock_specs"),
        ),
        "CALIBRATION_HARNESS"
    );

    let safe_smt2 = "\
(set-logic QF_BV)
(declare-const n (_ BitVec 256))
(define-fun safe_ov () Bool (not (= (bvlshr n (_ bv192 256)) (_ bv0 256))))
(define-fun true_ov () Bool (not (= ((_ extract 255 192) n) (_ bv0 64))))
(assert (not (= safe_ov true_ov)))
(check-sat)
";
    let prover = ProverSmtRunner::new(ProverSmtConfig {
        z3_path: z3_bin,
        ..Default::default()
    });
    let safe_rep = prover
        .verify_spec("navi_prime::lending_pool::checked_shlw_safe", safe_smt2)
        .await
        .expect("real Z3 verify_spec on patched reference");
    assert!(safe_rep.verification_passed);
    assert!(safe_rep.counterexample_trace.is_none());

    let mut safe_res = NormalizedExecutionResult::default();
    safe_res.job_id = "NEG-CTRL-SHLW-SAFE".to_string();
    safe_res.property_id = "CHECKED_SHLW_SAFE".to_string();
    safe_res.execution_status = ExecutionStatus::Completed;
    safe_res.property_status = PropertyStatus::NoViolationObserved;
    safe_res.evaluated_tool = "Z3_cvc5_SMT".to_string();
    safe_res.secondary_tool = "Movy_Fuzzer".to_string();
    safe_res.dual_tool_confirmation = true;
    safe_res.package_digest = suilend_digest.to_string();
    safe_res.evidence_refs = vec!["unsat_proof_sha256".to_string()];
    safe_res.capability_authorization_valid = true;
    safe_res.delta_accum_usd = 0.0;
    assert!(safe_res.explain_gate_verdict(false).is_err());

    // Calibration / Patched payout is $0.00 / held
    let calib_strict = StrictGateVerdict::evaluate(None, 0.96, false, 0.0, 0.0);
    assert!(
        !calib_strict.gate_c_passed
            && !calib_strict.economic_bounty_eligible
            && calib_strict.technical_verified
            && calib_strict.overall_verified
    );

    // Explicit Gate A..D accept & reject boundaries
    assert!(
        !StrictGateVerdict::evaluate(
            Some(GateAQuarantineReason::LocalInitSharedVersion9),
            0.97,
            false,
            500.0,
            0.05
        )
        .gate_a_passed
    );
    assert!(!StrictGateVerdict::evaluate(None, 0.91, false, 500.0, 0.05).gate_b_passed);
    assert!(
        StrictGateVerdict::evaluate(None, 0.97, true, 500.0, 0.05).gate_d_circuit_breaker_tripped
    );
    assert!(!StrictGateVerdict::evaluate(None, 0.97, false, 95.0, 10.0).gate_c_passed);
    assert!(StrictGateVerdict::evaluate(None, 0.96, false, 1500.0, 25.0).overall_verified);

    // Anti-FP Filter: Z3-echo & Circuit Breaker stall
    let mut base_cand = NormalizedExecutionResult::default();
    base_cand.job_id = "JOB-GATE-CAND-1".to_string();
    base_cand.property_id = "PROP_SOLVENCY".to_string();
    base_cand.execution_status = ExecutionStatus::Completed;
    base_cand.property_status = PropertyStatus::ViolationCandidate;
    base_cand.evaluated_tool = "Z3".to_string();
    base_cand.secondary_tool = "sui_move_prover".to_string();
    base_cand.dual_tool_confirmation = true;
    base_cand.reproduced_on_fork = true;
    base_cand.capability_authorization_valid = true;
    base_cand.formal_invariant_violated = true;
    base_cand.evidence_refs = vec!["ev1".to_string()];
    base_cand.package_digest = suilend_digest.to_string();
    base_cand.p_bounty_score = 0.95;
    base_cand.delta_accum_usd = 500.0;
    base_cand.gas_cost_usd = 0.05;
    base_cand.counterexample_witness = Some(serde_json::json!({"witness": 1}));

    assert!(base_cand
        .explain_gate_verdict(false)
        .unwrap_err()
        .contains("REJECTED_RULE1_Z3_SOLVER_ECHO"));

    let mut non_echo = base_cand.clone();
    non_echo.secondary_tool = "Movy_Fuzzer".to_string();
    assert!(non_echo.explain_gate_verdict(false).is_ok());

    let stalled_report = apply_phi_anti_fp_filter(&[non_echo.clone()], &[non_echo.job_id.clone()]);
    assert!(stalled_report.passed_verified_findings.is_empty());
    assert!(stalled_report.rejected_false_positives[0]
        .1
        .contains("REJECTED_RULE5_SOPHIA_NEGATIVE_CACHE"));

    let _ = tokio::fs::remove_dir_all(&tmp).await;
}

#[tokio::test]
async fn c06_errors_timeouts_missing_binary_and_unexpressible() {
    let tmp = make_temp_dir("shadow_c06_errors");
    let py = resolve_test_python();

    let cvlm_res = VmExecutionBridge::run_certora_cvlm(&tmp, None)
        .await
        .expect("missing cvlm returns structured ProcessRunResult");
    if cvlm_res.exit_code == 127 {
        assert!(cvlm_res.stderr.contains("ToolUnavailable"));
    }
    assert!(matches!(
        UnifiedFrameworkController::check_sui_prover_available("/__missing__/sui-prover"),
        Err(shadow_adapter_sui_prover::AdapterExecutionStatus::ToolUnavailable(_))
    ));
    let missing_runner = ProverSmtRunner::new(ProverSmtConfig {
        z3_path: "/__missing__/z3_nonexistent".to_string(),
        ..Default::default()
    });
    assert!(missing_runner
        .verify_spec("pkg::mod::fn", "(set-logic QF_BV)\n(check-sat)")
        .await
        .is_err());

    let dummy_smt = tmp.join("dummy.smt2");
    tokio::fs::write(&dummy_smt, "(check-sat)\n")
        .await
        .expect("write dummy smt");
    let timeout_err = VmExecutionBridge::run_solver_command(
        &py,
        &["-c", "import time; time.sleep(5)"],
        &dummy_smt,
        Duration::from_millis(60),
    )
    .await
    .unwrap_err();
    assert_eq!(timeout_err.kind(), ErrorKind::TimedOut);

    for snippet in [
        "print('unknown')",
        "print('sat\\nunsat')",
        "print('(error \"truncated\")')",
        "import sys; print('unsat'); sys.exit(2)",
    ] {
        let err = VmExecutionBridge::run_solver_command(
            &py,
            &["-c", snippet],
            &dummy_smt,
            Duration::from_secs(5),
        )
        .await
        .unwrap_err();
        assert_eq!(
            err.kind(),
            ErrorKind::InvalidData,
            "snippet failed: {}",
            snippet
        );
    }

    let mut spec = PropertySpec::new(
        "PROP_UNEXPR",
        "Unbounded cross-epoch cardinality property",
        "forall e: drain(e) == 0",
    );
    spec.backend_support
        .insert("Certora_cvlm".to_string(), CompilerStatus::Unexpressible);
    spec.backend_support.insert(
        "Sui_Move_Prover".to_string(),
        CompilerStatus::RequiresAssumptions,
    );
    assert_eq!(
        spec.backend_support.get("Certora_cvlm"),
        Some(&CompilerStatus::Unexpressible)
    );

    let mut unsupported_res = NormalizedExecutionResult::default();
    unsupported_res.job_id = "JOB-UNSUP-01".to_string();
    unsupported_res.property_id = "PROP_UNEXPR".to_string();
    unsupported_res.evaluated_tool = "Certora_cvlm".to_string();
    unsupported_res.target_module = "lending::borrow".to_string();
    unsupported_res.execution_status = ExecutionStatus::Unsupported;
    unsupported_res.property_status = PropertyStatus::Inconclusive;
    assert!(unsupported_res
        .explain_gate_verdict(false)
        .unwrap_err()
        .contains("REJECTED_RULE1_EXECUTION_INCOMPLETE"));

    let _ = tokio::fs::remove_dir_all(&tmp).await;
}

#[tokio::test]
async fn c06_non_dry_run_daemon_and_audit_sophia_negative_cache_skip_path() {
    let tmp = make_temp_dir("shadow_c06_daemon_sophia");
    let data_dir = tmp.join("data");
    let mem_dir = data_dir.join("memory");
    let pkg_dir = tmp.join("pkg");
    let src_dir = pkg_dir.join("sources");
    tokio::fs::create_dir_all(&mem_dir)
        .await
        .expect("create mem dir");
    tokio::fs::create_dir_all(&src_dir)
        .await
        .expect("create src dir");

    tokio::fs::write(
        pkg_dir.join("Move.toml"),
        "[package]\nname = \"c06_iso_pkg\"\nversion = \"0.0.1\"\n",
    )
    .await
    .expect("write Move.toml");
    tokio::fs::write(
        src_dir.join("market.move"),
        "module c06_iso_pkg::market {\n    public fun ping(x: u64): u64 { x }\n}\n",
    )
    .await
    .expect("write market.move");

    let digest_0 = "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb";
    let digest_1 = "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf";
    let missions_path = tmp.join("missions.json");
    tokio::fs::write(
        &missions_path,
        serde_json::json!([
            {
                "target_protocol": "Cetus",
                "target_module": "pool",
                "target_function": "swap",
                "package_digest": digest_0,
                "checkpoint": 341905794,
                "defect_triple_id": 0,
                "eval_space_id": 0
            },
            {
                "target_protocol": "Suilend",
                "target_module": "lending_market",
                "target_function": "borrow",
                "package_digest": digest_1,
                "checkpoint": 341905794,
                "defect_triple_id": 1,
                "eval_space_id": 1
            }
        ])
        .to_string(),
    )
    .await
    .expect("write missions.json");

    let mut th = sha2::Sha256::new();
    th.update(b"Cetus::pool::swap:DT_0000");
    let topo_hex_0 = format!("{:x}", th.finalize());
    let db_path = mem_dir.join("asi_arch_memory.db");
    let py = resolve_test_python();
    let seed_status = tokio::process::Command::new(&py)
        .args([
            "-c",
            r#"
import sqlite3, sys
dbp, topo, dig = sys.argv[1], sys.argv[2], sys.argv[3]
conn = sqlite3.connect(dbp)
conn.execute("""CREATE TABLE IF NOT EXISTS sophia_episodes (
    episode_id TEXT PRIMARY KEY,
    topology_hash TEXT,
    invariant_id TEXT,
    target_descriptor TEXT,
    verdict TEXT,
    confidence REAL,
    tokens_saved_estimate INTEGER,
    hit_count INTEGER,
    created_at TEXT,
    notes TEXT,
    cot_trajectory TEXT,
    negative_cache INTEGER
)""")
conn.execute("""CREATE TABLE IF NOT EXISTS cognee_telemetry_events (
    event_id TEXT PRIMARY KEY,
    exec_id TEXT,
    tool_name TEXT,
    solver_family TEXT,
    property_id TEXT,
    pattern_code TEXT,
    execution_status TEXT,
    property_status TEXT,
    is_false_positive INTEGER,
    harness_fix TEXT,
    created_at TEXT
)""")
conn.execute(
    "INSERT INTO sophia_episodes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
    ("EP-SEED-0", topo, "INV-CETUS-0", "Cetus::pool::swap [DT_0000]", "dead_end_refuted", 0.15, 240, 1, "2026-11-17T00:00:00Z", f"pkg_digest={dig}", "Movy_Fuzzer", 1),
)
# Give Mission 1 two prior CLEAN_EXECUTION episodes (negative_cache=0) so Mission 0 has higher raw score
# when dry_run bypasses negative_cache=1, while non-dry-run skips Mission 0 via sophia_skipped=1.
for idx in (1, 2):
    conn.execute(
        "INSERT INTO sophia_episodes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (f"EP-SEED-M1-{idx}", f"topo-m1-{idx}", f"INV-SUILEND-{idx}", "Suilend::lending_market::borrow [DT_0001]", "CLEAN_EXECUTION", 0.35, 240, 1, "2026-11-17T00:00:00Z", f"pkg_digest={dig}", "Z3_cvc5_SMT", 0),
    )
conn.commit()
conn.close()
"#,
            &db_path.display().to_string(),
            &topo_hex_0,
            digest_0,
        ])
        .status()
        .await
        .expect("seed isolated sophia db");
    assert!(seed_status.success());

    let bin = env!("CARGO_BIN_EXE_shadow-rust-controller");

    // 1. `daemon --dry-run`: confirms `if !dry_run` bypasses negative_cache=1 (`sophia_skipped=0`, picks `mission_idx=0`)
    let dry_out = tokio::process::Command::new(bin)
        .args([
            "--isolated",
            "--disable-neo4j",
            "--data-dir",
            &data_dir.display().to_string(),
            "--missions-file",
            &missions_path.display().to_string(),
            "daemon",
            "--mode",
            "edge",
            "--iterations",
            "1",
            "--poll-interval-secs",
            "0",
            "--package",
            &pkg_dir.display().to_string(),
            "--dry-run",
        ])
        .output()
        .await
        .expect("run shadow-rust-controller daemon --dry-run");
    let dry_stdout = String::from_utf8_lossy(&dry_out.stdout);
    assert!(
        dry_out.status.success(),
        "daemon --dry-run failed: stdout={}\nstderr={}",
        dry_stdout,
        String::from_utf8_lossy(&dry_out.stderr)
    );
    assert!(
        dry_stdout.contains("mission_idx=0") && dry_stdout.contains("sophia_skipped=0"),
        "expected dry_run to bypass negative_cache=1, got:\n{}",
        dry_stdout
    );

    // 2. Non-dry-run `daemon`: honors `negative_cache=1` (`sophia_skipped=1`), skips Mission 0, picks Mission 1, and records episode
    let live_out = tokio::process::Command::new(bin)
        .args([
            "--isolated",
            "--disable-neo4j",
            "--data-dir",
            &data_dir.display().to_string(),
            "--missions-file",
            &missions_path.display().to_string(),
            "daemon",
            "--mode",
            "edge",
            "--iterations",
            "1",
            "--poll-interval-secs",
            "0",
            "--package",
            &pkg_dir.display().to_string(),
        ])
        .output()
        .await
        .expect("run shadow-rust-controller daemon non-dry-run");
    let live_stdout = String::from_utf8_lossy(&live_out.stdout);
    assert!(
        live_out.status.success(),
        "daemon non-dry-run failed: stdout={}\nstderr={}",
        live_stdout,
        String::from_utf8_lossy(&live_out.stderr)
    );
    assert!(
        live_stdout.contains("sophia_skipped=1")
            && live_stdout.contains("mission_idx=1")
            && live_stdout.contains("Suilend::lending_market::borrow")
            && live_stdout.contains("Episode recorded (sophia_episodes="),
        "expected non-dry-run daemon to skip Mission 0 via negative_cache=1, got:\n{}",
        live_stdout
    );

    // 3. Real `audit --isolated --dry-run` entrypoint smoke check
    let audit_out = tokio::process::Command::new(bin)
        .args([
            "--isolated",
            "--disable-neo4j",
            "--data-dir",
            &data_dir.display().to_string(),
            "--missions-file",
            &missions_path.display().to_string(),
            "audit",
            "--mission-id",
            "MISSION-C06-AUDIT-CHECK",
            "--dry-run",
        ])
        .output()
        .await
        .expect("run shadow-rust-controller audit --dry-run");
    let audit_stdout = String::from_utf8_lossy(&audit_out.stdout);
    assert!(
        audit_out.status.success(),
        "audit failed: stdout={}\nstderr={}",
        audit_stdout,
        String::from_utf8_lossy(&audit_out.stderr)
    );
    assert!(audit_stdout.contains("Executing End-to-End Multi-Strategy Audit"));

    let _ = tokio::fs::remove_dir_all(&tmp).await;
}
