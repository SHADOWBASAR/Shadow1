use std::{
    borrow::Cow,
    collections::{BTreeMap, BTreeSet},
    fmt::Display,
    marker::PhantomData,
    ops::AddAssign,
};

use libafl::{
    HasMetadata,
    executors::{Executor, ExitKind, HasObservers},
    observers::{MapObserver, ObserversTuple, StdMapObserver},
    state::{HasExecutions, HasRand},
};
use libafl_bolts::tuples::{Handle, MatchNameRef, RefIndexable};
use movy_replay::{
    db::{ObjectStoreInfo, ObjectStoreMintObject},
    exec::{ExecutionTracedResults, SuiExecutor},
    tracer::{
        SelectiveTracer, TeeTracer,
        concolic::ConcolicState,
        fuzz::{PackageResolvedCache, PackageResolver, SuiFuzzTracer},
        lcov::LineCoverageCollector,
        op::Log,
        oracle::SuiGeneralOracle,
    },
};
use movy_sui::database::cache::{CachedStore, ObjectSuiStoreCommit};
use movy_sui::lcov::BytecodeLocation;
use movy_types::{
    input::{FunctionIdent, MoveAddress},
    oracle::{Event, OracleFinding},
};
use serde::{Deserialize, Serialize};
use sui_types::{
    effects::TransactionEffectsAPI,
    execution_status::ExecutionStatus,
    storage::{BackingStore, ObjectStore},
};
use tracing::{info, trace};

use crate::{
    input::MoveInput,
    meta::HasFuzzMetadata,
    state::{ExtraNonSerdeFuzzState, HasExtraState, HasFuzzEnv},
};

pub const CODE_OBSERVER_NAME: &str = "code_observer";

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ExecutionExtraOutcome {
    pub logs: BTreeMap<FunctionIdent, Vec<Log>>,
    pub solver: ConcolicState,
    pub stage_idx: Option<usize>,
    pub success: bool,
    pub executed_instructions: u64,
}

#[derive(Serialize, Deserialize, Debug, Clone, PartialEq, Eq)]
pub struct ExecutionOutcome {
    pub events_verdict: ExitKind,
    pub events: Vec<Event>,
    #[serde(default)]
    pub allowed_success: bool,
    #[serde(default)]
    pub findings: Vec<OracleFinding>,
}

impl Display for ExecutionOutcome {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(
            f,
            "ExecutionOutcome {{ events_verdict: {:?}, allowed_success: {}, findings: {:?} }}",
            self.events_verdict, self.allowed_success, self.findings
        )
    }
}

#[derive(Debug, Clone)]
pub struct GlobalOutcome {
    pub exec: ExecutionOutcome,
    pub extra: ExecutionExtraOutcome,
}

pub struct SuiFuzzExecutor<T, OT, RT, I, S> {
    pub executor: SuiExecutor<T>,
    pub ob: OT,
    pub attacker: MoveAddress,
    pub oracles: RT,
    pub packages_cache: PackageResolvedCache,
    pub line_coverage: Option<LineCoverageCollector>,
    // pub minted_gas: Object,
    // pub log_tracer: Option<SuiLogTracer>,
    pub ph: PhantomData<(I, S)>,
    pub epoch: u64,
    pub epoch_ms: u64,
    pub instructions_executed: u64,
    pub abort_executions: u64,
}

impl<T, OT, RT, I, S> SuiFuzzExecutor<T, OT, RT, I, S> {
    pub fn line_coverage_hits(&self) -> BTreeSet<BytecodeLocation> {
        self.line_coverage
            .as_ref()
            .map(|collector| collector.hits())
            .unwrap_or_default()
    }

    pub fn instructions_executed(&self) -> u64 {
        self.instructions_executed
    }

    pub fn abort_executions(&self) -> u64 {
        self.abort_executions
    }
}

pub const DEEPBOOK_V3_PACKAGE_HEX: &str =
    "2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809";
const DEEPBOOK_LEGACY_ALIAS_HEX: &str = "dee9";
const DEEPBOOK_ALT_ALIAS_HEX: &str =
    "2c8d603bc511f6d8c904db042b70993e895c707e9be61f6a893b12692eb9d5ec";

const MUTATOR_BIT_SEQUENCE: u64 = 1 << 0;
const MUTATOR_BIT_ARG: u64 = 1 << 1;
const MUTATOR_BIT_HAVOC: u64 = 1 << 2;
const MUTATOR_BIT_MAGIC: u64 = 1 << 3;
const MUTATOR_BIT_FLASH: u64 = 1 << 4;

static DISABLED_MUTATORS_MASK: std::sync::atomic::AtomicU64 =
    std::sync::atomic::AtomicU64::new(0);
static DISABLED_MUTATORS_NAMES: std::sync::OnceLock<std::sync::RwLock<BTreeSet<String>>> =
    std::sync::OnceLock::new();
static COGNITION_CONTROL_APPLIED_TOTAL: std::sync::atomic::AtomicU64 =
    std::sync::atomic::AtomicU64::new(0);
static COGNITION_SCORES_MATCHED_TOTAL: std::sync::atomic::AtomicU64 =
    std::sync::atomic::AtomicU64::new(0);
static COGNITION_SCORES_UNMATCHED_TOTAL: std::sync::atomic::AtomicU64 =
    std::sync::atomic::AtomicU64::new(0);

fn mutator_name_to_bit(name: &str) -> u64 {
    let lower = name.trim().to_ascii_lowercase();
    if lower.contains("sequence") {
        MUTATOR_BIT_SEQUENCE
    } else if lower.contains("arg") {
        MUTATOR_BIT_ARG | MUTATOR_BIT_MAGIC
    } else if lower.contains("havoc") || lower == "move_fuzz_mutator" {
        MUTATOR_BIT_HAVOC
    } else if lower.contains("magic") {
        MUTATOR_BIT_MAGIC
    } else if lower.contains("flash") {
        MUTATOR_BIT_FLASH
    } else {
        0
    }
}

pub fn active_disabled_mutators_mask() -> u64 {
    DISABLED_MUTATORS_MASK.load(std::sync::atomic::Ordering::Relaxed)
}

pub fn active_disabled_mutators() -> BTreeSet<String> {
    DISABLED_MUTATORS_NAMES
        .get_or_init(|| std::sync::RwLock::new(BTreeSet::new()))
        .read()
        .map(|g| g.clone())
        .unwrap_or_default()
}

pub fn is_mutator_disabled(mutator_name: &str) -> bool {
    let bit = mutator_name_to_bit(mutator_name);
    if bit != 0 && (active_disabled_mutators_mask() & bit) != 0 {
        return true;
    }
    let lower = mutator_name.trim().to_ascii_lowercase();
    DISABLED_MUTATORS_NAMES
        .get_or_init(|| std::sync::RwLock::new(BTreeSet::new()))
        .read()
        .map(|g| g.contains(&lower))
        .unwrap_or(false)
}

pub fn cognition_control_telemetry() -> (u64, u64, u64) {
    (
        COGNITION_CONTROL_APPLIED_TOTAL.load(std::sync::atomic::Ordering::Relaxed),
        COGNITION_SCORES_MATCHED_TOTAL.load(std::sync::atomic::Ordering::Relaxed),
        COGNITION_SCORES_UNMATCHED_TOTAL.load(std::sync::atomic::Ordering::Relaxed),
    )
}

fn norm_pkg_hex(s: &str) -> String {
    s.trim()
        .trim_start_matches("0x")
        .trim_start_matches("0X")
        .trim_start_matches('0')
        .to_ascii_lowercase()
}

fn is_deepbook_pkg_hex(norm_hex: &str) -> bool {
    matches!(
        norm_hex,
        DEEPBOOK_LEGACY_ALIAS_HEX | DEEPBOOK_V3_PACKAGE_HEX | DEEPBOOK_ALT_ALIAS_HEX
    )
}

/// Strips trailing `/score` suffixes (e.g. `"0xdee9::pool::borrow_flashloan_base/850"` ->
/// `("0xdee9::pool::borrow_flashloan_base", Some(850))`) so Rung 3 -> Rung 4 score keys bind cleanly.
pub fn normalize_score_selector_key(raw_key: &str) -> (String, Option<u64>) {
    let trimmed = raw_key.trim().to_ascii_lowercase();
    if let Some((sel, tail)) = trimmed.rsplit_once('/') {
        let tail_trimmed = tail.trim();
        if let Ok(embedded) = tail_trimmed.parse::<u64>() {
            return (sel.trim().to_string(), Some(embedded));
        }
    }
    (trimmed, None)
}

/// Matches normalized function selectors (`0xpkg::mod::fn`, `0xdee9::mod::fn`, `mod::fn`, or `fn`)
/// against loaded `meta.target_functions`, handling canonical 64-hex padding and DeepBook `0xdee9::` aliases
/// without allowing unrelated package digests to bleed across targets.
pub fn function_selector_matches_ident(selector_clean: &str, ident: &FunctionIdent) -> bool {
    if selector_clean.is_empty() {
        return false;
    }
    let ident_pkg_norm = norm_pkg_hex(&ident.0.module_address.to_canonical_string(true));
    let ident_mod = ident.0.module_name.to_ascii_lowercase();
    let ident_fn = ident.1.to_ascii_lowercase();

    let parts: Vec<&str> = selector_clean.split("::").collect();
    match parts.as_slice() {
        [sel_pkg, sel_mod, sel_fn] => {
            if *sel_mod != ident_mod || *sel_fn != ident_fn {
                return false;
            }
            let sel_pkg_norm = norm_pkg_hex(sel_pkg);
            sel_pkg_norm == ident_pkg_norm
                || (is_deepbook_pkg_hex(&sel_pkg_norm) && is_deepbook_pkg_hex(&ident_pkg_norm))
        }
        [sel_mod, sel_fn] => *sel_mod == ident_mod && *sel_fn == ident_fn,
        [sel_fn] => *sel_fn == ident_fn,
        _ => {
            let full = ident.to_string().to_ascii_lowercase();
            selector_clean == full || full.ends_with(&format!("::{}", selector_clean))
        }
    }
}

fn clean_control_selector_token(raw: &str) -> String {
    let mut s = raw.trim().to_ascii_lowercase();
    if s.starts_with("movecall(") && s.ends_with(')') && s.len() > 10 {
        s = s[9..s.len() - 1].trim().to_string();
    }
    if let Some((head, _)) = s.split_once('(') {
        s = head.trim().to_string();
    }
    if let Some((head, _)) = s.split_once('<') {
        s = head.trim().to_string();
    }
    let (clean, _) = normalize_score_selector_key(&s);
    clean
}

fn selector_has_explicit_pkg_prefix(selector: &str) -> bool {
    let clean = clean_control_selector_token(selector);
    let parts: Vec<&str> = clean.split("::").collect();
    matches!(parts.as_slice(), [pkg, _, _] | [pkg, _] if pkg.starts_with("0x"))
}

fn selector_matches_ident_or_module(selector: &str, ident: &FunctionIdent) -> bool {
    let clean = clean_control_selector_token(selector);
    if clean.is_empty() {
        return false;
    }
    if function_selector_matches_ident(&clean, ident) {
        return true;
    }
    let ident_pkg_norm = norm_pkg_hex(&ident.0.module_address.to_canonical_string(true));
    let ident_mod = ident.0.module_name.to_ascii_lowercase();
    let parts: Vec<&str> = clean.split("::").collect();
    match parts.as_slice() {
        // Handle `protocol::module::function` strings emitted by PTB/cognition planners.
        [proto_or_pkg, sel_mod, sel_fn]
            if !proto_or_pkg.starts_with("0x")
                && !proto_or_pkg.chars().all(|c| c.is_ascii_hexdigit()) =>
        {
            function_selector_matches_ident(&format!("{sel_mod}::{sel_fn}"), ident)
        }
        // Handle `0xpkg::module` module-level selectors.
        [sel_pkg, sel_mod] if sel_pkg.starts_with("0x") => {
            if *sel_mod != ident_mod {
                return false;
            }
            let sel_pkg_norm = norm_pkg_hex(sel_pkg);
            sel_pkg_norm == ident_pkg_norm
                || (is_deepbook_pkg_hex(&sel_pkg_norm) && is_deepbook_pkg_hex(&ident_pkg_norm))
        }
        // Handle bare module names.
        [single] if !single.starts_with("0x") => *single == ident_mod,
        _ => false,
    }
}

fn push_object_selector_candidates(
    obj: &serde_json::Map<String, serde_json::Value>,
    boost: u64,
    out: &mut Vec<(String, u64)>,
) {
    let mod_opt = obj
        .get("module")
        .or_else(|| obj.get("module_name"))
        .and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let fn_opt = obj
        .get("function")
        .or_else(|| obj.get("fn"))
        .or_else(|| obj.get("function_name"))
        .and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let pkg_opt = obj
        .get("package")
        .or_else(|| obj.get("package_digest"))
        .and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty());

    if let (Some(p), Some(m), Some(f)) = (pkg_opt, mod_opt, fn_opt) {
        out.push((format!("{p}::{m}::{f}"), boost));
    } else if let (Some(m), Some(f)) = (mod_opt, fn_opt) {
        out.push((format!("{m}::{f}"), boost));
    } else if let (Some(p), Some(m)) = (pkg_opt, mod_opt) {
        out.push((format!("{p}::{m}"), boost));
    }

    for key in [
        "selector",
        "target",
        "command",
        "module_function",
        "producer_id",
        "propagator_id",
        "monetizer_id",
        "dst",
        "source",
        "function",
        "fn",
        "module",
    ] {
        if let Some(s) = obj.get(key).and_then(|v| v.as_str()) {
            for seg in s.split("->").flat_map(|part| part.split(',')) {
                let clean = seg.trim();
                if !clean.is_empty() {
                    out.push((clean.to_string(), boost));
                }
            }
        }
    }

    for arr_key in ["commands", "ptb_commands", "functions", "steps"] {
        if let Some(items) = obj.get(arr_key).and_then(|v| v.as_array()) {
            for item in items {
                if let Some(s) = item.as_str() {
                    let clean = s.trim();
                    if !clean.is_empty() {
                        out.push((clean.to_string(), boost));
                    }
                }
            }
        }
    }
}

fn collect_kuzu_hint_selectors(arr: &[serde_json::Value]) -> Vec<(String, u64)> {
    const KUZU_HINT_BOOST: u64 = 250;
    let mut out = Vec::new();
    for item in arr {
        if let Some(raw) = item.as_str() {
            let trimmed = raw.trim();
            if trimmed.is_empty() {
                continue;
            }
            let lower = trimmed.to_ascii_lowercase();
            if lower.starts_with("magic:")
                || lower.starts_with("guard_literal:")
                || lower.starts_with("treesitter_guard:")
                || lower.starts_with("disable_mutator:")
            {
                continue;
            }
            let mut candidate = trimmed;
            for prefix in [
                "fn_hint:",
                "knowdit_fn:",
                "movescanner_fn:",
                "revela_fn:",
                "mod_hint:",
                "module:",
                "function:",
                "target:",
                "kuzu_rel:",
            ] {
                if let Some(rest) = candidate
                    .get(..prefix.len())
                    .filter(|h| h.eq_ignore_ascii_case(prefix))
                    .and_then(|_| candidate.get(prefix.len()..))
                {
                    candidate = rest.trim();
                    break;
                }
            }
            if let Some((_, rhs)) = candidate.split_once("->") {
                candidate = rhs.trim();
            } else if candidate.starts_with('W')
                && candidate
                    .split_once(':')
                    .is_some_and(|(lhs, _)| lhs.chars().nth(1).is_some_and(|c| c.is_ascii_digit()))
                && let Some((_, rhs)) = candidate.split_once(':')
            {
                candidate = rhs.trim();
            } else if lower.starts_with("kuzu_rel:")
                && let Some((_, rhs)) = candidate.split_once(':')
            {
                candidate = rhs.trim();
            }
            if !candidate.is_empty() {
                out.push((candidate.to_string(), KUZU_HINT_BOOST));
            }
        } else if let Some(obj) = item.as_object() {
            push_object_selector_candidates(obj, KUZU_HINT_BOOST, &mut out);
        }
    }
    out
}

fn collect_ptb_command_selectors(arr: &[serde_json::Value]) -> Vec<(String, u64)> {
    const PTB_COMMAND_BOOST: u64 = 500;
    let mut out = Vec::new();
    for item in arr {
        if let Some(raw) = item.as_str() {
            let clean = raw.trim();
            if !clean.is_empty() {
                out.push((clean.to_string(), PTB_COMMAND_BOOST));
            }
        } else if let Some(obj) = item.as_object() {
            push_object_selector_candidates(obj, PTB_COMMAND_BOOST, &mut out);
        }
    }
    out
}

fn collect_auto_combo_selectors(arr: &[serde_json::Value]) -> Vec<(String, u64)> {
    const AUTO_COMBO_BASE_BOOST: u64 = 750;
    let mut out = Vec::new();
    for item in arr {
        if let Some(raw) = item.as_str() {
            for seg in raw
                .split("->")
                .flat_map(|p| p.split(','))
                .flat_map(|p| p.split('+'))
            {
                let clean = seg.trim();
                if !clean.is_empty() {
                    out.push((clean.to_string(), AUTO_COMBO_BASE_BOOST));
                }
            }
        } else if let Some(obj) = item.as_object() {
            let priority_extra = obj
                .get("priority_hint")
                .or_else(|| obj.get("weight"))
                .and_then(|v| v.as_f64())
                .filter(|f| f.is_finite() && *f > 0.0)
                .map(|f| (f.clamp(0.0, 5.0) * 100.0).round() as u64)
                .unwrap_or(0);
            push_object_selector_candidates(obj, AUTO_COMBO_BASE_BOOST + priority_extra, &mut out);
        }
    }
    out
}

pub fn apply_cognition_control_json(
    meta: &mut crate::meta::FuzzMetadata,
    content: &str,
) -> usize {
    let Ok(val) = serde_json::from_str::<serde_json::Value>(content) else {
        return 0;
    };
    let strict_checkpoint = val
        .get("strict_checkpoint")
        .and_then(|v| v.as_bool())
        .unwrap_or(false);
    if strict_checkpoint
        && let Some(cp) = val.get("checkpoint").and_then(|v| v.as_u64())
        && cp > 0
        && meta.checkpoint > 0
        && cp != meta.checkpoint
    {
        return 0;
    }

    let cycle = val.get("cycle").and_then(|v| v.as_u64()).unwrap_or(0);
    let mut updated = 0usize;
    let mut provided_scores = 0usize;
    let mut matched_score_keys = 0usize;
    let mut unmatched_score_keys = 0usize;
    let mut magic_registered = 0usize;

    let elite_bonus = val
        .get("elite_bonus")
        .and_then(|v| v.as_f64())
        .unwrap_or(0.0)
        .clamp(0.0, 5.0);
    let elite_multiplier = 1.0 + elite_bonus;

    for score_map_key in ["function_scores", "priority_functions"] {
        if let Some(scores_obj) = val.get(score_map_key).and_then(|v| v.as_object()) {
            for (raw_key, raw_score) in scores_obj {
                let (selector_clean, embedded_score) = normalize_score_selector_key(raw_key);
                let Some(base_score) = raw_score
                    .as_u64()
                    .or_else(|| raw_score.as_f64().map(|f| f.round().max(0.0) as u64))
                    .or(embedded_score)
                else {
                    continue;
                };
                provided_scores += 1;
                let score = if elite_bonus > 0.0 {
                    ((base_score as f64) * elite_multiplier).round() as u64
                } else {
                    base_score
                };
                let matching_idents: Vec<FunctionIdent> = meta
                    .target_functions
                    .iter()
                    .filter(|ident| function_selector_matches_ident(&selector_clean, ident))
                    .cloned()
                    .collect();
                if matching_idents.is_empty() {
                    unmatched_score_keys += 1;
                } else {
                    matched_score_keys += 1;
                }
                for ident in matching_idents {
                    meta.function_scores.insert(ident.clone(), score.max(1));
                    meta.specific_function_scores.insert(ident, score.max(1));
                    updated += 1;
                }
            }
        }
    }

    let ucb1 = val
        .get("ucb1_score")
        .and_then(|v| v.as_f64())
        .unwrap_or(1.0)
        .clamp(0.1, 10.0);
    let penalty = val
        .get("cognee_penalty")
        .and_then(|v| v.as_f64())
        .unwrap_or(0.0)
        .clamp(-0.40, 0.0);
    let derived_score = ((1000.0 * ucb1 * (1.0 + penalty) * elite_multiplier).round() as u64).max(100);

    let mut privilege_hints: Vec<(String, u64)> = Vec::new();
    if let (Some(m), Some(f)) = (
        val.get("target_module").and_then(|v| v.as_str()),
        val.get("target_function").and_then(|v| v.as_str()),
    ) {
        if !m.is_empty() && !f.is_empty() {
            privilege_hints.push((
                format!("{}::{}", m.to_lowercase(), f.to_lowercase()),
                derived_score,
            ));
        }
    }
    for list_key in ["privilege_functions", "priority_functions"] {
        if let Some(arr) = val.get(list_key).and_then(|v| v.as_array()) {
            for item in arr {
                if let Some(s) = item.as_str() {
                    let (sel, embedded) = normalize_score_selector_key(s);
                    if sel.is_empty() {
                        continue;
                    }
                    if let Some(parsed) = embedded {
                        let boosted = if elite_bonus > 0.0 {
                            ((parsed as f64) * elite_multiplier).round() as u64
                        } else {
                            parsed
                        };
                        privilege_hints.push((sel, boosted.max(derived_score)));
                    } else {
                        privilege_hints.push((sel, derived_score));
                    }
                }
            }
        }
    }

    for (hint, hint_score) in &privilege_hints {
        let matching_idents: Vec<FunctionIdent> = meta
            .target_functions
            .iter()
            .filter(|ident| function_selector_matches_ident(hint, ident))
            .cloned()
            .collect();
        for ident in matching_idents {
            meta.function_scores
                .entry(ident.clone())
                .and_modify(|s| {
                    *s = (*s).max(*hint_score);
                })
                .or_insert(*hint_score);
            meta.specific_function_scores
                .entry(ident)
                .and_modify(|s| {
                    *s = (*s).max(*hint_score);
                })
                .or_insert(*hint_score);
            updated += 1;
        }
    }

    let req_pkg = val
        .get("package_digest")
        .and_then(|v| v.as_str())
        .map(norm_pkg_hex)
        .unwrap_or_default();
    let pkg_matches = !req_pkg.is_empty()
        && meta.target_packages.iter().any(|p| {
            let loaded = norm_pkg_hex(&p.to_canonical_string(true));
            loaded == req_pkg || (is_deepbook_pkg_hex(&req_pkg) && is_deepbook_pkg_hex(&loaded))
        });
    let req_mod = val
        .get("target_module")
        .and_then(|v| v.as_str())
        .map(|s| s.trim().to_ascii_lowercase())
        .unwrap_or_default();
    let mod_matches = !req_mod.is_empty()
        && meta
            .target_functions
            .iter()
            .any(|f| f.0.module_name.to_ascii_lowercase() == req_mod);

    let pkg_scope_allows = |sel: &str| -> bool {
        req_pkg.is_empty()
            || meta.target_packages.is_empty()
            || pkg_matches
            || selector_has_explicit_pkg_prefix(sel)
    };

    let mut total_signal_boosts: BTreeMap<FunctionIdent, u64> = BTreeMap::new();
    let signal_groups: [(&str, fn(&[serde_json::Value]) -> Vec<(String, u64)>); 3] = [
        ("kuzu_hints", collect_kuzu_hint_selectors),
        ("ptb_commands", collect_ptb_command_selectors),
        ("auto_combos", collect_auto_combo_selectors),
    ];
    for (field_key, collector) in signal_groups {
        if let Some(arr) = val.get(field_key).and_then(|v| v.as_array()) {
            let mut group_boosts: BTreeMap<FunctionIdent, u64> = BTreeMap::new();
            for (sel, boost) in collector(arr) {
                if !pkg_scope_allows(&sel) {
                    continue;
                }
                let mut matched_any = false;
                for ident in &meta.target_functions {
                    if selector_matches_ident_or_module(&sel, ident) {
                        matched_any = true;
                        group_boosts
                            .entry(ident.clone())
                            .and_modify(|b| *b = (*b).max(boost))
                            .or_insert(boost);
                    }
                }
                if matched_any {
                    matched_score_keys += 1;
                }
            }
            for (ident, boost) in group_boosts {
                total_signal_boosts
                    .entry(ident)
                    .and_modify(|b| *b = b.saturating_add(boost))
                    .or_insert(boost);
            }
        }
    }

    for (ident, raw_boost) in total_signal_boosts {
        if raw_boost == 0 {
            continue;
        }
        let scaled_boost = if elite_bonus > 0.0 {
            ((raw_boost as f64) * elite_multiplier).round() as u64
        } else {
            raw_boost
        };
        let prev_score = meta
            .specific_function_scores
            .get(&ident)
            .copied()
            .or_else(|| meta.function_scores.get(&ident).copied())
            .unwrap_or(crate::r#const::INIT_FUNCTION_SCORE);
        let ceiling = crate::r#const::PRIVILEGE_FUNCTION_SCORE.max(prev_score);
        let boosted_score = prev_score
            .saturating_add(scaled_boost)
            .max(derived_score.saturating_add(scaled_boost))
            .min(ceiling)
            .max(1);
        meta.function_scores.insert(ident.clone(), boosted_score);
        meta.specific_function_scores.insert(ident, boosted_score);
        updated += 1;
    }

    let has_scoping = val
        .get("function_scores")
        .and_then(|v| v.as_object())
        .is_some_and(|o| !o.is_empty())
        || val
            .get("priority_functions")
            .is_some_and(|v| {
                v.as_array().is_some_and(|a| !a.is_empty())
                    || v.as_object().is_some_and(|o| !o.is_empty())
            })
        || !req_mod.is_empty()
        || !req_pkg.is_empty();

    let scope_applies =
        updated > 0 || pkg_matches || mod_matches || meta.target_functions.is_empty() || !has_scoping;

    // Wire `disabled_mutators` only when this control JSON applies to the current worker's scope.
    let mut disabled_names: Vec<String> = Vec::new();
    if scope_applies && let Some(arr) = val.get("disabled_mutators").and_then(|v| v.as_array()) {
        let mut new_set = BTreeSet::new();
        let mut new_mask = 0u64;
        for item in arr {
            if let Some(raw_name) = item.as_str() {
                let norm = raw_name.trim().to_ascii_lowercase();
                if !norm.is_empty() {
                    new_mask |= mutator_name_to_bit(&norm);
                    new_set.insert(norm.clone());
                    disabled_names.push(norm);
                }
            }
        }
        let prev_mask = DISABLED_MUTATORS_MASK.swap(new_mask, std::sync::atomic::Ordering::Relaxed);
        if let Ok(mut guard) = DISABLED_MUTATORS_NAMES
            .get_or_init(|| std::sync::RwLock::new(BTreeSet::new()))
            .write()
        {
            *guard = new_set;
        }
        if !disabled_names.is_empty() || prev_mask != new_mask {
            info!(
                "cognition_control disabled_mutators applied (cycle={}): active={:?}, mask=0x{:x}",
                cycle, disabled_names, new_mask
            );
        }
    }

    if scope_applies {
        let mut parsed_witnesses = crate::input::parse_targeted_solver_witnesses_str(content);
        for (idx, mut wit) in parsed_witnesses.drain(..).enumerate() {
            if !strict_checkpoint {
                // Allow live SAT/cognition magic numbers from the controller to inject
                // even when fork checkpoint differs from the local worker checkpoint.
                wit.checkpoint = None;
            }
            let val_count = wit.values_u64.len()
                + wit.values_u128.len()
                + wit.values_u256.len()
                + wit.generic_values.len();
            if val_count == 0 {
                continue;
            }
            let scope_key = if !wit.target_module.is_empty() && !wit.target_function.is_empty() {
                format!("ctrl:{}::{}#{}", wit.target_module, wit.target_function, idx)
            } else if !wit.target_hint.is_empty() {
                format!("ctrl:{}#{}", wit.target_hint, idx)
            } else {
                format!("ctrl:global#{}", idx)
            };
            crate::input::register_cognition_control_witness(&scope_key, wit);
            magic_registered += val_count;
        }
    }

    COGNITION_CONTROL_APPLIED_TOTAL.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    COGNITION_SCORES_MATCHED_TOTAL.fetch_add(
        matched_score_keys as u64,
        std::sync::atomic::Ordering::Relaxed,
    );
    COGNITION_SCORES_UNMATCHED_TOTAL.fetch_add(
        unmatched_score_keys as u64,
        std::sync::atomic::Ordering::Relaxed,
    );

    if updated > 0 || magic_registered > 0 || !disabled_names.is_empty() {
        info!(
            "cognition_control applied (Rung 3->4): cycle={}, target_functions={}, provided_scores={}, matched_score_keys={}, unmatched_score_keys={}, function_scores_updated={}, magic_numbers_registered={}, disabled_mutators={:?}, meta_checkpoint={}",
            cycle,
            meta.target_functions.len(),
            provided_scores,
            matched_score_keys,
            unmatched_score_keys,
            updated,
            magic_registered,
            disabled_names,
            meta.checkpoint
        );
    } else if provided_scores > 0 {
        trace!(
            "cognition_control unmatched (cycle={}): provided_scores={}, unmatched_score_keys={}, target_functions={}, meta_checkpoint={}",
            cycle,
            provided_scores,
            unmatched_score_keys,
            meta.target_functions.len(),
            meta.checkpoint
        );
    }

    updated + magic_registered
}

fn resolve_worker_output_and_target() -> &'static (Option<std::path::PathBuf>, Option<String>) {
    static WORKER_SCOPE: std::sync::OnceLock<(Option<std::path::PathBuf>, Option<String>)> =
        std::sync::OnceLock::new();
    WORKER_SCOPE.get_or_init(|| {
        let mut out_dir: Option<std::path::PathBuf> = None;
        let args: Vec<String> = std::env::args().collect();
        let mut i = 1usize;
        while i < args.len() {
            let a = &args[i];
            if (a == "-o" || a == "--output") && i + 1 < args.len() {
                out_dir = Some(std::path::PathBuf::from(&args[i + 1]));
                i += 2;
                continue;
            }
            if let Some(rest) = a.strip_prefix("--output=") {
                out_dir = Some(std::path::PathBuf::from(rest));
            }
            i += 1;
        }
        let target_from_env = std::env::var("SHADOW_WORKER_TARGET")
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty());
        let target_name = target_from_env.or_else(|| {
            out_dir.as_ref().and_then(|dir| {
                let leaf = dir.file_name().and_then(|s| s.to_str())?;
                if leaf == "output_latest" {
                    dir.parent()
                        .and_then(|p| p.file_name())
                        .and_then(|s| s.to_str())
                        .map(|s| s.to_string())
                } else {
                    Some(leaf.to_string())
                }
            })
        });
        (out_dir, target_name)
    })
}

fn maybe_reload_cognition_control<S: HasFuzzMetadata>(state: &mut S, executions: u64) {
    if executions != 1 && !executions.is_multiple_of(50) {
        return;
    }
    static LAST_SEEN_MTIMES: std::sync::OnceLock<
        std::sync::Mutex<std::collections::BTreeMap<std::path::PathBuf, std::time::SystemTime>>,
    > = std::sync::OnceLock::new();

    let (out_dir_opt, target_name_opt) = resolve_worker_output_and_target();
    let mut paths: Vec<std::path::PathBuf> = Vec::new();
    if let Some(out_dir) = out_dir_opt {
        let local_ctrl = out_dir.join("movy_control.json");
        if local_ctrl.is_file() {
            paths.push(local_ctrl);
        }
    }

    let ipc_dir = std::path::Path::new("/dev/shm/shadow_ipc");
    if ipc_dir.exists() {
        if let Some(tname) = target_name_opt {
            let scoped = ipc_dir.join(format!("movy_control_{}.json", tname));
            if scoped.is_file() {
                paths.push(scoped);
            } else if paths.is_empty() {
                let global = ipc_dir.join("movy_control.json");
                if global.is_file() {
                    paths.push(global);
                }
            }
        } else if paths.is_empty() {
            let global = ipc_dir.join("movy_control.json");
            if global.is_file() {
                paths.push(global);
            }
        }
    }

    let mtime_cache =
        LAST_SEEN_MTIMES.get_or_init(|| std::sync::Mutex::new(std::collections::BTreeMap::new()));
    for path in paths {
        let cur_mtime = std::fs::metadata(&path).and_then(|m| m.modified()).ok();
        if executions > 1
            && let Some(mt) = cur_mtime
            && let Ok(guard) = mtime_cache.lock()
            && guard.get(&path) == Some(&mt)
        {
            continue;
        }
        if let Ok(content) = std::fs::read_to_string(&path) {
            if let Some(mt) = cur_mtime
                && let Ok(mut guard) = mtime_cache.lock()
            {
                guard.insert(path.clone(), mt);
            }
            let count = apply_cognition_control_json(state.fuzz_state_mut(), &content);
            if count > 0 {
                info!(
                    "Exec {}: live-reloaded {} cognition scores/magic_numbers from {}",
                    executions,
                    count,
                    path.display()
                );
            }
        }
    }
}

impl<T, OT, RT, I, S> HasObservers for SuiFuzzExecutor<T, OT, RT, I, S> {
    type Observers = OT;
    fn observers(&self) -> RefIndexable<&Self::Observers, Self::Observers> {
        RefIndexable::from(&self.ob)
    }
    fn observers_mut(&mut self) -> RefIndexable<&mut Self::Observers, Self::Observers> {
        RefIndexable::from(&mut self.ob)
    }
}

impl<EM, Z, T, OT, RT, I, S, E> Executor<EM, I, S, Z> for SuiFuzzExecutor<T, OT, RT, I, S>
where
    T: ObjectStore
        + BackingStore
        + ObjectSuiStoreCommit
        + ObjectStoreMintObject
        + ObjectStoreInfo
        + Clone
        + 'static,
    OT: ObserversTuple<I, S>,
    RT: SuiGeneralOracle<S>,
    I: MoveInput,
    S: HasRand
        + HasFuzzMetadata
        + HasExecutions
        + HasMetadata
        + HasFuzzEnv<Env = E>
        + HasExtraState<ExtraState = ExtraNonSerdeFuzzState<E>>,
{
    fn run_target(
        &mut self,
        _fuzzer: &mut Z,
        state: &mut S,
        _mgr: &mut EM,
        input: &I,
    ) -> Result<ExitKind, libafl::Error> {
        // Clear any pending outcome
        // state.extra_state_mut().extra = None;
        let epoch = state.fuzz_state().epoch;
        let epoch_ms = state.fuzz_state().epoch_ms;
        {
            let code_ob: &mut StdMapObserver<'_, u8, false> = self
                .ob
                .get_mut(&Handle::new(Cow::Borrowed(CODE_OBSERVER_NAME)))
                .expect("no code ob installed");
            code_ob[0] = 1;
        }

        self.oracles
            .pre_execution(&self.executor.db, state, input.sequence())?;

        let sequence_text = input.sequence().to_string();
        let tracks_flash_loan = ["flash_loan", "test_flash_loan", "repay_flash_loan"]
            .iter()
            .any(|needle| sequence_text.contains(needle));
        if tracks_flash_loan {
            info!("executing flash-loan candidate: {}", sequence_text);
        }

        trace!("Executing input: {}", input.sequence());
        state.executions_mut().add_assign(1);
        let current_execs = *state.executions();
        maybe_reload_cognition_control(state, current_execs);
        let gas_id = state.fuzz_state().gas_id;
        let resolver = PackageResolver {
            db: &self.executor.db,
            cache: std::mem::take(&mut self.packages_cache),
        };
        let fuzz_tracer = SuiFuzzTracer::new(
            &mut self.ob,
            state,
            &mut self.oracles,
            CODE_OBSERVER_NAME,
            resolver,
        );
        let tracer = if let Some(collector) = &self.line_coverage {
            SelectiveTracer::T1(TeeTracer(fuzz_tracer, collector.tracer()))
        } else {
            SelectiveTracer::T2(fuzz_tracer)
        };

        let result = self.executor.run_ptb_with_movy_tracer_gas(
            input.sequence().to_ptb()?,
            epoch,
            epoch_ms,
            self.attacker.into(),
            gas_id.into(),
            Some(tracer),
        )?;

        let ExecutionTracedResults { results, tracer } = result;
        let effects = results.effects;
        let events = results.store.events.data.clone();
        let db = CachedStore::new(&self.executor.db);
        db.commit_store(results.store, &effects)
            .map_err(|e| libafl::Error::unknown(format!("commit store failed: {e}")))?;
        let tracer = tracer.expect("tracer should be present when tracing is enabled");
        let mut tracer = match tracer {
            SelectiveTracer::T1(TeeTracer(fuzz_tracer, _)) => fuzz_tracer,
            SelectiveTracer::T2(fuzz_tracer) => fuzz_tracer,
        };

        self.packages_cache = std::mem::take(&mut tracer.resolver.cache);
        let mut trace_outcome = tracer.outcome();

        trace!("Execution finished with status: {:?}", effects.status());
        if tracks_flash_loan {
            info!(
                "flash-loan candidate finished with status: {:?}",
                effects.status()
            );
        }

        let (stage_idx, success) = match effects.status() {
            ExecutionStatus::Failure { command, .. } => (
                // command index may be out of bound when meeting non-aborted error
                if command.is_some_and(|c| c < input.sequence().commands.len()) {
                    *command
                } else {
                    None
                },
                false,
            ),
            _ => (None, true),
        };
        if !success {
            self.abort_executions = self.abort_executions.saturating_add(1);
        }
        let executed_instructions = trace_outcome.executed_instructions;
        self.instructions_executed = self.instructions_executed.saturating_add(executed_instructions);

        if effects.status().is_err() {
            let code_ob: &mut StdMapObserver<'_, u8, false> = self
                .ob
                .get_mut(&Handle::new(Cow::Borrowed(CODE_OBSERVER_NAME)))
                .expect("no code ob installed");
            code_ob.reset_map()?;
        }
        let extra = ExecutionExtraOutcome {
            logs: trace_outcome.logs,
            solver: trace_outcome.concolic,
            stage_idx,
            success,
            executed_instructions,
        };

        if tracing::enabled!(tracing::Level::DEBUG) {
            for ev in events.iter() {
                if let Some((st, ev)) = state.fuzz_state().decode_sui_event(ev)? {
                    tracing::debug!(
                        "Event: {}({})",
                        st.to_canonical_string(true),
                        serde_json::to_string(&ev)
                            .unwrap_or_else(|e| format!("json err({}): {:?}", e, ev))
                    );
                } else {
                    tracing::debug!(
                        "Event {} missing for decoding",
                        ev.type_.to_canonical_string(true)
                    );
                }
            }
        }
        let events: Vec<_> = events.into_iter().map(|e| e.into()).collect();

        // Expose preliminary outcome so oracles can inspect events.
        let mut exec = ExecutionOutcome {
            events_verdict: trace_outcome.verdict,
            events: events.clone(),
            allowed_success: success,
            findings: trace_outcome.findings.clone(),
        };
        state.extra_state_mut().global_outcome = Some(GlobalOutcome {
            exec: exec.clone(),
            extra: extra.clone(),
        });

        let oracle_vulns = self.oracles.done_execution(&db, state, &effects)?;
        if !oracle_vulns.is_empty() {
            trace_outcome.findings.extend(oracle_vulns.iter().cloned());
        }
        let has_findings = !trace_outcome.findings.is_empty();
        let kind = if has_findings {
            ExitKind::Crash
        } else {
            trace_outcome.verdict
        };
        if tracks_flash_loan {
            info!(
                "flash-loan outcome summary: kind={:?}, findings={}, oracle_vulns={}",
                kind,
                trace_outcome.findings.len(),
                oracle_vulns.len()
            );
        }
        exec = ExecutionOutcome {
            events_verdict: kind,
            events,
            allowed_success: success,
            findings: trace_outcome.findings.clone(),
        };
        state.extra_state_mut().global_outcome = Some(GlobalOutcome { exec, extra });

        // if let Some(tracer) = &self.log_tracer
        //     && let Some(v) = tracer.may_log(input, &outcome, &extra)
        // {
        //     info!("{}", v);
        // }

        Ok(kind)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use movy_replay::tracer::concolic::ConcolicState;

    #[test]
    fn execution_extra_outcome_tracks_executed_instructions_and_success_independently() {
        let ok_outcome = ExecutionExtraOutcome {
            logs: BTreeMap::new(),
            solver: ConcolicState::default(),
            stage_idx: None,
            success: true,
            executed_instructions: 342,
        };
        let abort_outcome = ExecutionExtraOutcome {
            logs: BTreeMap::new(),
            solver: ConcolicState::default(),
            stage_idx: Some(1),
            success: false,
            executed_instructions: 89,
        };
        assert!(ok_outcome.success);
        assert_eq!(ok_outcome.executed_instructions, 342);
        assert!(!abort_outcome.success);
        assert_eq!(abort_outcome.executed_instructions, 89);
        assert_eq!(abort_outcome.stage_idx, Some(1));
    }

    #[test]
    fn apply_cognition_control_reloads_cross_checkpoint_scores_and_magic_numbers() {
        use crate::input::{MoveFuzzInput, MoveInput};
        use crate::meta::{FuzzMetadata, TargetFilters};
        use crate::utils::SuperRand;
        use movy_replay::meta::Metadata;
        use movy_types::abi::{
            MoveAbiSignatureToken, MoveFunctionAbi, MoveFunctionVisibility, MoveModuleAbi,
            MoveModuleId, MovePackageAbi,
        };

        let pkg = MoveAddress::from_str(
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        )
        .unwrap();
        let swap_fn = MoveFunctionAbi {
            name: "cross_cp_swap".to_string(),
            visibility: MoveFunctionVisibility::Public,
            is_entry: true,
            type_parameters: vec![],
            parameters: vec![MoveAbiSignatureToken::U64],
            return_paramters: vec![],
        };
        let module_abi = MoveModuleAbi {
            module_id: MoveModuleId {
                module_address: pkg,
                module_name: "cognition_cross_cp_mod".to_string(),
            },
            structs: vec![],
            functions: vec![swap_fn],
        };
        let pkg_abi = MovePackageAbi {
            package_id: pkg,
            modules: vec![module_abi],
        };
        let mut base = Metadata::default();
        base.abis.insert(pkg, pkg_abi.clone());
        base.testing_abis.insert(pkg, pkg_abi);
        base.module_address_to_package.insert(pkg, pkg);

        let mut meta = FuzzMetadata::from_metadata(
            base,
            SuperRand::new(42),
            vec![],
            vec![pkg],
            pkg,
            pkg,
            pkg,
            BTreeMap::new(),
            342286025,
            1303,
            1790000000000,
            TargetFilters::default(),
        );

        let ctrl = r#"{
            "cycle": 9,
            "checkpoint": 339738000,
            "target_module": "cognition_cross_cp_mod",
            "target_function": "cross_cp_swap",
            "ucb1_score": 2.4,
            "function_scores": { "cognition_cross_cp_mod::cross_cp_swap": 9876 },
            "magic_numbers": ["42424242", "0xdeadbeefcafe"]
        }"#;
        let updated = apply_cognition_control_json(&mut meta, ctrl);
        assert!(updated > 0, "cross-checkpoint control must apply by default");

        let ident = FunctionIdent::new(&pkg, "cognition_cross_cp_mod", "cross_cp_swap");
        assert_eq!(meta.specific_function_scores.get(&ident).copied(), Some(9876));

        let mut input = MoveFuzzInput::new();
        input.inject_m1_m8_and_witnesses(&meta);
        let pool_map = input.magic_number_pool(&meta);
        let fn_pool = pool_map.get(&ident).expect("magic pool entry expected");
        assert!(fn_pool.contains(&42424242u64.to_le_bytes().to_vec()));
        assert!(fn_pool.contains(&0xdeadbeefcafeu64.to_le_bytes().to_vec()));

        let strict_ctrl = r#"{
            "checkpoint": 339738000,
            "strict_checkpoint": true,
            "function_scores": { "cognition_cross_cp_mod::cross_cp_swap": 1234 }
        }"#;
        assert_eq!(
            apply_cognition_control_json(&mut meta, strict_ctrl),
            0,
            "strict_checkpoint: true must reject mismatched checkpoints"
        );

        let unrelated_ctrl = r#"{
            "checkpoint": 342286025,
            "target_name": "turbos_bucket_aftermath",
            "target_module": "completely_unrelated_module",
            "package_digest": "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1",
            "function_scores": { "completely_unrelated_module::swap": 555 },
            "magic_numbers": ["99887766"]
        }"#;
        assert_eq!(
            apply_cognition_control_json(&mut meta, unrelated_ctrl),
            0,
            "unrelated target control JSON must not register witnesses or scores on this worker"
        );
    }

    #[test]
    fn apply_cognition_control_strips_score_suffix_normalizes_deepbook_alias_and_wires_disabled_mutators() {
        use crate::meta::{FuzzMetadata, TargetFilters};
        use crate::utils::SuperRand;
        use movy_replay::meta::Metadata;
        use movy_types::abi::{
            MoveAbiSignatureToken, MoveFunctionAbi, MoveFunctionVisibility, MoveModuleAbi,
            MoveModuleId, MovePackageAbi,
        };

        let db_pkg = MoveAddress::from_str(
            "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
        )
        .unwrap();
        let flash_fn = MoveFunctionAbi {
            name: "borrow_flashloan_base".to_string(),
            visibility: MoveFunctionVisibility::Public,
            is_entry: false,
            type_parameters: vec![],
            parameters: vec![MoveAbiSignatureToken::U64],
            return_paramters: vec![],
        };
        let module_abi = MoveModuleAbi {
            module_id: MoveModuleId {
                module_address: db_pkg,
                module_name: "pool".to_string(),
            },
            structs: vec![],
            functions: vec![flash_fn],
        };
        let pkg_abi = MovePackageAbi {
            package_id: db_pkg,
            modules: vec![module_abi],
        };
        let mut base = Metadata::default();
        base.abis.insert(db_pkg, pkg_abi.clone());
        base.testing_abis.insert(db_pkg, pkg_abi);
        base.module_address_to_package.insert(db_pkg, db_pkg);

        let mut meta = FuzzMetadata::from_metadata(
            base,
            SuperRand::new(7),
            vec![],
            vec![db_pkg],
            db_pkg,
            db_pkg,
            db_pkg,
            BTreeMap::new(),
            341_905_794,
            1302,
            1_793_923_544_619,
            TargetFilters::default(),
        );

        let before = cognition_control_telemetry();
        let ctrl = r#"{
            "cycle": 50,
            "checkpoint": 341905794,
            "function_scores": {
                "0xdee9::pool::borrow_flashloan_base/850": 925
            },
            "disabled_mutators": ["arg_mutator", "havoc"]
        }"#;
        let updated = apply_cognition_control_json(&mut meta, ctrl);
        assert!(updated >= 1, "0xdee9::.../850 must normalize and match DeepBook v3 pool::borrow_flashloan_base");

        let ident = FunctionIdent::new(&db_pkg, "pool", "borrow_flashloan_base");
        assert_eq!(meta.specific_function_scores.get(&ident).copied(), Some(925));
        assert!(is_mutator_disabled("arg_mutator"));
        assert!(is_mutator_disabled("havoc"));
        assert!(!is_mutator_disabled("sequence_mutator"));

        let after = cognition_control_telemetry();
        assert!(after.0 > before.0);
        assert!(after.1 > before.1);

        // Clearing disabled_mutators re-enables mutators cleanly
        let clear_ctrl = r#"{
            "cycle": 51,
            "package_digest": "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
            "disabled_mutators": []
        }"#;
        let _ = apply_cognition_control_json(&mut meta, clear_ctrl);
        assert!(!is_mutator_disabled("arg_mutator"));
        assert!(active_disabled_mutators().is_empty());
    }

    #[test]
    fn apply_cognition_control_boosts_kuzu_hints_ptb_commands_and_auto_combos() {
        use crate::r#const::INIT_FUNCTION_SCORE;
        use crate::meta::{FuzzMetadata, TargetFilters};
        use crate::utils::SuperRand;
        use movy_replay::meta::Metadata;
        use movy_types::abi::{
            MoveAbiSignatureToken, MoveFunctionAbi, MoveFunctionVisibility, MoveModuleAbi,
            MoveModuleId, MovePackageAbi,
        };

        let pkg = MoveAddress::from_str(
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
        )
        .unwrap();
        let make_fn = |name: &str| MoveFunctionAbi {
            name: name.to_string(),
            visibility: MoveFunctionVisibility::Public,
            is_entry: true,
            type_parameters: vec![],
            parameters: vec![MoveAbiSignatureToken::U64],
            return_paramters: vec![],
        };
        let pool_mod = MoveModuleAbi {
            module_id: MoveModuleId {
                module_address: pkg,
                module_name: "pool".to_string(),
            },
            structs: vec![],
            functions: vec![make_fn("kuzu_target"), make_fn("ptb_target")],
        };
        let vault_mod = MoveModuleAbi {
            module_id: MoveModuleId {
                module_address: pkg,
                module_name: "vault".to_string(),
            },
            structs: vec![],
            functions: vec![make_fn("combo_target")],
        };
        let hint_mod = MoveModuleAbi {
            module_id: MoveModuleId {
                module_address: pkg,
                module_name: "boost_mod".to_string(),
            },
            structs: vec![],
            functions: vec![make_fn("mod_fn")],
        };
        let other_mod = MoveModuleAbi {
            module_id: MoveModuleId {
                module_address: pkg,
                module_name: "other_mod".to_string(),
            },
            structs: vec![],
            functions: vec![make_fn("untouched_fn")],
        };
        let pkg_abi = MovePackageAbi {
            package_id: pkg,
            modules: vec![pool_mod, vault_mod, hint_mod, other_mod],
        };
        let mut base = Metadata::default();
        base.abis.insert(pkg, pkg_abi.clone());
        base.testing_abis.insert(pkg, pkg_abi);
        base.module_address_to_package.insert(pkg, pkg);

        let mut meta = FuzzMetadata::from_metadata(
            base,
            SuperRand::new(99),
            vec![],
            vec![pkg],
            pkg,
            pkg,
            pkg,
            BTreeMap::new(),
            341_905_794,
            1302,
            1_793_923_544_619,
            TargetFilters::default(),
        );

        let kuzu_ident = FunctionIdent::new(&pkg, "pool", "kuzu_target");
        let ptb_ident = FunctionIdent::new(&pkg, "pool", "ptb_target");
        let combo_ident = FunctionIdent::new(&pkg, "vault", "combo_target");
        let mod_ident = FunctionIdent::new(&pkg, "boost_mod", "mod_fn");
        let untouched_ident = FunctionIdent::new(&pkg, "other_mod", "untouched_fn");

        assert_eq!(meta.function_scores.get(&kuzu_ident).copied(), Some(INIT_FUNCTION_SCORE));
        assert_eq!(meta.function_scores.get(&ptb_ident).copied(), Some(INIT_FUNCTION_SCORE));
        assert_eq!(meta.function_scores.get(&combo_ident).copied(), Some(INIT_FUNCTION_SCORE));
        assert_eq!(meta.function_scores.get(&mod_ident).copied(), Some(INIT_FUNCTION_SCORE));
        assert_eq!(meta.function_scores.get(&untouched_ident).copied(), Some(INIT_FUNCTION_SCORE));

        let ctrl = r#"{
            "cycle": 12,
            "checkpoint": 341905794,
            "package_digest": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            "kuzu_hints": [
                "fn_hint:pool::kuzu_target",
                "kuzu_rel:CALLS->boost_mod",
                "magic:123456"
            ],
            "ptb_commands": [
                "cetus::pool::ptb_target(arg0)"
            ],
            "auto_combos": [
                {
                    "producer_id": "pool::kuzu_target",
                    "propagator_id": "vault::combo_target",
                    "monetizer_id": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb::vault::combo_target",
                    "priority_hint": 1.5
                }
            ]
        }"#;
        let updated = apply_cognition_control_json(&mut meta, ctrl);
        assert!(updated >= 4, "all 4 boosted functions must update");

        let kuzu_score = meta.function_scores[&kuzu_ident];
        let ptb_score = meta.function_scores[&ptb_ident];
        let combo_score = meta.function_scores[&combo_ident];
        let mod_score = meta.function_scores[&mod_ident];
        let untouched_score = meta.function_scores[&untouched_ident];

        assert!(kuzu_score > INIT_FUNCTION_SCORE);
        assert!(ptb_score > INIT_FUNCTION_SCORE);
        assert!(combo_score > INIT_FUNCTION_SCORE);
        assert!(mod_score > INIT_FUNCTION_SCORE);
        assert_eq!(untouched_score, INIT_FUNCTION_SCORE);
        // kuzu_target receives both kuzu_hints (+250) and auto_combos (+900)
        assert!(kuzu_score > ptb_score);
        // specific_function_scores mirrors boosted values so object_data resets preserve them
        assert_eq!(meta.specific_function_scores.get(&kuzu_ident).copied(), Some(kuzu_score));
        assert_eq!(meta.specific_function_scores.get(&ptb_ident).copied(), Some(ptb_score));
        assert_eq!(meta.specific_function_scores.get(&combo_ident).copied(), Some(combo_score));
        assert_eq!(meta.specific_function_scores.get(&mod_ident).copied(), Some(mod_score));
    }
}
