//! UCB1 Contextual Multi-Armed Bandit & Anti-Loop Circuit Breaker.
//!
//! Implements:
//! - Model 4: UCB1 Contextual Bandit for optimal resource/tool allocation without early convergence.
//! - Mandatory 15% Exploration Reserve ($\epsilon_{\text{explore}} = 0.15$) per `docs/06` Section D.3.
//! - Anti-Loop Circuit Breaker: Monitors invariant drift (I_drift) and prevents reasoning loops or tool stagnation.
//! - Deterministic tool re-allocation when campaigns stagnate after 3 identical iterations.

use serde::{Deserialize, Deserializer, Serialize, Serializer};
use std::collections::{HashMap, HashSet};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Mutex, MutexGuard};
use std::time::{SystemTime, UNIX_EPOCH};

/// Verification framework arms available to the UCB1 Bandit scheduler.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum ToolArm {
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

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
struct SelectionId {
    process_id: u32,
    created_nanos: u64,
    sequence: u64,
}

impl SelectionId {
    fn new() -> Self {
        static NEXT_SEQUENCE: AtomicU64 = AtomicU64::new(0);
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .expect("system clock is before the UNIX epoch")
            .as_nanos();
        Self {
            process_id: std::process::id(),
            created_nanos: nanos.min(u64::MAX as u128) as u64,
            sequence: NEXT_SEQUENCE.fetch_add(1, Ordering::Relaxed),
        }
    }
}

/// A selection whose reward can be attributed even when results arrive out of order.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct TrackedSelection {
    pub arm: ToolArm,
    pub is_exploration: bool,
    selection_id: SelectionId,
}

/// Attribution of an arm-only reward update.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RewardAttribution {
    Exploration,
    NonExploration,
    Unmatched,
    Ambiguous,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
struct PendingSelection {
    arm: ToolArm,
    is_exploration: bool,
    selection_id: Option<SelectionId>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
struct SelectionTrackingState {
    version: u8,
    pending: Vec<PendingSelection>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    unverified_legacy_reserve_pulls: Option<u64>,
}

impl Default for SelectionTrackingState {
    fn default() -> Self {
        Self {
            version: 1,
            pending: Vec::new(),
            unverified_legacy_reserve_pulls: None,
        }
    }
}

const TRACKING_POISONED: &str = "UCB1 selection tracking mutex poisoned";
const INVALID_RESERVE_RATIO: &str = "exploration_reserve_ratio must be finite and within [0, 1]";

fn validate_reserve_ratio(ratio: f64) -> Result<(), &'static str> {
    if ratio.is_finite() && (0.0..=1.0).contains(&ratio) {
        Ok(())
    } else {
        Err(INVALID_RESERVE_RATIO)
    }
}

fn serialize_reserve_ratio<S: Serializer>(ratio: &f64, serializer: S) -> Result<S::Ok, S::Error> {
    validate_reserve_ratio(*ratio).map_err(<S::Error as serde::ser::Error>::custom)?;
    serializer.serialize_f64(*ratio)
}

#[derive(Debug, Default)]
struct SelectionTracking(Mutex<SelectionTrackingState>);

impl SelectionTracking {
    fn lock(&self) -> MutexGuard<'_, SelectionTrackingState> {
        self.0.lock().expect(TRACKING_POISONED)
    }
}

impl Clone for SelectionTracking {
    fn clone(&self) -> Self {
        Self(Mutex::new(self.lock().clone()))
    }
}

impl Serialize for SelectionTracking {
    fn serialize<S: Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        let tracking = self
            .0
            .lock()
            .map_err(|_| <S::Error as serde::ser::Error>::custom(TRACKING_POISONED))?;
        tracking.serialize(serializer)
    }
}

/// UCB1 Multi-Armed Bandit Scheduler for framework budget allocation.
///
/// Selection rule:
/// a_t = argmax_{a in A} ( hat{mu}_a + c * sqrt(ln(t) / N_a(t)) )
/// with mandatory 15% exploration reserve ($\epsilon_{\text{explore}} = 0.15$).
///
/// Older snapshots have no recorded selection reasons. Loading one preserves the
/// arm statistics and total steps, retains the old reserve as explicitly
/// unverified metadata, and resets the operational reserve count.
#[derive(Debug, Clone, Serialize)]
pub struct Ucb1Bandit {
    pub total_steps: u64,
    pub exploration_c: f64,
    /// Must be finite and within [0, 1]; invalid values are rejected.
    #[serde(serialize_with = "serialize_reserve_ratio")]
    pub exploration_reserve_ratio: f64,
    /// Completed selections positively attributed to exploration.
    pub reserve_pulls: u64,
    pub arms: HashMap<ToolArm, ArmStats>,
    selection_tracking: SelectionTracking,
}

impl<'de> Deserialize<'de> for Ucb1Bandit {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        #[derive(Deserialize)]
        struct Snapshot {
            total_steps: u64,
            exploration_c: f64,
            exploration_reserve_ratio: f64,
            reserve_pulls: u64,
            arms: HashMap<ToolArm, ArmStats>,
            #[serde(default)]
            selection_tracking: Option<SelectionTrackingState>,
        }

        let snapshot = Snapshot::deserialize(deserializer)?;
        validate_reserve_ratio(snapshot.exploration_reserve_ratio)
            .map_err(<D::Error as serde::de::Error>::custom)?;
        let (tracking, reserve_pulls) = match snapshot.selection_tracking {
            Some(tracking) => {
                if tracking.version != 1 {
                    return Err(serde::de::Error::custom(
                        "unsupported UCB1 selection tracking version",
                    ));
                }
                let mut ids = HashSet::new();
                for pending in &tracking.pending {
                    if let Some(id) = pending.selection_id {
                        if !ids.insert(id) {
                            return Err(serde::de::Error::custom(
                                "invalid UCB1 pending selection ID",
                            ));
                        }
                    }
                }
                (tracking, snapshot.reserve_pulls)
            }
            None => (
                SelectionTrackingState {
                    unverified_legacy_reserve_pulls: Some(snapshot.reserve_pulls),
                    ..SelectionTrackingState::default()
                },
                0,
            ),
        };
        Ok(Self {
            total_steps: snapshot.total_steps,
            exploration_c: snapshot.exploration_c,
            exploration_reserve_ratio: snapshot.exploration_reserve_ratio,
            reserve_pulls,
            arms: snapshot.arms,
            selection_tracking: SelectionTracking(Mutex::new(tracking)),
        })
    }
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
            selection_tracking: SelectionTracking::default(),
        }
    }

    /// Returns a legacy snapshot's reserve count, which is not used for scheduling.
    pub fn unverified_legacy_reserve_pulls(&self) -> Option<u64> {
        self.selection_tracking
            .lock()
            .unverified_legacy_reserve_pulls
    }

    fn lock_for_selection(&self) -> MutexGuard<'_, SelectionTrackingState> {
        validate_reserve_ratio(self.exploration_reserve_ratio)
            .unwrap_or_else(|message| panic!("{message}: {}", self.exploration_reserve_ratio));
        self.selection_tracking.lock()
    }

    /// Records a selection using the UCB1 formula and exploration reserve.
    /// Use `peek_arm_with_reason` for an inspection that does not record a selection.
    pub fn select_arm(&self) -> ToolArm {
        self.select_arm_with_reason().0
    }

    /// Inspects the next selection without recording it.
    ///
    /// The projected reserve includes pending selections; `reserve_pulls` itself
    /// counts only completed selections whose exploration reason is known.
    pub fn peek_arm_with_reason(&self) -> (ToolArm, bool) {
        let tracking = self.lock_for_selection();
        self.choose_arm_with_reason(&tracking)
    }

    fn choose_arm_with_reason(&self, tracking: &SelectionTrackingState) -> (ToolArm, bool) {
        let mut pending_by_arm: HashMap<ToolArm, u64> = HashMap::new();
        let mut pending_exploration = 0u64;
        for pending in &tracking.pending {
            *pending_by_arm.entry(pending.arm).or_default() += 1;
            pending_exploration += u64::from(pending.is_exploration);
        }

        let mut least_pending_unpulled = None;
        for &arm in ToolArm::all_arms() {
            if self.arms.get(&arm).map_or(true, |stats| stats.pulls == 0) {
                let pending = pending_by_arm.get(&arm).copied().unwrap_or(0);
                if least_pending_unpulled.map_or(true, |(_, least)| pending < least) {
                    least_pending_unpulled = Some((arm, pending));
                }
            }
        }
        if let Some((arm, _)) = least_pending_unpulled {
            return (arm, true);
        }

        let next_step = self.total_steps as f64 + tracking.pending.len() as f64 + 1.0;
        let reserved = self.reserve_pulls as f64 + pending_exploration as f64;
        if reserved < self.exploration_reserve_ratio * next_step {
            if let Some(least_pulled) = ToolArm::all_arms().iter().min_by_key(|&&arm| {
                self.arms
                    .get(&arm)
                    .map_or(0, |stats| stats.pulls)
                    .saturating_add(pending_by_arm.get(&arm).copied().unwrap_or(0))
            }) {
                return (*least_pulled, true);
            }
        }

        let ln_t = (self.total_steps.max(1) as f64).ln();
        let mut best_arm = ToolArm::MovyFuzzer;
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

        (best_arm, false)
    }

    /// Records a selection and whether it was chosen for initial or reserved exploration.
    ///
    /// Arm-only updates cannot distinguish multiple outstanding selections for the
    /// same arm with different reasons. Use `select_arm_tracked` for that case.
    pub fn select_arm_with_reason(&self) -> (ToolArm, bool) {
        let mut tracking = self.lock_for_selection();
        let (arm, is_exploration) = self.choose_arm_with_reason(&tracking);
        tracking.pending.push(PendingSelection {
            arm,
            is_exploration,
            selection_id: None,
        });
        (arm, is_exploration)
    }

    /// Records a selection with an identity for exact out-of-order attribution.
    /// The token remains valid in a cloned or deserialized snapshot of this bandit.
    pub fn select_arm_tracked(&self) -> TrackedSelection {
        let mut tracking = self.lock_for_selection();
        let (arm, is_exploration) = self.choose_arm_with_reason(&tracking);
        let selection_id = SelectionId::new();
        tracking.pending.push(PendingSelection {
            arm,
            is_exploration,
            selection_id: Some(selection_id),
        });
        TrackedSelection {
            arm,
            is_exploration,
            selection_id,
        }
    }

    /// Updates an arm while preserving the original arm-only API.
    pub fn update_reward(&mut self, arm: ToolArm, reward: f64) {
        self.update_reward_with_attribution(arm, reward);
    }

    /// Updates an arm and reports whether its selection reason could be established.
    ///
    /// If pending reasons for this arm disagree, all of its arm-only selections
    /// are discarded rather than attributing a reward to an unknown selection.
    pub fn update_reward_with_attribution(
        &mut self,
        arm: ToolArm,
        reward: f64,
    ) -> RewardAttribution {
        let attribution = {
            let mut tracking = self.selection_tracking.lock();
            let mut matching = tracking
                .pending
                .iter()
                .enumerate()
                .filter(|(_, pending)| pending.arm == arm && pending.selection_id.is_none());
            match matching.next() {
                None => RewardAttribution::Unmatched,
                Some((index, pending)) => {
                    let is_exploration = pending.is_exploration;
                    if matching.any(|(_, other)| other.is_exploration != is_exploration) {
                        tracking
                            .pending
                            .retain(|pending| pending.arm != arm || pending.selection_id.is_some());
                        RewardAttribution::Ambiguous
                    } else {
                        tracking.pending.remove(index);
                        if is_exploration {
                            RewardAttribution::Exploration
                        } else {
                            RewardAttribution::NonExploration
                        }
                    }
                }
            }
        };
        self.record_reward(arm, reward, attribution == RewardAttribution::Exploration);
        attribution
    }

    /// Updates exactly the recorded selection. Returns false without updating on
    /// a mismatched, cancelled, or already-consumed selection.
    pub fn update_tracked_reward(&mut self, selection: TrackedSelection, reward: f64) -> bool {
        if !self.take_tracked_selection(selection) {
            return false;
        }
        self.record_reward(selection.arm, reward, selection.is_exploration);
        true
    }

    /// Cancels an abandoned tracked selection without recording a reward.
    pub fn cancel_tracked_selection(&mut self, selection: TrackedSelection) -> bool {
        self.take_tracked_selection(selection)
    }

    /// Discards abandoned arm-only selections, leaving tracked selections intact.
    pub fn cancel_pending_selections(&mut self, arm: ToolArm) -> usize {
        let mut tracking = self.selection_tracking.lock();
        let before = tracking.pending.len();
        tracking
            .pending
            .retain(|pending| pending.arm != arm || pending.selection_id.is_some());
        before - tracking.pending.len()
    }

    fn take_tracked_selection(&mut self, selection: TrackedSelection) -> bool {
        let mut tracking = self.selection_tracking.lock();
        if let Some(index) = tracking.pending.iter().position(|pending| {
            pending.selection_id == Some(selection.selection_id)
                && pending.arm == selection.arm
                && pending.is_exploration == selection.is_exploration
        }) {
            tracking.pending.remove(index);
            true
        } else {
            false
        }
    }

    fn record_reward(&mut self, arm: ToolArm, reward: f64, is_exploration: bool) {
        self.total_steps += 1;
        if is_exploration {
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
