//! PKG-20A Workboard & Adaptive Loop Regression Suite:
//! 1. Kùzu Fail-Closed (`IndexUnavailableFailClosed`, summary != full index)
//! 2. Pyth status/feed-ID/freshness propagation & placeholder rejection
//! 3. Movy `grpc_hydration_receipt.json` checkpoint + SHA-256 digest drift verification
//! 4. Adaptive invariant mutation ladder on `>= 2` zero-crash cycles + IPC persistence
//! 5. Active cross-protocol PTB synthesis + fail-closed `ContinuousFalsificationEngine` (`S0..S8`)

use std::path::Path;

use shadow_rust_controller::cross_protocol_correlator::{
    CorrelationSlice, RollingCrossProtocolWindow,
};
use shadow_rust_controller::dual_graph::AutoComboCandidate;
use shadow_rust_controller::invariant_synthesizer::{
    AdaptiveInvariantFamily, MarkovInvariantSynthesizer,
};
use shadow_rust_controller::kuzu_cache::{KuzuHintCache, KuzuReadOutcome};
use shadow_rust_controller::multi_protocol_aggregator::MultiProtocolAggregator;
use shadow_rust_controller::parallax_fork::ParallaxForkRunner;
use shadow_rust_controller::search_space_4d::ConcreteExecutionSeed4D;
use shadow_rust_controller::storage_router::{
    compute_grpc_hydration_digest_sha256, verify_grpc_hydration_receipt, GrpcHydrationReceipt,
    HydratedObjectDigestEntry, PythFeedTelemetry, StorageRouter, StorageRouterConfig,
};

fn unique_tmp_dir(label: &str) -> std::path::PathBuf {
    let ts = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let dir = std::env::temp_dir().join(format!(
        "shadow_pkg20_{}_{}_{}",
        label,
        std::process::id(),
        ts
    ));
    std::fs::create_dir_all(&dir).expect("create temp dir");
    dir
}

#[test]
fn test_pkg20_kuzu_fail_closed_withdrawn_and_missing_index() {
    let tmp = unique_tmp_dir("kuzu_fail_closed");
    let idx_path = tmp.join("kuzu_l2_w1_w10_index.json");
    let summary_path = tmp.join("kuzu_l2_summary.json");
    let status_path = tmp.join("movy_l0_l9_status.json");

    // Summary exists, but full index is missing -> strict lookup MUST fail closed (never empty OK!)
    std::fs::write(&summary_path, r#"{"total_nodes": 1234}"#).unwrap();
    let mut cache = KuzuHintCache::new(idx_path.clone());
    let missing_res = cache.lookup_index_strict_fail_closed("pool", "swap");
    assert_eq!(
        missing_res.outcome,
        KuzuReadOutcome::IndexUnavailableFailClosed
    );
    assert!(!missing_res.outcome.is_complete_index());
    assert!(missing_res
        .source_detail
        .contains("kuzu_full_index_missing"));

    // Status explicitly declares WITHDRAWN_FAIL_CLOSED -> lookup_w1_w10_hints MUST fail closed immediately
    std::fs::write(
        &status_path,
        r#"{"index_status": "WITHDRAWN_FAIL_CLOSED", "kuzu_index_complete": false}"#,
    )
    .unwrap();
    let router = StorageRouter::new(StorageRouterConfig {
        base_data_dir: tmp.clone(),
        sophia_db_path: tmp.join("sophia.db"),
        cognee_feedback_path: tmp.join("cognee.json"),
        ipc_dir: Some(tmp.clone()),
        isolated_mode: true,
        explicit_sophia_override: true,
        ..StorageRouterConfig::default()
    });
    let withdrawn_res = cache.lookup_w1_w10_hints(&router, "pool", "swap");
    assert_eq!(
        withdrawn_res.outcome,
        KuzuReadOutcome::IndexUnavailableFailClosed
    );
    assert!(withdrawn_res
        .source_detail
        .contains("kuzu_index_withdrawn_fail_closed"));

    // Complete index with COMPLETE status succeeds cleanly
    std::fs::write(
        &status_path,
        r#"{"index_status": "COMPLETE", "kuzu_index_complete": true}"#,
    )
    .unwrap();
    std::fs::write(
        &idx_path,
        r#"{
            "stats": {"index_complete": true, "query_pages_truncated": []},
            "by_target": {"pool::swap": ["W1:checked_shlw"]}
        }"#,
    )
    .unwrap();
    let ok_res = cache.lookup_index_strict_fail_closed("pool", "swap");
    assert_eq!(ok_res.outcome, KuzuReadOutcome::FreshIndex);
    assert!(ok_res.outcome.is_complete_index());
    assert_eq!(ok_res.hints, vec!["W1:checked_shlw".to_string()]);

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_pkg20_pyth_status_freshness_propagation_and_placeholder_rejection() {
    assert!(!PythFeedTelemetry::is_valid_signed_vaa_hex(
        "504e415501000000"
    ));
    assert!(!PythFeedTelemetry::is_valid_signed_vaa_hex(
        &"0".repeat(128)
    ));
    // Wormhole v1: version, guardian-set index, one 66-byte guardian signature,
    // then the 51-byte signed body (timestamp..consistency level).
    let mut wormhole = vec![0u8; 6 + 66 + 51];
    wormhole[0] = 1;
    wormhole[5] = 1;
    wormhole[6] = 7;
    let vaa_hex: String = wormhole.iter().map(|b| format!("{b:02x}")).collect();
    assert!(PythFeedTelemetry::is_valid_signed_vaa_hex(&vaa_hex));

    let auth_401 = PythFeedTelemetry {
        status: PythFeedTelemetry::STATUS_AUTH_REQUIRED_401.to_string(),
        feed_ids: vec![
            "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37".to_string(),
        ],
        freshness_epoch_ms: 0,
        checkpoint: 341_905_794,
        vaa_verified: false,
        hermes_ready_only: true,
        vaa_hex: None,
        observed_price_usd: None,
        onchain_object_id: None,
    };
    assert!(
        !auth_401.is_price_usable(),
        "AUTH_REQUIRED_401 must NEVER be treated as a usable price in UCB or planning"
    );

    let onchain_ok = PythFeedTelemetry {
        status: PythFeedTelemetry::STATUS_ONCHAIN_CP_341905794.to_string(),
        feed_ids: vec![
            "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37".to_string(),
        ],
        freshness_epoch_ms: 1_793_923_544_000,
        checkpoint: 341_905_794,
        vaa_verified: false,
        hermes_ready_only: false,
        vaa_hex: None,
        observed_price_usd: Some(1.0), // observed checkpoint-price fixture, never inferred from the VAA
        onchain_object_id: Some(
            "0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37".to_string(),
        ),
    };
    assert!(onchain_ok.is_price_usable());

    let tmp = unique_tmp_dir("pyth_ipc_prop");
    // Seed existing control JSON with banned 8-byte dummy VAA + AUTH_REQUIRED_401 cache
    std::fs::write(
        tmp.join("movy_control_suilend.json"),
        r#"{
            "pyth_vaa_prefix": "504e415501000000",
            "pyth_feed_telemetry": {
                "status": "AUTH_REQUIRED_401",
                "feed_ids": ["0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37"],
                "epoch_ms": 1793923544000,
                "vaa_verified": false,
                "hermes_ready_only": true
            }
        }"#,
    )
    .unwrap();
    let router = StorageRouter::new(StorageRouterConfig {
        base_data_dir: tmp.clone(),
        sophia_db_path: tmp.join("sophia.db"),
        cognee_feedback_path: tmp.join("cognee.json"),
        ipc_dir: Some(tmp.clone()),
        isolated_mode: true,
        explicit_sophia_override: true,
        ..StorageRouterConfig::default()
    });
    let seed = ConcreteExecutionSeed4D::new_canonical(
        "suilend",
        "lending_market",
        "borrow",
        "0xf95b06141ed4a174f239417323bde3f209b972cad59314132a47a5980f891a2d",
        341_905_794,
        1,
        0,
    );
    let written = router
        .write_movy_ipc_control_with_graph_weights(
            "suilend",
            &seed,
            "Movy_Fuzzer",
            0.7,
            0.5,
            0.0,
            &[],
            &[],
            0,
            0.0,
            &[],
            0.0,
        )
        .expect("write movy_control_suilend.json");
    let merged: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(&written).unwrap()).unwrap();
    assert!(
        merged.get("pyth_vaa_prefix").is_none(),
        "Banned 8-byte dummy VAA 504e415501000000 must be stripped from movy_control"
    );
    assert_eq!(
        merged["pyth_feed_status"].as_str(),
        Some("AUTH_REQUIRED_401")
    );
    assert_eq!(
        merged["pyth_freshness_epoch_ms"].as_u64(),
        Some(1_793_923_544_000)
    );
    assert_eq!(
        merged["pyth_feed_telemetry"]["vaa_verified"].as_bool(),
        Some(false)
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_pkg20_grpc_hydration_receipt_verification_and_drift_detection() {
    let tmp = unique_tmp_dir("hydration_receipt");

    // 1. Missing receipt -> explicit drift warning
    let miss = verify_grpc_hydration_receipt(&tmp, 341_905_794);
    assert!(!miss.present);
    assert!(miss
        .drift_warning
        .as_deref()
        .unwrap_or("")
        .contains("MISSING_GRPC_HYDRATION_RECEIPT"));

    // 2. Clean matching receipt at cp=341905794 with verified hydrated_objects preimage
    let good_objs = vec![HydratedObjectDigestEntry {
        object_id: "0x0000000000000000000000000000000000000000000000000000000000000006".to_string(),
        version: 341_905_794,
        digest: "ClockDigest341905794".to_string(),
    }];
    let good_digest =
        compute_grpc_hydration_digest_sha256(341_905_794, "http://127.0.0.1:9005", &good_objs);
    let good = GrpcHydrationReceipt {
        checkpoint: 341_905_794,
        rpc_url: "http://127.0.0.1:9005".to_string(),
        source_mode: "LOCAL_GRPC_HYDRATED".to_string(),
        hydrated_count: good_objs.len(),
        requested_count: good_objs.len(),
        hydration_digest_sha256: good_digest,
        timestamp_utc: "2026-11-22T10:30:00Z".to_string(),
        hydrated_objects: good_objs,
    };
    std::fs::write(
        tmp.join("grpc_hydration_receipt.json"),
        serde_json::to_string_pretty(&good).unwrap(),
    )
    .unwrap();
    let ok = verify_grpc_hydration_receipt(&tmp, 341_905_794);
    assert!(ok.present && ok.matched_checkpoint && ok.digest_valid);
    assert!(ok.drift_warning.is_none());

    // 3. Checkpoint drift + FALLBACK_GRAPHQL + zero digest -> explicit drift warnings
    let drifted = GrpcHydrationReceipt {
        checkpoint: 342_286_025,
        rpc_url: "http://127.0.0.1:9005".to_string(),
        source_mode: "FALLBACK_GRAPHQL".to_string(),
        hydrated_count: 0,
        requested_count: 14,
        hydration_digest_sha256: "0".repeat(64),
        timestamp_utc: "2026-11-22T10:31:00Z".to_string(),
        hydrated_objects: Vec::new(),
    };
    std::fs::write(
        tmp.join("grpc_hydration_receipt.json"),
        serde_json::to_string_pretty(&drifted).unwrap(),
    )
    .unwrap();
    let bad = verify_grpc_hydration_receipt(&tmp, 341_905_794);
    assert!(!bad.matched_checkpoint);
    assert!(!bad.digest_valid);
    let warn = bad.drift_warning.expect("must emit explicit drift warning");
    assert!(warn.contains("CHECKPOINT_DRIFT"));
    assert!(warn.contains("INVALID_HYDRATION_DIGEST"));
    assert!(warn.contains("NON_GRPC_SOURCE_MODE"));

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_pkg20_adaptive_zero_crash_invariant_mutation_ladder_and_ipc_writeback() {
    let mut synth = MarkovInvariantSynthesizer::with_knowledge_root(Path::new("."));

    let s1 = synth.observe_target_crash_cycle_and_mutate("cetus_clmm", 0);
    assert_eq!(s1.zero_crash_cycles, 1);
    assert_eq!(s1.oracle_mutation_generation, 0);
    assert_eq!(
        s1.active_family,
        AdaptiveInvariantFamily::ArithmeticRounding
    );

    // Cycle 2 with 0 crashes -> escalates to Oracle-Staleness (gen=1)
    let s2 = synth.observe_target_crash_cycle_and_mutate("cetus_clmm", 0);
    assert_eq!(s2.zero_crash_cycles, 2);
    assert_eq!(s2.oracle_mutation_generation, 1);
    assert_eq!(s2.active_family, AdaptiveInvariantFamily::OracleStaleness);

    // Cycles 3 & 4 -> escalates to Flash-Loan-Solvency (gen=2)
    let _ = synth.observe_target_crash_cycle_and_mutate("cetus_clmm", 0);
    let s4 = synth.observe_target_crash_cycle_and_mutate("cetus_clmm", 0);
    assert_eq!(s4.oracle_mutation_generation, 2);
    assert_eq!(s4.active_family, AdaptiveInvariantFamily::FlashLoanSolvency);

    // Cycles 5 & 6 -> escalates to Shared-Object-Version-Skew (gen=3)
    let _ = synth.observe_target_crash_cycle_and_mutate("cetus_clmm", 0);
    let s6 = synth.observe_target_crash_cycle_and_mutate("cetus_clmm", 0);
    assert_eq!(s6.oracle_mutation_generation, 3);
    assert_eq!(
        s6.active_family,
        AdaptiveInvariantFamily::SharedObjectVersionSkew
    );

    // Persist into movy_control_cetus_clmm.json
    let tmp = unique_tmp_dir("adaptive_mutation");
    let router = StorageRouter::new(StorageRouterConfig {
        base_data_dir: tmp.clone(),
        sophia_db_path: tmp.join("sophia.db"),
        cognee_feedback_path: tmp.join("cognee.json"),
        ipc_dir: Some(tmp.clone()),
        isolated_mode: true,
        explicit_sophia_override: true,
        ..StorageRouterConfig::default()
    });
    let ctrl_path = router
        .record_adaptive_invariant_mutation("cetus_clmm", &s6)
        .expect("record mutation");
    let ctrl_doc: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(&ctrl_path).unwrap()).unwrap();
    assert_eq!(ctrl_doc["oracle_mutation_generation"].as_u64(), Some(3));
    assert_eq!(
        ctrl_doc["mutated_invariant_family"].as_str(),
        Some("Shared-Object-Version-Skew")
    );
    assert!(ctrl_doc["invariants"].as_array().is_some_and(|arr| arr
        .iter()
        .any(|x| x["id"] == "M8_SHARED_OBJECT_VERSION_SKEW_UPGRADE")));

    // Real crash resets zero_crash_cycles without erasing productive family
    let s_hit = synth.observe_target_crash_cycle_and_mutate("cetus_clmm", 1);
    assert_eq!(s_hit.zero_crash_cycles, 0);
    assert_eq!(
        s_hit.active_family,
        AdaptiveInvariantFamily::SharedObjectVersionSkew
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_pkg20_cross_protocol_ptb_synthesis_and_continuous_falsification_fsm_fail_closed() {
    let tmp = unique_tmp_dir("cross_proto_ptb");
    let seeds_dir = tmp.join("seeds");

    // 1. Empty window + empty combos -> zero seeds emitted (strictly zero mock defaults!)
    let mut window = RollingCrossProtocolWindow::default();
    let empty_emit = MultiProtocolAggregator::synthesize_and_emit_cross_protocol_ptb_seeds(
        &window,
        &[],
        &seeds_dir,
        341_905_794,
    );
    assert!(empty_emit.is_empty());

    // 2. Real AutoCombo + 2-protocol window -> emits concrete cross_protocol_ptb_*.json with valid BCS
    window.record_slice(CorrelationSlice {
        checkpoint: 341_905_794,
        protocol: "cetus_clmm".to_string(),
        module_id: "pool::flash_swap".to_string(),
        parallax_report: None,
        prover_report: None,
        static_taint_warnings: vec![],
        shared_objects: vec![
            "0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab".to_string(),
        ],
        executed_cross_protocol_ptb: false,
        recorded_at_utc: "2026-11-22T10:30:00Z".to_string(),
    });
    let combos = vec![AutoComboCandidate {
        producer_id: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb::pool::flash_swap".to_string(),
        propagator_id: "0x81c408448d0d57b3e371ea94de1d40bf852784d3e225de1e74acab3e8395c18f::lending::borrow".to_string(),
        monetizer_id: "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809::pool::swap_exact_base_for_quote".to_string(),
        seed_evidence: vec!["W1:flash_swap".to_string()],
        priority_hint: 0.92,
    }];
    let emitted = MultiProtocolAggregator::synthesize_and_emit_cross_protocol_ptb_seeds(
        &window,
        &combos,
        &seeds_dir,
        341_905_794,
    );
    assert_eq!(emitted.len(), 1);
    assert!(emitted[0].bcs_ready);
    assert!(emitted[0].command_count >= 2);
    let seed_raw = std::fs::read_to_string(&emitted[0].file_path).unwrap();
    let seed_json: serde_json::Value = serde_json::from_str(&seed_raw).unwrap();
    assert_eq!(seed_json["fail_closed_e3"].as_bool(), Some(true));
    let bcs_hex = seed_json["tx_bcs_hex"]
        .as_str()
        .expect("tx_bcs_hex embedded");
    let bcs_bytes = ParallaxForkRunner::decode_hex_bytes(bcs_hex).expect("valid hex");
    assert!(ParallaxForkRunner::is_structural_transaction_data_v1(
        &bcs_bytes
    ));

    // 3. ContinuousFalsificationEngine FSM S0..S8 transitions (strictly fail-closed)
    let no_wit = MultiProtocolAggregator::evaluate_continuous_falsification_fsm(
        "JOB-1",
        "cetus",
        "pool::swap",
        false,
        false,
        false,
        false,
    );
    assert_eq!(no_wit.final_state, "S7_State_Cleaned_Negative_Cache");
    assert!(!no_wit.is_accepted_bounty);

    let e2_only = MultiProtocolAggregator::evaluate_continuous_falsification_fsm(
        "JOB-2",
        "cetus",
        "pool::swap",
        true,
        true,
        true,
        false,
    );
    assert_eq!(e2_only.final_state, "S6_Independent_Check_Scope_Gate");
    assert!(!e2_only.is_accepted_bounty);

    let e3_confirmed = MultiProtocolAggregator::evaluate_continuous_falsification_fsm(
        "JOB-3",
        "cetus",
        "pool::swap",
        true,
        true,
        true,
        true,
    );
    assert_eq!(e3_confirmed.final_state, "S8_Accepted_Bounty_Payout");
    assert!(e3_confirmed.is_accepted_bounty);
    assert_eq!(e3_confirmed.transitions_count, 7);

    let _ = std::fs::remove_dir_all(&tmp);
}
