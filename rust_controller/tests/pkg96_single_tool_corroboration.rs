// A missing independent witness cannot be turned into a false-positive blacklist.
#[path = "../src/main.rs"]
mod main_under_test;

#[test]
fn missing_second_witness_remains_pending_not_falsified() {
    use main_under_test::is_corroboration_pending_reason;
    for reason in [
        "REJECTED_RULE1_SINGLE_TOOL_UNCONFIRMED",
        "REJECTED_RULE1_SAME_SOLVER_FAMILY",
        "REJECTED_RULE1_Z3_SOLVER_ECHO",
        "REJECTED_RULE1_STATIC_ONLY",
    ] {
        assert!(is_corroboration_pending_reason(reason), "{reason}");
    }
    for reason in [
        "REJECTED_GATE_A_UNVERIFIED_TARGET",
        "FALSIFIED_REPRODUCED_FP",
        "REJECTED_LINT_FP:Rule8",
    ] {
        assert!(!is_corroboration_pending_reason(reason), "{reason}");
    }
}
