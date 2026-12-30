//! PKG-162 R4 (2026-12-29): Role x Tool/Subcommand spawn-chokepoint regressions.
//!
//! Pure decision, mask, typed-scheduler-skip and CLI-builder tests: no process is spawned,
//! no VM is contacted, no environment variable is mutated - every role is passed explicitly
//! as a string, exactly like the production helpers take it. The controller binary module
//! is included with the same `#[path]` pattern as `azure_heavy_no_movy_fuzz.rs`, so the
//! REAL predicates from `src/main.rs` are exercised (direct Main callers included).

#[allow(dead_code)]
#[rustfmt::skip]
#[path = "../src/main.rs"]
mod controller;

use controller::{
    controller_movy_subcommand_blocked_for_role, controller_tool_arm_blocked_for_role,
    mask_controller_arms_for_node_role,
};
use shadow_rust_controller::scheduler::{ArmSelectionOutcome, ToolArm, Ucb1Bandit};
use shadow_rust_controller::vm_execution_bridge::{
    movy_subcommand_spawn_decision_for_role, tool_arm_spawn_decision_for_role,
    MovyExecutionOptions, MovyObjectMapping, MovySubcommand, RoleSpawnDecision, ShadowNodeRole,
    VmExecutionBridge,
};
use std::collections::HashSet;
use std::path::Path;

const VM1_ROLE: &str = "azure_primary_multirole";
const VM2_ROLE: &str = "azure_heavy_verifier";

/// NEGATIVE: VM2 (azure_heavy_verifier) must block ALL 10 Movy CLI subcommands - the
/// corrected PKG-162 contract is ZERO ALL Movy (fuzz AND non-fuzz, incl. one-shots),
/// at the central bridge decision AND at the direct Main caller gate.
#[test]
fn vm2_heavy_verifier_blocks_all_10_movy_subcommands() {
    for sub in MovySubcommand::ALL {
        assert!(
            matches!(
                movy_subcommand_spawn_decision_for_role(Some(VM2_ROLE), sub),
                RoleSpawnDecision::RoleBlocked { .. }
            ),
            "VM2 must block movy {:?}",
            sub
        );
        assert!(
            controller_movy_subcommand_blocked_for_role(Some(VM2_ROLE), sub).is_some(),
            "direct Main caller gate must block movy {:?} on VM2",
            sub
        );
    }
}

/// POSITIVE: VM1 (azure_primary_multirole) may run ALL 10 Movy CLI subcommands
/// (dedicated Movy engine, event-driven).
#[test]
fn vm1_primary_multirole_allows_all_10_movy_subcommands() {
    for sub in MovySubcommand::ALL {
        assert_eq!(
            movy_subcommand_spawn_decision_for_role(Some(VM1_ROLE), sub),
            RoleSpawnDecision::Allowed,
            "VM1 must allow movy {:?}",
            sub
        );
        assert!(
            controller_movy_subcommand_blocked_for_role(Some(VM1_ROLE), sub).is_none(),
            "VM1 direct caller gate must pass movy {:?}",
            sub
        );
    }
}

/// NEGATIVE: unknown/unset roles are a TYPED UnmanagedNode outcome - never silently
/// defaulted onto the VM1 Movy-only contract nor onto the VM2 zero-Movy contract.
#[test]
fn unknown_and_unset_roles_are_typed_unmanaged_never_defaulted() {
    for raw in [
        None,
        Some(""),
        Some("   "),
        Some("azure"),
        Some("heavy"),
        Some("primary"),
        Some("azure_primary_multirole_extra"),
        Some("gcp_primary_multirole"),
        Some("unexpected"),
    ] {
        let expected = RoleSpawnDecision::UnmanagedNode {
            raw_role: raw.map(str::to_string),
        };
        assert_eq!(
            movy_subcommand_spawn_decision_for_role(raw, MovySubcommand::SuiTest),
            expected,
            "movy decision raw={:?}",
            raw
        );
        assert_eq!(
            tool_arm_spawn_decision_for_role(raw, ToolArm::MovyFuzzer),
            expected,
            "arm decision raw={:?}",
            raw
        );
        assert!(
            controller_movy_subcommand_blocked_for_role(raw, MovySubcommand::SuiFuzz).is_none(),
            "raw={:?} must not gain VM2 semantics",
            raw
        );
        assert!(
            controller_tool_arm_blocked_for_role(raw, ToolArm::MovyConcolic).is_none(),
            "raw={:?} must not gain VM2 semantics",
            raw
        );
    }
}

/// Role resolution is EXACT, not substring: prefixes/suffixes of the two managed role
/// strings must NOT resolve (anti-spoofing, e.g. "azure_heavy_verifier_v2").
#[test]
fn shadow_node_role_resolution_is_exact_not_substring() {
    assert_eq!(
        ShadowNodeRole::from_role_string("azure_primary_multirole"),
        Some(ShadowNodeRole::AzurePrimaryMultirole)
    );
    assert_eq!(
        ShadowNodeRole::from_role_string("azure_heavy_verifier"),
        Some(ShadowNodeRole::AzureHeavyVerifier)
    );
    // trim is normalization of the signal, not substring matching
    assert_eq!(
        ShadowNodeRole::from_role_string("  azure_heavy_verifier  "),
        Some(ShadowNodeRole::AzureHeavyVerifier)
    );
    for not_a_role in [
        "azure",
        "heavy",
        "verifier",
        "primary",
        "multirole",
        "azure_heavy_verifier_v2",
        "xazure_heavy_verifier",
        "gcp_secondary_hybrid",
        "",
    ] {
        assert_eq!(
            ShadowNodeRole::from_role_string(not_a_role),
            None,
            "{:?} must not resolve to a managed role",
            not_a_role
        );
    }
}

/// NEGATIVE + POSITIVE arm matrix: VM1 keeps ONLY the Movy arms; VM2 drops ALL Movy
/// arms but keeps the orthogonal set; unlisted auxiliary arms fail closed on VM2.
#[test]
fn vm_role_arm_matrix_keeps_vm1_movy_only_and_vm2_zero_movy() {
    // VM1: Movy-only
    for movy_arm in [ToolArm::MovyFuzzer, ToolArm::MovyConcolic] {
        assert_eq!(
            tool_arm_spawn_decision_for_role(Some(VM1_ROLE), movy_arm),
            RoleSpawnDecision::Allowed
        );
    }
    for non_movy in [
        ToolArm::SuiMoveProver,
        ToolArm::CertoraCvlm,
        ToolArm::Z3Cvc5Smt,
        ToolArm::RevelaDecompile,
        ToolArm::MoveScanner,
        ToolArm::SkryDatalog,
        ToolArm::Knowdit,
        ToolArm::ParallaxForkReplay,
    ] {
        assert!(
            matches!(
                tool_arm_spawn_decision_for_role(Some(VM1_ROLE), non_movy),
                RoleSpawnDecision::RoleBlocked { .. }
            ),
            "VM1 is Movy-only: {:?} must be denied",
            non_movy
        );
    }
    // VM2: zero ALL Movy, orthogonal set allowed
    for movy_arm in [ToolArm::MovyFuzzer, ToolArm::MovyConcolic] {
        assert!(matches!(
            tool_arm_spawn_decision_for_role(Some(VM2_ROLE), movy_arm),
            RoleSpawnDecision::RoleBlocked { .. }
        ));
    }
    for orthogonal in [
        ToolArm::SuiMoveProver,
        ToolArm::Z3Cvc5Smt,
        ToolArm::RevelaDecompile,
        ToolArm::MoveScanner,
        ToolArm::SkryDatalog,
        ToolArm::SkryTreeSitter,
        ToolArm::Knowdit,
        ToolArm::ParallaxForkReplay,
    ] {
        assert_eq!(
            tool_arm_spawn_decision_for_role(Some(VM2_ROLE), orthogonal),
            RoleSpawnDecision::Allowed,
            "VM2 keeps orthogonal {:?}",
            orthogonal
        );
    }
    for unlisted in [ToolArm::CertoraCvlm, ToolArm::SuiEdssSensor] {
        assert!(
            matches!(
                tool_arm_spawn_decision_for_role(Some(VM2_ROLE), unlisted),
                RoleSpawnDecision::RoleBlocked { .. }
            ),
            "VM2 fails closed for unlisted {:?}",
            unlisted
        );
    }
}

/// The controller eligibility mask applies the same matrix BEFORE selection.
#[test]
fn controller_role_mask_shapes_eligibility_before_selection() {
    // VM1: only Movy arms remain, a non-Movy catalog prior is dropped.
    let mut vm1_eligible: HashSet<ToolArm> =
        ToolArm::all_arms_with_parallax().iter().copied().collect();
    vm1_eligible.insert(ToolArm::SkryTreeSitter);
    let mut vm1_prior = Some((ToolArm::SuiMoveProver, 0.5));
    mask_controller_arms_for_node_role(Some(VM1_ROLE), &mut vm1_eligible, &mut vm1_prior);
    assert_eq!(vm1_eligible.len(), 2);
    assert!(vm1_eligible.contains(&ToolArm::MovyFuzzer));
    assert!(vm1_eligible.contains(&ToolArm::MovyConcolic));
    assert!(vm1_prior.is_none());
    let mut vm1_prior_movy = Some((ToolArm::MovyFuzzer, 0.5));
    mask_controller_arms_for_node_role(Some(VM1_ROLE), &mut vm1_eligible, &mut vm1_prior_movy);
    assert_eq!(vm1_prior_movy, Some((ToolArm::MovyFuzzer, 0.5)));

    // VM2: Movy arms removed, orthogonal set kept, Movy prior dropped.
    let mut vm2_eligible: HashSet<ToolArm> =
        ToolArm::all_arms_with_parallax().iter().copied().collect();
    vm2_eligible.insert(ToolArm::SkryTreeSitter);
    let mut vm2_prior = Some((ToolArm::MovyConcolic, 0.5));
    mask_controller_arms_for_node_role(Some(VM2_ROLE), &mut vm2_eligible, &mut vm2_prior);
    assert!(!vm2_eligible.contains(&ToolArm::MovyFuzzer));
    assert!(!vm2_eligible.contains(&ToolArm::MovyConcolic));
    assert!(vm2_eligible.contains(&ToolArm::SuiMoveProver));
    assert!(vm2_eligible.contains(&ToolArm::Z3Cvc5Smt));
    assert!(vm2_eligible.contains(&ToolArm::RevelaDecompile));
    assert!(vm2_eligible.contains(&ToolArm::MoveScanner));
    assert!(vm2_eligible.contains(&ToolArm::SkryDatalog));
    assert!(vm2_eligible.contains(&ToolArm::SkryTreeSitter));
    assert!(vm2_eligible.contains(&ToolArm::Knowdit));
    assert!(vm2_eligible.contains(&ToolArm::ParallaxForkReplay));
    assert!(vm2_prior.is_none());

    // Unmanaged: strict no-op (no wrong default in either direction).
    let mut unmanaged: HashSet<ToolArm> = [ToolArm::MovyFuzzer, ToolArm::SuiMoveProver]
        .into_iter()
        .collect();
    let unmanaged_before = unmanaged.clone();
    let mut unmanaged_prior = Some((ToolArm::SuiMoveProver, 0.5));
    for raw in [None, Some("unknown-role"), Some("primary")] {
        mask_controller_arms_for_node_role(raw, &mut unmanaged, &mut unmanaged_prior);
    }
    assert_eq!(unmanaged, unmanaged_before);
    assert_eq!(unmanaged_prior, Some((ToolArm::SuiMoveProver, 0.5)));
}

/// NEGATIVE (empty eligibility): the typed scheduler selection keeps a closed mask
/// CLOSED - typed Skip, no `base_available` reopen, no panic. This includes the
/// VM2-shaped case (only Movy arms eligible -> role mask closes them) and the
/// eligible-but-unavailable case.
#[test]
fn scheduler_typed_selection_keeps_closed_eligibility_closed() {
    let bandit = Ucb1Bandit::default();
    let empty: HashSet<ToolArm> = HashSet::new();
    assert!(matches!(
        bandit.select_arm_contextual_scored_with_mask_typed(
            "MATH_01", true, false, false, &empty, None
        ),
        ArmSelectionOutcome::SkippedClosedEligibility {
            eligible_arms: 0,
            ..
        }
    ));

    // Mask fully filtered out (arm not present in base availability) stays closed.
    let only_edss: HashSet<ToolArm> = [ToolArm::SuiEdssSensor].into_iter().collect();
    assert!(matches!(
        bandit.select_arm_contextual_scored_with_mask_typed(
            "MATH_01", true, false, false, &only_edss, None
        ),
        ArmSelectionOutcome::SkippedClosedEligibility { .. }
    ));

    // Eligible-but-unavailable Movy arm stays closed (VM2-shaped: the only eligible arm
    // was role-masked or marked unavailable).
    let only_fuzz: HashSet<ToolArm> = [ToolArm::MovyFuzzer].into_iter().collect();
    let mut unavailable_bandit = Ucb1Bandit::default();
    unavailable_bandit.mark_arm_unavailable(ToolArm::MovyFuzzer);
    assert!(matches!(
        unavailable_bandit.select_arm_contextual_scored_with_mask_typed(
            "MATH_01", true, false, false, &only_fuzz, None
        ),
        ArmSelectionOutcome::SkippedClosedEligibility { .. }
    ));

    // POSITIVE: the eligible PARALLAX re-add survives in the typed API (v14-pinned
    // semantics).
    let only_parallax: HashSet<ToolArm> = [ToolArm::ParallaxForkReplay].into_iter().collect();
    assert!(matches!(
        bandit.select_arm_contextual_scored_with_mask_typed(
            "DOM014",
            true,
            true,
            false,
            &only_parallax,
            None
        ),
        ArmSelectionOutcome::Selected {
            arm: ToolArm::ParallaxForkReplay,
            ..
        }
    ));

    // The legacy tuple API keeps its pinned compat behavior (returns an arm from the
    // reopened base set) - it is documented as NOT the production path anymore.
    let legacy =
        bandit.select_arm_contextual_scored_with_mask("MATH_01", true, false, false, &empty, None);
    assert!(ToolArm::all_arms().contains(&legacy.0));
}

/// Full chain: role mask closes eligibility -> typed selection skips (the production
/// integration shape of main.rs: mask_controller_arms_for_node_role ->
/// select_arm_with_catalog_prior_typed -> SkippedClosedEligibility).
#[test]
fn role_mask_then_typed_selection_skips_instead_of_reopening() {
    // VM2 shape: only Movy arms were eligible, the role mask closes them all.
    let mut vm2_eligible: HashSet<ToolArm> = [ToolArm::MovyFuzzer, ToolArm::MovyConcolic]
        .into_iter()
        .collect();
    let mut vm2_prior = Some((ToolArm::MovyFuzzer, 0.9));
    mask_controller_arms_for_node_role(Some(VM2_ROLE), &mut vm2_eligible, &mut vm2_prior);
    assert!(vm2_eligible.is_empty());
    assert!(vm2_prior.is_none());
    let mut vm2_bandit = Ucb1Bandit::default();
    assert!(matches!(
        controller::select_arm_with_catalog_prior_typed(
            &mut vm2_bandit,
            "STATE_01",
            true,
            false,
            false,
            &vm2_eligible,
            None,
        ),
        ArmSelectionOutcome::SkippedClosedEligibility { .. }
    ));

    // VM1 shape: only orthogonal arms were eligible, the role mask closes them all.
    let mut vm1_eligible: HashSet<ToolArm> =
        [ToolArm::SuiMoveProver, ToolArm::Z3Cvc5Smt, ToolArm::Knowdit]
            .into_iter()
            .collect();
    mask_controller_arms_for_node_role(Some(VM1_ROLE), &mut vm1_eligible, &mut None);
    assert!(vm1_eligible.is_empty());
    let mut vm1_bandit = Ucb1Bandit::default();
    assert!(matches!(
        controller::select_arm_with_catalog_prior_typed(
            &mut vm1_bandit,
            "MATH_01",
            true,
            false,
            false,
            &vm1_eligible,
            None,
        ),
        ArmSelectionOutcome::SkippedClosedEligibility { .. }
    ));
}

/// NEGATIVE (direct Main callers): the post-Prover `movy sui test` supplement, the
/// `MovyConcolic` arm and the co-verifier (secondary followup) are all role-gated on
/// VM2; VM1 and unmanaged nodes keep their historical behavior.
#[test]
fn direct_main_caller_gates_block_vm2_only() {
    // post-Prover `movy sui test` supplement (SuiMoveProver arm in primary_fut)
    assert!(
        controller_movy_subcommand_blocked_for_role(Some(VM2_ROLE), MovySubcommand::SuiTest)
            .is_some()
    );
    assert!(
        controller_movy_subcommand_blocked_for_role(Some(VM1_ROLE), MovySubcommand::SuiTest)
            .is_none()
    );
    assert!(controller_movy_subcommand_blocked_for_role(None, MovySubcommand::SuiTest).is_none());

    // MovyConcolic arm (primary_fut) AND the secondary followup co-verifier dispatch
    assert!(controller_tool_arm_blocked_for_role(Some(VM2_ROLE), ToolArm::MovyConcolic).is_some());
    assert!(controller_tool_arm_blocked_for_role(Some(VM1_ROLE), ToolArm::MovyConcolic).is_none());
    assert!(controller_tool_arm_blocked_for_role(None, ToolArm::MovyConcolic).is_none());

    // Cross-check: VM1 denies the orthogonal arms at the direct-caller level (Movy-only),
    // VM2 allows them (orthogonal contract).
    for arm in [
        ToolArm::SuiMoveProver,
        ToolArm::Knowdit,
        ToolArm::ParallaxForkReplay,
    ] {
        assert!(
            controller_tool_arm_blocked_for_role(Some(VM1_ROLE), arm).is_some(),
            "VM1 Movy-only: {:?}",
            arm
        );
        assert!(
            controller_tool_arm_blocked_for_role(Some(VM2_ROLE), arm).is_none(),
            "VM2 orthogonal: {:?}",
            arm
        );
    }
}

fn object_mapping_opts() -> MovyExecutionOptions {
    MovyExecutionOptions {
        object_mappings: vec![MovyObjectMapping {
            move_type: "0x2::sui::SUI".to_string(),
            object_id: "0x999".to_string(),
        }],
        ..Default::default()
    }
}

/// POSITIVE (CLI): `movy sui test --object-mapping` emits the REAL Movy parser format
/// `<MoveType>/0x<object_id>` (movy/src/sui/test.rs resolve_object_mapping) - never the
/// legacy `param=object` form.
#[test]
fn movy_sui_test_object_mapping_emits_real_type_slash_object() {
    let args = VmExecutionBridge::build_movy_cmd_args(
        MovySubcommand::SuiTest,
        Path::new("dummy/pkg"),
        &object_mapping_opts(),
    )
    .expect("sui test args must build");
    assert!(
        args.windows(2)
            .any(|w| w == ["--object-mapping", "0x2::sui::SUI/0x999"]),
        "expected <type>/0x<object_id> emission, got {:?}",
        args
    );
    assert!(
        !args.iter().any(|a| a.contains('=')),
        "no legacy param=object emission allowed, got {:?}",
        args
    );
}

/// NEGATIVE (CLI): a missing real Move type binding (empty type, legacy parameter name
/// without `::`, or a non-0x object id) fails CLOSED at build time - never a blind
/// `param/object` rewrite.
#[test]
fn movy_sui_test_object_mapping_without_real_type_fails_closed() {
    for bad in [
        MovyObjectMapping {
            move_type: String::new(),
            object_id: "0x999".to_string(),
        },
        MovyObjectMapping {
            move_type: "   ".to_string(),
            object_id: "0x999".to_string(),
        },
        MovyObjectMapping {
            move_type: "pool".to_string(),
            object_id: "0x999".to_string(),
        },
        MovyObjectMapping {
            move_type: "0x2::sui::SUI".to_string(),
            object_id: "999".to_string(),
        },
        MovyObjectMapping {
            move_type: "0x2::sui::SUI".to_string(),
            object_id: "0x".to_string(),
        },
    ] {
        let opts = MovyExecutionOptions {
            object_mappings: vec![bad],
            ..Default::default()
        };
        let err = VmExecutionBridge::build_movy_cmd_args(
            MovySubcommand::SuiTest,
            Path::new("dummy/pkg"),
            &opts,
        )
        .expect_err("missing real Move type binding must fail closed");
        assert!(
            err.contains("real Move type binding"),
            "honest fail-closed error expected, got: {}",
            err
        );
    }
}

/// NEGATIVE (CLI flag discipline): `--object-mapping` stays on `movy sui test` ONLY -
/// none of the other 9 subcommands may carry it, and no subcommand may carry
/// `-f`/`--force-removal` for any role (flag validity is role-independent).
#[test]
fn object_mapping_and_force_removal_flags_stay_disciplined_across_all_10_subcommands() {
    let opts = object_mapping_opts();
    for sub in [
        MovySubcommand::SuiFuzz,
        MovySubcommand::SuiFuzzOne,
        MovySubcommand::SuiTraceTx,
        MovySubcommand::SuiBuildDeploy,
        MovySubcommand::SuiReplaySeed,
        MovySubcommand::SuiStaticAnalysis,
        MovySubcommand::AnalysisExportRepoInfo,
        MovySubcommand::AnalysisCallGraph,
        MovySubcommand::AnalysisTypeGraph,
    ] {
        if let Ok(args) = VmExecutionBridge::build_movy_cmd_args(sub, Path::new("dummy/pkg"), &opts)
        {
            assert!(
                !args.contains(&"--object-mapping".to_string()),
                "{:?} must never carry --object-mapping (sui test ONLY)",
                sub
            );
            assert!(
                !args.contains(&"-f".to_string()) && !args.contains(&"--force-removal".to_string()),
                "{:?} must never carry -f/--force-removal",
                sub
            );
        }
    }
    let sui_test_args = VmExecutionBridge::build_movy_cmd_args(
        MovySubcommand::SuiTest,
        Path::new("dummy/pkg"),
        &opts,
    )
    .unwrap();
    assert!(sui_test_args.contains(&"--object-mapping".to_string()));
    assert!(!sui_test_args.contains(&"-f".to_string()));
    assert!(!sui_test_args.contains(&"--force-removal".to_string()));
}
