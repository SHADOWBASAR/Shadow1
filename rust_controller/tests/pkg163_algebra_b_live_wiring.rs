//! PKG163-TRACK4-ALGEBRA-B: real main.rs -> ring_resonance -> movy_control wiring.
//!
//! These tests execute the actual controller stage function against temporary
//! Move source packages. No daemon, fork, network, database or mainnet endpoint
//! is touched. The separate Movy-workspace parser test proves ingestion into
//! the real FuzzMetadata/MagicNumberPool consumer.

#[allow(dead_code)]
#[rustfmt::skip]
#[path = "../src/main.rs"]
mod controller;

use controller::{
    stage_ipc_movy_control_json, IpcMovyControlRow, RingControlStageInput,
};
use shadow_rust_controller::ring_resonance::{
    verify_ring_divergence_control_artifact, RingDivergenceKind, SternBrocotStatus,
};
use std::path::{Path, PathBuf};

fn temp_root(tag: &str) -> PathBuf {
    let root = std::env::temp_dir().join(format!(
        "pkg163_algebra_b_{}_{}_{}",
        tag,
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .expect("clock after epoch")
            .as_nanos()
    ));
    std::fs::create_dir_all(root.join("sources")).expect("create temporary Move package");
    root
}

fn write_package(root: &Path, body: &str) {
    std::fs::write(
        root.join("Move.toml"),
        r#"[package]
name = "pkg163_ring_live"
edition = "2024.beta"
"#,
    )
    .expect("write Move.toml");
    std::fs::write(root.join("sources/rate_math.move"), body).expect("write Move source");
}

fn write_rate_package(root: &Path) {
    write_package(
        root,
        r#"module pkg163_ring_live::rate_math {
    public fun scale_basis_points(amount: u256): u256 {
        (amount * 30) / 100
    }
}
"#,
    );
}

fn control_row() -> IpcMovyControlRow {
    IpcMovyControlRow {
        target_name: "pkg163_ring".to_string(),
        checkpoint: 341_905_794,
        package_digest: "0xreal-package".to_string(),
        privilege_functions: vec!["rate_math::scale_basis_points".to_string()],
        include_modules: vec!["rate_math".to_string()],
        include_functions: vec!["rate_math::scale_basis_points".to_string()],
        pyth_status: "UNAVAILABLE".to_string(),
        pyth_freshness_ms: 0,
        pyth_vaa_verified: false,
        pyth_feed_count: 0,
        mutation_policy_bcs: None,
        updated_at_ms: 1_000,
    }
}

fn write_adapter_document(path: &Path, function: &str, magic: serde_json::Value) {
    std::fs::write(
        path,
        serde_json::to_string_pretty(&serde_json::json!({
            "schema_version": "shadow-movy-ipc-v1",
            "target_name": "pkg163_ring",
            "target_module": "rate_math",
            "target_function": function,
            "package_digest": "0xreal-package",
            "checkpoint": 341_905_794,
            "magic_numbers": magic,
            "preserved_adapter_field": "retained"
        }))
        .expect("serialize adapter fixture"),
    )
    .expect("write adapter fixture");
}

fn read_json(path: &Path) -> serde_json::Value {
    serde_json::from_str(&std::fs::read_to_string(path).expect("read staged control"))
        .expect("parse staged control")
}

#[test]
fn real_ring_analysis_reaches_source_bound_movy_magic_numbers() {
    let root = temp_root("applied");
    write_rate_package(&root);
    let control_path = root.join("movy_control_pkg163_ring.json");
    write_adapter_document(&control_path, "scale_basis_points", serde_json::json!(["30"]));
    let input = RingControlStageInput::new(
        root.clone(),
        "rate_math".to_string(),
        "scale_basis_points".to_string(),
        7,
    );

    let effect = stage_ipc_movy_control_json(&control_row(), &control_path, Some(&input))
        .expect("stage real source-bound ring analysis");
    assert_eq!(effect.status, "applied_source_bound_ring_control");
    assert_eq!(effect.magic_numbers_added, 1, "existing 30 is deduplicated");

    let staged = read_json(&control_path);
    assert_eq!(staged["package_digest"], "0xreal-package");
    assert_eq!(staged["checkpoint"], 341_905_794);
    assert_eq!(staged["preserved_adapter_field"], "retained");
    assert_eq!(staged["magic_numbers"], serde_json::json!(["30", "100"]));

    let artifact = &staged["ring_divergence_artifact"];
    assert_eq!(artifact["generation"], 7);
    assert_ne!(artifact["generation"], staged["checkpoint"]);
    assert_eq!(artifact["target_module"], "rate_math");
    assert_eq!(artifact["target_function"], "scale_basis_points");
    assert_eq!(artifact["magic_numbers"], serde_json::json!(["30", "100"]));
    assert_eq!(artifact["production_activation"], false);
    assert_eq!(
        artifact["ring_divergence"]["stern_brocot"]["status"],
        "exact"
    );
    assert_eq!(
        artifact["ring_divergence"]["provenance"]["source_sha256"]
            .as_str()
            .expect("source digest")
            .len(),
        64
    );
    assert_eq!(
        verify_ring_divergence_control_artifact(
            artifact,
            artifact["source_sha256"].as_str().expect("source digest"),
            7,
        )
        .expect("integrity-checked nested artifact"),
        RingDivergenceKind::RoundingResonance
    );
    assert_eq!(
        artifact["ring_divergence"]["stern_brocot"]["status"]
            .as_str()
            .expect("Stern-Brocot status"),
        SternBrocotStatus::Exact.as_str()
    );

    // Pin the actual downstream consumer, not a dead reexport: Movy parses
    // top-level magic_numbers and registers them with cognition/FuzzMetadata.
    let manifest = Path::new(env!("CARGO_MANIFEST_DIR"));
    let parser = std::fs::read_to_string(
        manifest.join("../external_frameworks/movy/crates/movy-fuzz/src/input.rs"),
    )
    .expect("read real Movy parser");
    assert!(parser.contains("pub fn parse_targeted_solver_witnesses_str"));
    assert!(parser.contains(r#"item.get("magic_numbers")"#));
    let executor = std::fs::read_to_string(
        manifest.join("../external_frameworks/movy/crates/movy-fuzz/src/executor.rs"),
    )
    .expect("read real Movy executor");
    assert!(executor.contains("parse_targeted_solver_witnesses_str(content)"));
    assert!(executor.contains("register_cognition_control_witness"));
    assert!(executor.contains("magic_numbers_registered"));

    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn cross_target_ring_analysis_never_injects_magic_numbers() {
    let root = temp_root("cross_target");
    write_rate_package(&root);
    let control_path = root.join("movy_control_pkg163_ring.json");
    write_adapter_document(&control_path, "another_function", serde_json::json!(["77"]));
    let before = std::fs::read_to_string(&control_path).expect("preimage");
    let input = RingControlStageInput::new(
        root.clone(),
        "rate_math".to_string(),
        "scale_basis_points".to_string(),
        8,
    );

    let error = stage_ipc_movy_control_json(&control_row(), &control_path, Some(&input))
        .expect_err("cross-target ring injection must fail closed");
    assert!(error.contains("target mismatch"), "{error}");
    assert_eq!(std::fs::read_to_string(&control_path).expect("postimage"), before);
    let staged = read_json(&control_path);
    assert_eq!(staged["magic_numbers"], serde_json::json!(["77"]));
    assert!(staged.get("ring_divergence_artifact").is_none());
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn ungrounded_source_skips_ring_pool_but_preserves_legacy_handoff() {
    let root = temp_root("ungrounded");
    write_package(
        &root,
        r#"module pkg163_ring_live::rate_math {
    public fun scale_basis_points(amount: u256): u256 {
        amount
    }
}
"#,
    );
    let control_path = root.join("movy_control_pkg163_ring.json");
    write_adapter_document(&control_path, "scale_basis_points", serde_json::json!(["77"]));
    let input = RingControlStageInput::new(
        root.clone(),
        "rate_math".to_string(),
        "scale_basis_points".to_string(),
        9,
    );

    let effect = stage_ipc_movy_control_json(&control_row(), &control_path, Some(&input))
        .expect("legacy selector staging remains available");
    assert_eq!(effect.status, "skipped_fail_closed");
    assert_eq!(effect.magic_numbers_added, 0);
    let staged = read_json(&control_path);
    assert_eq!(staged["magic_numbers"], serde_json::json!(["77"]));
    assert_eq!(staged["include_modules"], serde_json::json!(["rate_math"]));
    assert!(staged.get("ring_divergence_artifact").is_none());
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn zero_generation_never_aliases_checkpoint_or_adds_ring_values() {
    let root = temp_root("generation_zero");
    write_rate_package(&root);
    let control_path = root.join("movy_control_pkg163_ring.json");
    write_adapter_document(&control_path, "scale_basis_points", serde_json::json!(["77"]));
    let input = RingControlStageInput::new(
        root.clone(),
        "rate_math".to_string(),
        "scale_basis_points".to_string(),
        0,
    );

    let effect = stage_ipc_movy_control_json(&control_row(), &control_path, Some(&input))
        .expect("legacy selector staging remains available");
    assert_eq!(effect.status, "skipped_fail_closed");
    assert!(effect.detail.contains("GenerationStale"));
    let staged = read_json(&control_path);
    assert_eq!(staged["checkpoint"], 341_905_794);
    assert_eq!(staged["magic_numbers"], serde_json::json!(["77"]));
    assert!(staged.get("generation").is_none());
    assert!(staged.get("ring_divergence_artifact").is_none());
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn stale_ring_artifact_is_cleared_when_new_source_cannot_ground() {
    let root = temp_root("stale_artifact");
    write_rate_package(&root);
    let control_path = root.join("movy_control_pkg163_ring.json");
    write_adapter_document(&control_path, "scale_basis_points", serde_json::json!(["77"]));
    let first_input = RingControlStageInput::new(
        root.clone(),
        "rate_math".to_string(),
        "scale_basis_points".to_string(),
        10,
    );
    let first = stage_ipc_movy_control_json(&control_row(), &control_path, Some(&first_input))
        .expect("initial source-bound ring stage");
    assert_eq!(first.status, "applied_source_bound_ring_control");
    assert_eq!(read_json(&control_path)["magic_numbers"], serde_json::json!(["77", "30", "100"]));

    write_package(
        &root,
        r#"module pkg163_ring_live::rate_math {
    public fun scale_basis_points(amount: u256): u256 {
        amount
    }
}
"#,
    );
    let second_input = RingControlStageInput::new(
        root.clone(),
        "rate_math".to_string(),
        "scale_basis_points".to_string(),
        11,
    );
    let second = stage_ipc_movy_control_json(&control_row(), &control_path, Some(&second_input))
        .expect("legacy stage survives failed re-grounding");
    assert_eq!(second.status, "skipped_fail_closed");
    let staged = read_json(&control_path);
    assert_eq!(staged["magic_numbers"], serde_json::json!(["77"]));
    assert!(staged.get("ring_divergence_artifact").is_none());
    let _ = std::fs::remove_dir_all(root);
}
