//! PKG163 CodeRabbit crosscut: Rust-side regressions only.
//! No process spawn, network access, productive activation or Mainnet transaction.

use shadow_rust_controller::framework_adapters::{
    FrameworkExecutionRequest, UnifiedFrameworkController,
};
use shadow_rust_controller::scheduler::ToolArm;
use shadow_rust_controller::vm_execution_bridge::MovyObjectMapping;

fn sample_req() -> FrameworkExecutionRequest {
    FrameworkExecutionRequest {
        job_id: "job-pkg163-crosscut".to_string(),
        target_protocol: "cetus".to_string(),
        target_package_id: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
            .to_string(),
        target_module: "clmm".to_string(),
        tool: ToolArm::MovyFuzzer,
        property_spec_id: "M1".to_string(),
        oracle_harness_path: None,
        msl_spec_path: None,
        timeout_seconds: 60,
        ptb_max_commands: 15,
        simulated_oracle_lag_ms: 0,
        custom_cli_flags: vec![],
    }
}

fn valid_mapping() -> MovyObjectMapping {
    MovyObjectMapping {
        move_type: "0x2::sui::SUI".to_string(),
        object_id: "0x9990000000000000000000000000000000000000000000000000000000000009".to_string(),
    }
}

#[test]
fn legacy_object_mappings_plus_test_types_returns_no_command_without_panic() {
    let outcome = std::panic::catch_unwind(|| {
        UnifiedFrameworkController::build_movy_autonomous_cli_args(
            &sample_req(),
            341905794,
            "http://127.0.0.1:9005",
            &[valid_mapping()],
            &["0x2::sui::SUI".to_string()],
        )
    });
    let args = outcome.expect("legacy object_mappings + test_types must not panic");
    assert!(
        args.is_empty(),
        "incompatible CLI combination must fail closed"
    );

    let typed = UnifiedFrameworkController::build_movy_autonomous_cli_args_r4(
        &sample_req(),
        341905794,
        "http://127.0.0.1:9005",
        &[valid_mapping()],
        &["0x2::sui::SUI".to_string()],
        None,
    );
    let error = typed.expect_err("typed builder must retain the real diagnostic");
    assert!(error.contains("--test-ty"), "unexpected error: {error}");
}

#[test]
fn scheduler_schema_file_exactly_matches_schemars_export() {
    let exported = shadow_scheduler::scheduler_event_reset_schema_json();
    let exported: serde_json::Value =
        serde_json::from_str(&exported).expect("Rust schema export must be JSON");
    let on_disk: serde_json::Value = serde_json::from_str(include_str!(
        "../../schemas/scheduler_event_reset_ucb.schema.json"
    ))
    .expect("checked-in scheduler schema must be JSON");
    assert_eq!(on_disk, exported);
}

#[test]
fn sqlite_worker_receives_one_shared_remaining_rpc_budget() {
    let source = include_str!("../src/storage_router/sqlite_bus.rs");
    for required in [
        "let rpc_deadline",
        "rpc_deadline.saturating_duration_since",
        "recv_timeout(remaining)",
        "let sqlite_budget_ms = remaining_ms.min(busy_timeout_ms)",
        "\"busy_timeout_ms\".to_string()",
        "get_conn(dbp, busy_timeout_ms)",
        "PRAGMA busy_timeout = {busy_timeout_ms}",
        "script = req[\"sql\"].replace(",
    ] {
        assert!(
            source.contains(required),
            "missing SQLite budget contract: {required}"
        );
    }
    assert!(!source.contains("sqlite3.connect(rp, timeout=5.0"));
    assert!(!source.contains("c.execute(\"PRAGMA busy_timeout = 5000\")"));
}
