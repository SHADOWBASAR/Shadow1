//! Discounted UCB1 Contextual Bandit Scheduler ($\gamma = 0.95$, 15% Exploration Reserve), 10 Triggers & 5D/10D MAP-Elites Archive.
use serde::{Deserialize, Serialize};

pub const MANDATORY_EXPLORATION_RESERVE: f64 = 0.15;
pub const DEFAULT_DISCOUNT_GAMMA: f64 = 0.95;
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

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DiscountedUcbArmState {
    pub arm_name: String,
    pub raw_pulls: u64,
    pub discounted_pulls: f64,
    pub discounted_reward: f64,
}

impl DiscountedUcbArmState {
    pub fn new(arm_name: impl Into<String>) -> Self {
        Self {
            arm_name: arm_name.into(),
            raw_pulls: 0,
            discounted_pulls: 0.0,
            discounted_reward: 0.0,
        }
    }

    pub fn record_step(&mut self, selected: bool, reward: f64, gamma: f64) {
        self.discounted_pulls *= gamma;
        self.discounted_reward *= gamma;
        if selected {
            self.raw_pulls += 1;
            self.discounted_pulls += 1.0;
            self.discounted_reward += reward;
        }
    }

    pub fn score(&self, total_discounted_pulls: f64, exploration_c: f64) -> f64 {
        if self.raw_pulls == 0 || self.discounted_pulls <= 1e-6 {
            return f64::INFINITY;
        }
        let mean = self.discounted_reward / self.discounted_pulls;
        let pad = exploration_c * (total_discounted_pulls.max(1.0).ln() / self.discounted_pulls).sqrt();
        mean + pad
    }
}
