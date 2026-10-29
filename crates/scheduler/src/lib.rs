//! UCB1 Contextual Bandit Scheduler (15% Exploration Reserve), 10 Triggers & 5D MAP-Elites Archive.
use serde::{Deserialize, Serialize};

pub const MANDATORY_EXPLORATION_RESERVE: f64 = 0.15;
pub const EXPECTED_STEPS_TO_RESOLUTION: f64 = 4.12;
pub const EXPECTED_TIME_MINUTES: f64 = 28.4;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum TriggerClass {
    Deployment,
    PackageDiff,
    ProtocolIntegration,
    InvariantNearViolation,
    Novelty,
    Contradiction,
    FrameworkHealth,
    Stagnation,
    SearchGap,
    ReasoningEscalation,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParetoFitness5D {
    pub edge_coverage: f64,
    pub state_novelty: f64,
    pub invariant_drift: f64,
    pub reproducibility_score: f64,
    pub execution_cost: f64,
}
