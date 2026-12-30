// PKG175-T8-FALSE-PROMOTION-FIX tests: the coupled `:9006` patched control may only be
// treated as a positive effect when it is a PROVEN, e2-gate-eligible, checkpoint-matched,
// compiled-patch-bound control whose target is bound to the job package digest.
use serde_json::json;
use shadow_rust_controller::framework_adapters::{
    FullForkPtbVerificationRecord, FullForkPtbVerifier as F,
};

const CETUS: &str = "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb";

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
        "compiled_patch": "0x5aa1c0ffee0000000000000000000000000000000000000000000000000000abcd",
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
            Some(&mk(false, true, json!("0xabc"), CETUS, 341905796)),
            CETUS,
            341905796
        )
        .1,
        "e2_gate_eligible_false"
    );
    assert_eq!(
        F::evaluate_patched_control_gate(
            Some(&mk(true, false, json!("0xabc"), CETUS, 341905796)),
            CETUS,
            341905796
        )
        .1,
        "checkpoint_match_false"
    );
    assert_eq!(
        F::evaluate_patched_control_gate(
            Some(&mk(true, true, json!(""), CETUS, 341905796)),
            CETUS,
            341905796
        )
        .1,
        "compiled_patch_digest_empty"
    );
    assert_eq!(
        F::evaluate_patched_control_gate(
            Some(&mk(true, true, json!("0xabc"), "0xdeadbeef", 341905796)),
            CETUS,
            341905796
        )
        .1,
        "patched_control_target_not_bound_to_job_digest"
    );
    assert_eq!(
        F::evaluate_patched_control_gate(
            Some(&mk(true, true, json!("0xabc"), CETUS, 341905804)),
            CETUS,
            341905796
        )
        .1,
        "patched_control_checkpoint_mismatch"
    );
}

#[test]
fn pkg175_t8_gate_accepts_a_real_target_bound_control() {
    let att = json!({
        "e2_gate_eligible": true,
        "target_pkg_id": CETUS,
        "checkpoint_9006": 341905796,
        "compiled_patch": "0x5aa1c0ffee0000000000000000000000000000000000000000000000000000abcd",
        "version_guard": { "checkpoint_match": true }
    });
    let (ok, reason) = F::evaluate_patched_control_gate(Some(&att), CETUS, 341905796);
    assert!(ok, "a proven target-bound control must pass: {reason}");
    assert_eq!(reason, "ok");
}

#[test]
fn pkg175_t8_only_concrete_effects_are_positive() {
    for ok in ["vm_success", "defect_abort_confirmed"] {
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
