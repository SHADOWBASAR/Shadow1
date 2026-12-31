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
//!
//! The VM2 run commands are recorded in
//! `docs/reports/2026-12-30-g0-interface-contract-tests.json`.
//! E2 = 0, E3 = 0, full_loop_accepted = false.

use serde_json::json;
use shadow_rust_controller::framework_adapters::FullForkPtbVerifier;
use shadow_rust_controller::multi_protocol_aggregator::{
    MultiProtocolAggregator, SynthesizedCrossProtocolPtbSeed,
};
use shadow_rust_controller::parallax_fork::{
    AbiPtbMoveCallStep, CapabilityGuard, ParallaxForkRunner,
};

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
#[test]
fn g0_seed_checkpoint_binding_and_no_duplicate_seeds() {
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
    // Behavior on the generated seeds: changing ONLY the checkpoint binding keeps both seeds,
    // while the identical VM1->VM2 redelivery below still deduplicates to one.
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
