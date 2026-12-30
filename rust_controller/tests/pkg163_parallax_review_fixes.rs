//! PKG163-PARALLAX-REVIEW-FIX negative regressions for the three still-valid
//! fresh review findings in rust_controller/src/parallax_fork.rs:
//!
//! 1. Non-finite P-invariant column aggregates and reservoir totals/drawdown
//!    are rejected BEFORE the invariant max and the accounting comparisons.
//!    Every entry is individually finite, but products/sums can still overflow
//!    to +inf/-inf or cancel to NaN; f64::max silently ignores NaN and every
//!    NaN comparison is false, which previously let a non-conserved column and
//!    unauthorized reservoir value creation pass as conserved.
//! 2. Economic observations (reservoir ids/balances, price vector, flow
//!    matrix, extracted USD) are bound to the live receipt identity via
//!    unpatched_observation_sha256 / patched_observation_sha256 inside
//!    EconomicLiveBinding and thereby the v3 receipt binding_sha256; identity
//!    fields alone (caller/package/checkpoint/PTB/control digests) are no
//!    longer sufficient.
//! 3. Replay reports bind to the EXACT verified PTB bytes/digest
//!    (candidate_ptb_sha256 recorded by the live replay path) instead of
//!    status labels; a report from changed PTB bytes, a legacy label-only
//!    report and a malformed digest claim all fail closed.
//!
//! Boundaries preserved: 0 mainnet (only the :9002/:9006 local fork pair),
//! patched-control pairing, E1/E2/E3 separation, no reward emission. No fork,
//! network, daemon, database or mainnet endpoint is touched: all reports and
//! checkpoints below are locally constructed fixtures for the pure binding
//! validation paths.

use shadow_rust_controller::parallax_fork::{
    economic_live_binding_sha256, economic_live_gate_b_provenance_sha256,
    economic_observation_sha256, economic_oracle_allowed_endpoints, economic_oracle_check_endpoint,
    economic_oracle_coupled_live_activation, economic_sha256_hex,
    load_economic_live_gate_b_receipt, prepare_economic_live_binding,
    verify_coupled_economic_conservation_live, verify_economic_conservation,
    DynamicFieldIsolationState, EconomicConservationCase, EconomicControlKind, EconomicLiveBinding,
    GrpcCheckpointData, ParallaxReplayReport, ProtocolReplayObservation,
    ECONOMIC_LIVE_GATE_B_RECEIPT_SCHEMA_VERSION, ECONOMIC_ORACLE_ACTIVATION_ENV,
    ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV, GATE_B_CONTROL_BINDING,
    PARALLAX_SERVICE_INFO_FALLBACK_9006, PARALLAX_VM2_GRPC_ENDPOINT,
};

const CKPT: u64 = 341_905_794;

const SOURCE: &[u8] = br#"module 0xreview::pool {
    public fun withdraw(amount: u64): u64 { amount }
}"#;

const BYTECODE: [u8; 8] = [0xa1, 0x1c, 0xeb, 0x0b, 0x06, 0x00, 0x00, 0x00];

fn base_case() -> EconomicConservationCase {
    EconomicConservationCase {
        case_id: "PKG163-PARALLAX-REVIEW".to_string(),
        caller_id: "0xreview-caller".to_string(),
        declared_reservoir_ids: vec!["reservoir".to_string()],
        after_reservoir_ids: vec!["reservoir".to_string()],
        reservoir_balances_before: vec![100.0],
        reservoir_balances_after: vec![90.0],
        price_vector: vec![1.0],
        flow_matrix: vec![vec![-10.0]],
        extracted_usd: 10.0,
        package_id: "0xreview-package".to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: "aa".repeat(32),
        patch_control_digest: "bb".repeat(32),
    }
}

fn review_cases(ptb: &[u8], patch: &[u8]) -> (EconomicConservationCase, EconomicConservationCase) {
    let ptb_digest = economic_sha256_hex(ptb);
    let patch_digest = economic_sha256_hex(patch);
    // Unpatched control: NOT conserved (extraction 10 exceeds drawdown 4).
    let mut unpatched = base_case();
    unpatched.ptb_input_digest = ptb_digest.clone();
    unpatched.patch_control_digest = patch_digest.clone();
    unpatched.reservoir_balances_after = vec![96.0];
    unpatched.flow_matrix = vec![vec![-4.0]];
    // Patched control: conserved (drawdown 10 covers extraction 10).
    let mut patched = unpatched.clone();
    patched.reservoir_balances_after = vec![90.0];
    patched.flow_matrix = vec![vec![-10.0]];
    (unpatched, patched)
}

fn live_report(endpoint: &str, ptb_sha256: Option<&str>) -> ParallaxReplayReport {
    let mut status = "replayed_candidate_ptb_via_tonic_grpc_no_net_extraction;has_concrete_candidate_ptb=true;grpc_status=OK".to_string();
    if let Some(digest) = ptb_sha256 {
        status.push_str(&format!(";candidate_ptb_sha256={digest}"));
    }
    ParallaxReplayReport {
        mission_id: "pkg163-parallax-review-fix".to_string(),
        fork_snapshot_sha256: "cd".repeat(32),
        checkpoints_replayed: 1,
        protocols_evaluated: vec!["NAVI_Prime".to_string()],
        oracles_evaluated: vec!["Pyth".to_string()],
        simulated_oracle_lag_ms: 0,
        // PKG163-R2-REVIEW-FIX (#12): the reports must MEASURE the extraction
        // the cases claim (10 USD); the former 0.0 contradicted the cases and
        // is now correctly rejected by the measurement-consistency check.
        total_anomalous_extraction_usd: 10.0,
        observations: vec![ProtocolReplayObservation {
            protocol: "NAVI_Prime".to_string(),
            checkpoint_seq: CKPT,
            oracle_price_usd: 1.0,
            spot_price_usd: 1.0,
            price_divergence_pct: 0.0,
            share_ratio_delta: 0.0,
            anomalous_dust_extracted: 10.0,
            dynamic_field_check: DynamicFieldIsolationState {
                parent_object_id: "0xreview-shared-obj".to_string(),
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

fn review_checkpoint(endpoint: &str) -> GrpcCheckpointData {
    GrpcCheckpointData {
        sequence_number: CKPT,
        epoch: 99,
        checkpoint_digest: format!("review-checkpoint-digest-{endpoint}"),
        timestamp_ms: 1_767_000_000_000,
        network_total_transactions: 7,
        transaction_digests: vec!["review-transaction-digest".to_string()],
        end_of_epoch_data: None,
    }
}

fn prepared_review_binding(
    ptb: &[u8],
    patch: &[u8],
) -> (
    EconomicLiveBinding,
    EconomicConservationCase,
    EconomicConservationCase,
) {
    let (unpatched, patched) = review_cases(ptb, patch);
    let ptb_digest = economic_sha256_hex(ptb);
    let binding = prepare_economic_live_binding(
        &unpatched,
        &patched,
        "pool",
        "withdraw",
        SOURCE,
        &BYTECODE,
        ptb,
        patch,
        &live_report(PARALLAX_VM2_GRPC_ENDPOINT, Some(&ptb_digest)),
        &live_report(PARALLAX_SERVICE_INFO_FALLBACK_9006, Some(&ptb_digest)),
        &review_checkpoint("9002"),
        &review_checkpoint("9006"),
    )
    .expect("prepare the review binding from exact artifacts");
    (binding, unpatched, patched)
}

fn write_v3_receipt(binding: &EconomicLiveBinding, root: &std::path::Path) -> std::path::PathBuf {
    let issued_at = "2026-12-29T00:00:00+00:00";
    let provenance = economic_live_gate_b_provenance_sha256(
        binding,
        "56d5a0b3",
        &"77".repeat(32),
        "shadow-gate-b-issuer",
        issued_at,
    )
    .expect("receipt provenance");
    let receipt = serde_json::json!({
        "schema_version": ECONOMIC_LIVE_GATE_B_RECEIPT_SCHEMA_VERSION,
        "gate": "B",
        "passed": true,
        "issued_at": issued_at,
        "binding_sha256": economic_live_binding_sha256(binding).expect("binding hash"),
        "control": GATE_B_CONTROL_BINDING,
        "revision": "56d5a0b3",
        "witness": "77".repeat(32),
        "issuer": "shadow-gate-b-issuer",
        "provenance_sha256": provenance,
    });
    let dir = root.join(format!(
        "pkg163_review_receipt_{}_{}",
        std::process::id(),
        binding.source_sha256
    ));
    std::fs::create_dir_all(&dir).expect("receipt dir");
    let path = dir.join("gate_b_economic_live_v3.json");
    std::fs::write(
        &path,
        serde_json::to_string_pretty(&receipt).expect("receipt json"),
    )
    .expect("write receipt");
    path
}

fn temp_root(tag: &str) -> std::path::PathBuf {
    let root = std::env::temp_dir().join(format!(
        "pkg163_parallax_review_{tag}_{}_{}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or_default()
    ));
    std::fs::create_dir_all(&root).expect("temp root");
    root
}

#[test]
fn non_finite_p_invariant_column_aggregates_are_rejected_before_the_max() {
    // Entries are individually finite, but the y^T C column aggregate
    // overflows and cancels: 1e308 * 1e308 = +inf and +inf + (-inf) = NaN.
    // f64::max ignores NaN, so without the fix the invariant silently held
    // at NEG_INFINITY and the non-conserved column was never compared.
    let mut nan_column = base_case();
    nan_column.price_vector = vec![1e308, 1e308];
    nan_column.flow_matrix = vec![vec![1e308], vec![-1e308]];
    assert!(nan_column
        .price_vector
        .iter()
        .chain(nan_column.flow_matrix.iter().flatten())
        .all(|v| v.is_finite()));
    let error = verify_economic_conservation(
        &nan_column,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true,
    )
    .expect_err("NaN y^T C column aggregate must fail closed");
    assert!(error.contains("P-invariant column 0"), "{error}");
    assert!(error.contains("finite"), "{error}");

    let mut inf_column = base_case();
    inf_column.price_vector = vec![f64::MAX];
    inf_column.flow_matrix = vec![vec![f64::MAX]];
    let error = verify_economic_conservation(
        &inf_column,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true,
    )
    .expect_err("+inf y^T C column aggregate must fail closed");
    assert!(error.contains("P-invariant column 0"), "{error}");
}

#[test]
fn non_finite_reservoir_totals_are_rejected_before_the_drawdown_comparisons() {
    // Two individually finite balances whose sums overflow to +inf: the
    // drawdown becomes inf - inf = NaN and both accounting comparisons would
    // be silently false, accepting unauthorized value creation.
    let mut case = base_case();
    case.declared_reservoir_ids = vec!["r1".to_string(), "r2".to_string()];
    case.after_reservoir_ids = vec!["r1".to_string(), "r2".to_string()];
    case.reservoir_balances_before = vec![f64::MAX, f64::MAX];
    case.reservoir_balances_after = vec![f64::MAX, f64::MAX];
    // Keep the P-invariant clean so the reservoir guard is what fires.
    case.price_vector = vec![1.0];
    case.flow_matrix = vec![vec![0.0]];
    assert!(case
        .reservoir_balances_before
        .iter()
        .chain(case.reservoir_balances_after.iter())
        .all(|b| b.is_finite()));
    let error = verify_economic_conservation(
        &case,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true,
    )
    .expect_err("non-finite reservoir totals must fail closed");
    assert!(error.contains("reservoir totals must be finite"), "{error}");

    // Asymmetric variant: finite 'before' total, overflowing 'after' total.
    let mut asymmetric = case.clone();
    asymmetric.reservoir_balances_before = vec![1.0, 1.0];
    asymmetric.reservoir_balances_after = vec![f64::MAX, f64::MAX];
    let error = verify_economic_conservation(
        &asymmetric,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true,
    )
    .expect_err("overflowing 'after' reservoir total must fail closed");
    assert!(error.contains("reservoir totals must be finite"), "{error}");
}

#[test]
fn finite_conserved_case_still_verifies_after_the_new_guards() {
    let case = base_case();
    let verdict = verify_economic_conservation(
        &case,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true,
    )
    .expect("finite conserved case still verifies");
    assert!(verdict.invariant_yt_c_max.is_finite());
    assert!(verdict.reservoir_drawdown.is_finite());
    assert!(verdict.conserved);
    assert!(!verdict.mainnet_touched);
}

#[test]
fn report_accessor_parses_only_exact_hex64_digest_claims() {
    let mut report = live_report(PARALLAX_VM2_GRPC_ENDPOINT, None);
    assert!(report.candidate_ptb_sha256().is_none());
    let digest = economic_sha256_hex(b"accessor-check");
    report
        .status
        .push_str(&format!(";candidate_ptb_sha256={digest}"));
    assert_eq!(report.candidate_ptb_sha256(), Some(digest.as_str()));
    // Malformed digest claims never validate as a PTB binding.
    let unbound = live_report(PARALLAX_VM2_GRPC_ENDPOINT, Some("NOT_A_HEX_DIGEST"));
    assert!(unbound.candidate_ptb_sha256().is_none());
}

#[test]
fn economic_observations_are_bound_to_the_live_receipt_identity() {
    let ptb = b"review-unsigned-transaction-data-v1";
    let patch = b"review-patched-control-artifact";
    let (binding, unpatched, patched) = prepared_review_binding(ptb, patch);
    assert!(binding
        .validate_case_for_control(&unpatched, EconomicControlKind::Unpatched9002)
        .is_ok());
    assert!(binding
        .validate_case_for_control(&patched, EconomicControlKind::PatchedControl9006)
        .is_ok());

    // Swap ONLY the economic observation content; every identity field
    // (caller, package, checkpoint, PTB and control digests) stays identical.
    let mut swapped = unpatched.clone();
    swapped.reservoir_balances_after = vec![50.0];
    swapped.flow_matrix = vec![vec![-50.0]];
    assert_eq!(swapped.ptb_input_digest, unpatched.ptb_input_digest);
    assert_eq!(swapped.package_id, unpatched.package_id);
    let error = binding
        .validate_case_for_control(&swapped, EconomicControlKind::Unpatched9002)
        .expect_err("swapped observations must not validate against the receipt");
    assert!(
        error.contains("receipt-bound observation identity"),
        "{error}"
    );

    // The observation digest changes, so a rebuilt binding is a DIFFERENT
    // receipt identity: a v3 receipt issued for the original observations
    // cannot cover the swapped content (wrong receipt).
    assert_ne!(
        economic_observation_sha256(&unpatched).unwrap(),
        economic_observation_sha256(&swapped).unwrap()
    );
    let ptb_digest = economic_sha256_hex(ptb);
    let rebuilt = prepare_economic_live_binding(
        &swapped,
        &patched,
        "pool",
        "withdraw",
        SOURCE,
        &BYTECODE,
        ptb,
        patch,
        &live_report(PARALLAX_VM2_GRPC_ENDPOINT, Some(&ptb_digest)),
        &live_report(PARALLAX_SERVICE_INFO_FALLBACK_9006, Some(&ptb_digest)),
        &review_checkpoint("9002"),
        &review_checkpoint("9006"),
    )
    .expect("rebuild the binding for the swapped observations");
    assert_ne!(
        economic_live_binding_sha256(&binding).unwrap(),
        economic_live_binding_sha256(&rebuilt).unwrap()
    );
    let root = temp_root("obs");
    let receipt = write_v3_receipt(&binding, &root);
    let error = load_economic_live_gate_b_receipt(receipt.to_str().unwrap(), &rebuilt)
        .expect_err("receipt for the original observations must be rejected");
    assert!(error.contains("binding mismatch"), "{error}");
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn wrong_or_tampered_v3_receipts_fail_closed() {
    let ptb = b"review-unsigned-transaction-data-v1";
    let patch = b"review-patched-control-artifact";
    let (binding, _, _) = prepared_review_binding(ptb, patch);
    let root = temp_root("receipt");
    let receipt = write_v3_receipt(&binding, &root);
    assert!(load_economic_live_gate_b_receipt(receipt.to_str().unwrap(), &binding).is_ok());

    // Tampered witness with the stale provenance digest: rejected.
    let tampered: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(&receipt).expect("read receipt"))
            .expect("parse receipt");
    let mut tampered = tampered;
    tampered["witness"] = serde_json::json!("88".repeat(32));
    let tampered_path = receipt.with_file_name("tampered.json");
    std::fs::write(
        &tampered_path,
        serde_json::to_string_pretty(&tampered).expect("serialize tampered receipt"),
    )
    .expect("write tampered receipt");
    let error = load_economic_live_gate_b_receipt(tampered_path.to_str().unwrap(), &binding)
        .expect_err("tampered witness must fail closed");
    assert!(error.contains("provenance_sha256 mismatch"), "{error}");

    // A v2-style receipt is not a v3 live receipt.
    let v2_path = receipt.with_file_name("v2.json");
    std::fs::write(
        &v2_path,
        serde_json::json!({
            "schema_version": "gate_b_v2",
            "gate": "B",
            "passed": true,
            "issued_at": "2026-12-29T00:00:00+00:00"
        })
        .to_string(),
    )
    .expect("write v2 receipt");
    let error = load_economic_live_gate_b_receipt(v2_path.to_str().unwrap(), &binding)
        .expect_err("v2 receipt must not activate the live path");
    assert!(error.contains("exactly the v3 binding keys"), "{error}");

    // Non-RFC-3339 issued_at with an otherwise valid structure: rejected.
    let bad_time: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(&receipt).expect("read receipt again"))
            .expect("parse receipt again");
    let mut bad_time = bad_time;
    bad_time["issued_at"] = serde_json::json!("not-a-timestamp");
    let bad_time_path = receipt.with_file_name("bad_time.json");
    std::fs::write(
        &bad_time_path,
        serde_json::to_string_pretty(&bad_time).expect("serialize bad-time receipt"),
    )
    .expect("write bad-time receipt");
    let error = load_economic_live_gate_b_receipt(bad_time_path.to_str().unwrap(), &binding)
        .expect_err("invalid issued_at must fail closed");
    assert!(error.contains("issued_at"), "{error}");

    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn replay_reports_must_bind_to_the_exact_verified_ptb_bytes() {
    let ptb_b = b"review-unsigned-CHANGED-transaction-data-v1";
    let patch = b"review-patched-control-artifact";
    let (unpatched, patched) = review_cases(ptb_b, patch);
    let ptb_b_digest = economic_sha256_hex(ptb_b);
    let ptb_a_digest = economic_sha256_hex(b"review-unsigned-transaction-data-v1");

    // Report replayed different PTB bytes than the supplied/case-bound ones.
    let error = prepare_economic_live_binding(
        &unpatched,
        &patched,
        "pool",
        "withdraw",
        SOURCE,
        &BYTECODE,
        ptb_b,
        patch,
        &live_report(PARALLAX_VM2_GRPC_ENDPOINT, Some(&ptb_a_digest)),
        &live_report(PARALLAX_SERVICE_INFO_FALLBACK_9006, Some(&ptb_b_digest)),
        &review_checkpoint("9002"),
        &review_checkpoint("9006"),
    )
    .expect_err("report bound to different PTB bytes must fail closed");
    assert!(
        error.contains("not bound to the exact verified PTB bytes"),
        "{error}"
    );
    assert!(
        error.contains("status labels are not PTB identity"),
        "{error}"
    );

    // Legacy label-only live report (no candidate_ptb_sha256 at all).
    let error = prepare_economic_live_binding(
        &unpatched,
        &patched,
        "pool",
        "withdraw",
        SOURCE,
        &BYTECODE,
        ptb_b,
        patch,
        &live_report(PARALLAX_VM2_GRPC_ENDPOINT, None),
        &live_report(PARALLAX_SERVICE_INFO_FALLBACK_9006, Some(&ptb_b_digest)),
        &review_checkpoint("9002"),
        &review_checkpoint("9006"),
    )
    .expect_err("label-only report must fail closed");
    assert!(
        error.contains("not bound to the exact verified PTB bytes"),
        "{error}"
    );

    // Malformed digest claim (not 64 lowercase hex) counts as unbound.
    let mut malformed = live_report(PARALLAX_VM2_GRPC_ENDPOINT, None);
    malformed
        .status
        .push_str(";candidate_ptb_sha256=NOT_A_VALID_HEX_DIGEST");
    let error = prepare_economic_live_binding(
        &unpatched,
        &patched,
        "pool",
        "withdraw",
        SOURCE,
        &BYTECODE,
        ptb_b,
        patch,
        &malformed,
        &live_report(PARALLAX_SERVICE_INFO_FALLBACK_9006, Some(&ptb_b_digest)),
        &review_checkpoint("9002"),
        &review_checkpoint("9006"),
    )
    .expect_err("malformed digest claim must fail closed");
    assert!(
        error.contains("not bound to the exact verified PTB bytes"),
        "{error}"
    );

    // Positive control: reports bound to the exact PTB bytes prepare cleanly.
    let binding = prepare_economic_live_binding(
        &unpatched,
        &patched,
        "pool",
        "withdraw",
        SOURCE,
        &BYTECODE,
        ptb_b,
        patch,
        &live_report(PARALLAX_VM2_GRPC_ENDPOINT, Some(&ptb_b_digest)),
        &live_report(PARALLAX_SERVICE_INFO_FALLBACK_9006, Some(&ptb_b_digest)),
        &review_checkpoint("9002"),
        &review_checkpoint("9006"),
    )
    .expect("exact PTB binding prepares");
    assert_eq!(binding.ptb_input_digest, ptb_b_digest);
}

#[test]
fn coupled_live_verification_requires_exact_observations_and_a_matching_receipt() {
    let ptb = b"review-unsigned-transaction-data-v1";
    let patch = b"review-patched-control-artifact";
    let (binding, unpatched, patched) = prepared_review_binding(ptb, patch);
    let root = temp_root("coupled");
    let receipt = write_v3_receipt(&binding, &root);

    // Without the explicit env flag the coupled-live gate stays OFF even with
    // a valid v3 receipt (fail-closed before Gate-B).
    std::env::remove_var(ECONOMIC_ORACLE_ACTIVATION_ENV);
    std::env::set_var(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV, &receipt);
    let error = verify_coupled_economic_conservation_live(&unpatched, &patched, &binding)
        .expect_err("activation without the env flag must fail closed");
    assert!(error.contains("env flag is unset"), "{error}");

    // Exact observations + matching receipt: the only activating combination.
    std::env::set_var(ECONOMIC_ORACLE_ACTIVATION_ENV, "1");
    let provenance = economic_oracle_coupled_live_activation(&binding)
        .expect("direct activation with the matching receipt");
    assert_eq!(provenance.len(), 64);
    let outcome = verify_coupled_economic_conservation_live(&unpatched, &patched, &binding)
        .expect("exact observations and a matching v3 receipt activate");
    assert!(outcome.comparison.divergence_on_unpatched_only);
    assert_eq!(outcome.activation_provenance_sha256.len(), 64);
    let serialized = serde_json::to_value(&outcome).expect("serialize outcome");
    assert!(serialized.get("reward").is_none());
    assert!(serialized.get("observed_delta").is_none());

    // Swapped observations fail closed BEFORE activation, even with the env
    // flag set and a valid receipt for the original binding.
    let mut swapped = unpatched.clone();
    swapped.reservoir_balances_after = vec![50.0];
    swapped.flow_matrix = vec![vec![-50.0]];
    let error = verify_coupled_economic_conservation_live(&swapped, &patched, &binding)
        .expect_err("swapped observations must fail closed before activation");
    assert!(
        error.contains("receipt-bound observation identity"),
        "{error}"
    );

    // Wrong receipt: a valid v3 receipt for a DIFFERENT binding (changed
    // source bytes) must not activate this binding.
    let mut changed = binding.clone();
    changed.source_sha256 = economic_sha256_hex(b"changed source bytes");
    let changed_receipt = write_v3_receipt(&changed, &root);
    std::env::set_var(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV, &changed_receipt);
    let error = economic_oracle_coupled_live_activation(&binding)
        .expect_err("a receipt for a different binding must fail closed");
    assert!(error.contains("binding mismatch"), "{error}");
    let error = verify_coupled_economic_conservation_live(&unpatched, &patched, &binding)
        .expect_err("coupled verification must fail closed on the wrong receipt");
    assert!(error.contains("binding mismatch"), "{error}");

    std::env::remove_var(ECONOMIC_ORACLE_ACTIVATION_ENV);
    std::env::remove_var(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn zero_mainnet_and_patched_control_boundaries_are_preserved() {
    assert_eq!(
        economic_oracle_allowed_endpoints(),
        vec![
            PARALLAX_VM2_GRPC_ENDPOINT.to_string(),
            PARALLAX_SERVICE_INFO_FALLBACK_9006.to_string(),
        ]
    );
    assert!(economic_oracle_check_endpoint(
        "https://fullnode.mainnet.sui.io:443",
        EconomicControlKind::Unpatched9002
    )
    .is_err());
    assert!(economic_oracle_check_endpoint(
        "https://fullnode.testnet.sui.io:443",
        EconomicControlKind::PatchedControl9006
    )
    .is_err());
    // Control kinds stay hard-bound to their canonical fork.
    assert!(economic_oracle_check_endpoint(
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::PatchedControl9006
    )
    .is_err());
    assert!(economic_oracle_check_endpoint(
        PARALLAX_SERVICE_INFO_FALLBACK_9006,
        EconomicControlKind::Unpatched9002
    )
    .is_err());
    assert!(economic_oracle_check_endpoint(
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002
    )
    .is_ok());
    assert!(economic_oracle_check_endpoint(
        PARALLAX_SERVICE_INFO_FALLBACK_9006,
        EconomicControlKind::PatchedControl9006
    )
    .is_ok());
    let error = verify_economic_conservation(
        &base_case(),
        "https://fullnode.mainnet.sui.io:443",
        EconomicControlKind::Unpatched9002,
        true,
    )
    .expect_err("mainnet endpoints are rejected before any verification");
    assert!(error.contains("0 mainnet"), "{error}");
}

#[test]
fn live_replay_path_records_the_exact_ptb_digest_not_just_labels() {
    // Static source contract (the live fork path itself cannot run offline):
    // every encoding that really submits binary BCS to a fork call records
    // the digest of those exact bytes, the report status carries it, and the
    // coupled-live validator requires it.
    let source_path = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("src")
        .join("parallax_fork.rs");
    let source = std::fs::read_to_string(&source_path).expect("read parallax_fork.rs source");
    for needle in [
        "let mut replayed_ptb_sha256: Option<String> = None;",
        "replayed_ptb_sha256 = Some(economic_sha256_hex(&built_ptb_bytes));",
        "replayed_ptb_sha256 = Some(economic_sha256_hex(seed_bcs));",
        "replayed_ptb_sha256 = Some(economic_sha256_hex(decoded_ptb));",
        "status_label.push_str(&format!(\";candidate_ptb_sha256={}\", ptb_sha));",
        "pub fn candidate_ptb_sha256(&self) -> Option<&str>",
        "expected_ptb_sha256: &str,",
        "status labels are not PTB identity",
        "P-invariant column {t} value must be finite",
        "reservoir totals must be finite",
        "reservoir drawdown must be finite",
        "unpatched_observation_sha256",
        "receipt-bound observation identity",
    ] {
        assert!(source.contains(needle), "missing wiring: {needle}");
    }
}
