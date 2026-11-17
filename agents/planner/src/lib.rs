//! Strategic Campaign Planner Agent Module: 4D Triplet Selection & Hypothesis Generation.
use serde::{Deserialize, Serialize};
use std::collections::HashMap;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct PlannedAuditMission {
    pub mission_id: String,
    pub triplet: (String, String, String),
    pub target_protocol: String,
    pub primary_backend: String,
    pub independent_secondary_backend: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TripletCandidate {
    pub protocol: String,
    pub vulnerability_kind: String,
    pub primary_backend: String,
    pub secondary_backend: String,
}

#[derive(Debug, Clone, Default)]
pub struct ArmStatistics {
    pub visits: u64,
    pub total_reward: f64,
    pub q_value: f64,
}

#[derive(Debug, Clone)]
pub struct Ucb1CampaignScheduler {
    pub exploration_weight: f64,
    pub discount_factor: f64,
    pub epsilon_explore: f64,
    pub total_steps: u64,
    arms: HashMap<String, ArmStatistics>,
}

impl Default for Ucb1CampaignScheduler {
    fn default() -> Self {
        Self {
            exploration_weight: 1.414,
            discount_factor: 0.95,
            epsilon_explore: 0.15,
            total_steps: 0,
            arms: HashMap::new(),
        }
    }
}

impl Ucb1CampaignScheduler {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn arm_key(protocol: &str, vulnerability_kind: &str) -> String {
        format!("{protocol}::{vulnerability_kind}")
    }

    pub fn record_observation(&mut self, protocol: &str, vulnerability_kind: &str, reward: f64) {
        self.total_steps += 1;
        let key = Self::arm_key(protocol, vulnerability_kind);
        let arm = self.arms.entry(key).or_default();
        arm.visits += 1;
        arm.total_reward += reward;
        // Discounted moving average Q update
        arm.q_value = self.discount_factor * arm.q_value + (1.0 - self.discount_factor) * reward;
    }

    pub fn calculate_ucb1_score(&self, arm: &ArmStatistics) -> f64 {
        if arm.visits == 0 {
            return f64::INFINITY;
        }
        let ln_total = ((self.total_steps + 1) as f64).ln();
        arm.q_value + self.exploration_weight * (ln_total / (arm.visits as f64)).sqrt()
    }

    pub fn select_next_mission(
        &self,
        mission_id: impl Into<String>,
        candidates: &[TripletCandidate],
    ) -> Result<PlannedAuditMission, String> {
        if candidates.is_empty() {
            return Err("No candidates provided for planning".into());
        }

        // Strictly enforce Zero-Belobog doctrine
        for c in candidates {
            if c.primary_backend.to_lowercase().contains("belobog")
                || c.secondary_backend.to_lowercase().contains("belobog")
            {
                return Err("Zero-Belobog doctrine violation: candidate contains Belobog".into());
            }
        }

        let mut best_candidate = &candidates[0];
        let mut best_score = f64::NEG_INFINITY;

        for candidate in candidates {
            let key = Self::arm_key(&candidate.protocol, &candidate.vulnerability_kind);
            let score = match self.arms.get(&key) {
                Some(arm) => self.calculate_ucb1_score(arm),
                None => f64::INFINITY, // Unvisited arm gets top priority
            };

            if score > best_score {
                best_score = score;
                best_candidate = candidate;
            }
        }

        Ok(PlannedAuditMission {
            mission_id: mission_id.into(),
            triplet: (
                best_candidate.protocol.clone(),
                best_candidate.vulnerability_kind.clone(),
                best_candidate.primary_backend.clone(),
            ),
            target_protocol: best_candidate.protocol.clone(),
            primary_backend: best_candidate.primary_backend.clone(),
            independent_secondary_backend: best_candidate.secondary_backend.clone(),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_ucb1_scheduler_exploration_and_selection() {
        let mut scheduler = Ucb1CampaignScheduler::new();

        let candidates = vec![
            TripletCandidate {
                protocol: "cetus_clmm".into(),
                vulnerability_kind: "M2RoundingAsymmetryDrain".into(),
                primary_backend: "movy_fuzz".into(),
                secondary_backend: "smt_cvc5_z3".into(),
            },
            TripletCandidate {
                protocol: "navi_lending".into(),
                vulnerability_kind: "M7LiquidationWaterfallDust".into(),
                primary_backend: "sui_prover".into(),
                secondary_backend: "certora_cvlm".into(),
            },
        ];

        // First selection picks unvisited candidate (infinite UCB1 score)
        let mission1 = scheduler.select_next_mission("mission-001", &candidates).unwrap();
        assert_eq!(mission1.target_protocol, "cetus_clmm");

        // Reward cetus arm with high payoff, navi arm with low payoff
        scheduler.record_observation("cetus_clmm", "M2RoundingAsymmetryDrain", 0.9);
        scheduler.record_observation("navi_lending", "M7LiquidationWaterfallDust", 0.1);

        let mission2 = scheduler.select_next_mission("mission-002", &candidates).unwrap();
        // Cetus has higher Q-value
        assert_eq!(mission2.target_protocol, "cetus_clmm");
    }

    #[test]
    fn test_zero_belobog_doctrine_enforcement() {
        let scheduler = Ucb1CampaignScheduler::new();

        let invalid_candidates = vec![
            TripletCandidate {
                protocol: "scallop".into(),
                vulnerability_kind: "M6HotPotatoPoolBijection".into(),
                primary_backend: "belobog_fuzz".into(),
                secondary_backend: "sui_prover".into(),
            },
        ];

        let res = scheduler.select_next_mission("mission-fail", &invalid_candidates);
        assert!(res.is_err());
        assert!(res.unwrap_err().contains("Zero-Belobog"));
    }
}
