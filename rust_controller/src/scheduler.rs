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

/// Canonical Discounted-UCB1 discount factor harmonized single-source with Python `scheduler.py` (`PKG-22A`).
pub const CANONICAL_UCB_GAMMA: f64 = 0.95;
/// Canonical UCB1 reward component weights `(+0.35, +0.25, +0.30, -0.10)` harmonized with Python `scheduler.py`.
pub const CANONICAL_REWARD_WEIGHT_COVERAGE: f64 = 0.35;
pub const CANONICAL_REWARD_WEIGHT_NOVELTY: f64 = 0.25;
pub const CANONICAL_REWARD_WEIGHT_WITNESS: f64 = 0.30;
pub const CANONICAL_REWARD_WEIGHT_COST_PENALTY: f64 = -0.10;
/// Canonical Bayesian 2-Witness Gate-B parameters `(prior=0.15, tpr=0.90, fpr=0.10 -> 0.934615 >= 0.9346)`.
pub const CANONICAL_BAYES_PRIOR: f64 = 0.15;
pub const CANONICAL_BAYES_TPR: f64 = 0.90;
pub const CANONICAL_BAYES_FPR: f64 = 0.10;
pub const CANONICAL_GATE_B_POSTERIOR_THRESHOLD: f64 = 0.9346;

/// Evaluates the canonical Bayesian 2-Witness posterior (`0.934615 >= 0.9346`) single-source with Python `scheduler.py`.
pub fn canonical_two_witness_posterior() -> f64 {
    crate::result_schema::compute_two_witness_posterior(
        CANONICAL_BAYES_PRIOR,
        CANONICAL_BAYES_TPR,
        CANONICAL_BAYES_FPR,
        CANONICAL_BAYES_TPR,
        CANONICAL_BAYES_FPR,
    )
}

/// Verification framework arms available to the UCB1 Bandit scheduler.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum ToolArm {
    MovyFuzzer,
    MovyConcolic,
    SuiMoveProver,
    CertoraCvlm,
    Z3Cvc5Smt,
    RevelaDecompile,
    MoveScanner,
    SkryDatalog,
    Knowdit,
    // Auxiliary & legacy aliases
    ParallaxForkReplay,
    SkryTreeSitter,
    SuiEdssSensor,
}

impl ToolArm {
    /// Returns the 9 canonical orthogonal verification framework arms.
    pub fn all_arms() -> &'static [ToolArm] {
        &[
            ToolArm::MovyFuzzer,
            ToolArm::MovyConcolic,
            ToolArm::SuiMoveProver,
            ToolArm::CertoraCvlm,
            ToolArm::Z3Cvc5Smt,
            ToolArm::RevelaDecompile,
            ToolArm::MoveScanner,
            ToolArm::SkryDatalog,
            ToolArm::Knowdit,
        ]
    }

    /// Returns all 10 live verification arms including `ToolArm::ParallaxForkReplay`
    /// so the contextual UCB1 bandit can schedule direct fork replay when a live Sui fork is healthy.
    pub fn all_arms_with_parallax() -> &'static [ToolArm] {
        &[
            ToolArm::MovyFuzzer,
            ToolArm::MovyConcolic,
            ToolArm::SuiMoveProver,
            ToolArm::CertoraCvlm,
            ToolArm::Z3Cvc5Smt,
            ToolArm::RevelaDecompile,
            ToolArm::MoveScanner,
            ToolArm::SkryDatalog,
            ToolArm::Knowdit,
            ToolArm::ParallaxForkReplay,
        ]
    }

    pub fn name(&self) -> &'static str {
        match self {
            ToolArm::MovyFuzzer => "Movy_Fuzzer",
            ToolArm::MovyConcolic => "Movy_Concolic",
            ToolArm::SuiMoveProver => "Sui_Move_Prover",
            ToolArm::CertoraCvlm => "Certora_cvlm",
            ToolArm::Z3Cvc5Smt => "Z3_cvc5_SMT",
            ToolArm::RevelaDecompile => "Revela_Decompiler",
            ToolArm::MoveScanner => "MoveScanner_Templates",
            ToolArm::SkryDatalog => "Skry_Datalog_CPG",
            ToolArm::Knowdit => "Knowdit_Semantics",
            ToolArm::ParallaxForkReplay => "PARALLAX_Fork_Replay",
            ToolArm::SkryTreeSitter => "Skry_TreeSitter_CPG",
            ToolArm::SuiEdssSensor => "Sui_EDSS_Sensor",
        }
    }

    /// Resolves a capability, tool arm name, or legacy alias onto a canonical [`ToolArm`].
    pub fn canonical_capability_alias(name: &str) -> Option<ToolArm> {
        canonical_capability_alias(name)
    }
}

/// PKG-162 R4 (2026-12-29): typed outcome of a contextual UCB1 arm selection. A closed
/// eligibility mask stays CLOSED - the production dispatch receives this typed Skip instead
/// of the historical `base_available` reopen (which re-opened exactly the arms the mask
/// had removed, including role-masked Movy arms on a heavy-verifier node) or a panic. The
/// legacy tuple API keeps its pinned compat behavior and no longer serves the production
/// controller dispatch.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum ArmSelectionOutcome {
    /// An arm was selected (with exploration flag and exact contextual score).
    Selected {
        arm: ToolArm,
        is_exploration: bool,
        score: f64,
    },
    /// Eligibility stayed closed: nothing may be dispatched this round.
    SkippedClosedEligibility {
        eligible_arms: usize,
        base_available_arms: usize,
    },
}

/// Statistics tracked per tool arm in the UCB1 Bandit.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ArmStats {
    pub pulls: u64,
    pub total_reward: f64,
    pub empirical_mean: f64,
    pub last_selected_step: u64,
    #[serde(default)]
    pub discounted_pulls: f64,
    #[serde(default)]
    pub discounted_reward: f64,
}

impl Default for ArmStats {
    fn default() -> Self {
        Self {
            pulls: 0,
            total_reward: 0.0,
            empirical_mean: 0.0,
            last_selected_step: 0,
            discounted_pulls: 0.0,
            discounted_reward: 0.0,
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

/// Level-1 Strategy-Family Discounted UCB1 Bandit wrapping original `19b9e17` crate
/// `shadow_scheduler::DiscountedUcbArmState` (`gamma = 0.95`, 15% exploration reserve)
/// plus the canonical `docs/64` L9 precision `< 0.60` class deactivation guard.
///
/// Includes `single_property_direct` as a first-class non-triplet strategy family so single-
/// protocol and two-protocol missions are never coerced into artificial triplets (`AGENTS.md §4.3`).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StrategyFamilyBandit {
    pub arms: Vec<shadow_scheduler::DiscountedUcbArmState>,
    #[serde(default)]
    pub total_steps: u64,
    #[serde(default = "default_strategy_exploration_c")]
    pub exploration_c: f64,
    #[serde(default = "default_strategy_gamma")]
    pub discount_gamma: f64,
    #[serde(default)]
    pub confirmed_hits: HashMap<String, u64>,
    #[serde(default)]
    pub fp_rejections: HashMap<String, u64>,
    #[serde(default)]
    pub deactivated_until_step: HashMap<String, u64>,
}

fn default_strategy_exploration_c() -> f64 {
    std::f64::consts::SQRT_2
}

fn default_strategy_gamma() -> f64 {
    shadow_scheduler::DEFAULT_DISCOUNT_GAMMA
}

pub const CANONICAL_STRATEGY_FAMILIES: &[(&str, &[&str])] = &[
    (
        "single_property_direct",
        &[
            "swap", "borrow", "withdraw", "repay", "deposit", "claim", "liquidat",
        ],
    ),
    (
        "oracle_lag_liquidation_dust_flash",
        &[
            "oracle", "pyth", "supra", "price", "liquidat", "flash", "stale",
        ],
    ),
    (
        "package_upgrade_legacy_object_diff",
        &["upgrade", "version", "legacy", "migrate", "cap", "admin"],
    ),
    (
        "micro_drain_rounding_accumulation",
        &[
            "shlw", "mul_div", "fee", "round", "swap", "share", "deposit", "withdraw",
        ],
    ),
    (
        "hot_potato_cross_pool_substitution",
        &[
            "flash",
            "receipt",
            "repay_flash",
            "borrow_flash",
            "pool",
            "partner",
        ],
    ),
    (
        "wrapper_decimal_collateral_desync",
        &[
            "decimal",
            "collateral",
            "borrow",
            "bridge",
            "wormhole",
            "vault",
        ],
    ),
];

impl Default for StrategyFamilyBandit {
    fn default() -> Self {
        Self::new()
    }
}

impl StrategyFamilyBandit {
    /// Bounded cooldown window (in Level-1 steps) after an L9 `< 0.60` precision drop.
    /// Prevents lifetime monoculture lockouts (`F-52a`): cooled families automatically
    /// reactivate once `total_steps >= deactivated_until_step` or during the 15% reserve.
    pub const STRATEGY_DEACTIVATION_COOLDOWN_STEPS: u64 = 16;
    /// Discounted-pull decay floor below which a historically deactivated family (e.g.
    /// legacy `10^-104` SQLite state) is immediately reactivated to collect fresh rewards.
    pub const STRATEGY_DECAY_REACTIVATION_FLOOR: f64 = 1e-3;

    pub fn new() -> Self {
        let arms = CANONICAL_STRATEGY_FAMILIES
            .iter()
            .map(|(id, _)| shadow_scheduler::DiscountedUcbArmState::new(*id))
            .collect();
        Self {
            arms,
            total_steps: 0,
            exploration_c: default_strategy_exploration_c(),
            discount_gamma: shadow_scheduler::DEFAULT_DISCOUNT_GAMMA,
            confirmed_hits: HashMap::new(),
            fp_rejections: HashMap::new(),
            deactivated_until_step: HashMap::new(),
        }
    }

    pub fn keywords_for_strategy(strategy_id: &str) -> &'static [&'static str] {
        CANONICAL_STRATEGY_FAMILIES
            .iter()
            .find(|(id, _)| *id == strategy_id)
            .map(|(_, kws)| *kws)
            .unwrap_or(&[])
    }

    /// Maps domain catalog `ucb1_bandit_arm` strings onto canonical Level-1 strategy family IDs.
    pub fn resolve_domain_recommended_strategy(raw: &str) -> Option<&'static str> {
        let lc = raw.trim().to_ascii_lowercase();
        if lc.is_empty() {
            return None;
        }
        if let Some((id, _)) = CANONICAL_STRATEGY_FAMILIES.iter().find(|(id, _)| *id == lc) {
            return Some(*id);
        }
        if lc.contains("oracle")
            || lc.contains("pyth")
            || lc.contains("supra")
            || lc.contains("dust")
            || lc.contains("liquidat")
        {
            Some("oracle_lag_liquidation_dust_flash")
        } else if lc.contains("upgrade")
            || lc.contains("version")
            || lc.contains("governance")
            || lc.contains("privilege")
            || lc.contains("cap")
        {
            Some("package_upgrade_legacy_object_diff")
        } else if lc.contains("round")
            || lc.contains("drain")
            || lc.contains("shlw")
            || lc.contains("arith")
            || lc.contains("math")
            || lc.contains("fee")
        {
            Some("micro_drain_rounding_accumulation")
        } else if lc.contains("flash")
            || lc.contains("potato")
            || lc.contains("receipt")
            || lc.contains("pool")
        {
            Some("hot_potato_cross_pool_substitution")
        } else if lc.contains("decimal")
            || lc.contains("bridge")
            || lc.contains("wrapper")
            || lc.contains("collateral")
            || lc.contains("vault")
        {
            Some("wrapper_decimal_collateral_desync")
        } else {
            Some("single_property_direct")
        }
    }

    /// Canonical `docs/64` L9 deactivation rule with bounded cooldown & decay reactivation (`F-52a`):
    /// once a strategy class accumulates >= 5 gated verdicts and precision drops below `0.60`,
    /// pause it ONLY for `STRATEGY_DEACTIVATION_COOLDOWN_STEPS` steps (never permanently).
    /// Legacy persisted families whose `discounted_pulls` decayed below `STRATEGY_DECAY_REACTIVATION_FLOOR`
    /// reactivate immediately so 5/6 families can never stay dead at `10^-104`.
    pub fn is_strategy_deactivated(&self, strategy_id: &str) -> bool {
        let tp = self.confirmed_hits.get(strategy_id).copied().unwrap_or(0);
        let fp = self.fp_rejections.get(strategy_id).copied().unwrap_or(0);
        let total = tp + fp;
        if total < 5 || (tp as f64 / total as f64) >= 0.60 {
            return false;
        }
        if let Some(&until_step) = self.deactivated_until_step.get(strategy_id) {
            return self.total_steps < until_step;
        }
        // Backward compatibility for legacy SQLite snapshots without `deactivated_until_step`:
        // if discounted pulls have decayed away (< 1e-3), reactivate immediately; otherwise respect L9 pause.
        if let Some(arm) = self.arms.iter().find(|a| a.arm_name == strategy_id) {
            if arm.raw_pulls > 0 && arm.discounted_pulls < Self::STRATEGY_DECAY_REACTIVATION_FLOOR {
                return false;
            }
        }
        true
    }

    pub fn select_strategy(&self) -> (&'static str, f64, &'static [&'static str]) {
        let all_indices: Vec<usize> = (0..self.arms.len()).collect();
        let active_indices: Vec<usize> = all_indices
            .iter()
            .copied()
            .filter(|&i| !self.is_strategy_deactivated(&self.arms[i].arm_name))
            .collect();
        let pool: Vec<usize> = if active_indices.is_empty() {
            all_indices.clone()
        } else {
            active_indices
        };

        // 1. Explore any unpulled active strategy family first (finite deterministic score for JSON/logs)
        for &idx in &pool {
            if self.arms[idx].raw_pulls == 0 {
                let id = CANONICAL_STRATEGY_FAMILIES
                    .get(idx)
                    .map(|(s, _)| *s)
                    .unwrap_or("single_property_direct");
                return (
                    id,
                    1.0 + self.exploration_c,
                    Self::keywords_for_strategy(id),
                );
            }
        }

        let total_discounted_all: f64 = all_indices
            .iter()
            .map(|&idx| self.arms[idx].discounted_pulls)
            .sum::<f64>()
            .max(1.0);

        // 2. Enforce 15% mandatory exploration reserve (`MANDATORY_EXPLORATION_RESERVE = 0.15`, ~1/7 steps)
        // across ALL 6 canonical strategy families (`F-52a`) so even temporarily cooled families
        // receive periodic exploration probes and can accumulate fresh discounted rewards.
        let reserve_period = (1.0 / shadow_scheduler::MANDATORY_EXPLORATION_RESERVE)
            .round()
            .max(2.0) as u64;
        if (self.total_steps + 1) % reserve_period == 0 {
            if let Some(&least_idx) = all_indices.iter().min_by(|&&a, &&b| {
                self.arms[a]
                    .discounted_pulls
                    .total_cmp(&self.arms[b].discounted_pulls)
                    .then_with(|| self.arms[a].raw_pulls.cmp(&self.arms[b].raw_pulls))
            }) {
                let id = CANONICAL_STRATEGY_FAMILIES
                    .get(least_idx)
                    .map(|(s, _)| *s)
                    .unwrap_or("single_property_direct");
                let raw_sc = self.arms[least_idx].score(total_discounted_all, self.exploration_c);
                let finite_sc = if raw_sc.is_finite() {
                    raw_sc
                } else {
                    1.0 + self.exploration_c
                };
                return (id, finite_sc, Self::keywords_for_strategy(id));
            }
        }

        let total_discounted: f64 = pool
            .iter()
            .map(|&idx| self.arms[idx].discounted_pulls)
            .sum::<f64>()
            .max(1.0);

        // 3. Discounted UCB1 selection via `shadow_scheduler::DiscountedUcbArmState::score`
        let mut best_idx = pool[0];
        let mut best_sc = f64::NEG_INFINITY;
        for &idx in &pool {
            let sc = self.arms[idx].score(total_discounted, self.exploration_c);
            let finite_sc = if sc.is_finite() {
                sc
            } else {
                1.0 + self.exploration_c
            };
            if finite_sc > best_sc {
                best_sc = finite_sc;
                best_idx = idx;
            }
        }
        let id = CANONICAL_STRATEGY_FAMILIES
            .get(best_idx)
            .map(|(s, _)| *s)
            .unwrap_or("single_property_direct");
        (id, best_sc, Self::keywords_for_strategy(id))
    }

    /// Updates all 6 discounted arms using `shadow_scheduler::DiscountedUcbArmState::record_step`
    /// (`gamma = 0.95`) strictly when `record_pull == true` (excluding Class-1 timeouts/errors).
    pub fn record_outcome(
        &mut self,
        strategy_id: &str,
        reward: f64,
        record_pull: bool,
        confirmed_finding: bool,
        fp_rejected: bool,
    ) {
        if confirmed_finding {
            *self
                .confirmed_hits
                .entry(strategy_id.to_string())
                .or_insert(0) += 1;
        }
        if fp_rejected {
            *self
                .fp_rejections
                .entry(strategy_id.to_string())
                .or_insert(0) += 1;
        }
        if !record_pull || !reward.is_finite() {
            return;
        }
        if !self.arms.iter().any(|a| a.arm_name == strategy_id) {
            return;
        }
        let gamma = if self.discount_gamma.is_finite()
            && self.discount_gamma > 0.0
            && self.discount_gamma <= 1.0
        {
            self.discount_gamma
        } else {
            shadow_scheduler::DEFAULT_DISCOUNT_GAMMA
        };
        for arm in &mut self.arms {
            let selected = arm.arm_name == strategy_id;
            arm.record_step(selected, reward, gamma);
        }
        self.total_steps += 1;

        // F-52a: Bounded cooldown on FP-induced L9 precision drop; immediate reactivation on positive reward/hit.
        if confirmed_finding || (!fp_rejected && reward > 0.0) {
            self.deactivated_until_step.remove(strategy_id);
        } else if fp_rejected {
            let tp = self.confirmed_hits.get(strategy_id).copied().unwrap_or(0);
            let fp = self.fp_rejections.get(strategy_id).copied().unwrap_or(0);
            let total = tp + fp;
            if total >= 5 && (tp as f64 / total as f64) < 0.60 {
                self.deactivated_until_step.insert(
                    strategy_id.to_string(),
                    self.total_steps
                        .saturating_add(Self::STRATEGY_DEACTIVATION_COOLDOWN_STEPS),
                );
            }
        }
    }

    pub fn to_json(&self) -> serde_json::Value {
        let mut fam_map = serde_json::Map::new();
        for arm in &self.arms {
            let tp = self.confirmed_hits.get(&arm.arm_name).copied().unwrap_or(0);
            let fp = self.fp_rejections.get(&arm.arm_name).copied().unwrap_or(0);
            let until = self
                .deactivated_until_step
                .get(&arm.arm_name)
                .copied()
                .unwrap_or(0);
            let mean = if arm.discounted_pulls > 1e-6 {
                arm.discounted_reward / arm.discounted_pulls
            } else {
                0.0
            };
            fam_map.insert(
                arm.arm_name.clone(),
                serde_json::json!({
                    "raw_pulls": arm.raw_pulls,
                    "discounted_pulls": arm.discounted_pulls,
                    "discounted_reward": arm.discounted_reward,
                    "discounted_mean": mean,
                    "confirmed_hits": tp,
                    "fp_rejections": fp,
                    "deactivated_until_step": until,
                    "deactivated_l9": self.is_strategy_deactivated(&arm.arm_name)
                }),
            );
        }
        serde_json::json!({
            "total_steps": self.total_steps,
            "discount_gamma": self.discount_gamma,
            "exploration_c": self.exploration_c,
            "families": fam_map
        })
    }

    pub fn from_json(val: &serde_json::Value) -> Option<Self> {
        let obj = val.as_object()?;
        let mut sfb = Self::new();
        if let Some(ts) = obj.get("total_steps").and_then(|v| v.as_u64()) {
            sfb.total_steps = ts;
        }
        if let Some(g) = obj
            .get("discount_gamma")
            .and_then(|v| v.as_f64())
            .filter(|v| v.is_finite() && *v > 0.0 && *v <= 1.0)
        {
            sfb.discount_gamma = g;
        }
        if let Some(c) = obj
            .get("exploration_c")
            .and_then(|v| v.as_f64())
            .filter(|v| v.is_finite() && *v >= 0.0)
        {
            sfb.exploration_c = c;
        }
        if let Some(fams) = obj.get("families").and_then(|v| v.as_object()) {
            for arm in &mut sfb.arms {
                if let Some(fobj) = fams.get(&arm.arm_name).and_then(|v| v.as_object()) {
                    arm.raw_pulls = fobj.get("raw_pulls").and_then(|v| v.as_u64()).unwrap_or(0);
                    arm.discounted_pulls = fobj
                        .get("discounted_pulls")
                        .and_then(|v| v.as_f64())
                        .filter(|v| v.is_finite() && *v >= 0.0)
                        .unwrap_or(arm.raw_pulls as f64);
                    arm.discounted_reward = fobj
                        .get("discounted_reward")
                        .and_then(|v| v.as_f64())
                        .filter(|v| v.is_finite())
                        .unwrap_or(0.0);
                    if let Some(tp) = fobj.get("confirmed_hits").and_then(|v| v.as_u64()) {
                        if tp > 0 {
                            sfb.confirmed_hits.insert(arm.arm_name.clone(), tp);
                        }
                    }
                    if let Some(fp) = fobj.get("fp_rejections").and_then(|v| v.as_u64()) {
                        if fp > 0 {
                            sfb.fp_rejections.insert(arm.arm_name.clone(), fp);
                        }
                    }
                    if let Some(until) = fobj.get("deactivated_until_step").and_then(|v| v.as_u64())
                    {
                        if until > 0 {
                            let max_until = sfb
                                .total_steps
                                .saturating_add(Self::STRATEGY_DEACTIVATION_COOLDOWN_STEPS);
                            sfb.deactivated_until_step
                                .insert(arm.arm_name.clone(), until.min(max_until));
                        }
                    }
                }
            }
        }
        Some(sfb)
    }
}

/// UCB1 Multi-Armed Bandit Scheduler for framework budget allocation.
///
/// Selection rule:
/// a_t = argmax_{a in A} ( hat{mu}_a + c * sqrt(ln(t) / N_a(t)) )
/// with mandatory 15% exploration reserve ($\epsilon_{\text{explore}} = 0.15$).
#[derive(Debug, Clone, Serialize)]
pub struct Ucb1Bandit {
    pub total_steps: u64,
    pub exploration_c: f64,
    #[serde(serialize_with = "serialize_reserve_ratio")]
    pub exploration_reserve_ratio: f64,
    pub reserve_pulls: u64,
    pub arms: HashMap<ToolArm, ArmStats>,
    #[serde(default = "default_discount")]
    pub discount_factor: f64,
    #[serde(default)]
    pub cognee_penalty_offset: HashMap<ToolArm, f64>,
    #[serde(default)]
    pub unavailable_arms: HashSet<ToolArm>,
    #[serde(default)]
    pub adapter_health: crate::bandit_policy::AdapterHealthRegistry,
    #[serde(default)]
    pub target_coverage_high_water: HashMap<String, u64>,
    #[serde(default)]
    pub strategy_family_bandit: StrategyFamilyBandit,
    selection_tracking: SelectionTracking,
}

fn default_discount() -> f64 {
    CANONICAL_UCB_GAMMA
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
            #[serde(default = "default_discount")]
            discount_factor: f64,
            #[serde(default)]
            cognee_penalty_offset: HashMap<ToolArm, f64>,
            #[serde(default)]
            unavailable_arms: HashSet<ToolArm>,
            #[serde(default)]
            adapter_health: crate::bandit_policy::AdapterHealthRegistry,
            #[serde(default)]
            target_coverage_high_water: HashMap<String, u64>,
            #[serde(default)]
            strategy_family_bandit: StrategyFamilyBandit,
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
            discount_factor: snapshot.discount_factor,
            cognee_penalty_offset: snapshot.cognee_penalty_offset,
            unavailable_arms: snapshot.unavailable_arms,
            adapter_health: snapshot.adapter_health,
            target_coverage_high_water: snapshot.target_coverage_high_water,
            strategy_family_bandit: snapshot.strategy_family_bandit,
            selection_tracking: SelectionTracking(Mutex::new(tracking)),
        })
    }
}

impl Default for Ucb1Bandit {
    fn default() -> Self {
        Self::new(std::f64::consts::SQRT_2)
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
            discount_factor: default_discount(),
            cognee_penalty_offset: HashMap::new(),
            unavailable_arms: HashSet::new(),
            adapter_health: crate::bandit_policy::AdapterHealthRegistry::default(),
            target_coverage_high_water: HashMap::new(),
            strategy_family_bandit: StrategyFamilyBandit::new(),
            selection_tracking: SelectionTracking::default(),
        }
    }

    /// Masks an unavailable tool arm (e.g. `Certora_cvlm` returning `ToolUnavailable` / exit=127)
    /// so it stops consuming exploration reserve pulls or UCB1 selections.
    pub fn mark_arm_unavailable(&mut self, arm: ToolArm) {
        self.unavailable_arms.insert(arm);
        let _ = self.cancel_pending_selections(arm);
    }

    /// Re-enables a previously masked tool arm.
    pub fn mark_arm_available(&mut self, arm: ToolArm) {
        self.unavailable_arms.remove(&arm);
    }

    /// Returns true if the arm is currently masked as unavailable.
    pub fn is_arm_unavailable(&self, arm: ToolArm) -> bool {
        self.unavailable_arms.contains(&arm)
    }

    fn available_arms(&self) -> Vec<ToolArm> {
        let avail: Vec<ToolArm> = ToolArm::all_arms()
            .iter()
            .copied()
            .filter(|a| !self.unavailable_arms.contains(a))
            .collect();
        if avail.is_empty() {
            ToolArm::all_arms().to_vec()
        } else {
            avail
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

    /// Inspects the next selection without recording it.
    pub fn peek_arm_with_reason(&self) -> (ToolArm, bool) {
        let tracking = self.lock_for_selection();
        self.choose_arm_with_reason(&tracking)
    }

    fn choose_arm_with_reason(&self, tracking: &SelectionTrackingState) -> (ToolArm, bool) {
        let active_arms = self.available_arms();
        let mut pending_by_arm: HashMap<ToolArm, u64> = HashMap::new();
        let mut pending_exploration = 0u64;
        for pending in &tracking.pending {
            *pending_by_arm.entry(pending.arm).or_default() += 1;
            pending_exploration += u64::from(pending.is_exploration);
        }

        let mut least_pending_unpulled = None;
        for &arm in &active_arms {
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
            if let Some(least_pulled) = active_arms.iter().min_by_key(|&&arm| {
                self.arms
                    .get(&arm)
                    .map_or(0, |stats| stats.pulls)
                    .saturating_add(pending_by_arm.get(&arm).copied().unwrap_or(0))
            }) {
                return (*least_pulled, true);
            }
        }

        let discounted_total: f64 = active_arms
            .iter()
            .filter_map(|a| self.arms.get(a))
            .map(|s| {
                if s.discounted_pulls >= 1e-6 {
                    s.discounted_pulls.max(1.0)
                } else {
                    s.pulls as f64
                }
            })
            .sum();
        let ln_t = discounted_total.max(1.0).ln();
        let mut best_arm = active_arms[0];
        let mut highest_score = f64::NEG_INFINITY;

        for arm in &active_arms {
            if let Some(stats) = self.arms.get(arm) {
                let (n_a, mean) = Self::stable_discounted_pulls_and_mean(stats);
                let exploration_term = (self.exploration_c * (ln_t.max(0.0) / n_a).sqrt()).min(5.0);
                let penalty = self.cognee_penalty_offset.get(arm).copied().unwrap_or(0.0);
                let score = mean + exploration_term + penalty;

                if score > highest_score {
                    highest_score = score;
                    best_arm = *arm;
                }
            }
        }

        (best_arm, false)
    }

    /// Selects the optimal verification tool arm using the UCB1 formula + 15% Exploration Reserve.
    pub fn select_arm(&self) -> ToolArm {
        self.select_arm_with_reason().0
    }

    /// Records a selection and whether it was chosen for initial or reserved exploration.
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

    /// Updates arm reward and recalculates empirical mean.
    pub fn update_reward(&mut self, arm: ToolArm, reward: f64) {
        self.update_reward_with_attribution(arm, reward);
    }

    /// Updates an arm and reports whether its selection reason could be established.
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

    /// Updates exactly the recorded selection.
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
        if !reward.is_finite() {
            return;
        }
        let reward = reward.clamp(0.0, 1.0);
        let gamma = if self.discount_factor.is_finite()
            && self.discount_factor > 0.0
            && self.discount_factor <= 1.0
        {
            self.discount_factor
        } else {
            default_discount()
        };
        for stats in self.arms.values_mut() {
            if stats.discounted_pulls == 0.0 && stats.pulls > 0 {
                stats.discounted_pulls = stats.pulls as f64;
                stats.discounted_reward = stats.total_reward;
            }
            stats.discounted_pulls *= gamma;
            stats.discounted_reward *= gamma;
            if stats.discounted_pulls < 1e-9 {
                stats.discounted_pulls = 0.0;
                stats.discounted_reward = 0.0;
            }
        }

        self.total_steps += 1;
        if is_exploration {
            self.reserve_pulls += 1;
        }
        let stats = self.arms.entry(arm).or_default();
        stats.pulls += 1;
        stats.discounted_pulls += 1.0;
        stats.discounted_reward += reward;
        stats.total_reward += reward;
        stats.empirical_mean = stats.total_reward / (stats.pulls as f64);
        stats.last_selected_step = self.total_steps;

        for penalty in self.cognee_penalty_offset.values_mut() {
            *penalty *= 0.95;
            if penalty.abs() < 0.05 {
                *penalty = 0.0;
            }
        }
    }

    /// Strictly clamps delta UCB1 penalty offset to [-0.40, -0.15] per Sophia III / Cognee ECL spec,
    /// NEVER weakening (moving upward) an existing deeper negative penalty.
    pub fn penalize_arm(&mut self, arm: ToolArm, penalty: f64) {
        if penalty.is_finite() {
            let target = -penalty.abs().clamp(0.15, 0.40);
            let current = self.cognee_penalty_offset.get(&arm).copied().unwrap_or(0.0);
            let updated = if current < 0.0 {
                current.min(target).clamp(-0.40, -0.15)
            } else {
                target
            };
            self.cognee_penalty_offset.insert(arm, updated);
        }
    }

    /// Accumulates Cognee FP penalty downward clamped strictly within `[-0.40, -0.15]`.
    /// Calling `apply_cognee_fp_penalty(arm, 1)` on an arm already at `-0.40` keeps it at `-0.40`
    /// instead of overwriting upward to `-0.15`.
    pub fn apply_cognee_fp_penalty(&mut self, arm: ToolArm, fp_count: usize) {
        if fp_count > 0 {
            let current = self.cognee_penalty_offset.get(&arm).copied().unwrap_or(0.0);
            let step = 0.15 * fp_count as f64;
            let updated = (current - step).clamp(-0.40, -0.15);
            self.cognee_penalty_offset.insert(arm, updated);
        }
    }

    /// Serializes full `Ucb1Bandit` state (`pulls`, `discounted_pulls`, `empirical_mean`,
    /// `total_steps`, `reserve_pulls`, `cognee_penalty_offset`, `unavailable`) for direct
    /// persistence into `asi_arch_memory.db::strategy_bandit_state`.
    pub fn to_sqlite_state_json(&self) -> serde_json::Value {
        let mut arms_obj = serde_json::Map::new();
        for &arm in ToolArm::all_arms_with_parallax() {
            let stats = self.arms.get(&arm).cloned().unwrap_or_default();
            let penalty = self.cognee_penalty_offset.get(&arm).copied().unwrap_or(0.0);
            let unavailable = self.unavailable_arms.contains(&arm);
            arms_obj.insert(
                arm.name().to_string(),
                serde_json::json!({
                    "pulls": stats.pulls,
                    "total_reward": stats.total_reward,
                    "empirical_mean": stats.empirical_mean,
                    "last_selected_step": stats.last_selected_step,
                    "discounted_pulls": stats.discounted_pulls,
                    "discounted_reward": stats.discounted_reward,
                    "cognee_penalty_offset": penalty,
                    "unavailable": unavailable
                }),
            );
        }
        let mut pen_obj = serde_json::Map::new();
        for (&arm, &pen) in &self.cognee_penalty_offset {
            if pen.is_finite() && pen != 0.0 {
                pen_obj.insert(arm.name().to_string(), serde_json::json!(pen));
            }
        }
        let unavail_vec: Vec<String> = self
            .unavailable_arms
            .iter()
            .map(|a| a.name().to_string())
            .collect();
        serde_json::json!({
            "schema_version": 3,
            "total_steps": self.total_steps,
            "exploration_c": self.exploration_c,
            "exploration_reserve_ratio": self.exploration_reserve_ratio,
            "reserve_pulls": self.reserve_pulls,
            "discount_factor": self.discount_factor,
            "arms": arms_obj,
            "cognee_penalty_offset": pen_obj,
            "unavailable_arms": unavail_vec,
            "adapter_health": self.adapter_health.to_json(),
            "target_coverage_high_water": self.target_coverage_high_water,
            "strategy_family_bandit": self.strategy_family_bandit.to_json()
        })
    }

    /// Restores `Ucb1Bandit` directly from a persisted `strategy_bandit_state` JSON payload
    /// (backward-compatible across `schema_version: 2` and `schema_version: 3`).
    /// Returns `true` when non-empty persisted bandit state was restored.
    pub fn load_from_sqlite_state_json(&mut self, val: &serde_json::Value) -> bool {
        let Some(obj) = val.as_object() else {
            return false;
        };
        let Some(arms_map) = obj.get("arms").and_then(|v| v.as_object()) else {
            return false;
        };
        let mut restored_any = false;
        for (arm_key, raw_arm) in arms_map {
            let Some(arm) = Self::map_cognee_arm_to_tool_arm(arm_key) else {
                continue;
            };
            let Some(aobj) = raw_arm.as_object() else {
                continue;
            };
            let pulls = aobj.get("pulls").and_then(|v| v.as_u64()).unwrap_or(0);
            let total_reward = aobj
                .get("total_reward")
                .and_then(|v| v.as_f64())
                .filter(|v| v.is_finite())
                .unwrap_or(0.0);
            let empirical_mean = aobj
                .get("empirical_mean")
                .and_then(|v| v.as_f64())
                .filter(|v| v.is_finite())
                .unwrap_or_else(|| {
                    if pulls > 0 {
                        total_reward / pulls as f64
                    } else {
                        0.0
                    }
                });
            let last_selected_step = aobj
                .get("last_selected_step")
                .and_then(|v| v.as_u64())
                .unwrap_or(0);
            let discounted_pulls = aobj
                .get("discounted_pulls")
                .and_then(|v| v.as_f64())
                .filter(|v| v.is_finite() && *v >= 0.0)
                .unwrap_or(pulls as f64);
            let discounted_reward = aobj
                .get("discounted_reward")
                .and_then(|v| v.as_f64())
                .filter(|v| v.is_finite())
                .unwrap_or(empirical_mean * discounted_pulls);

            self.arms.insert(
                arm,
                ArmStats {
                    pulls,
                    total_reward,
                    empirical_mean,
                    last_selected_step,
                    discounted_pulls,
                    discounted_reward,
                },
            );
            if pulls > 0 {
                restored_any = true;
            }
            if let Some(pen) = aobj
                .get("cognee_penalty_offset")
                .and_then(|v| v.as_f64())
                .filter(|v| v.is_finite() && *v < 0.0)
            {
                self.cognee_penalty_offset
                    .insert(arm, pen.clamp(-0.40, -0.15));
                restored_any = true;
            }
            if aobj
                .get("unavailable")
                .and_then(|v| v.as_bool())
                .unwrap_or(false)
            {
                self.unavailable_arms.insert(arm);
                restored_any = true;
            }
        }
        if let Some(pen_map) = obj.get("cognee_penalty_offset").and_then(|v| v.as_object()) {
            for (arm_key, v) in pen_map {
                if let (Some(arm), Some(pen)) =
                    (Self::map_cognee_arm_to_tool_arm(arm_key), v.as_f64())
                {
                    if pen.is_finite() && pen < 0.0 {
                        self.cognee_penalty_offset
                            .insert(arm, pen.clamp(-0.40, -0.15));
                        restored_any = true;
                    }
                }
            }
        }
        if let Some(unavail_arr) = obj.get("unavailable_arms").and_then(|v| v.as_array()) {
            for item in unavail_arr {
                if let Some(arm) = item.as_str().and_then(Self::map_cognee_arm_to_tool_arm) {
                    self.unavailable_arms.insert(arm);
                    restored_any = true;
                }
            }
        }
        if let Some(health_val) = obj.get("adapter_health") {
            let loaded_health = crate::bandit_policy::AdapterHealthRegistry::from_json(health_val);
            if !loaded_health.entries.is_empty() {
                self.adapter_health = loaded_health;
                restored_any = true;
            }
        }
        if let Some(hw_map) = obj
            .get("target_coverage_high_water")
            .and_then(|v| v.as_object())
        {
            for (k, v) in hw_map {
                if let Some(edges) = v.as_u64() {
                    self.target_coverage_high_water.insert(k.clone(), edges);
                    restored_any = true;
                }
            }
        }
        if let Some(sfb_val) = obj.get("strategy_family_bandit") {
            if let Some(sfb) = StrategyFamilyBandit::from_json(sfb_val) {
                if sfb.total_steps > 0 {
                    restored_any = true;
                }
                self.strategy_family_bandit = sfb;
            }
        }
        let has_persisted_steps = obj
            .get("total_steps")
            .and_then(|v| v.as_u64())
            .is_some_and(|ts| ts > 0);
        if !restored_any && !has_persisted_steps {
            return false;
        }
        if let Some(ts) = obj.get("total_steps").and_then(|v| v.as_u64()) {
            self.total_steps = ts;
        } else {
            self.total_steps = self.arms.values().map(|s| s.pulls).sum();
        }
        // F-52b: Clamp any pre-restart stale `cooldown_until_step > total_steps + 64` back to
        // `total_steps` so healthy arms (`Movy_Concolic`, `Movy_Fuzzer`, `Sui_Move_Prover`,
        // `Z3_cvc5_SMT`) unlock immediately after daemon restarts.
        self.adapter_health.clamp_stale_cooldowns(self.total_steps);
        if let Some(rp) = obj.get("reserve_pulls").and_then(|v| v.as_u64()) {
            self.reserve_pulls = rp;
        }
        if let Some(df) = obj
            .get("discount_factor")
            .and_then(|v| v.as_f64())
            .filter(|v| v.is_finite() && *v > 0.0 && *v <= 1.0)
        {
            self.discount_factor = df;
        }
        if let Some(ec) = obj
            .get("exploration_c")
            .and_then(|v| v.as_f64())
            .filter(|v| v.is_finite() && *v >= 0.0)
        {
            self.exploration_c = ec;
        }
        if let Some(er) = obj
            .get("exploration_reserve_ratio")
            .and_then(|v| v.as_f64())
            .filter(|v| validate_reserve_ratio(*v).is_ok())
        {
            self.exploration_reserve_ratio = er;
        }
        self.selection_tracking.lock().pending.clear();
        true
    }

    /// Invalidate feedback tied to a previous package/policy without losing real pull counts.
    pub fn reset_feedback_for_new_target(&mut self) {
        self.cognee_penalty_offset.clear();
    }

    /// Canonical capability alias resolver delegating to [`canonical_capability_alias`].
    pub fn canonical_capability_alias(name: &str) -> Option<ToolArm> {
        canonical_capability_alias(name)
    }

    /// Maps historical or Cognee ECL arm labels to canonical `ToolArm` variants.
    pub fn map_cognee_arm_to_tool_arm(strategy_arm: &str) -> Option<ToolArm> {
        canonical_capability_alias(strategy_arm)
    }

    /// Returns `true` for legacy/test Cognee arm keys (`test_*`, `mock_*`, `dummy_*`) that
    /// must never pollute production UCB1 penalty offsets (`F-54`).
    pub fn is_legacy_test_arm_key(arm_key: &str) -> bool {
        let lc = arm_key.trim().to_ascii_lowercase();
        lc.is_empty()
            || lc.starts_with("test_")
            || lc.starts_with("mock_")
            || lc.starts_with("dummy_")
            || lc.contains("_test_")
            || lc.ends_with("_test")
            || lc.contains("synthetic")
    }

    /// Synchronizes real (non-`test_*`) tool-arm Cognee FP penalties from `PersistedFeedbackState`
    /// even when the bandit was already hydrated from `strategy_bandit_state` (`F-54`).
    pub fn sync_arm_penalties_from_persisted_feedback(
        &mut self,
        state: &crate::storage_router::PersistedFeedbackState,
    ) -> usize {
        let mut synced = 0usize;
        for (arm_key, &pen) in &state.arm_penalty_offsets {
            if Self::is_legacy_test_arm_key(arm_key) {
                continue;
            }
            if let Some(arm) = Self::map_cognee_arm_to_tool_arm(arm_key) {
                if pen.is_finite() && pen < 0.0 {
                    self.penalize_arm(arm, pen.abs());
                    synced += 1;
                }
            }
        }
        synced
    }

    /// Synchronizes Cognee ECL FP penalty offsets from `data/memory/cognee_feedback.json`,
    /// enforcing strict clamping to `[-0.40, -0.15]` so no active arm suffers permanent starvation
    /// and ignoring legacy `test_*` keys (`F-54`).
    pub fn sync_penalties_from_cognee_json(&mut self, path: &std::path::Path) -> usize {
        let Ok(content) = std::fs::read_to_string(path) else {
            return 0;
        };
        let Ok(val) = serde_json::from_str::<serde_json::Value>(&content) else {
            return 0;
        };

        let mut synced = 0usize;
        let mut apply_entry = |arm_str: &str, penalty_val: f64| {
            if Self::is_legacy_test_arm_key(arm_str) {
                return;
            }
            if let Some(arm) = Self::map_cognee_arm_to_tool_arm(arm_str) {
                if penalty_val.is_finite() && penalty_val != 0.0 {
                    self.penalize_arm(arm, penalty_val.abs());
                    synced += 1;
                }
            }
        };

        if let Some(arr) = val.as_array() {
            for item in arr {
                if let Some(arm_str) = item.get("strategy_arm").and_then(|s| s.as_str()) {
                    let delta = item
                        .get("cumulative_arm_penalty")
                        .or_else(|| item.get("ucb1_penalty_delta"))
                        .and_then(|v| v.as_f64())
                        .unwrap_or(-0.15);
                    apply_entry(arm_str, delta);
                }
            }
        } else if let Some(obj) = val.as_object() {
            for container_key in [
                "strategy_penalties",
                "penalties",
                "feedback",
                "entries",
                "insights",
            ] {
                if let Some(inner) = obj.get(container_key) {
                    if let Some(map) = inner.as_object() {
                        for (k, v) in map {
                            if let Some(delta) = v.as_f64() {
                                apply_entry(k, delta);
                            }
                        }
                    } else if let Some(arr) = inner.as_array() {
                        for item in arr {
                            if let Some(arm_str) = item.get("strategy_arm").and_then(|s| s.as_str())
                            {
                                let delta = item
                                    .get("cumulative_arm_penalty")
                                    .or_else(|| item.get("ucb1_penalty_delta"))
                                    .and_then(|v| v.as_f64())
                                    .unwrap_or(-0.15);
                                apply_entry(arm_str, delta);
                            }
                        }
                    }
                }
            }
            for (k, v) in obj {
                if let Some(delta) = v.as_f64() {
                    apply_entry(k, delta);
                }
            }
        }
        synced
    }

    /// Hydrates UCB1 Bandit arm pull counts, empirical means, and Cognee penalty offsets (`[-0.40, -0.15]`)
    /// from persisted `asi_arch_memory.db` (`sophia_episodes` + `cognee_telemetry_events`) and `cognee_feedback.json` (`F6`).
    /// Zero fake cold-start seeding: genuinely unpulled arms remain at `pulls == 0` so UCB1 explores honestly.
    pub fn hydrate_from_persisted_feedback(
        &mut self,
        state: &crate::storage_router::PersistedFeedbackState,
    ) -> usize {
        let mut hydrated = 0usize;
        let has_any_persisted = !state.arm_pulls_and_rewards.is_empty()
            || !state.arm_penalty_offsets.is_empty()
            || !state.target_penalty_offsets.is_empty()
            || state.sophia_episodes_loaded > 0
            || state.cognee_events_loaded > 0;
        if !has_any_persisted {
            return 0;
        }

        let was_cold_start = self.total_steps == 0;

        for (arm_key, &(pulls, total_reward)) in &state.arm_pulls_and_rewards {
            if let Some(arm) = Self::map_cognee_arm_to_tool_arm(arm_key) {
                if pulls > 0 && total_reward.is_finite() {
                    let entry = self.arms.entry(arm).or_default();
                    if was_cold_start || entry.pulls == 0 {
                        let eff_pulls = pulls.min(25);
                        let avg_rew = (total_reward / pulls as f64).clamp(0.0, 1.0);
                        let prev_pulls = entry.pulls;
                        entry.pulls = entry.pulls.max(eff_pulls);
                        entry.discounted_pulls = entry.pulls as f64;
                        entry.total_reward = avg_rew * (entry.pulls as f64);
                        entry.discounted_reward = entry.total_reward;
                        entry.empirical_mean = avg_rew;
                        if !was_cold_start {
                            self.total_steps += entry.pulls.saturating_sub(prev_pulls);
                        }
                        hydrated += 1;
                    }
                }
            }
        }

        for (arm_key, &pen) in &state.arm_penalty_offsets {
            if Self::is_legacy_test_arm_key(arm_key) {
                continue;
            }
            if let Some(arm) = Self::map_cognee_arm_to_tool_arm(arm_key) {
                if pen.is_finite() && pen < 0.0 {
                    // Cold AND warm starts must evaluate every persisted alias.
                    // `penalize_arm` keeps the deepest final negative offset,
                    // so HashMap/alias iteration order cannot select a weaker
                    // first penalty or overwrite an existing deeper one.
                    self.penalize_arm(arm, pen.abs());
                    hydrated += 1;
                }
            }
        }

        if was_cold_start {
            self.total_steps = self
                .arms
                .values()
                .map(|s| s.pulls)
                .sum::<u64>()
                .max(self.total_steps);
            if self.exploration_reserve_ratio > 0.0 && self.total_steps > 0 {
                self.reserve_pulls = self.reserve_pulls.max(
                    ((self.total_steps as f64 * self.exploration_reserve_ratio).ceil() as u64)
                        .max(1),
                );
            }
        }
        hydrated
    }

    /// Context-aware UCB1 selection (`F6`) honoring an adaptive phase/context eligibility
    /// mask (`eligible_arms`), returning a TYPED outcome: a closed mask stays closed
    /// (PKG-162 R4, 2026-12-29 - no `base_available` reopen, no panic).
    pub fn select_arm_contextual_scored_with_mask_typed(
        &self,
        defect_predicate: &str,
        has_shared_objects: bool,
        has_oracle_feed: bool,
        cpg_path_is_pool_drain: bool,
        eligible_arms: &HashSet<ToolArm>,
        catalog_prior: Option<(ToolArm, f64)>,
    ) -> ArmSelectionOutcome {
        let mut tracking = self.lock_for_selection();
        let mut pending_by_arm: HashMap<ToolArm, u64> = HashMap::new();
        let mut pending_exploration = 0u64;
        for pending in &tracking.pending {
            *pending_by_arm.entry(pending.arm).or_default() += 1;
            pending_exploration += u64::from(pending.is_exploration);
        }

        let pred = defect_predicate.to_uppercase();
        // PKG-25A: bounded, fail-closed E1 context preference from the knowledge-store
        // `recommended_bandit_arm` + `score_bonus` (invariant_synthesizer). Hard ceiling 0.15,
        // passed in pre-decayed as `1 / (1 + pulls)` over real pulls so no fake pull/reward is
        // ever fabricated here.
        let catalog_bonus = |arm: ToolArm| -> f64 {
            match catalog_prior {
                Some((prior_arm, bonus)) if prior_arm == arm && bonus.is_finite() => {
                    bonus.clamp(0.0, 0.15)
                }
                _ => 0.0,
            }
        };
        let compute_prior = |arm: ToolArm| -> f64 {
            let mut prior = 0.0;
            match arm {
                ToolArm::Z3Cvc5Smt => {
                    if pred.contains("MATH")
                        || pred.contains("OVERFLOW")
                        || pred.contains("DIV")
                        || pred.contains("ROUND")
                        || cpg_path_is_pool_drain
                    {
                        prior += 0.18;
                    }
                }
                ToolArm::SuiMoveProver => {
                    if pred.contains("MATH")
                        || pred.contains("CONSERVATION")
                        || pred.contains("INVARIANT")
                    {
                        prior += 0.16;
                    }
                }
                ToolArm::MovyFuzzer => {
                    if has_shared_objects || has_oracle_feed || cpg_path_is_pool_drain {
                        prior += 0.20;
                    }
                }
                ToolArm::MovyConcolic => {
                    if has_shared_objects || pred.contains("STATE") || pred.contains("REENTRANCY") {
                        prior += 0.16;
                    }
                }
                ToolArm::MoveScanner | ToolArm::SkryDatalog => {
                    if pred.contains("CAP_")
                        || pred.contains("ADMIN")
                        || pred.contains("WITNESS")
                        || pred.contains("TIME_")
                    {
                        prior += 0.16;
                    }
                }
                ToolArm::Knowdit => {
                    if has_shared_objects
                        || pred.contains("FLASH")
                        || pred.contains("STATE")
                        || cpg_path_is_pool_drain
                    {
                        prior += 0.17;
                    }
                }
                ToolArm::CertoraCvlm => {
                    if pred.contains("CAP_") || pred.contains("FLASH") || pred.contains("HORN") {
                        prior += 0.14;
                    }
                }
                ToolArm::RevelaDecompile => {
                    if pred.contains("UPGRADE")
                        || pred.contains("BYTECODE")
                        || pred.contains("CAP_03")
                    {
                        prior += 0.16;
                    }
                }
                ToolArm::ParallaxForkReplay => {
                    if has_oracle_feed || cpg_path_is_pool_drain {
                        prior += 0.18;
                    }
                }
                _ => {}
            }
            prior
        };

        let base_available = self.available_arms();
        let active_arms: Vec<ToolArm> = if eligible_arms.is_empty() {
            // PKG-162 R4: an empty eligibility mask stays CLOSED - typed Skip, never a
            // reopen of `base_available` and never a panic.
            return ArmSelectionOutcome::SkippedClosedEligibility {
                eligible_arms: eligible_arms.len(),
                base_available_arms: base_available.len(),
            };
        } else {
            let mut filtered: Vec<ToolArm> = base_available
                .iter()
                .copied()
                .filter(|a| eligible_arms.contains(a))
                .collect();
            if eligible_arms.contains(&ToolArm::ParallaxForkReplay)
                && !self.unavailable_arms.contains(&ToolArm::ParallaxForkReplay)
                && !filtered.contains(&ToolArm::ParallaxForkReplay)
            {
                filtered.push(ToolArm::ParallaxForkReplay);
            }
            if filtered.is_empty() {
                // PKG-162 R4: a mask that filters out every available arm stays CLOSED -
                // typed Skip instead of the historical `base_available` reopen (the R4
                // release-blocker hole that re-opened role-masked arms).
                return ArmSelectionOutcome::SkippedClosedEligibility {
                    eligible_arms: eligible_arms.len(),
                    base_available_arms: base_available.len(),
                };
            } else {
                filtered
            }
        };

        // Pick unpulled arm with minimum pending selections, breaking ties by highest contextual prior + Cognee offset.
        let mut best_unpulled: Option<(ToolArm, u64, f64)> = None;
        for &arm in &active_arms {
            if self.arms.get(&arm).map_or(true, |stats| stats.pulls == 0) {
                let pending = pending_by_arm.get(&arm).copied().unwrap_or(0);
                let pen = self.cognee_penalty_offset.get(&arm).copied().unwrap_or(0.0);
                let init_score = 1.0 + compute_prior(arm) + pen + catalog_bonus(arm);
                let better = match best_unpulled {
                    None => true,
                    Some((_, least_p, best_s)) => {
                        pending < least_p || (pending == least_p && init_score > best_s)
                    }
                };
                if better {
                    best_unpulled = Some((arm, pending, init_score));
                }
            }
        }
        if let Some((arm, _, init_score)) = best_unpulled {
            tracking.pending.push(PendingSelection {
                arm,
                is_exploration: true,
                selection_id: None,
            });
            return ArmSelectionOutcome::Selected {
                arm,
                is_exploration: true,
                score: init_score,
            };
        }

        let discounted_total: f64 = active_arms
            .iter()
            .filter_map(|a| self.arms.get(a))
            .map(|s| {
                if s.discounted_pulls >= 1e-6 {
                    s.discounted_pulls.max(1.0)
                } else {
                    s.pulls as f64
                }
            })
            .sum();
        let ln_t = discounted_total.max(1.0).ln();

        let score_for_arm = |arm: ToolArm| -> f64 {
            if let Some(stats) = self.arms.get(&arm) {
                let (n_a, mean) = Self::stable_discounted_pulls_and_mean(stats);
                let exploration_term = (self.exploration_c * (ln_t.max(0.0) / n_a).sqrt()).min(5.0);
                let penalty = self.cognee_penalty_offset.get(&arm).copied().unwrap_or(0.0);
                mean + exploration_term + penalty + compute_prior(arm) + catalog_bonus(arm)
            } else {
                0.0
            }
        };

        let next_step = self.total_steps as f64 + tracking.pending.len() as f64 + 1.0;
        let reserved = self.reserve_pulls as f64 + pending_exploration as f64;
        if reserved < self.exploration_reserve_ratio * next_step {
            if let Some(&least_pulled) = active_arms.iter().min_by_key(|&&arm| {
                self.arms
                    .get(&arm)
                    .map_or(0, |stats| stats.pulls)
                    .saturating_add(pending_by_arm.get(&arm).copied().unwrap_or(0))
            }) {
                let score = score_for_arm(least_pulled);
                tracking.pending.push(PendingSelection {
                    arm: least_pulled,
                    is_exploration: true,
                    selection_id: None,
                });
                return ArmSelectionOutcome::Selected {
                    arm: least_pulled,
                    is_exploration: true,
                    score,
                };
            }
        }

        let mut best_arm = active_arms[0];
        let mut highest_score = f64::NEG_INFINITY;

        for arm in &active_arms {
            let score = score_for_arm(*arm);
            if score > highest_score {
                highest_score = score;
                best_arm = *arm;
            }
        }

        tracking.pending.push(PendingSelection {
            arm: best_arm,
            is_exploration: false,
            selection_id: None,
        });
        ArmSelectionOutcome::Selected {
            arm: best_arm,
            is_exploration: false,
            score: highest_score,
        }
    }

    /// Context-aware UCB1 selection with an explicit eligibility mask - legacy tuple API.
    ///
    /// PKG-162 R4 (2026-12-29): the production controller dispatch now uses
    /// [`Self::select_arm_contextual_scored_with_mask_typed`], which keeps a closed
    /// eligibility mask CLOSED. This tuple API is pinned by existing integration tests
    /// (`pkg92`, `v14`, `c06`) and therefore keeps the historical reopen of
    /// `base_available` for compatibility only - it is no longer on the production
    /// dispatch path. If even `base_available` is empty (every canonical arm marked
    /// unavailable), it fails loudly instead of fabricating an arm.
    pub fn select_arm_contextual_scored_with_mask(
        &self,
        defect_predicate: &str,
        has_shared_objects: bool,
        has_oracle_feed: bool,
        cpg_path_is_pool_drain: bool,
        eligible_arms: &HashSet<ToolArm>,
        catalog_prior: Option<(ToolArm, f64)>,
    ) -> (ToolArm, bool, f64) {
        match self.select_arm_contextual_scored_with_mask_typed(
            defect_predicate,
            has_shared_objects,
            has_oracle_feed,
            cpg_path_is_pool_drain,
            eligible_arms,
            catalog_prior,
        ) {
            ArmSelectionOutcome::Selected {
                arm,
                is_exploration,
                score,
            } => (arm, is_exploration, score),
            ArmSelectionOutcome::SkippedClosedEligibility { .. } => {
                // Legacy-compat reopen - NOT the production path anymore (PKG-162 R4).
                let reopened: HashSet<ToolArm> = self.available_arms().into_iter().collect();
                match self.select_arm_contextual_scored_with_mask_typed(
                    defect_predicate,
                    has_shared_objects,
                    has_oracle_feed,
                    cpg_path_is_pool_drain,
                    &reopened,
                    catalog_prior,
                ) {
                    ArmSelectionOutcome::Selected {
                        arm,
                        is_exploration,
                        score,
                    } => (arm, is_exploration, score),
                    ArmSelectionOutcome::SkippedClosedEligibility { .. } => {
                        panic!(
                            "legacy tuple selection API: no tool arm is available at all \
                             (every canonical arm is marked unavailable)"
                        );
                    }
                }
            }
        }
    }

    /// Numerically stable `(n_eff, mean)` for Discounted UCB1 (`PKG-92` B2 fix):
    /// prevents `discounted_pulls` underflow (`~1e-18`) across repeated `record_pull=false`
    /// timeouts from exploding `sqrt(ln(t) / n_a)` to `3.56e9`.
    pub fn stable_discounted_pulls_and_mean(stats: &ArmStats) -> (f64, f64) {
        if stats.discounted_pulls.is_finite() && stats.discounted_pulls >= 1e-6 {
            let mean = if stats.discounted_reward.is_finite() {
                (stats.discounted_reward / stats.discounted_pulls).clamp(0.0, 1.0)
            } else {
                stats.empirical_mean.clamp(0.0, 1.0)
            };
            (stats.discounted_pulls.max(1.0), mean)
        } else {
            let n_a = (stats.pulls.max(1)) as f64;
            let mean = if stats.empirical_mean.is_finite() {
                stats.empirical_mean.clamp(0.0, 1.0)
            } else {
                0.0
            };
            (n_a, mean)
        }
    }

    /// Computes the actual discounted UCB1 exploration bonus `c * sqrt(ln(N_total) / N_arm)`
    /// for telemetry reporting (never a hardcoded `0.15`/`0.05` constant, capped `<= 5.0`).
    pub fn compute_exploration_bonus(&self, arm: ToolArm) -> f64 {
        let active_arms: Vec<ToolArm> = ToolArm::all_arms_with_parallax()
            .iter()
            .copied()
            .filter(|a| !self.unavailable_arms.contains(a))
            .collect();
        let discounted_total: f64 = active_arms
            .iter()
            .filter_map(|a| self.arms.get(a))
            .map(|s| {
                if s.discounted_pulls >= 1e-6 {
                    s.discounted_pulls.max(1.0)
                } else {
                    s.pulls as f64
                }
            })
            .sum::<f64>()
            .max(1.0);
        let Some(stats) = self.arms.get(&arm) else {
            return self.exploration_c.min(5.0);
        };
        if stats.pulls == 0 && stats.discounted_pulls < 1e-6 {
            return self.exploration_c.min(5.0);
        }
        let (arm_pulls, _) = Self::stable_discounted_pulls_and_mean(stats);
        let bonus =
            (self.exploration_c * (discounted_total.ln().max(0.0) / arm_pulls).sqrt()).min(5.0);
        if bonus.is_finite() {
            bonus
        } else {
            0.0
        }
    }

    /// Context-aware UCB1 selection returning `(selected_arm, is_exploration, exact_ucb1_contextual_score)` (`F6`).
    pub fn select_arm_contextual_scored(
        &self,
        defect_predicate: &str,
        has_shared_objects: bool,
        has_oracle_feed: bool,
        cpg_path_is_pool_drain: bool,
    ) -> (ToolArm, bool, f64) {
        let all_available: HashSet<ToolArm> = self.available_arms().into_iter().collect();
        self.select_arm_contextual_scored_with_mask(
            defect_predicate,
            has_shared_objects,
            has_oracle_feed,
            cpg_path_is_pool_drain,
            &all_available,
            None,
        )
    }

    /// Context-aware UCB1 selection combining discounted empirical reward, exploration bonus,
    /// Cognee penalty offset (`[-0.40, -0.15]`), and bounded CPG / defect-family priors.
    pub fn select_arm_contextual(
        &self,
        defect_predicate: &str,
        has_shared_objects: bool,
        has_oracle_feed: bool,
        cpg_path_is_pool_drain: bool,
    ) -> (ToolArm, bool) {
        let (arm, is_exp, _) = self.select_arm_contextual_scored(
            defect_predicate,
            has_shared_objects,
            has_oracle_feed,
            cpg_path_is_pool_drain,
        );
        (arm, is_exp)
    }
}

/// Canonical mapping from historical capability, Cognee ECL arm labels, or legacy tool names
/// onto execution [`ToolArm`] variants.
///
/// # Zero-Belobog Doctrine
/// Under the Zero-Belobog doctrine, "belobog" is strictly a historical capability alias;
/// its concolic execution capability lives in Movy (`MovyConcolic`). Belobog must NEVER
/// count as an independent witness family for E2 and must NEVER earn witness credit.
/// Scheduling a 'belobog' request aliases to `ToolArm::MovyConcolic` for execution, but
/// all resulting witnesses and telemetry MUST be attributed to the Movy family (`fuzzer`),
/// never to Belobog.
pub fn canonical_capability_alias(name: &str) -> Option<ToolArm> {
    let lower = name.trim().to_lowercase();
    if lower.is_empty() || lower == "none" || lower == "unknown" {
        return None;
    }
    if lower.contains("belobog") || lower.contains("concolic") || lower.contains("treetracer") {
        return Some(ToolArm::MovyConcolic);
    }
    if lower.contains("movy") || lower.contains("fuzz") {
        return Some(ToolArm::MovyFuzzer);
    }
    if lower.contains("prover") || lower.contains("boogie") || lower.contains("msl") {
        return Some(ToolArm::SuiMoveProver);
    }
    if lower.contains("certora") || lower.contains("cvlm") || lower.contains("horn") {
        return Some(ToolArm::CertoraCvlm);
    }
    if lower.contains("z3") || lower.contains("cvc5") || lower.contains("smt") {
        return Some(ToolArm::Z3Cvc5Smt);
    }
    if lower.contains("revela") || lower.contains("decompil") {
        return Some(ToolArm::RevelaDecompile);
    }
    if lower.contains("movescanner") || lower.contains("move_scanner") || lower.contains("edss") {
        return Some(ToolArm::MoveScanner);
    }
    if lower.contains("skry")
        || lower.contains("datalog")
        || lower.contains("tree_sitter")
        || lower.contains("treesitter")
    {
        return Some(ToolArm::SkryDatalog);
    }
    if lower.contains("knowdit") || lower.contains("suffix") || lower.contains("ityfuzz") {
        return Some(ToolArm::Knowdit);
    }
    if lower.contains("parallax") || lower.contains("fork") {
        return Some(ToolArm::ParallaxForkReplay);
    }
    if lower.contains("cetus") || lower.contains("shlw") || lower.contains("arith-03") {
        return Some(ToolArm::Z3Cvc5Smt);
    }
    if lower.contains("cap-01") || lower.contains("capability") {
        return Some(ToolArm::SuiMoveProver);
    }
    if lower.contains("econ-11") || lower.contains("hp-02") || lower.contains("dust") {
        return Some(ToolArm::MovyConcolic);
    }
    None
}

/// Zero-mock measured reward computation for bandit feedback clamped to [0.0, 1.0].
pub fn compute_measured_reward(
    coverage_delta_bps: u32,
    smt_ig_bits: f64,
    has_orthogonal_witness: bool,
    duration_ms: u64,
    budget_ms: u64,
    fp_penalty: f64,
) -> f64 {
    let cov = 0.35 * (coverage_delta_bps as f64 / 10_000.0).min(1.0);
    let smt = 0.25 * (smt_ig_bits / 64.0).min(1.0);
    let wit = if has_orthogonal_witness { 0.30 } else { 0.0 };
    let dur = 0.10 * (duration_ms as f64 / budget_ms.max(1) as f64).min(1.0);
    let pen = fp_penalty.max(0.0);
    let score = cov + smt + wit - dur - pen;
    score.clamp(0.0, 1.0)
}

/// V13 Grounded Execution Reward: strictly separates tool exit=0 from security evidence.
///
/// MUST return `0.0` (NO `0.05` floor, NO `+0.25` for exit=0 without witness, NO `+0.35` for skipped Z3!)
/// whenever ANY of the following holds:
/// - `execution_status != "Completed"` (e.g. `"Timeout"`, `"Failed"`, `"ToolUnavailable"`, `"TargetUnavailable"`, `"Error"`)
/// - `formal_verdict` is `"NotApplicable"`, `"ToolError"`, `"Error"`, `"Unavailable"`, `"Timeout"`, or `"Mock"`
/// - `spec_provenance` contains `"UNGROUNDED"`, `"MOCK"`, `"TEMPLATE"`, `"SYNTHETIC"`, or `"CALIBRATION"`
/// - `exit_code != 0`, EXCEPT formal prover `CounterexampleFound` with `exit_code == 1`,
///   `execution_status == "Completed"`, `witness_present == true`, and grounded prover spec provenance
///   (e.g. `"TARGET_BOUND_COMPANION_SPEC"`, `"BYTECODE_GROUNDED_SMT2"`, `"MODEL_SPEC_BOUND_TO_TARGET_DIGEST"`,
///   `"FORMAL_PROVER_SPEC"`, `"CERTORA_CVLM_SPEC"` — never ungrounded or mock)
/// - `!witness_present` (including all filter drops where findings are rejected or withheld)
pub fn compute_grounded_execution_reward(
    execution_status: &str,
    exit_code: i32,
    formal_verdict: &str,
    spec_provenance: &str,
    witness_present: bool,
    coverage_delta_bps: u32,
    smt_ig_bits: f64,
    duration_ms: u64,
    budget_ms: u64,
    fp_penalty: f64,
) -> f64 {
    let es = execution_status.trim();
    let es_lower = es.to_ascii_lowercase();
    let fv = formal_verdict.trim();
    let fv_lower = fv.to_ascii_lowercase();
    let sp = spec_provenance.trim();
    let sp_lower = sp.to_ascii_lowercase();

    let is_ungrounded_or_mock = sp_lower.contains("ungrounded")
        || sp_lower.contains("mock")
        || sp_lower.contains("template")
        || sp_lower.contains("synthetic")
        || sp_lower.contains("calibration");

    let is_timeout_or_error_or_unavailable = !es.eq_ignore_ascii_case("Completed")
        || es_lower.contains("timeout")
        || es_lower.contains("error")
        || es_lower.contains("unavailable")
        || es_lower.contains("failed")
        || fv_lower.contains("notapplicable")
        || fv_lower.contains("not_applicable")
        || fv_lower.contains("error")
        || fv_lower.contains("unavailable")
        || fv_lower.contains("timeout")
        || fv_lower.contains("mock");

    let formal_prover_counterexample_exit = exit_code == 1
        && fv.eq_ignore_ascii_case("CounterexampleFound")
        && !is_ungrounded_or_mock
        && (sp.eq_ignore_ascii_case("TARGET_BOUND_COMPANION_SPEC")
            || sp.eq_ignore_ascii_case("BYTECODE_GROUNDED_SMT2")
            || sp.eq_ignore_ascii_case("MODEL_SPEC_BOUND_TO_TARGET_DIGEST")
            || sp.eq_ignore_ascii_case("FORMAL_PROVER_SPEC")
            || sp.eq_ignore_ascii_case("CERTORA_CVLM_SPEC"));

    if is_timeout_or_error_or_unavailable
        || is_ungrounded_or_mock
        || (exit_code != 0 && !formal_prover_counterexample_exit)
        || !witness_present
    {
        return 0.0;
    }
    compute_measured_reward(
        coverage_delta_bps,
        smt_ig_bits,
        true,
        duration_ms,
        budget_ms,
        fp_penalty,
    )
    .clamp(0.0, 1.0)
}

/// Structured BI telemetry row directly serializable to BigQuery `ucb1_bandit_arm_bi_telemetry`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Ucb1BiTelemetryRow {
    pub run_id: String,
    pub source_revision: String,
    pub mission_id: String,
    pub d1_protocol: String,
    pub d2_triplet: String,
    pub arm_name: String,
    pub discounted_pulls: f64,
    pub empirical_mean: f64,
    pub exploration_bonus: f64,
    pub cognee_penalty: f64,
    pub ucb_score: f64,
    pub measured_reward: f64,
    pub coverage_delta_bps: u32,
    pub witness_status: String,
    pub duration_ms: u64,
    pub timestamp_utc: String,
    /// PKG-165 T1 (UCB1 BI writer closure): real-execution binding fields.
    /// A row is BI-valid only when it describes a really executed
    /// framework/Movy run: an explicit execution generation, the executed
    /// target's package digest, a real-execution flag and (when available)
    /// the real process exit code. `#[serde(default)]` keeps legacy lines
    /// deserializable; they parse as unbound rows and are rejected by
    /// `validate_real_execution_binding` - never silently treated as real
    /// pulls.
    #[serde(default)]
    pub generation: u32,
    #[serde(default)]
    pub package_digest: String,
    #[serde(default)]
    pub real_execution: bool,
    #[serde(default)]
    pub exit_code: Option<i32>,
}

impl Ucb1BiTelemetryRow {
    pub fn append_bi_telemetry_jsonl(&self, path: &std::path::Path) -> std::io::Result<()> {
        use std::io::Write;
        if let Some(parent) = path.parent() {
            std::fs::create_dir_all(parent)?;
        }
        let mut file = std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(path)?;
        let line = serde_json::to_string(self)
            .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?;
        writeln!(file, "{}", line)?;
        file.flush()?;
        Ok(())
    }

    /// PKG-165 T1: fail-closed validation that this row describes a really
    /// executed framework/Movy run with a real outcome, an explicit
    /// generation and the executed target's package digest. Synthetic
    /// pulls/rewards (dry-run dispatch, never-spawned arms, unbound identity,
    /// non-finite reward) are rejected with an explicit error and never reach
    /// the BI telemetry file.
    pub fn validate_real_execution_binding(&self) -> Result<(), String> {
        if !self.real_execution {
            return Err(format!(
                "ucb1 bi telemetry row for arm {} is not marked as a real execution (no synthetic pulls/rewards)",
                self.arm_name
            ));
        }
        if self.generation == 0 {
            return Err(format!(
                "ucb1 bi telemetry row for arm {} has no generation binding (generation 0)",
                self.arm_name
            ));
        }
        if self.package_digest.trim().is_empty() {
            return Err(format!(
                "ucb1 bi telemetry row for arm {} has no package digest binding",
                self.arm_name
            ));
        }
        if !self.measured_reward.is_finite() {
            return Err(format!(
                "ucb1 bi telemetry row for arm {} carries a non-finite measured reward",
                self.arm_name
            ));
        }
        Ok(())
    }

    /// PKG-165 T1: checked append - validates the real-execution binding
    /// FIRST (fail-closed, no partial write) and only then appends the row.
    /// Every failure surfaces as an explicit error string.
    pub fn append_bi_telemetry_jsonl_checked(
        &self,
        path: &std::path::Path,
    ) -> Result<(), String> {
        self.validate_real_execution_binding()?;
        self.append_bi_telemetry_jsonl(path)
            .map_err(|error| format!("append ucb1 bi telemetry {}: {}", path.display(), error))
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
    #[serde(default)]
    pub has_prior_observation: bool,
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
            has_prior_observation: false,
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
            has_prior_observation: false,
        }
    }

    /// Records an execution step. Returns whether the breaker was tripped.
    pub fn record_step(
        &mut self,
        tool: ToolArm,
        current_drift: f64,
        error_signature: Option<String>,
    ) -> CircuitBreakerStatus {
        let is_abort = error_signature
            .as_deref()
            .map(|s| s.to_uppercase().contains("ABORT"))
            .unwrap_or(false);
        let comparable = self.has_prior_observation && self.active_tool == Some(tool);
        self.active_tool = Some(tool);

        let delta_drift = (current_drift - self.last_drift_metric).abs();
        let same_error = match (&self.last_error_signature, &error_signature) {
            (Some(last), Some(curr)) => last == curr,
            (None, Some(_)) => false,
            _ => false,
        };

        if comparable && (delta_drift < self.drift_epsilon || same_error) {
            self.consecutive_stagnant_steps += 1;
        } else {
            self.consecutive_stagnant_steps = 1;
            self.status = CircuitBreakerStatus::Normal;
        }

        self.has_prior_observation = true;
        self.last_drift_metric = current_drift;
        self.last_error_signature = error_signature;

        if comparable && self.consecutive_stagnant_steps >= self.max_stagnant_iterations {
            self.status = CircuitBreakerStatus::Tripped;
        } else if comparable && (self.consecutive_stagnant_steps > 1 || is_abort) {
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
        self.has_prior_observation = false;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_map_cognee_arm_to_tool_arm_zero_belobog() {
        assert_eq!(
            canonical_capability_alias("belobog"),
            Some(ToolArm::MovyConcolic)
        );
        assert_eq!(
            canonical_capability_alias("belobog_concolic"),
            Some(ToolArm::MovyConcolic)
        );
        assert_eq!(
            ToolArm::canonical_capability_alias("treetracer"),
            Some(ToolArm::MovyConcolic)
        );
        assert_eq!(
            canonical_capability_alias("Knowdit_Semantics"),
            Some(ToolArm::Knowdit)
        );
        assert_eq!(
            canonical_capability_alias("knowdit"),
            Some(ToolArm::Knowdit)
        );
        assert_eq!(
            Ucb1Bandit::map_cognee_arm_to_tool_arm("belobog_concolic"),
            Some(ToolArm::MovyConcolic)
        );
        assert_eq!(
            Ucb1Bandit::map_cognee_arm_to_tool_arm("Movy_Fuzzer"),
            Some(ToolArm::MovyFuzzer)
        );
        assert_eq!(
            Ucb1Bandit::map_cognee_arm_to_tool_arm("Z3_cvc5_SMT"),
            Some(ToolArm::Z3Cvc5Smt)
        );
        assert_eq!(
            Ucb1Bandit::map_cognee_arm_to_tool_arm("MoveScanner_Templates"),
            Some(ToolArm::MoveScanner)
        );
        assert_eq!(
            Ucb1Bandit::map_cognee_arm_to_tool_arm("Skry_Datalog_CPG"),
            Some(ToolArm::SkryDatalog)
        );
    }

    #[test]
    fn test_pkg74_ucb_grounded_reward_zero_on_all_disqualified_outcomes() {
        // 1. Timeout
        let r_timeout = compute_grounded_execution_reward(
            "Timeout",
            124,
            "Timeout",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        );
        assert_eq!(
            r_timeout, 0.0,
            "Timeout status must yield exactly 0.0 reward"
        );

        // 2. Error (ToolError or exit != 0)
        let r_err1 = compute_grounded_execution_reward(
            "Completed",
            0,
            "ToolError",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        );
        assert_eq!(
            r_err1, 0.0,
            "ToolError verdict must yield exactly 0.0 reward"
        );

        let r_err2 = compute_grounded_execution_reward(
            "Failed",
            2,
            "Error",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        );
        assert_eq!(r_err2, 0.0, "Failed status must yield exactly 0.0 reward");

        // 3. Unavailable (ToolUnavailable, TargetUnavailable)
        let r_unavail1 = compute_grounded_execution_reward(
            "ToolUnavailable",
            127,
            "Unavailable",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        );
        assert_eq!(
            r_unavail1, 0.0,
            "ToolUnavailable must yield exactly 0.0 reward"
        );

        let r_unavail2 = compute_grounded_execution_reward(
            "Completed",
            0,
            "TargetUnavailable",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        );
        assert_eq!(
            r_unavail2, 0.0,
            "TargetUnavailable verdict must yield exactly 0.0 reward"
        );

        // 4. NotApplicable
        let r_na = compute_grounded_execution_reward(
            "Completed",
            0,
            "NotApplicable",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        );
        assert_eq!(
            r_na, 0.0,
            "NotApplicable verdict must yield exactly 0.0 reward"
        );

        // 5. Mock
        let r_mock1 = compute_grounded_execution_reward(
            "Completed",
            0,
            "Verified",
            "MOCK_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        );
        assert_eq!(
            r_mock1, 0.0,
            "MOCK_SPEC provenance must yield exactly 0.0 reward"
        );

        let r_mock2 = compute_grounded_execution_reward(
            "Completed",
            0,
            "Mock",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        );
        assert_eq!(r_mock2, 0.0, "Mock verdict must yield exactly 0.0 reward");

        // 6. Ungrounded
        let r_ungrounded = compute_grounded_execution_reward(
            "Completed",
            0,
            "Verified",
            "MODEL_TEMPLATE_UNGROUNDED",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        );
        assert_eq!(
            r_ungrounded, 0.0,
            "Ungrounded provenance must yield exactly 0.0 reward"
        );

        // 7. Filter drop (witness_present == false)
        let r_drop = compute_grounded_execution_reward(
            "Completed",
            0,
            "Verified",
            "TARGET_BOUND_COMPANION_SPEC",
            false,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        );
        assert_eq!(
            r_drop, 0.0,
            "Filter drop (witness_present=false) must yield exactly 0.0 reward"
        );

        // 8. Grounded valid run with witness present -> strictly positive reward
        let r_valid = compute_grounded_execution_reward(
            "Completed",
            0,
            "Verified",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            5000,
            32.0,
            1000,
            60_000,
            0.0,
        );
        assert!(
            r_valid > 0.0,
            "Grounded execution with witness must yield positive reward, got {}",
            r_valid
        );
    }

    #[test]
    fn test_pkg74_record_reward_clamps_negative_and_excessive() {
        let mut bandit = Ucb1Bandit::default();
        let arm = ToolArm::MovyFuzzer;
        bandit.update_reward(arm, -0.5);
        assert_eq!(bandit.arms[&arm].total_reward, 0.0);
        assert_eq!(bandit.arms[&arm].empirical_mean, 0.0);

        bandit.update_reward(arm, 1.5);
        assert_eq!(bandit.arms[&arm].total_reward, 1.0);
        assert_eq!(bandit.arms[&arm].empirical_mean, 0.5);
    }

    #[test]
    fn test_sync_penalties_from_cognee_json_and_contextual_prior() {
        let mut bandit = Ucb1Bandit::default();
        for _ in ToolArm::all_arms() {
            let arm = bandit.select_arm();
            bandit.update_reward(arm, 0.70);
        }

        let tmp = std::env::temp_dir().join("test_cognee_sync_v116.json");
        let payload = serde_json::json!([
            {"strategy_arm": "Certora_cvlm", "cumulative_arm_penalty": -0.99},
            {"strategy_arm": "belobog_legacy", "ucb1_penalty_delta": -0.02}
        ]);
        std::fs::write(&tmp, payload.to_string()).unwrap();

        let count = bandit.sync_penalties_from_cognee_json(&tmp);
        let _ = std::fs::remove_file(&tmp);
        assert_eq!(count, 2);
        assert_eq!(bandit.cognee_penalty_offset[&ToolArm::CertoraCvlm], -0.40);
        assert_eq!(bandit.cognee_penalty_offset[&ToolArm::MovyConcolic], -0.15);

        let (math_arm, _) =
            bandit.select_arm_contextual("MATH_01_OVERFLOW_SHLW", false, false, true);
        assert!(matches!(
            math_arm,
            ToolArm::Z3Cvc5Smt
                | ToolArm::MovyFuzzer
                | ToolArm::SuiMoveProver
                | ToolArm::CertoraCvlm
        ));
    }

    #[test]
    fn test_hydrate_from_persisted_feedback_shifts_contextual_arm_selection() {
        let mut bandit_pre = Ucb1Bandit::default();
        let mut fb_pre = crate::storage_router::PersistedFeedbackState::default();
        fb_pre.sophia_episodes_loaded = 1;
        bandit_pre.hydrate_from_persisted_feedback(&fb_pre);

        let (arm_t, _, score_t) =
            bandit_pre.select_arm_contextual_scored("MATH_01_OVERFLOW_SHLW", true, true, true);
        assert_eq!(arm_t, ToolArm::MovyFuzzer);

        let mut bandit_post = Ucb1Bandit::default();
        let mut fb_post = fb_pre.clone();
        fb_post
            .arm_penalty_offsets
            .insert("Movy_Fuzzer".to_string(), -0.35);
        bandit_post.hydrate_from_persisted_feedback(&fb_post);
        let (arm_t1, _, score_t1) =
            bandit_post.select_arm_contextual_scored("MATH_01_OVERFLOW_SHLW", true, true, true);
        assert_ne!(
            arm_t1, arm_t,
            "Persisted negative feedback on Movy_Fuzzer must shift contextual arm selection to the next highest-scoring arm"
        );
        assert!(
            (score_t - score_t1).abs() > 1e-6,
            "Contextual score must reflect persisted feedback state"
        );
    }

    #[test]
    fn test_contextual_scored_records_reserve_and_exits_round_robin() {
        let mut bandit = Ucb1Bandit::default();
        let mut non_exploration_count = 0usize;
        for step in 1..=60 {
            let (arm, is_exp, score) =
                bandit.select_arm_contextual_scored("MATH_01_OVERFLOW_SHLW", true, true, true);
            assert!(score.is_finite());
            if !is_exp {
                non_exploration_count += 1;
            }
            let reward = if arm == ToolArm::Z3Cvc5Smt {
                0.95
            } else {
                0.30
            };
            bandit.update_reward(arm, reward);
            assert_eq!(bandit.total_steps, step as u64);
            assert!(bandit.reserve_pulls * 20 >= (step as u64) * 3);
        }
        assert!(
            non_exploration_count > 30,
            "Contextual selection must exit initial round-robin into UCB1 exploitation, got {} non-exploration steps",
            non_exploration_count
        );
    }

    #[test]
    fn test_hydrate_does_not_overwrite_runtime_updates_or_empty_reserve() {
        let mut bandit = Ucb1Bandit::default();
        let empty_fb = crate::storage_router::PersistedFeedbackState::default();
        assert_eq!(bandit.hydrate_from_persisted_feedback(&empty_fb), 0);
        assert_eq!(bandit.total_steps, 0);
        assert_eq!(bandit.reserve_pulls, 0);

        // Perform runtime updates
        for _ in 0..9 {
            let (arm, _) = bandit.select_arm_with_reason();
            bandit.update_reward(arm, 0.85);
        }
        let runtime_pulls_before = bandit.arms[&ToolArm::MovyFuzzer].pulls;
        let runtime_reward_before = bandit.arms[&ToolArm::MovyFuzzer].total_reward;
        let reserve_before = bandit.reserve_pulls;

        let mut persisted = crate::storage_router::PersistedFeedbackState::default();
        persisted
            .arm_pulls_and_rewards
            .insert("Movy_Fuzzer".to_string(), (20, 4.0));
        bandit.hydrate_from_persisted_feedback(&persisted);

        assert_eq!(
            bandit.arms[&ToolArm::MovyFuzzer].pulls,
            runtime_pulls_before
        );
        assert!(
            (bandit.arms[&ToolArm::MovyFuzzer].total_reward - runtime_reward_before).abs() < 1e-9
        );
        assert_eq!(bandit.reserve_pulls, reserve_before);
    }

    #[test]
    fn test_ucb1_bandit_default_discount_is_0_95() {
        let bandit = Ucb1Bandit::default();
        assert!(
            (bandit.discount_factor - 0.95).abs() < 1e-12,
            "Ucb1Bandit default discount_factor must be 0.95 (PKG-04 / F-11)"
        );
    }
}
