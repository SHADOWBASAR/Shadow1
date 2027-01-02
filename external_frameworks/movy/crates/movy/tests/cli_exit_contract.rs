//! ERSIN5-MOVY-RUNTIME-HARDENING: binary-level exit-code contract.
//!
//! Before the fix, every typed `MovyError` returned by a subcommand was
//! turned into a panic (exit code 101) by `movy/src/main.rs`
//! `.expect("sui command failed")` / `.expect("analysis failed")`. The
//! contract pinned here (caller -> output -> reader -> next decision):
//!
//! * exit 0    - success (e.g. `--version`)
//! * exit 1    - typed runtime failure, stderr carries the ordered
//!   `movy: ...` / `  caused by: ...` chain, never a panic message
//! * exit 2    - clap usage errors (unchanged)
//!
//! The failing path is real and offline: `analysis call-graph` writes its
//! DOT output to a path inside a directory that cannot exist, so the
//! subcommand returns a typed io error without touching any network.

use std::process::Command;

fn movy_bin() -> Command {
    let mut cmd = Command::new(env!("CARGO_BIN_EXE_movy"));
    cmd.env("NO_COLOR", "1");
    cmd
}

#[test]
fn typed_subcommand_failure_exits_1_with_ordered_error_chain() {
    let output = movy_bin()
        .args([
            "analysis",
            "call-graph",
            "--modules",
            "no_such_module_pattern_anywhere",
            "--output",
            if cfg!(windows) {
                "N:\\definitely\\missing\\dir\\callgraph.dot"
            } else {
                "/definitely/missing/dir/callgraph.dot"
            },
        ])
        .output()
        .expect("spawn the movy binary");

    let stderr = String::from_utf8_lossy(&output.stderr);
    assert_eq!(
        output.status.code(),
        Some(1),
        "typed errors must exit 1 (previously a panic with exit code 101); stderr:\n{stderr}"
    );
    assert!(
        stderr.contains("movy: "),
        "stderr must carry the ordered movy error chain:\n{stderr}"
    );
    assert!(
        stderr.contains("caused by: ") || stderr.contains("io error"),
        "stderr must render the typed error chain:\n{stderr}"
    );
    assert!(
        !stderr.contains("panicked"),
        "the failure must not be a panic:\n{stderr}"
    );
}

#[test]
fn version_flag_exits_0() {
    let output = movy_bin()
        .arg("--version")
        .output()
        .expect("spawn movy --version");
    assert_eq!(
        output.status.code(),
        Some(0),
        "stderr: {}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(String::from_utf8_lossy(&output.stdout).contains("0.0.4"));
}

#[test]
fn usage_errors_keep_clap_exit_code_2() {
    let output = movy_bin()
        .arg("definitely-not-a-subcommand")
        .output()
        .expect("spawn movy with a bogus subcommand");
    assert_eq!(
        output.status.code(),
        Some(2),
        "clap usage errors keep their own exit code; stderr: {}",
        String::from_utf8_lossy(&output.stderr)
    );
}
