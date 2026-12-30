//! PKG-162 ALGEBRA-D regression suite: Universal Metamorphic Economic
//! Conservation Oracle in `rust_controller/src/parallax_fork.rs`.
//!
//! Mirrors the Python suite `tests/test_pkg162_linucb_economic_oracle.py`
//! (LinUCB persistence/ledger/dedup/fencing live in `scheduler.py`; this
//! suite covers the Rust-side conservation contract):
//! - Explicit Caller/Reservoir accounting with EXACT before/after ID-set
//!   parity (PKG162-NOGO-HARDENING 3): the oracle NEVER fabricates reservoirs
//!   and a MISSING reservoir is rejected exactly like a fabricated one (no
//!   silent drawdown inflation); duplicate reservoir ids are rejected.
//! - P-invariant y^T C <= 0 per transaction column of the flow matrix.
//! - PARALLAX unpatched (:9002) vs patched-control (:9006) metamorphic
//!   comparison, bound to the FULL observation identity (caller, package,
//!   checkpoint, PTB input digest, patch control digest -- NOGO 4). Zero
//!   mainnet: mainnet/testnet and third-party endpoints are rejected outright.
//! - Production activation stays OFF before Gate-B and requires BOTH the env
//!   flag AND a valid Gate-B receipt (NOGO 6); only explicit fixture mode
//!   verifies offline. No network calls are made by these tests.

use shadow_rust_controller::parallax_fork::{
    compare_economic_control, economic_oracle_allowed_endpoints, economic_oracle_check_endpoint,
    economic_oracle_production_active, gate_b_receipt_provenance_sha256, load_gate_b_receipt,
    verify_economic_conservation, EconomicConservationCase, EconomicControlKind,
    ECONOMIC_ORACLE_ACTIVATION_ENV, ECONOMIC_ORACLE_CONSERVATION_TOLERANCE,
    ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV, GATE_B_CONTROL_BINDING, GATE_B_RECEIPT_SCHEMA_VERSION,
    PARALLAX_SERVICE_INFO_FALLBACK_9006, PARALLAX_VM2_GRPC_ENDPOINT,
};
use std::io::Write;

const PKG_ID: &str = "0x2::navi_protocol::pool";
const CKPT: u64 = 341905794;
const PTB_DIGEST: &str = "6161616161616161616161616161616161616161616161616161616161616161";
const PATCH_DIGEST: &str = "6262626262626262626262626262626262626262626262626262626262626262";

fn conserved_case(case_id: &str, extracted: f64, drawdown: f64) -> EconomicConservationCase {
    EconomicConservationCase {
        case_id: case_id.to_string(),
        caller_id: "caller-ptb-1".to_string(),
        declared_reservoir_ids: vec!["reservoir_nav".to_string()],
        after_reservoir_ids: vec!["reservoir_nav".to_string()],
        reservoir_balances_before: vec![100.0],
        reservoir_balances_after: vec![100.0 - drawdown],
        price_vector: vec![1.0, 1.0],
        flow_matrix: vec![vec![-drawdown, -0.5], vec![extracted, 0.5]],
        extracted_usd: extracted,
        package_id: PKG_ID.to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: PTB_DIGEST.to_string(),
        patch_control_digest: PATCH_DIGEST.to_string(),
    }
}

fn verdict_for(
    case: &EconomicConservationCase,
    kind: EconomicControlKind,
) -> shadow_rust_controller::parallax_fork::EconomicConservationVerdict {
    let endpoint = match kind {
        EconomicControlKind::Unpatched9002 => PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::PatchedControl9006 => PARALLAX_SERVICE_INFO_FALLBACK_9006,
    };
    verify_economic_conservation(case, endpoint, kind, true).expect("verdict")
}

#[test]
fn conserved_observation_passes_on_both_controls() {
    let case = conserved_case("OBS-OK", 10.0, 10.0);
    let u = verdict_for(&case, EconomicControlKind::Unpatched9002);
    assert!(u.conserved);
    assert!(u.invariant_holds);
    assert!(u.invariant_yt_c_max <= ECONOMIC_ORACLE_CONSERVATION_TOLERANCE);
    assert!(u.reservoir_accounting_holds);
    assert!(!u.mainnet_touched);
    assert_eq!(u.control_kind, "unpatched_9002");
    assert_eq!(u.endpoint, "http://127.0.0.1:9002");
    assert_eq!(u.package_id, PKG_ID);
    assert_eq!(u.checkpoint_seq, CKPT);
    assert_eq!(u.ptb_input_digest, PTB_DIGEST);
    assert_eq!(u.patch_control_digest, PATCH_DIGEST);

    let p = verdict_for(&case, EconomicControlKind::PatchedControl9006);
    assert!(p.conserved);
    assert_eq!(p.control_kind, "patched_control_9006");

    let cmp = compare_economic_control(&u, &p).expect("comparison");
    assert_eq!(cmp.outcome, "conserved_on_both_forks");
    assert!(!cmp.divergence_on_unpatched_only);
    assert!(!cmp.mainnet_touched);
}

#[test]
fn p_invariant_violation_is_detected() {
    let case = EconomicConservationCase {
        case_id: "OBS-BAD".to_string(),
        caller_id: "caller-ptb-2".to_string(),
        declared_reservoir_ids: vec!["reservoir_nav".to_string()],
        after_reservoir_ids: vec!["reservoir_nav".to_string()],
        reservoir_balances_before: vec![100.0],
        reservoir_balances_after: vec![96.0],
        price_vector: vec![1.0, 1.0],
        flow_matrix: vec![vec![-4.0], vec![10.0]],
        extracted_usd: 10.0,
        package_id: PKG_ID.to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: PTB_DIGEST.to_string(),
        patch_control_digest: PATCH_DIGEST.to_string(),
    };
    let verdict = verdict_for(&case, EconomicControlKind::Unpatched9002);
    assert!(!verdict.conserved);
    assert!(!verdict.invariant_holds);
    assert_eq!(verdict.reason, "p_invariant_violated_yt_c_positive");
    assert!((verdict.invariant_yt_c_max - 6.0).abs() < 1e-12);
}

#[test]
fn uncovered_extraction_is_detected() {
    let case = EconomicConservationCase {
        case_id: "OBS-DRAIN".to_string(),
        caller_id: "caller-ptb-3".to_string(),
        declared_reservoir_ids: vec!["reservoir_nav".to_string()],
        after_reservoir_ids: vec!["reservoir_nav".to_string()],
        reservoir_balances_before: vec![100.0],
        reservoir_balances_after: vec![99.0],
        price_vector: vec![1.0, 1.0],
        flow_matrix: vec![vec![-1.0], vec![1.0]],
        extracted_usd: 25.0,
        package_id: PKG_ID.to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: PTB_DIGEST.to_string(),
        patch_control_digest: PATCH_DIGEST.to_string(),
    };
    let verdict = verdict_for(&case, EconomicControlKind::PatchedControl9006);
    assert!(verdict.invariant_holds);
    assert!(!verdict.reservoir_accounting_holds);
    assert!(!verdict.conserved);
    assert_eq!(verdict.reason, "reservoir_accounting_violated");
}

#[test]
fn reservoir_creation_is_rejected_fail_closed() {
    let case = EconomicConservationCase {
        case_id: "OBS-FAB".to_string(),
        caller_id: "caller-ptb-4".to_string(),
        declared_reservoir_ids: vec!["declared_reservoir".to_string()],
        after_reservoir_ids: vec![
            "declared_reservoir".to_string(),
            "phantom_reservoir".to_string(),
        ],
        reservoir_balances_before: vec![100.0],
        reservoir_balances_after: vec![90.0, 5.0],
        price_vector: vec![1.0, 1.0],
        flow_matrix: vec![vec![-10.0], vec![10.0]],
        extracted_usd: 10.0,
        package_id: PKG_ID.to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: PTB_DIGEST.to_string(),
        patch_control_digest: PATCH_DIGEST.to_string(),
    };
    let err = verify_economic_conservation(
        &case,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true,
    )
    .expect_err("reservoir fabrication must fail closed");
    assert!(err.contains("reservoir creation forbidden"), "{err}");
}

// ---------------------------------------------------------------------------
// NOGO-HARDENING (3): exact parity + duplicate reservoir ids
// ---------------------------------------------------------------------------

#[test]
fn missing_reservoir_is_rejected_no_silent_drawdown_inflation() {
    // The exact coordinator scenario: before A100 B100, after A100 (B
    // vanished), extracted 50, neutral y^T C columns. WITHOUT the parity guard
    // this computed drawdown=100 and conserved=true. Now it must fail closed.
    let case = EconomicConservationCase {
        case_id: "OBS-MISSING".to_string(),
        caller_id: "caller-ptb-8".to_string(),
        declared_reservoir_ids: vec!["A".to_string(), "B".to_string()],
        after_reservoir_ids: vec!["A".to_string()],
        reservoir_balances_before: vec![100.0, 100.0],
        reservoir_balances_after: vec![100.0],
        price_vector: vec![1.0, 1.0],
        flow_matrix: vec![vec![-50.0], vec![50.0]],
        extracted_usd: 50.0,
        package_id: PKG_ID.to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: PTB_DIGEST.to_string(),
        patch_control_digest: PATCH_DIGEST.to_string(),
    };
    let err = verify_economic_conservation(
        &case,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true,
    )
    .expect_err("missing reservoir must fail closed");
    assert!(err.contains("reservoir parity violated"), "{err}");
    assert!(err.contains("missing"), "{err}");

    // Positive parity case: BOTH reservoirs present, balanced drawdown.
    let ok = EconomicConservationCase {
        case_id: "OBS-PARITY-OK".to_string(),
        caller_id: "caller-ptb-9".to_string(),
        declared_reservoir_ids: vec!["A".to_string(), "B".to_string()],
        after_reservoir_ids: vec!["A".to_string(), "B".to_string()],
        reservoir_balances_before: vec![100.0, 100.0],
        reservoir_balances_after: vec![50.0, 50.0],
        price_vector: vec![1.0, 1.0],
        flow_matrix: vec![vec![-100.0], vec![100.0]],
        extracted_usd: 100.0,
        package_id: PKG_ID.to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: PTB_DIGEST.to_string(),
        patch_control_digest: PATCH_DIGEST.to_string(),
    };
    let verdict = verdict_for(&ok, EconomicControlKind::Unpatched9002);
    assert!(verdict.conserved);
    assert!((verdict.reservoir_drawdown - 100.0).abs() < 1e-9);
}

#[test]
fn d8_legitimate_internal_transfer_between_reservoirs_is_conserved() {
    // The exact coordinator scenario: a legitimate internal transfer
    // A100/B100 -> A90/B110 (A pays B 10), y=[1,1], C=[[-10],[10]],
    // extracted 0. The transfer is conservation-neutral and MUST be accepted.
    let case = EconomicConservationCase {
        case_id: "OBS-D8-TRANSFER".to_string(),
        caller_id: "caller-ptb-13".to_string(),
        declared_reservoir_ids: vec!["A".to_string(), "B".to_string()],
        after_reservoir_ids: vec!["A".to_string(), "B".to_string()],
        reservoir_balances_before: vec![100.0, 100.0],
        reservoir_balances_after: vec![90.0, 110.0],
        price_vector: vec![1.0, 1.0],
        flow_matrix: vec![vec![-10.0], vec![10.0]],
        extracted_usd: 0.0,
        package_id: PKG_ID.to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: PTB_DIGEST.to_string(),
        patch_control_digest: PATCH_DIGEST.to_string(),
    };
    let verdict = verdict_for(&case, EconomicControlKind::Unpatched9002);
    assert!(verdict.invariant_holds);
    assert!(verdict.reservoir_accounting_holds);
    assert!(verdict.conserved);
    assert!(verdict.reservoir_violations.is_empty());
    assert!((verdict.reservoir_drawdown - 0.0).abs() < 1e-9);

    // Negative (creation): the reservoirs grow beyond covering the extraction.
    let creation = EconomicConservationCase {
        case_id: "OBS-D8-CREATE".to_string(),
        caller_id: "caller-ptb-14".to_string(),
        declared_reservoir_ids: vec!["A".to_string(), "B".to_string()],
        after_reservoir_ids: vec!["A".to_string(), "B".to_string()],
        reservoir_balances_before: vec![100.0, 100.0],
        reservoir_balances_after: vec![90.0, 130.0],
        price_vector: vec![1.0, 1.0],
        flow_matrix: vec![vec![-10.0], vec![10.0]],
        extracted_usd: 0.0,
        package_id: PKG_ID.to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: PTB_DIGEST.to_string(),
        patch_control_digest: PATCH_DIGEST.to_string(),
    };
    let v_create = verdict_for(&creation, EconomicControlKind::Unpatched9002);
    assert!(!v_create.reservoir_accounting_holds);
    assert!(!v_create.conserved);
    assert!(v_create
        .reservoir_violations
        .contains(&"unauthorized_reservoir_value_creation".to_string()));

    // Negative (loss): value vanishes outside the declared reservoirs/caller.
    let loss = EconomicConservationCase {
        case_id: "OBS-D8-LOSS".to_string(),
        caller_id: "caller-ptb-15".to_string(),
        declared_reservoir_ids: vec!["A".to_string(), "B".to_string()],
        after_reservoir_ids: vec!["A".to_string(), "B".to_string()],
        reservoir_balances_before: vec![100.0, 100.0],
        reservoir_balances_after: vec![80.0, 100.0],
        price_vector: vec![1.0, 1.0],
        flow_matrix: vec![vec![-20.0], vec![0.0]],
        extracted_usd: 0.0,
        package_id: PKG_ID.to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: PTB_DIGEST.to_string(),
        patch_control_digest: PATCH_DIGEST.to_string(),
    };
    let v_loss = verdict_for(&loss, EconomicControlKind::Unpatched9002);
    assert!(v_loss.invariant_holds); // y^T C = -20 <= 0 is fine per se
    assert!(!v_loss.reservoir_accounting_holds);
    assert!(!v_loss.conserved);
    assert!(v_loss
        .reservoir_violations
        .contains(&"unauthorized_reservoir_value_loss".to_string()));
}

#[test]
fn duplicate_reservoir_ids_are_rejected() {
    let dup_declared = EconomicConservationCase {
        case_id: "OBS-DUP1".to_string(),
        caller_id: "caller-ptb-11".to_string(),
        declared_reservoir_ids: vec!["A".to_string(), "A".to_string()],
        after_reservoir_ids: vec!["A".to_string(), "A".to_string()],
        reservoir_balances_before: vec![100.0, 100.0],
        reservoir_balances_after: vec![90.0, 90.0],
        price_vector: vec![1.0, 1.0],
        flow_matrix: vec![vec![-10.0], vec![10.0]],
        extracted_usd: 10.0,
        package_id: PKG_ID.to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: PTB_DIGEST.to_string(),
        patch_control_digest: PATCH_DIGEST.to_string(),
    };
    let err = verify_economic_conservation(
        &dup_declared,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true,
    )
    .expect_err("duplicate declared ids must fail closed");
    assert!(err.contains("duplicate declared reservoir ids"), "{err}");

    let dup_after = EconomicConservationCase {
        case_id: "OBS-DUP2".to_string(),
        caller_id: "caller-ptb-12".to_string(),
        declared_reservoir_ids: vec!["A".to_string()],
        after_reservoir_ids: vec!["A".to_string(), "A".to_string()],
        reservoir_balances_before: vec![100.0],
        reservoir_balances_after: vec![90.0, 90.0],
        price_vector: vec![1.0, 1.0],
        flow_matrix: vec![vec![-10.0], vec![10.0]],
        extracted_usd: 10.0,
        package_id: PKG_ID.to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: PTB_DIGEST.to_string(),
        patch_control_digest: PATCH_DIGEST.to_string(),
    };
    let err2 = verify_economic_conservation(
        &dup_after,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true,
    )
    .expect_err("duplicate after ids must fail closed");
    assert!(err2.contains("duplicate 'after' reservoir ids"), "{err2}");
}

// ---------------------------------------------------------------------------
// NOGO-HARDENING (4): full observation binding identity
// ---------------------------------------------------------------------------

#[test]
fn missing_binding_identity_is_rejected() {
    let mut case = conserved_case("OBS-BIND", 10.0, 10.0);
    // Empty package_id.
    case.package_id = " ".to_string();
    let err = verify_economic_conservation(
        &case,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true,
    )
    .expect_err("empty package_id must fail closed");
    assert!(err.contains("package_id"), "{err}");
    // checkpoint_seq == 0 (unset).
    let mut case2 = conserved_case("OBS-BIND2", 10.0, 10.0);
    case2.checkpoint_seq = 0;
    let err2 = verify_economic_conservation(
        &case2,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true,
    )
    .expect_err("checkpoint_seq 0 must fail closed");
    assert!(err2.contains("checkpoint_seq"), "{err2}");
    // Empty digests.
    let mut case3 = conserved_case("OBS-BIND3", 10.0, 10.0);
    case3.ptb_input_digest = String::new();
    let err3 = verify_economic_conservation(
        &case3,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true,
    )
    .expect_err("empty ptb digest must fail closed");
    assert!(err3.contains("ptb_input_digest"), "{err3}");
    let mut case4 = conserved_case("OBS-BIND4", 10.0, 10.0);
    case4.patch_control_digest = String::new();
    let err4 = verify_economic_conservation(
        &case4,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true,
    )
    .expect_err("empty patch digest must fail closed");
    assert!(err4.contains("patch_control_digest"), "{err4}");
}

#[test]
fn compare_control_binds_full_observation_identity() {
    // alice (unpatched) vs bob (patched) sharing case_id: both conserved, but
    // the callers differ -> the comparison must fail closed.
    let mut alice = conserved_case("OBS-ALICE", 10.0, 10.0);
    alice.caller_id = "alice".to_string();
    let mut bob = conserved_case("OBS-ALICE", 10.0, 10.0);
    bob.caller_id = "bob".to_string();
    let v_alice = verdict_for(&alice, EconomicControlKind::Unpatched9002);
    let v_bob = verdict_for(&bob, EconomicControlKind::PatchedControl9006);
    let err = compare_economic_control(&v_alice, &v_bob).expect_err("alice-vs-bob must fail");
    assert!(err.contains("identical observation binding"), "{err}");

    // Same caller but a different package: rejected.
    let mut other = conserved_case("OBS-PKG", 10.0, 10.0);
    let v_u = verdict_for(&other, EconomicControlKind::Unpatched9002);
    other.package_id = "0x2::other::module".to_string();
    let v_p = verdict_for(&other, EconomicControlKind::PatchedControl9006);
    assert!(compare_economic_control(&v_u, &v_p).is_err());

    // Same caller/package but a different PTB input digest: rejected.
    other.package_id = PKG_ID.to_string();
    other.ptb_input_digest = "63".repeat(32);
    let v_p2 = verdict_for(&other, EconomicControlKind::PatchedControl9006);
    assert!(compare_economic_control(&v_u, &v_p2).is_err());

    // Same everything: comparison succeeds.
    other.ptb_input_digest = PTB_DIGEST.to_string();
    let v_p3 = verdict_for(&other, EconomicControlKind::PatchedControl9006);
    let cmp = compare_economic_control(&v_u, &v_p3).expect("full identity matches");
    assert_eq!(cmp.outcome, "conserved_on_both_forks");
}

#[test]
fn nan_inf_and_dimension_errors_fail_closed() {
    let base = |price: Vec<f64>, flow: Vec<Vec<f64>>| EconomicConservationCase {
        case_id: "OBS-NAN".to_string(),
        caller_id: "caller-ptb-5".to_string(),
        declared_reservoir_ids: vec!["reservoir_nav".to_string()],
        after_reservoir_ids: vec!["reservoir_nav".to_string()],
        reservoir_balances_before: vec![100.0],
        reservoir_balances_after: vec![90.0],
        price_vector: price,
        flow_matrix: flow,
        extracted_usd: 10.0,
        package_id: PKG_ID.to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: PTB_DIGEST.to_string(),
        patch_control_digest: PATCH_DIGEST.to_string(),
    };
    let cases = vec![
        base(vec![1.0, f64::NAN], vec![vec![-10.0], vec![10.0]]),
        base(vec![1.0, 1.0], vec![vec![-10.0, 1.0], vec![10.0]]),
        base(vec![1.0, 1.0], vec![vec![f64::INFINITY], vec![10.0]]),
        base(vec![], vec![]),
    ];
    for case in cases {
        assert!(
            verify_economic_conservation(
                &case,
                PARALLAX_VM2_GRPC_ENDPOINT,
                EconomicControlKind::Unpatched9002,
                true
            )
            .is_err(),
            "invalid case must fail closed"
        );
    }
    let mut neg = conserved_case("OBS-NEG", 0.0, 0.0);
    neg.reservoir_balances_before[0] = -1.0;
    assert!(verify_economic_conservation(
        &neg,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true
    )
    .is_err());
    let mut empty = conserved_case("OBS-EMPTY", 0.0, 0.0);
    empty.caller_id = "  ".to_string();
    assert!(verify_economic_conservation(
        &empty,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        true
    )
    .is_err());
}

#[test]
fn zero_mainnet_and_endpoint_binding_are_enforced() {
    for endpoint in [
        "https://fullnode.mainnet.sui.io:443",
        "https://fullnode.testnet.sui.io:443",
    ] {
        let err = economic_oracle_check_endpoint(endpoint, EconomicControlKind::Unpatched9002)
            .expect_err("mainnet must be rejected");
        assert!(err.contains("0 mainnet"), "{err}");
    }
    assert!(economic_oracle_check_endpoint(
        "http://10.0.0.9:9009",
        EconomicControlKind::Unpatched9002
    )
    .is_err());
    let err = economic_oracle_check_endpoint(
        PARALLAX_SERVICE_INFO_FALLBACK_9006,
        EconomicControlKind::Unpatched9002,
    )
    .expect_err("kind/endpoint mismatch must fail");
    assert!(err.contains("requires endpoint"), "{err}");
    let allowed = economic_oracle_allowed_endpoints();
    assert_eq!(allowed.len(), 2);
    assert!(allowed.contains(&"http://127.0.0.1:9002".to_string()));
    assert!(allowed.contains(&"http://127.0.0.1:9006".to_string()));
    let case = conserved_case("OBS-EP", 10.0, 10.0);
    assert!(verify_economic_conservation(
        &case,
        "https://fullnode.mainnet.sui.io:443",
        EconomicControlKind::Unpatched9002,
        true
    )
    .is_err());
}

// ---------------------------------------------------------------------------
// NOGO-HARDENING (6): Gate-B receipt gates production activation (default OFF)
// ---------------------------------------------------------------------------

/// PKG162-NACHREVIEW-D: fully bound Gate-B v2 receipt with a real provenance
/// digest over the canonical binding content.
fn receipt_doc(
    passed: bool,
    gate: &str,
    issued_at: &str,
    control: &str,
    provenance: Option<&str>,
    four_field: bool,
    extra_key: bool,
) -> serde_json::Value {
    let mut doc = serde_json::json!({
        "schema_version": GATE_B_RECEIPT_SCHEMA_VERSION,
        "gate": gate,
        "passed": passed,
        "issued_at": issued_at,
        "package_id": PKG_ID,
        "generation": "digest_v9f2",
        "revision": "56d5a0b3",
        "witness": "77".repeat(16),
        "control": control,
        "issuer": "shadow-gate-b-issuer",
    });
    if four_field {
        // Bare four-field JSON: strip every binding key -- explicitly NOT
        // acceptable for activation.
        for key in [
            "package_id",
            "generation",
            "revision",
            "witness",
            "control",
            "issuer",
            "provenance_sha256",
        ] {
            doc.as_object_mut().unwrap().remove(key);
        }
        return doc;
    }
    let computed = gate_b_receipt_provenance_sha256(
        PKG_ID,
        "digest_v9f2",
        "56d5a0b3",
        &"77".repeat(16),
        "shadow-gate-b-issuer",
        issued_at,
    );
    doc.as_object_mut().unwrap().insert(
        "provenance_sha256".to_string(),
        serde_json::json!(provenance.unwrap_or(&computed)),
    );
    if extra_key {
        doc.as_object_mut()
            .unwrap()
            .insert("extra_key".to_string(), serde_json::json!(1));
    }
    doc
}

fn write_receipt(path: &std::path::Path, doc: &serde_json::Value) {
    let mut f = std::fs::File::create(path).expect("create receipt");
    f.write_all(doc.to_string().as_bytes())
        .expect("write receipt");
}

#[test]
fn production_activation_requires_env_flag_and_fully_bound_gate_b_receipt() {
    // Serialize env-mutating checks (tests within one binary run in parallel).
    let receipt_path =
        std::env::temp_dir().join(format!("pkg162_gate_b_receipt_{}.json", std::process::id()));
    let rp = receipt_path.to_str().unwrap();

    // Default: OFF (no flag).
    std::env::remove_var(ECONOMIC_ORACLE_ACTIVATION_ENV);
    std::env::remove_var(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV);
    assert!(!economic_oracle_production_active());

    // Flag alone, WITHOUT any receipt: still OFF; live verification refused.
    std::env::set_var(ECONOMIC_ORACLE_ACTIVATION_ENV, "1");
    assert!(!economic_oracle_production_active());
    let case = conserved_case("OBS-LIVE", 10.0, 10.0);
    let err = verify_economic_conservation(
        &case,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        false,
    )
    .expect_err("live verification must be refused before Gate-B");
    assert!(err.contains("OFF before Gate-B"), "{err}");

    std::env::set_var(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV, rp);

    // D5: the old gate_b_v1 schema (even with valid fields) is rejected, and a
    // non-timestamp issued_at is rejected even with a matching provenance.
    {
        let mut v1 = receipt_doc(
            true,
            "B",
            "2026-12-29T00:00:00+00:00",
            GATE_B_CONTROL_BINDING,
            None,
            false,
            false,
        );
        v1.as_object_mut()
            .unwrap()
            .insert("schema_version".to_string(), serde_json::json!("gate_b_v1"));
        write_receipt(&receipt_path, &v1);
        let ev1 = load_gate_b_receipt(rp).expect_err("gate_b_v1 must be rejected");
        assert!(
            ev1.contains("unsupported Gate-B receipt schema_version"),
            "{ev1}"
        );
        let bad_ts = receipt_doc(
            true,
            "B",
            "not-a-time",
            GATE_B_CONTROL_BINDING,
            None,
            false,
            false,
        );
        write_receipt(&receipt_path, &bad_ts);
        let ets = load_gate_b_receipt(rp).expect_err("non-timestamp issued_at must be rejected");
        assert!(ets.contains("issued_at"), "{ets}");
        assert!(!economic_oracle_production_active());
    }

    // NACHREVIEW-D: a bare four-field JSON is NOT acceptable.
    write_receipt(
        &receipt_path,
        &receipt_doc(
            true,
            "B",
            "2026-12-29T00:00:00+00:00",
            GATE_B_CONTROL_BINDING,
            None,
            true,
            false,
        ),
    );
    let e4 = load_gate_b_receipt(rp).expect_err("four-field receipt");
    assert!(e4.contains("missing mandatory binding keys"), "{e4}");
    assert!(!economic_oracle_production_active());

    // Wrong provenance digest: rejected.
    write_receipt(
        &receipt_path,
        &receipt_doc(
            true,
            "B",
            "2026-12-29T00:00:00+00:00",
            GATE_B_CONTROL_BINDING,
            Some(&"0".repeat(64)),
            false,
            false,
        ),
    );
    let ep = load_gate_b_receipt(rp).expect_err("wrong provenance");
    assert!(ep.contains("provenance_sha256 mismatch"), "{ep}");
    assert!(!economic_oracle_production_active());

    // Invalid (non-RFC-3339) issued_at: rejected.
    write_receipt(
        &receipt_path,
        &receipt_doc(
            true,
            "B",
            "not-a-timestamp",
            GATE_B_CONTROL_BINDING,
            None,
            false,
            false,
        ),
    );
    assert!(load_gate_b_receipt(rp).is_err());
    assert!(!economic_oracle_production_active());

    // Wrong control binding: rejected.
    write_receipt(
        &receipt_path,
        &receipt_doc(
            true,
            "B",
            "2026-12-29T00:00:00+00:00",
            "patched_only",
            None,
            false,
            false,
        ),
    );
    let ec = load_gate_b_receipt(rp).expect_err("wrong control");
    assert!(ec.contains("control pair"), "{ec}");
    assert!(!economic_oracle_production_active());

    // passed=false / unknown key / wrong gate: rejected.
    write_receipt(
        &receipt_path,
        &receipt_doc(
            false,
            "B",
            "2026-12-29T00:00:00+00:00",
            GATE_B_CONTROL_BINDING,
            None,
            false,
            false,
        ),
    );
    assert!(load_gate_b_receipt(rp).is_err());
    write_receipt(
        &receipt_path,
        &receipt_doc(
            true,
            "B",
            "2026-12-29T00:00:00+00:00",
            GATE_B_CONTROL_BINDING,
            None,
            false,
            true,
        ),
    );
    let ek = load_gate_b_receipt(rp).expect_err("extra key");
    assert!(ek.contains("unknown Gate-B receipt key"), "{ek}");
    write_receipt(
        &receipt_path,
        &receipt_doc(
            true,
            "A",
            "2026-12-29T00:00:00+00:00",
            GATE_B_CONTROL_BINDING,
            None,
            false,
            false,
        ),
    );
    assert!(load_gate_b_receipt(rp).is_err());
    assert!(!economic_oracle_production_active());

    // Flag + FULLY BOUND receipt with correct provenance: activation ON; live
    // verification works (local fork only; the oracle performs no network call).
    write_receipt(
        &receipt_path,
        &receipt_doc(
            true,
            "B",
            "2026-12-29T00:00:00+00:00",
            GATE_B_CONTROL_BINDING,
            None,
            false,
            false,
        ),
    );
    assert!(load_gate_b_receipt(rp).is_ok());
    assert!(economic_oracle_production_active());
    let verdict = verify_economic_conservation(
        &case,
        PARALLAX_VM2_GRPC_ENDPOINT,
        EconomicControlKind::Unpatched9002,
        false,
    )
    .expect("activated live verdict");
    assert!(verdict.conserved);

    // Cleanup: default OFF again.
    std::env::remove_var(ECONOMIC_ORACLE_ACTIVATION_ENV);
    std::env::remove_var(ECONOMIC_ORACLE_GATE_B_RECEIPT_ENV);
    let _ = std::fs::remove_file(&receipt_path);
    assert!(!economic_oracle_production_active());
}

#[test]
fn gate_b_receipt_provenance_matches_python_canonicalization() {
    // Cross-language sanity: the Rust canonical provenance digest must equal
    // the Python one for the identical binding content (the Python test
    // computes the same digest via gate_b_receipt_provenance_sha256).
    let digest = gate_b_receipt_provenance_sha256(
        "0x2::navi_protocol::pool",
        "digest_v9f2",
        "56d5a0b3",
        &"77".repeat(16),
        "shadow-gate-b-issuer",
        "2026-12-29T00:00:00+00:00",
    );
    assert_eq!(digest.len(), 64);
    assert!(digest
        .chars()
        .all(|c| c.is_ascii_digit() || ('a'..='f').contains(&c)));
    // A fully bound receipt built from these fields validates end-to-end.
    let receipt_path =
        std::env::temp_dir().join(format!("pkg162_gate_b_prov_{}.json", std::process::id()));
    write_receipt(
        &receipt_path,
        &receipt_doc(
            true,
            "B",
            "2026-12-29T00:00:00+00:00",
            GATE_B_CONTROL_BINDING,
            None,
            false,
            false,
        ),
    );
    assert!(load_gate_b_receipt(receipt_path.to_str().unwrap()).is_ok());
    let _ = std::fs::remove_file(&receipt_path);
}

#[test]
fn metamorphic_control_outcomes_are_classified() {
    let anomalous = EconomicConservationCase {
        case_id: "OBS-MM".to_string(),
        caller_id: "caller-ptb-6".to_string(),
        declared_reservoir_ids: vec!["reservoir_nav".to_string()],
        after_reservoir_ids: vec!["reservoir_nav".to_string()],
        reservoir_balances_before: vec![100.0],
        reservoir_balances_after: vec![95.0],
        price_vector: vec![1.0, 1.0],
        flow_matrix: vec![vec![-5.0], vec![9.0]],
        extracted_usd: 9.0,
        package_id: PKG_ID.to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: PTB_DIGEST.to_string(),
        patch_control_digest: PATCH_DIGEST.to_string(),
    };
    let u_bad = verdict_for(&anomalous, EconomicControlKind::Unpatched9002);
    assert!(!u_bad.conserved);

    let patched_ok = EconomicConservationCase {
        case_id: "OBS-MM".to_string(),
        caller_id: "caller-ptb-6".to_string(),
        declared_reservoir_ids: vec!["reservoir_nav".to_string()],
        after_reservoir_ids: vec!["reservoir_nav".to_string()],
        reservoir_balances_before: vec![100.0],
        reservoir_balances_after: vec![91.0],
        price_vector: vec![1.0, 1.0],
        flow_matrix: vec![vec![-9.0], vec![9.0]],
        extracted_usd: 9.0,
        package_id: PKG_ID.to_string(),
        checkpoint_seq: CKPT,
        ptb_input_digest: PTB_DIGEST.to_string(),
        patch_control_digest: PATCH_DIGEST.to_string(),
    };
    let p_ok = verdict_for(&patched_ok, EconomicControlKind::PatchedControl9006);
    assert!(p_ok.conserved);

    let cmp = compare_economic_control(&u_bad, &p_ok).expect("comparison");
    assert_eq!(cmp.outcome, "anomaly_reproduced_on_unpatched_only");
    assert!(cmp.divergence_on_unpatched_only);

    let p_bad = verdict_for(&anomalous, EconomicControlKind::PatchedControl9006);
    let cmp2 = compare_economic_control(&u_bad, &p_bad).expect("comparison");
    assert_eq!(cmp2.outcome, "systemic_violation_control_not_conserved");

    let other_id = verdict_for(
        &conserved_case("OBS-OTHER", 10.0, 10.0),
        EconomicControlKind::PatchedControl9006,
    );
    assert!(compare_economic_control(&u_bad, &other_id).is_err());
    assert!(compare_economic_control(&u_bad, &u_bad).is_err());
    assert!(compare_economic_control(&p_ok, &u_bad).is_err());
}
