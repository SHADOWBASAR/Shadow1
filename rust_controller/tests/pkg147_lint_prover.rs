//! PKG-147 regression tests: `sui_move_build_lint` diagnosis completeness (true non-benign
//! warning count instead of the old `.take(12)` cap, package-bound evidence, failure excerpts
//! for builds dying without `warning[`/`error[` diagnostics) and sui-prover binary/target
//! discovery (expansion toolchain roots, checkout-local vendored prover, centrally deployed
//! `*_specs` companion packages under the move_targets root).
//!
//! Contract: warnings are never hidden and no oracle/verifier verdict is weakened - the
//! benign-lint classification stays exactly `ValidationGate::is_benign_lint` and the prover
//! changes are pure discovery (no verdict, timeout or classification changes).

use std::path::{Path, PathBuf};
use std::sync::Mutex;

use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;

static ENV_LOCK: Mutex<()> = Mutex::new(());

fn with_env_vars<F: FnOnce()>(pairs: &[(&str, Option<&str>)], f: F) {
    let _guard = ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let prev: Vec<(&str, Option<std::ffi::OsString>)> = pairs
        .iter()
        .map(|(k, _)| (*k, std::env::var_os(k)))
        .collect();
    for (k, v) in pairs {
        match v {
            Some(val) => std::env::set_var(k, val),
            None => std::env::remove_var(k),
        }
    }
    let res = std::panic::catch_unwind(std::panic::AssertUnwindSafe(f));
    for (k, old) in prev {
        match old {
            Some(val) => std::env::set_var(k, val),
            None => std::env::remove_var(k),
        }
    }
    if let Err(payload) = res {
        std::panic::resume_unwind(payload);
    }
}

fn unique_temp_dir(tag: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!(
        "pkg147_{}_{}_{}",
        tag,
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_millis())
            .unwrap_or(0)
    ));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create pkg147 temp dir");
    dir
}

fn prover_file_name() -> String {
    if cfg!(windows) {
        "sui-prover.exe".to_string()
    } else {
        "sui-prover".to_string()
    }
}

fn write_fake_prover(path: &Path) {
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).expect("create fake prover parent dir");
    }
    std::fs::write(path, b"fake sui-prover payload\n").expect("write fake sui-prover");
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o755))
            .expect("chmod +x fake sui-prover");
    }
}

#[test]
fn pkg147_lint_reports_true_non_benign_count_beyond_the_old_12_cap() {
    let mut lint_out = String::from("Building Move modules...\n");
    for i in 1..=15 {
        lint_out.push_str(&format!(
            "warning[Lint{:02}]: synthetic non-benign diagnostic #{}\n",
            i, i
        ));
    }
    // Benign lint idiom (balance::join) and bracket-less plain warnings stay excluded exactly
    // as before - the fix only removes the `.take(12)` evidence cap, it hides nothing.
    lint_out.push_str(
        "warning[UnusedValue]: Discarded return value of balance::join is standard Move idiom\n",
    );
    lint_out.push_str("warning: plain compiler warning without bracket code\n");

    let lines = VmExecutionBridge::collect_sui_lint_non_benign_lines("", &lint_out);
    assert_eq!(
        lines.len(),
        15,
        "all 15 non-benign warnings must be counted - the old `.take(12)` cap froze the count at 12"
    );
    assert!(lines.iter().all(|l| l.starts_with("warning[")));

    let block = VmExecutionBridge::build_sui_lint_evidence_block(
        "/srv/shadow/prod/move_targets/demo_pkg",
        1,
        "",
        &lint_out,
        200,
    )
    .expect("failing lint with non-benign warnings must produce an evidence block");
    assert!(
        block.contains("pkg=/srv/shadow/prod/move_targets/demo_pkg"),
        "evidence must identify the linted package: {block}"
    );
    assert!(block.contains("exit=1"));
    assert!(block.contains("non_benign_count=15"));
    for i in 1..=15 {
        assert!(
            block.contains(&format!("warning[Lint{:02}]", i)),
            "warning #{i} must stay visible in the evidence block"
        );
    }
    assert!(
        !block.contains("warning[UnusedValue]"),
        "benign balance::join diagnostics stay excluded from non-benign evidence"
    );
}

#[test]
fn pkg147_lint_benign_classification_contract_stays_unchanged() {
    let lint = concat!(
        "warning[StaticUncheckedReturn]: unchecked return of balance::join deposit\n",
        "error[E00001]: real compile error\n",
        "warning[NoisyButHarmless]: balance::join idiom\n",
        "error[UncheckedReturn]: staticuncheckedreturn style\n",
    );
    let lines = VmExecutionBridge::collect_sui_lint_non_benign_lines("", lint);
    assert_eq!(
        lines.len(),
        1,
        "only the genuinely non-benign error[ line counts; benign idiom lines stay excluded"
    );
    assert!(lines[0].starts_with("error[E00001]"));
}

#[test]
fn pkg147_lint_failure_without_bracket_diagnostics_surfaces_failure_excerpt() {
    let stderr = "Failed to resolve dependencies for package\nMissing dependency 0x2::object\n";
    let block = VmExecutionBridge::build_sui_lint_evidence_block(
        "/opt/shadow/current/move_targets/dep_broken_pkg",
        1,
        "",
        stderr,
        200,
    )
    .expect("exit=1 lint without bracket diagnostics must still produce evidence");
    assert!(block.contains("non_benign_count=0"));
    assert!(block.contains("exit=1"));
    assert!(block.contains("pkg=/opt/shadow/current/move_targets/dep_broken_pkg"));
    assert!(block.contains("failure excerpt"));
    assert!(block.contains("Failed to resolve dependencies"));
    assert!(block.contains("Missing dependency 0x2::object"));
}

#[test]
fn pkg147_lint_clean_pass_stays_silent() {
    assert!(VmExecutionBridge::build_sui_lint_evidence_block(
        "/any/pkg",
        0,
        "SUCCESS Building Move Modules",
        "",
        200,
    )
    .is_none());
}

#[test]
fn pkg147_lint_evidence_truncation_marker_keeps_true_count() {
    let mut lint = String::new();
    for i in 0..300 {
        lint.push_str(&format!("warning[Cap{:03}]: overflow diagnostic\n", i));
    }
    let lines = VmExecutionBridge::collect_sui_lint_non_benign_lines("", &lint);
    assert_eq!(lines.len(), 300);
    let block =
        VmExecutionBridge::build_sui_lint_evidence_block("/pkg", 1, "", &lint, 200).unwrap();
    assert!(block.contains("non_benign_count=300"));
    assert!(block.contains(
        "100 more non-benign lines truncated (evidence limit 200); true count stays 300"
    ));
}

#[test]
fn pkg147_prover_toolchain_discovery_finds_deployed_binaries_and_ignores_decoys() {
    let tmp = unique_temp_dir("toolchain");

    // Nested Asymptotic build layout: <root>/sui-prover/target/release/sui-prover(.exe)
    let nested_bin = tmp
        .join("sui-prover")
        .join("target")
        .join("release")
        .join(prover_file_name());
    write_fake_prover(&nested_bin);

    // Direct bin/ deployment.
    let bin_bin = tmp.join("bin").join(prover_file_name());
    write_fake_prover(&bin_bin);

    // Deeper vendored deployment found by the bounded scan.
    let deep_bin = tmp
        .join("vendor")
        .join("tools")
        .join("dotnet")
        .join(prover_file_name());
    write_fake_prover(&deep_bin);

    // Decoys that must never be returned.
    std::fs::write(tmp.join("sui-prover-readme.txt"), b"not a binary").unwrap();
    std::fs::write(tmp.join("notes.txt"), b"notes").unwrap();

    let cands = VmExecutionBridge::sui_prover_candidates_from_toolchain_root(&tmp);
    let cand_strs: Vec<String> = cands.iter().map(|c| c.display().to_string()).collect();
    assert!(
        cand_strs.contains(&bin_bin.display().to_string()),
        "bin/ deployment must be found: {cand_strs:?}"
    );
    assert!(
        cand_strs.contains(&nested_bin.display().to_string()),
        "nested target/release deployment must be found: {cand_strs:?}"
    );
    assert!(
        cand_strs.contains(&deep_bin.display().to_string()),
        "deeper vendored deployment must be found by the bounded scan: {cand_strs:?}"
    );
    assert!(
        cands.iter().all(|c| c.is_file()),
        "only executable candidate files may be returned, never directories: {cand_strs:?}"
    );
    assert!(!cands.iter().any(|c| c == &tmp.join("sui-prover")));
    assert_eq!(
        VmExecutionBridge::sui_prover_candidates_from_toolchain_root(&tmp.join("missing_root"),),
        Vec::<PathBuf>::new(),
        "nonexistent toolchain root must yield no candidates"
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn pkg147_prover_extended_candidates_include_checkout_local_vendored_prover() {
    let tmp = unique_temp_dir("repo");
    let rc = tmp.join("rust_controller");
    std::fs::create_dir_all(&rc).expect("create rust_controller dir");
    let vendored = rc.join(prover_file_name());
    write_fake_prover(&vendored);

    with_env_vars(&[("SHADOW_REPO_DIR", Some(tmp.to_str().unwrap()))], || {
        let cands = VmExecutionBridge::resolve_sui_prover_extended_candidates();
        let expected = vendored.display().to_string();
        assert!(
            cands.iter().any(|c| c.display().to_string() == expected),
            "checkout-local vendored sui-prover must be discovered: {cands:?}"
        );
    });

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn pkg147_companion_spec_discovery_probes_move_targets_root_with_mock_guard() {
    let tmp = unique_temp_dir("move_targets");
    let targets_root = tmp.join("move_targets");
    // Target package deployed OUTSIDE move_targets: no sister dir and no specs/ subdir.
    let pkg = tmp.join("deployed").join("navi_prime");
    let central_specs = targets_root.join("navi_prime_specs");
    let mock_specs = targets_root.join("navi_prime_mock_specs");
    for d in [&pkg, &central_specs, &mock_specs] {
        std::fs::create_dir_all(d).expect("create move_targets fixture dir");
    }
    std::fs::write(pkg.join("Move.toml"), "[package]\nname = \"navi_prime\"\n").unwrap();
    std::fs::write(
        central_specs.join("Move.toml"),
        "[package]\nname = \"navi_prime_specs\"\n",
    )
    .unwrap();
    std::fs::write(
        mock_specs.join("Move.toml"),
        "[package]\nname = \"navi_prime_mock_specs\"\n",
    )
    .unwrap();

    with_env_vars(
        &[(
            "SHADOW_MOVE_TARGETS_DIR",
            Some(targets_root.to_str().unwrap()),
        )],
        || {
            let resolved =
                VmExecutionBridge::resolve_disk_companion_spec_dir(&pkg, "navi_prime", "navi");
            assert_eq!(
                resolved.as_deref(),
                Some(central_specs.as_path()),
                "centrally deployed <target>_specs under the move_targets root must be discovered"
            );

            // Strict F1 mock guard: a non-mock target whose only central match is a mock specs
            // package must never resolve onto it (the guard rejects `<slug>_mock_specs`).
            let mock_probe =
                VmExecutionBridge::resolve_disk_companion_spec_dir(&pkg, "navi_prime_mock", "navi");
            assert_ne!(
                mock_probe.as_deref(),
                Some(mock_specs.as_path()),
                "non-mock target must never resolve onto navi_prime_mock_specs (F1 isolation)"
            );
        },
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn pkg147_prover_expansion_roots_are_the_documented_primary_locations() {
    assert_eq!(
        VmExecutionBridge::SUI_PROVER_EXPANSION_ROOTS,
        [
            "/mnt/shadow-expansion/pkg147_toolchain",
            "/mnt/shadow-expansion/pkg147_controller_target",
        ],
        "the probed expansion roots must stay pinned to the documented PKG-147 Primary layout"
    );
}

#[test]
fn pkg147_prover_scan_truncation_is_explicit_not_false_absence() {
    let tmp = unique_temp_dir("truncated_scan");
    for idx in 0..4097 {
        std::fs::write(tmp.join(format!("z{idx:05}.txt")), b"").unwrap();
    }

    let (candidates, truncated) =
        VmExecutionBridge::sui_prover_candidates_from_toolchain_root_with_status(&tmp);
    assert!(
        truncated,
        "the >4096-entry directory must be reported as incomplete"
    );
    assert!(
        candidates.is_empty(),
        "no prover was present in the bounded subset; this is not proof of absence"
    );

    // Direct deployment paths remain valid even when the deep scan is incomplete.
    let direct = tmp.join("bin").join(prover_file_name());
    write_fake_prover(&direct);
    let (candidates, truncated) =
        VmExecutionBridge::sui_prover_candidates_from_toolchain_root_with_status(&tmp);
    assert!(truncated);
    assert!(
        candidates.contains(&direct),
        "the explicit bin/ candidate must survive a truncated deep scan"
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn pkg147_prover_depth_cutoff_is_reported_as_incomplete() {
    let tmp = unique_temp_dir("depth_limited_scan");
    let deep = tmp
        .join("a")
        .join("b")
        .join("c")
        .join("d")
        .join("e")
        .join(prover_file_name());
    write_fake_prover(&deep);

    let (candidates, truncated) =
        VmExecutionBridge::sui_prover_candidates_from_toolchain_root_with_status(&tmp);
    assert!(
        truncated,
        "depth-limited branches must not be called fully scanned"
    );
    assert!(
        !candidates.contains(&deep),
        "the depth-5 binary is outside the bounded scan and must stay unconfirmed"
    );

    let _ = std::fs::remove_dir_all(&tmp);
}
