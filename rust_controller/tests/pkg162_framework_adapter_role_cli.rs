//! PKG-162 FRAMEWORK-ADAPTER-CLOSURE (2026-12-29): role-CLI regressions for
//! `UnifiedFrameworkController::build_movy_autonomous_cli_args(_r4)`.
//!
//! Pure builder/decision tests - no process is spawned, no VM is contacted, no
//! environment variable is mutated: every node role is passed explicitly as a
//! string, exactly like the R4 API predicates take it
//! (`movy_subcommand_spawn_decision_for_role`, `MovyObjectMapping`,
//! `VmExecutionBridge::build_movy_cmd_args` via the adapter).
//!
//! Closure contract (R4 follow-up, this task):
//!   * `--object-mapping` is a `movy sui test`-ONLY flag and must be emitted in the
//!     upstream `resolve_object_mapping` format `<MoveType>/0x<object_id>` - never
//!     the legacy `param=object` form, never on `movy sui fuzz`.
//!   * The mapping list is typed (`MovyObjectMapping`); a missing real Move type
//!     binding (empty, no `::`, non-`0x` id, bare `0x`) fails closed.
//!   * VM2 `azure_heavy_verifier` = ZERO ALL Movy blocks BOTH autonomous paths
//!     (fuzz and `sui test`) at the adapter; VM1 keeps all 10 subcommands;
//!     unknown/unset roles are typed `UnmanagedNode` and are not defaulted.

use std::path::{Path, PathBuf};

use shadow_rust_controller::framework_adapters::{
    FrameworkExecutionRequest, UnifiedFrameworkController,
};
use shadow_rust_controller::scheduler::ToolArm;
use shadow_rust_controller::vm_execution_bridge::{
    movy_subcommand_spawn_decision_for_role, MovyExecutionOptions, MovyObjectMapping,
    MovySubcommand, RoleSpawnDecision, VmExecutionBridge,
};

const VM1_ROLE: &str = "azure_primary_multirole";
const VM2_ROLE: &str = "azure_heavy_verifier";
const SUI_TYPE: &str = "0x2::sui::SUI";
const SUI_OBJECT: &str = "0x9990000000000000000000000000000000000000000000000000000000000009";

fn sample_req() -> FrameworkExecutionRequest {
    FrameworkExecutionRequest {
        job_id: "job-pkg162-fac-001".to_string(),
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
        move_type: SUI_TYPE.to_string(),
        object_id: SUI_OBJECT.to_string(),
    }
}

/// POSITIVE parity: with EMPTY mappings the builder keeps the exact historical
/// autonomous `movy sui fuzz` surface (incl. the `--objects` fan-out) and never
/// emits `--object-mapping` on fuzz.
#[test]
fn empty_mappings_keep_fuzz_path_and_never_emit_object_mapping() {
    let args = UnifiedFrameworkController::build_movy_autonomous_cli_args(
        &sample_req(),
        341905794,
        "",
        &[],
        &[],
    );
    assert_eq!(&args[0..2], &["sui".to_string(), "fuzz".to_string()]);
    assert!(!args.contains(&"--object-mapping".to_string()));
    assert!(args.contains(&"--objects".to_string()));
    assert!(args.contains(&"--typed-bug-abort".to_string()));
}

/// POSITIVE: non-empty mappings switch the builder to `movy sui test` and emit the
/// upstream `<type>/0x<object_id>` form; the fuzz-only `--objects` fan-out and the
/// fuzz-only `--typed-bug-abort` stay OFF that path.
#[test]
fn object_mappings_switch_to_sui_test_with_type_slash_object() {
    let args = UnifiedFrameworkController::build_movy_autonomous_cli_args(
        &sample_req(),
        341905794,
        "",
        &[valid_mapping()],
        &[],
    );
    assert_eq!(&args[0..2], &["sui".to_string(), "test".to_string()]);
    let idx = args
        .iter()
        .position(|a| a == "--object-mapping")
        .expect("--object-mapping must be present on the sui test path");
    assert_eq!(args[idx + 1], format!("{SUI_TYPE}/{SUI_OBJECT}"));
    assert!(!args[idx + 1].contains('='));
    assert!(!args.contains(&"--objects".to_string()));
    assert!(!args.contains(&"--typed-bug-abort".to_string()));
    assert!(args.contains(&"-l".to_string()));
    assert!(args.contains(&"--checkpoint".to_string()));
    assert!(args.contains(&"341905794".to_string()));
    assert!(args.contains(&"-r".to_string()));
}

/// NEGATIVE: the legacy parameter-name form (`pool` without `::`) fails closed in
/// the untyped entry point with its documented empty "no spawnable command"
/// sentinel instead of emitting `param=object` again or panicking.
#[test]
fn legacy_param_name_object_mapping_fails_closed() {
    let args = UnifiedFrameworkController::build_movy_autonomous_cli_args(
        &sample_req(),
        341905794,
        "",
        &[MovyObjectMapping {
            move_type: "pool".to_string(),
            object_id: SUI_OBJECT.to_string(),
        }],
        &[],
    );
    assert!(
        args.is_empty(),
        "invalid legacy object mapping must return the fail-closed empty sentinel"
    );
}

/// NEGATIVE: every mapping without a real Move type binding (empty type, legacy
/// parameter name, non-`0x` id, bare `0x`) is rejected fail-closed by the typed
/// entry point - no blind `=`-to-`/` rewrite, no guessed type.
#[test]
fn typed_builder_rejects_invalid_object_mappings() {
    for bad in [
        MovyObjectMapping {
            move_type: String::new(),
            object_id: SUI_OBJECT.to_string(),
        },
        MovyObjectMapping {
            move_type: "pool".to_string(),
            object_id: SUI_OBJECT.to_string(),
        },
        MovyObjectMapping {
            move_type: SUI_TYPE.to_string(),
            object_id: "999".to_string(),
        },
        MovyObjectMapping {
            move_type: SUI_TYPE.to_string(),
            object_id: "0x".to_string(),
        },
    ] {
        let err = UnifiedFrameworkController::build_movy_autonomous_cli_args_r4(
            &sample_req(),
            341905794,
            "",
            &[bad],
            &[],
            None,
        )
        .expect_err("invalid object mapping must fail closed");
        assert!(
            err.contains("object-mapping requires a real Move type binding"),
            "unexpected error: {err}"
        );
    }
}

/// NEGATIVE: VM2 (azure_heavy_verifier) is ZERO ALL Movy - the typed adapter entry
/// must deny BOTH autonomous paths (fuzz AND `sui test`) with the honest
/// `FrameworkAdapterRoleGuard` marker and the R4 role/reason.
#[test]
fn vm2_zero_all_movy_blocks_fuzz_and_sui_test_paths() {
    for mappings in [vec![], vec![valid_mapping()]] {
        let err = UnifiedFrameworkController::build_movy_autonomous_cli_args_r4(
            &sample_req(),
            341905794,
            "",
            &mappings,
            &[],
            Some(VM2_ROLE),
        )
        .expect_err("VM2 must block every movy autonomous path");
        assert!(
            err.contains("[FrameworkAdapterRoleGuard]"),
            "marker missing: {err}"
        );
        assert!(err.contains("azure_heavy_verifier"), "role missing: {err}");
        assert!(err.contains("ZERO ALL Movy"), "R4 reason missing: {err}");
    }
}

/// POSITIVE: VM1 (azure_primary_multirole, the dedicated Movy engine) and typed
/// `UnmanagedNode` roles (None/unknown/empty) keep building their argument sets.
#[test]
fn vm1_and_unmanaged_roles_keep_building() {
    for role in [Some(VM1_ROLE), None, Some("gcp_secondary_hybrid"), Some("")] {
        let fuzz_args = UnifiedFrameworkController::build_movy_autonomous_cli_args_r4(
            &sample_req(),
            341905794,
            "",
            &[],
            &[],
            role,
        )
        .expect("fuzz path must build for VM1/UnmanagedNode");
        assert_eq!(&fuzz_args[0..2], &["sui".to_string(), "fuzz".to_string()]);

        let test_args = UnifiedFrameworkController::build_movy_autonomous_cli_args_r4(
            &sample_req(),
            341905794,
            "",
            &[valid_mapping()],
            &[],
            role,
        )
        .expect("sui test path must build for VM1/UnmanagedNode");
        assert_eq!(&test_args[0..2], &["sui".to_string(), "test".to_string()]);
        assert!(test_args.contains(&format!("{SUI_TYPE}/{SUI_OBJECT}")));
    }
}

/// The adapter gate reuses the R4 API 1:1: the typed builder errs exactly when the
/// central `movy_subcommand_spawn_decision_for_role` returns `RoleBlocked` for the
/// subcommand the adapter would build (SuiFuzz for empty, SuiTest for mappings).
#[test]
fn typed_gate_is_bound_to_r4_spawn_decision_api() {
    for role in [
        Some(VM1_ROLE),
        Some(VM2_ROLE),
        None,
        Some("azure_heavy_verifier_v2"),
    ] {
        for (mappings, sub) in [
            (vec![], MovySubcommand::SuiFuzz),
            (vec![valid_mapping()], MovySubcommand::SuiTest),
        ] {
            let decision = movy_subcommand_spawn_decision_for_role(role, sub);
            let result = UnifiedFrameworkController::build_movy_autonomous_cli_args_r4(
                &sample_req(),
                341905794,
                "",
                &mappings,
                &[],
                role,
            );
            match decision {
                RoleSpawnDecision::RoleBlocked { .. } => {
                    assert!(result.is_err(), "role={role:?} sub={sub:?}")
                }
                RoleSpawnDecision::Allowed | RoleSpawnDecision::UnmanagedNode { .. } => {
                    assert!(result.is_ok(), "role={role:?} sub={sub:?}")
                }
            }
        }
    }
}

/// NEGATIVE: `--test-ty` entries cannot be emitted on the `movy sui test` mapping
/// path (upstream `SuiTestArgs.test_ty` needs `<pkg::module::func>:<index>/<type>`);
/// the legacy bare-type entries fail closed instead of producing an invalid flag.
#[test]
fn test_types_are_rejected_on_the_sui_test_mapping_path() {
    let err = UnifiedFrameworkController::build_movy_autonomous_cli_args_r4(
        &sample_req(),
        341905794,
        "",
        &[valid_mapping()],
        &["0x2::sui::SUI".to_string()],
        Some(VM1_ROLE),
    )
    .expect_err("test types + object mappings must fail closed");
    assert!(err.contains("--test-ty"), "unexpected error: {err}");
}

/// POSITIVE (fork hygiene): a local PARALLAX fork RPC (:9005) is carried onto the
/// `sui test` path verbatim (no default-endpoint rewrite, no graphql flags).
#[test]
fn local_fork_rpc_is_carried_onto_the_sui_test_path() {
    let args = UnifiedFrameworkController::build_movy_autonomous_cli_args(
        &sample_req(),
        341905794,
        "http://127.0.0.1:9005",
        &[valid_mapping()],
        &[],
    );
    assert_eq!(&args[0..2], &["sui".to_string(), "test".to_string()]);
    let idx = args
        .iter()
        .position(|a| a == "-r")
        .expect("-r must be present");
    assert_eq!(args[idx + 1], "http://127.0.0.1:9005");
    assert!(!args.contains(&"--graphql-deployment".to_string()));
}

/// POSITIVE: multiple mappings are emitted in input order, one `--object-mapping`
/// per entry (same-typed accumulation semantics of the upstream CLI).
#[test]
fn multiple_mappings_emit_one_flag_each_in_order() {
    let second = MovyObjectMapping {
        move_type: "0x2::coin::Coin<0x2::sui::SUI>".to_string(),
        object_id: "0x8880000000000000000000000000000000000000000000000000000000000008".to_string(),
    };
    let args = UnifiedFrameworkController::build_movy_autonomous_cli_args_r4(
        &sample_req(),
        341905794,
        "",
        &[valid_mapping(), second.clone()],
        &[],
        Some(VM1_ROLE),
    )
    .expect("two valid mappings must build");
    let positions: Vec<usize> = args
        .iter()
        .enumerate()
        .filter_map(|(i, a)| (a == "--object-mapping").then_some(i))
        .collect();
    assert_eq!(positions.len(), 2);
    assert_eq!(args[positions[0] + 1], format!("{SUI_TYPE}/{SUI_OBJECT}"));
    assert_eq!(
        args[positions[1] + 1],
        format!("{}/{}", second.move_type, second.object_id)
    );
    assert!(positions[0] < positions[1]);
}

// ---------------------------------------------------------------------------
// PKG-162 R4-SUITEST-FLAG-CLOSURE (2026-12-29): bridge-level pins for the two
// flag/subcommand contracts verified against the vendored Movy parser
// (`external_frameworks/movy/crates/movy/src/sui/{test,fuzz,mod}.rs`,
// SHA-identical between the worktree and the VM2 Ersin5 staging tree):
//   * `--typed-bug-abort` exists ONLY on `SuiFuzzArgs` (fuzz.rs) - it must never
//     be attached to `movy sui test` (SuiTestArgs has no such field).
//   * `--test-ty` exists ONLY on `SuiTestArgs` (test.rs) with the strict
//     `<pkg::module::func>:<index>/<type>` format - the bridge never emits it
//     on any subcommand (the correct Python emitter lives in
//     scripts/movy_dual_solver_sync_orchestrator.py, `movy sui test` only).
// ---------------------------------------------------------------------------

fn loaded_bridge_options() -> MovyExecutionOptions {
    MovyExecutionOptions {
        rpc_endpoint: Some("http://127.0.0.1:9002".to_string()),
        checkpoint: Some(341_905_794),
        epoch: Some(1296),
        epoch_ms: Some(1_730_300_000_000),
        typed_bug_abort: true,
        object_mappings: vec![valid_mapping()],
        lcov: Some(PathBuf::from("/tmp/pkg162_suitest_flag.lcov")),
        machine_output: Some(PathBuf::from("/tmp/pkg162_suitest_flag.json")),
        ..Default::default()
    }
}

/// NEGATIVE (fuzz-only flag on sui test): even with `typed_bug_abort = true` the
/// bridge must never attach `--typed-bug-abort` to `movy sui test` - the vendored
/// `SuiTestArgs` parser has no such field and would reject the command line.
#[test]
fn bridge_sui_test_args_never_emit_fuzz_only_typed_bug_abort() {
    let args = VmExecutionBridge::build_movy_cmd_args(
        MovySubcommand::SuiTest,
        Path::new("dummy/pkg"),
        &loaded_bridge_options(),
    )
    .expect("sui test args must build");
    assert_eq!(&args[0..2], &["sui".to_string(), "test".to_string()]);
    assert!(!args.contains(&"--typed-bug-abort".to_string()));
    // valid SuiTestArgs surface stays intact
    assert!(args.contains(&"-r".to_string()));
    assert!(args.contains(&"--object-mapping".to_string()));
}

/// POSITIVE (fuzz keeps its own flag) + NEGATIVE (test-only flag never on fuzz):
/// `movy sui fuzz` keeps `--typed-bug-abort` (SuiFuzzArgs) and never receives
/// `--test-ty` (SuiTestArgs-only, strict `<func>:<index>/<type>` format).
#[test]
fn bridge_fuzz_keeps_typed_bug_abort_and_never_emits_test_ty() {
    let args = VmExecutionBridge::build_movy_cmd_args(
        MovySubcommand::SuiFuzz,
        Path::new("dummy/pkg"),
        &loaded_bridge_options(),
    )
    .expect("fuzz args must build");
    assert_eq!(&args[0..2], &["sui".to_string(), "fuzz".to_string()]);
    assert!(args.contains(&"--typed-bug-abort".to_string()));
    assert!(!args.contains(&"--test-ty".to_string()));
    assert!(!args.contains(&"--object-mapping".to_string()));
}

/// NEGATIVE (test-only flag on other subcommands): the sui-test-only
/// `--object-mapping` entries are dropped on `movy sui fuzz` (Astra-P0 contract).
#[test]
fn bridge_fuzz_drops_sui_test_only_object_mappings() {
    let args = VmExecutionBridge::build_movy_cmd_args(
        MovySubcommand::SuiFuzz,
        Path::new("dummy/pkg"),
        &loaded_bridge_options(),
    )
    .expect("fuzz args must build");
    assert!(!args.contains(&"--object-mapping".to_string()));
    assert!(args
        .iter()
        .all(|a| !a.contains(&format!("{SUI_TYPE}/{SUI_OBJECT}"))));
}

/// NEGATIVE (fail-closed preserved): an object mapping without a real Move type
/// binding still fails closed at the bridge `sui test` builder - the R4 contract
/// from PKG162-R4/PKG162-FRAMEWORK-ADAPTER-CLOSURE is unchanged.
#[test]
fn bridge_sui_test_invalid_object_mapping_still_fails_closed() {
    let mut opts = loaded_bridge_options();
    opts.object_mappings = vec![MovyObjectMapping {
        move_type: "pool".to_string(),
        object_id: SUI_OBJECT.to_string(),
    }];
    let err = VmExecutionBridge::build_movy_cmd_args(
        MovySubcommand::SuiTest,
        Path::new("dummy/pkg"),
        &opts,
    )
    .expect_err("invalid mapping must fail closed at the bridge");
    assert!(
        err.contains("object-mapping requires a real Move type binding"),
        "unexpected error: {err}"
    );
}

/// Flag x Subcommand matrix against the vendored parser: for EVERY subcommand
/// that builds, `--test-ty` must never appear (the bridge emits it nowhere), and
/// the fuzz/test-only flags stay on their own subcommand (`--typed-bug-abort`
/// only on fuzz, `--object-mapping` only on sui test).
#[test]
fn bridge_flag_matrix_matches_vendored_movy_parser() {
    let opts = loaded_bridge_options();
    for sub in MovySubcommand::ALL {
        if let Ok(args) = VmExecutionBridge::build_movy_cmd_args(sub, Path::new("dummy/pkg"), &opts)
        {
            assert!(
                !args.contains(&"--test-ty".to_string()),
                "--test-ty is SuiTestArgs-only: {sub:?}"
            );
            match sub {
                MovySubcommand::SuiTest => {
                    assert!(!args.contains(&"--typed-bug-abort".to_string()));
                    assert!(args.contains(&"--object-mapping".to_string()));
                }
                MovySubcommand::SuiFuzz => {
                    assert!(args.contains(&"--typed-bug-abort".to_string()));
                    assert!(!args.contains(&"--object-mapping".to_string()));
                }
                _ => {}
            }
        }
    }
}
