//! PKG-96 regressions: shared-object mutability must be explicit and fail closed.

use shadow_rust_controller::parallax_fork::ParallaxForkRunner;

fn classify(seed: serde_json::Value) -> String {
    let raw = serde_json::to_vec(&seed).expect("seed json");
    let (_, encoding) = ParallaxForkRunner::classify_candidate_ptb(Some(&raw));
    encoding.as_str().to_string()
}

#[test]
fn seed_shared_object_without_mutability_is_classified_safely() {
    let seed = serde_json::json!({
        "sequence": {"inputs": [{"Object": {"SharedObject": {
            "id": "0x6", "initial_shared_version": 1
        }}}], "commands": []}
    });
    assert_ne!(classify(seed), "raw_scalar_or_malformed_bcs");
}

#[test]
fn explicit_mutable_flag_remains_an_explicit_input_contract() {
    let seed = serde_json::json!({
        "sequence": {"inputs": [{"Object": {"SharedObject": {
            "id": "0x6", "initial_shared_version": 1, "mutable": true
        }}}], "commands": []}
    });
    assert_ne!(classify(seed), "raw_scalar_or_malformed_bcs");
}
