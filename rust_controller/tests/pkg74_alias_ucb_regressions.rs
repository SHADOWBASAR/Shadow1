//! PKG-74 Regression Suite:
//! - b-belobog-alias: Unifying belobog alias onto MovyConcolic; belobog NEVER qualifies as an E2 witness.
//! - b-ucb-audit: Auditing UCB reward zeroing (0.0 for Timeout, Error, Unavailable, NotApplicable, Mock, ungrounded, filter drops).
//! - c-knowdit-alias: Canonical Knowdit_Semantics alias resolution and tool/family normalization.

use shadow_rust_controller::result_schema::{ExecutionStatus, NormalizedResult, PropertyStatus};
use shadow_rust_controller::scheduler::{
    canonical_capability_alias, compute_grounded_execution_reward, ToolArm, Ucb1Bandit,
};

#[test]
fn test_pkg74_canonical_capability_alias_belobog() {
    // Belobog is strictly a historical capability alias; concolic lives in Movy.
    assert_eq!(
        canonical_capability_alias("belobog"),
        Some(ToolArm::MovyConcolic)
    );
    assert_eq!(
        canonical_capability_alias("belobog_concolic"),
        Some(ToolArm::MovyConcolic)
    );
    assert_eq!(
        canonical_capability_alias("BELOBOG"),
        Some(ToolArm::MovyConcolic)
    );
    assert_eq!(
        canonical_capability_alias("treetracer"),
        Some(ToolArm::MovyConcolic)
    );

    // Verify ToolArm and Ucb1Bandit methods delegate identically
    assert_eq!(
        ToolArm::canonical_capability_alias("belobog"),
        Some(ToolArm::MovyConcolic)
    );
    assert_eq!(
        Ucb1Bandit::canonical_capability_alias("belobog_concolic"),
        Some(ToolArm::MovyConcolic)
    );
    assert_eq!(
        Ucb1Bandit::map_cognee_arm_to_tool_arm("belobog"),
        Some(ToolArm::MovyConcolic)
    );
}

#[test]
fn test_pkg74_belobog_never_qualifies_as_e2_witness_family() {
    // 1. Evaluated tool as belobog is rejected upfront by Rule 9 (Anti-Markdown-20 / Static catalog row)
    let mut r1 = NormalizedResult::default();
    r1.evaluated_tool = "belobog".to_string();
    r1.target_module = "pool".to_string();
    r1.property_id = "reentrancy".to_string();
    r1.execution_status = ExecutionStatus::Completed;
    assert!(r1.is_markdown20_static_catalog_row());
    let err1 = r1.explain_gate_verdict(false).unwrap_err();
    assert!(err1.contains("REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG"));

    let mut r1_concolic = NormalizedResult::default();
    r1_concolic.evaluated_tool = "belobog_concolic".to_string();
    r1_concolic.target_module = "pool".to_string();
    r1_concolic.property_id = "reentrancy".to_string();
    r1_concolic.execution_status = ExecutionStatus::Completed;
    assert!(r1_concolic.is_markdown20_static_catalog_row());
    let err1_c = r1_concolic.explain_gate_verdict(false).unwrap_err();
    assert!(err1_c.contains("REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG"));

    // 2. Secondary tool as belobog is rejected by Rule 1 (Belobog cannot serve as an independent witness family)
    let mut r2 = NormalizedResult::default();
    r2.evaluated_tool = "Movy".to_string();
    r2.secondary_tool = "belobog".to_string();
    r2.target_module = "pool".to_string();
    r2.property_id = "reentrancy".to_string();
    r2.execution_status = ExecutionStatus::Completed;
    r2.dual_tool_confirmation = true;
    r2.property_status = PropertyStatus::ViolationCandidate;
    r2.reproduced_on_fork = true;
    let err2 = r2.explain_gate_verdict(false).unwrap_err();
    assert!(
        err2.contains("REJECTED_RULE1_BELOBOG_BLOCKED"),
        "Expected REJECTED_RULE1_BELOBOG_BLOCKED, got: {}",
        err2
    );

    // 3. Primary or secondary solver family containing belobog is rejected by Rule 1
    let mut r3 = NormalizedResult::default();
    r3.evaluated_tool = "Z3".to_string();
    r3.secondary_tool = "Movy".to_string();
    r3.primary_solver_family = "smt".to_string();
    r3.secondary_solver_family = "belobog".to_string();
    r3.target_module = "pool".to_string();
    r3.property_id = "reentrancy".to_string();
    r3.execution_status = ExecutionStatus::Completed;
    r3.dual_tool_confirmation = true;
    r3.property_status = PropertyStatus::ViolationCandidate;
    r3.reproduced_on_fork = true;
    let err3 = r3.explain_gate_verdict(false).unwrap_err();
    assert!(
        err3.contains("REJECTED_RULE1_BELOBOG_BLOCKED"),
        "Expected REJECTED_RULE1_BELOBOG_BLOCKED, got: {}",
        err3
    );
}

#[test]
fn test_pkg74_knowdit_alias_resolves_consistently() {
    assert_eq!(
        canonical_capability_alias("Knowdit_Semantics"),
        Some(ToolArm::Knowdit)
    );
    assert_eq!(
        canonical_capability_alias("knowdit_semantics"),
        Some(ToolArm::Knowdit)
    );
    assert_eq!(
        canonical_capability_alias("knowdit"),
        Some(ToolArm::Knowdit)
    );
    assert_eq!(
        canonical_capability_alias("Knowdit"),
        Some(ToolArm::Knowdit)
    );
    assert_eq!(
        canonical_capability_alias("Knowdit_Suffix"),
        Some(ToolArm::Knowdit)
    );
    assert_eq!(
        ToolArm::canonical_capability_alias("Knowdit_Semantics"),
        Some(ToolArm::Knowdit)
    );
    assert_eq!(
        Ucb1Bandit::map_cognee_arm_to_tool_arm("knowdit_semantics"),
        Some(ToolArm::Knowdit)
    );
    assert_eq!(ToolArm::Knowdit.name(), "Knowdit_Semantics");
}

#[test]
fn test_pkg74_ucb_zero_reward_for_all_disqualified_outcomes() {
    // 1. Timeout status or verdict
    assert_eq!(
        compute_grounded_execution_reward(
            "Timeout",
            124,
            "Timeout",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        ),
        0.0,
        "Timeout must yield 0.0 reward"
    );
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            0,
            "Timeout",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        ),
        0.0,
        "Timeout verdict must yield 0.0 reward"
    );

    // 2. Error status or verdict
    assert_eq!(
        compute_grounded_execution_reward(
            "Failed",
            1,
            "ToolError",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        ),
        0.0,
        "ToolError must yield 0.0 reward"
    );
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            0,
            "Error",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        ),
        0.0,
        "Error verdict must yield 0.0 reward"
    );

    // 3. Unavailable (ToolUnavailable, TargetUnavailable)
    assert_eq!(
        compute_grounded_execution_reward(
            "ToolUnavailable",
            127,
            "Unavailable",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        ),
        0.0,
        "ToolUnavailable status must yield 0.0 reward"
    );
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            0,
            "TargetUnavailable",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        ),
        0.0,
        "TargetUnavailable verdict must yield 0.0 reward"
    );

    // 4. NotApplicable
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            0,
            "NotApplicable",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        ),
        0.0,
        "NotApplicable verdict must yield 0.0 reward"
    );

    // 5. Mock
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            0,
            "Verified",
            "MOCK",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        ),
        0.0,
        "MOCK provenance must yield 0.0 reward"
    );
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            0,
            "Verified",
            "MOCK_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        ),
        0.0,
        "MOCK_SPEC provenance must yield 0.0 reward"
    );
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            0,
            "Mock",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        ),
        0.0,
        "Mock verdict must yield 0.0 reward"
    );

    // 6. Ungrounded
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            0,
            "Verified",
            "MODEL_TEMPLATE_UNGROUNDED",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        ),
        0.0,
        "MODEL_TEMPLATE_UNGROUNDED must yield 0.0 reward"
    );
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed",
            0,
            "Verified",
            "UNGROUNDED_MODEL",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        ),
        0.0,
        "UNGROUNDED_MODEL must yield 0.0 reward"
    );

    // 7. Filter drop: witness_present == false
    assert_eq!(
        compute_grounded_execution_reward(
            "Completed", 0, "Verified", "TARGET_BOUND_COMPANION_SPEC", false, 10000, 64.0, 1000, 60_000, 0.0,
        ),
        0.0,
        "Filter drop (witness_present=false) must yield 0.0 reward regardless of coverage or SMT bits"
    );

    // 8. Grounded valid execution with witness -> strictly positive reward
    let reward = compute_grounded_execution_reward(
        "Completed",
        0,
        "Verified",
        "TARGET_BOUND_COMPANION_SPEC",
        true,
        5000,
        32.0,
        1000,
        60_000,
        0.0,
    );
    assert!(
        reward > 0.0 && reward <= 1.0,
        "Valid grounded execution with witness must yield reward in (0.0, 1.0], got {}",
        reward
    );
}

#[test]
fn test_pkg74_record_reward_clamping_and_zero_delta() {
    let mut bandit = Ucb1Bandit::default();
    let arm = ToolArm::MovyConcolic;

    // Disqualified run with 0.0 reward
    bandit.update_reward(arm, 0.0);
    assert_eq!(bandit.arms[&arm].pulls, 1);
    assert_eq!(bandit.arms[&arm].total_reward, 0.0);
    assert_eq!(bandit.arms[&arm].empirical_mean, 0.0);

    // Negative reward is clamped to 0.0
    bandit.update_reward(arm, -1.0);
    assert_eq!(bandit.arms[&arm].pulls, 2);
    assert_eq!(bandit.arms[&arm].total_reward, 0.0);
    assert_eq!(bandit.arms[&arm].empirical_mean, 0.0);

    // Valid positive reward is accumulated normally
    bandit.update_reward(arm, 0.8);
    assert_eq!(bandit.arms[&arm].pulls, 3);
    assert!((bandit.arms[&arm].total_reward - 0.8).abs() < 1e-9);
}
