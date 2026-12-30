//! PKG-156 controller activation after a real sui-prover installation.
//!
//! These tests use only temporary synthetic executables and output fixtures.
//! A successful --version probe restores scheduler eligibility; it is never
//! treated as a proof, a verified target, or E2/E3 evidence.

#[path = "../src/main.rs"]
mod controller;

use controller::{
    apply_sui_prover_probe_recovery, classify_sui_prover_execution,
    execution_event_verified_targets, extract_measured_execution_metrics,
    has_vacuous_requires_for_execution, is_non_vacuous_verified_execution,
    select_arm_with_catalog_prior, ExecutionEvent, FormalVerdict,
};
use shadow_adapter_sui_prover::{AdapterExecutionStatus, SuiProverAdapter};
use shadow_rust_controller::bandit_policy::{
    build_arm_eligibility_mask, evaluate_bandit_outcome, AdapterHealthRegistry, BanditOutcomeClass,
    BanditOutcomeInput,
};
use shadow_rust_controller::framework_adapters::UnifiedFrameworkController;
use shadow_rust_controller::scheduler::{ToolArm, Ucb1Bandit};
use shadow_rust_controller::vm_execution_bridge::ResolvedTargetContext;
use std::collections::{HashMap, HashSet};
use std::path::{Path, PathBuf};

fn temp_dir(tag: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!(
        "pkg156_prover_{}_{}_{}",
        tag,
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .expect("clock after epoch")
            .as_nanos()
    ));
    std::fs::create_dir_all(&dir).expect("create temporary prover fixture");
    dir
}

fn fake_prover(dir: &Path, succeed: bool) -> PathBuf {
    #[cfg(windows)]
    {
        let path = dir.join("sui-prover.cmd");
        let body = if succeed {
            "@echo off\r\necho sui-prover 1.5.3\r\nexit /b 0\r\n"
        } else {
            "@echo off\r\necho synthetic prover failure 1>&2\r\nexit /b 1\r\n"
        };
        std::fs::write(&path, body).expect("write fake Windows prover");
        path
    }
    #[cfg(not(windows))]
    {
        use std::os::unix::fs::PermissionsExt;
        let path = dir.join("sui-prover");
        let body = if succeed {
            "#!/bin/sh\necho 'sui-prover 1.5.3'\nexit 0\n"
        } else {
            "#!/bin/sh\necho 'synthetic prover failure' >&2\nexit 1\n"
        };
        std::fs::write(&path, body).expect("write fake Unix prover");
        let mut permissions = std::fs::metadata(&path)
            .expect("fake prover metadata")
            .permissions();
        permissions.set_mode(0o755);
        std::fs::set_permissions(&path, permissions).expect("make fake prover executable");
        path
    }
}

fn locked_bandit() -> Ucb1Bandit {
    let mut bandit = Ucb1Bandit::default();
    bandit.adapter_health.record_failure(
        ToolArm::SuiMoveProver,
        7,
        127,
        "synthetic pre-install ToolUnavailable",
    );
    bandit.mark_arm_unavailable(ToolArm::SuiMoveProver);
    bandit
}

fn target_context() -> ResolvedTargetContext {
    ResolvedTargetContext {
        target_name: "pkg156_synthetic".to_string(),
        package_path: PathBuf::from("/pkg156/synthetic"),
        snapshot_dir: None,
        env_bin_path: None,
        fuzz_meta_path: None,
        seed_path: None,
        parallax_rpc: "http://127.0.0.1:9002".to_string(),
        checkpoint: 341905794,
    }
}

fn event_for(arm: ToolArm, verified_targets: u32) -> ExecutionEvent {
    ExecutionEvent {
        job_id: "PKG156-JOB".to_string(),
        mission_id: "PKG156-MISSION".to_string(),
        arm: arm.name().to_string(),
        package_path: "/pkg156/synthetic".to_string(),
        module_id: "synthetic::address_spec::length_spec".to_string(),
        execution_status: "Completed".to_string(),
        exit_code: 0,
        process_exit_code: 0,
        formal_verdict: "Verified".to_string(),
        spec_provenance: "TARGET_BOUND_COMPANION_SPEC".to_string(),
        instructions_executed: 0,
        verified_targets,
        duration_ms: 1,
        witness_present: false,
        counterexample: None,
        coverage_estimate: 0.0,
        reward: 0.0,
        is_exploration: false,
        timestamp: "2026-12-26T00:00:00Z".to_string(),
        raw_output_sha256: "00".to_string(),
    }
}

#[tokio::test]
async fn successful_installed_probe_reopens_actual_prover_selection() {
    let dir = temp_dir("recovery_ok");
    let binary = fake_prover(&dir, true);
    let mut bandit = locked_bandit();
    let before = build_arm_eligibility_mask(
        false,
        true,
        true,
        false,
        &bandit.adapter_health,
        bandit.total_steps,
    );
    assert!(!before.contains(&ToolArm::SuiMoveProver));

    let probe = UnifiedFrameworkController::probe_sui_prover_version(&binary).await;
    assert!(probe
        .as_ref()
        .is_ok_and(|ready| ready.version.contains("1.5.3")));
    assert!(apply_sui_prover_probe_recovery(&mut bandit, &probe));
    assert!(!bandit.is_arm_unavailable(ToolArm::SuiMoveProver));
    assert!(bandit
        .adapter_health
        .is_eligible(ToolArm::SuiMoveProver, bandit.total_steps));

    let eligible = build_arm_eligibility_mask(
        false,
        true,
        true,
        false,
        &bandit.adapter_health,
        bandit.total_steps,
    );
    assert!(eligible.contains(&ToolArm::SuiMoveProver));
    let prover_only: HashSet<_> = [ToolArm::SuiMoveProver].into_iter().collect();
    let (selected, _, score) = select_arm_with_catalog_prior(
        &mut bandit,
        "PKG156",
        false,
        false,
        false,
        &prover_only,
        None,
    );
    assert_eq!(selected, ToolArm::SuiMoveProver);
    assert!(score.is_finite());
    assert_eq!(execution_event_verified_targets(selected, None), 0);

    let _ = std::fs::remove_dir_all(dir);
}

#[tokio::test]
async fn failed_probe_preserves_lockout_and_cannot_emit_targets() {
    let dir = temp_dir("recovery_failed");
    let binary = fake_prover(&dir, false);
    let mut bandit = locked_bandit();
    let probe = UnifiedFrameworkController::probe_sui_prover_version(&binary).await;
    assert!(matches!(
        &probe,
        Err(AdapterExecutionStatus::CompilationFailed(_))
    ));
    assert!(!apply_sui_prover_probe_recovery(&mut bandit, &probe));
    assert!(bandit.is_arm_unavailable(ToolArm::SuiMoveProver));
    assert!(bandit
        .adapter_health
        .entry(ToolArm::SuiMoveProver)
        .is_some_and(|entry| entry.permanently_unavailable));
    assert_eq!(
        execution_event_verified_targets(ToolArm::SuiMoveProver, None),
        0
    );

    let _ = std::fs::remove_dir_all(dir);
}

#[test]
fn three_real_pass_markers_flow_into_event_metrics_and_proof_reward() {
    let stdout = concat!(
        "[SPEC_PROVENANCE=TARGET_BOUND_COMPANION_SPEC]\n",
        "✅ address_spec::length_spec\n",
        "✅ address_spec::prefix_spec\n",
        "✅ address_spec::suffix_spec\n",
        "Verification successful\n",
        "non-vacuous\n"
    );
    let (_, verdict, witness, _, provenance) = classify_sui_prover_execution(0, stdout, "");
    assert_eq!(verdict, FormalVerdict::Verified);
    assert!(!witness);
    assert_eq!(provenance, "TARGET_BOUND_COMPANION_SPEC");

    let (telemetry, passed, counterexample, compilation_failed) =
        SuiProverAdapter::parse_prover_output(0, stdout, "");
    assert!(passed);
    assert!(!counterexample);
    assert!(!compilation_failed);
    assert_eq!(telemetry.verified_targets, 3);
    assert_eq!(telemetry.annotated_specs_count, 3);
    assert_eq!(telemetry.boogie_vc_count, 3);
    assert!(telemetry.is_non_vacuous_proof());
    assert_eq!(
        execution_event_verified_targets(ToolArm::SuiMoveProver, Some(&telemetry)),
        3
    );
    assert_eq!(
        execution_event_verified_targets(ToolArm::MovyFuzzer, Some(&telemetry)),
        0
    );

    let event = event_for(
        ToolArm::SuiMoveProver,
        execution_event_verified_targets(ToolArm::SuiMoveProver, Some(&telemetry)),
    );
    let wire = serde_json::to_value(event).expect("serialize execution event");
    assert_eq!(wire["verified_targets"], 3);

    let metrics =
        extract_measured_execution_metrics(ToolArm::SuiMoveProver, &target_context(), stdout);
    assert_eq!(metrics.paths_explored, 3);
    let non_vacuous = is_non_vacuous_verified_execution(
        ToolArm::SuiMoveProver,
        verdict,
        &provenance,
        stdout,
        Some(&telemetry),
    );
    assert!(
        non_vacuous,
        "'non-vacuous' must not match the old vacuous substring guard"
    );
    assert!(!has_vacuous_requires_for_execution(
        ToolArm::SuiMoveProver,
        stdout,
        Some(&telemetry),
    ));
    assert!(has_vacuous_requires_for_execution(
        ToolArm::SuiMoveProver,
        stdout,
        None,
    ));

    let mut high_water = HashMap::new();
    let mut health = AdapterHealthRegistry::new();
    let decision = evaluate_bandit_outcome(
        &BanditOutcomeInput {
            arm: ToolArm::SuiMoveProver,
            execution_status: "Completed",
            exit_code: 0,
            formal_verdict: verdict.as_str(),
            spec_provenance: &provenance,
            witness_present: false,
            is_e3_bounty: false,
            is_e2_technical_witness: false,
            non_vacuous_proof_verified: non_vacuous,
            is_first_refutation_for_mission_key: true,
            current_unique_edges: 0,
            target_key: "pkg156::address_spec::length_spec",
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 0,
            error_reason: "",
        },
        &mut high_water,
        &mut health,
    );
    assert_eq!(
        decision.outcome_class,
        BanditOutcomeClass::RefutedByProofOrTrace
    );
    assert_eq!(decision.reward, 0.30);
    assert!(!decision.counts_as_witness);
}

#[test]
fn vacuous_and_zero_target_outputs_remain_fail_closed() {
    let vacuous =
        "✅ address_spec::length_spec\nVerification successful\nWarning: vacuous requires detected";
    let (vac_telemetry, _, _, _) = SuiProverAdapter::parse_prover_output(0, vacuous, "");
    assert_eq!(vac_telemetry.verified_targets, 1);
    assert!(!vac_telemetry.is_non_vacuous_proof());
    assert!(has_vacuous_requires_for_execution(
        ToolArm::SuiMoveProver,
        vacuous,
        Some(&vac_telemetry),
    ));
    let (_, vac_verdict, _, _, vac_provenance) = classify_sui_prover_execution(0, vacuous, "");
    assert_eq!(vac_verdict, FormalVerdict::ToolError);
    assert!(!is_non_vacuous_verified_execution(
        ToolArm::SuiMoveProver,
        FormalVerdict::Verified,
        &vac_provenance,
        vacuous,
        Some(&vac_telemetry),
    ));

    let empty = "Verification successful\nNo specifications found";
    let (empty_telemetry, _, _, _) = SuiProverAdapter::parse_prover_output(0, empty, "");
    assert_eq!(empty_telemetry.verified_targets, 0);
    assert_eq!(
        execution_event_verified_targets(ToolArm::SuiMoveProver, Some(&empty_telemetry)),
        0
    );
    assert_eq!(
        extract_measured_execution_metrics(ToolArm::SuiMoveProver, &target_context(), empty,)
            .paths_explored,
        0
    );
}

#[test]
fn activation_preserves_the_28_crate_guard() {
    assert_eq!(shadow_rust_controller::bound_local_crates_count(), 28);
}
