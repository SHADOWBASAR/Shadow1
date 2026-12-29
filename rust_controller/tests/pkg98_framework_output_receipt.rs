use sha2::{Digest, Sha256};
use shadow_rust_controller::vm_execution_bridge::{ProcessRunResult, VmExecutionBridge};

#[test]
fn receipt_hashes_exact_real_process_bytes_without_promoting_evidence() {
    let input = b"module 0x2::sample {}";
    let run = ProcessRunResult {
        exit_code: 0,
        stdout: "Move module output\n".to_string(),
        stderr: "warning: not a proof".to_string(),
        duration_ms: 12,
    };
    let receipt = run.framework_receipt("Revela", Some("1.0.1-alpha"), input);
    assert_eq!(receipt.tool_version.as_deref(), Some("1.0.1-alpha"));
    assert_eq!(receipt.input_sha256, format!("{:x}", Sha256::digest(input)));
    assert_eq!(
        receipt.artifact_sha256.as_deref(),
        Some(format!("{:x}", Sha256::digest(run.stdout.as_bytes())).as_str())
    );
    assert_eq!(receipt.exit_code, 0);
    assert_eq!(receipt.verdict, "OUTPUT_UNPROVEN");
    assert!(!serde_json::to_string(&receipt).unwrap().contains("warning"));
}

#[test]
fn failures_timeout_and_missing_version_never_become_artifacts() {
    for (code, expected) in [
        (101, "FAILED_UNPROVEN"),
        (124, "TIMEOUT"),
        (127, "TOOL_UNAVAILABLE"),
    ] {
        let run = ProcessRunResult {
            exit_code: code,
            stdout: "stale stdout".into(),
            stderr: "secret stderr".into(),
            duration_ms: 1,
        };
        let receipt = run.framework_receipt("Skry", None, b"input");
        assert_eq!(receipt.verdict, expected);
        assert_eq!(receipt.artifact_sha256, None);
        assert_eq!(receipt.tool_version, None);
    }
    let empty = ProcessRunResult {
        exit_code: 0,
        stdout: String::new(),
        stderr: String::new(),
        duration_ms: 0,
    };
    assert_eq!(
        empty.framework_receipt("Movy", None, b"input").verdict,
        "NO_OUTPUT_UNPROVEN"
    );
}

#[test]
fn skry_wrapper_with_missing_root_is_not_runnable() {
    let temp = std::env::temp_dir().join(format!("pkg98_skry_{}", std::process::id()));
    std::fs::create_dir_all(&temp).unwrap();
    let missing = temp.join("absent");
    let wrapper = temp.join("skry");
    std::fs::write(&wrapper, format!("#!/usr/bin/env bash\nSKRY_ROOT=\"{}\"\nexec \"$SKRY_ROOT/.venv/bin/python\" \"$SKRY_ROOT/src/main.py\"\n", missing.display())).unwrap();
    assert!(!VmExecutionBridge::skry_wrapper_interpreter_available(
        &wrapper
    ));
    // No VM execution; caller falls back to source or explicit ToolUnavailable (127).
    std::fs::remove_file(wrapper).unwrap();
    std::fs::remove_dir(temp).unwrap();
}

#[test]
fn move_scanner_zero_file_success_is_not_a_completed_scan() {
    let mut run = ProcessRunResult {
        exit_code: 0,
        stdout: "status=Scanned package=move files=0 findings=0\n".into(),
        stderr: String::new(),
        duration_ms: 5,
    };
    VmExecutionBridge::fail_closed_zero_file_move_scan(&mut run, true);
    assert_eq!(run.exit_code, 2);
    assert!(run.stderr.contains("NoMoveSourcesScanned"));
    assert_eq!(
        run.framework_receipt("MoveScanner", Some("1.0.0"), b"Move.toml")
            .artifact_sha256,
        None
    );

    let mut real = ProcessRunResult {
        stdout: "status=Scanned files=1 findings=0".into(),
        ..run.clone()
    };
    real.exit_code = 0;
    VmExecutionBridge::fail_closed_zero_file_move_scan(&mut real, true);
    assert_eq!(real.exit_code, 0);
    let mut nonexistent_source = ProcessRunResult {
        exit_code: 0,
        ..run
    };
    VmExecutionBridge::fail_closed_zero_file_move_scan(&mut nonexistent_source, false);
    assert_eq!(nonexistent_source.exit_code, 0);
}
