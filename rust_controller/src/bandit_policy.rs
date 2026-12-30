//! §12.6 Differentiated Bandit Reward Policy, `AdapterHealthRegistry`, and
//! Adaptive Context/Phase Eligibility Gating.
//!
//! Enforces strict separation between:
//! - `CrashPanic`: Rust process panic (`exit_code == 101`) -> `0.0` reward,
//!   `should_record_pull = false`; repeated consecutive panics permanently mask the arm until
//!   an explicit successful probe resets its health.
//! - Class 1 (`TechnicalErrorOrTimeout`): `0.0` reward, `should_record_pull = false`
//!   (caller MUST invoke `bandit.cancel_pending_selections(arm)`), updates `AdapterHealthRegistry`.
//! - Class 2 (`NewRelevantCoverage`): strictly positive net-new unique edge delta against
//!   persisted `target_coverage_high_water` -> bounded `[0.10, 0.25]`, `counts_as_witness = false`.
//! - Class 3 (`RefutedByProofOrTrace`): grounded non-vacuous proof (`TARGET_BOUND_COMPANION_SPEC`
//!   or `BYTECODE_GROUNDED_SMT2`) on first evaluation of the 6-tuple `SophiaMissionKey` -> `0.30`
//!   and triggers Sophia Negative Cache; repeat -> `StagnantRepeat` (`0.0`).
//! - Class 4 (`ConfirmedWitness`): grounded `E2` technical witness (`<= $100`, never FP) -> `0.75`,
//!   or `E3` verified bounty (`> $100` + independent disjoint-family second witness + fork replay) -> `1.00`.
//! - Class 5 (`StagnantRepeat`): `Completed` with `0` net-new coverage & `0` witness -> `0.00` +
//!   `AntiLoopCircuitBreaker`.
//! - Class 6 (`RetroactiveFpRejection`): `0.00` + idempotent Cognee offset clamped to `[-0.40, -0.15]`.

use serde::{Deserialize, Serialize};
use std::collections::{HashMap, HashSet};
use std::path::Path;

use crate::scheduler::{ToolArm, Ucb1Bandit};

/// Read-only E1 preference. Never hydrate this into ArmStats or record a pull.
/// Catalog IDs 83..94 are ungrounded placeholders, irrespective of their arm string.
pub fn catalog_arm_prior(
    recommended_arm: Option<&str>,
    score_bonus: f64,
    pattern_ids: &[String],
) -> Option<(ToolArm, f64)> {
    if pattern_ids.is_empty()
        || pattern_ids.iter().any(|id| {
            let upper = id.to_ascii_uppercase();
            (83..=94).any(|n| upper == format!("DOM-INV-DOMAIN-{n}"))
        })
        || !score_bonus.is_finite()
        || score_bonus <= 0.0
    {
        return None;
    }
    let arm = ToolArm::all_arms_with_parallax()
        .iter()
        .copied()
        .find(|arm| recommended_arm.is_some_and(|name| name == arm.name()))?;
    Some((arm, score_bonus.min(0.15)))
}

/// Only observed, completed pulls attenuate a catalog preference; selection does not.
pub fn decayed_catalog_prior(bandit: &Ucb1Bandit, arm: ToolArm, prior: f64) -> f64 {
    if !prior.is_finite() || prior <= 0.0 {
        return 0.0;
    }
    prior.min(0.15) / (1.0 + bandit.arms.get(&arm).map_or(0, |s| s.pulls) as f64)
}

/// Blends a differentiated sub-`0.20` Leontief SBF E1 prior with a CSR/hyperedge mission boost
/// without ever flattening distinct protocols to `0.2000` (`PKG-72`).
/// Strictly preserves TGMS cap `< 0.20` and monotonicity in both `base_e1_prior` and `csr_boost`.
pub fn damped_subcap_leontief_prior(base_e1_prior: f64, csr_boost: f64) -> f64 {
    let base = if base_e1_prior.is_finite() {
        base_e1_prior.clamp(0.0, 0.198)
    } else {
        0.0
    };
    if !csr_boost.is_finite() || csr_boost <= 0.0 {
        return base;
    }
    let headroom = (0.1995 - base).max(0.0);
    let boost_frac = (csr_boost.clamp(0.0, 1.0) * 0.50).clamp(0.0, 0.50);
    (base + headroom * boost_frac).min(0.1995)
}

/// Derives a read-only UCB1 E1 arm prior (`<= 0.15`, `0` pulls, `0` rewards) directly from
/// Supra-DIIM Leontief `stage_effort_x` (`primal_x`), `adjoint_y`, and 10D Pareto fitness (`PKG-72`).
/// - High `adjoint_y >= stage_effort_x` (downstream contagion leverage) steers toward formal/concolic
///   verification (`SuiMoveProver` -> `Z3Cvc5Smt` -> `MovyConcolic` -> `SkryDatalog`).
/// - High `stage_effort_x > adjoint_y` (direct execution throughput) steers toward dynamic/fork
///   verification (`ParallaxForkReplay` when `has_live_fork && pareto_scalar >= 0.65`, else `MovyFuzzer`).
pub fn leontief_arm_prior(
    stage_effort_x: f64,
    adjoint_y: f64,
    pareto10_dims: &[f64; 10],
    has_grounded_smt: bool,
    has_companion_spec: bool,
    has_live_fork: bool,
    is_admin_or_setup: bool,
) -> Option<(ToolArm, f64)> {
    if is_admin_or_setup || !stage_effort_x.is_finite() || !adjoint_y.is_finite() {
        return None;
    }
    let x = stage_effort_x.max(0.0);
    let y = adjoint_y.max(0.0);
    if x <= 0.0 && y <= 0.0 {
        return None;
    }
    let active_dims: Vec<f64> = pareto10_dims
        .iter()
        .copied()
        .filter(|v| v.is_finite() && *v > 0.0)
        .collect();
    let pareto_scalar = if active_dims.is_empty() {
        0.0
    } else {
        (active_dims.iter().sum::<f64>() / active_dims.len() as f64).clamp(0.0, 1.0)
    };
    let chosen = if y >= x {
        if has_companion_spec && y >= 0.70 {
            ToolArm::SuiMoveProver
        } else if has_grounded_smt {
            ToolArm::Z3Cvc5Smt
        } else if has_companion_spec {
            ToolArm::SuiMoveProver
        } else {
            ToolArm::MovyConcolic
        }
    } else if has_live_fork && pareto_scalar >= 0.65 {
        ToolArm::ParallaxForkReplay
    } else {
        ToolArm::MovyFuzzer
    };
    let drive = (x.max(y) / (1.0 + x.max(y))).clamp(0.0, 1.0);
    let bonus = (0.03 + 0.09 * drive + 0.03 * pareto_scalar).clamp(0.02, 0.15);
    Some((chosen, bonus))
}

/// Arm prior only from a guard-passing Leontief snapshot `(stage_effort_x, adjoint_y)`.
/// Missing snapshots yield `None` so neutral placeholders never steer arm selection.
pub fn snapshot_grounded_leontief_arm_prior(
    snapshot_effort_adjoint: Option<(f64, f64)>,
    pareto10_dims: &[f64; 10],
    has_grounded_smt: bool,
    has_companion_spec: bool,
    has_live_fork: bool,
    is_admin_or_setup: bool,
) -> Option<(ToolArm, f64)> {
    let (x, y) = snapshot_effort_adjoint?;
    leontief_arm_prior(
        x,
        y,
        pareto10_dims,
        has_grounded_smt,
        has_companion_spec,
        has_live_fork,
        is_admin_or_setup,
    )
}

#[derive(Debug, Clone, Deserialize)]
struct LeontiefAtlasPriorWire {
    #[serde(default)]
    doc_package_key: String,
    #[serde(default)]
    move_package_digest: String,
    #[serde(default)]
    module_fn: String,
    #[serde(default)]
    stage_effort_x: Option<f64>,
    #[serde(default)]
    adjoint_y: Option<f64>,
    #[serde(default)]
    bounded_e1_prior: Option<f64>,
    #[serde(default)]
    e1_prior_bonus: Option<f64>,
    #[serde(default)]
    spectral_radius_hat: Option<f64>,
    #[serde(default)]
    kappa_cond: Option<f64>,
    #[serde(default)]
    condition_number: Option<f64>,
    #[serde(default)]
    truncated: bool,
    #[serde(default)]
    imported_at_unix: Option<u64>,
    #[serde(default)]
    describes_code_at_cp: Option<u64>,
    #[serde(default)]
    modeled_effect_lag_ticks: Option<u32>,
    #[serde(default)]
    generation_id: String,
    #[serde(default)]
    snapshot_sha256: String,
    #[serde(default)]
    checkpoint_seq: Option<u64>,
}

impl From<LeontiefAtlasPriorWire> for LeontiefAtlasPrior {
    fn from(w: LeontiefAtlasPriorWire) -> Self {
        Self {
            doc_package_key: w.doc_package_key,
            move_package_digest: w.move_package_digest,
            module_fn: w.module_fn,
            stage_effort_x: w.stage_effort_x.unwrap_or(f64::NAN),
            adjoint_y: w.adjoint_y.unwrap_or(f64::NAN),
            bounded_e1_prior: w.bounded_e1_prior.or(w.e1_prior_bonus).unwrap_or(f64::NAN),
            spectral_radius_hat: w.spectral_radius_hat.unwrap_or(f64::NAN),
            kappa_cond: w.kappa_cond.or(w.condition_number).unwrap_or(f64::NAN),
            truncated: w.truncated,
            imported_at_unix: w.imported_at_unix.unwrap_or(0),
            describes_code_at_cp: w.describes_code_at_cp.unwrap_or(0),
            modeled_effect_lag_ticks: w.modeled_effect_lag_ticks.unwrap_or(0),
            generation_id: w.generation_id,
            snapshot_sha256: w.snapshot_sha256,
            checkpoint_seq: w.checkpoint_seq.unwrap_or(0),
        }
    }
}

/// Read-only Leontief + Quality Atlas E1 prior record loaded from `leontief_atlas_priors`.
/// Strictly informational (`0` pulls, `0` rewards); bounded by `<= 0.20 / (1 + visits)`.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(from = "LeontiefAtlasPriorWire")]
pub struct LeontiefAtlasPrior {
    pub doc_package_key: String,
    pub move_package_digest: String,
    pub module_fn: String,
    pub stage_effort_x: f64,
    pub adjoint_y: f64,
    pub bounded_e1_prior: f64,
    pub spectral_radius_hat: f64,
    pub kappa_cond: f64,
    pub truncated: bool,
    #[serde(default)]
    pub imported_at_unix: u64,
    #[serde(default)]
    pub describes_code_at_cp: u64,
    #[serde(default)]
    pub modeled_effect_lag_ticks: u32,
    #[serde(default)]
    pub generation_id: String,
    #[serde(default)]
    pub snapshot_sha256: String,
    #[serde(default)]
    pub checkpoint_seq: u64,
}

impl Default for LeontiefAtlasPrior {
    fn default() -> Self {
        Self {
            doc_package_key: String::new(),
            move_package_digest: String::new(),
            module_fn: String::new(),
            stage_effort_x: f64::NAN,
            adjoint_y: f64::NAN,
            bounded_e1_prior: f64::NAN,
            spectral_radius_hat: f64::NAN,
            kappa_cond: f64::NAN,
            truncated: false,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
            generation_id: String::new(),
            snapshot_sha256: String::new(),
            checkpoint_seq: 0,
        }
    }
}

/// Validates and caps a Leontief/Atlas E1 prior (`<= 0.20 / (1 + visits)`), recording `0` UCB pulls.
/// Enforces `!move_package_digest.is_empty()`, `doc_package_key != move_package_digest`,
/// and the numerical Leontief spectral/conditioning bounds (`rho_hat < 1 - 1e-10`, `kappa <= 1e12`).
pub fn validate_and_cap_leontief_e1_prior(prior: &LeontiefAtlasPrior, visits: u64) -> Option<f64> {
    validate_and_cap_leontief_e1_prior_with_cp(prior, visits, None)
}

/// Validates and caps a Leontief/Atlas E1 prior with optional checkpoint anti-lookahead check.
pub fn validate_and_cap_leontief_e1_prior_with_cp(
    prior: &LeontiefAtlasPrior,
    visits: u64,
    active_cp: Option<u64>,
) -> Option<f64> {
    let move_dig = prior.move_package_digest.trim();
    if move_dig.is_empty() {
        return None;
    }
    let doc_key = prior.doc_package_key.trim();
    if !doc_key.is_empty() && doc_key.eq_ignore_ascii_case(move_dig) {
        return None;
    }
    // Anti-lookahead: prior describing code at CP cannot exceed active CP
    if let Some(cp) = active_cp {
        if prior.describes_code_at_cp > 0 && prior.describes_code_at_cp > cp {
            return None;
        }
    }
    if !prior.bounded_e1_prior.is_finite() || prior.bounded_e1_prior <= 0.0 {
        return None;
    }
    if !prior.spectral_radius_hat.is_finite()
        || prior.spectral_radius_hat < 0.0
        || prior.spectral_radius_hat >= 1.0 - 1e-10
    {
        return None;
    }
    if !prior.kappa_cond.is_finite() || prior.kappa_cond < 0.0 || prior.kappa_cond > 1e12 {
        return None;
    }
    let cap = 0.20 / (1.0 + visits as f64);
    Some(prior.bounded_e1_prior.min(0.20).min(cap))
}

/// Validated execution & coverage metrics parsed from Movy `eval.json` / `eval.jsonl`.
///
/// Strictly separates cumulative execution counters (`executions_total`, `instructions_sum`,
/// `abort_seeds`) from validated unique code-edge coverage (`code_fb_edges_hit`,
/// `code_fb_edges_total`, `validated_unique_edges`).
#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq)]
pub struct ParsedEvalMetrics {
    pub executions_total: u64,
    pub instructions_sum: u64,
    pub abort_seeds: u64,
    pub coverage_hits: u64,
    pub code_fb_edges_hit: Option<u64>,
    pub code_fb_edges_total: Option<u64>,
    pub code_fb_valid: bool,
    pub validated_unique_edges: u64,
    pub coverage_ratio: f64,
    pub timestamp: u64,
}

/// Parses and validates the latest Movy evaluation record from `eval.json` or `eval.jsonl`.
///
/// Validation guarantees:
/// - Reads `code_fb_edges_hit` and `code_fb_edges_total` explicitly when serialized by Movy.
/// - Rejects corrupted `code_fb` metrics (`code_fb_edges_hit > code_fb_edges_total` or
///   `code_fb_edges_hit > 0 && code_fb_edges_total == 0`).
/// - NEVER derives `validated_unique_edges` from cumulative `executions_total`, `total_execs`,
///   `seeds_counts`, `instructions_sum`, or `abort_seeds`.
pub fn parse_movy_eval_metrics_str(raw: &str, is_jsonl: bool) -> Option<ParsedEvalMetrics> {
    let val: serde_json::Value = if is_jsonl {
        // Scan backward so a truncated trailing line (e.g. SIGKILL mid-write) cleanly falls back
        // to the last complete valid JSON object line.
        raw.lines().rev().find_map(|l| {
            let trimmed = l.trim();
            if !trimmed.starts_with('{') {
                return None;
            }
            let parsed: serde_json::Value = serde_json::from_str(trimmed).ok()?;
            if parsed.is_object() {
                Some(parsed)
            } else {
                None
            }
        })?
    } else {
        let trimmed = raw.trim();
        if trimmed.is_empty() {
            return None;
        }
        let parsed: serde_json::Value = serde_json::from_str(trimmed).ok()?;
        if !parsed.is_object() {
            return None;
        }
        parsed
    };

    let executions_total = val
        .get("executions_total")
        .or_else(|| val.get("total_execs"))
        .or_else(|| val.get("seeds_counts"))
        .and_then(|v| v.as_u64())
        .unwrap_or(0);
    let instructions_sum = val
        .get("instructions_sum")
        .and_then(|v| v.as_u64())
        .unwrap_or(0);
    let abort_seeds = val.get("abort_seeds").and_then(|v| v.as_u64()).unwrap_or(0);
    let timestamp = val.get("timestamp").and_then(|v| v.as_u64()).unwrap_or(0);

    let raw_cov_hits = val
        .get("coverage_hits")
        .or_else(|| val.get("covered_lines"))
        .and_then(|v| v.as_u64());
    let has_code_fb_hit_key = val.get("code_fb_edges_hit").is_some();
    let has_code_fb_total_key = val.get("code_fb_edges_total").is_some();
    let code_fb_edges_hit = val.get("code_fb_edges_hit").and_then(|v| v.as_u64());
    let code_fb_edges_total = val.get("code_fb_edges_total").and_then(|v| v.as_u64());

    let (code_fb_valid, validated_unique_edges, coverage_ratio) = if (has_code_fb_hit_key
        && code_fb_edges_hit.is_none())
        || (has_code_fb_total_key && code_fb_edges_total.is_none())
    {
        // Explicit negative/non-u64 corrupted code_fb field -> reject without falling back.
        (false, 0, 0.0)
    } else {
        match (code_fb_edges_hit, code_fb_edges_total) {
            (Some(hit), Some(total)) => {
                if total > 0 && hit <= total {
                    let ratio = (hit as f64 / total as f64).clamp(0.0, 1.0);
                    (true, hit, ratio)
                } else if hit == 0 && total == 0 {
                    // Valid empty map (e.g. cold startup before first instrumented hit); allow genuine line coverage only.
                    let fallback = raw_cov_hits.unwrap_or(0);
                    let ratio = if fallback > 0 {
                        (fallback as f64 / 1000.0).min(1.0)
                    } else {
                        0.0
                    };
                    (false, fallback, ratio)
                } else {
                    // Impossible/corrupted code_fb telemetry (hit > total or hit > 0 with total == 0) -> reject.
                    (false, 0, 0.0)
                }
            }
            (Some(_hit), None) => {
                // Unbounded code_fb_edges_hit without code_fb_edges_total cannot be validated -> reject.
                (false, 0, 0.0)
            }
            (None, _) => {
                // Legacy eval records without code_fb fields: accept explicit coverage_hits/covered_lines only (never executions_total).
                let fallback = raw_cov_hits.unwrap_or(0);
                let ratio = if fallback > 0 {
                    (fallback as f64 / 1000.0).min(1.0)
                } else {
                    0.0
                };
                (false, fallback, ratio)
            }
        }
    };

    Some(ParsedEvalMetrics {
        executions_total,
        instructions_sum,
        abort_seeds,
        coverage_hits: raw_cov_hits.unwrap_or(0),
        code_fb_edges_hit,
        code_fb_edges_total,
        code_fb_valid,
        validated_unique_edges,
        coverage_ratio,
        timestamp,
    })
}

/// Reads and parses a Movy `eval.json` or `eval.jsonl` artifact from disk.
pub fn parse_movy_eval_metrics_file(path: &Path) -> Option<ParsedEvalMetrics> {
    let raw = std::fs::read_to_string(path).ok()?;
    let is_jsonl = path.extension().and_then(|e| e.to_str()) == Some("jsonl");
    parse_movy_eval_metrics_str(&raw, is_jsonl)
}

/// Builds the canonical per-`(target_id, code_fingerprint)` key for `target_coverage_high_water`.
/// Package upgrades (new `code_fingerprint`) cleanly start a new coverage baseline without
/// erasing prior target history or misattributing old edges.
pub fn build_target_coverage_key(target_id: &str, code_fingerprint: &str) -> String {
    let tid = target_id.trim();
    if tid.is_empty() {
        return String::new();
    }
    let fp = code_fingerprint.trim();
    if fp.is_empty() {
        format!("{}@@unpinned", tid)
    } else {
        format!("{}@@{}", tid, fp)
    }
}

/// Returns `true` when provenance or target key indicates a calibration harness, synthetic test,
/// or ungrounded mock/template run that MUST remain strictly at `0.0` bandit reward.
pub fn is_calibration_or_synthetic(spec_provenance: &str, target_key: &str) -> bool {
    let prov = spec_provenance.to_ascii_uppercase();
    let tgt = target_key.to_ascii_lowercase();
    prov.contains("CALIBRATION")
        || prov.contains("SYNTHETIC")
        || prov.contains("MOCK")
        || prov.contains("UNGROUNDED")
        || prov.contains("MODEL_SPEC_TEMPLATE")
        || prov.contains("DOM-CETUS-002")
        || prov.contains("DOM-NAVI-001")
        || prov.starts_with("CALIB-")
        || tgt.contains("defensive_audit")
        || tgt.contains("_for_testing")
        || tgt.contains("calibration_harness")
        || tgt.contains("synthetic_mock")
        || tgt.contains("dom-cetus-002")
        || tgt.contains("dom-navi-001")
        || tgt.starts_with("calib-")
}

/// Health & cooldown state for a single verification tool adapter arm.
#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq, Eq)]
pub struct AdapterHealthEntry {
    pub consecutive_failures: u32,
    #[serde(default)]
    pub consecutive_panics: u32,
    pub total_failures: u64,
    pub cooldown_until_step: u64,
    pub permanently_unavailable: bool,
    pub degraded_reason: Option<String>,
}

const CRASH_PANIC_EXIT_CODE: i32 = 101;
const CRASH_PANIC_PERMANENT_FAILURE_THRESHOLD: u32 = 3;

/// Registry tracking transient failure cooldowns (`min(8, 2^consecutive_failures)` steps)
/// and permanent unavailability (`exit_code == 127`, or three consecutive Rust panics) until
/// an explicit probe succeeds.
#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq, Eq)]
pub struct AdapterHealthRegistry {
    #[serde(default)]
    pub entries: HashMap<ToolArm, AdapterHealthEntry>,
}

impl AdapterHealthRegistry {
    pub fn new() -> Self {
        Self::default()
    }

    /// Records a technical error, timeout, Rust panic, or missing binary (`exit_code == 127`).
    pub fn record_failure(
        &mut self,
        arm: ToolArm,
        step: u64,
        exit_code: i32,
        reason: impl Into<String>,
    ) {
        let entry = self.entries.entry(arm).or_default();
        let is_crash_panic = exit_code == CRASH_PANIC_EXIT_CODE;
        entry.consecutive_failures = entry.consecutive_failures.saturating_add(1);
        entry.total_failures = entry.total_failures.saturating_add(1);
        if is_crash_panic {
            entry.consecutive_panics = entry.consecutive_panics.saturating_add(1);
        } else {
            entry.consecutive_panics = 0;
        }
        let reason = reason.into();
        entry.degraded_reason = Some(if is_crash_panic {
            format!("CrashPanic: {reason}")
        } else {
            reason
        });
        if exit_code == 127
            || (is_crash_panic
                && entry.consecutive_panics >= CRASH_PANIC_PERMANENT_FAILURE_THRESHOLD)
        {
            entry.permanently_unavailable = true;
            entry.cooldown_until_step = u64::MAX;
        } else {
            let exp = entry.consecutive_failures.min(3);
            let cooldown_steps = (1u64 << exp).min(8);
            entry.cooldown_until_step = step.saturating_add(cooldown_steps);
        }
    }

    /// Clears failure/panic streaks, cooldown, and permanent unavailability after a successful run/probe.
    pub fn record_success(&mut self, arm: ToolArm) {
        let entry = self.entries.entry(arm).or_default();
        entry.consecutive_failures = 0;
        entry.consecutive_panics = 0;
        entry.cooldown_until_step = 0;
        entry.permanently_unavailable = false;
        entry.degraded_reason = None;
    }

    /// Clamps stale/future `cooldown_until_step > current_step + 64` (e.g. left over from a
    /// pre-restart step counter) back to `current_step` so healthy arms unlock immediately (`F-52b`).
    pub fn clamp_stale_cooldowns(&mut self, current_step: u64) -> usize {
        let max_allowed = current_step.saturating_add(64);
        let mut clamped = 0usize;
        for entry in self.entries.values_mut() {
            if !entry.permanently_unavailable && entry.cooldown_until_step > max_allowed {
                entry.cooldown_until_step = current_step;
                clamped += 1;
            }
        }
        clamped
    }

    /// Returns true if the arm is healthy and outside any active cooldown window at `step`.
    /// Also treats impossible future transient cooldowns (`cooldown_until_step > step + 64`, since
    /// exponential backoff is capped at 8 steps) as expired to prevent post-restart lockouts (`F-52b`).
    pub fn is_eligible(&self, arm: ToolArm, step: u64) -> bool {
        match self.entries.get(&arm) {
            None => true,
            Some(entry) => {
                if entry.permanently_unavailable {
                    false
                } else {
                    step >= entry.cooldown_until_step
                        || entry.cooldown_until_step > step.saturating_add(64)
                }
            }
        }
    }

    pub fn entry(&self, arm: ToolArm) -> Option<&AdapterHealthEntry> {
        self.entries.get(&arm)
    }

    /// Serializes adapter health keyed by canonical arm name for `strategy_bandit_state` JSON (`schema_version: 3`).
    pub fn to_json(&self) -> serde_json::Value {
        let mut map = serde_json::Map::new();
        for (&arm, entry) in &self.entries {
            map.insert(
                arm.name().to_string(),
                serde_json::json!({
                    "consecutive_failures": entry.consecutive_failures,
                    "consecutive_panics": entry.consecutive_panics,
                    "total_failures": entry.total_failures,
                    "cooldown_until_step": entry.cooldown_until_step,
                    "permanently_unavailable": entry.permanently_unavailable,
                    "degraded_reason": entry.degraded_reason,
                }),
            );
        }
        serde_json::Value::Object(map)
    }

    /// Restores adapter health from `strategy_bandit_state` JSON (`schema_version >= 3`).
    pub fn from_json(val: &serde_json::Value) -> Self {
        let mut reg = Self::default();
        let Some(obj) = val.as_object() else {
            return reg;
        };
        for (arm_name, raw) in obj {
            let Some(arm) = Ucb1Bandit::map_cognee_arm_to_tool_arm(arm_name) else {
                continue;
            };
            let Some(eobj) = raw.as_object() else {
                continue;
            };
            reg.entries.insert(
                arm,
                AdapterHealthEntry {
                    consecutive_failures: eobj
                        .get("consecutive_failures")
                        .and_then(|v| v.as_u64())
                        .unwrap_or(0) as u32,
                    consecutive_panics: eobj
                        .get("consecutive_panics")
                        .and_then(|v| v.as_u64())
                        .unwrap_or(0) as u32,
                    total_failures: eobj
                        .get("total_failures")
                        .and_then(|v| v.as_u64())
                        .unwrap_or(0),
                    cooldown_until_step: eobj
                        .get("cooldown_until_step")
                        .and_then(|v| v.as_u64())
                        .unwrap_or(0),
                    permanently_unavailable: eobj
                        .get("permanently_unavailable")
                        .and_then(|v| v.as_bool())
                        .unwrap_or(false),
                    degraded_reason: eobj
                        .get("degraded_reason")
                        .and_then(|v| v.as_str())
                        .map(|s| s.to_string()),
                },
            );
        }
        reg
    }
}

/// The 6 canonical §12.6 Bandit Outcome Classes plus explicit Rust crash/panic handling.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum BanditOutcomeClass {
    CrashPanic,
    TechnicalErrorOrTimeout,
    NewRelevantCoverage,
    RefutedByProofOrTrace,
    ConfirmedWitness,
    StagnantRepeat,
    RetroactiveFpRejection,
}

impl BanditOutcomeClass {
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::CrashPanic => "CrashPanic",
            Self::TechnicalErrorOrTimeout => "TechnicalErrorOrTimeout",
            Self::NewRelevantCoverage => "NewRelevantCoverage",
            Self::RefutedByProofOrTrace => "RefutedByProofOrTrace",
            Self::ConfirmedWitness => "ConfirmedWitness",
            Self::StagnantRepeat => "StagnantRepeat",
            Self::RetroactiveFpRejection => "RetroactiveFpRejection",
        }
    }
}

/// Structured input for §12.6 Bandit outcome classification.
#[derive(Debug, Clone)]
pub struct BanditOutcomeInput<'a> {
    pub arm: ToolArm,
    pub execution_status: &'a str,
    pub exit_code: i32,
    pub formal_verdict: &'a str,
    pub spec_provenance: &'a str,
    pub witness_present: bool,
    pub is_e3_bounty: bool,
    pub is_e2_technical_witness: bool,
    pub non_vacuous_proof_verified: bool,
    pub is_first_refutation_for_mission_key: bool,
    pub current_unique_edges: u64,
    pub target_key: &'a str,
    pub retroactive_fp_rejected: bool,
    pub fp_count: usize,
    pub step: u64,
    pub error_reason: &'a str,
}

/// Actionable decision produced by `evaluate_bandit_outcome`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BanditOutcomeDecision {
    pub outcome_class: BanditOutcomeClass,
    pub reward: f64,
    pub should_record_pull: bool,
    pub counts_as_witness: bool,
    pub net_new_unique_edges_delta: u64,
    pub trigger_sophia_negative_cache: bool,
    pub trigger_anti_loop_stagnation: bool,
    pub cognee_penalty_delta: f64,
    pub health_degraded: bool,
}

fn is_grounded_refutation_provenance(prov: &str) -> bool {
    prov.eq_ignore_ascii_case("TARGET_BOUND_COMPANION_SPEC")
        || prov.eq_ignore_ascii_case("BYTECODE_GROUNDED_SMT2")
}

fn is_grounded_prover_counterexample_provenance(prov: &str) -> bool {
    prov.eq_ignore_ascii_case("TARGET_BOUND_COMPANION_SPEC")
        || prov.eq_ignore_ascii_case("BYTECODE_GROUNDED_SMT2")
        || prov.eq_ignore_ascii_case("MODEL_SPEC_BOUND_TO_TARGET_DIGEST")
        || prov.eq_ignore_ascii_case("FORMAL_PROVER_SPEC")
        || prov.eq_ignore_ascii_case("CERTORA_CVLM_SPEC")
}

/// Classifies an execution step into a §12.6 outcome or `CrashPanic`, updating
/// `target_coverage_high_water` and `AdapterHealthRegistry` consistently.
pub fn evaluate_bandit_outcome(
    input: &BanditOutcomeInput<'_>,
    high_water: &mut HashMap<String, u64>,
    health: &mut AdapterHealthRegistry,
) -> BanditOutcomeDecision {
    // Class 6: Retroactive False-Positive Rejection -> 0.0 reward + idempotent Cognee offset [-0.40, -0.15]
    if input.retroactive_fp_rejected {
        let penalty = -(0.15 * input.fp_count.max(1) as f64).clamp(0.15, 0.40);
        return BanditOutcomeDecision {
            outcome_class: BanditOutcomeClass::RetroactiveFpRejection,
            reward: 0.0,
            should_record_pull: true,
            counts_as_witness: false,
            net_new_unique_edges_delta: 0,
            trigger_sophia_negative_cache: true,
            trigger_anti_loop_stagnation: false,
            cognee_penalty_delta: penalty,
            health_degraded: false,
        };
    }

    let formal_prover_ce_exit = input.exit_code == 1
        && input
            .formal_verdict
            .eq_ignore_ascii_case("CounterexampleFound")
        && is_grounded_prover_counterexample_provenance(input.spec_provenance);

    // F-53: Native `/usr/local/bin/skry` regularly exits with code 1 when reporting rule violations
    // (`Found N violation(s)`). Classify such runs as Completed + StructuralHintOnly (never TechnicalErrorOrTimeout).
    let skry_structural_hint_exit = input.exit_code == 1
        && matches!(input.arm, ToolArm::SkryDatalog | ToolArm::SkryTreeSitter)
        && (input
            .formal_verdict
            .eq_ignore_ascii_case("StructuralHintOnly")
            || input.witness_present);

    // Movy exit 1 on detected bug / abort seed is a valid finding witness, not a technical error
    let movy_finding_exit = input.exit_code == 1
        && matches!(input.arm, ToolArm::MovyFuzzer | ToolArm::MovyConcolic)
        && (input.witness_present || input.is_e2_technical_witness);

    let is_crash_panic = input.exit_code == CRASH_PANIC_EXIT_CODE;
    let is_technical_error = is_crash_panic
        || !input.execution_status.eq_ignore_ascii_case("Completed")
        || input.exit_code == 124
        || input.exit_code == 127
        || input.formal_verdict.eq_ignore_ascii_case("ToolError")
        || input
            .execution_status
            .eq_ignore_ascii_case("TargetUnavailable")
        || input
            .spec_provenance
            .eq_ignore_ascii_case("MODEL_TEMPLATE_UNGROUNDED")
        || (input.exit_code != 0
            && !formal_prover_ce_exit
            && !skry_structural_hint_exit
            && !movy_finding_exit);

    // CrashPanic / Class 1 -> 0.0 reward, DO NOT record pull (caller cancels pending selection!).
    if is_technical_error {
        let reason = if !input.error_reason.trim().is_empty() {
            input.error_reason.trim().to_string()
        } else {
            format!(
                "status={} exit={} verdict={} provenance={}",
                input.execution_status,
                input.exit_code,
                input.formal_verdict,
                input.spec_provenance
            )
        };
        health.record_failure(input.arm, input.step, input.exit_code, reason);
        return BanditOutcomeDecision {
            outcome_class: if is_crash_panic {
                BanditOutcomeClass::CrashPanic
            } else {
                BanditOutcomeClass::TechnicalErrorOrTimeout
            },
            reward: 0.0,
            should_record_pull: false,
            counts_as_witness: false,
            net_new_unique_edges_delta: 0,
            trigger_sophia_negative_cache: false,
            trigger_anti_loop_stagnation: false,
            cognee_penalty_delta: 0.0,
            health_degraded: true,
        };
    }

    // Tool completed cleanly without technical error
    health.record_success(input.arm);

    let is_not_applicable = input.formal_verdict.eq_ignore_ascii_case("NotApplicable");

    // Calibration, synthetic, or ungrounded runs NEVER earn positive bandit reward (0.0 barrier)
    // and must not pollute production high-water marks or arm means.
    if is_calibration_or_synthetic(input.spec_provenance, input.target_key) {
        return BanditOutcomeDecision {
            outcome_class: BanditOutcomeClass::StagnantRepeat,
            reward: 0.0,
            should_record_pull: false,
            counts_as_witness: false,
            net_new_unique_edges_delta: 0,
            trigger_sophia_negative_cache: false,
            trigger_anti_loop_stagnation: false,
            cognee_penalty_delta: 0.0,
            health_degraded: false,
        };
    }

    // Class 4: ConfirmedWitness (E3 bounty -> 1.00; grounded E2 technical witness <= $100 -> 0.85)
    // StructuralHintOnly is a static analysis hint, never an execution witness.
    // PKG-162-P0-3 (Coordinator-Triage 2026-12-29): a bare `witness_present` without
    // an explicit E2/E3 qualification flag must NEVER classify as ConfirmedWitness or
    // earn the 0.75 witness reward. Qualification is proven upstream (validation gate /
    // two disjoint family readbacks); this classifier trusts only the explicit flags.
    // Unqualified witnesses stay recorded (pull) and fall through to the honest
    // coverage/stagnation classes with zero witness reward.
    let is_structural_hint_only = input
        .formal_verdict
        .eq_ignore_ascii_case("StructuralHintOnly");
    if (input.is_e3_bounty || input.is_e2_technical_witness)
        && !is_structural_hint_only
        && !is_not_applicable
    {
        let reward = if input.is_e3_bounty {
            1.00
        } else if input.is_e2_technical_witness {
            0.85
        } else {
            0.75
        };
        return BanditOutcomeDecision {
            outcome_class: BanditOutcomeClass::ConfirmedWitness,
            reward,
            should_record_pull: true,
            counts_as_witness: true,
            net_new_unique_edges_delta: 0,
            trigger_sophia_negative_cache: false,
            trigger_anti_loop_stagnation: false,
            cognee_penalty_delta: 0.0,
            health_degraded: false,
        };
    }

    // Class 3: RefutedByProofOrTrace -> 0.30 ONCE per 6-tuple SophiaMissionKey (triggers Sophia negative cache)
    if input.exit_code == 0
        && input.formal_verdict.eq_ignore_ascii_case("Verified")
        && is_grounded_refutation_provenance(input.spec_provenance)
        && input.non_vacuous_proof_verified
    {
        if input.is_first_refutation_for_mission_key {
            return BanditOutcomeDecision {
                outcome_class: BanditOutcomeClass::RefutedByProofOrTrace,
                reward: 0.30,
                should_record_pull: true,
                counts_as_witness: false,
                net_new_unique_edges_delta: 0,
                trigger_sophia_negative_cache: true,
                trigger_anti_loop_stagnation: false,
                cognee_penalty_delta: 0.0,
                health_degraded: false,
            };
        }
        return BanditOutcomeDecision {
            outcome_class: BanditOutcomeClass::StagnantRepeat,
            reward: 0.0,
            should_record_pull: true,
            counts_as_witness: false,
            net_new_unique_edges_delta: 0,
            trigger_sophia_negative_cache: false,
            trigger_anti_loop_stagnation: true,
            cognee_penalty_delta: 0.0,
            health_degraded: false,
        };
    }

    // Class 2: NewRelevantCoverage -> [0.10, 0.25] ONLY when strictly positive net-new unique edge delta
    if input.exit_code == 0 && !is_not_applicable && !input.target_key.trim().is_empty() {
        let prev_high = high_water.get(input.target_key).copied().unwrap_or(0);
        let delta = input.current_unique_edges.saturating_sub(prev_high);
        if delta > 0 {
            high_water.insert(input.target_key.to_string(), input.current_unique_edges);
            let reward = (0.10 + 0.15 * (delta as f64 / 64.0).min(1.0)).clamp(0.10, 0.25);
            return BanditOutcomeDecision {
                outcome_class: BanditOutcomeClass::NewRelevantCoverage,
                reward,
                should_record_pull: true,
                counts_as_witness: false,
                net_new_unique_edges_delta: delta,
                trigger_sophia_negative_cache: false,
                trigger_anti_loop_stagnation: false,
                cognee_penalty_delta: 0.0,
                health_degraded: false,
            };
        }
    }

    // Class 5: StagnantRepeat -> 0.00 + AntiLoopCircuitBreaker
    BanditOutcomeDecision {
        outcome_class: BanditOutcomeClass::StagnantRepeat,
        reward: 0.0,
        should_record_pull: true,
        counts_as_witness: false,
        net_new_unique_edges_delta: 0,
        trigger_sophia_negative_cache: false,
        trigger_anti_loop_stagnation: true,
        cognee_penalty_delta: 0.0,
        health_degraded: false,
    }
}

/// Applies a §12.6 `BanditOutcomeDecision` to `Ucb1Bandit` consistently:
/// - CrashPanic / Class 1 (`!should_record_pull`): cancels pending selections without incrementing
///   pulls; if permanently unavailable (`exit == 127` or repeated panic), masks the arm.
/// - Classes 2..=5 (`should_record_pull`): records `reward` and synchronizes the independent
///   selection mask after the successful execution already reset adapter health.
/// - Class 6 (`should_record_pull`): records `reward` and the Cognee FP penalty without treating
///   retroactive feedback as a successful probe that could reopen an unavailable arm.
pub fn apply_bandit_outcome_decision(
    bandit: &mut Ucb1Bandit,
    arm: ToolArm,
    decision: &BanditOutcomeDecision,
    fp_count: usize,
) {
    if !decision.should_record_pull {
        let _ = bandit.cancel_pending_selections(arm);
        if bandit
            .adapter_health
            .entry(arm)
            .is_some_and(|e| e.permanently_unavailable)
        {
            bandit.mark_arm_unavailable(arm);
        }
        return;
    }

    if decision.outcome_class != BanditOutcomeClass::RetroactiveFpRejection
        && bandit.adapter_health.is_eligible(arm, bandit.total_steps)
    {
        bandit.mark_arm_available(arm);
    }
    if decision.outcome_class == BanditOutcomeClass::RetroactiveFpRejection && fp_count > 0 {
        bandit.apply_cognee_fp_penalty(arm, fp_count);
    }
    bandit.update_reward(arm, decision.reward);
}

/// Adaptive phase & context arm eligibility mask (NO rigid serial chain per `AGENTS.md §4.3`).
///
/// Gates arms strictly by actual data/prerequisite availability and `AdapterHealthRegistry`:
/// - `Z3Cvc5Smt` requires `has_grounded_smt` (`BYTECODE_GROUNDED_SMT2`).
/// - `SuiMoveProver` and `CertoraCvlm` require `has_target_move_toml && has_companion_spec`.
/// - `ParallaxForkReplay` requires `has_live_fork`.
/// - Every arm must pass `health.is_eligible(arm, step)`.
pub fn build_arm_eligibility_mask(
    has_grounded_smt: bool,
    has_target_move_toml: bool,
    has_companion_spec: bool,
    has_live_fork: bool,
    health: &AdapterHealthRegistry,
    step: u64,
) -> HashSet<ToolArm> {
    let mut eligible = HashSet::new();

    for &arm in ToolArm::all_arms_with_parallax() {
        if !health.is_eligible(arm, step) {
            continue;
        }
        let context_ok = match arm {
            ToolArm::Z3Cvc5Smt => has_grounded_smt,
            ToolArm::SuiMoveProver | ToolArm::CertoraCvlm => {
                has_target_move_toml && has_companion_spec
            }
            ToolArm::ParallaxForkReplay => has_live_fork,
            ToolArm::MovyFuzzer | ToolArm::MovyConcolic => true,
            ToolArm::RevelaDecompile
            | ToolArm::MoveScanner
            | ToolArm::SkryDatalog
            | ToolArm::Knowdit => true,
            ToolArm::SkryTreeSitter | ToolArm::SuiEdssSensor => true,
        };
        if context_ok {
            eligible.insert(arm);
        }
    }

    // Never return an empty mask if at least one non-permanently-unavailable arm exists:
    // fall back to MovyFuzzer / MoveScanner so verification can still gather coverage/signals.
    if eligible.is_empty() {
        for fallback in [
            ToolArm::MovyFuzzer,
            ToolArm::MovyConcolic,
            ToolArm::MoveScanner,
            ToolArm::SkryDatalog,
            ToolArm::Knowdit,
        ] {
            if health
                .entry(fallback)
                .map(|e| !e.permanently_unavailable)
                .unwrap_or(true)
            {
                eligible.insert(fallback);
            }
        }
    }

    eligible
}

/// 0-Pull-Guard for `KuzuReadOutcome::StructuralFallbackIncomplete`:
/// When Kùzu L2 returned only an incomplete structural fallback (`!is_complete_index()`) and no
/// confirmed E2/E3 witness was produced, cancels pending selections and forces `should_record_pull = false`
/// and `reward = 0.0` so incomplete graph reads never inflate UCB pull counts or arm means.
pub fn apply_structural_fallback_zero_pull_guard(
    bandit: &mut Ucb1Bandit,
    arm: ToolArm,
    kuzu_outcome: crate::kuzu_cache::KuzuReadOutcome,
    decision: &mut BanditOutcomeDecision,
) -> bool {
    if matches!(
        kuzu_outcome,
        crate::kuzu_cache::KuzuReadOutcome::StructuralFallbackIncomplete
            | crate::kuzu_cache::KuzuReadOutcome::IndexUnavailableFailClosed
            | crate::kuzu_cache::KuzuReadOutcome::LockedDegraded
    ) && !decision.counts_as_witness
    {
        let _ = bandit.cancel_pending_selections(arm);
        decision.should_record_pull = false;
        decision.reward = 0.0;
        decision.net_new_unique_edges_delta = 0;
        decision.trigger_sophia_negative_cache = false;
        decision.trigger_anti_loop_stagnation = false;
        return true;
    }
    false
}

/// Hard pre-selection UCB1 invariant guardrail (`PKG-68`):
/// Strips formal-prover arms when neither grounded SMT nor companion spec is available, and
/// strips catalog steering boost on ungrounded admin/setup targets so UCB1 steers strictly
/// within verified invariant guardrails.
pub fn apply_invariant_guardrails_to_mask_and_prior(
    eligible_arms: &mut HashSet<ToolArm>,
    catalog_prior: &mut Option<(ToolArm, f64)>,
    has_grounded_smt: bool,
    has_companion_spec: bool,
    is_admin_or_setup: bool,
) {
    if !has_grounded_smt {
        eligible_arms.remove(&ToolArm::Z3Cvc5Smt);
    }
    if !has_companion_spec {
        eligible_arms.remove(&ToolArm::SuiMoveProver);
        eligible_arms.remove(&ToolArm::CertoraCvlm);
    }
    if is_admin_or_setup || (!has_grounded_smt && !has_companion_spec) {
        *catalog_prior = None;
    }
}

/// Hard post-execution UCB1 reward guardrail (`PKG-68`):
/// Guarantees that ungrounded runs (lacking both grounded SMT and companion spec), unverified
/// admin/setup targets, or unconfirmed witness claims NEVER earn positive UCB1 reward (`0.0`
/// barrier, `should_record_pull = false`).
pub fn enforce_ucb1_invariant_guardrails(
    bandit: &mut Ucb1Bandit,
    arm: ToolArm,
    has_grounded_invariant: bool,
    is_admin_or_setup: bool,
    has_verified_witness: bool,
    decision: &mut BanditOutcomeDecision,
) -> bool {
    let unverified_without_grounding =
        !has_verified_witness && (!has_grounded_invariant || is_admin_or_setup);
    let spurious_witness_claim = decision.counts_as_witness && !has_verified_witness;
    if (unverified_without_grounding || spurious_witness_claim)
        && decision.outcome_class != BanditOutcomeClass::RetroactiveFpRejection
    {
        let _ = bandit.cancel_pending_selections(arm);
        decision.outcome_class = BanditOutcomeClass::StagnantRepeat;
        decision.reward = 0.0;
        decision.should_record_pull = false;
        decision.counts_as_witness = false;
        decision.net_new_unique_edges_delta = 0;
        return true;
    }
    false
}

#[cfg(test)]
mod pkg162_pret8_tests {
    use super::*;
    use std::collections::HashMap;

    fn input<'a>(
        arm: ToolArm,
        execution_status: &'a str,
        exit_code: i32,
        formal_verdict: &'a str,
        spec_provenance: &'a str,
        witness_present: bool,
        is_e3: bool,
        is_e2: bool,
    ) -> BanditOutcomeInput<'a> {
        BanditOutcomeInput {
            arm,
            execution_status,
            exit_code,
            formal_verdict,
            spec_provenance,
            witness_present,
            is_e3_bounty: is_e3,
            is_e2_technical_witness: is_e2,
            non_vacuous_proof_verified: false,
            is_first_refutation_for_mission_key: false,
            current_unique_edges: 0,
            target_key: "cetus_clmm::pool",
            retroactive_fp_rejected: false,
            fp_count: 0,
            step: 1,
            error_reason: "",
        }
    }

    #[test]
    fn pkg162_p03_bare_witness_without_e2_is_never_confirmed_witness() {
        // The reward hole: exit-1 Movy finding with witness_present but NO E2/E3
        // flag used to classify as ConfirmedWitness (0.75). It must not anymore.
        let mut high_water = HashMap::new();
        let mut health = AdapterHealthRegistry::new();
        let inp = input(
            ToolArm::MovyFuzzer,
            "Completed",
            1,
            "WitnessFound",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            false,
            false,
        );
        let decision = evaluate_bandit_outcome(&inp, &mut high_water, &mut health);
        assert_ne!(decision.outcome_class, BanditOutcomeClass::ConfirmedWitness);
        assert!(!decision.counts_as_witness);
        assert!(decision.reward < 0.75);
        assert!(decision.should_record_pull);
    }

    #[test]
    fn pkg162_p03_exit_zero_bare_witness_also_not_confirmed() {
        let mut high_water = HashMap::new();
        let mut health = AdapterHealthRegistry::new();
        let inp = input(
            ToolArm::SkryDatalog,
            "Completed",
            0,
            "StructuralHintOnly",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            false,
            false,
        );
        let decision = evaluate_bandit_outcome(&inp, &mut high_water, &mut health);
        assert_ne!(decision.outcome_class, BanditOutcomeClass::ConfirmedWitness);
        assert!(!decision.counts_as_witness);
    }

    #[test]
    fn pkg162_p03_e2_flag_earns_confirmed_witness_085() {
        let mut high_water = HashMap::new();
        let mut health = AdapterHealthRegistry::new();
        let inp = input(
            ToolArm::MovyFuzzer,
            "Completed",
            1,
            "WitnessFound",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            false,
            true,
        );
        let decision = evaluate_bandit_outcome(&inp, &mut high_water, &mut health);
        assert_eq!(decision.outcome_class, BanditOutcomeClass::ConfirmedWitness);
        assert!(decision.counts_as_witness);
        assert!((decision.reward - 0.85).abs() < 1e-9);
    }

    #[test]
    fn pkg162_p03_e3_flag_earns_confirmed_witness_100() {
        let mut high_water = HashMap::new();
        let mut health = AdapterHealthRegistry::new();
        let inp = input(
            ToolArm::MovyFuzzer,
            "Completed",
            1,
            "WitnessFound",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            true,
            false,
        );
        let decision = evaluate_bandit_outcome(&inp, &mut high_water, &mut health);
        assert_eq!(decision.outcome_class, BanditOutcomeClass::ConfirmedWitness);
        assert!((decision.reward - 1.00).abs() < 1e-9);
    }

    #[test]
    fn pkg162_p03_structural_hint_verdict_never_confirmed_even_with_e2() {
        let mut high_water = HashMap::new();
        let mut health = AdapterHealthRegistry::new();
        let inp = input(
            ToolArm::SkryDatalog,
            "Completed",
            0,
            "StructuralHintOnly",
            "TARGET_BOUND_COMPANION_SPEC",
            true,
            false,
            true,
        );
        let decision = evaluate_bandit_outcome(&inp, &mut high_water, &mut health);
        assert_ne!(decision.outcome_class, BanditOutcomeClass::ConfirmedWitness);
        assert!(!decision.counts_as_witness);
    }
}
