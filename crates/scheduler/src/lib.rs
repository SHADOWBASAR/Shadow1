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

/// Bounded E1 prior weight (`<= 0.20 / (1 + visits)`, 0 synthetic pulls).
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct E1PriorWeight(pub f64);

impl E1PriorWeight {
    pub fn clamped(raw: f64, visits: u64) -> Self {
        if !raw.is_finite() || raw <= 0.0 {
            return Self(0.0);
        }
        let cap = 0.20 / (1.0 + (visits as f64));
        Self(raw.clamp(0.0, 0.20).min(cap))
    }
}

/// Event-driven soft reset marker on package upgrade or regime shift.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct EventSoftReset {
    pub old_package_digest: String,
    pub new_package_digest: String,
    pub retention_gamma: f64,
}

/// 10-Dimensional Pareto fitness vector for MAP-Elites & multi-objective verification frontier.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ParetoFitness10D {
    pub dimensions: [f64; 10],
}

/// Fixed-Share Discounted Prequential Hedge Calibrator with Excess-Mass Weight Floor (`w_min <= 1/K`).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct PrequentialHedgeCalibrator {
    pub weights: Vec<f64>,
    pub gamma: f64,
    pub eta: f64,
    pub alpha_share: f64,
    pub w_min: f64,
}

impl PrequentialHedgeCalibrator {
    pub fn new(k: usize, gamma: f64, eta: f64, alpha_share: f64, w_min: f64) -> Self {
        let n = k.max(1);
        let floor = w_min.clamp(0.0, 1.0 / (n as f64));
        Self {
            weights: vec![1.0 / (n as f64); n],
            gamma: gamma.clamp(1e-3, 1.0),
            eta: eta.max(1e-6),
            alpha_share: alpha_share.clamp(0.0, 1.0),
            w_min: floor,
        }
    }

    pub fn update(&mut self, signals: &[f64], outcome_y: f64) -> &[f64] {
        let k = self.weights.len();
        if signals.len() != k || k == 0 {
            return &self.weights;
        }
        let y = outcome_y.clamp(0.0, 1.0);
        let logs: Vec<f64> = (0..k)
            .map(|i| {
                let s = signals[i].clamp(0.0, 1.0);
                self.gamma * self.weights[i].max(1e-300).ln() - self.eta * (s - y).powi(2)
            })
            .collect();
        let max_log = logs.iter().copied().fold(f64::NEG_INFINITY, f64::max);
        let exps: Vec<f64> = logs.iter().map(|v| (v - max_log).exp()).collect();
        let sum_exp: f64 = exps.iter().sum::<f64>().max(1e-300);
        let mut mixed: Vec<f64> = exps
            .into_iter()
            .map(|e| (1.0 - self.alpha_share) * (e / sum_exp) + (self.alpha_share / (k as f64)))
            .collect();
        if self.w_min > 0.0 {
            let mut active: Vec<bool> = vec![true; k];
            loop {
                let mut changed = false;
                let mut pinned_count = 0usize;
                for i in 0..k {
                    if !active[i] {
                        pinned_count += 1;
                    } else if mixed[i] <= self.w_min + 1e-15 {
                        mixed[i] = self.w_min;
                        active[i] = false;
                        pinned_count += 1;
                        changed = true;
                    }
                }
                if !changed || pinned_count >= k {
                    break;
                }
                let rem_mass = (1.0 - self.w_min * (pinned_count as f64)).max(0.0);
                let act_sum: f64 = (0..k).filter(|&i| active[i]).map(|i| mixed[i]).sum();
                if act_sum <= 1e-300 {
                    let rem_k = (k - pinned_count).max(1) as f64;
                    for i in 0..k {
                        if active[i] {
                            mixed[i] = rem_mass / rem_k;
                        }
                    }
                    break;
                }
                for i in 0..k {
                    if active[i] {
                        mixed[i] *= rem_mass / act_sum;
                    }
                }
            }
        }
        self.weights = mixed;
        &self.weights
    }
}
