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

    fn assert_property_spec_blocked(outcome: CampaignExecutionOutcome) {
        assert_eq!(outcome.final_state, CampaignState::S0IdleMonitoring);
        assert_eq!(outcome.transitions_count, 0);
        assert!(!outcome.is_accepted_bounty);
        assert!(outcome.cascade_result.is_none());
        assert!(outcome.gate_report.is_none());
        assert_eq!(
            outcome.synthesized_artifacts.unwrap().overall_status,
            shadow_property_model::CompilerStatus::Unexpressible
        );
        assert!(outcome.execution_summary.contains("no framework execution or verification occurred"));
    }

    #[test]
    fn test_continuous_falsification_engine_blocks_fixture_001() {
        assert_property_spec_blocked(ContinuousFalsificationEngine::process_audit_job(
            &get_job_true_001(),
            None,
        ));
    }

    #[test]
    fn test_continuous_falsification_engine_blocks_fixture_002() {
        assert_property_spec_blocked(ContinuousFalsificationEngine::process_audit_job(
            &get_job_true_002(),
            None,
        ));
    }

    #[test]
    fn test_continuous_falsification_engine_blocks_fixture_003() {
        assert_property_spec_blocked(ContinuousFalsificationEngine::process_audit_job(
            &get_job_true_003(),
            None,
        ));
    }

    #[test]
    fn test_continuous_falsification_engine_blocks_before_classifying_fixtures() {
        for job in [
            get_job_false_001_identical_solvers(),
            get_job_false_002_vacuous_requires(),
            get_job_false_003_zero_profit(),
        ] {
            assert_property_spec_blocked(ContinuousFalsificationEngine::process_audit_job(
                &job, None,
            ));
        }
    }
}
