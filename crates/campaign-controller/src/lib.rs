//! Campaign Finite State Machine (S0..S8), Continuous Falsification Loop, and Markov Budget Controller.
//!
//! Exposes:
//! - State Machine (`CampaignState`, `ContinuousFalsificationStateMachine`, `StateTransitionRecord`, `CampaignBudget`)
//! - Engine (`ContinuousFalsificationEngine`, `AuditJobDefinition`, `CampaignExecutionOutcome`)
//! - Markov Chain (`AbsorbingMarkovSystem`, `MarkovChainStatistics`, `CANONICAL_TRANSITION_MATRIX_9X9`)
//! - Verified Jobs (`get_job_true_001`, `get_job_true_002`, `get_job_true_003`, `get_job_false_001_identical_solvers`, etc.)

pub mod engine;
pub mod markov;
pub mod state_machine;
pub mod verified_jobs;

pub use engine::*;
pub use markov::*;
pub use state_machine::*;
pub use verified_jobs::*;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_markov_fundamental_matrix_and_expected_steps() {
        let stats = AbsorbingMarkovSystem::compute_statistics();
        // Analytical N_{S0} from docs/10 line 292:
        // [1.0000, 1.0000, 0.6500, 0.5720, 0.1144, 0.1041, 0.0885]
        assert_eq!(stats.fundamental_row_s0[0], 1.0);
        assert_eq!(stats.fundamental_row_s0[1], 1.0);
        assert_eq!(stats.fundamental_row_s0[2], 0.65);
        assert_eq!(stats.fundamental_row_s0[3], 0.572);
        assert_eq!(stats.fundamental_row_s0[4], 0.1144);
        assert_eq!(stats.fundamental_row_s0[5], 0.1041);
        assert_eq!(stats.fundamental_row_s0[6], 0.0885);

        // Sum = 3.529 base steps, 4.12 with retries
        assert!((stats.base_expected_steps - 3.529).abs() < 0.01);
        assert!((stats.expected_steps_with_retries - 4.12).abs() < 0.01);
        assert!((stats.expected_time_minutes - 28.4).abs() < 0.01);
        assert!((stats.conditional_bounty_prob_given_defect - 0.4120).abs() < 0.01);
        assert!((stats.unconditional_bounty_prob - 0.0173).abs() < 0.01);
    }

    #[test]
    fn test_state_machine_valid_transitions_to_s8() {
        let mut fsm = ContinuousFalsificationStateMachine::new("TEST-JOB-001");
        assert_eq!(fsm.current_state, CampaignState::S0IdleMonitoring);

        assert!(fsm.transition_to(CampaignState::S1TargetIngestedCpgMapped, "Ingested", serde_json::json!({})).is_ok());
        assert!(fsm.transition_to(CampaignState::S2TripletSelectedPropertySynthesized, "Synthesized", serde_json::json!({})).is_ok());
        assert!(fsm.transition_to(CampaignState::S3MultiToolExecution, "MultiTool", serde_json::json!({})).is_ok());
        assert!(fsm.transition_to(CampaignState::S4CandidateAnomalyFlagged, "Flagged", serde_json::json!({})).is_ok());
        assert!(fsm.transition_to(CampaignState::S5ForkSimulationTraceMinimization, "ForkSim", serde_json::json!({})).is_ok());
        assert!(fsm.transition_to(CampaignState::S6IndependentCheckScopeGate, "ScopeGate", serde_json::json!({})).is_ok());
        assert!(fsm.transition_to(CampaignState::S8AcceptedBountyPayout, "Payout", serde_json::json!({})).is_ok());

        assert!(fsm.is_absorbing());
        assert_eq!(fsm.current_state, CampaignState::S8AcceptedBountyPayout);
        assert_eq!(fsm.history.len(), 7);
    }

    #[test]
    fn test_state_machine_invalid_transition_rejected() {
        let mut fsm = ContinuousFalsificationStateMachine::new("TEST-INVALID");
        // Cannot jump directly from S0 to S8!
        let res = fsm.transition_to(CampaignState::S8AcceptedBountyPayout, "Invalid jump", serde_json::json!({}));
        assert!(res.is_err());
        assert_eq!(fsm.current_state, CampaignState::S0IdleMonitoring);
    }

    #[test]
    fn test_continuous_falsification_engine_job_true_001() {
        let job = get_job_true_001();
        let outcome = ContinuousFalsificationEngine::process_audit_job(&job, None);

        assert!(outcome.is_accepted_bounty);
        assert_eq!(outcome.final_state, CampaignState::S8AcceptedBountyPayout);
        assert!(outcome.total_bounty_score >= 0.85);
        assert!(outcome.synthesized_artifacts.is_some());
        assert!(outcome.cascade_result.is_some());
        assert!(outcome.gate_report.is_some());
    }

    #[test]
    fn test_continuous_falsification_engine_job_true_002() {
        let job = get_job_true_002();
        let outcome = ContinuousFalsificationEngine::process_audit_job(&job, None);

        assert!(outcome.is_accepted_bounty);
        assert_eq!(outcome.final_state, CampaignState::S8AcceptedBountyPayout);
        assert!(outcome.total_bounty_score >= 0.85);
    }

    #[test]
    fn test_continuous_falsification_engine_job_true_003() {
        let job = get_job_true_003();
        let outcome = ContinuousFalsificationEngine::process_audit_job(&job, None);

        assert!(outcome.is_accepted_bounty);
        assert_eq!(outcome.final_state, CampaignState::S8AcceptedBountyPayout);
        assert!(outcome.total_bounty_score >= 0.85);
    }

    #[test]
    fn test_continuous_falsification_engine_false_positive_absorbed_into_s7() {
        // Job with identical solver family (Z3+Z3) must be rejected into S7
        let job = get_job_false_001_identical_solvers();
        let outcome = ContinuousFalsificationEngine::process_audit_job(&job, None);

        assert!(!outcome.is_accepted_bounty);
        assert_eq!(outcome.final_state, CampaignState::S7StateCleanedNegativeCache);

        // Job with vacuous requires must be rejected into S7
        let job_vac = get_job_false_002_vacuous_requires();
        let outcome_vac = ContinuousFalsificationEngine::process_audit_job(&job_vac, None);

        assert!(!outcome_vac.is_accepted_bounty);
        assert_eq!(outcome_vac.final_state, CampaignState::S7StateCleanedNegativeCache);

        // Job with zero/negative profit must be rejected into S7
        let job_zero = get_job_false_003_zero_profit();
        let outcome_zero = ContinuousFalsificationEngine::process_audit_job(&job_zero, None);

        assert!(!outcome_zero.is_accepted_bounty);
        assert_eq!(outcome_zero.final_state, CampaignState::S7StateCleanedNegativeCache);
    }
}
