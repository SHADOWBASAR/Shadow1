//! G0 interface contract tests (Rust side) - E1 OFFLINE UNIT/CONTRACT ONLY.
//!
//! These tests exercise the REAL exported interfaces and never fabricate a
//! live VM1/VM2 result (no build/run is claimed here):
//!   * Object-ABI multi-hop seeds: `ParallaxForkRunner::build_abi_multistep_ptb_bcs`
//!     + `AbiPtbMoveCallStep` + `CapabilityGuard` (Package/Module/Function
//!     binding; an unbound/struct-as-function step fails closed - no unbound PTB).
//!   * Cross-node PTB seed binding: `SynthesizedCrossProtocolPtbSeed.checkpoint`
//!     + `MultiProtocolAggregator::deduplicate_ptb_seeds_with_hdc4096` (identical
//!     seeds on VM1->VM2 re-delivery dedupe to ONE - no duplicate PTB/reward).
//!   * T8 false-promotion: LINKS (does not duplicate) the existing regression
//!     `rust_controller/tests/pkg175_t8_false_promotion_fix.rs` and the exported
//!     `FullForkPtbVerifier::evaluate_patched_control_gate` contract.
//!   * R2 closure (2026-12-31), each with negative tests: a patched control must be
//!     CLEAN (violation/defect-abort statuses are never a measured control); the
//!     queue-drain unpatched secondary replay is checkpoint-bound to the queue job;
//!     the verification-side harvest binding uses the ORIGINAL witness id (never the
//!     validation job id); native crash/trace BCS candidates are harvested under the
//!     full five-field binding (no weakening); the Gate-D module binding resolves the
//!     bare module from the qualified module id; and the concolic seed persists the
//!     canonical property id separate from the artifact name.
//!
//! The VM2 run commands are recorded in
//! `docs/reports/2026-12-30-g0-interface-contract-tests.json`.
//! E2 = 0, E3 = 0, full_loop_accepted = false.

use serde_json::json;
use shadow_rust_controller::framework_adapters::{
    validate_harvested_ptb_job_binding, FullForkPtbVerificationRecord, FullForkPtbVerifier,
    HarvestedPtbJobBinding,
};
use shadow_rust_controller::multi_protocol_aggregator::{
    MultiProtocolAggregator, SynthesizedCrossProtocolPtbSeed,
};
use shadow_rust_controller::parallax_fork::{
    AbiPtbMoveCallStep, CapabilityGuard, ParallaxForkRunner,
};

/// R2 (2026-12-31) source contracts that live in the binary target (main.rs) and can
/// only be linked (not imported) from these integration tests.
const MAIN_SRC: &str = include_str!("../src/main.rs");

/// Cetus CLMM mainnet package digest used across the PARALLAX fixtures.
const CETUS_PACKAGE: &str = "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb";
/// Canonical PKG-165/175 checkpoint pinned in the closed-loop fixtures.
const G0_CHECKPOINT: u64 = 341_905_794;
const SHARED_OBJ: &str = "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f";

fn g0_inputs() -> Vec<serde_json::Value> {
    vec![
        json!({"SharedObject": {"id": SHARED_OBJ, "initial_shared_version": 15793310, "mutable": false}}),
        json!({"Pure": [1, 0, 0, 0, 0, 0, 0, 0]}),
    ]
}

// ---------------------------------------------------------------------------
// (4) Object-ABI multi-hop seeds: Package/Module/Function binding
// ---------------------------------------------------------------------------
#[test]
fn g0_abi_multistep_binds_package_module_function_and_threads_result() {
    let steps = vec![
        AbiPtbMoveCallStep {
            package_id: CETUS_PACKAGE.to_string(),
            module: "pool".to_string(),
            function: "flash_swap".to_string(),
            type_arguments: vec!["0x2::sui::SUI".to_string()],
            param_types: vec![
                "&GlobalConfig".to_string(),
                "u64".to_string(),
                "&mut TxContext".to_string(),
            ],
            arguments: vec![
                json!({"Input": 0}),
                json!({"Input": 1}),
                json!("&mut TxContext"),
            ],
        },
        AbiPtbMoveCallStep {
            package_id: CETUS_PACKAGE.to_string(),
            module: "pool".to_string(),
            function: "repay_flash_swap".to_string(),
            type_arguments: vec!["0x2::sui::SUI".to_string()],
            param_types: vec![
                "&GlobalConfig".to_string(),
                "Balance<0x2::sui::SUI>".to_string(),
                "&TxContext".to_string(),
            ],
            arguments: vec![
                json!({"Input": 0}),
                json!({"NestedResult": [0, 0]}),
                json!({"TxContext": true}),
            ],
        },
    ];
    let bcs = ParallaxForkRunner::build_abi_multistep_ptb_bcs(&g0_inputs(), &steps, None)
        .expect("a bound 2-step ABI PTB must serialize to unsigned BCS TransactionData::V1");
    // structural TransactionData::V1 (>=50 bytes, [0x00,0x00] header, not ASCII text)
    assert!(ParallaxForkRunner::is_structural_transaction_data_v1(&bcs));
    // module + function are bound as BCS identifiers (real call targets)
    assert!(bcs.windows("pool".len()).any(|w| w == b"pool"));
    assert!(bcs.windows("flash_swap".len()).any(|w| w == b"flash_swap"));
    assert!(bcs
        .windows("repay_flash_swap".len())
        .any(|w| w == b"repay_flash_swap"));
    // NestedResult(0, 0) wire bytes thread the producer result into the consumer
    let nested_0_0 = [0x03u8, 0x00, 0x00, 0x00, 0x00];
    assert!(
        bcs.windows(nested_0_0.len()).any(|w| w == nested_0_0),
        "NestedResult(0,0) must be BCS-encoded for the consumer command"
    );
}

#[test]
fn g0_abi_multistep_fails_closed_on_unbound_call_target() {
    // no steps -> no PTB
    assert!(ParallaxForkRunner::build_abi_multistep_ptb_bcs(&g0_inputs(), &[], None).is_none());
    // struct/type-as-function (unbound call target) is refused by the capability guard
    assert!(CapabilityGuard::is_struct_or_type_identifier(
        "FlashSwapReceipt"
    ));
    assert!(!CapabilityGuard::is_valid_callable_function_name(
        "FlashSwapReceipt"
    ));
    assert!(!CapabilityGuard::is_valid_callable_function_name(""));
    let bad = AbiPtbMoveCallStep {
        package_id: CETUS_PACKAGE.to_string(),
        module: "pool".to_string(),
        function: "FlashSwapReceipt<0x2::sui::SUI>".to_string(),
        type_arguments: vec![],
        param_types: vec![],
        arguments: vec![],
    };
    assert!(
        ParallaxForkRunner::build_abi_multistep_ptb_bcs(&g0_inputs(), &[bad], None).is_none(),
        "a struct/type-as-function step must never build an unbound PTB"
    );
    // raw scalar / empty blobs are never structural TransactionData::V1
    assert!(!ParallaxForkRunner::is_structural_transaction_data_v1(&[]));
    assert!(!ParallaxForkRunner::is_structural_transaction_data_v1(
        &vec![0u8; 32]
    ));
}

// ---------------------------------------------------------------------------
// Cross-node seed binding + idempotent dedup
// ---------------------------------------------------------------------------
/// R2 (2026-12-31): the checkpoint-binding contract is ISOLATED from the dedup
/// contract so a regression in one can never mask the other.
#[test]
fn g0_seed_checkpoint_binding_keeps_distinct_checkpoints() {
    let mk = |cp: u64| SynthesizedCrossProtocolPtbSeed {
        seed_id: format!("cross_protocol_ptb_autocombo_1_cp{}", cp),
        file_path: format!(
            "/srv/shadow/prod/ipc/cross_protocol_ptb_autocombo_1_cp{}.json",
            cp
        ),
        protocols: vec!["navi_prime".to_string(), "cetus_clmm".to_string()],
        checkpoint: cp,
        command_count: 3,
        shared_object_ids: vec![SHARED_OBJ.to_string()],
        bcs_ready: true,
    };
    // changing ONLY the checkpoint binding keeps both seeds
    let distinct_checkpoints = MultiProtocolAggregator::deduplicate_ptb_seeds_with_hdc4096(
        vec![mk(G0_CHECKPOINT), mk(G0_CHECKPOINT + 1)],
        640,
    );
    assert_eq!(
        distinct_checkpoints.len(),
        2,
        "different checkpoint bindings must not collapse into one replay seed"
    );
    assert!(distinct_checkpoints
        .iter()
        .any(|seed| seed.checkpoint == G0_CHECKPOINT));
    assert!(distinct_checkpoints
        .iter()
        .any(|seed| seed.checkpoint == G0_CHECKPOINT + 1));
}

#[test]
fn g0_ptb_seed_redelivery_deduplicates_to_one() {
    let mk = |cp: u64| SynthesizedCrossProtocolPtbSeed {
        seed_id: format!("cross_protocol_ptb_autocombo_1_cp{}", cp),
        file_path: format!(
            "/srv/shadow/prod/ipc/cross_protocol_ptb_autocombo_1_cp{}.json",
            cp
        ),
        protocols: vec!["navi_prime".to_string(), "cetus_clmm".to_string()],
        checkpoint: cp,
        command_count: 3,
        shared_object_ids: vec![SHARED_OBJ.to_string()],
        bcs_ready: true,
    };
    // VM1->VM2 double delivery of the SAME seed dedupes to exactly ONE
    let delivered_twice = vec![mk(G0_CHECKPOINT), mk(G0_CHECKPOINT)];
    let deduped = MultiProtocolAggregator::deduplicate_ptb_seeds_with_hdc4096(delivered_twice, 640);
    assert_eq!(
        deduped.len(),
        1,
        "identical seeds must dedupe (no duplicate PTB)"
    );
    assert_eq!(deduped[0].checkpoint, G0_CHECKPOINT);
}

// ---------------------------------------------------------------------------
// (R2 2026-12-31) Clean patched control, checkpoint-bound secondary, original
// witness id, native crash/trace harvest, Gate-D bare module resolution
// ---------------------------------------------------------------------------
fn r2_target_bound_attestation() -> serde_json::Value {
    json!({
        "e2_gate_eligible": true,
        "target_pkg_id": CETUS_PACKAGE,
        "checkpoint_9006": G0_CHECKPOINT,
        "compiled_patch": {
            "expected_patch_digest": "5aa1c0ffee0000000000000000000000000000000000000000000000000000abcd"
        },
        "version_guard": { "checkpoint_match": true }
    })
}

fn r2_fork_verdict(
    grpc_status: &str,
    verified_at_checkpoint: u64,
) -> FullForkPtbVerificationRecord {
    FullForkPtbVerificationRecord {
        candidate_id: "g0_r2_verdict".to_string(),
        fork_endpoint: "http://127.0.0.1:9006".to_string(),
        defect_class_id: "B1_State_Reversion_Bypass".to_string(),
        execution_status: "TECHNICAL_WITNESS_CONFIRMED".to_string(),
        net_balance_delta_usd: 0.0,
        ptb_commands_executed: 2,
        kuzu_cfg_edge_updated: true,
        cognee_feedback_delta: 0.0,
        verified_at_checkpoint,
        technical_verified: true,
        economic_bounty_eligible: false,
        grpc_status: grpc_status.to_string(),
        vm_error_detail: None,
        gas_computation_cost: 1,
        events_count: 1,
    }
}

/// NEGATIVE: a patched control that still confirms the property violation or a
/// targeted defect abort proves the patch is NOT clean and must never be accepted
/// as a measured patched control (no ZERO_LOSS_PASS / REPRODUCED_FP promotion).
/// (The base gate/measurement contract is owned by pkg175_t8_false_promotion_fix.rs;
/// this test owns the NEW R2 negative contract and duplicates no T8 assertion.)
#[test]
fn g0_patched_control_rejects_violation_and_abort_statuses_as_clean_control() {
    let att = r2_target_bound_attestation();
    for unclean in ["property_violation_confirmed", "defect_abort_confirmed"] {
        let (profit, reason) = FullForkPtbVerifier::evaluate_patched_control_measurement(
            Some(&att),
            CETUS_PACKAGE,
            G0_CHECKPOINT,
            &r2_fork_verdict(unclean, G0_CHECKPOINT),
        );
        assert_eq!(
            profit, None,
            "{unclean} on the patched fork must never become a measured control"
        );
        assert_eq!(reason, "patched_control_violation_status_not_clean");
    }
    // a clean patched SUCCESS remains measurable (the negative control)
    let (profit, reason) = FullForkPtbVerifier::evaluate_patched_control_measurement(
        Some(&att),
        CETUS_PACKAGE,
        G0_CHECKPOINT,
        &r2_fork_verdict("vm_success", G0_CHECKPOINT),
    );
    assert_eq!(profit, Some(0.0));
    assert_eq!(reason, "ok");
}

/// NEGATIVE: the queue-drain unpatched secondary replay only forms the disjoint
/// second witness when it is checkpoint-bound to the queue job's pinned checkpoint.
#[test]
fn g0_unpatched_secondary_witness_requires_exact_job_checkpoint_binding() {
    let bound_at = |cp: u64| {
        FullForkPtbVerifier::unpatched_secondary_witness_bound_to_job_checkpoint(
            &r2_fork_verdict("vm_success", cp),
            G0_CHECKPOINT,
        )
    };
    assert!(bound_at(G0_CHECKPOINT), "a matching checkpoint binds");
    assert!(
        !bound_at(0),
        "a secondary replay without a verified checkpoint never binds"
    );
    assert!(
        !bound_at(G0_CHECKPOINT + 1),
        "a secondary replay answered at another checkpoint never forms the job pair"
    );
    assert!(!FullForkPtbVerifier::unpatched_secondary_witness_bound_to_job_checkpoint(
        &r2_fork_verdict("vm_success", G0_CHECKPOINT),
        0,
    ));
    assert!(!FullForkPtbVerifier::unpatched_secondary_witness_bound_to_job_checkpoint(
        &r2_fork_verdict("grpc_error", G0_CHECKPOINT),
        G0_CHECKPOINT,
    ));
    let mut unverified = r2_fork_verdict("vm_success", G0_CHECKPOINT);
    unverified.technical_verified = false;
    assert!(!FullForkPtbVerifier::unpatched_secondary_witness_bound_to_job_checkpoint(
        &unverified,
        G0_CHECKPOINT,
    ));
}

/// POSITIVE + NEGATIVE: native crash/trace PTB candidates (explicit embedded BCS,
/// no encoded commands) are harvested UNDER the full five-field binding; nothing
/// becomes optional and docs with encoded commands keep the exact MoveCall check.
#[test]
fn g0_native_crash_bcs_is_harvested_under_the_full_job_binding() {
    // a REAL unsigned BCS TransactionData::V1 payload (same builder as the ABI test)
    let steps = vec![
        AbiPtbMoveCallStep {
            package_id: CETUS_PACKAGE.to_string(),
            module: "pool".to_string(),
            function: "flash_swap".to_string(),
            type_arguments: vec!["0x2::sui::SUI".to_string()],
            param_types: vec![
                "&GlobalConfig".to_string(),
                "u64".to_string(),
                "&mut TxContext".to_string(),
            ],
            arguments: vec![
                json!({"Input": 0}),
                json!({"Input": 1}),
                json!("&mut TxContext"),
            ],
        },
        AbiPtbMoveCallStep {
            package_id: CETUS_PACKAGE.to_string(),
            module: "pool".to_string(),
            function: "repay_flash_swap".to_string(),
            type_arguments: vec!["0x2::sui::SUI".to_string()],
            param_types: vec![
                "&GlobalConfig".to_string(),
                "Balance<0x2::sui::SUI>".to_string(),
                "&TxContext".to_string(),
            ],
            arguments: vec![
                json!({"Input": 0}),
                json!({"NestedResult": [0, 0]}),
                json!({"TxContext": true}),
            ],
        },
    ];
    let bcs = ParallaxForkRunner::build_abi_multistep_ptb_bcs(&g0_inputs(), &steps, None)
        .expect("a bound 2-step ABI PTB must serialize to unsigned BCS TransactionData::V1");
    let bcs_hex: String = bcs.iter().map(|b| format!("{b:02x}")).collect();
    let original_witness = "MISSION-cetus_clmm-7";
    let native = json!({
        "package_digest": CETUS_PACKAGE,
        "target_module": "pool",
        "target_function": "flash_swap",
        "property_id": "PROP_CETUS_001",
        "witness_id": original_witness,
        "bcs_tx_hex": bcs_hex,
    });
    let native_raw = serde_json::to_string(&native).unwrap();
    // POSITIVE: bound through the ORIGINAL witness id the native crash doc harvests
    let bound = HarvestedPtbJobBinding::for_original_witness(
        CETUS_PACKAGE,
        "pool",
        "flash_swap",
        "PROP_CETUS_001",
        original_witness,
    );
    assert_eq!(validate_harvested_ptb_job_binding(&native_raw, &bound), Ok(()));
    // NEGATIVE: the same doc is NOT harvestable under a validation job id
    let validation_job_binding = HarvestedPtbJobBinding::for_original_witness(
        CETUS_PACKAGE,
        "pool",
        "flash_swap",
        "PROP_CETUS_001",
        "JOB-EXEC-4242-7-999",
    );
    assert!(
        validate_harvested_ptb_job_binding(&native_raw, &validation_job_binding).is_err(),
        "a doc persisted under the original witness id must never be harvested under a validation job id"
    );
    // NEGATIVE: no weakened binding - every metadata field stays mandatory
    for field in [
        "package_digest",
        "target_module",
        "target_function",
        "property_id",
        "witness_id",
    ] {
        let mut stripped = native.clone();
        stripped.as_object_mut().unwrap().remove(field);
        assert!(
            validate_harvested_ptb_job_binding(
                &serde_json::to_string(&stripped).unwrap(),
                &bound
            )
            .is_err(),
            "native crash harvest without {field} must fail closed"
        );
    }
    // NEGATIVE: a wrong module identity is refused
    let mut wrong_module = native.clone();
    wrong_module["target_module"] = json!("other");
    assert!(validate_harvested_ptb_job_binding(
        &serde_json::to_string(&wrong_module).unwrap(),
        &bound
    )
    .is_err());
    // NEGATIVE: docs with encoded commands keep the exact MoveCall-target check
    let mut with_commands = native.clone();
    with_commands["sequence"] = json!({
        "inputs": [],
        "commands": [
            {"MoveCall": {"package": CETUS_PACKAGE, "module": "other", "function": "flash_swap"}}
        ]
    });
    assert_eq!(
        validate_harvested_ptb_job_binding(&serde_json::to_string(&with_commands).unwrap(), &bound),
        Err("harvested_ptb_call_target_mismatch".to_string())
    );
}

/// Gate-D module binding: the finding's qualified 'protocol::module::function' id
/// resolves to the bare module the persisted docs carry.
#[test]
fn g0_gate_d_module_binding_resolves_bare_module_from_qualified_id() {
    assert_eq!(
        FullForkPtbVerifier::bare_module_from_qualified_module_id("cetus_clmm::pool::flash_swap"),
        "pool"
    );
    assert_eq!(
        FullForkPtbVerifier::bare_module_from_qualified_module_id("pool::flash_swap"),
        "pool"
    );
    assert_eq!(
        FullForkPtbVerifier::bare_module_from_qualified_module_id("pool"),
        "pool"
    );
    // source contract: Gate-D actually resolves the finding's qualified module id
    assert!(
        MAIN_SRC.contains("bare_module_from_qualified_module_id(&vf.target_module)"),
        "the Gate-D harvest binding must resolve the bare module from the qualified module id"
    );
}

/// Source contract: the CANONICAL property id is persisted separate from the
/// concolic artifact name (no suffix-conflated property ids, no provenance sniffing).
#[test]
fn g0_concolic_seed_persists_canonical_property_id_separate_from_artifact_name() {
    assert!(
        !MAIN_SRC.contains("{}_concolic"),
        "the concolic artifact suffix must never be conflated into a persisted property id"
    );
    assert!(
        !MAIN_SRC.contains(".ends_with(\"_concolic\")"),
        "the provenance must come from the explicit artifact kind, not a property-id suffix sniff"
    );
    assert!(
        MAIN_SRC.contains("artifact_kind: &str"),
        "the persist functions must carry the artifact kind explicitly"
    );
    assert!(
        MAIN_SRC.contains("artifact_kind.eq_ignore_ascii_case(\"concolic\")"),
        "the concolic artifact name is derived from the explicit artifact kind"
    );
    assert!(
        MAIN_SRC.contains("let pers2_property = compiled_artifacts.property_id.clone();"),
        "the concolic persistence must pass the CANONICAL property id"
    );
    assert!(
        MAIN_SRC.contains("\"artifact_kind\": artifact_kind"),
        "the persisted IPC payload must record the artifact kind next to the canonical property id"
    );
}

/// Source contract: exactly the three verification-side harvest bindings (queue
/// drain proto + module resolution, Gate-D) use the original-witness constructor;
/// the producing mission arms keep their mission-key binding via ::new.
#[test]
fn g0_verification_harvest_bindings_use_the_original_witness_id() {
    assert_eq!(
        MAIN_SRC.matches("for_original_witness(").count(),
        3,
        "queue drain (proto + module) and Gate-D must bind the ORIGINAL witness id"
    );
    assert!(MAIN_SRC.contains("HarvestedPtbJobBinding::new("));
    assert!(
        !MAIN_SRC.contains("vf.job_id.clone(),\n                        );"),
        "no verification binding may pass the validation job id as the witness id"
    );
}

// ---------------------------------------------------------------------------
// (5) T8 false-promotion: LINK the existing contract (do not duplicate it)
// ---------------------------------------------------------------------------
/// The T8 false-promotion contract is owned by the existing regression file; this
/// test only LINKS it and proves the gate symbol is still exported.
const T8_CONTRACT_SRC: &str = include_str!("pkg175_t8_false_promotion_fix.rs");

#[test]
fn g0_t8_false_promotion_contract_is_linked_not_duplicated() {
    assert!(
        T8_CONTRACT_SRC.contains("pkg175_t8_gate_blocks_the_real_9006_calibration_attestation"),
        "the existing T8 false-promotion regression must remain the owner of the assertions"
    );
    assert!(T8_CONTRACT_SRC.contains("evaluate_patched_control_gate"));
    // compile-time link to the exported gate (the contract the existing test asserts)
    let gate: fn(Option<&serde_json::Value>, &str, u64) -> (bool, String) =
        FullForkPtbVerifier::evaluate_patched_control_gate;
    let _ = gate;
}
