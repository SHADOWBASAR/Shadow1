//! PKG163-SDOA-R2-RUST-HARDENING focused negative regressions for the three
//! still-valid Rust findings of the final R2 review:
//!
//! #10  The extra closed-loop target-package-digest SQLite binding must use the
//!      StorageRouter's single serialized SQLite writer instead of opening a
//!      second per-call rusqlite connection with its own IMMEDIATE transaction.
//! #12  Economic cases must be derived from / checked against the replay
//!      measurement (reservoir / price / flow / extraction), not merely
//!      receipt-hashed: extracted_usd=10 vs reports=0 is rejected.
//! #19  Loading the cumulative Cognee writer state must preserve a legitimately
//!      decayed value such as -0.05 instead of re-deepening it to -0.15, while
//!      new insight deltas keep the documented [-0.40,-0.15] policy.
//!
//! Boundaries: 0 mainnet (only the :9002/:9006 local-fork pair), no fork /
//! network / daemon / database access, no reward emission, no production
//! activation. All reports/checkpoints are locally constructed fixtures for the
//! pure validation paths; the Cognee test uses an isolated temp directory.

use shadow_rust_controller::parallax_fork::{
    economic_sha256_hex, prepare_economic_live_binding,
    validate_economic_case_against_replay_measurement, DynamicFieldIsolationState,
    EconomicConservationCase, GrpcCheckpointData, ParallaxReplayReport,
    ProtocolReplayObservation, PARALLAX_SERVICE_INFO_FALLBACK_9006, PARALLAX_VM2_GRPC_ENDPOINT,
};
use shadow_rust_controller::storage_router::{StorageRouter, StorageRouterConfig};

const CKPT: u64 = 341_905_794;

const SOURCE: &[u8] = br#"module 0xr2::pool {
    public fun withdraw(amount: u64): u64 { amount }
}"#;

const BYTECODE: [u8; 8] = [0xa1, 0x1c, 0xeb, 0x0b, 0x06, 0x00, 0x00, 0x00];

fn unique_temp_dir(tag: &str) -> std::path::PathBuf {
    let root = std::env::temp_dir().join(format!(
        "pkg163_r2_rust_hardening_{tag}_{}_{}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or_default()
    ));
    std::fs::create_dir_all(&root).expect("temp root");
    root
}

fn live_report(endpoint: &str, ptb_sha256: &str, extraction: f64) -> ParallaxReplayReport {
    let status = format!(
        "replayed_candidate_ptb_via_tonic_grpc_no_net_extraction;has_concrete_candidate_ptb=true;grpc_status=OK;candidate_ptb_sha256={ptb_sha256}"
    );
    ParallaxReplayReport {
        mission_id: "pkg163-r2-hardening".to_string(),
        fork_snapshot_sha256: "cd".repeat(32),
        checkpoints_replayed: 1,
        protocols_evaluated: vec!["NAVI_Prime".to_string()],
        oracles_evaluated: vec!["Pyth".to_string()],
        simulated_oracle_lag_ms: 0,
        total_anomalous_extraction_usd: extraction,
        observations: vec![ProtocolReplayObservation {
            protocol: "NAVI_Prime".to_string(),
            checkpoint_seq: CKPT,
            oracle_price_usd: 1.0,
            spot_price_usd: 1.0,
            price_divergence_pct: 0.0,
            share_ratio_delta: 0.0,
            anomalous_dust_extracted: extraction,
            dynamic_field_check: DynamicFieldIsolationState {
                parent_object_id: "0xr2-shared-obj".to_string(),
                dynamic_field_count: 1,
                has_orphaned_keys: false,
                has_type_collision: false,
            },
            oracle_states: Vec::new(),
            invariant_passed: true,
        }],
        reproduced_on_fork: false,
        temporal_window: "live_grpc_window".to_string(),
        status,
        grpc_streaming_active: true,
        grpc_endpoint_used: endpoint.to_string(),
        timestamp: "2026-12-29T00:00:00+00:00".to_string(),
    }
}

fn checkpoint(endpoint: &str) -> GrpcCheckpointData {
    GrpcCheckpointData {
        sequence_number: CKPT,
        epoch: 99,
        checkpoint_digest: format!("r2-checkpoint-digest-{endpoint}"),
        timestamp_ms: 1_767_000_000_000,
        network_total_transactions: 7,
        transaction_digests: vec!["r2-transaction-digest".to_string()],
        end_of_epoch_data: None,
    }
}

/// One reservoir, price 1.0, priced flow -drawdown so flow and reservoir agree.
fn case(extraction: f64, drawdown: f64) -> EconomicConservationCase {
    EconomicConservationCase {
        case_id: "PKG163-R2-CASE".to_string(),
        caller_id: "0xr2-caller".to_string(),
        declared_reservoir_ids: vec!["reservoir".to_string()],
        after_reservoir_ids: vec!["reservoir".to_string()],
        reservoir_balances_before: vec![100.0],
        reservoir_balances_after: vec![100.0 - drawdown],
        price_vector: vec![1.0],
        flow_matrix: vec![vec![-drawdown]],
        extracted_usd: extraction,
        package_id: "0xr2-package".to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: String::new(),
        patch_control_digest: String::new(),
    }
}

// ---------------------------------------------------------------------------
// #12: economic cases must be measurement-derived, not merely receipt-hashed.
// ---------------------------------------------------------------------------

#[test]
fn economic_case_extraction_must_match_the_replay_measurement() {
    let fabricated = case(10.0, 10.0);
    let measured_zero = live_report(PARALLAX_VM2_GRPC_ENDPOINT, &"aa".repeat(32), 0.0);
    let error =
        validate_economic_case_against_replay_measurement(&fabricated, &measured_zero, "unpatched")
            .expect_err("extracted_usd=10 vs report 0 must be rejected");
    assert!(
        error.contains("does not match the replay-measured extraction"),
        "{error}"
    );

    let measured_ten = live_report(PARALLAX_VM2_GRPC_ENDPOINT, &"aa".repeat(32), 10.0);
    assert!(validate_economic_case_against_replay_measurement(
        &fabricated,
        &measured_ten,
        "unpatched"
    )
    .is_ok());
}

#[test]
fn replay_report_total_must_equal_its_observation_sum() {
    let consistent = case(10.0, 10.0);
    let mut report = live_report(PARALLAX_VM2_GRPC_ENDPOINT, &"aa".repeat(32), 10.0);
    report.total_anomalous_extraction_usd = 7.0;
    let error = validate_economic_case_against_replay_measurement(&consistent, &report, "unpatched")
        .expect_err("internally inconsistent report must be rejected");
    assert!(error.contains("internally inconsistent"), "{error}");
}

#[test]
fn economic_case_flow_must_match_its_reservoir_drawdown() {
    let consistent = case(10.0, 10.0);
    let report = live_report(PARALLAX_VM2_GRPC_ENDPOINT, &"aa".repeat(32), 10.0);
    assert!(validate_economic_case_against_replay_measurement(&consistent, &report, "unpatched").is_ok());

    let mut flow_mismatch = consistent.clone();
    flow_mismatch.flow_matrix = vec![vec![-4.0]];
    let error = validate_economic_case_against_replay_measurement(
        &flow_mismatch,
        &report,
        "unpatched",
    )
    .expect_err("flow/drawdown mismatch must be rejected");
    assert!(
        error.contains("price/flow does not match its reservoir drawdown"),
        "{error}"
    );
}

#[test]
fn prepare_rejects_a_case_whose_extraction_contradicts_the_replay_reports() {
    let ptb = b"r2-unsigned-transaction-data-v1";
    let patch = b"r2-patched-control-artifact";
    let ptb_digest = economic_sha256_hex(ptb);
    let patch_digest = economic_sha256_hex(patch);

    let mut unpatched = case(10.0, 4.0); // anomaly: drawdown 4 < extraction 10
    unpatched.ptb_input_digest = ptb_digest.clone();
    unpatched.patch_control_digest = patch_digest.clone();
    let mut patched = case(10.0, 10.0); // conserved
    patched.ptb_input_digest = ptb_digest.clone();
    patched.patch_control_digest = patch_digest.clone();

    // Both reports measured 0 while the cases claim 10: fabricated extraction.
    let fabricated = prepare_economic_live_binding(
        &unpatched,
        &patched,
        "pool",
        "withdraw",
        SOURCE,
        &BYTECODE,
        ptb,
        patch,
        &live_report(PARALLAX_VM2_GRPC_ENDPOINT, &ptb_digest, 0.0),
        &live_report(PARALLAX_SERVICE_INFO_FALLBACK_9006, &ptb_digest, 0.0),
        &checkpoint("9002"),
        &checkpoint("9006"),
    )
    .expect_err("fabricated extraction must not prepare a live binding");
    assert!(
        fabricated.contains("does not match the replay-measured extraction"),
        "{fabricated}"
    );

    // Consistent reports (measured 10) prepare cleanly.
    prepare_economic_live_binding(
        &unpatched,
        &patched,
        "pool",
        "withdraw",
        SOURCE,
        &BYTECODE,
        ptb,
        patch,
        &live_report(PARALLAX_VM2_GRPC_ENDPOINT, &ptb_digest, 10.0),
        &live_report(PARALLAX_SERVICE_INFO_FALLBACK_9006, &ptb_digest, 10.0),
        &checkpoint("9002"),
        &checkpoint("9006"),
    )
    .expect("consistent reports must prepare a live binding");
}

// ---------------------------------------------------------------------------
// #19: cumulative Cognee state keeps decayed values; deltas keep the policy.
// ---------------------------------------------------------------------------

#[test]
fn cognee_load_preserves_decayed_cumulative_values() {
    let tmp = unique_temp_dir("cognee_decay");
    std::fs::create_dir_all(tmp.join("memory")).expect("fixture memory dir");
    let feedback_path = tmp.join("memory/cognee_feedback.json");
    let feedback = serde_json::json!({
        "strategy_penalties": { "Movy_Fuzzer": -0.05 },
        "target_penalties": { "cetus::clmm::swap": -0.05, "deep_negative": -0.50 },
        "insights": [
            {"strategy_arm": "Movy_Fuzzer", "ucb1_penalty_delta": -0.40},
            {"strategy_arm": "legacy_only", "ucb1_penalty_delta": -0.20}
        ]
    });
    std::fs::write(&feedback_path, serde_json::to_vec_pretty(&feedback).unwrap())
        .expect("write isolated Cognee fixture");

    let router = StorageRouter::new(StorageRouterConfig {
        base_data_dir: tmp.clone(),
        sophia_db_path: tmp.join("memory/missing_asi_arch_memory.db"),
        cognee_feedback_path: feedback_path.clone(),
        ipc_dir: Some(tmp.clone()),
        telemetry_dir: Some(tmp.clone()),
        explicit_sophia_override: true,
        isolated_mode: true,
        ..StorageRouterConfig::default()
    });
    let state = router.load_persisted_feedback_state();

    // A legitimately decayed cumulative value in (-0.15, 0] is preserved, not
    // re-deepened to -0.15, and the historical insight delta is not re-applied.
    assert_eq!(state.arm_penalty_offsets["Movy_Fuzzer"], -0.05);
    assert_eq!(state.target_penalty_offsets["Movy_Fuzzer"], -0.05);
    assert_eq!(state.target_penalty_offsets["cetus::clmm::swap"], -0.05);
    // The documented -0.40 floor is still enforced on cumulative state.
    assert_eq!(state.target_penalty_offsets["deep_negative"], -0.40);
    // New insight deltas keep the documented [-0.40,-0.15] policy for keys the
    // cumulative maps do not cover (legacy files).
    assert_eq!(state.arm_penalty_offsets["legacy_only"], -0.20);
    assert_eq!(state.target_penalty_offsets["legacy_only"], -0.20);

    let _ = std::fs::remove_dir_all(tmp);
}

// ---------------------------------------------------------------------------
// #10: the binding routes through the single serialized SQLite writer.
// ---------------------------------------------------------------------------

#[test]
fn closed_loop_target_binding_uses_the_single_serialized_sqlite_writer() {
    let source = include_str!("../src/main.rs");
    let start = source
        .find("pub fn bind_closed_loop_receipt_target_package_digest(")
        .expect("binding helper present");
    let tail = &source[start..];
    let end = tail
        .find("\n}\n")
        .map(|offset| start + offset)
        .expect("binding helper end");
    let body = &source[start..end];
    assert!(
        body.contains("router.ipc_bus_exec_immediate("),
        "the binding must write through the router's single SQLite writer"
    );
    assert!(
        body.contains("router.ipc_bus_query("),
        "the binding must read back through the router's single SQLite writer"
    );
    assert!(
        !body.contains("rusqlite::Connection::open_with_flags"),
        "no second per-call rusqlite connection may remain in the binding"
    );
    assert!(
        !body.contains("transaction_with_behavior"),
        "no separate IMMEDIATE transaction may remain in the binding"
    );
    // The blocking-pool relocation and honest error contract stay intact.
    assert!(source.contains("let bind_result = tokio::task::spawn_blocking"));
    assert!(source.contains("[ClosedLoopReceipt][TARGET_BINDING_ERROR]"));
}
