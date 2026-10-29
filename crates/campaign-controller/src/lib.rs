//! Campaign Finite State Machine (S0..S8) & Budget Controller.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum CampaignState {
    S0IdleMonitoring,
    S1TargetIngestedCpgMapped,
    S2TripletSelectedPropertySynthesized,
    S3MultiToolExecution,
    S4CandidateAnomalyFlagged,
    S5ForkSimulationTraceMinimization,
    S6IndependentCheckScopeGate,
    S7StateCleanedNegativeCache,
    S8AcceptedBountyPayout,
}

impl CampaignState {
    pub fn is_absorbing(&self) -> bool {
        matches!(
            self,
            CampaignState::S7StateCleanedNegativeCache | CampaignState::S8AcceptedBountyPayout
        )
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CampaignBudget {
    pub max_argon_calls: u32,
    pub max_flash_calls: u32,
    pub max_fuzz_seconds: u64,
    pub exploration_reserve_ratio: f64,
}

impl Default for CampaignBudget {
    fn default() -> Self {
        Self {
            max_argon_calls: 5,
            max_flash_calls: 50,
            max_fuzz_seconds: 1200,
            exploration_reserve_ratio: 0.15,
        }
    }
}
