//! PKG162-ALGEBRA-B (B3): real Movy parser ingestion of ring-resonance
//! control artifacts -> MagicNumberPool value growth.
//!
//! The artifact contract is emitted by rust_controller ring_resonance:
//! magic_numbers are NUMERIC decimal strings (Movy push_magic_number_value
//! accepts numeric JSON, decimal u64/u128/U256 strings and 0x/#x hex), while
//! metadata never enters the pool. package_digest/checkpoint are never
//! aliased onto source_sha256/generation.

use movy_fuzz::input::parse_targeted_solver_witnesses_str;

const RING_ARTIFACT: &str = r#"{
  "schema_version": "shadow-movy-ipc-v1",
  "control_channel": "ipc_movy_control",
  "target_hint": "rate_math::scale_basis_points",
  "target_module": "rate_math",
  "target_function": "scale_basis_points",
  "source_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "smt2_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "generation": 3,
  "magic_numbers": ["30", "100"],
  "production_activation": false
}"#;

#[test]
fn pkg162_ring_magic_numbers_grow_real_movy_pool() {
    let witnesses = parse_targeted_solver_witnesses_str(RING_ARTIFACT);
    assert_eq!(witnesses.len(), 1);
    let wit = &witnesses[0];
    assert_eq!(wit.target_module, "rate_math");
    assert_eq!(wit.target_function, "scale_basis_points");
    assert!(wit.is_targeted());
    // Provenance is never aliased: the Python single-writer owns the real
    // package_digest binding and the Movy checkpoint stays unset.
    assert!(wit.package_digest.is_empty());
    assert_eq!(wit.checkpoint, None);
    // Both decimal entries parse as u64: each grows values_u64 AND values_u128.
    assert_eq!(wit.values_u64.len(), 2);
    assert_eq!(wit.values_u128.len(), 2);
    assert_eq!(wit.values_u256.len(), 0);
    assert!(wit.generic_values.is_empty());
    assert_eq!(wit.values_u64[0], 30u64.to_le_bytes().to_vec());
    assert_eq!(wit.values_u64[1], 100u64.to_le_bytes().to_vec());
}

#[test]
fn pkg162_ring_metadata_strings_add_zero_movy_pool_values() {
    // key=value metadata strings and empty entries are NOT pool values: the
    // real parser ignores them and drops witnesses whose value lanes are all
    // empty (input.rs, final non-empty-lane guard), so no witness is emitted.
    let metadata_only =
        r#"{ "magic_numbers": ["ring_rate=3/10", "ring_tau=1", ""] }"#;
    let witnesses = parse_targeted_solver_witnesses_str(metadata_only);
    assert!(witnesses.is_empty(), "metadata must not create a witness");
}

#[test]
fn pkg162_ring_metadata_mixed_with_numbers_preserves_exact_value_lanes() {
    // Keep a non-empty witness so checking metadata exclusion is not vacuous:
    // numeric values survive unchanged, with no metadata-derived extra values.
    let mixed = RING_ARTIFACT.replace(
        r#"["30", "100"]"#,
        r#"["30", "ring_rate=3/10", "100", "ring_tau=1", ""]"#,
    );
    assert_ne!(mixed, RING_ARTIFACT);
    let baseline = parse_targeted_solver_witnesses_str(RING_ARTIFACT);
    let witnesses = parse_targeted_solver_witnesses_str(&mixed);
    assert_eq!(baseline.len(), 1);
    assert_eq!(witnesses.len(), 1);
    let wit = &witnesses[0];
    let reference = &baseline[0];
    assert_eq!(wit.values_u64, reference.values_u64);
    assert_eq!(wit.values_u128, reference.values_u128);
    assert_eq!(wit.values_u256, reference.values_u256);
    assert_eq!(wit.generic_values, reference.generic_values);
    assert_eq!(wit.target_module, reference.target_module);
    assert_eq!(wit.target_function, reference.target_function);
    assert!(wit.is_targeted());
    assert!(wit.package_digest.is_empty());
    assert_eq!(wit.checkpoint, None);
}

#[test]
fn pkg162_ring_hex_and_large_decimal_entries_grow_movy_pool() {
    // Contract breadth: hex (0x) pushes u256+u128+u64, a u128-range decimal
    // pushes u128+u256.
    let hexed = r#"{ "magic_numbers": ["0x1e", "340282366920938463463374607431768211455"] }"#;
    let witnesses = parse_targeted_solver_witnesses_str(hexed);
    assert_eq!(witnesses.len(), 1);
    let wit = &witnesses[0];
    assert_eq!(wit.values_u64.len(), 1);
    assert_eq!(wit.values_u128.len(), 2);
    assert_eq!(wit.values_u256.len(), 2);
}
