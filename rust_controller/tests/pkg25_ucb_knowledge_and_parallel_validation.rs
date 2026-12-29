//! Offline PKG-25A evidence and read-only catalog preference regressions.
#[path = "../src/main.rs"]
mod controller;

use controller::{
    aggregate_framework_validation, select_arm_with_catalog_prior, FrameworkValidationEvidence,
};
use shadow_rust_controller::bandit_policy::{catalog_arm_prior, decayed_catalog_prior};
use shadow_rust_controller::scheduler::{ToolArm, Ucb1Bandit};
use std::collections::HashSet;

fn evidence() -> FrameworkValidationEvidence {
    FrameworkValidationEvidence {
        target_digest: "0x1234".into(),
        provenance: "TARGET_BOUND_COMPANION_SPEC".into(),
        ..Default::default()
    }
}

#[test]
fn catalog_preference_changes_near_tie_without_fake_pulls_or_rewards() {
    let mut b = Ucb1Bandit::default();
    let mask: HashSet<_> = [ToolArm::Z3Cvc5Smt, ToolArm::SuiMoveProver]
        .into_iter()
        .collect();
    // Real completed observations only; do not write stats for catalog evidence.
    b.update_reward(ToolArm::Z3Cvc5Smt, 0.50);
    b.update_reward(ToolArm::SuiMoveProver, 0.50);
    let ids = vec!["DOM-INV-01".to_string()];
    let hint = catalog_arm_prior(Some("Sui_Move_Prover"), 0.8, &ids).unwrap();
    assert_eq!(hint, (ToolArm::SuiMoveProver, 0.15));
    let before = (
        b.total_steps,
        b.arms[&hint.0].pulls,
        b.arms[&hint.0].total_reward,
    );
    let (arm, _, score) =
        select_arm_with_catalog_prior(&mut b, "MATH", false, false, false, &mask, Some(hint));
    assert_eq!(arm, hint.0);
    assert!(score.is_finite());
    assert_eq!(
        before,
        (
            b.total_steps,
            b.arms[&hint.0].pulls,
            b.arms[&hint.0].total_reward
        )
    );
    let pull = b.arms[&hint.0].pulls as f64;
    assert!(
        (decayed_catalog_prior(&b, hint.0, hint.1) - 0.15 / (1.0 + pull)).abs() < 1e-9,
        "catalog preference must decay 1/(1+pulls) over real pulls (pulls={})",
        pull
    );
}

#[test]
fn catalog_prior_decays_in_actual_selection_after_completed_pulls() {
    let mut bandit = Ucb1Bandit::default();
    let arm = ToolArm::SuiMoveProver;
    let mask: HashSet<_> = [arm].into_iter().collect();
    for pulls in 0..=4 {
        let before = (
            bandit.total_steps,
            bandit.arms[&arm].pulls,
            bandit.arms[&arm].total_reward,
        );
        let baseline =
            select_arm_with_catalog_prior(&mut bandit, "MATH", false, false, false, &mask, None);
        bandit.cancel_pending_selections(baseline.0);
        let preferred = select_arm_with_catalog_prior(
            &mut bandit,
            "MATH",
            false,
            false,
            false,
            &mask,
            Some((arm, 0.15)),
        );
        bandit.cancel_pending_selections(preferred.0);
        assert!(
            ((preferred.2 - baseline.2) - 0.15 / (1.0 + pulls as f64)).abs() < 1e-9,
            "actual selection must attenuate the prior using completed pulls"
        );
        assert_eq!(
            before,
            (
                bandit.total_steps,
                bandit.arms[&arm].pulls,
                bandit.arms[&arm].total_reward,
            )
        );
        bandit.update_reward(arm, 0.0);
    }
}

#[test]
fn unknown_empty_placeholder_and_ineligible_arms_fail_closed() {
    let ids = vec!["DOM-INV-01".to_string()];
    assert!(catalog_arm_prior(Some("unknown"), 1.0, &ids).is_none());
    assert!(catalog_arm_prior(Some(""), 1.0, &ids).is_none());
    assert!(catalog_arm_prior(Some("Sui_Move_Prover"), f64::NAN, &ids).is_none());
    for n in 83..=94 {
        assert!(catalog_arm_prior(
            Some("Sui_Move_Prover"),
            1.0,
            &[format!("DOM-INV-DOMAIN-{n}")]
        )
        .is_none());
    }
    let mut b = Ucb1Bandit::default();
    let mask: HashSet<_> = [ToolArm::Z3Cvc5Smt].into_iter().collect();
    let baseline = select_arm_with_catalog_prior(&mut b, "MATH", false, false, false, &mask, None);
    b.cancel_pending_selections(baseline.0);
    let guarded = select_arm_with_catalog_prior(
        &mut b,
        "MATH",
        false,
        false,
        false,
        &mask,
        catalog_arm_prior(Some("Sui_Move_Prover"), 0.8, &ids),
    );
    assert_eq!(guarded, baseline);
    b.cancel_pending_selections(guarded.0);
}

#[test]
fn single_crash_dispatches_orthogonal_checks_but_remains_e1() {
    let mut e = evidence();
    e.witness_digests
        .push(("Movy".into(), e.target_digest.clone()));
    let r = aggregate_framework_validation(true, &e);
    assert_eq!(r.tier, "E1");
    assert!(r.real_validation_score <= 0.35);
    assert_eq!(r.reward, 0.0);
    assert_eq!(r.parallel_verifier_dispatch.len(), 8);
    assert!(r.parallel_verifier_dispatch.contains(&"PARALLAX-Replay"));
}

#[test]
fn e2_requires_distinct_families_digest_and_measured_patched_control() {
    let mut e = evidence();
    e.witness_digests = vec![
        ("Z3".into(), e.target_digest.clone()),
        ("CVC5".into(), e.target_digest.clone()),
    ];
    e.patched_profit_usd = Some(0.0);
    assert_eq!(aggregate_framework_validation(true, &e).tier, "E1");
    e.witness_digests
        .push(("Sui-Prover".into(), "other-digest".into()));
    assert_eq!(aggregate_framework_validation(true, &e).tier, "E1");
    e.witness_digests[2].1 = e.target_digest.clone();
    e.patched_profit_usd = Some(0.01);
    assert_eq!(aggregate_framework_validation(true, &e).tier, "E1");
    e.patched_profit_usd = Some(-0.1);
    let r = aggregate_framework_validation(true, &e);
    assert_eq!(r.tier, "E2");
    assert!(r.real_validation_score >= 0.70);
    assert_eq!(r.reward, 0.75);
}

#[test]
fn e3_requires_real_fork_profit_checkpoint_and_verifier_signoff() {
    let mut e = evidence();
    e.witness_digests = vec![
        ("Movy".into(), e.target_digest.clone()),
        ("Sui-Prover".into(), e.target_digest.clone()),
    ];
    e.patched_profit_usd = Some(0.0);
    e.unpatched_profit_usd = Some(100.0);
    e.parallax_mainnet_fork_reproduced = true;
    e.verifier_signed_off = true;
    e.checkpoint = Some(123);
    assert_eq!(aggregate_framework_validation(true, &e).tier, "E2");
    e.unpatched_profit_usd = Some(101.0);
    e.verifier_signed_off = false;
    assert_eq!(aggregate_framework_validation(true, &e).tier, "E2");
    e.verifier_signed_off = true;
    e.checkpoint = None;
    assert_eq!(aggregate_framework_validation(true, &e).tier, "E2");
    e.checkpoint = Some(123);
    let r = aggregate_framework_validation(true, &e);
    assert_eq!(r.tier, "E3");
    assert!(r.real_validation_score >= 0.90);
    assert_eq!(r.reward, 1.0);
    e.patched_profit_usd = None;
    assert_eq!(aggregate_framework_validation(true, &e).tier, "E1");
}

#[test]
fn synthetic_and_mock_are_never_rewarded_or_dispatched() {
    for prov in ["SYNTHETIC", "CALIBRATION_HARNESS", "MOCK"] {
        let mut e = evidence();
        e.provenance = prov.into();
        e.witness_digests = vec![
            ("Movy".into(), e.target_digest.clone()),
            ("Skry".into(), e.target_digest.clone()),
        ];
        e.patched_profit_usd = Some(-1.0);
        e.unpatched_profit_usd = Some(1000.0);
        e.parallax_mainnet_fork_reproduced = true;
        e.verifier_signed_off = true;
        e.checkpoint = Some(42);
        let r = aggregate_framework_validation(true, &e);
        assert_eq!(r.tier, "E1");
        assert_eq!(r.reward, 0.0);
        assert_eq!(r.real_validation_score, 0.0);
        assert!(r.parallel_verifier_dispatch.is_empty());
    }
}
