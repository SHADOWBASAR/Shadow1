// Project SHADOW: Zero-Belobog Execution-First Regression Test (PKG-105+)
// Verifies pure Safe-Rust Apache Arrow IPC v2 reader against live Jetson 38-column schema,
// ensuring 3-buffer stride handling for Utf8/LargeUtf8/Binary/LargeBinary columns, int32/int64
// integer robustness, and 100% fail-closed safety on truncated / malformed buffers.

use shadow_rust_controller::mission_filter::{
    parse_leontief_atlas_priors_arrow_ipc, to_leontief_prior_snapshot,
};

fn resolve_test_python() -> String {
    if let Ok(p) = std::env::var("SHADOW_PYTHON_BIN") {
        if std::path::Path::new(&p).is_file() {
            return p;
        }
        // ERSIN5 CI hardening (2026-12-31, CodeRabbit round 3): an explicitly
        // configured but missing SHADOW_PYTHON_BIN must fail loudly instead of
        // silently falling back to an arbitrary interpreter.
        panic!(
            "SHADOW_PYTHON_BIN is set to {:?} but that file does not exist; point it \
             at a pyarrow-capable interpreter",
            p
        );
    }
    let candidates = [
        "C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe",
        ".venv/Scripts/python.exe",
        "../.venv/Scripts/python.exe",
        ".venv/bin/python",
        "../.venv/bin/python",
        "/opt/shadow/current/.venv/bin/python3",
        "python3",
        "python",
    ];
    for c in candidates {
        if std::path::Path::new(c).is_file() {
            return c.to_string();
        }
    }
    "python3".to_string()
}

#[test]
fn test_pkg105_jetson_real_disk_arrow_ipc_parses_38_columns_cleanly() {
    // 1. Locate canonical leontief_atlas_priors.arrow on disk
    let candidates = [
        std::path::PathBuf::from("data/memory/leontief_atlas_priors.arrow"),
        std::path::PathBuf::from("../data/memory/leontief_atlas_priors.arrow"),
        std::path::PathBuf::from(
            "C:/Users/User/Desktop/Shadow1/data/memory/leontief_atlas_priors.arrow",
        ),
    ];

    let arrow_path = candidates.into_iter().find(|p| p.is_file());
    if let Some(path) = arrow_path {
        let bytes = std::fs::read(&path).expect("read canonical leontief_atlas_priors.arrow");
        let (sha_opt, cp_opt, records) = parse_leontief_atlas_priors_arrow_ipc(&bytes)
            .expect("parse_leontief_atlas_priors_arrow_ipc must succeed on canonical 38-column Jetson Arrow IPC file");

        // Verify metadata extraction
        assert!(sha_opt.is_some(), "snapshot_sha256 must be extracted");
        let sha = sha_opt.unwrap();
        assert_eq!(
            sha.len(),
            64,
            "SHA-256 hex digest must be exactly 64 characters"
        );
        assert_eq!(
            cp_opt,
            Some(341_905_794),
            "checkpoint_seq must match Jetson canonical checkpoint"
        );

        // Verify row count and integrity
        assert_eq!(
            records.len(),
            196,
            "Expected exactly 196 canonical prior records"
        );

        // Verify row 0 fields (previously corrupt or unparseable due to 2-buffer stride drift)
        let r0 = &records[0];
        assert_eq!(r0.doc_package_key, "NAVI_Prime");
        assert_eq!(
            r0.move_package_digest,
            "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca"
        );
        assert_eq!(r0.module_fn, "incentive_v2::entry_borrow");
        assert!(r0.stage_effort_x.is_finite() && r0.stage_effort_x > 0.0);
        assert!(r0.adjoint_y.is_finite() && r0.adjoint_y > 0.0);
        assert!(r0.bounded_e1_prior.is_finite() && r0.bounded_e1_prior > 0.0);
        assert!(r0.spectral_radius_hat.is_finite() && r0.spectral_radius_hat > 0.0);
        assert!(r0.kappa_cond.is_finite() && r0.kappa_cond > 0.0);
        assert!(!r0.truncated);
        assert_eq!(r0.describes_code_at_cp, 341_905_794);
        assert_eq!(r0.modeled_effect_lag_ticks, 1);

        // Verify row passes five numerical guards
        let snapshot = to_leontief_prior_snapshot(r0);
        assert!(
            snapshot.passes_five_guards(),
            "Row 0 must pass all 5 numerical guards"
        );
    }
}

#[test]
fn test_pkg105_synthetic_38_column_jetson_arrow_ipc_all_field_types() {
    let tmp_dir = std::env::temp_dir().join(format!("pkg105_arrow_test_{}", std::process::id()));
    let _ = std::fs::create_dir_all(&tmp_dir);
    let arrow_file = tmp_dir.join("synthetic_jetson_38col.arrow");

    let py_bin = resolve_test_python();
    let py_script = r#"
import sys, pyarrow as pa, pyarrow.ipc as ipc

# Full 38-column Jetson schema with 10 trailing string columns and int32 modeled_effect_lag_ticks
fields = [
    ('doc_package_key', pa.string()),
    ('move_package_digest', pa.string()),
    ('module_fn', pa.string()),
    ('stage_effort_x', pa.float64()),
    ('adjoint_y', pa.float64()),
    ('bounded_e1_prior', pa.float64()),
    ('e1_prior_bonus', pa.float64()),
    ('spectral_radius_hat', pa.float64()),
    ('kappa_cond', pa.float64()),
    ('condition_number', pa.float64()),
    ('checkpoint_seq', pa.int64()),
    ('truncated', pa.bool_()),
    ('primal_effort', pa.float64()),
    ('adjoint_leverage', pa.float64()),
    ('supra_diim_q', pa.float64()),
    ('max_plus_gain', pa.float64()),
    ('leontief_total_effort', pa.float64()),
    ('adjoint_sensitivity', pa.float64()),
    ('thf_cycle_score', pa.float64()),
    ('e1_prior_raw', pa.float64()),
    ('stage_tier', pa.int8()),
    ('version_affected', pa.bool_()),
    ('privilege_score_u64', pa.int64()),
    ('contagion_amplification', pa.float64()),
    ('imported_at_unix', pa.int64()),
    ('describes_code_at_cp', pa.int64()),
    ('modeled_effect_lag_ticks', pa.int32()),
    ('scenario_only', pa.bool_()),
    ('target_key', pa.string()),
    ('protocol_slug', pa.string()),
    ('target_id', pa.string()),
    ('mission_id', pa.string()),
    ('recommended_arm', pa.string()),
    ('imported_at', pa.string()),
    ('describes_code_at', pa.string()),
    ('modeled_effect_lag', pa.string()),
    ('hdc_hv64_hex', pa.string()),
    ('snapshot_sha256', pa.string()),
]

schema = pa.schema(fields, metadata={
    'snapshot_sha256': 'a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90',
    'checkpoint_seq': '341905794'
})

data = [
    pa.array(['cetus_clmm', 'navi_prime']),
    pa.array(['0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb', '0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca']),
    pa.array(['pool::flash_swap', 'incentive_v2::entry_borrow']),
    pa.array([0.12, 0.55]),
    pa.array([0.19, 1.17]),
    pa.array([0.185, 0.113]),
    pa.array([0.05, 0.02]),
    pa.array([0.41, 0.65]),
    pa.array([3.2, 4.8]),
    pa.array([3.2, 4.8]),
    pa.array([341905794, 341905794]),
    pa.array([False, False]),
    pa.array([0.12, 0.55]),
    pa.array([0.19, 1.17]),
    pa.array([0.8, 0.9]),
    pa.array([1.2, 1.5]),
    pa.array([0.31, 1.72]),
    pa.array([0.05, 0.08]),
    pa.array([0.0, 0.0]),
    pa.array([0.185, 0.113]),
    pa.array([1, 2], type=pa.int8()),
    pa.array([False, True]),
    pa.array([100, 200]),
    pa.array([1.0, 1.2]),
    pa.array([1733913255, 1733913255]),
    pa.array([341905794, 341905794]),
    pa.array([1, 2], type=pa.int32()),
    pa.array([False, False]),
    pa.array(['target_cetus', 'target_navi']),
    pa.array(['cetus', 'navi']),
    pa.array(['id_1', 'id_2']),
    pa.array(['mission_1', 'mission_2']),
    pa.array(['movy_fuzzer', 'knowdit_semantics']),
    pa.array(['2026-12-11T10:00:00Z', '2026-12-11T10:00:00Z']),
    pa.array(['checkpoint:341905794', 'checkpoint:341905794']),
    pa.array(['1_tick', '2_ticks']),
    pa.array(['deadbeef', 'feedface']),
    pa.array(['a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90', 'a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90']),
]

batch = pa.RecordBatch.from_arrays(data, schema=schema)
with open(sys.argv[1], 'wb') as f:
    writer = ipc.new_file(f, schema)
    writer.write_batch(batch)
    writer.close()
"#;

    let res = std::process::Command::new(&py_bin)
        .args(["-c", py_script, &arrow_file.to_string_lossy()])
        .output();

    // ERSIN5 CI hardening (2026-12-31, CodeRabbit round 3): a missing or failing
    // pyarrow-capable Python invocation must FAIL this test instead of silently
    // passing (fail-closed hardening; no gate weakening, no silent skip).
    let out = match res {
        Ok(out) => out,
        Err(err) => panic!(
            "pkg105 synthetic 38-column Arrow IPC fixture: failed to spawn python \
             interpreter {:?} (set SHADOW_PYTHON_BIN to a pyarrow-capable \
             interpreter): {}",
            py_bin, err
        ),
    };
    let stdout = String::from_utf8_lossy(&out.stdout).into_owned();
    let stderr = String::from_utf8_lossy(&out.stderr).into_owned();
    assert!(
        out.status.success(),
        "pkg105 synthetic 38-column Arrow IPC fixture: python {:?} exited with {:?}; \
         pyarrow must be importable for this test (see the CI pyarrow gate steps); \
         stdout: {}; stderr: {}",
        py_bin,
        out.status,
        stdout,
        stderr
    );

    let bytes = std::fs::read(&arrow_file).expect("read synthetic arrow");
    let (sha, cp, records) = parse_leontief_atlas_priors_arrow_ipc(&bytes)
        .expect("parse_leontief_atlas_priors_arrow_ipc on 38-column payload must succeed");

    assert_eq!(
        sha.as_deref(),
        Some("a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90")
    );
    assert_eq!(cp, Some(341_905_794));
    assert_eq!(records.len(), 2);

    assert_eq!(records[0].doc_package_key, "cetus_clmm");
    assert_eq!(records[0].module_fn, "pool::flash_swap");
    assert!((records[0].stage_effort_x - 0.12).abs() < 1e-6);
    assert!((records[0].adjoint_y - 0.19).abs() < 1e-6);
    assert!((records[0].bounded_e1_prior - 0.185).abs() < 1e-6);
    assert_eq!(records[0].modeled_effect_lag_ticks, 1);

    assert_eq!(records[1].doc_package_key, "navi_prime");
    assert_eq!(records[1].module_fn, "incentive_v2::entry_borrow");
    assert!((records[1].stage_effort_x - 0.55).abs() < 1e-6);
    assert!((records[1].adjoint_y - 1.17).abs() < 1e-6);
    assert_eq!(records[1].modeled_effect_lag_ticks, 2);

    let _ = std::fs::remove_dir_all(&tmp_dir);
}

#[test]
fn test_pkg105_arrow_ipc_fail_closed_on_malformed_and_truncated_buffers() {
    // 1. Files smaller than 18 bytes fail closed
    assert!(parse_leontief_atlas_priors_arrow_ipc(b"").is_err());
    assert!(parse_leontief_atlas_priors_arrow_ipc(b"ARROW1\0\0").is_err());
    assert!(parse_leontief_atlas_priors_arrow_ipc(&[0u8; 17]).is_err());

    // 2. Corrupted magic header
    let mut bad_header = vec![0u8; 32];
    bad_header[0..8].copy_from_slice(b"BADMAGIC");
    bad_header[26..32].copy_from_slice(b"ARROW1");
    assert!(parse_leontief_atlas_priors_arrow_ipc(&bad_header).is_err());

    // 3. Corrupted magic footer
    let mut bad_footer = vec![0u8; 32];
    bad_footer[0..8].copy_from_slice(b"ARROW1\0\0");
    bad_footer[26..32].copy_from_slice(b"BADFTR");
    assert!(parse_leontief_atlas_priors_arrow_ipc(&bad_footer).is_err());

    // 4. Truncated real file fails closed
    let candidates = [
        std::path::PathBuf::from("data/memory/leontief_atlas_priors.arrow"),
        std::path::PathBuf::from("../data/memory/leontief_atlas_priors.arrow"),
    ];
    if let Some(path) = candidates.into_iter().find(|p| p.is_file()) {
        let bytes = std::fs::read(&path).unwrap();
        // Truncate at half length
        let half = &bytes[0..bytes.len() / 2];
        assert!(parse_leontief_atlas_priors_arrow_ipc(half).is_err());

        // Tamper with magic footer
        let mut tampered_footer = bytes.clone();
        let l = tampered_footer.len();
        tampered_footer[l - 6..].copy_from_slice(b"CORRUP");
        assert!(parse_leontief_atlas_priors_arrow_ipc(&tampered_footer).is_err());

        // Tamper with RecordBatch metadata
        let mut tampered_body = bytes.clone();
        if tampered_body.len() > 100 {
            for b in &mut tampered_body[50..100] {
                *b ^= 0xFF;
            }
            assert!(parse_leontief_atlas_priors_arrow_ipc(&tampered_body).is_err());
        }
    }
}
