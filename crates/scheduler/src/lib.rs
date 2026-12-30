//! Discounted UCB1 Contextual Bandit Scheduler ($\gamma = 0.95$, 15% Exploration Reserve), 10 Triggers & 5D/10D MAP-Elites Archive.
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

pub const MANDATORY_EXPLORATION_RESERVE: f64 = 0.15;
pub const DEFAULT_DISCOUNT_GAMMA: f64 = 0.95;
pub const EXPECTED_STEPS_TO_RESOLUTION: f64 = 4.12;
pub const EXPECTED_TIME_MINUTES: f64 = 28.4;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, JsonSchema)]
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

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
pub struct ParetoFitness5D {
    pub edge_coverage: f64,
    pub state_novelty: f64,
    pub invariant_drift: f64,
    pub reproducibility_score: f64,
    pub execution_cost: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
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
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize, JsonSchema)]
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
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, JsonSchema)]
pub struct EventSoftReset {
    pub old_package_digest: String,
    pub new_package_digest: String,
    pub retention_gamma: f64,
}

/// 10-Dimensional Pareto fitness vector for MAP-Elites & multi-objective verification frontier.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, JsonSchema)]
pub struct ParetoFitness10D {
    pub dimensions: [f64; 10],
}

/// Fixed-Share Discounted Prequential Hedge Calibrator with Excess-Mass Weight Floor (`w_min <= 1/K`).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, JsonSchema)]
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

/// Non-discounted Event-Reset UCB arm with bounded defensive Sparse-Leontief adjoint prior.
///
/// Unlike continuous `gamma=0.95` Discounted-UCB (which decays valid evidence during stable
/// epochs), `EventResetUcbArmState` retains full grounded evidence until an explicit
/// `EventSoftReset` (e.g. `UPGRADED_FROM` package digest transition) applies an 80% soft reset.
/// Unconfirmed E1/Leontief priors are strictly bounded by `E1PriorWeight::clamped(y_j, visits)`
/// (`<= 0.20 / (1 + visits)`) and never fabricate synthetic pulls or rewards.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, JsonSchema)]
pub struct EventResetUcbArmState {
    pub arm_name: String,
    pub raw_pulls: u64,
    pub pulls: f64,
    pub total_reward: f64,
    pub e1_leontief_prior: E1PriorWeight,
    pub reset_count: u64,
    pub last_package_digest: String,
}

impl EventResetUcbArmState {
    pub fn new(arm_name: impl Into<String>, package_digest: impl Into<String>) -> Self {
        Self {
            arm_name: arm_name.into(),
            raw_pulls: 0,
            pulls: 0.0,
            total_reward: 0.0,
            e1_leontief_prior: E1PriorWeight(0.0),
            reset_count: 0,
            last_package_digest: package_digest.into(),
        }
    }

    /// Assign defensive Sparse-Leontief adjoint leverage `y_j` under E1-Prior-Cap.
    /// Zero synthetic pulls or rewards are ever fabricated.
    pub fn set_leontief_prior(&mut self, adjoint_leverage: f64) {
        self.e1_leontief_prior = E1PriorWeight::clamped(adjoint_leverage, self.raw_pulls);
    }

    /// Update empirical statistics ONLY from grounded execution results (no continuous gamma decay).
    pub fn record_grounded_step(&mut self, selected: bool, reward: f64) {
        if selected {
            let safe_reward = if reward.is_finite() {
                reward.clamp(0.0, 1.0)
            } else {
                0.0
            };
            self.raw_pulls += 1;
            self.pulls += 1.0;
            self.total_reward += safe_reward;
            self.e1_leontief_prior =
                E1PriorWeight::clamped(self.e1_leontief_prior.0, self.raw_pulls);
        }
    }

    /// Apply soft reset (default 80% retention) strictly when the package digest changes.
    pub fn apply_event_soft_reset(&mut self, event: &EventSoftReset) -> bool {
        if event.old_package_digest == event.new_package_digest {
            return false;
        }
        let retention = event.retention_gamma.clamp(0.10, 0.95);
        self.pulls *= retention;
        self.total_reward *= retention;
        self.last_package_digest = event.new_package_digest.clone();
        self.reset_count += 1;
        true
    }

    /// Compute Event-Reset UCB score with bounded Leontief prior ordering for unvisited arms.
    pub fn score(&self, total_pulls: f64, exploration_c: f64) -> f64 {
        let bounded_prior = E1PriorWeight::clamped(self.e1_leontief_prior.0, self.raw_pulls).0;
        if self.raw_pulls == 0 || self.pulls <= 1e-6 {
            return 1_000_000.0 + bounded_prior;
        }
        let mean = self.total_reward / self.pulls;
        let pad = exploration_c * (total_pulls.max(1.0).ln() / self.pulls).sqrt();
        mean + pad + bounded_prior
    }
}

/// Export canonical Draft 2020-12 JSON Schema for `EventResetUcbArmState` (`schemars 1.x`).
pub fn scheduler_event_reset_schema_json() -> String {
    let schema = schemars::schema_for!(EventResetUcbArmState);
    serde_json::to_string_pretty(&schema).expect("schemars JSON serialization must succeed")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn schemars_event_reset_ucb_exports_draft_2020_12() {
        let out = scheduler_event_reset_schema_json();
        assert!(out.contains("2020-12"), "expected Draft 2020-12 schema: {}", out);
        assert!(out.contains("EventResetUcbArmState"));
        if std::env::var("SHADOW_WRITE_SCHEDULER_SCHEMA").as_deref() == Ok("1") {
            let schema_path = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
                .join("../../schemas/scheduler_event_reset_ucb.schema.json");
            std::fs::write(&schema_path, format!("{}\n", out)).expect("write scheduler schema");
        }
    }

    #[test]
    fn event_reset_ucb_ranks_unvisited_by_leontief_prior_with_zero_synthetic_pulls() {
        let mut oracle_arm = EventResetUcbArmState::new("pyth_oracle_read", "dig_v1");
        let mut helper_arm = EventResetUcbArmState::new("math_helper", "dig_v1");
        oracle_arm.set_leontief_prior(1.5796);
        helper_arm.set_leontief_prior(0.05);

        assert_eq!(oracle_arm.raw_pulls, 0);
        assert_eq!(oracle_arm.pulls, 0.0);
        assert_eq!(oracle_arm.total_reward, 0.0);
        assert!((oracle_arm.e1_leontief_prior.0 - 0.20).abs() < 1e-12);
        assert!(oracle_arm.score(1.0, 1.414) > helper_arm.score(1.0, 1.414));
    }

    #[test]
    fn event_reset_ucb_prior_decays_and_resets_only_on_digest_change() {
        let mut arm = EventResetUcbArmState::new("navi_borrow", "dig_v1");
        arm.set_leontief_prior(0.20);
        for _ in 0..4 {
            arm.record_grounded_step(true, 0.8);
        }
        assert!(arm.e1_leontief_prior.0 <= 0.20 / 5.0 + 1e-12);

        let same = EventSoftReset {
            old_package_digest: "dig_v1".into(),
            new_package_digest: "dig_v1".into(),
            retention_gamma: 0.80,
        };
        assert!(!arm.apply_event_soft_reset(&same));
        assert_eq!(arm.reset_count, 0);
        assert!((arm.pulls - 4.0).abs() < 1e-12);

        let upgrade = EventSoftReset {
            old_package_digest: "dig_v1".into(),
            new_package_digest: "dig_v2".into(),
            retention_gamma: 0.80,
        };
        assert!(arm.apply_event_soft_reset(&upgrade));
        assert_eq!(arm.reset_count, 1);
        assert_eq!(arm.last_package_digest, "dig_v2");
        assert!((arm.pulls - 3.2).abs() < 1e-12);
        assert!((arm.total_reward - 2.56).abs() < 1e-12);
    }

    #[test]
    fn event_reset_ucb_beats_continuous_discount_in_stable_regime() {
        let mut ev_good = EventResetUcbArmState::new("good", "v1");
        let mut ev_bad = EventResetUcbArmState::new("bad", "v1");
        let mut dc_good = DiscountedUcbArmState::new("good");
        let mut dc_bad = DiscountedUcbArmState::new("bad");

        // Warm-up: both arms observed once with distinct grounded rewards
        ev_good.record_grounded_step(true, 0.90);
        dc_good.record_step(true, 0.90, DEFAULT_DISCOUNT_GAMMA);
        ev_bad.record_grounded_step(true, 0.10);
        dc_bad.record_step(true, 0.10, DEFAULT_DISCOUNT_GAMMA);

        let mut ev_noisy_pulls = 0u64;
        let mut dc_noisy_pulls = 0u64;
        for _ in 0..80 {
            let ev_tot = (ev_good.pulls + ev_bad.pulls).max(1.0);
            if ev_good.score(ev_tot, 1.0) >= ev_bad.score(ev_tot, 1.0) {
                ev_good.record_grounded_step(true, 0.90);
            } else {
                ev_noisy_pulls += 1;
                ev_bad.record_grounded_step(true, 0.10);
            }

            let dc_tot = (dc_good.discounted_pulls + dc_bad.discounted_pulls).max(1.0);
            if dc_good.score(dc_tot, 1.0) >= dc_bad.score(dc_tot, 1.0) {
                dc_good.record_step(true, 0.90, DEFAULT_DISCOUNT_GAMMA);
                dc_bad.record_step(false, 0.0, DEFAULT_DISCOUNT_GAMMA);
            } else {
                dc_noisy_pulls += 1;
                dc_bad.record_step(true, 0.10, DEFAULT_DISCOUNT_GAMMA);
                dc_good.record_step(false, 0.0, DEFAULT_DISCOUNT_GAMMA);
            }
        }
        assert!(ev_noisy_pulls <= dc_noisy_pulls);
    }
}
