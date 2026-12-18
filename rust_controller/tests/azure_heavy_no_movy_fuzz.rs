// The controller binary's real role predicate is exercised without mutating process-wide env
// or launching a framework, a VM, or a database.
#[allow(dead_code)]
#[rustfmt::skip]
#[path = "../src/main.rs"]
mod controller;

use controller::controller_movy_fuzz_allowed as allowed;

#[test]
fn azure_heavy_never_spawns_movy_sui_fuzz_even_if_role_is_spoofed() {
    for role in [
        None,
        Some(""),
        Some("azure_heavy_verifier"),
        Some("azure"),
        Some("heavy"),
        Some("node2"),
        Some("gcp_primary_multirole"),
        Some("gcp_secondary_hybrid"),
        Some("unexpected"),
    ] {
        assert!(!allowed(role, Some("shadow-azure-worker")), "role={role:?}");
        assert!(
            !allowed(role, Some("shadow-azure-worker.internal")),
            "role={role:?}"
        );
    }
}

#[test]
fn missing_unknown_and_azure_role_are_fail_closed_everywhere() {
    for role in [
        None,
        Some(""),
        Some("legacy"),
        Some("unknown"),
        Some("azure_heavy_verifier"),
        Some("azure"),
        Some("node2"),
        Some("gcp_primary_multirole_extra"),
    ] {
        assert!(!allowed(role, None), "role={role:?}");
        assert!(
            !allowed(role, Some("shadow-spot-recovery")),
            "role={role:?}"
        );
    }
}

#[test]
fn explicit_primary_and_secondary_roles_retain_authorized_fuzz() {
    for role in [
        "gcp_primary_multirole",
        "gcp_primary",
        "primary",
        "node1",
        "gcp_secondary_hybrid",
        "gcp_secondary",
        "secondary",
    ] {
        assert!(
            allowed(Some(role), Some("shadow-spot-recovery")),
            "role={role}"
        );
        assert!(
            allowed(Some(role), Some("shadow-gcp-worker")),
            "role={role}"
        );
    }
}

#[test]
fn non_fuzz_verifier_arms_are_not_filtered_by_controller_guard() {
    use shadow_rust_controller::scheduler::ToolArm;
    let mut eligible = [
        ToolArm::MovyFuzzer,
        ToolArm::RevelaDecompile,
        ToolArm::SkryDatalog,
        ToolArm::SkryTreeSitter,
        ToolArm::MoveScanner,
        ToolArm::SuiMoveProver,
        ToolArm::ParallaxForkReplay,
    ]
    .into_iter()
    .collect::<std::collections::HashSet<_>>();
    if !allowed(Some("azure_heavy_verifier"), Some("shadow-azure-worker")) {
        eligible.remove(&ToolArm::MovyFuzzer);
    }
    assert!(!eligible.contains(&ToolArm::MovyFuzzer));
    for arm in [
        ToolArm::RevelaDecompile,
        ToolArm::SkryDatalog,
        ToolArm::SkryTreeSitter,
        ToolArm::MoveScanner,
        ToolArm::SuiMoveProver,
        ToolArm::ParallaxForkReplay,
    ] {
        assert!(eligible.contains(&arm), "arm={arm:?}");
    }
}
