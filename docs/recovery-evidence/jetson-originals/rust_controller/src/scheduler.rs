//! UCB1 Contextual Multi-Armed Bandit & Anti-Loop Circuit Breaker.
//!
//! Implements:
//! - Model 4: UCB1 Contextual Bandit for optimal resource/tool allocation without early convergence.
//! - Mandatory 15% Exploration Reserve ($\epsilon_{\text{explore}} = 0.15$) per `docs/06` Section D.3.
//! - Anti-Loop Circuit Breaker: Monitors invariant drift (I_drift) and prevents reasoning loops or tool stagnation.
//! - Deterministic tool re-allocation when campaigns stagnate after 3 identical iterations.

use serde::{Deserialize, Serialize};
use std::collections::HashMap;

/// Verification framework arms available to the UCB1 Bandit scheduler.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum ToolArm {
    BelobogConcolic,
    MovyFuzzer,
    SuiMoveProver,
    Z3Cvc5Smt,
    ParallaxForkReplay,
    CertoraCvlm,
    RevelaDecompile,
    SkryTreeSitter,
    SuiEdssSensor,
}

impl ToolArm {
    pub fn all_arms() -> &'static [ToolArm] {
        &[
            ToolArm::BelobogConcolic,
            ToolArm::MovyFuzzer,
            ToolArm::SuiMoveProver,
            ToolArm::Z3Cvc5Smt,
            ToolArm::ParallaxForkReplay,
            ToolArm::CertoraCvlm,
            ToolArm::RevelaDecompile,
            ToolArm::SkryTreeSitter,
            ToolArm::SuiEdssSensor,
        ]
    }

    pub fn name(&self) -> &'static str {
        match self {
            ToolArm::BelobogConcolic => "Belobog_Concolic",
            ToolArm::MovyFuzzer => "Movy_Fuzzer",
            ToolArm::SuiMoveProver => "Sui_Move_Prover",
            ToolArm::Z3Cvc5Smt => "Z3_cvc5_SMT",
            ToolArm::ParallaxForkReplay => "PARALLAX_Fork_Replay",
            ToolArm::CertoraCvlm => "Certora_cvlm",
            ToolArm::RevelaDecompile => "Revela_Decompiler",
            ToolArm::SkryTreeSitter => "Skry_TreeSitter_CPG",
            ToolArm::SuiEdssSensor => "Sui_EDSS_Sensor",
        }
    }
}

/// Statistics tracked per tool arm in the UCB1 Bandit.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ArmStats {
    pub pulls: u64,
    pub total_reward: f64,
    pub empirical_mean: f64,
    pub last_selected_step: u64,
}

impl Default for ArmStats {
    fn default() -> Self {
        Self {
            pulls: 0,
            total_reward: 0.0,
            empirical_mean: 0.0,
            last_selected_step: 0,
        }
    }
}

/// UCB1 Multi-Armed Bandit Scheduler for framework budget allocation.
///
/// Selection rule:
/// a_t = argmax_{a in A} ( hat{mu}_a + c * sqrt(ln(t) / N_a(t)) )
/// with mandatory 15% exploration reserve ($\epsilon_{\text{explore}} = 0.15$).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Ucb1Bandit {
    pub total_steps: u64,
    pub exploration_c: f64,
    pub exploration_reserve_ratio: f64,
    pub reserve_pulls: u64,
    pub arms: HashMap<ToolArm, ArmStats>,
}

impl Default for Ucb1Bandit {
    fn default() -> Self {
        Self::new(1.41421356) // sqrt(2)
    }
}

impl Ucb1Bandit {
    pub fn new(exploration_c: f64) -> Self {
        let mut arms = HashMap::new();
        for arm in ToolArm::all_arms() {
            arms.insert(*arm, ArmStats::default());
        }
        Self {
            total_steps: 0,
            exploration_c,
            exploration_reserve_ratio: 0.15,
            reserve_pulls: 0,
            arms,
        }
    }

    /// Selects the optimal verification tool arm using the UCB1 formula + 15% Exploration Reserve.
    /// Unpulled arms receive infinite priority to guarantee initial exploration.
    pub fn select_arm(&self) -> ToolArm {
        // Priority 1: Ensure each arm is pulled at least once
        for arm in ToolArm::all_arms() {
            if let Some(stats) = self.arms.get(arm) {
                if stats.pulls == 0 {
                    return *arm;
                }
            }
        }

        // Priority 2: Enforce 15% Exploration Reserve (select least-explored arm if reserve quota under-fulfilled)
        let current_reserve_share = if self.total_steps > 0 {
            self.reserve_pulls as f64 / self.total_steps as f64
        } else {
            0.0
        };
        if current_reserve_share < self.exploration_reserve_ratio {
            if let Some(least_pulled) = ToolArm::all_arms().iter().min_by_key(|arm| {
                self.arms.get(arm).map(|s| s.pulls).unwrap_or(0)
            }) {
                return *least_pulled;
            }
        }

        // Priority 3: Compute UCB1 score
        let ln_t = (self.total_steps as f64).ln();
        let mut best_arm = ToolArm::BelobogConcolic;
        let mut highest_score = f64::NEG_INFINITY;

        for arm in ToolArm::all_arms() {
            if let Some(stats) = self.arms.get(arm) {
                let n_a = stats.pulls as f64;
                let exploration_term = self.exploration_c * (ln_t / n_a).sqrt();
                let score = stats.empirical_mean + exploration_term;

                if score > highest_score {
                    highest_score = score;
                    best_arm = *arm;
                }
            }
        }

        best_arm
    }

    /// Updates arm reward and recalculates empirical mean.
    pub fn update_reward(&mut self, arm: ToolArm, reward: f64) {
        let min_pulls = self.arms.values().map(|s| s.pulls).min().unwrap_or(0);
        let was_least_pulled = self.arms.get(&arm).map(|s| s.pulls == min_pulls).unwrap_or(false);
        self.total_steps += 1;
        if was_least_pulled {
            self.reserve_pulls += 1;
        }
        let stats = self.arms.entry(arm).or_default();
        stats.pulls += 1;
        stats.total_reward += reward;
        stats.empirical_mean = stats.total_reward / (stats.pulls as f64);
        stats.last_selected_step = self.total_steps;
    }

    /// Penalizes an arm (e.g. after circuit breaker trip or Cognee 3x FP penalty).
    pub fn penalize_arm(&mut self, arm: ToolArm, penalty: f64) {
        self.update_reward(arm, -penalty.abs());
    }

    /// Cognee 3x False-Positive UCB1-Abwertung (`apply_cognee_fp_penalty`).
    /// Implements Section 5.1 / PDF 4:
    /// When an arm produces false positives or contradicted findings at the gate,
    /// applies a 3x multiplier to the penalty.
    /// If fp_count >= 3, applies an additional priority demotion (-5.0 * fp_count).
    pub fn apply_cognee_fp_penalty(&mut self, arm: ToolArm, fp_count: usize) {
        if fp_count == 0 {
            return;
        }
        let base_penalty = 2.0;
        let penalty_multiplier = if fp_count >= 3 {
            // Cognee 3x False-Positive demotion
            3.0 * (fp_count as f64)
        } else {
            fp_count as f64
        };
        let total_penalty = base_penalty * penalty_multiplier;
        self.penalize_arm(arm, total_penalty);
    }

    /// Selects arm and indicates whether the selection was made via the 15% exploration reserve.
    pub fn select_arm_with_reason(&self) -> (ToolArm, bool) {
        for arm in ToolArm::all_arms() {
            if let Some(stats) = self.arms.get(arm) {
                if stats.pulls == 0 {
                    return (*arm, true);
                }
            }
        }

        let current_reserve_share = if self.total_steps > 0 {
            self.reserve_pulls as f64 / self.total_steps as f64
        } else {
            0.0
        };

        if current_reserve_share < self.exploration_reserve_ratio {
            if let Some(least_pulled) = ToolArm::all_arms().iter().min_by_key(|arm| {
                self.arms.get(arm).map(|s| s.pulls).unwrap_or(0)
            }) {
                return (*least_pulled, true);
            }
        }

        (self.select_arm(), false)
    }
}

/// Circuit Breaker Status.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum CircuitBreakerStatus {
    Normal,
    Warning,
    Tripped,
    Reset,
}

/// Anti-Loop Circuit Breaker monitoring invariant drift and tool stagnation.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AntiLoopCircuitBreaker {
    pub max_stagnant_iterations: usize,
    pub drift_epsilon: f64,
    pub consecutive_stagnant_steps: usize,
    pub last_drift_metric: f64,
    pub last_error_signature: Option<String>,
    pub status: CircuitBreakerStatus,
    pub active_tool: Option<ToolArm>,
}

impl Default for AntiLoopCircuitBreaker {
    fn default() -> Self {
        Self {
            max_stagnant_iterations: 3,
            drift_epsilon: 1e-5,
            consecutive_stagnant_steps: 0,
            last_drift_metric: 0.0,
            last_error_signature: None,
            status: CircuitBreakerStatus::Normal,
            active_tool: None,
        }
    }
}

impl AntiLoopCircuitBreaker {
    pub fn new(max_stagnant_iterations: usize, drift_epsilon: f64) -> Self {
        Self {
            max_stagnant_iterations,
            drift_epsilon,
            consecutive_stagnant_steps: 0,
            last_drift_metric: 0.0,
            last_error_signature: None,
            status: CircuitBreakerStatus::Normal,
            active_tool: None,
        }
    }

    /// Records an execution step. Returns whether the breaker was tripped.
    pub fn record_step(
        &mut self,
        tool: ToolArm,
        current_drift: f64,
        error_signature: Option<String>,
    ) -> CircuitBreakerStatus {
        self.active_tool = Some(tool);

        let delta_drift = (current_drift - self.last_drift_metric).abs();
        let same_error = match (&self.last_error_signature, &error_signature) {
            (Some(last), Some(curr)) => last == curr,
            (None, Some(_)) => true,
            _ => false,
        };

        if delta_drift < self.drift_epsilon || same_error {
            self.consecutive_stagnant_steps += 1;
        } else {
            self.consecutive_stagnant_steps = 0;
            self.status = CircuitBreakerStatus::Normal;
        }

        self.last_drift_metric = current_drift;
        self.last_error_signature = error_signature;

        if self.consecutive_stagnant_steps >= self.max_stagnant_iterations {
            self.status = CircuitBreakerStatus::Tripped;
        } else if self.consecutive_stagnant_steps > 0 {
            self.status = CircuitBreakerStatus::Warning;
        }

        self.status
    }

    /// Checks if verification campaign can proceed under the active tool.
    pub fn can_proceed(&self) -> bool {
        self.status != CircuitBreakerStatus::Tripped
    }

    /// Resets breaker state when a new hypothesis or fresh target package is loaded.
    pub fn reset_for_new_target(&mut self) {
        self.consecutive_stagnant_steps = 0;
        self.last_drift_metric = 0.0;
        self.last_error_signature = None;
        self.status = CircuitBreakerStatus::Reset;
        self.active_tool = None;
    }
}
