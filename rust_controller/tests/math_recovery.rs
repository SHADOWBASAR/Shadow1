use shadow_rust_controller::scheduler::{AntiLoopCircuitBreaker, CircuitBreakerStatus, ToolArm, Ucb1Bandit};
use shadow_rust_controller::scheduler_mmode::{CampaignState, MarkovCampaignMachine};
use shadow_rust_controller::accumulation_engine::{AccumulationTracker, TemporalZoomLevel};

#[test]
fn feedback_never_manufactures_executions_and_resets_per_target() {
    let mut bandit = Ucb1Bandit::default();
    bandit.update_reward(ToolArm::MovyFuzzer, 1.0);
    let reserve = bandit.reserve_pulls;
    bandit.apply_cognee_fp_penalty(ToolArm::MovyFuzzer, 3);
    assert_eq!(bandit.total_steps, 1);
    assert_eq!(bandit.reserve_pulls, reserve);
    assert_eq!(bandit.arms[&ToolArm::MovyFuzzer].pulls, 1);
    assert_eq!(bandit.cognee_penalty_offset[&ToolArm::MovyFuzzer], -0.4);
    bandit.reset_feedback_for_new_target();
    assert!(bandit.cognee_penalty_offset.is_empty());
}

#[test]
fn discounted_statistics_decay_on_real_observations_only() {
    let mut bandit = Ucb1Bandit::default();
    bandit.update_reward(ToolArm::MovyFuzzer, 1.0);
    bandit.update_reward(ToolArm::Z3Cvc5Smt, 0.0);
    assert!((bandit.arms[&ToolArm::MovyFuzzer].discounted_pulls - 0.98).abs() < 1e-10);
    assert_eq!(bandit.arms[&ToolArm::MovyFuzzer].pulls, 1);
}

#[test]
fn breaker_requires_prior_comparable_observation_and_resets() {
    let mut breaker = AntiLoopCircuitBreaker::default();
    assert_eq!(breaker.record_step(ToolArm::MovyFuzzer, 0.0, Some("error".into())), CircuitBreakerStatus::Normal);
    assert_eq!(breaker.record_step(ToolArm::MovyFuzzer, 0.0, Some("error".into())), CircuitBreakerStatus::Warning);
    assert_eq!(breaker.record_step(ToolArm::MovyFuzzer, 0.0, Some("error".into())), CircuitBreakerStatus::Tripped);
    breaker.reset_for_new_target();
    assert_eq!(breaker.record_step(ToolArm::MovyFuzzer, 0.0, None), CircuitBreakerStatus::Normal);
}

#[test]
fn campaign_cannot_jump_to_success_or_mutate_on_rejected_transition() {
    let mut machine = MarkovCampaignMachine::new("fixture");
    assert!(machine.transition(CampaignState::S8AcceptedBounty).is_err());
    assert_eq!(machine.step_count, 0);
    assert_eq!(machine.current_state, CampaignState::S0Idle);
    for state in [CampaignState::S1Mapped, CampaignState::S2PropertySynthesized, CampaignState::S3MultiToolRunning, CampaignState::S4AnomalyFlagged, CampaignState::S5ForkSimulation, CampaignState::S6IndependentCheck, CampaignState::S8AcceptedBounty] { machine.transition(state).unwrap(); }
    assert!(machine.transition(CampaignState::S7NegativeCache).is_err());
}

#[test]
fn accumulation_overflow_is_atomic_and_net_uses_wider_intermediate() {
    let mut tracker = AccumulationTracker::new(TemporalZoomLevel::IntraPtb, "fixture");
    tracker.try_record_step(i64::MAX, i64::MIN, i64::MIN, 0).unwrap();
    assert_eq!(tracker.net_accumulated_extraction_exact_mist(), i64::MAX as i128 - 2 * i64::MIN as i128);
    assert!(tracker.try_record_step(1, 0, 0, 1).is_err());
    assert_eq!(tracker.delta_value_mist, i64::MAX);
    assert_eq!(tracker.rounding_remainder_sum, 0);
}
