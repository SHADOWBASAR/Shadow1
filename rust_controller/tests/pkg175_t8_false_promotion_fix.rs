// PKG175-T8-FALSE-PROMOTION-FIX tests: the coupled `:9006` patched control may only be
// treated as a positive effect when it is a PROVEN, e2-gate-eligible, checkpoint-matched,
// compiled-patch-bound control whose target is bound to the job package digest.
use serde_json::json;
use shadow_rust_controller::framework_adapters::{
    validate_harvested_ptb_job_binding, FullForkPtbVerificationRecord, FullForkPtbVerifier as F,
    HarvestedPtbJobBinding,
};
use shadow_rust_controller::vm_execution_bridge::GrpcServiceInfoResponse;

const CETUS: &str = "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb";
const PATCH_DIGEST: &str = "5aa1c0ffee0000000000000000000000000000000000000000000000000000abcd";

fn compiled_patch(digest: &str) -> serde_json::Value {
    json!({ "expected_patch_digest": digest })
}

/// The REAL :9006 calibration attestation that produced the 32 QUEUE_FALSE_PROMOTION rows.
fn real_calibration_attestation() -> serde_json::Value {
    json!({
        "schema_version": "wp4.parallax_9006_patch_attestation.v1",
        "checkpoint_9002": 341905801,
        "checkpoint_9006": 341905804,
        "target_pkg_id": "0xdfaadf86be9af246900d1e3f3b996cf549e7948e662a9977bdd7646d8fa3a778",
        "patched_pkg_id": "0xed59b371104c77384e6dd97db0aeabe7e0c6e7987f0f230a003ea07d489fd517",
        "expected_patch_digest": null,
        "e2_gate_eligible": false,
        "compiled_patch": null,
        "version_guard": { "checkpoint_match": false, "checkpoint_9006": 341905804 },
        "execution_scope": "local_grpc_get_object_only"
    })
}

fn target_bound_attestation() -> serde_json::Value {
    json!({
        "e2_gate_eligible": true,
        "target_pkg_id": CETUS,
        "checkpoint_9006": 341905796,
        "compiled_patch": compiled_patch(PATCH_DIGEST),
        "version_guard": { "checkpoint_match": true }
    })
}

fn patched_verdict(
    technical_verified: bool,
    grpc_status: &str,
    verified_at_checkpoint: u64,
    net_balance_delta_usd: f64,
) -> FullForkPtbVerificationRecord {
    FullForkPtbVerificationRecord {
        candidate_id: "pkg175_second_path".to_string(),
        fork_endpoint: "http://127.0.0.1:9006".to_string(),
        defect_class_id: "B1_State_Reversion_Bypass".to_string(),
        execution_status: "TECHNICAL_WITNESS_CONFIRMED".to_string(),
        net_balance_delta_usd,
        ptb_commands_executed: 2,
        kuzu_cfg_edge_updated: technical_verified,
        cognee_feedback_delta: 0.0,
        verified_at_checkpoint,
        technical_verified,
        economic_bounty_eligible: false,
        grpc_status: grpc_status.to_string(),
        vm_error_detail: None,
        gas_computation_cost: 1,
        events_count: if grpc_status == "vm_success" { 1 } else { 0 },
    }
}

fn service_info(checkpoint_height: u64) -> GrpcServiceInfoResponse {
    GrpcServiceInfoResponse {
        chain_id: "35834a8a".to_string(),
        chain: "mainnet".to_string(),
        epoch: 900,
        checkpoint_height,
        server: "offline-fixture".to_string(),
        duration_ms: 0,
    }
}

#[test]
fn pkg175_t8_gate_blocks_the_real_9006_calibration_attestation() {
    let att = real_calibration_attestation();
    let (ok, reason) = F::evaluate_patched_control_gate(Some(&att), CETUS, 341905794);
    assert!(
        !ok,
        "the calibration :9006 attestation must NOT be e2-gate eligible"
    );
    assert_eq!(reason, "e2_gate_eligible_false");
}

#[test]
fn pkg175_t8_gate_fails_closed_on_each_missing_condition() {
    let mk = |e2: bool, cpm: bool, cp: serde_json::Value, tgt: &str, cp9006: u64| {
        json!({
            "e2_gate_eligible": e2,
            "target_pkg_id": tgt,
            "checkpoint_9006": cp9006,
            "compiled_patch": cp,
            "version_guard": { "checkpoint_match": cpm }
        })
    };
    assert_eq!(
        F::evaluate_patched_control_gate(None, CETUS, 341905796).1,
        "patched_control_attestation_missing"
    );
    assert_eq!(
        F::evaluate_patched_control_gate(
            Some(&mk(false, true, compiled_patch("abc"), CETUS, 341905796)),
            CETUS,
            341905796
        )
        .1,
        "e2_gate_eligible_false"
    );
    assert_eq!(
        F::evaluate_patched_control_gate(
            Some(&mk(true, false, compiled_patch("abc"), CETUS, 341905796)),
            CETUS,
            341905796
        )
        .1,
        "checkpoint_match_false"
    );
    assert_eq!(
        F::evaluate_patched_control_gate(
            Some(&mk(true, true, compiled_patch(""), CETUS, 341905796)),
            CETUS,
            341905796
        )
        .1,
        "compiled_patch_digest_empty"
    );
    assert_eq!(
        F::evaluate_patched_control_gate(
            Some(&mk(
                true,
                true,
                compiled_patch("abc"),
                "0xdeadbeef",
                341905796
            )),
            CETUS,
            341905796
        )
        .1,
        "patched_control_target_not_bound_to_job_digest"
    );
    assert_eq!(
        F::evaluate_patched_control_gate(
            Some(&mk(true, true, compiled_patch("abc"), CETUS, 341905804)),
            CETUS,
            341905796
        )
        .1,
        "patched_control_checkpoint_mismatch"
    );
}

#[test]
fn pkg175_t8_compiled_patch_requires_the_producer_object_digest() {
    for invalid in [
        serde_json::Value::Null,
        json!(PATCH_DIGEST),
        json!({}),
        json!({ "expected_patch_digest": null }),
        json!({ "expected_patch_digest": "  " }),
    ] {
        let mut att = target_bound_attestation();
        att["compiled_patch"] = invalid;
        let (ok, reason) = F::evaluate_patched_control_gate(Some(&att), CETUS, 341905796);
        assert!(!ok);
        assert_eq!(reason, "compiled_patch_digest_empty");
    }
    let att = target_bound_attestation();
    assert_eq!(
        att["compiled_patch"]["expected_patch_digest"].as_str(),
        Some(PATCH_DIGEST)
    );
    assert!(F::evaluate_patched_control_gate(Some(&att), CETUS, 341905796).0);
}

#[test]
fn pkg175_t8_gate_accepts_a_real_target_bound_control() {
    let att = json!({
        "e2_gate_eligible": true,
        "target_pkg_id": CETUS,
        "checkpoint_9006": 341905796,
        "compiled_patch": compiled_patch(PATCH_DIGEST),
        "version_guard": { "checkpoint_match": true }
    });
    let (ok, reason) = F::evaluate_patched_control_gate(Some(&att), CETUS, 341905796);
    assert!(ok, "a proven target-bound control must pass: {reason}");
    assert_eq!(reason, "ok");
}

#[test]
fn pkg175_t8_gate_requires_exact_canonical_package_identity() {
    let mut attestation = target_bound_attestation();
    attestation["target_pkg_id"] = json!("0x2");
    let full_two = format!("0x{:0>64}", "2");
    assert!(
        F::evaluate_patched_control_gate(Some(&attestation), &full_two, 341905796).0,
        "a short package ID must match only its fully zero-padded representation"
    );

    for wrong_job in ["0x12", "0x3", "0x2222222222222222"] {
        let (ok, reason) =
            F::evaluate_patched_control_gate(Some(&attestation), wrong_job, 341905796);
        assert!(!ok, "substring package identity must fail for {wrong_job}");
        assert_eq!(reason, "patched_control_target_not_bound_to_job_digest");
    }

    let (ok, reason) =
        F::evaluate_patched_control_gate(Some(&attestation), "not-a-package-id", 341905796);
    assert!(!ok);
    assert_eq!(reason, "patched_control_target_not_bound_to_job_digest");
}

#[test]
fn pkg175_t8_only_concrete_effects_are_positive() {
    for ok in [
        "vm_success",
        "property_violation_confirmed",
        "defect_abort_confirmed",
    ] {
        assert!(
            F::fork_status_is_concrete_effect(ok),
            "{ok} must be a concrete effect"
        );
    }
    for bad in [
        "grpc_error",
        "grpc_unreachable",
        "grpc_timeout",
        "vm_success_no_effects",
        "missing_bcs",
        "invalid_bcs_v1",
        "vm_status:MODULE_NOT_FOUND",
    ] {
        assert!(
            !F::fork_status_is_concrete_effect(bad),
            "{bad} must never be a positive effect"
        );
    }
}

#[test]
fn pkg175_t8_second_path_measurement_blocks_missing_or_false_attestation() {
    let verdict = patched_verdict(true, "vm_success", 341905796, 0.0);
    let (profit, reason) =
        F::evaluate_patched_control_measurement(None, CETUS, 341905796, &verdict);
    assert_eq!(profit, None);
    assert_eq!(reason, "patched_control_attestation_missing");

    let calibration = real_calibration_attestation();
    let calibration_verdict = patched_verdict(true, "vm_success", 341905804, 0.0);
    let (profit, reason) = F::evaluate_patched_control_measurement(
        Some(&calibration),
        CETUS,
        341905804,
        &calibration_verdict,
    );
    assert_eq!(
        profit, None,
        "the real calibration must not create a measured zero loss"
    );
    assert_eq!(reason, "e2_gate_eligible_false");
}

#[test]
fn pkg175_t8_second_path_measurement_fails_closed_on_zero_or_mismatched_checkpoints() {
    let att = target_bound_attestation();

    let verdict = patched_verdict(true, "vm_success", 0, 0.0);
    let (profit, reason) =
        F::evaluate_patched_control_measurement(Some(&att), CETUS, 341905796, &verdict);
    assert_eq!(profit, None);
    assert_eq!(reason, "patched_control_verified_checkpoint_missing");

    let verdict = patched_verdict(true, "vm_success", 341905796, 0.0);
    let (profit, reason) = F::evaluate_patched_control_measurement(Some(&att), CETUS, 0, &verdict);
    assert_eq!(
        profit, None,
        "expected_checkpoint=0 must not bypass checkpoint binding"
    );
    assert_eq!(reason, "patched_control_checkpoint_missing");

    let mut zero_att = att.clone();
    zero_att["checkpoint_9006"] = json!(0);
    let (profit, reason) =
        F::evaluate_patched_control_measurement(Some(&zero_att), CETUS, 341905796, &verdict);
    assert_eq!(
        profit, None,
        "checkpoint_9006=0 must not bypass checkpoint binding"
    );
    assert_eq!(reason, "patched_control_checkpoint_missing");

    let mismatched_verdict = patched_verdict(true, "vm_success", 341905804, 0.0);
    let (profit, reason) =
        F::evaluate_patched_control_measurement(Some(&att), CETUS, 341905796, &mismatched_verdict);
    assert_eq!(profit, None);
    assert_eq!(reason, "patched_control_verified_checkpoint_mismatch");

    let mut mismatched_att = att.clone();
    mismatched_att["checkpoint_9006"] = json!(341905804);
    let (profit, reason) =
        F::evaluate_patched_control_measurement(Some(&mismatched_att), CETUS, 341905796, &verdict);
    assert_eq!(profit, None);
    assert_eq!(reason, "patched_control_checkpoint_mismatch");
}

#[test]
fn pkg175_t8_measurement_blocks_attestation_and_verdict_on_b_but_job_on_a() {
    let mut att = target_bound_attestation();
    att["checkpoint_9006"] = json!(341905804);
    let verdict = patched_verdict(true, "property_violation_confirmed", 341905804, 0.0);
    let (profit, reason) =
        F::evaluate_patched_control_measurement(Some(&att), CETUS, 341905796, &verdict);
    assert_eq!(
        profit, None,
        "A != B must fail even when attestation and verdict agree on B"
    );
    assert_eq!(reason, "patched_control_checkpoint_mismatch");
}

#[test]
fn pkg175_t8_second_path_measurement_rejects_no_effects_and_grpc_errors() {
    let att = target_bound_attestation();
    for grpc_status in ["vm_success_no_effects", "grpc_error"] {
        // Keep technical_verified=true deliberately: the helper itself must enforce the concrete
        // effect status and must not rely on a caller having already classified the verdict.
        let verdict = patched_verdict(true, grpc_status, 341905796, 0.0);
        let (profit, reason) =
            F::evaluate_patched_control_measurement(Some(&att), CETUS, 341905796, &verdict);
        assert_eq!(
            profit, None,
            "{grpc_status} must never become measured patched profit"
        );
        assert_eq!(reason, "patched_control_concrete_effect_missing");
    }
}

#[test]
fn pkg175_t8_second_path_measurement_accepts_a_real_target_bound_control() {
    let att = target_bound_attestation();
    for delta in [0.0, 12.5] {
        let verdict = patched_verdict(true, "vm_success", 341905796, delta);
        let (profit, reason) =
            F::evaluate_patched_control_measurement(Some(&att), CETUS, 341905796, &verdict);
        assert_eq!(
            profit,
            Some(delta),
            "a real target-bound control must remain measurable"
        );
        assert_eq!(reason, "ok");
    }
}

#[test]
fn pkg175_t8_simulation_rejects_missing_or_changed_snapshot_identity() {
    let pre = service_info(341905796);
    assert_eq!(
        F::validate_simulation_snapshot_identity(&pre, &pre),
        Ok(341905796)
    );
    let mut chain_id_changed = pre.clone();
    chain_id_changed.chain_id = "deadbeef".to_string();
    assert!(F::validate_simulation_snapshot_identity(&pre, &chain_id_changed).is_err());
    let mut chain_changed = pre.clone();
    chain_changed.chain = "testnet".to_string();
    assert!(F::validate_simulation_snapshot_identity(&pre, &chain_changed).is_err());
    let mut epoch_changed = pre.clone();
    epoch_changed.epoch += 1;
    assert!(F::validate_simulation_snapshot_identity(&pre, &epoch_changed).is_err());
    let checkpoint_changed = service_info(341905804);
    assert!(F::validate_simulation_snapshot_identity(&pre, &checkpoint_changed).is_err());
    let mut missing = pre.clone();
    missing.chain_id.clear();
    assert_eq!(
        F::validate_simulation_snapshot_identity(&pre, &missing),
        Err("simulation_snapshot_identity_missing".to_string())
    );
}

#[test]
fn pkg175_t8_plain_success_is_control_measurement_not_violation_witness() {
    let normal_events = [json!({"event_type": "coin_received", "amount": 1})];
    assert!(!F::has_explicit_property_bound_violation(
        &normal_events,
        "PROP_SWAP"
    ));
    assert!(!F::fork_status_is_independent_violation_witness(
        "vm_success"
    ));
    assert!(F::has_explicit_property_bound_violation(
        &[json!({"property_id": "PROP_SWAP", "violation": true})],
        "PROP_SWAP"
    ));
    assert!(!F::has_explicit_property_bound_violation(
        &[json!({"property_id": "OTHER", "violation": true})],
        "PROP_SWAP"
    ));
    assert!(F::fork_status_is_independent_violation_witness(
        "property_violation_confirmed"
    ));
    assert!(F::fork_status_is_independent_violation_witness(
        "defect_abort_confirmed"
    ));

    let att = target_bound_attestation();
    let normal_success = patched_verdict(false, "vm_success", 341905796, 0.0);
    let (profit, reason) =
        F::evaluate_patched_control_measurement(Some(&att), CETUS, 341905796, &normal_success);
    assert_eq!(
        profit,
        Some(0.0),
        "patched SUCCESS remains a negative control"
    );
    assert_eq!(reason, "ok");
}

#[test]
fn pkg175_t8_harvested_ptb_requires_exact_job_and_witness_binding() {
    let expected = HarvestedPtbJobBinding::new(CETUS, "pool", "swap", "PROP_SWAP", "JOB-42");
    let valid = json!({
        "package_digest": CETUS,
        "target_module": "pool",
        "target_function": "swap",
        "property_id": "PROP_SWAP",
        "witness_id": "JOB-42",
        "sequence": {"inputs": [], "commands": [
            {"MoveCall": {"package": CETUS, "module": "pool", "function": "swap"}}
        ]}
    });
    let valid_raw = serde_json::to_string(&valid).unwrap();
    assert_eq!(
        validate_harvested_ptb_job_binding(&valid_raw, &expected),
        Ok(())
    );

    let mut wrong_call = valid.clone();
    wrong_call["sequence"]["commands"][0]["MoveCall"]["function"] = json!("bar");
    assert_eq!(
        validate_harvested_ptb_job_binding(&serde_json::to_string(&wrong_call).unwrap(), &expected),
        Err("harvested_ptb_call_target_mismatch".to_string()),
        "a foo job must never harvest a bar PTB"
    );
    for (field, wrong) in [
        ("package_digest", "0xdeadbeef"),
        ("target_module", "other"),
        ("target_function", "other"),
        ("property_id", "OTHER"),
        ("witness_id", "OTHER-JOB"),
    ] {
        let mut mismatch = valid.clone();
        mismatch[field] = json!(wrong);
        assert!(validate_harvested_ptb_job_binding(
            &serde_json::to_string(&mismatch).unwrap(),
            &expected
        )
        .is_err());
    }
    for field in [
        "package_digest",
        "target_module",
        "target_function",
        "property_id",
        "witness_id",
    ] {
        let mut missing = valid.clone();
        missing.as_object_mut().unwrap().remove(field);
        assert!(validate_harvested_ptb_job_binding(
            &serde_json::to_string(&missing).unwrap(),
            &expected
        )
        .is_err());
    }
}

#[test]
fn pkg175_t8_main_never_promotes_from_persisted_patched_profit() {
    let main = include_str!("../src/main.rs");
    assert!(
        !main.contains("get_measured_patched_control_profit("),
        "persisted patched profits are historical telemetry and must not feed queue/Gate-D evidence"
    );
    assert!(
        main.contains("let mut measured_patched_profit = None;"),
        "Gate-D must start without inherited patched-profit evidence"
    );
    assert_eq!(
        main.matches("evaluate_patched_control_measurement(")
            .count(),
        2,
        "queue and Gate-D must both use the fresh attested measurement helper"
    );
}
