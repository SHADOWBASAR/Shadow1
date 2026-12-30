use serde_json::json;
use sha2::{Digest, Sha256};
use shadow_rust_controller::bandit_policy::LeontiefAtlasPrior;
use shadow_rust_controller::mission_filter::{
    encode_leontief_atlas_priors_sbf, load_verified_jetson_leontief_priors,
    resolve_distinct_patched_control_digest, SBF_MAGIC,
};
use shadow_rust_controller::parallax_fork::ParallaxForkRunner;

fn temp_test_dir(tag: &str) -> std::path::PathBuf {
    let nanos = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let dir = std::env::temp_dir().join(format!(
        "shadow_pkg87_{}_{}_{}",
        tag,
        std::process::id(),
        nanos
    ));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

#[test]
fn test_pkg87_classify_candidate_bcs_or_reason_for_autocombo_and_missing() {
    let (bcs_none, reason_none) = ParallaxForkRunner::classify_candidate_bcs_or_reason(None);
    assert!(bcs_none.is_none());
    assert_eq!(reason_none, "no_candidate_seed_file");

    let (bcs_bad_json, reason_bad_json) =
        ParallaxForkRunner::classify_candidate_bcs_or_reason(Some(b"{not-valid-json"));
    assert!(bcs_bad_json.is_none());
    assert_eq!(reason_bad_json, "invalid_seed_json");

    // Realistic 2-Call AutoCombo seed with Object 2-tuple array, Vector arg, and Pyth destroy
    let cetus_autocombo = json!({
        "sequence": {
            "inputs": [
                {
                    "Object": [
                        {
                            "Struct": {
                                "address": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                                "module": "config",
                                "name": "GlobalConfig",
                                "tys": []
                            }
                        },
                        {
                            "SharedObject": {
                                "id": "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f",
                                "initial_shared_version": 1574190,
                                "mutable": false
                            }
                        }
                    ]
                },
                { "Vector": ["U8", [{ "U8": 1 }, { "U8": 2 }]] }
            ],
            "commands": [
                {
                    "Call": {
                        "package": "0x00b53b0f4174108627fbee72e2498b58d6a2714cded53fac537034c220d26302",
                        "module": "price_info",
                        "function": "destroy",
                        "type_arguments": [],
                        "arguments": [{ "Input": 0 }]
                    }
                },
                {
                    "Call": {
                        "package": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                        "module": "pool",
                        "function": "swap",
                        "type_arguments": [],
                        "arguments": [{ "Input": 1 }]
                    }
                }
            ]
        }
    });
    let raw = serde_json::to_vec(&cetus_autocombo).unwrap();
    let (bcs_ok, reason_ok) = ParallaxForkRunner::classify_candidate_bcs_or_reason(Some(&raw));
    assert_eq!(reason_ok, "ok");
    let bcs_bytes =
        bcs_ok.expect("2-Call AutoCombo seed with Vector & Object tuple must encode to BCS");
    assert!(ParallaxForkRunner::is_structural_transaction_data_v1(
        &bcs_bytes
    ));
}

#[test]
fn test_pkg87_patched_control_digest_fails_closed_when_identical_unpatched() {
    let base = temp_test_dir("patched_ctrl");
    let cetus_unpatched = "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb";
    let ctrl_dir = base.join("patched_controls").join("cetus_clmm");
    std::fs::create_dir_all(&ctrl_dir).unwrap();

    // 1. Missing manifest -> None (must skip :9005 fake ZERO_LOSS_PASS)
    assert!(
        resolve_distinct_patched_control_digest("cetus_clmm", cetus_unpatched, &base).is_none()
    );

    // 2. Manifest pointing to IDENTICAL unpatched digest -> None (fail-closed)
    std::fs::write(
        ctrl_dir.join("manifest.json"),
        serde_json::to_string(&json!({
            "target": "cetus_clmm",
            "patched_package_digest": cetus_unpatched
        }))
        .unwrap(),
    )
    .unwrap();
    assert!(
        resolve_distinct_patched_control_digest("cetus_clmm", cetus_unpatched, &base).is_none()
    );

    // 3. Manifest with genuine DISTINCT patched control package digest -> Some(digest)
    let distinct_patch = "0xdead00000000000000000000000000000000000000000000000000000000beef";
    std::fs::write(
        ctrl_dir.join("manifest.json"),
        serde_json::to_string(&json!({
            "target": "cetus_clmm",
            "patched_package_digest": distinct_patch
        }))
        .unwrap(),
    )
    .unwrap();
    assert_eq!(
        resolve_distinct_patched_control_digest("cetus_clmm", cetus_unpatched, &base).as_deref(),
        Some(distinct_patch)
    );

    let _ = std::fs::remove_dir_all(&base);
}

#[test]
fn test_pkg87_load_verified_jetson_leontief_priors_enforces_sha_and_checkpoint() {
    let ipc_dir = temp_test_dir("jetson_receipt");
    let jetson_dir = ipc_dir.join("jetson");
    std::fs::create_dir_all(&jetson_dir).unwrap();

    let prior = LeontiefAtlasPrior {
        doc_package_key: "cetus_clmm".to_string(),
        move_package_digest: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
            .to_string(),
        module_fn: "pool::flash_swap".to_string(),
        stage_effort_x: 0.12,
        adjoint_y: 0.19,
        bounded_e1_prior: 0.185,
        spectral_radius_hat: 0.41,
        kappa_cond: 3.2,
        truncated: false,
        imported_at_unix: 0,
        describes_code_at_cp: 0,
        modeled_effect_lag_ticks: 0,
        ..Default::default()
    };
    let sbf_bytes = encode_leontief_atlas_priors_sbf(&[prior], &[0x33u8; 32], 341_905_794, 100);
    assert_eq!(&sbf_bytes[0..16], SBF_MAGIC);
    std::fs::write(jetson_dir.join("leontief_atlas_priors.sbf"), &sbf_bytes).unwrap();
    let arrow_path = jetson_dir.join("leontief_atlas_priors.arrow");
    let configured_python = std::env::var("SHADOW_PYTHON_BIN")
        .ok()
        .filter(|p| std::path::Path::new(p).is_file());
    let py_bin = configured_python.unwrap_or_else(|| {
        [
            ".venv/Scripts/python.exe",
            "../.venv/Scripts/python.exe",
            ".venv/bin/python",
            "../.venv/bin/python",
            "/opt/shadow/current/.venv/bin/python3",
            "/usr/bin/python3",
        ]
        .into_iter()
        .find(|p| std::path::Path::new(p).is_file())
        .unwrap_or("python3")
        .to_string()
    });
    let py_script = r#"
import sys, pyarrow as pa, pyarrow.ipc as ipc
schema = pa.schema([
    ('doc_package_key', pa.string()), ('move_package_digest', pa.string()),
    ('module_fn', pa.string()), ('stage_effort_x', pa.float64()),
    ('adjoint_y', pa.float64()), ('bounded_e1_prior', pa.float64()),
    ('spectral_radius_hat', pa.float64()), ('kappa_cond', pa.float64()),
    ('checkpoint_seq', pa.int64()), ('truncated', pa.bool_())
], metadata={'snapshot_sha256': '33'*32, 'checkpoint_seq': '341905794'})
row = pa.RecordBatch.from_arrays([
    pa.array(['cetus_clmm']), pa.array(['0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb']),
    pa.array(['pool::flash_swap']), pa.array([0.12]), pa.array([0.19]),
    pa.array([0.185]), pa.array([0.41]), pa.array([3.2]),
    pa.array([341905794]), pa.array([False])
], schema=schema)
with open(sys.argv[1], 'wb') as f:
    with ipc.new_file(f, schema) as writer:
        writer.write_batch(row)
"#;
    let build = std::process::Command::new(&py_bin)
        .args(["-c", py_script, &arrow_path.to_string_lossy()])
        .output()
        .expect("invoke PyArrow fixture writer");
    assert!(
        build.status.success(),
        "PyArrow fixture failed: {}",
        String::from_utf8_lossy(&build.stderr)
    );
    let arrow_bytes = std::fs::read(&arrow_path).expect("read real Arrow IPC file");

    let sbf_sha = format!("{:x}", Sha256::digest(&sbf_bytes));
    let arrow_sha = format!("{:x}", Sha256::digest(&arrow_bytes));
    std::fs::write(
        jetson_dir.join("jetson_delivery_receipt.json"),
        serde_json::to_string(&json!({
            "checkpoint": 341_905_794u64,
            "generation": 42u64,
            "arrow_sha256": arrow_sha,
            "sbf_sha256": sbf_sha,
        }))
        .unwrap(),
    )
    .unwrap();

    // Valid receipt + matching SHA-256 + matching checkpoint succeeds
    let (summary, loaded) = load_verified_jetson_leontief_priors(&ipc_dir, Some(341_905_794))
        .expect("valid Jetson receipt & SHA-256 must load grounded priors");
    assert_eq!(summary.checkpoint, 341_905_794);
    assert_eq!(summary.generation, 42);
    assert_eq!(loaded.len(), 1);
    assert_eq!(loaded[0].module_fn, "pool::flash_swap");

    // Stale checkpoint must fail closed
    assert!(load_verified_jetson_leontief_priors(&ipc_dir, Some(337_017_592)).is_none());

    // A newly hashed Arrow with the wrong *inner* checkpoint still must fail;
    // a matching file digest alone cannot certify a same-generation pair.
    let mixed_script = py_script.replace(
        "'checkpoint_seq': '341905794'",
        "'checkpoint_seq': '337017592'",
    );
    let mixed = std::process::Command::new(&py_bin)
        .args(["-c", mixed_script.as_str(), &arrow_path.to_string_lossy()])
        .output()
        .expect("write mixed-generation Arrow");
    assert!(
        mixed.status.success(),
        "PyArrow mixed fixture failed: {}",
        String::from_utf8_lossy(&mixed.stderr)
    );
    let mixed_arrow = std::fs::read(&arrow_path).unwrap();
    std::fs::write(
        jetson_dir.join("jetson_delivery_receipt.json"),
        serde_json::to_string(&json!({
            "checkpoint": 341_905_794u64, "generation": 43u64,
            "arrow_sha256": format!("{:x}", Sha256::digest(&mixed_arrow)),
            "sbf_sha256": sbf_sha,
        }))
        .unwrap(),
    )
    .unwrap();
    assert!(load_verified_jetson_leontief_priors(&ipc_dir, Some(341_905_794)).is_none());

    // Tampered .arrow artifact must also fail closed on SHA-256 mismatch.
    std::fs::write(jetson_dir.join("leontief_atlas_priors.arrow"), b"TAMPERED").unwrap();
    assert!(load_verified_jetson_leontief_priors(&ipc_dir, Some(341_905_794)).is_none());

    let _ = std::fs::remove_dir_all(&ipc_dir);
}

#[tokio::test]
async fn test_pkg90_full_fork_verifier_surfaces_grpc_and_bcs_diagnostics() {
    use shadow_rust_controller::framework_adapters::FullForkPtbVerifier;

    // Missing BCS surfaces explicit diagnostic instead of silent empty status
    let rec_missing = FullForkPtbVerifier::verify_candidate_in_full_fork_with_bcs(
        "CAND-PKG90-1",
        "PROP-A1",
        "A1",
        2,
        0.0,
        "http://127.0.0.1:9",
        None,
    )
    .await;
    assert_eq!(rec_missing.grpc_status, "missing_bcs");
    assert!(!rec_missing.technical_verified);

    // Structurally invalid BCS surfaces invalid_bcs_v1 detail
    let rec_bad = FullForkPtbVerifier::verify_candidate_in_full_fork_with_bcs(
        "CAND-PKG90-2",
        "PROP-A1",
        "A1",
        2,
        0.0,
        "http://127.0.0.1:9",
        Some(b"not_valid_bcs"),
    )
    .await;
    assert_eq!(rec_bad.grpc_status, "invalid_bcs_v1");
    assert_eq!(
        rec_bad.vm_error_detail.as_deref(),
        Some("failed_is_structural_transaction_data_v1")
    );
}
