//! Continuous Falsification Loop Finite State Machine (S0..S8).
//!
//! Enforces:
//! - Strict transition semantics across the 9 states.
//! - Absorption invariants: S7 (Cleaned / Negative Cache) and S8 (Accepted Bounty Payout).
//! - Transition audit trail for complete traceability.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum CampaignState {
    /// S0: Idle / Monitoring (Target detection & job initialization)
    S0IdleMonitoring,
    /// S1: Target Ingested & CPG Mapped (Dual-Graph node and edge representation)
    S1TargetIngestedCpgMapped,
    /// S2: Triplet Selected & Property Synthesized (Mission triplet & 4-artifact spec generation)
    S2TripletSelectedPropertySynthesized,
    /// S3: Multi-Tool Execution (Concolic Fuzzing & Formal SMT Verification cascade)
    S3MultiToolExecution,
    /// S4: Candidate Anomaly Flagged (Violation witness & branch condition inverted)
    S4CandidateAnomalyFlagged,
    /// S5: Fork Simulation & Trace Minimization (PARALLAX state-fork snapshot replay)
    S5ForkSimulationTraceMinimization,
    /// S6: Independent Check & Scope Gate (Anti-FP 7-Rule Gate verification)
    S6IndependentCheckScopeGate,
    /// S7: State Cleaned / Negative Cache Recorded (Falsified/Rejected - Absorbing terminal state)
    S7StateCleanedNegativeCache,
    /// S8: Accepted Bounty Payout (Verified Ground-Truth - Absorbing terminal state)
    S8AcceptedBountyPayout,
}

impl CampaignState {
    pub fn is_absorbing(&self) -> bool {
        matches!(
            self,
            CampaignState::S7StateCleanedNegativeCache | CampaignState::S8AcceptedBountyPayout
        )
    }

    pub fn state_name(&self) -> &'static str {
        match self {
            CampaignState::S0IdleMonitoring => "S0_Idle_Monitoring",
            CampaignState::S1TargetIngestedCpgMapped => "S1_Target_Ingested_CPG_Mapped",
            CampaignState::S2TripletSelectedPropertySynthesized => "S2_Triplet_Selected_Property_Synthesized",
            CampaignState::S3MultiToolExecution => "S3_Multi_Tool_Execution",
            CampaignState::S4CandidateAnomalyFlagged => "S4_Candidate_Anomaly_Flagged",
            CampaignState::S5ForkSimulationTraceMinimization => "S5_Fork_Simulation_Trace_Minimization",
            CampaignState::S6IndependentCheckScopeGate => "S6_Independent_Check_Scope_Gate",
            CampaignState::S7StateCleanedNegativeCache => "S7_State_Cleaned_Negative_Cache",
            CampaignState::S8AcceptedBountyPayout => "S8_Accepted_Bounty_Payout",
        }
    }
}

/// A recorded state transition event in the campaign lifecycle.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StateTransitionRecord {
    pub from_state: CampaignState,
    pub to_state: CampaignState,
    pub timestamp_ms: u64,
    pub reason: String,
    pub metadata: serde_json::Value,
}

/// Token & compute budget accounting per audit mission.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CampaignBudget {
    pub max_argon_calls: u32,
    pub max_flash_calls: u32,
    pub max_fuzz_seconds: u64,
    pub exploration_reserve_ratio: f64,
    pub consumed_argon_calls: u32,
    pub consumed_flash_calls: u32,
    pub consumed_fuzz_seconds: u64,
}

impl Default for CampaignBudget {
    fn default() -> Self {
        Self {
            max_argon_calls: 5,
            max_flash_calls: 50,
            max_fuzz_seconds: 1200,
            exploration_reserve_ratio: 0.15,
            consumed_argon_calls: 0,
            consumed_flash_calls: 0,
            consumed_fuzz_seconds: 0,
        }
    }
}

/// The Continuous Falsification Loop State Machine.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ContinuousFalsificationStateMachine {
    pub job_id: String,
    pub current_state: CampaignState,
    pub history: Vec<StateTransitionRecord>,
    pub budget: CampaignBudget,
}

impl ContinuousFalsificationStateMachine {
    pub fn new(job_id: impl Into<String>) -> Self {
        Self {
            job_id: job_id.into(),
            current_state: CampaignState::S0IdleMonitoring,
            history: Vec::new(),
            budget: CampaignBudget::default(),
        }
    }

    /// Transitions to the next state, validating allowed Markov chain paths.
    pub fn transition_to(
        &mut self,
        next_state: CampaignState,
        reason: &str,
        metadata: serde_json::Value,
    ) -> Result<(), String> {
        let is_valid = match (self.current_state, next_state) {
            // S0 transitions to S1
            (CampaignState::S0IdleMonitoring, CampaignState::S1TargetIngestedCpgMapped) => true,
            // S1 transitions to S2 (success) or S7 (unsupported/out-of-scope)
            (CampaignState::S1TargetIngestedCpgMapped, CampaignState::S2TripletSelectedPropertySynthesized) => true,
            (CampaignState::S1TargetIngestedCpgMapped, CampaignState::S7StateCleanedNegativeCache) => true,
            // S2 transitions to S3 (compiled) or S7 (unexpressible)
            (CampaignState::S2TripletSelectedPropertySynthesized, CampaignState::S3MultiToolExecution) => true,
            (CampaignState::S2TripletSelectedPropertySynthesized, CampaignState::S7StateCleanedNegativeCache) => true,
            // S3 transitions to S4 (anomaly candidate found) or S7 (no violation / proved secure)
            (CampaignState::S3MultiToolExecution, CampaignState::S4CandidateAnomalyFlagged) => true,
            (CampaignState::S3MultiToolExecution, CampaignState::S7StateCleanedNegativeCache) => true,
            // S4 transitions to S5 (witness flagged) or S7 (invalid witness)
            (CampaignState::S4CandidateAnomalyFlagged, CampaignState::S5ForkSimulationTraceMinimization) => true,
            (CampaignState::S4CandidateAnomalyFlagged, CampaignState::S7StateCleanedNegativeCache) => true,
            // S5 transitions to S6 (fork reproduced) or S7 (unreproducible / zero profit)
            (CampaignState::S5ForkSimulationTraceMinimization, CampaignState::S6IndependentCheckScopeGate) => true,
            (CampaignState::S5ForkSimulationTraceMinimization, CampaignState::S7StateCleanedNegativeCache) => true,
            // S6 transitions to S8 (Accepted Bounty) or S7 (Gate Rejected)
            (CampaignState::S6IndependentCheckScopeGate, CampaignState::S8AcceptedBountyPayout) => true,
            (CampaignState::S6IndependentCheckScopeGate, CampaignState::S7StateCleanedNegativeCache) => true,
            // Terminal states are absorbing
            (CampaignState::S7StateCleanedNegativeCache, CampaignState::S7StateCleanedNegativeCache) => true,
            (CampaignState::S8AcceptedBountyPayout, CampaignState::S8AcceptedBountyPayout) => true,
            _ => false,
        };

        if !is_valid {
            return Err(format!(
                "ILLEGAL_TRANSITION: Cannot transition from {:?} to {:?}",
                self.current_state, next_state
            ));
        }

        let record = StateTransitionRecord {
            from_state: self.current_state,
            to_state: next_state,
            timestamp_ms: std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap_or_default()
                .as_millis() as u64,
            reason: reason.to_string(),
            metadata,
        };

        self.history.push(record);
        self.current_state = next_state;
        Ok(())
    }

    pub fn is_absorbing(&self) -> bool {
        self.current_state.is_absorbing()
    }
}
