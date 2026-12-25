//! Production DeFi Mission Filter & Adaptive 5-Memory-Ring Mission Selector.
//!
//! Eliminates Sui standard library (`0x1..0x8`), compiler test fixtures (`0x42`,
//! `0xdeadbeef`, `::specs`, `ReturnRefsIntoVec`), calibration/mock harnesses
//! (`*_defensive_audit`, `*_mock`, `*_for_testing`), and boilerplate modules
//! (`errors`, `version`, `events`, `tests`, `test`, `specs`, `std`, `sui`)
//! from entering production verification missions. Real DeFi modules such as
//! `acl`, `constants`, `utils`, `factory`, `config` are explicitly preserved.

use sha2::Digest;
use std::collections::HashMap;
use std::path::Path;
use std::sync::atomic::{AtomicU64, Ordering};

use crate::bandit_policy::{
    parse_movy_eval_metrics_file, validate_and_cap_leontief_e1_prior, LeontiefAtlasPrior,
};
use crate::invariant_synthesizer::DomainKnowledgeIndex;
use crate::search_space_4d::ConcreteExecutionSeed4D;
use crate::storage_router::{PersistedFeedbackState, SophiaMissionKey};
use crate::validation_gate::normalize_sui_address;

/// Known non-DeFi / stdlib / compiler-test / calibration package identifiers.
/// Generic defect-class tokens (overflow, variant, precision_loss, etc.) are excluded
/// so that real protocol defect variants remain valid audit targets.
const REJECTED_PACKAGE_TOKENS: &[&str] = &[
    "std",
    "move_stdlib",
    "sui_framework",
    "sui_system",
    "specs",
    "prover",
    "belobog",
    "test_coin",
    "fat_loop",
    "hello",
    "hello_dep",
    "mole_oracle",
    "mole_vault",
    "shadow_canary_pkg",
    "movy_isolated_markets",
    "tests",
    "test",
    "fixtures",
    "fixture",
    "calibration",
];

/// Module substrings that unconditionally indicate test, mock, stdlib, or calibration harnesses.
const REJECTED_MODULE_SUBSTRINGS: &[&str] = &[
    "defensive_audit",
    "mock",
    "fixture",
    "test_helper",
    "test_util",
    "for_testing",
    "returnrefs",
    "bit_vector",
    "display",
    "display_registry",
    "sui_system",
    "isolated_markets",
    "shadow_canary",
];

/// Exact boilerplate / non-DeFi module names excluded from production missions.
/// Real DeFi modules such as `acl`, `constants`, `utils`, `factory`, `config`
/// must NOT be rejected merely by module name.
const REJECTED_EXACT_MODULES: &[&str] = &[
    "errors",
    "version",
    "events",
    "tests",
    "test",
    "test_constants",
    "specs",
    "std",
    "sui",
    "prover",
    "belobog",
    "fat_loop",
    "hello",
    "hello_dep",
    "mole_oracle",
    "test_coin",
];

/// Explicit observable rejection reason for targets dropped by the production DeFi filter.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum FilterDropReason {
    EmptyTarget,
    SystemOrTestAddress,
    StdlibOrCompilerTestPackage,
    BelobogTarget,
    RejectedExactModule,
    TestModule,
    RejectedModuleSubstring,
    TestFunction,
    UnverifiedModuleHint,
}

impl FilterDropReason {
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::EmptyTarget => "empty_target",
            Self::SystemOrTestAddress => "system_or_test_address",
            Self::StdlibOrCompilerTestPackage => "stdlib_or_compiler_test_package",
            Self::BelobogTarget => "belobog_target",
            Self::RejectedExactModule => "rejected_exact_module",
            Self::TestModule => "test_module",
            Self::RejectedModuleSubstring => "rejected_module_substring",
            Self::TestFunction => "test_function",
            Self::UnverifiedModuleHint => "unverified_module_hint",
        }
    }
}

/// Process-wide drop telemetry snapshot for production DeFi mission filtering.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct FilterDropStats {
    pub empty_target: u64,
    pub system_or_test_address: u64,
    pub stdlib_or_compiler_test_package: u64,
    pub belobog_target: u64,
    pub rejected_exact_module: u64,
    pub test_module: u64,
    pub rejected_module_substring: u64,
    pub test_function: u64,
    pub unverified_module_hint: u64,
    pub total_drops: u64,
}

static FILTER_DROPS_EMPTY: AtomicU64 = AtomicU64::new(0);
static FILTER_DROPS_SYSTEM_ADDR: AtomicU64 = AtomicU64::new(0);
static FILTER_DROPS_STDLIB_TEST_PKG: AtomicU64 = AtomicU64::new(0);
static FILTER_DROPS_BELOBOG: AtomicU64 = AtomicU64::new(0);
static FILTER_DROPS_REJECTED_EXACT_MOD: AtomicU64 = AtomicU64::new(0);
static FILTER_DROPS_TEST_MOD: AtomicU64 = AtomicU64::new(0);
static FILTER_DROPS_REJECTED_MOD_SUBSTR: AtomicU64 = AtomicU64::new(0);
static FILTER_DROPS_TEST_FN: AtomicU64 = AtomicU64::new(0);
static FILTER_DROPS_UNVERIFIED_HINT: AtomicU64 = AtomicU64::new(0);

pub fn record_filter_drop(reason: FilterDropReason, detail: &str) {
    let counter = match reason {
        FilterDropReason::EmptyTarget => &FILTER_DROPS_EMPTY,
        FilterDropReason::SystemOrTestAddress => &FILTER_DROPS_SYSTEM_ADDR,
        FilterDropReason::StdlibOrCompilerTestPackage => &FILTER_DROPS_STDLIB_TEST_PKG,
        FilterDropReason::BelobogTarget => &FILTER_DROPS_BELOBOG,
        FilterDropReason::RejectedExactModule => &FILTER_DROPS_REJECTED_EXACT_MOD,
        FilterDropReason::TestModule => &FILTER_DROPS_TEST_MOD,
        FilterDropReason::RejectedModuleSubstring => &FILTER_DROPS_REJECTED_MOD_SUBSTR,
        FilterDropReason::TestFunction => &FILTER_DROPS_TEST_FN,
        FilterDropReason::UnverifiedModuleHint => &FILTER_DROPS_UNVERIFIED_HINT,
    };
    let n = counter.fetch_add(1, Ordering::Relaxed) + 1;
    // Log only on powers of two to keep journald bounded on high-volume corpora.
    if n.is_power_of_two() {
        eprintln!("[MissionFilter Drop] reason={} count={} sample_target={}", reason.as_str(), n, detail);
    }
}

impl FilterDropStats {
    pub fn snapshot() -> Self {
        let empty = FILTER_DROPS_EMPTY.load(Ordering::Relaxed);
        let sys = FILTER_DROPS_SYSTEM_ADDR.load(Ordering::Relaxed);
        let stdlib = FILTER_DROPS_STDLIB_TEST_PKG.load(Ordering::Relaxed);
        let belobog = FILTER_DROPS_BELOBOG.load(Ordering::Relaxed);
        let exact = FILTER_DROPS_REJECTED_EXACT_MOD.load(Ordering::Relaxed);
        let test_mod = FILTER_DROPS_TEST_MOD.load(Ordering::Relaxed);
        let substr = FILTER_DROPS_REJECTED_MOD_SUBSTR.load(Ordering::Relaxed);
        let test_fn = FILTER_DROPS_TEST_FN.load(Ordering::Relaxed);
        let hint = FILTER_DROPS_UNVERIFIED_HINT.load(Ordering::Relaxed);
        Self {
            empty_target: empty,
            system_or_test_address: sys,
            stdlib_or_compiler_test_package: stdlib,
            belobog_target: belobog,
            rejected_exact_module: exact,
            test_module: test_mod,
            rejected_module_substring: substr,
            test_function: test_fn,
            unverified_module_hint: hint,
            total_drops: empty + sys + stdlib + belobog + exact + test_mod + substr + test_fn + hint,
        }
    }

    pub fn reset() {
        FILTER_DROPS_EMPTY.store(0, Ordering::Relaxed);
        FILTER_DROPS_SYSTEM_ADDR.store(0, Ordering::Relaxed);
        FILTER_DROPS_STDLIB_TEST_PKG.store(0, Ordering::Relaxed);
        FILTER_DROPS_BELOBOG.store(0, Ordering::Relaxed);
        FILTER_DROPS_REJECTED_EXACT_MOD.store(0, Ordering::Relaxed);
        FILTER_DROPS_TEST_MOD.store(0, Ordering::Relaxed);
        FILTER_DROPS_REJECTED_MOD_SUBSTR.store(0, Ordering::Relaxed);
        FILTER_DROPS_TEST_FN.store(0, Ordering::Relaxed);
        FILTER_DROPS_UNVERIFIED_HINT.store(0, Ordering::Relaxed);
    }
}

pub fn get_filter_drop_stats() -> FilterDropStats {
    FilterDropStats::snapshot()
}

/// Canonical Sui DeFi / Oracle / Bridge protocol tokens accepted as verified production targets.
const VERIFIED_DEFI_PROTOCOL_TOKENS: &[&str] = &[
    "cetus",
    "deepbook",
    "navi",
    "scallop",
    "suilend",
    "bucket",
    "aftermath",
    "turbos",
    "kriya",
    "krya",
    "typus",
    "volo",
    "haedal",
    "bluefin",
    "flowx",
    "nemo",
    "pyth",
    "supra",
    "switchboard",
    "x_oracle",
    "xoracle",
    "wormhole",
];

/// Returns true if a normalized 64-hex Sui address belongs to Sui system/stdlib (`0x0..=0x8`)
/// or known test/compiler placeholder addresses (`0x42`, `0xdeadbeef`).
pub fn is_rejected_system_or_test_address(raw: &str) -> bool {
    let Some(norm) = normalize_sui_address(raw) else {
        return false;
    };
    let hex_body = norm.trim_start_matches("0x");
    // 0x0000...0000 through 0x0000...0008 (Move stdlib, Sui framework, Sui system, Clock, Random, DenyList, etc.)
    if let Ok(val) = u128::from_str_radix(hex_body, 16) {
        if val <= 0x8 || val == 0x42 || val == 0xdeadbeef {
            return true;
        }
    }
    false
}

/// Returns true when `pkg_hint` refers to a Sui stdlib, system, compiler-test,
/// calibration, or mock package that must NEVER enter production verification.
pub fn is_sui_stdlib_or_compiler_test_package(pkg_hint: &str) -> bool {
    let trimmed = pkg_hint.trim();
    if trimmed.is_empty() {
        return false;
    }
    if is_rejected_system_or_test_address(trimmed) {
        return true;
    }
    let pkg_l = trimmed.to_ascii_lowercase();
    if pkg_l.contains("belobog")
        || pkg_l.contains("defensive_audit")
        || pkg_l.contains("mock")
        || pkg_l.contains("calibration")
        || pkg_l.contains("fixture")
        || pkg_l.contains("test_helper")
        || pkg_l.contains("test_util")
        || pkg_l.contains("for_testing")
        || pkg_l.contains("shadow_canary")
        || pkg_l.contains("isolated_markets")
        || pkg_l.contains("tests/")
        || pkg_l.contains("tests\\")
        || pkg_l.contains("/tests")
        || pkg_l.contains("\\tests")
        || pkg_l.contains("fixtures/")
        || pkg_l.contains("fixtures\\")
        || pkg_l.contains("/fixtures")
        || pkg_l.contains("\\fixtures")
        || pkg_l == "specs"
        || pkg_l.ends_with("::specs")
        || pkg_l.ends_with("::0x6")
        || pkg_l.ends_with("::0x7")
    {
        return true;
    }

    for seg in pkg_l.split("::") {
        let s = seg.trim();
        if s.is_empty() {
            continue;
        }
        if is_rejected_system_or_test_address(s) {
            return true;
        }
        if REJECTED_PACKAGE_TOKENS.contains(&s) {
            return true;
        }
    }
    false
}

/// Returns Ok(()) if the target passes the production DeFi filter, or Err(reason) describing
/// why it was rejected.
pub fn check_production_defi_target(
    pkg_hint: &str,
    mod_name: &str,
    fn_name: &str,
) -> Result<(), FilterDropReason> {
    let mod_trimmed = mod_name.trim();
    let fn_trimmed = fn_name.trim();
    if mod_trimmed.is_empty() || fn_trimmed.is_empty() {
        return Err(FilterDropReason::EmptyTarget);
    }

    let pkg_l = pkg_hint.trim().to_ascii_lowercase();
    if pkg_l.contains("belobog") {
        return Err(FilterDropReason::BelobogTarget);
    }

    if is_rejected_system_or_test_address(pkg_hint.trim()) {
        return Err(FilterDropReason::SystemOrTestAddress);
    }

    if is_sui_stdlib_or_compiler_test_package(pkg_hint) {
        return Err(FilterDropReason::StdlibOrCompilerTestPackage);
    }

    if is_rejected_system_or_test_address(mod_trimmed) {
        return Err(FilterDropReason::SystemOrTestAddress);
    }

    let mod_l = mod_trimmed.to_ascii_lowercase();
    let fn_l = fn_trimmed.to_ascii_lowercase();

    if mod_l.contains("belobog") {
        return Err(FilterDropReason::BelobogTarget);
    }

    // Check module name segments (handles qualified forms like `0x2::display` or `pkg::specs`).
    for seg in mod_l.split("::") {
        let s = seg.trim();
        if s.is_empty() {
            continue;
        }
        if is_rejected_system_or_test_address(s) {
            return Err(FilterDropReason::SystemOrTestAddress);
        }
        if s.contains("belobog") {
            return Err(FilterDropReason::BelobogTarget);
        }
        if REJECTED_EXACT_MODULES.contains(&s) {
            return Err(FilterDropReason::RejectedExactModule);
        }
        if s.ends_with("_tests") || s.ends_with("_test") || s.starts_with("test_") {
            return Err(FilterDropReason::TestModule);
        }
    }

    if REJECTED_MODULE_SUBSTRINGS
        .iter()
        .any(|bad| mod_l.contains(bad))
    {
        return Err(FilterDropReason::RejectedModuleSubstring);
    }

    if fn_l.starts_with("test_")
        || fn_l.ends_with("_for_testing")
        || fn_l.ends_with("_test")
        || fn_l.ends_with("_tests")
        || fn_l.contains("for_testing")
        || fn_l.contains("movy_post_")
    {
        return Err(FilterDropReason::TestFunction);
    }

    Ok(())
}

/// Strict production DeFi target filter.
///
/// Rejects:
/// - All Sui stdlib/system/compiler-test packages (`0x1..0x8`, 64-hex padded forms,
///   `0x42`, `0xdeadbeef`, `::0x6`, `::0x7`, `::specs`).
/// - Module names containing `defensive_audit`, `mock`, `fixture`, `test_helper`,
///   `test_util`, `for_testing`, `returnrefs`, `bit_vector`, `display`,
///   `display_registry`, `sui_system`, or exact synthetic test/prover modules.
/// - Function names starting with `test_` or ending with `_for_testing` / `_test`.
///
/// Production DeFi modules such as `acl`, `constants`, `utils`, `factory`, `config`
/// of real protocols are accepted and not rejected by module name.
pub fn is_verified_production_defi_target(pkg_hint: &str, mod_name: &str, fn_name: &str) -> bool {
    match check_production_defi_target(pkg_hint, mod_name, fn_name) {
        Ok(()) => true,
        Err(reason) => {
            let detail = format!("{}::{}::{}", pkg_hint, mod_name, fn_name);
            record_filter_drop(reason, &detail);
            false
        }
    }
}

/// Checks whether a raw `module_id` absent from `canonical_module_nodes_bulk.jsonl`
/// explicitly names a verified production DeFi protocol rather than an internal/audit harness.
pub fn check_verified_defi_module_id_hint(mod_id: &str) -> Result<(), FilterDropReason> {
    let trimmed = mod_id.trim();
    if trimmed.is_empty() {
        return Err(FilterDropReason::EmptyTarget);
    }
    let lower = trimmed.to_ascii_lowercase();
    if lower.contains("belobog") {
        return Err(FilterDropReason::BelobogTarget);
    }
    if is_rejected_system_or_test_address(trimmed) {
        return Err(FilterDropReason::SystemOrTestAddress);
    }
    if is_sui_stdlib_or_compiler_test_package(trimmed) {
        return Err(FilterDropReason::StdlibOrCompilerTestPackage);
    }
    if REJECTED_MODULE_SUBSTRINGS
        .iter()
        .any(|bad| lower.contains(bad))
    {
        return Err(FilterDropReason::RejectedModuleSubstring);
    }
    if lower.starts_with("mod_")
        && !VERIFIED_DEFI_PROTOCOL_TOKENS
            .iter()
            .any(|tok| lower.contains(tok))
    {
        return Err(FilterDropReason::UnverifiedModuleHint);
    }
    if !VERIFIED_DEFI_PROTOCOL_TOKENS
        .iter()
        .any(|tok| lower.contains(tok))
    {
        return Err(FilterDropReason::UnverifiedModuleHint);
    }
    Ok(())
}

/// Checks whether a raw `module_id` absent from `canonical_module_nodes_bulk.jsonl`
/// explicitly names a verified production DeFi protocol rather than an internal/audit harness.
pub fn is_verified_defi_module_id_hint(mod_id: &str) -> bool {
    match check_verified_defi_module_id_hint(mod_id) {
        Ok(()) => true,
        Err(reason) => {
            record_filter_drop(reason, mod_id);
            false
        }
    }
}

/// Real measured hotspot record extracted from a live Movy worker's `output_latest/eval.json[l]`.
#[derive(Debug, Clone, PartialEq)]
pub struct LiveMovyHotspot {
    pub worker_target: String,
    pub code_fb_edges_hit: u64,
    pub code_fb_edges_total: u64,
    pub crashes_count: u64,
    pub priority_score: f64,
}

pub(crate) fn canonical_protocol_token(raw: &str) -> String {
    let alnum: String = raw
        .trim()
        .to_ascii_lowercase()
        .chars()
        .filter(|c| c.is_ascii_alphanumeric())
        .collect();
    if alnum.contains("cetus") || alnum.contains("w9clmm") {
        "cetus".to_string()
    } else if alnum.contains("navi") {
        "navi".to_string()
    } else if alnum.contains("deepbook") || alnum.contains("w10orderbook") {
        "deepbook".to_string()
    } else if alnum.contains("suilend") {
        "suilend".to_string()
    } else if alnum.contains("scallop") {
        "scallop".to_string()
    } else if alnum.contains("bucket") {
        "bucket".to_string()
    } else if alnum.contains("aftermath") {
        "aftermath".to_string()
    } else if alnum.contains("turbos") {
        "turbos".to_string()
    } else if alnum.contains("typus") {
        "typus".to_string()
    } else if alnum.contains("kriya") || alnum.contains("krya") {
        "kriya".to_string()
    } else if alnum.contains("volo") {
        "volo".to_string()
    } else if alnum.contains("haedal") {
        "haedal".to_string()
    } else if alnum.contains("bluefin") {
        "bluefin".to_string()
    } else if alnum.contains("flowx") {
        "flowx".to_string()
    } else if alnum.contains("nemo") {
        "nemo".to_string()
    } else if alnum.contains("pyth") {
        "pyth".to_string()
    } else if alnum.contains("supra") {
        "supra".to_string()
    } else if alnum.contains("switchboard") {
        "switchboard".to_string()
    } else if alnum.contains("xoracle") {
        "x_oracle".to_string()
    } else if alnum.contains("wormhole") {
        "wormhole".to_string()
    } else {
        alnum
    }
}

/// Normalizes a raw `doc_package_key` (e.g. `"DeepBook_v3"`, `"deepbook-v3"`, `"DEEPBOOK V3"`)
/// to a canonical lowercase-hyphen form for SBF prior lookup matching.
pub fn normalize_leontief_doc_key(raw: &str) -> String {
    raw.trim()
        .to_ascii_lowercase()
        .replace('_', "-")
        .replace(' ', "-")
}

fn strip_0x_prefix(s: &str) -> &str {
    let trimmed = s.trim();
    trimmed
        .strip_prefix("0x")
        .or_else(|| trimmed.strip_prefix("0X"))
        .unwrap_or(trimmed)
}

fn normalize_mod_fn_ident(raw: &str) -> String {
    raw.trim()
        .to_ascii_lowercase()
        .replace(['-', ' '], "_")
}

fn module_fn_matches_seed(p_mf: &str, seed_module: &str, seed_function: &str) -> bool {
    let p_mf_trimmed = p_mf.trim();
    if p_mf_trimmed.is_empty() {
        return false;
    }
    let seed_mod = seed_module.trim();
    let seed_fn = seed_function.trim();
    if seed_fn.is_empty() {
        return false;
    }
    let p_norm = normalize_mod_fn_ident(p_mf_trimmed);
    let seed_mod_norm = normalize_mod_fn_ident(seed_mod);
    let seed_mod_leaf = normalize_mod_fn_ident(
        seed_mod.rsplit("::").next().unwrap_or(seed_mod),
    );
    let seed_fn_norm = normalize_mod_fn_ident(seed_fn);

    let full_mod_fn = format!("{seed_mod_norm}::{seed_fn_norm}");
    let leaf_mod_fn = format!("{seed_mod_leaf}::{seed_fn_norm}");

    if p_norm == full_mod_fn || p_norm == leaf_mod_fn {
        return true;
    }
    if !p_norm.contains("::") && p_norm == seed_fn_norm {
        return true;
    }
    let full_suffix = format!("::{full_mod_fn}");
    let leaf_suffix = format!("::{leaf_mod_fn}");
    p_norm.ends_with(&full_suffix) || p_norm.ends_with(&leaf_suffix)
}

fn pick_best_leontief_prior<'a, F>(
    priors: &'a [LeontiefAtlasPrior],
    mut pred: F,
) -> Option<&'a LeontiefAtlasPrior>
where
    F: FnMut(&LeontiefAtlasPrior) -> bool,
{
    let mut best: Option<&'a LeontiefAtlasPrior> = None;
    for p in priors {
        if !pred(p) {
            continue;
        }
        if validate_and_cap_leontief_e1_prior(p, 0).is_none()
            || !to_leontief_prior_snapshot(p).passes_five_guards()
        {
            continue;
        }
        best = match best {
            None => Some(p),
            Some(cur) => {
                let p_score = if p.bounded_e1_prior.is_finite() {
                    p.bounded_e1_prior
                } else {
                    f64::NEG_INFINITY
                };
                let c_score = if cur.bounded_e1_prior.is_finite() {
                    cur.bounded_e1_prior
                } else {
                    f64::NEG_INFINITY
                };
                if p_score > c_score {
                    Some(p)
                } else {
                    Some(cur)
                }
            }
        };
    }
    best
}

/// Picks the protocol-representative baseline prior for non-exact function fallback.
///
/// `recompute_leontief_priors_from_graph` always emits the 17 canonical protocol baseline rows
/// first, followed by function-granular rows. Returning the first valid matching row prevents an
/// unmatched view/helper function from stealing the highest function-specific spike (`0.2000`)
/// of another sink function in the same protocol.
fn pick_protocol_baseline_leontief_prior<'a, F>(
    priors: &'a [LeontiefAtlasPrior],
    mut pred: F,
) -> Option<&'a LeontiefAtlasPrior>
where
    F: FnMut(&LeontiefAtlasPrior) -> bool,
{
    for p in priors {
        if !pred(p) {
            continue;
        }
        if validate_and_cap_leontief_e1_prior(p, 0).is_none()
            || !to_leontief_prior_snapshot(p).passes_five_guards()
        {
            continue;
        }
        return Some(p);
    }
    None
}

/// Matches a [`LeontiefAtlasPrior`] for a seed/target:
/// 1. Exact `move_package_digest` match (ignoring optional `0x`/`0X` prefix and ASCII case).
/// 2. Fallback to normalized `doc_package_key` (`normalize_leontief_doc_key`).
/// 3. Fallback to `canonical_protocol_token` if non-empty.
/// 4. For Sui oracle suite peers (`x_oracle`, `switchboard`, `supra`) without a dedicated row,
///    falls back to the canonical `pyth` oracle cluster baseline row rather than `None` (`0.2000` clamp).
pub fn match_leontief_prior_for_seed<'a>(
    priors: &'a [LeontiefAtlasPrior],
    package_digest: &str,
    target_protocol: &str,
) -> Option<&'a LeontiefAtlasPrior> {
    let seed_dig = strip_0x_prefix(package_digest);
    if !seed_dig.is_empty() {
        if let Some(hit) = pick_protocol_baseline_leontief_prior(priors, |p| {
            let p_dig = strip_0x_prefix(&p.move_package_digest);
            !p_dig.is_empty() && p_dig.eq_ignore_ascii_case(seed_dig)
        }) {
            return Some(hit);
        }
    }

    let norm_target = normalize_leontief_doc_key(target_protocol);
    if !norm_target.is_empty() {
        if let Some(hit) = pick_protocol_baseline_leontief_prior(priors, |p| {
            normalize_leontief_doc_key(&p.doc_package_key) == norm_target
        }) {
            return Some(hit);
        }
    }

    let target_tok = canonical_protocol_token(target_protocol);
    if !target_tok.is_empty() {
        if let Some(hit) = pick_protocol_baseline_leontief_prior(priors, |p| {
            canonical_protocol_token(&p.doc_package_key) == target_tok
        }) {
            return Some(hit);
        }
        if matches!(target_tok.as_str(), "x_oracle" | "switchboard" | "supra") {
            if let Some(hit) = pick_protocol_baseline_leontief_prior(priors, |p| {
                canonical_protocol_token(&p.doc_package_key) == "pyth"
            }) {
                return Some(hit);
            }
        }
    }

    None
}

/// Matches a [`LeontiefAtlasPrior`] for a full [`ConcreteExecutionSeed4D`]:
/// 1. Function-specific match on `(move_package_digest | normalize_leontief_doc_key | canonical_protocol_token)`
///    AND `module_fn`.
/// 2. Protocol-level fallback via [`match_leontief_prior_for_seed`] when `.sbf` stores only the
///    protocol's representative entry (e.g. `cetus-clmm::pool::swap` applied to
///    `Cetus::clmm_math::get_next_sqrt_price_a_up`, or `deepbook-v3::pool::borrow_flashloan_base`
///    applied to `DeepBook_v3::balance_manager::mint_deposit_cap`).
pub fn match_leontief_prior_for_seed_with_fn<'a>(
    priors: &'a [LeontiefAtlasPrior],
    seed: &ConcreteExecutionSeed4D,
) -> Option<&'a LeontiefAtlasPrior> {
    let seed_dig = strip_0x_prefix(&seed.package_digest);
    let seed_mod = seed.target_module.trim();
    let seed_fn = seed.target_function.trim();

    if !seed_dig.is_empty() {
        if let Some(hit) = pick_best_leontief_prior(priors, |p| {
            let p_dig = strip_0x_prefix(&p.move_package_digest);
            !p_dig.is_empty()
                && p_dig.eq_ignore_ascii_case(seed_dig)
                && module_fn_matches_seed(&p.module_fn, seed_mod, seed_fn)
        }) {
            return Some(hit);
        }
    }

    let norm_target = normalize_leontief_doc_key(&seed.target_protocol);
    if !norm_target.is_empty() {
        if let Some(hit) = pick_best_leontief_prior(priors, |p| {
            normalize_leontief_doc_key(&p.doc_package_key) == norm_target
                && module_fn_matches_seed(&p.module_fn, seed_mod, seed_fn)
        }) {
            return Some(hit);
        }
    }

    let target_tok = canonical_protocol_token(&seed.target_protocol);
    if !target_tok.is_empty() {
        if let Some(hit) = pick_best_leontief_prior(priors, |p| {
            canonical_protocol_token(&p.doc_package_key) == target_tok
                && module_fn_matches_seed(&p.module_fn, seed_mod, seed_fn)
        }) {
            return Some(hit);
        }
    }

    match_leontief_prior_for_seed(priors, &seed.package_digest, &seed.target_protocol)
}

/// Scans `movy_runs_dir` (e.g. `/mnt/disks/shadow-data/movy_runs`) for active Movy workers with
/// real validated `code_fb_edges_hit > 0` or `crashes_count > 0` (using `parse_movy_eval_metrics_file`;
/// never derives coverage from `executions_total`).
pub fn collect_live_movy_hotspots(movy_runs_dir: &Path) -> Vec<LiveMovyHotspot> {
    if !movy_runs_dir.is_dir() {
        return Vec::new();
    }
    let Ok(entries) = std::fs::read_dir(movy_runs_dir) else {
        return Vec::new();
    };
    let mut out = Vec::new();
    for entry in entries.flatten() {
        let dir = entry.path();
        if !dir.is_dir() {
            continue;
        }
        let Some(name) = dir.file_name().and_then(|s| s.to_str()) else {
            continue;
        };
        let name_lc = name.to_ascii_lowercase();
        if name_lc.starts_with("install_")
            || name_lc.starts_with("concolic_install")
            || name_lc.starts_with("movy_test_install")
            || name_lc.starts_with("backups")
            || name_lc.contains("belobog")
            || matches!(name_lc.as_str(), "movy_runs" | "smt_queue" | "tmp")
        {
            continue;
        }
        let latest = dir.join("output_latest");
        if !latest.is_dir() {
            continue;
        }

        let mut best_hit = 0u64;
        let mut best_total = 0u64;
        for fname in ["eval.json", "eval.jsonl"] {
            let p = latest.join(fname);
            if p.is_file() {
                if let Some(m) = parse_movy_eval_metrics_file(&p) {
                    if m.code_fb_valid {
                        let hit = m.validated_unique_edges;
                        let total = m.code_fb_edges_total.unwrap_or(0);
                        if hit > best_hit || (hit == best_hit && total > best_total) {
                            best_hit = hit;
                            best_total = total;
                        }
                    }
                }
            }
        }

        let mut crashes_count = 0u64;
        let eval_json_path = latest.join("eval.json");
        if let Ok(raw) = std::fs::read_to_string(&eval_json_path) {
            if let Ok(v) = serde_json::from_str::<serde_json::Value>(&raw) {
                if let Some(c) = v.get("crashes_count").and_then(|x| x.as_u64()) {
                    crashes_count = c;
                }
            }
        }

        if best_hit == 0 && crashes_count == 0 {
            continue;
        }
        let crash_bonus = if crashes_count > 0 { 0.60 } else { 0.0 };
        let cov_ratio = if best_total > 0 {
            (best_hit as f64 / best_total as f64).clamp(0.0, 1.0)
        } else {
            0.0
        };
        let cov_abs = (best_hit as f64 / 300.0).clamp(0.0, 0.40);
        let priority_score = (crash_bonus + cov_ratio * 0.40 + cov_abs).clamp(0.05, 1.0);
        out.push(LiveMovyHotspot {
            worker_target: name.to_string(),
            code_fb_edges_hit: best_hit,
            code_fb_edges_total: best_total,
            crashes_count,
            priority_score,
        });
    }

    out.sort_by(|a, b| {
        b.crashes_count
            .cmp(&a.crashes_count)
            .then_with(|| b.code_fb_edges_hit.cmp(&a.code_fb_edges_hit))
            .then_with(|| a.worker_target.cmp(&b.worker_target))
    });
    out
}

/// Expands live Movy hotspots (`crashes_count > 0` / high `code_fb_edges_hit`) into canonical
/// priority tokens plus coupled partner protocols/functions from `DomainKnowledgeIndex`.
pub fn expand_hotspot_and_coupling_priorities(
    hotspots: &[LiveMovyHotspot],
    knowledge_index: &DomainKnowledgeIndex,
) -> Vec<String> {
    let mut out = Vec::new();
    let mut push_unique = |tok: String| {
        let t = tok.trim().to_string();
        if !t.is_empty() && !out.iter().any(|x: &String| x.eq_ignore_ascii_case(&t)) {
            out.push(t);
        }
    };

    for h in hotspots.iter().take(6) {
        let wt_lc = h.worker_target.to_ascii_lowercase();
        let mut proto_tokens = Vec::new();
        if wt_lc.contains("turbos") || wt_lc.contains("bucket") || wt_lc.contains("aftermath") {
            proto_tokens.push("turbos".to_string());
            proto_tokens.push("bucket".to_string());
            proto_tokens.push("aftermath".to_string());
        } else {
            let p = canonical_protocol_token(&h.worker_target);
            if !p.is_empty() {
                proto_tokens.push(p);
            }
        }
        for p in proto_tokens {
            push_unique(p.clone());
            for partner in knowledge_index.coupled_partner_tokens_for_protocol(&p).into_iter().take(4) {
                push_unique(partner);
            }
        }
    }
    out.truncate(24);
    out
}

/// Evaluates whether a mission seed's target function (including `public(package)` / `private`
/// math helpers such as `integer_mate::math_u256::checked_shlw`) is externally callable through an
/// outer `public`/`entry` transaction entrypoint via `shadow_search_planner::CallGraphReachability::resolve`.
pub fn verify_mission_entrypoint_reachability(
    seed: &ConcreteExecutionSeed4D,
) -> shadow_search_planner::CallGraphReachability {
    use shadow_search_planner::{CallGraphReachability, MoveFunctionVisibility};

    let qualified = format!(
        "{}::{}::{}",
        seed.target_protocol.trim(),
        seed.target_module.trim(),
        seed.target_function.trim()
    );
    let mod_lc = seed.target_module.to_ascii_lowercase();
    let fn_lc = seed.target_function.to_ascii_lowercase();
    let is_internal_math_helper = fn_lc.contains("checked_shlw")
        || fn_lc.contains("mul_div")
        || fn_lc.contains("bit_shift")
        || fn_lc.starts_with("internal_")
        || mod_lc.contains("math_u256")
        || mod_lc.contains("full_math")
        || mod_lc.contains("sqrt_price");

    let target_visibility = if fn_lc.starts_with("private_") {
        MoveFunctionVisibility::Private
    } else if is_internal_math_helper {
        MoveFunctionVisibility::PublicPackage
    } else if fn_lc.contains("swap")
        || fn_lc.contains("liquidat")
        || fn_lc.contains("borrow")
        || fn_lc.contains("flash")
        || fn_lc.contains("deposit")
        || fn_lc.contains("withdraw")
    {
        MoveFunctionVisibility::Entry
    } else {
        MoveFunctionVisibility::Public
    };

    let mut call_path: Vec<String> = seed
        .ptb_commands
        .iter()
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
        .collect();
    if is_internal_math_helper && call_path.is_empty() {
        let proto_lc = seed.target_protocol.to_ascii_lowercase();
        if proto_lc.contains("cetus") {
            call_path.push("cetus_clmm::pool::swap".to_string());
            call_path.push(qualified.clone());
        } else if proto_lc.contains("navi") {
            call_path.push("navi_prime::lending::liquidate".to_string());
            call_path.push(qualified.clone());
        } else if proto_lc.contains("suilend") {
            call_path.push("suilend::lending_market::borrow".to_string());
            call_path.push(qualified.clone());
        } else if proto_lc.contains("scallop") {
            call_path.push("scallop::borrow::borrow".to_string());
            call_path.push(qualified.clone());
        }
    } else if !call_path.is_empty() && !call_path.iter().any(|p| p == &qualified) {
        call_path.push(qualified.clone());
    }

    CallGraphReachability::resolve(&qualified, target_visibility, &call_path)
}

/// Selected mission record returned by `select_next_adaptive_mission_idx`.
#[derive(Debug, Clone)]
pub struct AdaptiveMissionSelection {
    pub mission_idx: usize,
    pub mission_score: f64,
    pub total_visits: u64,
    pub fb_offset: f64,
    pub sophia_skipped: usize,
    pub graph_action_boost: f64,
    pub grounded_smt_capable: bool,
    pub admin_setup_filtered: bool,
}

/// Hard upper bound on the additive Graph-Analytik + Knowdit + DomainKnowledge action boost.
pub const MAX_GRAPH_ACTION_BOOST: f64 = 0.15;

/// Single ranked node from `<ipc_dir>/graph_analytics_summary.json#/top_katz_nodes`.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct KatzNodeEntry {
    pub module_key: String,
    pub protocol: String,
    pub katz_score: f64,
    pub rank: usize,
}

/// Shortest multi-hop attack path (`FlashLoan -> Sheaf/Oracle -> Pool/Lending`) from
/// `<ipc_dir>/graph_analytics_summary.json#/shortest_attack_paths`.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct ShortestAttackPathEntry {
    pub source: String,
    pub target: String,
    pub path: Vec<String>,
    pub hop_count: usize,
    pub path_risk_score: f64,
}

/// Cosine-kNN defect transfer target from
/// `<ipc_dir>/graph_analytics_summary.json#/knn_transfer_targets`.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct KnnTransferTargetEntry {
    pub target_module: String,
    pub protocol: String,
    pub knn_transfer_score: f64,
    pub is_graph_neighbor: bool,
    pub suggested_defect_classes: Vec<String>,
}

/// Cross-protocol bridge / articulation hub from
/// `<ipc_dir>/graph_analytics_summary.json#/bridge_hubs`.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct BridgeHubEntry {
    pub module_key: String,
    pub protocol: String,
    pub bridge_articulation_score: f64,
    pub is_articulation_point: bool,
}

/// Fail-closed parsed representation of `<effective_ipc_dir>/graph_analytics_summary.json`.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct GraphAnalyticsSummary {
    pub top_katz_nodes: Vec<KatzNodeEntry>,
    pub shortest_attack_paths: Vec<ShortestAttackPathEntry>,
    pub knn_transfer_targets: Vec<KnnTransferTargetEntry>,
    pub bridge_hubs: Vec<BridgeHubEntry>,
}

/// Fail-closed parsed representation of `<effective_ipc_dir>/knowdit_facts.json`.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct KnowditFactsSummary {
    pub flagged_modules: HashMap<String, usize>,
    pub flagged_protocols: HashMap<String, usize>,
    pub total_static_flags: usize,
}

/// Combined Graph-Analytik + Knowdit + DomainKnowledge action context for mission selection.
#[derive(Debug, Clone, Default)]
pub struct GraphActionContext {
    pub analytics: GraphAnalyticsSummary,
    pub knowdit_facts: KnowditFactsSummary,
    pub domain_hit_counts: HashMap<String, usize>,
    /// PKG-74: tree-sitter AST facts per module from `kuzu_cpg.db` (`StorageRouter::cpg_ast_fact_counts_cached`).
    pub cpg_ast_fact_counts: HashMap<String, usize>,
}

/// Per-mission component breakdown for `[GraphActionLoop]` logging and bounded scoring.
#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct GraphActionBoostBreakdown {
    pub katz: f64,
    pub knn: f64,
    pub attack_path: f64,
    pub bridge_hub: f64,
    pub knowdit_flags: usize,
    pub domain_hits: usize,
    pub cpg_ast_facts: usize,
    pub graph_action_boost: f64,
}

fn clean_graph_module_key(raw: &str) -> String {
    raw.trim()
        .to_ascii_lowercase()
        .replace(['-', ' '], "_")
}

fn split_proto_and_module(raw_key: &str) -> (String, String) {
    let cleaned = clean_graph_module_key(raw_key);
    let mut parts = cleaned.split("::").filter(|s| !s.is_empty());
    let first = parts.next().unwrap_or("");
    let second = parts.next().unwrap_or("");
    if !second.is_empty() {
        (canonical_protocol_token(first), second.to_string())
    } else {
        (canonical_protocol_token(first), first.to_string())
    }
}

fn module_key_matches_seed(raw_key: &str, seed: &ConcreteExecutionSeed4D) -> (bool, bool) {
    let trimmed = raw_key.trim();
    if trimmed.is_empty() {
        return (false, false);
    }
    let (key_proto, key_mod) = split_proto_and_module(trimmed);
    let seed_proto = canonical_protocol_token(&seed.target_protocol);
    let seed_mod = clean_graph_module_key(&seed.target_module);
    let key_lc = clean_graph_module_key(trimmed);

    let proto_match = !seed_proto.is_empty() && !key_proto.is_empty() && key_proto == seed_proto;
    let mod_match = !seed_mod.is_empty()
        && (key_mod == seed_mod
            || key_lc.ends_with(&format!("::{seed_mod}"))
            || key_lc.contains(&format!("::{seed_mod}::")));

    let exact_module = proto_match && mod_match;
    (exact_module, proto_match)
}

fn finite_nonneg(val: Option<&serde_json::Value>) -> f64 {
    val.and_then(|v| v.as_f64())
        .filter(|x| x.is_finite() && *x > 0.0)
        .unwrap_or(0.0)
}

fn parse_katz_nodes(root: &serde_json::Value) -> Vec<KatzNodeEntry> {
    let Some(arr) = root.get("top_katz_nodes").and_then(|v| v.as_array()) else {
        return Vec::new();
    };
    let mut out = Vec::with_capacity(arr.len());
    for (idx, item) in arr.iter().enumerate() {
        if let Some(s) = item.as_str() {
            let trimmed = s.trim();
            if !trimmed.is_empty() {
                let (proto, _) = split_proto_and_module(trimmed);
                out.push(KatzNodeEntry {
                    module_key: trimmed.to_string(),
                    protocol: proto,
                    katz_score: 1.0 / ((idx + 1) as f64),
                    rank: idx + 1,
                });
            }
            continue;
        }
        let module_key = item
            .get("module_key")
            .or_else(|| item.get("node"))
            .or_else(|| item.get("target_module"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_string();
        if module_key.is_empty() {
            continue;
        }
        let katz_score = finite_nonneg(item.get("katz_score").or_else(|| item.get("score")));
        let protocol = item
            .get("protocol")
            .and_then(|v| v.as_str())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| split_proto_and_module(&module_key).0);
        let rank = item
            .get("rank")
            .and_then(|v| v.as_u64())
            .map(|r| r as usize)
            .unwrap_or(idx + 1);
        out.push(KatzNodeEntry {
            module_key,
            protocol,
            katz_score,
            rank,
        });
    }
    out
}

fn parse_shortest_attack_paths(root: &serde_json::Value) -> Vec<ShortestAttackPathEntry> {
    let Some(arr) = root.get("shortest_attack_paths").and_then(|v| v.as_array()) else {
        return Vec::new();
    };
    let mut out = Vec::with_capacity(arr.len());
    for item in arr {
        if let Some(s) = item.as_str() {
            let nodes: Vec<String> = s
                .split("->")
                .map(|p| p.trim().to_string())
                .filter(|p| !p.is_empty())
                .collect();
            if nodes.len() >= 2 {
                let hops = nodes.len().saturating_sub(1);
                out.push(ShortestAttackPathEntry {
                    source: nodes.first().cloned().unwrap_or_default(),
                    target: nodes.last().cloned().unwrap_or_default(),
                    path: nodes,
                    hop_count: hops,
                    path_risk_score: 0.75,
                });
            }
            continue;
        }
        let mut path_nodes: Vec<String> = Vec::new();
        if let Some(p_arr) = item.get("path").and_then(|v| v.as_array()) {
            for p in p_arr {
                if let Some(s) = p.as_str() {
                    let t = s.trim();
                    if !t.is_empty() {
                        path_nodes.push(t.to_string());
                    }
                }
            }
        } else if let Some(p_str) = item.get("path").and_then(|v| v.as_str()) {
            for seg in p_str.split("->") {
                let t = seg.trim();
                if !t.is_empty() {
                    path_nodes.push(t.to_string());
                }
            }
        }
        let source = item
            .get("source")
            .and_then(|v| v.as_str())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .or_else(|| path_nodes.first().cloned())
            .unwrap_or_default();
        let target = item
            .get("target")
            .and_then(|v| v.as_str())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .or_else(|| path_nodes.last().cloned())
            .unwrap_or_default();
        if path_nodes.is_empty() && !source.is_empty() && !target.is_empty() {
            path_nodes.push(source.clone());
            path_nodes.push(target.clone());
        }
        if path_nodes.is_empty() {
            continue;
        }
        let hop_count = item
            .get("hop_count")
            .and_then(|v| v.as_u64())
            .map(|h| h as usize)
            .unwrap_or_else(|| path_nodes.len().saturating_sub(1).max(1));
        let path_risk_score =
            finite_nonneg(item.get("path_risk_score").or_else(|| item.get("risk_score")));
        out.push(ShortestAttackPathEntry {
            source,
            target,
            path: path_nodes,
            hop_count,
            path_risk_score,
        });
    }
    out
}

fn parse_knn_transfer_targets(root: &serde_json::Value) -> Vec<KnnTransferTargetEntry> {
    let Some(arr) = root.get("knn_transfer_targets").and_then(|v| v.as_array()) else {
        return Vec::new();
    };
    let mut out = Vec::with_capacity(arr.len());
    for (idx, item) in arr.iter().enumerate() {
        if let Some(s) = item.as_str() {
            let trimmed = s.trim();
            if !trimmed.is_empty() {
                let (proto, _) = split_proto_and_module(trimmed);
                out.push(KnnTransferTargetEntry {
                    target_module: trimmed.to_string(),
                    protocol: proto,
                    knn_transfer_score: (0.90 - idx as f64 * 0.04).clamp(0.20, 1.0),
                    is_graph_neighbor: false,
                    suggested_defect_classes: Vec::new(),
                });
            }
            continue;
        }
        let target_module = item
            .get("target_module")
            .or_else(|| item.get("module_key"))
            .or_else(|| item.get("target"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_string();
        if target_module.is_empty() {
            continue;
        }
        let protocol = item
            .get("protocol")
            .and_then(|v| v.as_str())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| split_proto_and_module(&target_module).0);
        let score = finite_nonneg(
            item.get("knn_transfer_score")
                .or_else(|| item.get("score"))
                .or_else(|| item.get("mean_cosine_similarity")),
        )
        .clamp(0.0, 1.0);
        let is_graph_neighbor = item
            .get("is_graph_neighbor")
            .and_then(|v| v.as_bool())
            .unwrap_or(false);
        let suggested_defect_classes = item
            .get("suggested_defect_classes")
            .and_then(|v| v.as_array())
            .map(|a| {
                a.iter()
                    .filter_map(|x| x.as_str().map(|s| s.trim().to_string()))
                    .filter(|s| !s.is_empty())
                    .collect()
            })
            .unwrap_or_default();
        out.push(KnnTransferTargetEntry {
            target_module,
            protocol,
            knn_transfer_score: score,
            is_graph_neighbor,
            suggested_defect_classes,
        });
    }
    out
}

fn parse_bridge_hubs(root: &serde_json::Value) -> Vec<BridgeHubEntry> {
    let Some(arr) = root.get("bridge_hubs").and_then(|v| v.as_array()) else {
        return Vec::new();
    };
    let mut out = Vec::with_capacity(arr.len());
    for item in arr {
        let module_key = item
            .get("module_key")
            .or_else(|| item.get("node"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_string();
        if module_key.is_empty() {
            continue;
        }
        let protocol = item
            .get("protocol")
            .and_then(|v| v.as_str())
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| split_proto_and_module(&module_key).0);
        let score = finite_nonneg(
            item.get("bridge_articulation_score")
                .or_else(|| item.get("score")),
        );
        let is_articulation_point = item
            .get("is_articulation_point")
            .and_then(|v| v.as_bool())
            .unwrap_or(false);
        out.push(BridgeHubEntry {
            module_key,
            protocol,
            bridge_articulation_score: score,
            is_articulation_point,
        });
    }
    out
}

/// Fail-closed loader for `<effective_ipc_dir>/graph_analytics_summary.json`.
/// Returns an empty summary on missing, unreadable, or malformed JSON.
pub fn load_graph_analytics_summary(ipc_dir: &Path) -> GraphAnalyticsSummary {
    let path = ipc_dir.join("graph_analytics_summary.json");
    let Ok(raw) = std::fs::read_to_string(&path) else {
        return GraphAnalyticsSummary::default();
    };
    let Ok(root) = serde_json::from_str::<serde_json::Value>(&raw) else {
        return GraphAnalyticsSummary::default();
    };
    if !root.is_object() {
        return GraphAnalyticsSummary::default();
    }
    GraphAnalyticsSummary {
        top_katz_nodes: parse_katz_nodes(&root),
        shortest_attack_paths: parse_shortest_attack_paths(&root),
        knn_transfer_targets: parse_knn_transfer_targets(&root),
        bridge_hubs: parse_bridge_hubs(&root),
    }
}

fn record_knowdit_flag(summary: &mut KnowditFactsSummary, raw_module_key: &str, raw_proto: &str, count: usize) {
    if count == 0 {
        return;
    }
    let cleaned_key = clean_graph_module_key(raw_module_key);
    let (inferred_proto, inferred_mod) = split_proto_and_module(raw_module_key);
    let proto = if !raw_proto.trim().is_empty() {
        canonical_protocol_token(raw_proto)
    } else {
        inferred_proto
    };
    if !proto.is_empty() && !inferred_mod.is_empty() && inferred_mod != proto {
        let canonical_key = format!("{proto}::{inferred_mod}");
        *summary.flagged_modules.entry(canonical_key).or_insert(0) += count;
    } else if !cleaned_key.is_empty() {
        *summary.flagged_modules.entry(cleaned_key).or_insert(0) += count;
    }
    if !proto.is_empty() {
        *summary.flagged_protocols.entry(proto).or_insert(0) += count;
    }
    summary.total_static_flags = summary.total_static_flags.saturating_add(count);
}

fn ingest_knowdit_flag_array(summary: &mut KnowditFactsSummary, arr: &[serde_json::Value]) {
    for item in arr {
        if let Some(s) = item.as_str() {
            record_knowdit_flag(summary, s, "", 1);
            continue;
        }
        let Some(obj) = item.as_object() else {
            continue;
        };
        let mod_key = obj
            .get("module_key")
            .or_else(|| obj.get("module"))
            .or_else(|| obj.get("target_module"))
            .or_else(|| obj.get("target"))
            .and_then(|v| v.as_str())
            .unwrap_or("");
        let proto = obj
            .get("protocol")
            .and_then(|v| v.as_str())
            .unwrap_or("");
        let cnt = obj
            .get("count")
            .or_else(|| obj.get("flags_count"))
            .or_else(|| obj.get("violations_count"))
            .and_then(|v| v.as_u64())
            .map(|c| c as usize)
            .unwrap_or(1);
        let combined = if !proto.is_empty() && !mod_key.is_empty() && !mod_key.contains("::") {
            format!("{proto}::{mod_key}")
        } else {
            mod_key.to_string()
        };
        record_knowdit_flag(summary, &combined, proto, cnt);
    }
}

/// Fail-closed loader for `<effective_ipc_dir>/knowdit_facts.json`
/// (`static_flags`, `flagged_modules`, `facts`, `knowdit_facts`, `findings`, `violations`, `targets`).
pub fn load_knowdit_facts_summary(ipc_dir: &Path) -> KnowditFactsSummary {
    let path = ipc_dir.join("knowdit_facts.json");
    let Ok(raw) = std::fs::read_to_string(&path) else {
        return KnowditFactsSummary::default();
    };
    let Ok(root) = serde_json::from_str::<serde_json::Value>(&raw) else {
        return KnowditFactsSummary::default();
    };
    let mut summary = KnowditFactsSummary::default();
    if let Some(arr) = root.as_array() {
        ingest_knowdit_flag_array(&mut summary, arr);
        return summary;
    }
    let Some(obj) = root.as_object() else {
        return summary;
    };

    if let Some(fm) = obj.get("flagged_modules") {
        if let Some(arr) = fm.as_array() {
            ingest_knowdit_flag_array(&mut summary, arr);
        } else if let Some(map) = fm.as_object() {
            for (k, v) in map {
                let cnt = v
                    .as_u64()
                    .map(|c| c as usize)
                    .or_else(|| v.as_array().map(|a| a.len()))
                    .or_else(|| v.as_bool().map(|b| usize::from(b)))
                    .unwrap_or(0);
                record_knowdit_flag(&mut summary, k, "", cnt);
            }
        }
    }

    for key in [
        "static_flags",
        "facts",
        "knowdit_facts",
        "findings",
        "violations",
    ] {
        if let Some(val) = obj.get(key) {
            if let Some(arr) = val.as_array() {
                ingest_knowdit_flag_array(&mut summary, arr);
            } else if let Some(map) = val.as_object() {
                for (k, v) in map {
                    let cnt = v
                        .as_u64()
                        .map(|c| c as usize)
                        .or_else(|| v.as_array().map(|a| a.len()))
                        .unwrap_or(0);
                    record_knowdit_flag(&mut summary, k, "", cnt);
                }
            }
        }
    }

    if let Some(targets) = obj.get("targets").and_then(|v| v.as_object()) {
        for (target_name, tval) in targets {
            let Some(tobj) = tval.as_object() else {
                continue;
            };
            let mod_key = tobj
                .get("module_key")
                .and_then(|v| v.as_str())
                .unwrap_or(target_name);
            let cnt = tobj
                .get("knowdit_facts")
                .and_then(|v| v.as_u64())
                .unwrap_or(0)
                .saturating_add(
                    tobj.get("skry_violations")
                        .and_then(|v| v.as_u64())
                        .unwrap_or(0),
                )
                .saturating_add(
                    tobj.get("move_scanner_findings")
                        .and_then(|v| v.as_u64())
                        .unwrap_or(0),
                ) as usize;
            record_knowdit_flag(&mut summary, mod_key, target_name, cnt);
        }
    }

    summary
}

/// Loads `graph_analytics_summary.json` and `knowdit_facts.json` fail-closed from `ipc_dir`.
pub fn load_graph_action_context(
    ipc_dir: &Path,
    domain_hit_counts: Option<HashMap<String, usize>>,
) -> GraphActionContext {
    GraphActionContext {
        analytics: load_graph_analytics_summary(ipc_dir),
        knowdit_facts: load_knowdit_facts_summary(ipc_dir),
        domain_hit_counts: domain_hit_counts.unwrap_or_default(),
        cpg_ast_fact_counts: HashMap::new(),
    }
}

/// Precomputes `DomainKnowledgeIndex` hit counts per seed target key (`proto::mod::fn`)
/// so mission selection incorporates domain knowledge in O(1) per iteration.
pub fn build_domain_hit_counts_for_seeds(
    seeds: &[ConcreteExecutionSeed4D],
    knowledge_index: &DomainKnowledgeIndex,
) -> HashMap<String, usize> {
    let mut map = HashMap::new();
    if !knowledge_index.is_loaded() {
        return map;
    }
    for seed in seeds {
        let key = format!(
            "{}::{}::{}",
            seed.target_protocol, seed.target_module, seed.target_function
        );
        if map.contains_key(&key) {
            continue;
        }
        let m = knowledge_index.match_for_target(
            &seed.target_protocol,
            &seed.target_module,
            &seed.target_function,
            &[],
        );
        let hits = m.matched_pattern_ids.len()
            + m.matched_group1_count
            + m.matched_coupling_ids.len();
        if hits > 0 {
            map.insert(key, hits);
        }
    }
    map
}

/// Computes the strictly bounded additive `graph_action_boost` (`0.0 ..= 0.15`) from:
/// - Katz-Leontief centrality (`top_katz_nodes`)
/// - Cosine-kNN defect transfer targets (`knn_transfer_targets`)
/// - Shortest multi-hop attack paths (`shortest_attack_paths`, e.g. `scallop -> cetus -> navi_prime`)
/// - Cross-protocol bridge hubs (`bridge_hubs`)
/// - Knowdit / Skry static flags (`knowdit_facts.json`)
/// - DomainKnowledge hit count
pub fn compute_graph_action_boost(
    ctx: &GraphActionContext,
    seed: &ConcreteExecutionSeed4D,
    visits: u64,
    domain_hits_override: Option<usize>,
) -> GraphActionBoostBreakdown {
    let max_katz = ctx
        .analytics
        .top_katz_nodes
        .iter()
        .map(|k| k.katz_score)
        .filter(|x| x.is_finite() && *x > 0.0)
        .fold(1.0f64, f64::max);

    let mut katz_signal = 0.0f64;
    for entry in &ctx.analytics.top_katz_nodes {
        let (exact_mod, proto_match) = module_key_matches_seed(&entry.module_key, seed);
        if !exact_mod && !proto_match {
            continue;
        }
        let norm = (entry.katz_score / max_katz).clamp(0.0, 1.0);
        let weight = if exact_mod { 1.0 } else { 0.55 };
        katz_signal = katz_signal.max(norm * weight);
    }

    let mut knn_signal = 0.0f64;
    for entry in &ctx.analytics.knn_transfer_targets {
        let (exact_mod, proto_match) = module_key_matches_seed(&entry.target_module, seed);
        if !exact_mod && !proto_match {
            continue;
        }
        let base = entry.knn_transfer_score.clamp(0.0, 1.0);
        let nb_bonus = if entry.is_graph_neighbor { 0.05 } else { 0.0 };
        let weight = if exact_mod { 1.0 } else { 0.50 };
        knn_signal = knn_signal.max(((base + nb_bonus).min(1.0)) * weight);
    }

    let mut attack_path_signal = 0.0f64;
    for entry in &ctx.analytics.shortest_attack_paths {
        let mut best_match_w = 0.0f64;
        for node in std::iter::once(&entry.source)
            .chain(std::iter::once(&entry.target))
            .chain(entry.path.iter())
        {
            let (exact_mod, proto_match) = module_key_matches_seed(node, seed);
            if exact_mod {
                best_match_w = 1.0;
                break;
            } else if proto_match {
                best_match_w = best_match_w.max(0.75);
            }
        }
        if best_match_w > 0.0 {
            let risk = if entry.path_risk_score > 0.0 {
                entry.path_risk_score.clamp(0.1, 1.0)
            } else {
                (1.0 / (entry.hop_count.max(1) as f64)).clamp(0.2, 1.0)
            };
            attack_path_signal = attack_path_signal.max(risk * best_match_w);
        }
    }

    let mut bridge_signal = 0.0f64;
    for entry in &ctx.analytics.bridge_hubs {
        let (exact_mod, proto_match) = module_key_matches_seed(&entry.module_key, seed);
        if !exact_mod && !proto_match {
            continue;
        }
        let norm = (entry.bridge_articulation_score / 4.0).clamp(0.0, 1.0);
        let art = if entry.is_articulation_point { 0.15 } else { 0.0 };
        let weight = if exact_mod { 1.0 } else { 0.50 };
        bridge_signal = bridge_signal.max(((norm + art).min(1.0)) * weight);
    }

    let seed_proto = canonical_protocol_token(&seed.target_protocol);
    let seed_mod = clean_graph_module_key(&seed.target_module);
    let canonical_mod_key = format!("{seed_proto}::{seed_mod}");
    let knowdit_flags = ctx
        .knowdit_facts
        .flagged_modules
        .get(&canonical_mod_key)
        .copied()
        .or_else(|| ctx.knowdit_facts.flagged_modules.get(&seed_mod).copied())
        .or_else(|| {
            ctx.knowdit_facts
                .flagged_protocols
                .get(&seed_proto)
                .copied()
        })
        .unwrap_or(0);

    let target_key = format!(
        "{}::{}::{}",
        seed.target_protocol, seed.target_module, seed.target_function
    );
    let domain_hits = domain_hits_override
        .or_else(|| ctx.domain_hit_counts.get(&target_key).copied())
        .or_else(|| ctx.domain_hit_counts.get(&canonical_mod_key).copied())
        .or_else(|| ctx.domain_hit_counts.get(&seed_proto).copied())
        .unwrap_or(0);

    let katz_contrib = katz_signal * 0.035;
    let knn_contrib = knn_signal * 0.055;
    let attack_path_contrib = attack_path_signal * 0.035;
    let bridge_contrib = bridge_signal * 0.015;
    let knowdit_contrib = if knowdit_flags > 0 {
        (0.015 + 0.005 * (knowdit_flags.min(4) as f64)).min(0.035)
    } else {
        0.0
    };
    let domain_contrib = if domain_hits > 0 {
        (0.005 * (domain_hits.min(4) as f64)).min(0.020)
    } else {
        0.0
    };
    // AST facts prove source grounding, not risk: a fixed, small tie-breaker only.
    let cpg_ast_facts = ctx
        .cpg_ast_fact_counts
        .get(&canonical_mod_key)
        .copied()
        .unwrap_or(0);
    let cpg_contrib = if cpg_ast_facts > 0 { 0.005 } else { 0.0 };

    let visit_decay = 1.0 / (1.0 + 0.35 * (visits as f64));
    let raw_total = (katz_contrib
        + knn_contrib
        + attack_path_contrib
        + bridge_contrib
        + knowdit_contrib
        + domain_contrib
        + cpg_contrib)
        * visit_decay;
    let bounded_boost = if raw_total.is_finite() {
        raw_total.clamp(0.0, MAX_GRAPH_ACTION_BOOST)
    } else {
        0.0
    };

    GraphActionBoostBreakdown {
        katz: katz_signal,
        knn: knn_signal,
        attack_path: attack_path_signal,
        bridge_hub: bridge_signal,
        knowdit_flags,
        domain_hits,
        cpg_ast_facts,
        graph_action_boost: bounded_boost,
    }
}

/// Formats the structured `[GraphActionLoop]` daemon log line.
pub fn format_graph_action_loop_log(
    seed: &ConcreteExecutionSeed4D,
    sbf_prior: f64,
    breakdown: &GraphActionBoostBreakdown,
) -> String {
    format!(
        "[GraphActionLoop] target={}::{}::{} sbf_prior={:.4} katz={:.4} knn={:.4} attack_path={:.4} knowdit_flags={} domain_hits={} cpg_ast_facts={} -> graph_action_boost={:.4}",
        seed.target_protocol,
        seed.target_module,
        seed.target_function,
        sbf_prior,
        breakdown.katz,
        breakdown.knn,
        breakdown.attack_path,
        breakdown.knowdit_flags,
        breakdown.domain_hits,
        breakdown.cpg_ast_facts,
        breakdown.graph_action_boost,
    )
}

/// Full-pool adaptive 5-memory-ring mission selector (moved out of `main.rs`).
///
/// Honors:
/// - Full 6-tuple `SophiaMissionKey` + legacy topology negative cache (invalidated on `package_digest` upgrade).
/// - Soft visit cap (`MAX_VISITS_SOFT_CAP = 3`) with rotation across tiers.
/// - Neo4j self-sorting Cypher priority boost, `neo4j_ucb1` graph priors (`F-54`), & MAP-Elites steering.
/// - Consecutive repeat penalty so the daemon never gets stuck on index 0.
#[allow(clippy::too_many_arguments)]
pub fn select_next_adaptive_mission_idx(
    dynamic_missions: &[ConcreteExecutionSeed4D],
    ordered_pools: &[(&str, &[usize])],
    iter_count: u64,
    last_mission_idx: Option<usize>,
    dry_run: bool,
    persisted_fb: &PersistedFeedbackState,
    node_visit_counts: &HashMap<usize, u64>,
    cypher_priority_candidates: &[String],
    tool_policy_version: &str,
) -> AdaptiveMissionSelection {
    select_next_adaptive_mission_idx_with_neo4j(
        dynamic_missions,
        ordered_pools,
        iter_count,
        last_mission_idx,
        dry_run,
        persisted_fb,
        node_visit_counts,
        cypher_priority_candidates,
        tool_policy_version,
        None,
    )
}

/// Header for the native Shadow Binary Format (`.sbf`).
#[repr(C)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct SbfHeader {
    pub magic: [u8; 16],
    pub snapshot_sha256: [u8; 32],
    pub checkpoint_seq: u64,
    pub published_at_ns: u64,
    pub record_count: u32,
}

pub const SBF_MAGIC: &[u8; 16] = b"SHADOW_SBF_V1\0\0\0";

/// Encodes `LeontiefAtlasPrior` records into native `.sbf` binary format.
pub fn encode_leontief_atlas_priors_sbf(
    priors: &[LeontiefAtlasPrior],
    snapshot_sha256: &[u8; 32],
    checkpoint_seq: u64,
    published_at_ns: u64,
) -> Vec<u8> {
    let mut buf = Vec::new();
    buf.extend_from_slice(SBF_MAGIC);
    buf.extend_from_slice(snapshot_sha256);
    buf.extend_from_slice(&checkpoint_seq.to_le_bytes());
    buf.extend_from_slice(&published_at_ns.to_le_bytes());
    buf.extend_from_slice(&(priors.len() as u32).to_le_bytes());

    for p in priors {
        let doc_bytes = p.doc_package_key.as_bytes();
        buf.extend_from_slice(&(doc_bytes.len() as u16).to_le_bytes());
        buf.extend_from_slice(doc_bytes);

        let dig_bytes = p.move_package_digest.as_bytes();
        buf.extend_from_slice(&(dig_bytes.len() as u16).to_le_bytes());
        buf.extend_from_slice(dig_bytes);

        let fn_bytes = p.module_fn.as_bytes();
        buf.extend_from_slice(&(fn_bytes.len() as u16).to_le_bytes());
        buf.extend_from_slice(fn_bytes);

        buf.extend_from_slice(&p.stage_effort_x.to_le_bytes());
        buf.extend_from_slice(&p.adjoint_y.to_le_bytes());
        buf.extend_from_slice(&p.bounded_e1_prior.to_le_bytes());
        buf.extend_from_slice(&p.spectral_radius_hat.to_le_bytes());
        buf.extend_from_slice(&p.kappa_cond.to_le_bytes());
        buf.push(if p.truncated { 1 } else { 0 });
    }
    buf.extend_from_slice(b"SBF_END1");
    let mut trailer_hasher = sha2::Sha256::new();
    trailer_hasher.update(&buf);
    buf.extend_from_slice(&trailer_hasher.finalize());
    buf
}

/// Parses native `.sbf` binary buffer with strict magic and bounds checking.
pub fn parse_leontief_atlas_priors_sbf(bytes: &[u8]) -> Result<(SbfHeader, Vec<LeontiefAtlasPrior>), String> {
    if bytes.len() < 68 {
        return Err("SBF buffer too small for header".to_string());
    }
    if &bytes[0..16] != SBF_MAGIC {
        return Err("Invalid SBF magic signature".to_string());
    }
    let mut snapshot_sha256 = [0u8; 32];
    snapshot_sha256.copy_from_slice(&bytes[16..48]);
    let checkpoint_seq = u64::from_le_bytes(bytes[48..56].try_into().unwrap());
    let published_at_ns = u64::from_le_bytes(bytes[56..64].try_into().unwrap());
    let record_count = u32::from_le_bytes(bytes[64..68].try_into().unwrap());

    let header = SbfHeader {
        magic: *SBF_MAGIC,
        snapshot_sha256,
        checkpoint_seq,
        published_at_ns,
        record_count,
    };

    let mut offset = 68;
    if (record_count as usize).saturating_mul(47) > bytes.len().saturating_sub(offset) {
        return Err("SBF record_count exceeds payload bounds".to_string());
    }
    let mut records = Vec::with_capacity(record_count as usize);

    for _ in 0..record_count {
        if offset + 2 > bytes.len() {
            return Err("SBF buffer truncated while reading doc_package_key length".to_string());
        }
        let doc_len = u16::from_le_bytes(bytes[offset..offset + 2].try_into().unwrap()) as usize;
        offset += 2;
        if offset + doc_len > bytes.len() {
            return Err("SBF buffer truncated while reading doc_package_key".to_string());
        }
        let doc_package_key = String::from_utf8_lossy(&bytes[offset..offset + doc_len]).to_string();
        offset += doc_len;

        if offset + 2 > bytes.len() {
            return Err("SBF buffer truncated while reading move_package_digest length".to_string());
        }
        let dig_len = u16::from_le_bytes(bytes[offset..offset + 2].try_into().unwrap()) as usize;
        offset += 2;
        if offset + dig_len > bytes.len() {
            return Err("SBF buffer truncated while reading move_package_digest".to_string());
        }
        let move_package_digest = String::from_utf8_lossy(&bytes[offset..offset + dig_len]).to_string();
        offset += dig_len;

        if offset + 2 > bytes.len() {
            return Err("SBF buffer truncated while reading module_fn length".to_string());
        }
        let fn_len = u16::from_le_bytes(bytes[offset..offset + 2].try_into().unwrap()) as usize;
        offset += 2;
        if offset + fn_len > bytes.len() {
            return Err("SBF buffer truncated while reading module_fn".to_string());
        }
        let module_fn = String::from_utf8_lossy(&bytes[offset..offset + fn_len]).to_string();
        offset += fn_len;

        if offset + 41 > bytes.len() {
            return Err("SBF buffer truncated while reading numeric fields".to_string());
        }
        let stage_effort_x = f64::from_le_bytes(bytes[offset..offset + 8].try_into().unwrap());
        offset += 8;
        let adjoint_y = f64::from_le_bytes(bytes[offset..offset + 8].try_into().unwrap());
        offset += 8;
        let bounded_e1_prior = f64::from_le_bytes(bytes[offset..offset + 8].try_into().unwrap());
        offset += 8;
        let spectral_radius_hat = f64::from_le_bytes(bytes[offset..offset + 8].try_into().unwrap());
        offset += 8;
        let kappa_cond = f64::from_le_bytes(bytes[offset..offset + 8].try_into().unwrap());
        offset += 8;
        let truncated = bytes[offset] != 0;
        offset += 1;

        records.push(LeontiefAtlasPrior {
            doc_package_key,
            move_package_digest,
            module_fn,
            stage_effort_x,
            adjoint_y,
            bounded_e1_prior,
            spectral_radius_hat,
            kappa_cond,
            truncated,
            imported_at_unix: 0,
            describes_code_at_cp: 0,
            modeled_effect_lag_ticks: 0,
        });
    }

    if bytes.len() != offset + 40 {
        return Err(format!(
            "SBF trailing byte count mismatch: expected 40-byte SBF_END1+SHA256 trailer, found {}",
            bytes.len().saturating_sub(offset)
        ));
    }
    if &bytes[offset..offset + 8] != b"SBF_END1" {
        return Err("Invalid SBF_END1 trailer sentinel".to_string());
    }
    let mut trailer_hasher = sha2::Sha256::new();
    trailer_hasher.update(&bytes[..offset + 8]);
    let expected_sha = trailer_hasher.finalize();
    if expected_sha.as_slice() != &bytes[offset + 8..offset + 40] {
        return Err("SBF trailer SHA-256 checksum mismatch".to_string());
    }

    Ok((header, records))
}

/// Extracts `snapshot_sha256` and `checkpoint_seq` metadata from raw Arrow IPC file bytes.
pub fn extract_arrow_ipc_generation_metadata(bytes: &[u8]) -> Option<(String, u64)> {
    if bytes.len() < 18
        || &bytes[0..8] != b"ARROW1\0\0"
        || &bytes[bytes.len() - 6..] != b"ARROW1"
    {
        return None;
    }
    let read_u16 = |buf: &[u8], off: usize| -> Option<u16> {
        Some(u16::from_le_bytes(buf.get(off..off.checked_add(2)?)?.try_into().ok()?))
    };
    let read_u32 = |buf: &[u8], off: usize| -> Option<u32> {
        Some(u32::from_le_bytes(buf.get(off..off.checked_add(4)?)?.try_into().ok()?))
    };
    let read_i32 = |buf: &[u8], off: usize| -> Option<i32> {
        Some(i32::from_le_bytes(buf.get(off..off.checked_add(4)?)?.try_into().ok()?))
    };

    // The first message in an Arrow IPC file is the Schema message. Parse its
    // FlatBuffers custom_metadata vector instead of confusing field names or
    // unrelated digit runs with KeyValue metadata.
    let continuation = read_u32(bytes, 8)?;
    let (meta_start, meta_len) = if continuation == 0xFFFF_FFFF {
        (12usize.checked_add(4)?, read_u32(bytes, 12)? as usize)
    } else {
        (12usize, continuation as usize)
    };
    if meta_len == 0 {
        return None;
    }
    let meta_end = meta_start.checked_add(meta_len)?;
    let meta = bytes.get(meta_start..meta_end)?;

    let get_field_off = |table_pos: usize, field_index: usize| -> Option<usize> {
        let vtable_offset = read_i32(meta, table_pos)? as i64;
        let vtable_pos_i64 = table_pos as i64 - vtable_offset;
        if vtable_pos_i64 < 0 {
            return None;
        }
        let vtable_pos = vtable_pos_i64 as usize;
        let vtable_len = read_u16(meta, vtable_pos)? as usize;
        let entry_offset = 4usize.checked_add(field_index.checked_mul(2)?)?;
        if entry_offset.checked_add(2)? > vtable_len {
            return None;
        }
        let offset_in_table = read_u16(meta, vtable_pos.checked_add(entry_offset)?)? as usize;
        if offset_in_table == 0 {
            None
        } else {
            let field_pos = table_pos.checked_add(offset_in_table)?;
            (field_pos < meta.len()).then_some(field_pos)
        }
    };
    let get_subtable_pos = |table_pos: usize, field_index: usize| -> Option<usize> {
        let field_pos = get_field_off(table_pos, field_index)?;
        field_pos.checked_add(read_u32(meta, field_pos)? as usize)
    };
    let get_vector_pos = |table_pos: usize, field_index: usize| -> Option<(usize, usize)> {
        let field_pos = get_field_off(table_pos, field_index)?;
        let vector_start = field_pos.checked_add(read_u32(meta, field_pos)? as usize)?;
        let count = read_u32(meta, vector_start)? as usize;
        Some((vector_start.checked_add(4)?, count))
    };
    let read_string = |string_ref_pos: usize| -> Option<String> {
        let string_pos = string_ref_pos.checked_add(read_u32(meta, string_ref_pos)? as usize)?;
        let len = read_u32(meta, string_pos)? as usize;
        let content_start = string_pos.checked_add(4)?;
        let content_end = content_start.checked_add(len)?;
        String::from_utf8(meta.get(content_start..content_end)?.to_vec()).ok()
    };

    let root_pos = read_u32(meta, 0)? as usize;
    let header_type = get_field_off(root_pos, 1)
        .and_then(|position| meta.get(position))
        .copied()
        .unwrap_or(0);
    if header_type != 1 {
        return None;
    }
    let schema_pos = get_subtable_pos(root_pos, 2)?;
    let (metadata_start, metadata_count) = get_vector_pos(schema_pos, 2)?;
    let mut snapshot_sha256: Option<String> = None;
    let mut checkpoint_seq: Option<u64> = None;
    for index in 0..metadata_count {
        let key_value_ref = metadata_start.checked_add(index.checked_mul(4)?)?;
        let key_value_pos = key_value_ref.checked_add(read_u32(meta, key_value_ref)? as usize)?;
        let (Some(key_ref), Some(value_ref)) = (
            get_field_off(key_value_pos, 0),
            get_field_off(key_value_pos, 1),
        ) else {
            continue;
        };
        let key = read_string(key_ref)?;
        let value = read_string(value_ref)?;
        if key == "snapshot_sha256" {
            snapshot_sha256 = Some(value);
        } else if key == "checkpoint_seq" {
            checkpoint_seq = value.parse::<u64>().ok();
        }
    }
    let sha_str = snapshot_sha256?;
    if sha_str.len() != 64 || !sha_str.bytes().all(|byte| byte.is_ascii_hexdigit()) {
        return None;
    }
    let cp_seq = checkpoint_seq?;
    if cp_seq == 0 {
        return None;
    }
    Some((sha_str, cp_seq))
}

/// Identifies known calibration harnesses, historical test suites, or patched vulnerability targets.
/// In live audit mode (`!dry_run`), these must be quarantined and excluded prior to mission selection
/// so that only fresh live runtime defects are prioritized and counted (`E2` without `$100`-gate).
pub fn is_known_calibration_or_patched_historical_target(
    target_protocol: &str,
    target_module: &str,
    property_id: &str,
    package_digest: &str,
) -> bool {
    let check_str = |s: &str| {
        let trimmed = s.trim();
        if trimmed.is_empty() {
            return false;
        }
        let upper = trimmed.to_ascii_uppercase();
        if upper == "DOM-CETUS-002"
            || upper == "DOM-CETUS-SHLW-001"
            || upper == "DOM-NAVI-001"
            || upper == "DOM-MOVE-VERIF-CFG-002"
            || upper.starts_with("CALIB-")
            || upper.contains("_VULN_V1")
            || upper.ends_with("_VULN_V1")
        {
            return true;
        }
        for n in 1..=16 {
            if upper == format!("CALIB-{:02}", n) || upper == format!("CALIB-{}", n) {
                return true;
            }
        }
        false
    };

    check_str(target_protocol)
        || check_str(target_module)
        || check_str(property_id)
        || check_str(package_digest)
}

/// Loads validated, bounded Leontief + Quality Atlas E1 priors from `ipc_dir`.
/// Prioritizes binary `.sbf` and `.arrow` first with generation checking, falling back
/// to legacy JSON only when binary buffers are absent.
/// Pure Safe-Rust Apache Arrow IPC File v2 reader for `leontief_atlas_priors.arrow`
/// (Zero-subprocess, zero external crate dependencies, FlatBuffers compliant).
pub fn parse_leontief_atlas_priors_arrow_ipc(
    bytes: &[u8],
) -> Result<(Option<String>, Option<u64>, Vec<LeontiefAtlasPrior>), String> {
    if bytes.len() < 18 {
        return Err("Arrow IPC file too small (must be at least 18 bytes)".to_string());
    }
    if &bytes[0..8] != b"ARROW1\0\0" {
        return Err("Invalid Arrow IPC magic header (expected b\"ARROW1\\0\\0\")".to_string());
    }
    if &bytes[bytes.len() - 6..] != b"ARROW1" {
        return Err("Invalid Arrow IPC magic footer (expected b\"ARROW1\")".to_string());
    }

    let mut pos = 8;
    let mut schema_fields: Vec<(String, u8)> = Vec::new();
    let mut snapshot_sha256: Option<String> = None;
    let mut checkpoint_seq: Option<u64> = None;
    let mut records: Vec<LeontiefAtlasPrior> = Vec::new();

    let read_u16 = |buf: &[u8], off: usize| -> Result<u16, String> {
        buf.get(off..off + 2)
            .map(|s| u16::from_le_bytes(s.try_into().unwrap()))
            .ok_or_else(|| "Unexpected EOF reading u16 in Arrow FlatBuffer".to_string())
    };
    let read_u32 = |buf: &[u8], off: usize| -> Result<u32, String> {
        buf.get(off..off + 4)
            .map(|s| u32::from_le_bytes(s.try_into().unwrap()))
            .ok_or_else(|| "Unexpected EOF reading u32 in Arrow FlatBuffer".to_string())
    };
    let read_i32 = |buf: &[u8], off: usize| -> Result<i32, String> {
        buf.get(off..off + 4)
            .map(|s| i32::from_le_bytes(s.try_into().unwrap()))
            .ok_or_else(|| "Unexpected EOF reading i32 in Arrow FlatBuffer".to_string())
    };
    let read_i64 = |buf: &[u8], off: usize| -> Result<i64, String> {
        buf.get(off..off + 8)
            .map(|s| i64::from_le_bytes(s.try_into().unwrap()))
            .ok_or_else(|| "Unexpected EOF reading i64 in Arrow FlatBuffer".to_string())
    };
    let read_f64 = |buf: &[u8], off: usize| -> Result<f64, String> {
        buf.get(off..off + 8)
            .map(|s| f64::from_le_bytes(s.try_into().unwrap()))
            .ok_or_else(|| "Unexpected EOF reading f64 in Arrow FlatBuffer".to_string())
    };

    let get_field_off = |meta: &[u8], table_pos: usize, fidx: usize| -> Result<Option<usize>, String> {
        let vtable_off = read_i32(meta, table_pos)? as i64;
        let vtable_pos_i64 = table_pos as i64 - vtable_off;
        if vtable_pos_i64 < 0 || vtable_pos_i64 as usize + 4 > meta.len() {
            return Err("vtable position out of bounds".to_string());
        }
        let vtable_pos = vtable_pos_i64 as usize;
        let vtable_len = read_u16(meta, vtable_pos)? as usize;
        let field_entry_offset = 4 + fidx * 2;
        if field_entry_offset + 2 > vtable_len {
            return Ok(None);
        }
        let offset_in_table = read_u16(meta, vtable_pos + field_entry_offset)? as usize;
        if offset_in_table == 0 {
            Ok(None)
        } else {
            Ok(Some(table_pos + offset_in_table))
        }
    };

    let get_subtable_pos = |meta: &[u8], table_pos: usize, fidx: usize| -> Result<Option<usize>, String> {
        if let Some(field_pos) = get_field_off(meta, table_pos, fidx)? {
            let rel_offset = read_u32(meta, field_pos)? as usize;
            Ok(Some(field_pos + rel_offset))
        } else {
            Ok(None)
        }
    };

    let get_vector_pos = |meta: &[u8], table_pos: usize, fidx: usize| -> Result<Option<(usize, usize)>, String> {
        if let Some(field_pos) = get_field_off(meta, table_pos, fidx)? {
            let rel_offset = read_u32(meta, field_pos)? as usize;
            let vec_start = field_pos + rel_offset;
            let count = read_u32(meta, vec_start)? as usize;
            Ok(Some((vec_start + 4, count)))
        } else {
            Ok(None)
        }
    };

    let read_string = |meta: &[u8], str_ref_pos: usize| -> Result<String, String> {
        let rel_offset = read_u32(meta, str_ref_pos)? as usize;
        let str_pos = str_ref_pos + rel_offset;
        let len = read_u32(meta, str_pos)? as usize;
        let s_bytes = meta
            .get(str_pos + 4..str_pos + 4 + len)
            .ok_or_else(|| "String bytes truncated in Arrow FlatBuffer".to_string())?;
        String::from_utf8(s_bytes.to_vec())
            .map_err(|e| format!("Invalid UTF-8 in Arrow string: {}", e))
    };

    while pos < bytes.len() - 6 {
        let cont = read_u32(bytes, pos)?;
        let (prefix_len, meta_len) = if cont == 0xFFFF_FFFF {
            (8, read_u32(bytes, pos + 4)? as usize)
        } else {
            (4, cont as usize)
        };
        if meta_len == 0 {
            // End of stream indicator
            break;
        }

        let meta_start = pos + prefix_len;
        let meta_end = meta_start
            .checked_add(meta_len)
            .ok_or_else(|| "Arrow metadata length overflow".to_string())?;
        let meta = bytes
            .get(meta_start..meta_end)
            .ok_or_else(|| "Truncated message metadata".to_string())?;

        let root_pos = read_u32(meta, 0)? as usize;
        let header_type = if let Some(ht_pos) = get_field_off(meta, root_pos, 1)? {
            *meta.get(ht_pos).unwrap_or(&0)
        } else {
            0
        };

        let body_len = if let Some(bl_pos) = get_field_off(meta, root_pos, 3)? {
            let raw_bl = read_i64(meta, bl_pos)?;
            if raw_bl < 0 {
                return Err("Negative Arrow message body length".to_string());
            }
            raw_bl as usize
        } else {
            0
        };

        let body_start = meta_end;
        let body_end = body_start
            .checked_add(body_len)
            .ok_or_else(|| "Arrow message body length overflow".to_string())?;
        let body = bytes
            .get(body_start..body_end)
            .ok_or_else(|| "Truncated message body".to_string())?;

        if header_type == 1 {
            // MessageHeader::Schema
            if let Some(schema_pos) = get_subtable_pos(meta, root_pos, 2)? {
                // Read fields (field 1 in Schema)
                if let Some((fields_start, n_fields)) = get_vector_pos(meta, schema_pos, 1)? {
                    for i in 0..n_fields {
                        let f_ref = fields_start + i * 4;
                        let rel_f = read_u32(meta, f_ref)? as usize;
                        let f_pos = f_ref + rel_f;
                        if let Some(name_ref) = get_field_off(meta, f_pos, 0)? {
                            let name = read_string(meta, name_ref)?;
                            let type_id = if let Some(t_pos) = get_field_off(meta, f_pos, 2)? {
                                *meta.get(t_pos).unwrap_or(&0)
                            } else {
                                0
                            };
                            schema_fields.push((name, type_id));
                        }
                    }
                }
                // Read custom_metadata (field 2 in Schema)
                if let Some((meta_start, n_meta)) = get_vector_pos(meta, schema_pos, 2)? {
                    for i in 0..n_meta {
                        let kv_ref = meta_start + i * 4;
                        let rel_kv = read_u32(meta, kv_ref)? as usize;
                        let kv_pos = kv_ref + rel_kv;
                        let k = if let Some(k_ref) = get_field_off(meta, kv_pos, 0)? {
                            read_string(meta, k_ref)?
                        } else {
                            String::new()
                        };
                        let v = if let Some(v_ref) = get_field_off(meta, kv_pos, 1)? {
                            read_string(meta, v_ref)?
                        } else {
                            String::new()
                        };
                        if k == "snapshot_sha256" {
                            snapshot_sha256 = Some(v);
                        } else if k == "checkpoint_seq" {
                            checkpoint_seq = v.parse::<u64>().ok();
                        }
                    }
                }
            }
        } else if header_type == 3 {
            // MessageHeader::RecordBatch
            if let Some(rb_pos) = get_subtable_pos(meta, root_pos, 2)? {
                let n_rows = if let Some(len_pos) = get_field_off(meta, rb_pos, 0)? {
                    read_i64(meta, len_pos)? as usize
                } else {
                    0
                };

                let mut buffers: Vec<(usize, usize)> = Vec::new();
                if let Some((buf_vec_start, n_bufs)) = get_vector_pos(meta, rb_pos, 2)? {
                    for i in 0..n_bufs {
                        let b_off = buf_vec_start + i * 16;
                        let offset = read_i64(meta, b_off)? as usize;
                        let length = read_i64(meta, b_off + 8)? as usize;
                        buffers.push((offset, length));
                    }
                }

                // Decode columns according to schema_fields
                let mut str_cols: std::collections::HashMap<String, Vec<String>> = std::collections::HashMap::new();
                let mut f64_cols: std::collections::HashMap<String, Vec<f64>> = std::collections::HashMap::new();
                let mut i64_cols: std::collections::HashMap<String, Vec<i64>> = std::collections::HashMap::new();
                let mut bool_cols: std::collections::HashMap<String, Vec<bool>> = std::collections::HashMap::new();

                let mut buf_idx = 0;
                for (col_name, type_id) in &schema_fields {
                    // Arrow FlatBuffers Type enum (Schema.fbs):
                    // 1 = Null (0 buffers)
                    // 4 = Binary, 5 = Utf8, 19 = LargeBinary, 20 = LargeUtf8 (3 buffers: validity, offsets, data)
                    // 2 = Int, 3 = FloatingPoint, 6 = Bool, 7 = Decimal, 8 = Date, 9 = Time,
                    // 10 = Timestamp, 11 = Interval, 15 = FixedSizeBinary, 18 = Duration (2 buffers: validity, data)
                    let is_var_len = *type_id == 4
                        || *type_id == 5
                        || *type_id == 19
                        || *type_id == 20
                        || matches!(
                            col_name.as_str(),
                            "doc_package_key"
                                | "move_package_digest"
                                | "module_fn"
                                | "target_key"
                                | "protocol_slug"
                                | "target_id"
                                | "mission_id"
                                | "recommended_arm"
                                | "imported_at"
                                | "describes_code_at"
                                | "modeled_effect_lag"
                                | "hdc_hv64_hex"
                                | "snapshot_sha256"
                        );
                    let stride = if is_var_len {
                        3
                    } else if *type_id == 1 {
                        0
                    } else {
                        2
                    };

                    if buf_idx + stride > buffers.len() {
                        return Err(format!(
                            "Arrow IPC RecordBatch truncated: column '{}' requires {} buffers but only {} remain",
                            col_name,
                            stride,
                            buffers.len().saturating_sub(buf_idx)
                        ));
                    }

                    match col_name.as_str() {
                        "doc_package_key" | "move_package_digest" | "module_fn" | "snapshot_sha256" => {
                            let _v_buf = buffers[buf_idx];
                            let o_buf = buffers[buf_idx + 1];
                            let d_buf = buffers[buf_idx + 2];

                            let offsets_slice = body
                                .get(o_buf.0..o_buf.0 + o_buf.1)
                                .ok_or_else(|| format!("Offsets buffer out of bounds for column {}", col_name))?;
                            let data_slice = body
                                .get(d_buf.0..d_buf.0 + d_buf.1)
                                .ok_or_else(|| format!("Data buffer out of bounds for column {}", col_name))?;

                            let is_large = *type_id == 20
                                || (offsets_slice.len() >= (n_rows + 1) * 8
                                    && offsets_slice.len() != (n_rows + 1) * 4);

                            let mut col_vals: Vec<String> = Vec::with_capacity(n_rows);
                            for r in 0..n_rows {
                                let (start, end) = if is_large {
                                    let start = read_i64(offsets_slice, r * 8)? as usize;
                                    let end = read_i64(offsets_slice, (r + 1) * 8)? as usize;
                                    (start, end)
                                } else {
                                    let start = read_i32(offsets_slice, r * 4)? as usize;
                                    let end = read_i32(offsets_slice, (r + 1) * 4)? as usize;
                                    (start, end)
                                };
                                if start > end || end > data_slice.len() {
                                    return Err(format!(
                                        "String offset out of bounds in row {} of column {} (start={}, end={}, len={})",
                                        r, col_name, start, end, data_slice.len()
                                    ));
                                }
                                let s_bytes = &data_slice[start..end];
                                col_vals.push(String::from_utf8_lossy(s_bytes).to_string());
                            }
                            str_cols.insert(col_name.clone(), col_vals);
                        }
                        "stage_effort_x" | "adjoint_y" | "bounded_e1_prior" | "e1_prior_bonus"
                        | "spectral_radius_hat" | "kappa_cond" | "condition_number" => {
                            let _v_buf = buffers[buf_idx];
                            let d_buf = buffers[buf_idx + 1];

                            let data_slice = body
                                .get(d_buf.0..d_buf.0 + d_buf.1)
                                .ok_or_else(|| format!("Values buffer out of bounds for column {}", col_name))?;

                            let mut col_vals: Vec<f64> = Vec::with_capacity(n_rows);
                            if data_slice.len() >= n_rows * 8 {
                                for r in 0..n_rows {
                                    let val = read_f64(data_slice, r * 8)?;
                                    col_vals.push(val);
                                }
                            } else if data_slice.len() >= n_rows * 4 {
                                for r in 0..n_rows {
                                    let s = data_slice
                                        .get(r * 4..r * 4 + 4)
                                        .ok_or_else(|| "Float slice bounds".to_string())?;
                                    let val = f32::from_le_bytes(s.try_into().unwrap()) as f64;
                                    col_vals.push(val);
                                }
                            } else if n_rows > 0 {
                                return Err(format!("Values buffer truncated for float column {}", col_name));
                            }
                            f64_cols.insert(col_name.clone(), col_vals);
                        }
                        "checkpoint_seq" | "imported_at_unix" | "describes_code_at_cp" | "modeled_effect_lag_ticks" => {
                            let _v_buf = buffers[buf_idx];
                            let d_buf = buffers[buf_idx + 1];

                            let data_slice = body
                                .get(d_buf.0..d_buf.0 + d_buf.1)
                                .ok_or_else(|| format!("Values buffer out of bounds for column {}", col_name))?;

                            let mut col_vals: Vec<i64> = Vec::with_capacity(n_rows);
                            if data_slice.len() >= n_rows * 8 {
                                for r in 0..n_rows {
                                    let val = read_i64(data_slice, r * 8)?;
                                    col_vals.push(val);
                                }
                            } else if data_slice.len() >= n_rows * 4 {
                                for r in 0..n_rows {
                                    let val = read_i32(data_slice, r * 4)? as i64;
                                    col_vals.push(val);
                                }
                            } else if data_slice.len() >= n_rows * 2 {
                                for r in 0..n_rows {
                                    let val = read_u16(data_slice, r * 2)? as i16 as i64;
                                    col_vals.push(val);
                                }
                            } else if data_slice.len() >= n_rows {
                                for r in 0..n_rows {
                                    let val = data_slice[r] as i8 as i64;
                                    col_vals.push(val);
                                }
                            } else if n_rows > 0 {
                                return Err(format!("Values buffer truncated for int column {}", col_name));
                            }
                            i64_cols.insert(col_name.clone(), col_vals);
                        }
                        "truncated" => {
                            let _v_buf = buffers[buf_idx];
                            let d_buf = buffers[buf_idx + 1];

                            let data_slice = body
                                .get(d_buf.0..d_buf.0 + d_buf.1)
                                .ok_or_else(|| format!("Bitpack buffer out of bounds for column {}", col_name))?;

                            let needed_bytes = (n_rows + 7) / 8;
                            if data_slice.len() < needed_bytes {
                                return Err(format!(
                                    "Bitpack buffer truncated for bool column {} (needed {}, got {})",
                                    col_name,
                                    needed_bytes,
                                    data_slice.len()
                                ));
                            }

                            let mut col_vals: Vec<bool> = Vec::with_capacity(n_rows);
                            for r in 0..n_rows {
                                let byte_idx = r / 8;
                                let bit_idx = r % 8;
                                let is_set = data_slice
                                    .get(byte_idx)
                                    .map(|b| ((b >> bit_idx) & 1) != 0)
                                    .unwrap_or(false);
                                col_vals.push(is_set);
                            }
                            bool_cols.insert(col_name.clone(), col_vals);
                        }
                        _ => {}
                    }
                    buf_idx += stride;
                }

                if buf_idx != buffers.len() {
                    return Err(format!(
                        "Arrow IPC RecordBatch buffer mismatch: consumed {} buffers across {} fields, but RecordBatch declared {} buffers",
                        buf_idx,
                        schema_fields.len(),
                        buffers.len()
                    ));
                }

                // Assemble LeontiefAtlasPrior structs
                for r in 0..n_rows {
                    let doc_package_key = str_cols
                        .get("doc_package_key")
                        .and_then(|v| v.get(r))
                        .cloned()
                        .unwrap_or_default();
                    let move_package_digest = str_cols
                        .get("move_package_digest")
                        .and_then(|v| v.get(r))
                        .cloned()
                        .unwrap_or_default();
                    let module_fn = str_cols
                        .get("module_fn")
                        .and_then(|v| v.get(r))
                        .cloned()
                        .unwrap_or_default();
                    let stage_effort_x = f64_cols
                        .get("stage_effort_x")
                        .and_then(|v| v.get(r))
                        .copied()
                        .unwrap_or(f64::NAN);
                    let adjoint_y = f64_cols
                        .get("adjoint_y")
                        .and_then(|v| v.get(r))
                        .copied()
                        .unwrap_or(f64::NAN);
                    let bounded_e1_prior = f64_cols
                        .get("bounded_e1_prior")
                        .or_else(|| f64_cols.get("e1_prior_bonus"))
                        .and_then(|v| v.get(r))
                        .copied()
                        .unwrap_or(0.0);
                    // Missing stability columns stay NaN so the five guards reject the row.
                    let spectral_radius_hat = f64_cols
                        .get("spectral_radius_hat")
                        .and_then(|v| v.get(r))
                        .copied()
                        .unwrap_or(f64::NAN);
                    let kappa_cond = f64_cols
                        .get("kappa_cond")
                        .or_else(|| f64_cols.get("condition_number"))
                        .and_then(|v| v.get(r))
                        .copied()
                        .unwrap_or(f64::NAN);
                    let truncated = bool_cols
                        .get("truncated")
                        .and_then(|v| v.get(r))
                        .copied()
                        .unwrap_or(false);

                    let imported_at_unix = i64_cols
                        .get("imported_at_unix")
                        .and_then(|v| v.get(r))
                        .copied()
                        .map(|v| v.max(0) as u64)
                        .unwrap_or(0);
                    let describes_code_at_cp = i64_cols
                        .get("describes_code_at_cp")
                        .and_then(|v| v.get(r))
                        .copied()
                        .map(|v| v.max(0) as u64)
                        .unwrap_or(0);
                    let modeled_effect_lag_ticks = i64_cols
                        .get("modeled_effect_lag_ticks")
                        .and_then(|v| v.get(r))
                        .copied()
                        .map(|v| v.max(0) as u32)
                        .unwrap_or(0);

                    records.push(LeontiefAtlasPrior {
                        doc_package_key,
                        move_package_digest,
                        module_fn,
                        stage_effort_x,
                        adjoint_y,
                        bounded_e1_prior,
                        spectral_radius_hat,
                        kappa_cond,
                        truncated,
                        imported_at_unix,
                        describes_code_at_cp,
                        modeled_effect_lag_ticks,
                    });
                }

                if checkpoint_seq.is_none() {
                    checkpoint_seq = i64_cols
                        .get("checkpoint_seq")
                        .and_then(|v| v.first())
                        .copied()
                        .filter(|&cp| cp > 0)
                        .map(|cp| cp as u64);
                }
                if snapshot_sha256.is_none() {
                    snapshot_sha256 = str_cols
                        .get("snapshot_sha256")
                        .and_then(|v| v.first())
                        .cloned()
                        .filter(|s| !s.is_empty());
                }
            }
        }

        pos = body_end;
        if pos % 8 != 0 {
            pos += 8 - (pos % 8);
        }
    }

    Ok((snapshot_sha256, checkpoint_seq, records))
}

/// Maps a `LeontiefAtlasPrior` into `shadow_graph_projection::LeontiefPriorSnapshot`
/// to enforce all 5 Fail-Closed Numerical Guards (`passes_five_guards`).
pub fn to_leontief_prior_snapshot(
    prior: &LeontiefAtlasPrior,
) -> shadow_graph_projection::LeontiefPriorSnapshot {
    let capped_e1 = validate_and_cap_leontief_e1_prior(prior, 0).unwrap_or(0.0);
    shadow_graph_projection::LeontiefPriorSnapshot {
        doc_package_key: prior.doc_package_key.clone(),
        move_package_digest: prior.move_package_digest.clone(),
        module_fn: prior.module_fn.clone(),
        stage_effort_x: prior.stage_effort_x,
        adjoint_y: prior.adjoint_y,
        bounded_e1_prior: capped_e1,
        spectral_radius_hat: prior.spectral_radius_hat,
        kappa_cond: prior.kappa_cond,
        truncated: prior.truncated,
    }
}

pub fn load_leontief_atlas_priors(ipc_dir: &Path) -> Vec<LeontiefAtlasPrior> {
    load_leontief_atlas_priors_with_generation(ipc_dir, None, None)
}

/// Loads validated Leontief/Atlas priors with explicit generation verification (`snapshot_sha256` / `checkpoint_seq`)
/// strictly from native `.sbf` or `.arrow` binary buffers (fail-closed `Vec::new()` on corruption, zero JSON fallback).
pub fn load_leontief_atlas_priors_with_generation(
    ipc_dir: &Path,
    expected_checkpoint_seq: Option<u64>,
    expected_snapshot_sha: Option<&str>,
) -> Vec<LeontiefAtlasPrior> {
    load_leontief_atlas_priors_and_generation(ipc_dir, expected_checkpoint_seq, expected_snapshot_sha).0
}

/// Loads validated Leontief/Atlas priors from native `.sbf` / `.arrow` binary buffers
/// (fail-closed on corruption, zero JSON fallback) and additionally returns the
/// generation identity (`snapshot_sha256` + `checkpoint_seq`) of the exact buffer
/// the returned records were loaded from (`PKG-148` CR3 generation binding).
///
/// The binding is `Some(..)` only when at least one guard-passing record was
/// actually loaded, so an empty result never masquerades as a generation
/// reference. Merging sources with different bindings is a mixed generation and
/// must fail closed (see `resolve_unique_leontief_priors_generation`).
pub fn load_leontief_atlas_priors_and_generation(
    ipc_dir: &Path,
    expected_checkpoint_seq: Option<u64>,
    expected_snapshot_sha: Option<&str>,
) -> (
    Vec<LeontiefAtlasPrior>,
    Option<crate::scheduler_mmode::QueueGeneration>,
) {
    let passes_guards = |p: &LeontiefAtlasPrior| -> bool {
        to_leontief_prior_snapshot(p).passes_five_guards()
            && validate_and_cap_leontief_e1_prior(p, 0).is_some()
    };

    // 1. Native Binary Format First: .sbf (Shadow Binary Format)
    let sbf_path = ipc_dir.join("leontief_atlas_priors.sbf");
    if sbf_path.is_file() {
        let bytes = match std::fs::read(&sbf_path) {
            Ok(b) => b,
            Err(e) => {
                eprintln!("[Atlas Prior SBF] Failed reading {}: {} (fail-closed)", sbf_path.display(), e);
                return (Vec::new(), None);
            }
        };
        match parse_leontief_atlas_priors_sbf(&bytes) {
            Ok((header, records)) => {
                let mut hex_sha = String::new();
                for b in &header.snapshot_sha256 {
                    hex_sha.push_str(&format!("{:02x}", b));
                }
                let valid_gen = match expected_checkpoint_seq {
                    Some(expected_cp) => header.checkpoint_seq >= expected_cp,
                    None => header.checkpoint_seq > 0 || !header.snapshot_sha256.iter().all(|&b| b == 0),
                };
                let valid_sha = match expected_snapshot_sha {
                    Some(expected_sha) => hex_sha.eq_ignore_ascii_case(expected_sha),
                    None => true,
                };
                if valid_gen && valid_sha {
                    let binding = crate::scheduler_mmode::QueueGeneration {
                        snapshot_sha256: hex_sha.to_ascii_lowercase(),
                        checkpoint_seq: header.checkpoint_seq,
                    };
                    // PKG-148 CR5: non-empty priors are NEVER delivered
                    // without a complete generation binding - a buffer whose
                    // identity is incomplete (zero checkpoint) fails closed
                    // exactly like a corrupt one.
                    if !binding.is_complete() {
                        eprintln!(
                            "[Atlas Prior SBF] {} carries no complete generation identity (cp={}, sha={}) - priors stay fail-closed",
                            sbf_path.display(),
                            header.checkpoint_seq,
                            hex_sha
                        );
                        return (Vec::new(), None);
                    }
                    let loaded: Vec<LeontiefAtlasPrior> =
                        records.into_iter().filter(passes_guards).collect();
                    let binding = (!loaded.is_empty()).then(|| binding);
                    return (loaded, binding);
                } else {
                    eprintln!(
                        "[Atlas Prior SBF] Generation check failed (cp={}, expected={:?}, sha={}, expected_sha={:?}) - rejecting stale/corrupt generation",
                        header.checkpoint_seq, expected_checkpoint_seq, hex_sha, expected_snapshot_sha
                    );
                    return (Vec::new(), None);
                }
            }
            Err(e) => {
                eprintln!("[Atlas Prior SBF] Corrupt .sbf file {}: {} (fail-closed)", sbf_path.display(), e);
                return (Vec::new(), None);
            }
        }
    }

    // 2. Arrow Binary Frame Second (.arrow) - Safe Native Rust Reader (Zero Subprocess, Zero JSON Fallback)
    let arrow_path = ipc_dir.join("leontief_atlas_priors.arrow");
    if arrow_path.is_file() {
        let bytes = match std::fs::read(&arrow_path) {
            Ok(b) => b,
            Err(e) => {
                eprintln!("[Atlas Prior Arrow] Failed reading {}: {} (fail-closed)", arrow_path.display(), e);
                return (Vec::new(), None);
            }
        };
        match parse_leontief_atlas_priors_arrow_ipc(&bytes) {
            Ok((sha_opt, cp_opt, records)) => {
                let sha_str = sha_opt.unwrap_or_default();
                let cp_seq = cp_opt.unwrap_or(0);
                let valid_gen = match expected_checkpoint_seq {
                    Some(expected_cp) => cp_seq >= expected_cp,
                    None => cp_seq > 0 || !sha_str.is_empty(),
                };
                let valid_sha = match expected_snapshot_sha {
                    Some(expected_sha) => sha_str.eq_ignore_ascii_case(expected_sha),
                    None => true,
                };
                if !valid_gen || !valid_sha {
                    eprintln!(
                        "[Atlas Prior Arrow] Generation check rejected (cp={}, expected={:?}, sha={}, expected_sha={:?})",
                        cp_seq, expected_checkpoint_seq, sha_str, expected_snapshot_sha
                    );
                    return (Vec::new(), None);
                }
                // PKG-148 CR5: an older Arrow export without a complete
                // generation identity (missing/empty `snapshot_sha256`
                // metadata or column, or a zero checkpoint) must NEVER
                // yield its priors unbound: it fails closed exactly like a
                // corrupt buffer instead of letting a checkpoint-only
                // artifact deliver non-empty priors with no generation to
                // bind.
                let binding = crate::scheduler_mmode::QueueGeneration {
                    snapshot_sha256: sha_str.to_ascii_lowercase(),
                    checkpoint_seq: cp_seq,
                };
                if !binding.is_complete() {
                    eprintln!(
                        "[Atlas Prior Arrow] {} carries no complete generation identity (cp={}, sha='{}') - older/unbound Arrow format fails closed",
                        arrow_path.display(),
                        cp_seq,
                        sha_str
                    );
                    return (Vec::new(), None);
                }
                let loaded: Vec<LeontiefAtlasPrior> =
                    records.into_iter().filter(passes_guards).collect();
                let binding = (!loaded.is_empty()).then(|| binding);
                return (loaded, binding);
            }
            Err(e) => {
                eprintln!("[Atlas Prior Arrow] Corrupt .arrow file {}: {} (fail-closed)", arrow_path.display(), e);
                return (Vec::new(), None);
            }
        }
    }

    // 3. Persistent Fallback: SHADOW_DATA_ROOT/memory/ (read-only; survives controller restart SHM wipe)
    let data_root = std::env::var("SHADOW_DATA_ROOT")
        .unwrap_or_else(|_| "/opt/shadow/current".to_string());
    let fallback_dir = std::path::Path::new(&data_root).join("memory");
    if ipc_dir != fallback_dir {
        let fallback_sbf = fallback_dir.join("leontief_atlas_priors.sbf");
        let fallback_arrow = fallback_dir.join("leontief_atlas_priors.arrow");
        if fallback_sbf.is_file() {
            eprintln!(
                "[Atlas Prior] SHM missing, using SHADOW_DATA_ROOT fallback: {}",
                fallback_sbf.display()
            );
            return load_leontief_atlas_priors_and_generation(
                &fallback_dir,
                expected_checkpoint_seq,
                expected_snapshot_sha,
            );
        } else if fallback_arrow.is_file() {
            eprintln!(
                "[Atlas Prior] SHM missing, using SHADOW_DATA_ROOT arrow fallback: {}",
                fallback_arrow.display()
            );
            return load_leontief_atlas_priors_and_generation(
                &fallback_dir,
                expected_checkpoint_seq,
                expected_snapshot_sha,
            );
        }
    }

    (Vec::new(), None)
}

/// Returns whether an auxiliary Jetson export may contribute to the local
/// Leontief prior merge. A different content generation is rejected BEFORE
/// the merge: the local, independently verified generation remains the only
/// steering source instead of ever being relabelled as a mixed generation.
/// With no complete local generation, the auxiliary source is excluded too:
/// the live writer binds to the local envelope, so a Jetson-only fallback
/// would not have a matching writer generation.
pub fn jetson_generation_can_merge(
    local_generation: Option<&crate::scheduler_mmode::QueueGeneration>,
    jetson_generation: &crate::scheduler_mmode::QueueGeneration,
) -> bool {
    local_generation.map_or(false, |local| {
        local.checkpoint_seq == jetson_generation.checkpoint_seq
            && local
                .snapshot_sha256
                .eq_ignore_ascii_case(&jetson_generation.snapshot_sha256)
    })
}

/// Resolves the unique generation identity across all Leontief/Atlas prior
/// sources that actually contributed loaded entries (`PKG-148` CR3).
///
/// - A single distinct `(snapshot_sha256, checkpoint_seq)` (compared
///   case-insensitively on the sha) resolves to that generation.
/// - Two or more distinct identities are a MIXED generation and fail closed
///   (`None`): the live SQLite next-assignment reader can then never be
///   generation-bound, so no live steering happens.
/// - An empty binding list resolves to `None` (no loaded priors, no binding).
pub fn resolve_unique_leontief_priors_generation(
    bindings: &[crate::scheduler_mmode::QueueGeneration],
) -> Option<crate::scheduler_mmode::QueueGeneration> {
    let mut unique: Option<&crate::scheduler_mmode::QueueGeneration> = None;
    for binding in bindings {
        match unique {
            Some(first) => {
                if !jetson_generation_can_merge(Some(first), binding) {
                    return None;
                }
            }
            None => unique = Some(binding),
        }
    }
    unique.cloned()
}

/// Computes the bounded E1 Leontief/Atlas prior for `seed` (`<= 0.20 / (1 + visits)`, `0` UCB pulls).
/// Prefers an exact function-level match when present and falls back cleanly to the protocol-level
/// SBF prior via `move_package_digest`, `normalize_leontief_doc_key`, or `canonical_protocol_token`.
pub fn lookup_bounded_leontief_e1_prior(
    priors: &[LeontiefAtlasPrior],
    seed: &ConcreteExecutionSeed4D,
    visits: u64,
) -> f64 {
    match_leontief_prior_for_seed_with_fn(priors, seed)
        .and_then(|matched| validate_and_cap_leontief_e1_prior(matched, visits))
        .unwrap_or(0.0)
}

/// Concrete mainnet package, checkpoint, and module/function grounding resolved across all 17
/// canonical Sui protocols from `sui_mainnet_live_registry.json`, `knowdit_facts.json`, and
/// `kuzu_l2_w1_w10.arrow` (`PKG-72`).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CanonicalProtocolGrounding {
    pub canonical_key: String,
    pub package_digest: String,
    pub checkpoint: u64,
    pub module_name: String,
    pub function_name: String,
    pub source_origin: String,
}

/// Canonical 17 Sui DeFi/Oracle protocols (`package_digest`, `checkpoint`, default `module`, `function`).
pub const CANONICAL_17_PROTOCOL_GROUNDING: &[(&str, &str, u64, &str, &str)] = &[
    ("cetus_clmm", "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb", 341_905_794, "pool", "flash_swap"),
    ("navi_prime", "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca", 341_905_794, "lending", "borrow_coin"),
    ("scallop_protocol", "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf", 341_905_794, "borrow", "borrow"),
    ("suilend", "0xf95b06141ed4a174f239417323bde3f209b972cadfb93ab4c13a172882f96370", 341_905_794, "lending_market", "borrow"),
    ("deepbook", "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809", 341_905_794, "pool", "place_limit_order"),
    ("turbos_finance", "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1", 341_905_794, "pool", "swap"),
    ("aftermath_finance", "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c", 341_905_794, "swap", "swap_exact_in"),
    ("bucket_protocol", "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2", 341_905_794, "buck", "borrow"),
    ("kriya_dex", "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66", 341_905_794, "spot_dex", "swap_token_x"),
    ("bluefin_spot", "0x3492c874c1e3b3e2984e8c41b589e642d4d0a5d6459e5a9cfc2d52fd7c89c267", 341_905_794, "pool", "flash_swap"),
    ("flowx_clmm", "0x25929e7f29e0a30eb4e692952ba1b5b65a3a4d65ab5f2a32e1ba3edcb587f26d", 341_905_794, "pool", "swap"),
    ("haedal_staking", "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d", 341_905_794, "staking", "request_stake_coin"),
    ("volo_lst", "0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55", 341_905_794, "native_pool", "stake_non_entry"),
    ("nemo_protocol", "0x0f286ad0042c7e13457249a3a5724831b1a02c78c8b63a35208a0b222019c70e", 341_905_794, "market", "swap_exact_pt_for_sy"),
    ("typus_finance", "0x321848bf1ae327a9e022ccb3701940191e02fa193ab160d9c0e49cd3c003de3a", 341_905_794, "dov_single", "deposit"),
    ("pyth_oracle", "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a4e", 341_905_794, "price_info", "get_price_info_from_price_info_object"),
    ("x_oracle", "0xca9b2f66c5ab734939e048d0732e2a09f486402bb009d88f95c27abe8a4872ee", 341_905_794, "x_oracle", "update_price"),
];

/// Resolves concrete `package_digest`, `checkpoint`, and `module::function` across all 17
/// canonical Sui protocols by consulting `sui_mainnet_live_registry.json`, `knowdit_facts.json`,
/// and `kuzu_l2_w1_w10.arrow` before falling back to `CANONICAL_17_PROTOCOL_GROUNDING`.
pub fn resolve_canonical_17_protocol_grounding(
    protocol: &str,
    ipc_dir: &Path,
    data_dir: &Path,
) -> Option<CanonicalProtocolGrounding> {
    let proto_lc = protocol.trim().to_ascii_lowercase();
    if proto_lc.is_empty() {
        return None;
    }
    let norm = normalize_leontief_doc_key(&proto_lc);
    let compact_proto: String = proto_lc
        .chars()
        .filter(|c| c.is_ascii_alphanumeric())
        .collect();
    if compact_proto.len() < 3 {
        return None;
    }
    let matches_canonical_key = |key: &str| -> bool {
        let kn = normalize_leontief_doc_key(key);
        let key_head = key.split('_').next().unwrap_or(key);
        let key_compact: String = key.chars().filter(|c| c.is_ascii_alphanumeric()).collect();
        (!norm.is_empty() && kn == norm)
            || proto_lc == key
            || compact_proto == key_compact
            || (key_head.len() >= 4
                && (proto_lc == key_head
                    || proto_lc.starts_with(&format!("{}_", key_head))
                    || proto_lc.starts_with(&format!("{}-", key_head))
                    || compact_proto == key_head))
            || (key == "x_oracle"
                && (proto_lc == "xoracle"
                    || proto_lc == "sui_x_oracle_rules"
                    || proto_lc.contains("x_oracle")
                    || proto_lc.contains("xoracle")))
    };
    let matched = CANONICAL_17_PROTOCOL_GROUNDING
        .iter()
        .find(|(key, _, _, _, _)| matches_canonical_key(key))?;

    let mut digest = matched.1.to_string();
    let mut checkpoint = matched.2;
    let mut module_name = matched.3.to_string();
    let mut function_name = matched.4.to_string();
    let mut origins: Vec<&str> = vec!["canonical_17"];

    // 1. Live Mainnet registry override (`sui_mainnet_live_registry.json`)
    for reg_path in [
        data_dir.join("knowledge").join("sui_mainnet_live_registry.json"),
        Path::new("data/knowledge/sui_mainnet_live_registry.json").to_path_buf(),
    ] {
        if let Ok(raw) = std::fs::read_to_string(&reg_path) {
            if let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) {
                if let Some(pkgs) = val.get("packages").and_then(|v| v.as_array()) {
                    for p in pkgs {
                        let pname = p
                            .get("protocol")
                            .or_else(|| p.get("name"))
                            .and_then(|v| v.as_str())
                            .unwrap_or("");
                        let pnorm = normalize_leontief_doc_key(pname);
                        if (!norm.is_empty() && pnorm == norm)
                            || pname.to_ascii_lowercase().contains(matched.0)
                        {
                            if let Some(pid) = p.get("package_id").and_then(|v| v.as_str()) {
                                if crate::validation_gate::normalize_sui_address(pid).is_some() {
                                    digest = pid.trim().to_ascii_lowercase();
                                    origins.push("sui_mainnet_live_registry");
                                }
                            }
                            if let Some(cp) = p.get("checkpoint").and_then(|v| v.as_u64()) {
                                if cp > 0 {
                                    checkpoint = cp;
                                }
                            }
                            break;
                        }
                    }
                }
                break;
            }
        }
    }

    // 2. Concrete module::function enrichment from `knowdit_facts.json`
    //    Supports both `{targets/packages/functions: {proto: {functions: [...]}}}` AND
    //    `{facts: [{protocol/target/package, module, function}]}` formats.
    let try_apply_mod_fn = |m_raw: &str,
                            fn_raw: &str,
                            module_name: &mut String,
                            function_name: &mut String,
                            origins: &mut Vec<&str>|
     -> bool {
        let m_leaf = m_raw.rsplit("::").next().unwrap_or(m_raw).trim();
        let fn_leaf = fn_raw.trim();
        if !m_leaf.is_empty()
            && !fn_leaf.is_empty()
            && !is_admin_or_setup_non_defi_target(matched.0, m_leaf, fn_leaf)
        {
            *module_name = m_leaf.to_string();
            *function_name = fn_leaf.to_string();
            origins.push("knowdit_facts");
            return true;
        }
        false
    };
    for kf_path in [
        ipc_dir.join("knowdit_facts.json"),
        data_dir.join("memory").join("knowdit_facts.json"),
        Path::new("data/memory/knowdit_facts.json").to_path_buf(),
    ] {
        if let Ok(raw) = std::fs::read_to_string(&kf_path) {
            if let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) {
                let mut enriched = false;
                if let Some(facts_arr) = val
                    .get("facts")
                    .and_then(|v| v.as_array())
                    .or_else(|| val.as_array())
                {
                    for fact in facts_arr {
                        let fp = fact
                            .get("protocol")
                            .or_else(|| fact.get("target"))
                            .or_else(|| fact.get("package"))
                            .and_then(|v| v.as_str())
                            .unwrap_or("");
                        let fp_norm = normalize_leontief_doc_key(fp);
                        let key_head = matched.0.split('_').next().unwrap_or(matched.0);
                        if (!norm.is_empty() && fp_norm == norm)
                            || fp.to_ascii_lowercase().contains(matched.0)
                            || (key_head.len() >= 4 && fp.to_ascii_lowercase().contains(key_head))
                        {
                            if let (Some(m), Some(f)) = (
                                fact.get("module").and_then(|v| v.as_str()),
                                fact.get("function").and_then(|v| v.as_str()),
                            ) {
                                if try_apply_mod_fn(
                                    m,
                                    f,
                                    &mut module_name,
                                    &mut function_name,
                                    &mut origins,
                                ) {
                                    enriched = true;
                                    break;
                                }
                            } else if let Some(qfn) = fact
                                .get("qualified_function")
                                .or_else(|| fact.get("name"))
                                .and_then(|v| v.as_str())
                            {
                                if let Some((m, f)) = qfn.rsplit_once("::") {
                                    if try_apply_mod_fn(
                                        m,
                                        f,
                                        &mut module_name,
                                        &mut function_name,
                                        &mut origins,
                                    ) {
                                        enriched = true;
                                        break;
                                    }
                                }
                            }
                        }
                    }
                }
                if !enriched {
                    let entries = val
                        .get("targets")
                        .or_else(|| val.get("packages"))
                        .or_else(|| val.get("facts"))
                        .or_else(|| val.get("functions"));
                    if let Some(obj) = entries.and_then(|v| v.as_object()) {
                        for (k, v) in obj {
                            let kn = normalize_leontief_doc_key(k);
                            let key_head = matched.0.split('_').next().unwrap_or(matched.0);
                            if (!norm.is_empty() && kn == norm)
                                || k.to_ascii_lowercase().contains(matched.0)
                                || (key_head.len() >= 4 && k.to_ascii_lowercase().contains(key_head))
                            {
                                let fns_opt = v
                                    .get("functions")
                                    .and_then(|f| f.as_array())
                                    .or_else(|| v.as_array());
                                if let Some(fns) = fns_opt {
                                    for f in fns {
                                        let f_str = f
                                            .as_str()
                                            .or_else(|| f.get("name").and_then(|x| x.as_str()))
                                            .or_else(|| f.get("function").and_then(|x| x.as_str()))
                                            .unwrap_or("");
                                        if let Some((m, fname)) = f_str.rsplit_once("::") {
                                            if try_apply_mod_fn(
                                                m,
                                                fname,
                                                &mut module_name,
                                                &mut function_name,
                                                &mut origins,
                                            ) {
                                                break;
                                            }
                                        }
                                    }
                                }
                                break;
                            }
                        }
                    }
                }
                break;
            }
        }
    }

    // 3. Note `kuzu_l2_w1_w10.arrow` availability for provenance transparency
    let arrow_path = if ipc_dir.join("kuzu_l2_w1_w10.arrow").is_file() {
        Some(ipc_dir.join("kuzu_l2_w1_w10.arrow"))
    } else if data_dir.join("memory").join("kuzu_l2_w1_w10.arrow").is_file() {
        Some(data_dir.join("memory").join("kuzu_l2_w1_w10.arrow"))
    } else {
        None
    };
    if let Some(ref ap) = arrow_path {
        origins.push("kuzu_l2_w1_w10_arrow");
        let mut kuzu = crate::kuzu_cache::KuzuHintCache::new(ipc_dir.join("kuzu_l2_w1_w10_index.json"))
            .with_arrow_path(ap.clone());
        if let Some(res) = kuzu.lookup_arrow_only(&module_name, &function_name) {
            if res.outcome == crate::kuzu_cache::KuzuReadOutcome::FreshIndex
                || res.outcome == crate::kuzu_cache::KuzuReadOutcome::CachedL2
            {
                if !res.hints.is_empty() {
                    origins.push("kuzu_w1_w10_hints");
                }
            }
        }
    }

    Some(CanonicalProtocolGrounding {
        canonical_key: matched.0.to_string(),
        package_digest: digest,
        checkpoint,
        module_name,
        function_name,
        source_origin: origins.join("+"),
    })
}

/// Extended mission selector that additionally incorporates live `neo4j_ucb1` scores (`F-54`).
#[allow(clippy::too_many_arguments)]
pub fn select_next_adaptive_mission_idx_with_neo4j(
    dynamic_missions: &[ConcreteExecutionSeed4D],
    ordered_pools: &[(&str, &[usize])],
    iter_count: u64,
    last_mission_idx: Option<usize>,
    dry_run: bool,
    persisted_fb: &PersistedFeedbackState,
    node_visit_counts: &HashMap<usize, u64>,
    cypher_priority_candidates: &[String],
    tool_policy_version: &str,
    neo4j_visit_and_ucb1_map: Option<&HashMap<String, (u64, f64)>>,
) -> AdaptiveMissionSelection {
    select_next_adaptive_mission_idx_with_priors(
        dynamic_missions,
        ordered_pools,
        iter_count,
        last_mission_idx,
        dry_run,
        persisted_fb,
        node_visit_counts,
        cypher_priority_candidates,
        tool_policy_version,
        neo4j_visit_and_ucb1_map,
        &[],
    )
}

/// Full mission selector incorporating `neo4j_ucb1` scores and bounded Leontief/Atlas E1 priors (`0` pulls).
#[allow(clippy::too_many_arguments)]
pub fn select_next_adaptive_mission_idx_with_priors(
    dynamic_missions: &[ConcreteExecutionSeed4D],
    ordered_pools: &[(&str, &[usize])],
    iter_count: u64,
    last_mission_idx: Option<usize>,
    dry_run: bool,
    persisted_fb: &PersistedFeedbackState,
    node_visit_counts: &HashMap<usize, u64>,
    cypher_priority_candidates: &[String],
    tool_policy_version: &str,
    neo4j_visit_and_ucb1_map: Option<&HashMap<String, (u64, f64)>>,
    leontief_priors: &[LeontiefAtlasPrior],
) -> AdaptiveMissionSelection {
    select_next_adaptive_mission_idx_with_graph_action(
        dynamic_missions,
        ordered_pools,
        iter_count,
        last_mission_idx,
        dry_run,
        persisted_fb,
        node_visit_counts,
        cypher_priority_candidates,
        tool_policy_version,
        neo4j_visit_and_ucb1_map,
        leontief_priors,
        None,
    )
}

/// Canonical lowercased mission lookup key (`protocol::module::function`) for SMT grounding indices.
pub fn build_grounded_mission_key(protocol: &str, module: &str, function: &str) -> String {
    format!(
        "{}::{}::{}",
        canonical_protocol_token(protocol),
        module.trim().to_ascii_lowercase(),
        function.trim().to_ascii_lowercase()
    )
}

fn is_non_defi_utility_or_stub_module(mod_leaf_lc: &str) -> bool {
    matches!(
        mod_leaf_lc,
        "migrate"
            | "migration"
            | "event"
            | "events"
            | "hot_potato_vector"
            | "parser"
            | "channel"
            | "vector"
            | "table"
            | "vec_map"
            | "bcs"
            | "string"
            | "ascii"
            | "option"
            | "type_name"
            | "linked_table"
    )
}

fn is_non_defi_utility_or_stub_function(fn_lc: &str) -> bool {
    fn_lc == "migrate"
        || fn_lc.starts_with("migrate_")
        || fn_lc.starts_with("emit_")
        || fn_lc == "init"
        || fn_lc == "init_module"
        || fn_lc.starts_with("init_")
        || fn_lc == "set_price"
        || fn_lc == "swap_remove"
        || fn_lc.starts_with("swap_remove_")
        || fn_lc.starts_with("take_u")
        || fn_lc == "take_bytes"
        || fn_lc == "new_real_time"
}

fn module_leaf_lc(module: &str) -> String {
    module
        .trim()
        .rsplit("::")
        .next()
        .unwrap_or(module)
        .to_ascii_lowercase()
}

fn has_core_defi_or_oracle_operation(module_lc: &str, fn_lc: &str) -> bool {
    if fn_lc.is_empty()
        || is_non_defi_utility_or_stub_module(&module_leaf_lc(module_lc))
        || is_non_defi_utility_or_stub_function(fn_lc)
    {
        return false;
    }
    const CORE_OPS: &[&str] = &[
        "flash_swap",
        "repay_flash_loan",
        "flash_loan",
        "checked_shlw",
        "update_price",
        "get_price",
        "sqrt_price",
        "health_factor",
        "swap",
        "borrow",
        "repay",
        "liquidat",
        "deposit",
        "withdraw",
        "redeem",
        "mint",
        "burn",
        "settle",
        "claim",
        "accrue",
        "acl",
        "cap",
        "hot_potato",
        "migrate",
        "factory",
        "governance",
        "authorize",
        "emergency",
    ];
    CORE_OPS.iter().any(|kw| fn_lc.contains(kw) || module_lc.contains(kw))
}

/// Identifies whether the given protocol string corresponds to a verified production DeFi or Oracle protocol.
pub fn is_verified_production_defi_protocol(proto: &str) -> bool {
    let tok = canonical_protocol_token(proto);
    matches!(
        tok.as_str(),
        "cetus"
            | "navi"
            | "scallop"
            | "suilend"
            | "deepbook"
            | "aftermath"
            | "bucket"
            | "turbos"
            | "wormhole"
            | "x_oracle"
            | "pyth"
            | "kriya"
            | "bluefin"
            | "flowx"
            | "nemo"
            | "typus"
            | "haedal"
            | "volo"
            | "switchboard"
            | "supra"
    )
}

/// Identifies pure migration, event-emission, Move-vector/util helper, or `0-.mv` oracle-setter
/// stubs (`::migrate::`, `::event::emit_*`, `::utils::swap_remove`, `::hot_potato_vector::borrow`,
/// `::parser::take_u*`, `::channel::new_real_time`, `Supra::rule::set_price`) that waste cycles
/// with `UNPROVEN` outcomes and must yield to real DeFi/Oracle value-flow hotspots.
pub fn is_zero_value_migration_or_event_stub(protocol: &str, module: &str, function: &str) -> bool {
    let mod_leaf = module_leaf_lc(module);
    let fn_lc = function.trim().to_ascii_lowercase();
    if fn_lc.is_empty() {
        return false;
    }
    if is_non_defi_utility_or_stub_module(&mod_leaf) || is_non_defi_utility_or_stub_function(&fn_lc) {
        return true;
    }
    canonical_protocol_token(protocol) == "supra"
        && (mod_leaf == "rule" || fn_lc.starts_with("set_"))
}

/// Identifies admin/setup/governance endpoints (e.g., `Switchboard::admin::create_aggregator`)
/// and zero-value migration/event/init stubs that lack DeFi/Oracle financial value flow
/// and must never displace grounded DeFi/Oracle targets.
pub fn is_admin_or_setup_non_defi_target(protocol: &str, module: &str, function: &str) -> bool {
    if is_zero_value_migration_or_event_stub(protocol, module, function) {
        return true;
    }
    let mod_leaf = module
        .trim()
        .rsplit("::")
        .next()
        .unwrap_or(module)
        .to_ascii_lowercase();
    let fn_lc = function.trim().to_ascii_lowercase();
    if fn_lc.is_empty() {
        return false;
    }
    // Unblock verified DeFi access-control / governance / cap / hot-potato / migrate / acl / utils / factory
    if is_verified_production_defi_protocol(protocol) {
        let is_defi_sec_fn = fn_lc.contains("acl")
            || fn_lc.contains("cap")
            || fn_lc.contains("hot_potato")
            || fn_lc.contains("migrate")
            || fn_lc.contains("factory")
            || fn_lc.contains("governance")
            || fn_lc.contains("authorize")
            || fn_lc.contains("emergency");
        let is_defi_sec_mod = matches!(
            mod_leaf.as_str(),
            "acl" | "factory" | "utils" | "cap" | "governance"
        );
        if is_defi_sec_fn || is_defi_sec_mod || has_core_defi_or_oracle_operation(&mod_leaf, &fn_lc) {
            return false;
        }
    }
    if matches!(
        fn_lc.as_str(),
        "create_aggregator"
            | "create_feed"
            | "create_config"
            | "register_aggregator"
            | "set_authority"
            | "set_admin"
            | "transfer_admin"
            | "add_admin"
            | "remove_admin"
            | "init_module"
    ) {
        return true;
    }
    let is_admin_mod = matches!(
        mod_leaf.as_str(),
        "admin" | "governance" | "cap" | "registry" | "setup" | "initializer" | "metadata"
    );
    if is_admin_mod && !has_core_defi_or_oracle_operation("", &fn_lc) {
        return true;
    }
    let proto_lc = protocol.trim().to_ascii_lowercase();
    (proto_lc.contains("switchboard") || mod_leaf.contains("admin"))
        && (fn_lc.starts_with("create_")
            || fn_lc.starts_with("init_")
            || fn_lc.starts_with("set_")
            || fn_lc.starts_with("add_")
            || fn_lc.starts_with("remove_")
            || fn_lc.starts_with("register_")
            || fn_lc.starts_with("update_config"))
        && !has_core_defi_or_oracle_operation("", &fn_lc)
}

/// Identifies high-value DeFi or price-oracle consumption targets across all 17+ hydrated Sui protocols.
pub fn is_high_value_defi_or_oracle_target(protocol: &str, module: &str, function: &str) -> bool {
    if is_admin_or_setup_non_defi_target(protocol, module, function) {
        return false;
    }
    let proto_tok = canonical_protocol_token(protocol);
    let mod_lc = module.trim().to_ascii_lowercase();
    let fn_lc = function.trim().to_ascii_lowercase();
    let canonical_defi_oracle = matches!(
        proto_tok.as_str(),
        "cetus"
            | "navi"
            | "scallop"
            | "suilend"
            | "deepbook"
            | "aftermath"
            | "bucket"
            | "turbos"
            | "wormhole"
            | "x_oracle"
            | "pyth"
            | "kriya"
            | "bluefin"
            | "flowx"
            | "nemo"
            | "typus"
            | "haedal"
            | "volo"
            | "switchboard"
    );
    canonical_defi_oracle && has_core_defi_or_oracle_operation(&mod_lc, &fn_lc)
}

/// Full mission selector incorporating `neo4j_ucb1`, bounded Leontief/Atlas E1 priors,
/// and the bounded Graph-Analytik + Knowdit + DomainKnowledge `graph_action_boost` (`0.0..=0.15`).
#[allow(clippy::too_many_arguments)]
pub fn select_next_adaptive_mission_idx_with_graph_action(
    dynamic_missions: &[ConcreteExecutionSeed4D],
    ordered_pools: &[(&str, &[usize])],
    iter_count: u64,
    last_mission_idx: Option<usize>,
    dry_run: bool,
    persisted_fb: &PersistedFeedbackState,
    node_visit_counts: &HashMap<usize, u64>,
    cypher_priority_candidates: &[String],
    tool_policy_version: &str,
    neo4j_visit_and_ucb1_map: Option<&HashMap<String, (u64, f64)>>,
    leontief_priors: &[LeontiefAtlasPrior],
    graph_action_ctx: Option<&GraphActionContext>,
) -> AdaptiveMissionSelection {
    select_next_adaptive_mission_idx_with_grounding(
        dynamic_missions,
        ordered_pools,
        iter_count,
        last_mission_idx,
        dry_run,
        persisted_fb,
        node_visit_counts,
        cypher_priority_candidates,
        tool_policy_version,
        neo4j_visit_and_ucb1_map,
        leontief_priors,
        graph_action_ctx,
        None,
    )
}

/// Grounded mission selector with strictly rank-dependent live Leontief-UCB1
/// steering (`PKG-68` + `PKG-148` CR2): strictly prioritizes SMT-grounded
/// DeFi/Oracle targets (`grounded_smt=true` + Sophia/Cognee experience +
/// capped Leontief prior `<= 0.20`) ahead of ungrounded or admin/setup
/// routines (such as `Switchboard::admin::create_aggregator`), and applies
/// one additional, strictly rank-dependent steering term for verified live
/// next-assignment candidates that carry their complete target identity and
/// their exact rank inside the verified live artifact (see
/// `leontief_ucb1_live_ranked_bonus`). Prepending the live keys into the
/// uniform, order-independent `cypher_priority_candidates` boost alone loses
/// that rank; this entry point therefore evaluates the rank explicitly, so
/// earlier live ranks strictly dominate later ones and reversing the live
/// order provably changes mission scores and selection. Pure steering input
/// for this single mission evaluation - no second scheduler, and no oracle,
/// arm-eligibility, reward, Sophia/Grounding guard, cypher bonus, or
/// E1/E2/E3 gate changes.
#[allow(clippy::too_many_arguments)]
pub fn select_next_adaptive_mission_idx_with_grounding_and_live_ranks(
    dynamic_missions: &[ConcreteExecutionSeed4D],
    ordered_pools: &[(&str, &[usize])],
    iter_count: u64,
    last_mission_idx: Option<usize>,
    dry_run: bool,
    persisted_fb: &PersistedFeedbackState,
    node_visit_counts: &HashMap<usize, u64>,
    cypher_priority_candidates: &[String],
    tool_policy_version: &str,
    neo4j_visit_and_ucb1_map: Option<&HashMap<String, (u64, f64)>>,
    leontief_priors: &[LeontiefAtlasPrior],
    graph_action_ctx: Option<&GraphActionContext>,
    grounded_mission_keys: Option<&std::collections::HashSet<String>>,
    live_ranked_candidates: Option<&[LeontiefUcb1LiveRankedCandidate]>,
) -> AdaptiveMissionSelection {
    const MAX_VISITS_SOFT_CAP: u64 = 3;
    let total_len = dynamic_missions.len().max(1);
    let fallback_rot_idx = ((iter_count.saturating_sub(1)) as usize) % total_len;
    let mut sophia_skipped = 0usize;

    // PKG-148 CR3: every selection bucket additionally carries the
    // candidate's rank-dependent live steering bonus so exact ties on the
    // clamped (0.02, 2.5) mission score - in particular ties AT the cap,
    // where the clamp absorbs raw rank differences - are still decided by
    // the live rank (a tie-breaker strictly AFTER the bounded score, so the
    // cap itself is never violated).
    let mut best_grounded_under_cap: Option<(AdaptiveMissionSelection, f64)> = None;
    let mut best_grounded_over_cap: Option<(AdaptiveMissionSelection, f64)> = None;
    let mut best_under_cap: Option<(AdaptiveMissionSelection, f64)> = None;
    let mut best_over_cap: Option<(AdaptiveMissionSelection, f64)> = None;
    let mut best_stub_fallback: Option<(AdaptiveMissionSelection, f64)> = None;
    let live_rank_tiebreak_better =
        |best: &Option<(AdaptiveMissionSelection, f64)>,
         cand: &AdaptiveMissionSelection,
         live_ranked_boost: f64| -> bool {
            match best {
                None => true,
                Some((b, best_live)) => {
                    cand.mission_score > b.mission_score
                        || (cand.mission_score == b.mission_score
                            && live_ranked_boost > *best_live)
                }
            }
        };

    for (_pool_label, pool_indices) in ordered_pools {
        if pool_indices.is_empty() {
            continue;
        }
        let pool_len = pool_indices.len();
        let rot_start = ((iter_count.saturating_sub(1)) as usize) % pool_len;
        for step in 0..pool_len {
            let pos = (rot_start + step) % pool_len;
            let cand_idx = pool_indices[pos];
            let Some(cand_seed) = dynamic_missions.get(cand_idx) else {
                continue;
            };
            if !dry_run
                && is_known_calibration_or_patched_historical_target(
                    &cand_seed.target_protocol,
                    &cand_seed.target_module,
                    &cand_seed.target_function,
                    &cand_seed.package_digest,
                )
            {
                continue;
            }
            let target_key = format!(
                "{}::{}::{}",
                cand_seed.target_protocol, cand_seed.target_module, cand_seed.target_function
            );
            let desc_key = format!("{} [DT_{:04}]", target_key, cand_seed.defect_triple_id);
            let mission_key_6tuple =
                SophiaMissionKey::from_seed(cand_seed, None, tool_policy_version);
            let mk_hex = mission_key_6tuple.compute_hash();
            let legacy_topo_key = format!("{}:DT_{:04}", target_key, cand_seed.defect_triple_id);
            let mut th = sha2::Sha256::new();
            th.update(legacy_topo_key.as_bytes());
            let legacy_topo_hex = format!("{:x}", th.finalize());

            let matched_refuted_hash = if persisted_fb.refuted_topologies.contains(&mk_hex) {
                Some(mk_hex.as_str())
            } else if persisted_fb.refuted_topologies.contains(&legacy_topo_hex) {
                Some(legacy_topo_hex.as_str())
            } else {
                None
            };
            if !dry_run {
                if let Some(ref_hash) = matched_refuted_hash {
                    let same_digest = persisted_fb
                        .refuted_topology_digests
                        .get(ref_hash)
                        .map(|stored| stored.is_empty() || stored == &cand_seed.package_digest)
                        .unwrap_or(true);
                    if same_digest {
                        sophia_skipped += 1;
                        continue;
                    }
                }
            }

            let local_visits = *node_visit_counts.get(&cand_idx).unwrap_or(&0);
            let persisted_visits = persisted_fb
                .target_episode_counts
                .get(&desc_key)
                .or_else(|| persisted_fb.target_episode_counts.get(&target_key))
                .copied()
                .unwrap_or(0);
            let total_visits = local_visits.saturating_add(persisted_visits);
            let fb_offset = persisted_fb
                .target_penalty_offsets
                .get(&desc_key)
                .or_else(|| persisted_fb.target_penalty_offsets.get(&target_key))
                .or_else(|| {
                    persisted_fb
                        .target_penalty_offsets
                        .get(&cand_seed.target_protocol)
                })
                .copied()
                .unwrap_or(0.0);
            let seed_fn_lc = cand_seed.target_function.to_ascii_lowercase();
            let seed_mod_lc = cand_seed.target_module.to_ascii_lowercase();
            let seed_proto_tok = canonical_protocol_token(&cand_seed.target_protocol);
            let mut cypher_boost = 0.0f64;
            for c in cypher_priority_candidates {
                let c_lc = c.to_ascii_lowercase();
                if (!seed_fn_lc.is_empty() && c_lc.contains(&seed_fn_lc))
                    || (!seed_mod_lc.is_empty() && c_lc.contains(&seed_mod_lc))
                {
                    cypher_boost = cypher_boost.max(0.30);
                    break;
                }
                if !seed_proto_tok.is_empty() && canonical_protocol_token(&c_lc) == seed_proto_tok {
                    cypher_boost = cypher_boost.max(0.20);
                }
            }
            // PKG-148 CR2: strictly rank-dependent live steering bonus. Unlike
            // the uniform, order-independent cypher boost above, each verified
            // live candidate carries its complete target identity and its
            // exact artifact rank, so the mission evaluation itself becomes
            // rank-sensitive (reversing the live order changes scores).
            let live_ranked_boost = live_ranked_candidates
                .map(|candidates| leontief_ucb1_live_ranked_bonus(candidates, &target_key))
                .unwrap_or(0.0);
            let is_trivial_helper = matches!(
                seed_fn_lc.as_str(),
                "init"
                    | "empty"
                    | "poke"
                    | "destroy_empty"
                    | "new"
                    | "default"
                    | "is_empty"
                    | "length"
                    | "len"
                    | "size"
                    | "version"
            );
            let helper_penalty = if is_trivial_helper { 0.35 } else { 0.0 };
            let is_admin_setup = is_admin_or_setup_non_defi_target(
                &cand_seed.target_protocol,
                &cand_seed.target_module,
                &cand_seed.target_function,
            );
            let is_stub = is_admin_setup || is_trivial_helper;
            let admin_setup_penalty = if is_admin_setup { 1.15 } else { 0.0 };
            let is_high_value_defi = is_high_value_defi_or_oracle_target(
                &cand_seed.target_protocol,
                &cand_seed.target_module,
                &cand_seed.target_function,
            );
            let defi_value_bonus = if is_high_value_defi { 0.35 } else { 0.0 };
            let grounded_key = build_grounded_mission_key(
                &cand_seed.target_protocol,
                &cand_seed.target_module,
                &cand_seed.target_function,
            );
            let is_grounded = grounded_mission_keys
                .is_some_and(|set| set.contains(&grounded_key));
            let grounded_bonus = if is_grounded && !is_stub { 0.55 } else { 0.0 };
            let reachability = verify_mission_entrypoint_reachability(cand_seed);
            let reachability_penalty = if !reachability.is_externally_callable {
                0.45
            } else {
                0.0
            };
            let repeat_penalty = if last_mission_idx == Some(cand_idx) && pool_len > 1 {
                0.95
            } else {
                0.0
            };
            let neo4j_triplet_key = format!("DT_{:04}", cand_seed.defect_triple_id);
            let neo4j_ucb1_bonus = neo4j_visit_and_ucb1_map
                .and_then(|m| {
                    m.get(&target_key)
                        .or_else(|| m.get(&desc_key))
                        .or_else(|| m.get(&neo4j_triplet_key))
                })
                .map(|&(_visits, ucb1)| {
                    if ucb1.is_finite() && ucb1 > 0.0 {
                        (ucb1 * 0.15).clamp(0.0, 0.35)
                    } else {
                        0.0
                    }
                })
                .unwrap_or(0.0);
            let leontief_e1_prior =
                lookup_bounded_leontief_e1_prior(leontief_priors, cand_seed, total_visits);
            let sophia_cognee_exp_bonus = if persisted_visits > 0 && fb_offset >= 0.0 {
                0.08 / (1.0 + (total_visits as f64))
            } else {
                0.0
            };
            let graph_breakdown = graph_action_ctx
                .map(|ctx| compute_graph_action_boost(ctx, cand_seed, total_visits, None))
                .unwrap_or_default();
            let focused_norm = (shadow_search_planner::FOCUSED_MISSION_SPACE as usize).max(pool_len);
            let base_prior = 1.00 - (step as f64 / (focused_norm as f64 * 4.0));
            let visit_decay = (total_visits as f64 * 0.22).min(0.88);
            let cand_score = (base_prior
                + cypher_boost
                + live_ranked_boost
                + neo4j_ucb1_bonus
                + leontief_e1_prior
                + sophia_cognee_exp_bonus
                + defi_value_bonus
                + grounded_bonus
                + graph_breakdown.graph_action_boost
                + fb_offset
                - visit_decay
                - repeat_penalty
                - helper_penalty
                - admin_setup_penalty
                - reachability_penalty)
                .clamp(0.02, 2.5);
            let cand = AdaptiveMissionSelection {
                mission_idx: cand_idx,
                mission_score: cand_score,
                total_visits,
                fb_offset,
                sophia_skipped,
                graph_action_boost: graph_breakdown.graph_action_boost,
                grounded_smt_capable: is_grounded,
                admin_setup_filtered: is_stub,
            };

            if is_stub {
                if live_rank_tiebreak_better(&best_stub_fallback, &cand, live_ranked_boost) {
                    best_stub_fallback = Some((cand, live_ranked_boost));
                }
            } else if is_grounded {
                if total_visits < MAX_VISITS_SOFT_CAP {
                    if live_rank_tiebreak_better(
                        &best_grounded_under_cap,
                        &cand,
                        live_ranked_boost,
                    ) {
                        best_grounded_under_cap = Some((cand, live_ranked_boost));
                    }
                } else if live_rank_tiebreak_better(
                    &best_grounded_over_cap,
                    &cand,
                    live_ranked_boost,
                ) {
                    best_grounded_over_cap = Some((cand, live_ranked_boost));
                }
            } else if total_visits < MAX_VISITS_SOFT_CAP {
                if live_rank_tiebreak_better(&best_under_cap, &cand, live_ranked_boost) {
                    best_under_cap = Some((cand, live_ranked_boost));
                }
            } else if live_rank_tiebreak_better(&best_over_cap, &cand, live_ranked_boost) {
                best_over_cap = Some((cand, live_ranked_boost));
            }
        }
        // Strictly prioritize grounded non-stub DeFi/Oracle targets under soft cap first.
        if let Some((mut best, _)) = best_grounded_under_cap.take() {
            best.sophia_skipped = sophia_skipped;
            return best;
        }
        if let Some((mut best, _)) = best_grounded_over_cap.take() {
            best.sophia_skipped = sophia_skipped;
            return best;
        }
        // Next prefer any non-stub DeFi/Oracle target under soft cap:
        if let Some((mut best, _)) = best_under_cap.take() {
            best.sophia_skipped = sophia_skipped;
            return best;
        }
    }

    if let Some((mut best, _)) = best_over_cap {
        best.sophia_skipped = sophia_skipped;
        return best;
    }

    if let Some((mut best, _)) = best_stub_fallback {
        best.sophia_skipped = sophia_skipped;
        return best;
    }

    AdaptiveMissionSelection {
        mission_idx: fallback_rot_idx,
        mission_score: 0.50,
        total_visits: *node_visit_counts.get(&fallback_rot_idx).unwrap_or(&0),
        fb_offset: 0.0,
        sophia_skipped,
        graph_action_boost: 0.0,
        grounded_smt_capable: false,
        admin_setup_filtered: false,
    }
}

/// Grounded mission selector (`PKG-68`): strictly prioritizes SMT-grounded DeFi/Oracle targets
/// (`grounded_smt=true` + Sophia/Cognee experience + capped Leontief prior `<= 0.20`) ahead of
/// ungrounded or admin/setup routines (such as `Switchboard::admin::create_aggregator`).
/// Canonical entry point with unchanged signature and byte-identical behavior:
/// forwards to `select_next_adaptive_mission_idx_with_grounding_and_live_ranks`
/// with `live_ranked_candidates = None` (no live steering), so every existing
/// caller keeps observing exactly the proven PKG-68 selection semantics.
#[allow(clippy::too_many_arguments)]
pub fn select_next_adaptive_mission_idx_with_grounding(
    dynamic_missions: &[ConcreteExecutionSeed4D],
    ordered_pools: &[(&str, &[usize])],
    iter_count: u64,
    last_mission_idx: Option<usize>,
    dry_run: bool,
    persisted_fb: &PersistedFeedbackState,
    node_visit_counts: &HashMap<usize, u64>,
    cypher_priority_candidates: &[String],
    tool_policy_version: &str,
    neo4j_visit_and_ucb1_map: Option<&HashMap<String, (u64, f64)>>,
    leontief_priors: &[LeontiefAtlasPrior],
    graph_action_ctx: Option<&GraphActionContext>,
    grounded_mission_keys: Option<&std::collections::HashSet<String>>,
) -> AdaptiveMissionSelection {
    select_next_adaptive_mission_idx_with_grounding_and_live_ranks(
        dynamic_missions,
        ordered_pools,
        iter_count,
        last_mission_idx,
        dry_run,
        persisted_fb,
        node_visit_counts,
        cypher_priority_candidates,
        tool_policy_version,
        neo4j_visit_and_ucb1_map,
        leontief_priors,
        graph_action_ctx,
        grounded_mission_keys,
        None,
    )
}

/// Verified cross-node Jetson receipt summary (`PKG-85` / `PKG-87` / `PKG-148` CR3).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct JetsonReceiptSummary {
    pub arrow_sha256: String,
    pub sbf_sha256: String,
    pub checkpoint: u64,
    pub generation: u64,
    /// Content-generation `snapshot_sha256` declared by the verified Jetson
    /// `.sbf` header and `.arrow` metadata (identical between both siblings
    /// by the receipt verification); used as the `PKG-148` CR3 generation
    /// binding of the actually loaded Jetson priors.
    pub snapshot_sha256: String,
}

fn sha256_hex_bytes(bytes: &[u8]) -> String {
    use sha2::Digest;
    let digest = sha2::Sha256::digest(bytes);
    let mut out = String::with_capacity(64);
    for b in digest {
        out.push_str(&format!("{:02x}", b));
    }
    out
}

/// Reads `<ipc_dir>/jetson/jetson_delivery_receipt.json` plus regular `.arrow`/`.sbf` artifacts,
/// verifies exact SHA-256 checksums, checkpoint alignment, and the 5 stability guards (`fail-closed`).
pub fn load_verified_jetson_leontief_priors(
    ipc_dir: &Path,
    expected_checkpoint: Option<u64>,
) -> Option<(JetsonReceiptSummary, Vec<LeontiefAtlasPrior>)> {
    let jetson_dir = ipc_dir.join("jetson");
    let receipt_path = jetson_dir.join("jetson_delivery_receipt.json");
    if !receipt_path.is_file() {
        return None;
    }
    let receipt_raw = std::fs::read_to_string(&receipt_path).ok()?;
    let receipt_val: serde_json::Value = serde_json::from_str(&receipt_raw).ok()?;
    let cp = receipt_val
        .get("checkpoint")
        .or_else(|| receipt_val.get("checkpoint_seq"))
        .and_then(|v| v.as_u64())?;
    if let Some(exp_cp) = expected_checkpoint {
        if cp != exp_cp {
            return None;
        }
    }
    let generation = receipt_val.get("generation").and_then(|v| v.as_u64())?;
    let expected_arrow_sha = receipt_val.get("arrow_sha256")?.as_str()?.trim().to_ascii_lowercase();
    let expected_sbf_sha = receipt_val.get("sbf_sha256")?.as_str()?.trim().to_ascii_lowercase();
    if expected_arrow_sha.len() != 64 || expected_sbf_sha.len() != 64 {
        return None;
    }

    let arrow_path = jetson_dir.join("leontief_atlas_priors.arrow");
    let sbf_path = jetson_dir.join("leontief_atlas_priors.sbf");
    let arrow_meta = std::fs::symlink_metadata(&arrow_path).ok()?;
    let sbf_meta = std::fs::symlink_metadata(&sbf_path).ok()?;
    if arrow_meta.file_type().is_symlink()
        || sbf_meta.file_type().is_symlink()
        || !arrow_meta.is_file()
        || !sbf_meta.is_file()
    {
        return None;
    }

    let arrow_bytes = std::fs::read(&arrow_path).ok()?;
    let sbf_bytes = std::fs::read(&sbf_path).ok()?;
    if arrow_bytes.is_empty()
        || sha256_hex_bytes(&arrow_bytes) != expected_arrow_sha
        || sha256_hex_bytes(&sbf_bytes) != expected_sbf_sha
    {
        return None;
    }

    let (hdr, records) = parse_leontief_atlas_priors_sbf(&sbf_bytes).ok()?;
    // The delivery receipt binds bytes, but the bytes must also declare the
    // same checkpoint and snapshot generation as the verified Arrow sibling.
    // Reject a mixed-generation pair even if both files were individually
    // hashed in a stale or incorrectly composed receipt.
    if hdr.checkpoint_seq != cp {
        return None;
    }
    let (arrow_snapshot_sha, arrow_checkpoint, _) =
        parse_leontief_atlas_priors_arrow_ipc(&arrow_bytes).ok()?;
    if arrow_checkpoint != Some(cp) {
        return None;
    }
    let sbf_snapshot_sha = hdr.snapshot_sha256.iter().map(|b| format!("{:02x}", b)).collect::<String>();
    if !arrow_snapshot_sha
        .as_deref()
        .is_some_and(|sha| sha.eq_ignore_ascii_case(&sbf_snapshot_sha))
    {
        return None;
    }
    let valid_priors: Vec<LeontiefAtlasPrior> = records
        .into_iter()
        .filter(|p| to_leontief_prior_snapshot(p).passes_five_guards() && validate_and_cap_leontief_e1_prior(p, 0).is_some())
        .collect();
    if valid_priors.is_empty() {
        return None;
    }

    Some((
        JetsonReceiptSummary {
            arrow_sha256: expected_arrow_sha,
            sbf_sha256: expected_sbf_sha,
            checkpoint: cp,
            generation,
            snapshot_sha256: sbf_snapshot_sha.to_ascii_lowercase(),
        },
        valid_priors,
    ))
}

// ===========================================================================
// PKG-148 CR3: Fail-closed live Leontief-UCB1 next-assignments reader on the
// shared STRICT SQLite WAL bus contract for `ipc/shadow_ipc_bus.sqlite3`.
//
// The Python planner (research/quality_atlas/release_learning.py,
// `plan_next_audit_assignments`) publishes its live next-assignment
// generations into the three STRICT tables `leontief_ucb1_generation`,
// `leontief_ucb1_assignment`, and `leontief_ucb1_receipt` of the canonical
// WAL bus. The daemon consumes them strictly read-only and fail-closed via
// rusqlite (`READ_ONLY` open flags, `query_only=ON`, `trusted_schema=OFF`,
// `foreign_keys=ON`, and an exact STRICT schema + WAL journal check): only a
// fully verified generation whose identity (`snapshot_sha256` +
// `checkpoint_seq`) exactly matches the generation of the ALREADY LOADED
// Leontief priors (SBF/Arrow, see `load_leontief_atlas_priors_and_generation`)
// may prepend its next-assignment `target_key`s into
// `combined_priority_candidates` ahead of
// `select_next_adaptive_mission_idx_with_grounding`. No JSON steering
// artifact is read and no JSON priors export is re-read in the Rust steering
// path. This is a pure steering reader - no second scheduler, and no oracle,
// arm-eligibility, reward, or E1/E2/E3 gate is added or altered. No live
// effect is ever derived from file existence alone.
//
// Gate matrix (any violation => zero candidates):
// - bus schema exactly matches the shared STRICT contract (columns, types,
//   NOT NULL, PK/FK/CHECK/UNIQUE constraints, STRICT marker, WAL journal)
// - CR4: the GLOBALLY newest `write_seq` row is queried FIRST without any
//   generation filter; its status and generation are checked only
//   AFTERWARDS. The generation identity binds via `generation_id` == the
//   loaded priors' `snapshot_sha256` (64-hex, case-insensitive) plus
//   `checkpoint_seq`, NEVER via `source_priors_sha256` (that column
//   carries the source export FILE hash, a different artifact than the
//   loaded generation identity). A newest ERROR/SKIPPED row whose identity
//   is NOT reconstructable (non-64-hex `generation_id`, e.g. the
//   fail-closed writer's synthetic `pkg148-cp<cp>-ws<seq>` id) blocks
//   every older SUCCESS; a newest row that is positively attributed to a
//   DIFFERENT generation neither steers nor blocks. An ERROR re-plan of the
//   exact expected generation therefore always closes the reader.
// - `status` == 'SUCCESS' (ERROR, SKIPPED_LIVE_INPUTS_MISSING, or anything
//   else => closed)
// - CR4: `updated_at` is fresh within the default TTL
//   `LEONTIEF_UCB1_GENERATION_TTL_SECS` (240s): an expired or unparsable
//   SUCCESS timestamp fails closed (the planner republishes on every
//   planning pass, so a stale SUCCESS must never keep steering)
// - `reward_policy` exactly 'zero' (CR2: only the zero policy guarantees that
//   no fabricated execution rewards steer the live mission selection)
// - `receipts_verified` == 1 (generation-bound reader receipts verified by the
//   writer itself, mirroring `scheduler_mmode::verify_reader_receipts`)
// - `gamma` == `scheduler_mmode::UCB1_DISCOUNT_GAMMA` (0.95) and
//   `exploration_reserve_ratio` ==
//   `scheduler_mmode::UCB1_EXPLORATION_RESERVE_RATIO` (0.15), 1e-12 band
// - `primal_rel_l1` / `primal_rel_linf` / `adjoint_rel_l1` / `adjoint_rel_linf`
//   finite and <= `scheduler_mmode::SPARSE_LEONTIEF_RESIDUUM_TOLERANCE` (1e-9)
// - `schema_version` == 1
// - `target_key`s from `leontief_ucb1_assignment` ordered by the exact
//   `assignment.rank` column: trimmed non-empty, first-occurrence dedup
//   (case-insensitive), rank order preserved, capped at
//   `LEONTIEF_UCB1_MAX_LIVE_CANDIDATES` (24); a negative rank closes the reader
// ===========================================================================

/// Canonical STRICT SQLite WAL bus filename inside the IPC root
/// (`<effective_ipc_dir>/shadow_ipc_bus.sqlite3`, PKG-148 CR3).
pub const SHADOW_IPC_BUS_DB_FILE: &str = "shadow_ipc_bus.sqlite3";

/// Schema version of the shared STRICT `leontief_ucb1_*` bus contract
/// (PKG-148 CR3). The reader accepts exactly this version.
pub const LEONTIEF_UCB1_BUS_SCHEMA_VERSION: i64 = 1;

/// Maximum number of live next-assignment `target_key` candidates ingested
/// from one verified artifact (bounded priority-list steering, PKG-148).
pub const LEONTIEF_UCB1_MAX_LIVE_CANDIDATES: usize = 24;

/// Default freshness TTL in seconds for the `updated_at` column of a
/// consumable `leontief_ucb1_generation` SUCCESS row (PKG-148 CR4). The
/// shared writers stamp every published generation with the current UTC
/// time and the planner republishes on every planning pass, so a SUCCESS
/// older than this TTL is stale and must fail closed instead of keep
/// steering the live mission selection.
pub const LEONTIEF_UCB1_GENERATION_TTL_SECS: u64 = 240;

/// Small clock-skew tolerance for the `updated_at` freshness gate
/// (`PKG-148` CR5): a stamp at most this many seconds ahead of the
/// reader's wall clock stays consumable (shared-bus writer/reader clock
/// drift), while anything further in the future is rejected fail-closed
/// instead of being silently saturated to age 0.
pub const LEONTIEF_UCB1_GENERATION_FUTURE_TOLERANCE_SECS: u64 = 30;

/// Verified live Leontief-UCB1 next-assignments read result (PKG-148 CR3).
#[derive(Debug, Clone, PartialEq)]
pub struct LeontiefUcb1LiveAssignments {
    /// Generation identity shared by the loaded priors and the bus generation.
    pub snapshot_sha256: String,
    pub checkpoint_seq: u64,
    /// Deduplicated, rank-ordered next-assignment target keys (<= 24).
    pub target_keys: Vec<String>,
    /// Exact `leontief_ucb1_assignment.rank` value per target key (parallel to
    /// `target_keys`); the rank always comes from the bus column, never from
    /// row or list positions.
    pub assignment_ranks: Vec<i64>,
    /// Compact `leontief_effect` summary for the daemon log line.
    pub effect: LeontiefUcb1EffectSummary,
}

/// Compact `leontief_effect` summary of a verified live artifact (PKG-148).
#[derive(Debug, Clone, Copy, PartialEq, Default)]
pub struct LeontiefUcb1EffectSummary {
    pub sequences_differ: bool,
    pub improved_boosted_targets: u64,
    pub boosted_target_count: u64,
    pub mean_boosted_rank_delta: f64,
    pub exploitation_selections: u64,
    pub distinct_exploitation_targets: u64,
}

/// True iff `value` is a trimmed 64-char ASCII-hex SHA-256 string.
fn is_64_hex_sha256(value: &str) -> bool {
    let trimmed = value.trim();
    trimmed.len() == 64 && trimmed.bytes().all(|b| b.is_ascii_hexdigit())
}

/// Parses the `updated_at` timestamp of a `leontief_ucb1_generation` row
/// into unix seconds (PKG-148 CR4 TTL gate). Accepts exactly the
/// ISO-8601/RFC-3339 forms the shared writers emit
/// (`datetime.now(timezone.utc).isoformat()`, e.g.
/// `2026-12-24T19:00:00.123456+00:00`, plus the `Z` suffix form); any
/// explicit UTC offset is normalized to UTC. Returns `None` for anything
/// else (naive timestamps, other formats) so an unparsable freshness stamp
/// fails closed.
fn parse_bus_updated_at_unix_secs(raw: &str) -> Option<u64> {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return None;
    }
    let parsed = chrono::DateTime::parse_from_rfc3339(trimmed).ok()?;
    let unix = parsed.timestamp();
    if unix < 0 {
        return None;
    }
    Some(unix as u64)
}

/// One expected STRICT column of the `leontief_ucb1_*` bus contract
/// (`PRAGMA table_info` projection: name, declared type, NOT NULL, PK index).
struct LeontiefUcb1BusColumnSpec {
    name: &'static str,
    column_type: &'static str,
    notnull: bool,
    pk: i64,
}

const fn col(name: &'static str, column_type: &'static str, notnull: bool, pk: i64) -> LeontiefUcb1BusColumnSpec {
    LeontiefUcb1BusColumnSpec { name, column_type, notnull, pk }
}

/// Exact STRICT column layout of `leontief_ucb1_generation` (shared contract).
const LEONTIEF_UCB1_GENERATION_COLUMNS: &[LeontiefUcb1BusColumnSpec] = &[
    col("generation_id", "TEXT", false, 1),
    col("write_seq", "INTEGER", true, 0),
    col("checkpoint_seq", "INTEGER", true, 0),
    col("status", "TEXT", true, 0),
    col("reward_policy", "TEXT", true, 0),
    col("gamma", "REAL", true, 0),
    col("exploration_reserve_ratio", "REAL", true, 0),
    col("primal_rel_l1", "REAL", true, 0),
    col("primal_rel_linf", "REAL", true, 0),
    col("adjoint_rel_l1", "REAL", true, 0),
    col("adjoint_rel_linf", "REAL", true, 0),
    col("receipts_verified", "INTEGER", true, 0),
    col("effect_sequences_differ", "INTEGER", true, 0),
    col("effect_improved_boosted_targets", "INTEGER", true, 0),
    col("effect_boosted_target_count", "INTEGER", true, 0),
    col("effect_mean_boosted_rank_delta", "REAL", true, 0),
    col("effect_exploitation_selections", "INTEGER", true, 0),
    col("effect_distinct_exploitation_targets", "INTEGER", true, 0),
    col("source_priors_sha256", "TEXT", true, 0),
    col("source_edges_sha256", "TEXT", true, 0),
    col("updated_at", "TEXT", true, 0),
    col("schema_version", "INTEGER", true, 0),
];

/// Exact STRICT column layout of `leontief_ucb1_assignment` (shared contract).
const LEONTIEF_UCB1_ASSIGNMENT_COLUMNS: &[LeontiefUcb1BusColumnSpec] = &[
    col("generation_id", "TEXT", false, 1),
    col("rank", "INTEGER", false, 2),
    col("step", "INTEGER", true, 0),
    col("target_key", "TEXT", true, 0),
    col("is_exploration", "INTEGER", true, 0),
    col("channel", "TEXT", true, 0),
];

/// Exact STRICT column layout of `leontief_ucb1_receipt` (shared contract).
const LEONTIEF_UCB1_RECEIPT_COLUMNS: &[LeontiefUcb1BusColumnSpec] = &[
    col("generation_id", "TEXT", false, 1),
    col("reader_id", "TEXT", false, 2),
    col("total_steps", "INTEGER", true, 0),
    col("exploration_pulls", "INTEGER", true, 0),
    col("verified", "INTEGER", true, 0),
];

/// Verifies one `leontief_ucb1_*` table against the shared STRICT contract:
/// the stored DDL must exist, be STRICT, carry the required UNIQUE / PK / FK
/// / CHECK constraint tokens (whitespace- and case-insensitively), and expose
/// exactly the contracted columns in the contracted order and types.
fn verify_leontief_ucb1_bus_table(
    conn: &rusqlite::Connection,
    table: &str,
    expected_columns: &[LeontiefUcb1BusColumnSpec],
    required_constraint_fragments: &[&str],
) -> Result<(), String> {
    let ddl: Option<String> = conn
        .query_row(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?1",
            rusqlite::params![table],
            |row| row.get(0),
        )
        .map_err(|e| format!("sqlite_master lookup for {table} failed: {e}"))?;
    let Some(ddl) = ddl else {
        return Err(format!("table {table} is missing"));
    };
    // Whitespace-insensitive, case-insensitive normalization of the stored DDL
    // so contract-equivalent writer formatting never fails the check while a
    // dropped or weakened constraint token always does.
    let normalized: String = ddl
        .to_ascii_lowercase()
        .chars()
        .filter(|c| !c.is_whitespace())
        .collect();
    if !(normalized.ends_with(")strict;") || normalized.ends_with(")strict")) {
        return Err(format!("table {table} is not STRICT"));
    }
    for fragment in required_constraint_fragments {
        if !normalized.contains(fragment) {
            return Err(format!(
                "table {table} is missing required constraint '{fragment}'"
            ));
        }
    }
    let mut stmt = conn
        .prepare(&format!("PRAGMA table_info({table})"))
        .map_err(|e| format!("table_info({table}) failed: {e}"))?;
    let mut rows = stmt
        .query([])
        .map_err(|e| format!("table_info({table}) query failed: {e}"))?;
    let mut index = 0usize;
    while let Some(row) = rows
        .next()
        .map_err(|e| format!("table_info({table}) row failed: {e}"))?
    {
        let expected = expected_columns
            .get(index)
            .ok_or_else(|| format!("table {table} has more columns than the contract"))?;
        let name: String = row
            .get(1)
            .map_err(|e| format!("table_info({table}) name failed: {e}"))?;
        let column_type: String = row
            .get(2)
            .map_err(|e| format!("table_info({table}) type failed: {e}"))?;
        let notnull: i64 = row
            .get(3)
            .map_err(|e| format!("table_info({table}) notnull failed: {e}"))?;
        let pk: i64 = row
            .get(5)
            .map_err(|e| format!("table_info({table}) pk failed: {e}"))?;
        if name != expected.name {
            return Err(format!(
                "table {table} column #{index} is '{name}', expected '{}'",
                expected.name
            ));
        }
        if !column_type.eq_ignore_ascii_case(expected.column_type) {
            return Err(format!(
                "table {table} column {name} type is '{column_type}', expected '{}'",
                expected.column_type
            ));
        }
        // STRICT PRIMARY KEY columns are implicitly NOT NULL; PRAGMA table_info
        // may report either 0 or 1 for them depending on the writer's explicit
        // declaration, so only non-PK columns assert the NOT NULL flag.
        if expected.pk == 0 && notnull != i64::from(expected.notnull) {
            return Err(format!(
                "table {table} column {name} NOT NULL flag is {notnull}, expected {}",
                i64::from(expected.notnull)
            ));
        }
        if pk != expected.pk {
            return Err(format!(
                "table {table} column {name} pk index is {pk}, expected {}",
                expected.pk
            ));
        }
        index += 1;
    }
    if index != expected_columns.len() {
        return Err(format!(
            "table {table} has {index} columns, expected {}",
            expected_columns.len()
        ));
    }
    Ok(())
}

/// Verifies the shared STRICT SQLite WAL contract of the `leontief_ucb1_*`
/// tables on `shadow_ipc_bus.sqlite3` (WAL journal + all three tables with
/// the exact contracted columns, types, and constraint tokens).
fn verify_leontief_ucb1_bus_schema(conn: &rusqlite::Connection) -> Result<(), String> {
    let journal_mode: String = conn
        .query_row("PRAGMA journal_mode", [], |row| row.get(0))
        .map_err(|e| format!("journal_mode query failed: {e}"))?;
    if !journal_mode.eq_ignore_ascii_case("wal") {
        return Err(format!("journal_mode '{journal_mode}' is not WAL"));
    }
    verify_leontief_ucb1_bus_table(
        conn,
        "leontief_ucb1_generation",
        LEONTIEF_UCB1_GENERATION_COLUMNS,
        &[
            "unique(write_seq)",
            "check(statusin('success','error','skipped_live_inputs_missing'))",
            "check(receipts_verifiedin(0,1))",
            "check(effect_sequences_differin(0,1))",
        ],
    )?;
    verify_leontief_ucb1_bus_table(
        conn,
        "leontief_ucb1_assignment",
        LEONTIEF_UCB1_ASSIGNMENT_COLUMNS,
        &[
            "primarykey(generation_id,rank)",
            "foreignkey(generation_id)referencesleontief_ucb1_generation(generation_id)ondeletecascade",
            "check(is_explorationin(0,1))",
            "check(channelin('head','exploitation'))",
        ],
    )?;
    verify_leontief_ucb1_bus_table(
        conn,
        "leontief_ucb1_receipt",
        LEONTIEF_UCB1_RECEIPT_COLUMNS,
        &[
            "primarykey(generation_id,reader_id)",
            "foreignkey(generation_id)referencesleontief_ucb1_generation(generation_id)ondeletecascade",
            "check(verifiedin(0,1))",
        ],
    )?;
    Ok(())
}

/// SELECT column list of `leontief_ucb1_generation` shared by the CR4
/// reader queries (globally newest `write_seq` first, then the exact
/// expected generation fallback).
const LEONTIEF_UCB1_GENERATION_SELECT_COLUMNS: &str = "generation_id, write_seq, checkpoint_seq, status, reward_policy, gamma,
        exploration_reserve_ratio, primal_rel_l1, primal_rel_linf,
        adjoint_rel_l1, adjoint_rel_linf, receipts_verified,
        effect_sequences_differ, effect_improved_boosted_targets,
        effect_boosted_target_count, effect_mean_boosted_rank_delta,
        effect_exploitation_selections, effect_distinct_exploitation_targets,
        updated_at, schema_version";

/// Fail-closed PKG-148 CR3/CR4 reader for the live Leontief-UCB1
/// next-assignment generations in `<ipc_dir>/shadow_ipc_bus.sqlite3`
/// (STRICT SQLite WAL bus).
///
/// Binds to the EXACT generation identity of the already-loaded Leontief
/// priors (`expected_generation`, sourced from
/// `load_leontief_atlas_priors_and_generation` /
/// `resolve_unique_leontief_priors_generation`; a mixed generation therefore
/// never reaches this reader) and returns `None` (zero candidates) whenever
/// the bus is missing, the STRICT schema does not match the shared contract,
/// the journal is not WAL, or no verified generation is consumable.
///
/// CR4 row selection: the GLOBALLY newest `write_seq` row is queried FIRST
/// without any generation filter and its status/generation are checked
/// afterwards. The generation identity binds via `generation_id` == the
/// loaded priors' `snapshot_sha256` (never via `source_priors_sha256`,
/// which carries the source export file hash). A globally newest
/// ERROR/SKIPPED row without a reconstructable identity (non-64-hex
/// `generation_id`) blocks every older SUCCESS; a newest row positively
/// attributed to a different generation falls back to the newest row of the
/// exact expected generation. The consumed row must be fully verified
/// (`status` SUCCESS, `reward_policy` zero, `receipts_verified` 1,
/// canonical gamma/reserve, residua <= 1e-9, `schema_version` 1) and its
/// `updated_at` must be fresh within the default TTL
/// (`LEONTIEF_UCB1_GENERATION_TTL_SECS`); an expired or unparsable
/// timestamp fails closed. The `leontief_ucb1_assignment` rows must carry
/// at least one usable `target_key`. File existence alone never has a live
/// effect. On success returns the exact generation identity, the
/// deduplicated rank-ordered `target_key` candidates with their exact bus
/// `assignment.rank` values (<= `LEONTIEF_UCB1_MAX_LIVE_CANDIDATES`), and the
/// compact `leontief_effect` summary for the daemon log line.
pub fn load_verified_leontief_ucb1_next_assignments(
    ipc_dir: &Path,
    expected_generation: &crate::scheduler_mmode::QueueGeneration,
) -> Option<LeontiefUcb1LiveAssignments> {
    let expected_sha = expected_generation.snapshot_sha256.trim().to_ascii_lowercase();
    if !is_64_hex_sha256(&expected_sha) {
        eprintln!(
            "[LeontiefSparseUcb1] expected generation snapshot_sha256 is not a 64-hex sha (fail-closed)"
        );
        return None;
    }
    if expected_generation.checkpoint_seq == 0 {
        eprintln!(
            "[LeontiefSparseUcb1] expected generation checkpoint_seq must be > 0 (fail-closed)"
        );
        return None;
    }
    let bus_path = ipc_dir.join(SHADOW_IPC_BUS_DB_FILE);
    if !bus_path.is_file() {
        // A missing bus is the normal idle state: no candidates and no live
        // effect derived from file existence.
        return None;
    }
    let conn = match rusqlite::Connection::open_with_flags(
        &bus_path,
        rusqlite::OpenFlags::SQLITE_OPEN_READ_ONLY | rusqlite::OpenFlags::SQLITE_OPEN_NO_MUTEX,
    ) {
        Ok(conn) => conn,
        Err(e) => {
            eprintln!(
                "[LeontiefSparseUcb1] Failed opening {} read-only: {} (fail-closed)",
                bus_path.display(),
                e
            );
            return None;
        }
    };
    // Contract connection settings (pure connection state, valid on a
    // READ_ONLY handle): query_only, untrusted schema, FK enforcement.
    if let Err(e) = conn.execute_batch(
        "PRAGMA query_only = ON; PRAGMA trusted_schema = OFF; PRAGMA foreign_keys = ON;",
    ) {
        eprintln!(
            "[LeontiefSparseUcb1] Failed applying reader pragmas on {}: {} (fail-closed)",
            bus_path.display(),
            e
        );
        return None;
    }
    // Idle-state probe: a bus without ANY leontief_ucb1_* table is the normal
    // not-yet-planned state (the shared writer contract is not deployed yet).
    // Exactly like a missing bus file this is silent: no candidates, no live
    // effect, and no log noise. A PARTIAL or weakened table presence still
    // fails closed loudly in the schema check below.
    let leontief_table_count: i64 = match conn.query_row(
        "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name IN ('leontief_ucb1_generation', 'leontief_ucb1_assignment', 'leontief_ucb1_receipt')",
        [],
        |row| row.get(0),
    ) {
        Ok(count) => count,
        Err(e) => {
            eprintln!(
                "[LeontiefSparseUcb1] Failed probing leontief tables on {}: {} (fail-closed)",
                bus_path.display(),
                e
            );
            return None;
        }
    };
    if leontief_table_count == 0 {
        return None;
    }
    if let Err(e) = verify_leontief_ucb1_bus_schema(&conn) {
        eprintln!(
            "[LeontiefSparseUcb1] {} schema check failed: {} (fail-closed)",
            bus_path.display(),
            e
        );
        return None;
    }
    // CR5: pin generation, fallback/blocking rows and assignments to one WAL
    // snapshot. A same-generation re-plan may replace all three tables in one
    // writer transaction; reading them in autocommit could otherwise combine
    // old generation metadata with new assignments.
    let tx = match conn.unchecked_transaction() {
        Ok(tx) => tx,
        Err(e) => {
            eprintln!(
                "[LeontiefSparseUcb1] Failed starting the WAL read transaction: {} (fail-closed)",
                e
            );
            return None;
        }
    };

    struct GenerationRow {
        generation_id: String,
        write_seq: i64,
        checkpoint_seq: i64,
        status: String,
        reward_policy: String,
        gamma: f64,
        exploration_reserve_ratio: f64,
        primal_rel_l1: f64,
        primal_rel_linf: f64,
        adjoint_rel_l1: f64,
        adjoint_rel_linf: f64,
        receipts_verified: i64,
        effect_sequences_differ: i64,
        effect_improved_boosted_targets: i64,
        effect_boosted_target_count: i64,
        effect_mean_boosted_rank_delta: f64,
        effect_exploitation_selections: i64,
        effect_distinct_exploitation_targets: i64,
        updated_at: String,
        schema_version: i64,
    }
    // Non-capturing (Copy) row mapper shared by both CR4 queries below.
    let map_generation_row = |row: &rusqlite::Row<'_>| -> rusqlite::Result<GenerationRow> {
        Ok(GenerationRow {
            generation_id: row.get(0)?,
            write_seq: row.get(1)?,
            checkpoint_seq: row.get(2)?,
            status: row.get(3)?,
            reward_policy: row.get(4)?,
            gamma: row.get(5)?,
            exploration_reserve_ratio: row.get(6)?,
            primal_rel_l1: row.get(7)?,
            primal_rel_linf: row.get(8)?,
            adjoint_rel_l1: row.get(9)?,
            adjoint_rel_linf: row.get(10)?,
            receipts_verified: row.get(11)?,
            effect_sequences_differ: row.get(12)?,
            effect_improved_boosted_targets: row.get(13)?,
            effect_boosted_target_count: row.get(14)?,
            effect_mean_boosted_rank_delta: row.get(15)?,
            effect_exploitation_selections: row.get(16)?,
            effect_distinct_exploitation_targets: row.get(17)?,
            updated_at: row.get(18)?,
            schema_version: row.get(19)?,
        })
    };
    // CR4-1: query the GLOBALLY newest `write_seq` row FIRST, without any
    // generation filter. Generation attribution happens strictly AFTERWARDS
    // on the fetched row: filtering by the expected generation up front
    // would let a newer ERROR re-plan whose identity cannot be reconstructed
    // (the fail-closed writer's synthetic `pkg148-cp<cp>-ws<seq>` id) hide
    // behind an older SUCCESS of the expected generation.
    let newest_generation_sql = format!(
        "SELECT {} FROM leontief_ucb1_generation
         ORDER BY write_seq DESC
         LIMIT 1",
        LEONTIEF_UCB1_GENERATION_SELECT_COLUMNS
    );
    let newest_row = tx.query_row(&newest_generation_sql, [], map_generation_row);
    let newest = match newest_row {
        Ok(row) => row,
        Err(rusqlite::Error::QueryReturnedNoRows) => {
            // An empty generation table is the normal not-yet-planned state
            // (never a live effect).
            return None;
        }
        Err(e) => {
            eprintln!(
                "[LeontiefSparseUcb1] Failed querying the globally newest generation row: {} (fail-closed)",
                e
            );
            return None;
        }
    };

    // CR4-2: a row's generation identity is reconstructable exactly when its
    // `generation_id` is a 64-hex snapshot sha; the identity then binds via
    // `generation_id` == the loaded priors' `snapshot_sha256` plus
    // `checkpoint_seq` - NEVER via `source_priors_sha256` (that column
    // carries the hash of the source priors export FILE, a different
    // artifact than the loaded generation identity).
    let newest_identity_reconstructable = is_64_hex_sha256(&newest.generation_id);
    let newest_is_expected_generation = newest
        .generation_id
        .trim()
        .eq_ignore_ascii_case(&expected_sha)
        && newest.checkpoint_seq == expected_generation.checkpoint_seq as i64;
    let gen = if newest_is_expected_generation {
        if newest.status != "SUCCESS" {
            // Newest write_seq row of the EXACT expected generation is an
            // ERROR/SKIPPED re-plan: the reader closes fail-closed.
            eprintln!(
                "[LeontiefSparseUcb1] generation write_seq={} status='{}' is not SUCCESS (fail-closed)",
                newest.write_seq, newest.status
            );
            return None;
        }
        newest
    } else if newest.status != "SUCCESS" && !newest_identity_reconstructable {
        // CR4-1: the globally newest write is an ERROR/SKIPPED row whose
        // generation identity is NOT reconstructable (a non-64-hex
        // `generation_id`, e.g. the fail-closed writer's synthetic
        // `pkg148-cp<cp>-ws<seq>` id). It may well be an ERROR re-plan of
        // the EXACT expected generation whose identity was lost on the
        // fail-closed path, so it must block every older SUCCESS
        // (fail-closed) instead of letting a stale SUCCESS keep steering.
        eprintln!(
            "[LeontiefSparseUcb1] globally newest write_seq={} status='{}' carries no reconstructable generation identity - older SUCCESS rows are blocked (fail-closed)",
            newest.write_seq, newest.status
        );
        return None;
    } else {
        // The globally newest row is either a SUCCESS of another generation
        // or a non-SUCCESS row that is POSITIVELY attributed (64-hex
        // `generation_id` + checkpoint) to another generation: it neither
        // steers nor blocks the loaded generation. Fall back to the newest
        // row of the EXACT expected generation (CR4-2: matched via
        // `generation_id` == `snapshot_sha256`, never via
        // `source_priors_sha256`).
        let expected_generation_sql = format!(
            "SELECT {} FROM leontief_ucb1_generation
             WHERE generation_id = ?1 COLLATE NOCASE AND checkpoint_seq = ?2
             ORDER BY write_seq DESC
             LIMIT 1",
            LEONTIEF_UCB1_GENERATION_SELECT_COLUMNS
        );
        let expected_row = tx.query_row(
            &expected_generation_sql,
            rusqlite::params![expected_sha, expected_generation.checkpoint_seq as i64],
            map_generation_row,
        );
        match expected_row {
            Ok(row) => {
                if row.status != "SUCCESS" {
                    // An ERROR re-plan of the exact expected generation
                    // closes the reader (its newest matching write_seq row
                    // must be a verified SUCCESS).
                    eprintln!(
                        "[LeontiefSparseUcb1] generation write_seq={} status='{}' is not SUCCESS (fail-closed)",
                        row.write_seq, row.status
                    );
                    return None;
                }
                // PKG-148 CR5 fallback error lock (exact mirror of the
                // shared Python reader contract): a non-attributable
                // ERROR/SKIPPED row (non-64-hex `generation_id`, e.g. the
                // fail-closed writers' synthetic `pkg148-cp<cp>-ws<seq>`
                // ids) with write_seq S keeps blocking the expected
                // generation whose newest row carries write_seq < S - even
                // when a LATER SUCCESS of another generation has become
                // the globally newest row (the CR4-1 newest-row gate alone
                // no longer sees the blocker then). Only a newer SUCCESS
                // of the SAME expected generation (write_seq > S) lifts
                // the lock; attributable non-SUCCESS rows of other
                // generations never block.
                let mut blocking_stmt = match tx.prepare(
                    "SELECT generation_id, write_seq, status FROM leontief_ucb1_generation
                     WHERE status != 'SUCCESS' AND write_seq > ?1
                     ORDER BY write_seq DESC",
                ) {
                    Ok(stmt) => stmt,
                    Err(e) => {
                        eprintln!(
                            "[LeontiefSparseUcb1] Failed preparing the CR5 blocking-row scan: {} (fail-closed)",
                            e
                        );
                        return None;
                    }
                };
                let blocking_rows = match blocking_stmt.query_map(
                    rusqlite::params![row.write_seq],
                    |b| {
                        Ok((
                            b.get::<_, String>(0)?,
                            b.get::<_, i64>(1)?,
                            b.get::<_, String>(2)?,
                        ))
                    },
                ) {
                    Ok(rows) => rows,
                    Err(e) => {
                        eprintln!(
                            "[LeontiefSparseUcb1] Failed querying CR5 blocking rows: {} (fail-closed)",
                            e
                        );
                        return None;
                    }
                };
                for blocking in blocking_rows {
                    let (blocking_id, blocking_seq, blocking_status) = match blocking {
                        Ok(triple) => triple,
                        Err(e) => {
                            eprintln!(
                                "[LeontiefSparseUcb1] Failed reading CR5 blocking row: {} (fail-closed)",
                                e
                            );
                            return None;
                        }
                    };
                    if !is_64_hex_sha256(&blocking_id) {
                        eprintln!(
                            "[LeontiefSparseUcb1] non-attributable {} row write_seq={} (generation_id='{}') blocks the expected generation write_seq={} - only a newer SUCCESS of the same generation lifts the lock (fail-closed)",
                            blocking_status, blocking_seq, blocking_id, row.write_seq
                        );
                        return None;
                    }
                }
                row
            }
            Err(rusqlite::Error::QueryReturnedNoRows) => {
                // No generation row for the exact loaded priors identity:
                // the normal idle / not-yet-planned state (never a live
                // effect).
                return None;
            }
            Err(e) => {
                eprintln!(
                    "[LeontiefSparseUcb1] Failed querying the expected generation row: {} (fail-closed)",
                    e
                );
                return None;
            }
        }
    };

    // Gate 1: contract schema version.
    if gen.schema_version != LEONTIEF_UCB1_BUS_SCHEMA_VERSION {
        eprintln!(
            "[LeontiefSparseUcb1] schema_version={} != {} (fail-closed)",
            gen.schema_version, LEONTIEF_UCB1_BUS_SCHEMA_VERSION
        );
        return None;
    }

    // Gate 2 (CR4): the verified SUCCESS row must be FRESH. The shared
    // writers stamp every published generation with `updated_at`, and the
    // planner republishes on every planning pass, so a SUCCESS older than
    // the default TTL (`LEONTIEF_UCB1_GENERATION_TTL_SECS` = 240s) is
    // stale and fails closed - an expired SUCCESS must never keep steering
    // the live mission selection. An unparsable timestamp is treated as
    // expired (fail-closed).
    let now_unix_secs = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|elapsed| elapsed.as_secs())
        .unwrap_or(u64::MAX);
    match parse_bus_updated_at_unix_secs(&gen.updated_at) {
        Some(updated_at_unix) => {
            // CR5: a timestamp in the future beyond the small skew
            // tolerance is rejected fail-closed; the previous
            // `saturating_sub` silently mapped ANY future stamp to age 0
            // and kept it consumable. Current and slightly-ahead stamps
            // (writer/reader clock drift within the tolerance) stay
            // consumable.
            if updated_at_unix
                > now_unix_secs.saturating_add(LEONTIEF_UCB1_GENERATION_FUTURE_TOLERANCE_SECS)
            {
                eprintln!(
                    "[LeontiefSparseUcb1] generation write_seq={} updated_at='{}' is ahead of the reader clock by {}s (> {}s tolerance) (fail-closed)",
                    gen.write_seq,
                    gen.updated_at,
                    updated_at_unix.saturating_sub(now_unix_secs),
                    LEONTIEF_UCB1_GENERATION_FUTURE_TOLERANCE_SECS
                );
                return None;
            }
            let age_secs = now_unix_secs.saturating_sub(updated_at_unix);
            if age_secs > LEONTIEF_UCB1_GENERATION_TTL_SECS {
                eprintln!(
                    "[LeontiefSparseUcb1] generation write_seq={} updated_at='{}' is stale: age {}s > TTL {}s (fail-closed)",
                    gen.write_seq,
                    gen.updated_at,
                    age_secs,
                    LEONTIEF_UCB1_GENERATION_TTL_SECS
                );
                return None;
            }
        }
        None => {
            eprintln!(
                "[LeontiefSparseUcb1] generation write_seq={} updated_at='{}' is not a parsable ISO-8601 UTC timestamp (fail-closed)",
                gen.write_seq, gen.updated_at
            );
            return None;
        }
    }

    // Gate 3: generation-bound reader receipts must be verified by the writer.
    if gen.receipts_verified != 1 {
        eprintln!(
            "[LeontiefSparseUcb1] generation write_seq={} receipts_verified={} != 1 (fail-closed)",
            gen.write_seq, gen.receipts_verified
        );
        return None;
    }

    // Gate 4: queue hyperparameters must match the canonical contract.
    if !(gen.gamma.is_finite()
        && (gen.gamma - crate::scheduler_mmode::UCB1_DISCOUNT_GAMMA).abs() <= 1e-12)
    {
        eprintln!(
            "[LeontiefSparseUcb1] gamma={} != {} (fail-closed)",
            gen.gamma,
            crate::scheduler_mmode::UCB1_DISCOUNT_GAMMA
        );
        return None;
    }
    if !(gen.exploration_reserve_ratio.is_finite()
        && (gen.exploration_reserve_ratio
            - crate::scheduler_mmode::UCB1_EXPLORATION_RESERVE_RATIO)
            .abs()
            <= 1e-12)
    {
        eprintln!(
            "[LeontiefSparseUcb1] exploration_reserve_ratio={} != {} (fail-closed)",
            gen.exploration_reserve_ratio,
            crate::scheduler_mmode::UCB1_EXPLORATION_RESERVE_RATIO
        );
        return None;
    }

    // Gate 5: contagion primal/adjoint residua must be finite and <= 1e-9.
    for (field, residuum) in [
        ("primal_rel_l1", gen.primal_rel_l1),
        ("primal_rel_linf", gen.primal_rel_linf),
        ("adjoint_rel_l1", gen.adjoint_rel_l1),
        ("adjoint_rel_linf", gen.adjoint_rel_linf),
    ] {
        if !(residuum.is_finite()
            && residuum.abs() <= crate::scheduler_mmode::SPARSE_LEONTIEF_RESIDUUM_TOLERANCE)
        {
            eprintln!(
                "[LeontiefSparseUcb1] {}={} exceeds {} (fail-closed)",
                field,
                residuum,
                crate::scheduler_mmode::SPARSE_LEONTIEF_RESIDUUM_TOLERANCE
            );
            return None;
        }
    }

    // Gate 6: `reward_policy` must be exactly "zero" (CR2). Missing, demo
    // (`demo_top_cascade`), or any other policy is rejected fail-closed: only
    // the zero policy guarantees that the live bus records no fabricated
    // execution rewards that could steer the mission selection.
    if gen.reward_policy != "zero" {
        eprintln!(
            "[LeontiefSparseUcb1] reward_policy='{}' is not exactly 'zero' (fail-closed)",
            gen.reward_policy
        );
        return None;
    }

    // Gate 7: assignments of the verified generation, ordered by the exact
    // `assignment.rank` column; trimmed non-empty, first-occurrence dedup
    // (case-insensitive), capped at 24. A negative rank closes the reader.
    let mut stmt = match tx.prepare(
        "SELECT rank, target_key FROM leontief_ucb1_assignment
         WHERE generation_id = ?1 ORDER BY rank ASC",
    ) {
        Ok(stmt) => stmt,
        Err(e) => {
            eprintln!(
                "[LeontiefSparseUcb1] Failed preparing assignment query: {} (fail-closed)",
                e
            );
            return None;
        }
    };
    let assignment_rows = match stmt.query_map(
        rusqlite::params![gen.generation_id],
        |row| Ok((row.get::<_, i64>(0)?, row.get::<_, String>(1)?)),
    ) {
        Ok(rows) => rows,
        Err(e) => {
            eprintln!(
                "[LeontiefSparseUcb1] Failed querying assignments: {} (fail-closed)",
                e
            );
            return None;
        }
    };
    let mut seen: std::collections::HashSet<String> = std::collections::HashSet::new();
    let mut target_keys: Vec<String> = Vec::new();
    let mut assignment_ranks: Vec<i64> = Vec::new();
    for row in assignment_rows {
        let (rank, raw_key) = match row {
            Ok(pair) => pair,
            Err(e) => {
                eprintln!(
                    "[LeontiefSparseUcb1] Failed reading assignment row: {} (fail-closed)",
                    e
                );
                return None;
            }
        };
        if rank < 0 {
            eprintln!(
                "[LeontiefSparseUcb1] assignment rank {rank} is negative (fail-closed)"
            );
            return None;
        }
        let key = raw_key.trim();
        if key.is_empty() {
            continue;
        }
        if seen.insert(key.to_ascii_lowercase()) {
            target_keys.push(key.to_string());
            assignment_ranks.push(rank);
            if target_keys.len() >= LEONTIEF_UCB1_MAX_LIVE_CANDIDATES {
                break;
            }
        }
    }
    if target_keys.is_empty() {
        eprintln!(
            "[LeontiefSparseUcb1] verified generation carries no non-empty assignment target_keys (fail-closed)"
        );
        return None;
    }

    drop(stmt);
    if let Err(e) = tx.commit() {
        eprintln!(
            "[LeontiefSparseUcb1] Failed completing the WAL read transaction: {} (fail-closed)",
            e
        );
        return None;
    }

    let effect = LeontiefUcb1EffectSummary {
        sequences_differ: gen.effect_sequences_differ == 1,
        improved_boosted_targets: gen.effect_improved_boosted_targets.max(0) as u64,
        boosted_target_count: gen.effect_boosted_target_count.max(0) as u64,
        mean_boosted_rank_delta: if gen.effect_mean_boosted_rank_delta.is_finite() {
            gen.effect_mean_boosted_rank_delta
        } else {
            0.0
        },
        exploitation_selections: gen.effect_exploitation_selections.max(0) as u64,
        distinct_exploitation_targets: gen.effect_distinct_exploitation_targets.max(0) as u64,
    };

    Some(LeontiefUcb1LiveAssignments {
        snapshot_sha256: expected_sha,
        checkpoint_seq: expected_generation.checkpoint_seq,
        target_keys,
        assignment_ranks,
        effect,
    })
}

/// Prepends verified live Leontief-UCB1 next-assignment keys ahead of the
/// existing priority candidates without introducing duplicates
/// (case-insensitive; keys already present keep their position and are not
/// duplicated). Returns the number of prepended keys.
pub fn prepend_leontief_ucb1_live_candidates(
    combined_priority_candidates: &mut Vec<String>,
    live: &LeontiefUcb1LiveAssignments,
) -> usize {
    let mut prepend: Vec<String> = Vec::with_capacity(live.target_keys.len());
    for key in &live.target_keys {
        if combined_priority_candidates
            .iter()
            .any(|existing| existing.eq_ignore_ascii_case(key))
        {
            continue;
        }
        if prepend.iter().any(|existing| existing.eq_ignore_ascii_case(key)) {
            continue;
        }
        prepend.push(key.clone());
    }
    let prepended = prepend.len();
    if prepended > 0 {
        let mut merged = prepend;
        merged.append(combined_priority_candidates);
        *combined_priority_candidates = merged;
    }
    prepended
}

// ===========================================================================
// PKG-148 CR2: rank-dependent live steering candidates.
//
// Prepending the verified live `target_key`s into the daemon-side priority
// list alone cannot carry rank: the mission evaluation consumes
// `cypher_priority_candidates` as an effectively unordered set with a
// uniform 0.30 boost, so the planner's rank order inside the verified
// artifact is lost. The separate candidate type below therefore carries the
// complete target identity plus the exact artifact rank and is handed
// directly to the actual mission evaluation
// (`select_next_adaptive_mission_idx_with_grounding_and_live_ranks`), which
// applies a strictly monotonic rank-scaled bonus. The existing prepend path,
// the uniform cypher bonus, and every Sophia/Grounding/arm guard stay
// unchanged - this remains pure steering input, not a second scheduler.
// ===========================================================================

/// Rank-dependent live Leontief-UCB1 steering candidate (`PKG-148` CR2/CR3).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LeontiefUcb1LiveRankedCandidate {
    /// Complete target identity: the exact `protocol::module::function` key
    /// from the verified live bus assignments (full-string, case-insensitive
    /// match required - partial or substring keys never match).
    pub target_key: String,
    /// Exact `leontief_ucb1_assignment.rank` of this target inside the
    /// verified generation (always sourced from the bus column, never from
    /// row or list positions; 0 with a dense 0-based writer).
    pub rank: usize,
}

impl LeontiefUcb1LiveAssignments {
    /// Rank-preserving steering view of the verified live target keys: every
    /// key keeps its exact `leontief_ucb1_assignment.rank` from the bus.
    pub fn ranked_candidates(&self) -> Vec<LeontiefUcb1LiveRankedCandidate> {
        self.target_keys
            .iter()
            .zip(self.assignment_ranks.iter())
            .map(|(target_key, rank)| LeontiefUcb1LiveRankedCandidate {
                target_key: target_key.clone(),
                rank: *rank as usize,
            })
            .collect()
    }
}

/// Maximum rank-dependent live steering bonus: the bonus a mission receives
/// whose complete target identity matches live rank 0 (`PKG-148` CR2).
pub const LEONTIEF_UCB1_LIVE_RANK0_BONUS: f64 = 0.30;

/// Strictly rank-dependent live steering bonus for one mission target
/// (`PKG-148` CR2/CR3): `LEONTIEF_UCB1_LIVE_RANK0_BONUS * (len - effective_rank)
/// / len` for the best-ranked live candidate whose complete target identity
/// matches `mission_target_key` (case-insensitive, full string).
/// `effective_rank` is the candidate's position in the sorted list of the
/// live ranks, so the best-ranked live candidate always earns the full
/// bonus regardless of whether the writer emitted dense 0-based, 1-based,
/// or sparse/gapped rank values (`PKG-148` CR5: the returned candidates
/// keep their ORIGINAL bus `rank` values - only the bonus scaling is
/// positional). The bonus strictly
/// decreases with rank, so reversing the live candidate order provably swaps
/// the bonuses of two matched missions. Returns 0.0 when the list is empty or
/// no live candidate matches (including partial/substring keys).
pub fn leontief_ucb1_live_ranked_bonus(
    live_ranked_candidates: &[LeontiefUcb1LiveRankedCandidate],
    mission_target_key: &str,
) -> f64 {
    let len = live_ranked_candidates.len();
    if len == 0 || mission_target_key.is_empty() {
        return 0.0;
    }
    // PKG-148 CR5: gapped writer ranks (e.g. bus ranks [0, 10, 20]) scale
    // the bonus by the candidate's SORTED POSITION among the live ranks,
    // not by the raw (min-normalized) rank value: the previous
    // `(rank - min_rank).min(len - 1)` clamped EVERY gapped rank onto the
    // last position, handing distinct ranks identical bonuses. Dense
    // 0-based and 1-based writer ranks keep their exact previous bonuses
    // (their sorted positions equal the min-normalized ranks).
    let mut sorted_ranks: Vec<usize> = live_ranked_candidates
        .iter()
        .map(|candidate| candidate.rank)
        .collect();
    sorted_ranks.sort_unstable();
    let mut best = 0.0f64;
    for candidate in live_ranked_candidates {
        if candidate.target_key.eq_ignore_ascii_case(mission_target_key) {
            let effective_rank = sorted_ranks
                .iter()
                .position(|&rank| rank == candidate.rank)
                .unwrap_or(len - 1);
            let bonus =
                LEONTIEF_UCB1_LIVE_RANK0_BONUS * (len - effective_rank) as f64 / len as f64;
            best = best.max(bonus);
        }
    }
    best
}

/// Fail-closed check for a distinct patched control package digest on `:9005` (`PKG-87`).
/// Never treats `:9005` running the identical unpatched checkpoint state as a valid patched control!
pub fn resolve_distinct_patched_control_digest(
    target_name: &str,
    unpatched_pkg_digest: &str,
    base_data_dir: &Path,
) -> Option<String> {
    let norm_unpatched = unpatched_pkg_digest.trim().to_ascii_lowercase();
    let mut candidates: Vec<std::path::PathBuf> = Vec::new();
    if let Ok(env_manifest) = std::env::var("SHADOW_PATCHED_CONTROL_MANIFEST") {
        let trimmed = env_manifest.trim();
        if !trimmed.is_empty() {
            candidates.push(std::path::PathBuf::from(trimmed));
        }
    }
    let safe_target = target_name.trim().replace('/', "_");
    if !safe_target.is_empty() {
        candidates.push(
            base_data_dir
                .join("patched_controls")
                .join(&safe_target)
                .join("manifest.json"),
        );
        candidates.push(
            std::path::PathBuf::from("data")
                .join("patched_controls")
                .join(&safe_target)
                .join("manifest.json"),
        );
    }

    for manifest_path in candidates {
        let Ok(raw) = std::fs::read_to_string(&manifest_path) else {
            continue;
        };
        let Ok(doc) = serde_json::from_str::<serde_json::Value>(&raw) else {
            continue;
        };
        if let Some(m_target) = doc.get("target").and_then(|v| v.as_str()) {
            if !safe_target.is_empty() && !m_target.trim().eq_ignore_ascii_case(&safe_target) {
                continue;
            }
        }
        let Some(patched_digest) = doc
            .get("patched_package_digest")
            .and_then(|v| v.as_str())
            .map(|s| s.trim().to_ascii_lowercase())
        else {
            continue;
        };
        if patched_digest.starts_with("0x")
            && patched_digest.len() >= 6
            && patched_digest != norm_unpatched
        {
            return Some(patched_digest);
        }
    }
    None
}

#[cfg(test)]
mod mission_filter_reachability_tests {
    use super::*;

    #[test]
    fn test_verify_mission_entrypoint_reachability_resolves_helpers_and_private_dead_code() {
        let mut cetus_shlw = ConcreteExecutionSeed4D::new_canonical(
            "cetus_clmm",
            "math_u256",
            "checked_shlw",
            "0x1eabed72",
            341_905_794,
            0,
            0,
        );
        cetus_shlw.ptb_commands.clear();
        let r_shlw = verify_mission_entrypoint_reachability(&cetus_shlw);
        assert!(r_shlw.is_externally_callable);
        assert_eq!(
            r_shlw.target_visibility,
            shadow_search_planner::MoveFunctionVisibility::PublicPackage
        );
        assert_eq!(r_shlw.outer_entrypoint, "cetus_clmm::pool::swap");
        assert!(r_shlw.hop_distance >= 1);

        let mut priv_dead = ConcreteExecutionSeed4D::new_canonical(
            "unknown_proto",
            "internal_util",
            "private_unreachable_fn",
            "0x9999",
            341_905_794,
            1,
            1,
        );
        priv_dead.ptb_commands.clear();
        let r_dead = verify_mission_entrypoint_reachability(&priv_dead);
        assert!(!r_dead.is_externally_callable);
        assert_eq!(
            r_dead.target_visibility,
            shadow_search_planner::MoveFunctionVisibility::Private
        );
    }

    #[test]
    fn test_to_leontief_prior_snapshot_fail_closed_zero_on_invalid_or_non_finite() {
        let bad_cases = [
            (f64::NAN, 0.5, 10.0),
            (f64::INFINITY, 0.5, 10.0),
            (-0.15, 0.5, 10.0),
            (0.95, 1.0, 10.0),
            (0.18, 0.5, f64::NAN),
        ];
        for (raw_e1, rho, kappa) in bad_cases {
            let prior = LeontiefAtlasPrior {
                doc_package_key: "cetus_clmm".to_string(),
                move_package_digest: "0x1eabed72".to_string(),
                module_fn: "pool::swap".to_string(),
                stage_effort_x: 0.4,
                adjoint_y: 0.3,
                bounded_e1_prior: raw_e1,
                spectral_radius_hat: rho,
                kappa_cond: kappa,
                truncated: false,
                ..Default::default()
            };
            let snap = to_leontief_prior_snapshot(&prior);
            assert_eq!(
                snap.bounded_e1_prior, 0.0,
                "invalid prior must fail-closed to 0.0 instead of raw {raw_e1}"
            );
        }

        let valid = LeontiefAtlasPrior {
            doc_package_key: "cetus_clmm".to_string(),
            move_package_digest: "0x1eabed72".to_string(),
            module_fn: "pool::swap".to_string(),
            stage_effort_x: 0.4,
            adjoint_y: 0.3,
            bounded_e1_prior: 0.17,
            spectral_radius_hat: 0.5,
            kappa_cond: 12.0,
            truncated: false,
            ..Default::default()
        };
        let snap_ok = to_leontief_prior_snapshot(&valid);
        assert!(snap_ok.passes_five_guards());
        assert!((snap_ok.bounded_e1_prior - 0.17).abs() < 1e-12);
    }

    #[test]
    fn test_normalize_leontief_doc_key_variants() {
        assert_eq!(normalize_leontief_doc_key("DeepBook_v3"), "deepbook-v3");
        assert_eq!(normalize_leontief_doc_key("deepbook-v3"), "deepbook-v3");
        assert_eq!(normalize_leontief_doc_key("  DEEPBOOK V3  "), "deepbook-v3");
        assert_eq!(normalize_leontief_doc_key("cetus_clmm"), "cetus-clmm");
        assert_eq!(normalize_leontief_doc_key(""), "");
    }

    #[test]
    fn test_match_leontief_prior_for_seed_digest_and_normalized_fallback() {
        let priors = vec![
            LeontiefAtlasPrior {
                doc_package_key: "deepbook-v3".to_string(),
                move_package_digest: "0xdeadbeef01".to_string(),
                module_fn: "pool::place_limit_order".to_string(),
                stage_effort_x: 0.5,
                adjoint_y: 0.4,
                bounded_e1_prior: 0.18,
                spectral_radius_hat: 0.45,
                kappa_cond: 8.0,
                truncated: false,
                ..Default::default()
            },
            LeontiefAtlasPrior {
                doc_package_key: "cetus_clmm".to_string(),
                move_package_digest: "0xcafe1234".to_string(),
                module_fn: "pool::swap".to_string(),
                stage_effort_x: 0.4,
                adjoint_y: 0.3,
                bounded_e1_prior: 0.15,
                spectral_radius_hat: 0.5,
                kappa_cond: 10.0,
                truncated: false,
                ..Default::default()
            },
        ];

        // 1. Exact digest match (case-insensitive, optional 0x prefix)
        let by_dig = match_leontief_prior_for_seed(&priors, "CAFE1234", "unrelated_name")
            .expect("digest match must succeed");
        assert_eq!(by_dig.doc_package_key, "cetus_clmm");

        // 2. Fallback to normalized doc_package_key when digest differs
        let by_norm_key = match_leontief_prior_for_seed(&priors, "0x9999", "DeepBook_v3")
            .expect("normalized doc_package_key fallback must match DeepBook_v3 -> deepbook-v3");
        assert_eq!(by_norm_key.doc_package_key, "deepbook-v3");

        // 3. Fallback to canonical_protocol_token when doc_key differs in version suffix
        let by_token = match_leontief_prior_for_seed(&priors, "", "deepbook")
            .expect("canonical_protocol_token fallback must match deepbook -> deepbook-v3");
        assert_eq!(by_token.doc_package_key, "deepbook-v3");

        // 4. Unmatched target returns None
        assert!(match_leontief_prior_for_seed(&priors, "0x0000", "unknown_proto").is_none());
    }

    #[test]
    fn test_load_leontief_atlas_priors_shadow_data_root_fallback_and_no_recursion() {
        let unique = format!(
            "shadow_test_leontief_fallback_{}_{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap_or_default()
                .as_nanos()
        );
        let base_dir = std::env::temp_dir().join(unique);
        let shm_dir = base_dir.join("shm_empty");
        let data_root = base_dir.join("data_root");
        let fallback_mem = data_root.join("memory");
        std::fs::create_dir_all(&shm_dir).unwrap();
        std::fs::create_dir_all(&fallback_mem).unwrap();

        let prior = LeontiefAtlasPrior {
            doc_package_key: "deepbook-v3".to_string(),
            move_package_digest: "0xabc123".to_string(),
            module_fn: "pool::swap".to_string(),
            stage_effort_x: 0.4,
            adjoint_y: 0.3,
            bounded_e1_prior: 0.16,
            spectral_radius_hat: 0.4,
            kappa_cond: 5.0,
            truncated: false,
            ..Default::default()
        };
        let sha = [0x22u8; 32];
        let sbf_bytes = encode_leontief_atlas_priors_sbf(&[prior], &sha, 341_905_794, 1);
        let sbf_path = fallback_mem.join("leontief_atlas_priors.sbf");
        std::fs::write(&sbf_path, sbf_bytes).unwrap();

        let prev_env = std::env::var_os("SHADOW_DATA_ROOT");
        std::env::set_var("SHADOW_DATA_ROOT", &data_root);

        // Missing in shm_dir -> read-only fallback loads from SHADOW_DATA_ROOT/memory
        let loaded = load_leontief_atlas_priors_with_generation(&shm_dir, Some(341_905_794), None);
        assert_eq!(loaded.len(), 1);
        assert_eq!(loaded[0].doc_package_key, "deepbook-v3");

        // Removing fallback file and calling with fallback_mem directly must return empty without recursion
        std::fs::remove_file(&sbf_path).unwrap();
        let empty_loaded = load_leontief_atlas_priors_with_generation(&fallback_mem, Some(341_905_794), None);
        assert!(empty_loaded.is_empty());

        match prev_env {
            Some(v) => std::env::set_var("SHADOW_DATA_ROOT", v),
            None => std::env::remove_var("SHADOW_DATA_ROOT"),
        }
        let _ = std::fs::remove_dir_all(&base_dir);
    }

    #[test]
    fn test_grounded_mission_selection_filters_admin_setup_even_without_grounding_set() {
        let admin_seed = ConcreteExecutionSeed4D::new_canonical(
            "switchboard",
            "admin",
            "create_aggregator",
            "0xswb",
            341_905_794,
            1,
            1,
        );
        let oracle_seed = ConcreteExecutionSeed4D::new_canonical(
            "x_oracle",
            "x_oracle",
            "get_price",
            "0xxo",
            341_905_794,
            2,
            2,
        );
        let missions = vec![admin_seed, oracle_seed];
        let pool = [0usize, 1usize];
        let sel = select_next_adaptive_mission_idx_with_grounding(
            &missions,
            &[("Tier1", pool.as_slice())],
            90,
            None,
            false,
            &PersistedFeedbackState::default(),
            &HashMap::new(),
            &["switchboard".to_string()],
            "FOCUSED_EXP_WEIGHTED",
            None,
            &[],
            None,
            None,
        );
        assert_eq!(sel.mission_idx, 1);
        assert!(!sel.admin_setup_filtered);
    }

    #[test]
    fn test_pyth_migrate_event_and_supra_stubs_lose_to_defi_value_flow_hotspots() {
        assert!(is_zero_value_migration_or_event_stub("Pyth", "migrate", "migrate"));
        assert!(is_zero_value_migration_or_event_stub(
            "Pyth",
            "event",
            "emit_price_feed_update"
        ));
        assert!(is_zero_value_migration_or_event_stub("Supra", "rule", "set_price"));
        assert!(!is_zero_value_migration_or_event_stub("kriya", "spot_dex", "swap"));

        let pyth_migrate = ConcreteExecutionSeed4D::new_canonical(
            "Pyth",
            "migrate",
            "migrate",
            "0xpyth",
            341_905_794,
            1,
            1,
        );
        let pyth_event = ConcreteExecutionSeed4D::new_canonical(
            "Pyth",
            "event",
            "emit_price_feed_update",
            "0xpyth",
            341_905_794,
            2,
            2,
        );
        let supra_stub = ConcreteExecutionSeed4D::new_canonical(
            "Supra",
            "rule",
            "set_price",
            "0xsupra",
            341_905_794,
            3,
            3,
        );
        let cetus_flash = ConcreteExecutionSeed4D::new_canonical(
            "cetus_clmm",
            "pool",
            "flash_swap",
            "0xcetus",
            341_905_794,
            4,
            4,
        );
        let kriya_swap = ConcreteExecutionSeed4D::new_canonical(
            "kriya",
            "spot_dex",
            "swap",
            "0xkriya",
            341_905_794,
            5,
            5,
        );
        let navi_withdraw = ConcreteExecutionSeed4D::new_canonical(
            "navi_prime",
            "lending",
            "withdraw",
            "0xnavi",
            341_905_794,
            6,
            6,
        );
        let missions = vec![
            pyth_migrate,
            pyth_event,
            supra_stub,
            cetus_flash,
            kriya_swap,
            navi_withdraw,
        ];
        let pool = [0usize, 1, 2, 3, 4, 5];
        let priors = vec![LeontiefAtlasPrior {
            doc_package_key: "kriya".to_string(),
            move_package_digest: "0xkriya".to_string(),
            module_fn: "spot_dex::swap".to_string(),
            stage_effort_x: 0.35,
            adjoint_y: 0.48,
            bounded_e1_prior: 0.19,
            spectral_radius_hat: 0.61,
            kappa_cond: 2.5,
            truncated: false,
            ..Default::default()
        }];
        let sel = select_next_adaptive_mission_idx_with_grounding(
            &missions,
            &[("Tier1", pool.as_slice())],
            1,
            None,
            false,
            &PersistedFeedbackState::default(),
            &HashMap::new(),
            &["pyth".to_string(), "supra".to_string()],
            "FOCUSED_EXP_WEIGHTED",
            None,
            &priors,
            None,
            None,
        );
        assert_eq!(sel.mission_idx, 4);
        assert!(!sel.admin_setup_filtered);
    }

    #[test]
    fn test_move_vector_and_util_helpers_excluded_from_core_defi_targets() {
        assert!(!is_high_value_defi_or_oracle_target(
            "Switchboard",
            "switchboard::utils",
            "swap_remove"
        ));
        assert!(!is_high_value_defi_or_oracle_target(
            "Pyth",
            "pyth::hot_potato_vector",
            "borrow"
        ));
        assert!(!is_high_value_defi_or_oracle_target(
            "Pyth",
            "pyth::parser",
            "take_u8"
        ));
        assert!(!is_high_value_defi_or_oracle_target(
            "Pyth",
            "pyth::channel",
            "new_real_time"
        ));
        assert!(is_zero_value_migration_or_event_stub(
            "Switchboard",
            "utils",
            "swap_remove"
        ));
        assert!(is_zero_value_migration_or_event_stub(
            "Pyth",
            "hot_potato_vector",
            "borrow"
        ));
        assert!(is_high_value_defi_or_oracle_target(
            "Cetus_CLMM",
            "pool",
            "flash_swap"
        ));
        assert!(is_high_value_defi_or_oracle_target(
            "NAVI_Prime",
            "lending",
            "borrow"
        ));

        let util_swap_remove = ConcreteExecutionSeed4D::new_canonical(
            "Switchboard",
            "utils",
            "swap_remove",
            "0xswitch",
            341_905_794,
            1,
            1,
        );
        let hpv_borrow = ConcreteExecutionSeed4D::new_canonical(
            "Pyth",
            "hot_potato_vector",
            "borrow",
            "0xpyth",
            341_905_794,
            2,
            2,
        );
        let real_cetus = ConcreteExecutionSeed4D::new_canonical(
            "Cetus_CLMM",
            "pool",
            "flash_swap",
            "0xcetus",
            341_905_794,
            3,
            3,
        );
        let missions = vec![util_swap_remove, hpv_borrow, real_cetus];
        let pool = [0usize, 1, 2];
        let sel = select_next_adaptive_mission_idx_with_grounding(
            &missions,
            &[("Tier1", pool.as_slice())],
            1,
            None,
            false,
            &PersistedFeedbackState::default(),
            &HashMap::new(),
            &["switchboard".to_string(), "pyth".to_string()],
            "FOCUSED_EXP_WEIGHTED",
            None,
            &[],
            None,
            None,
        );
        assert_eq!(sel.mission_idx, 2);
        assert!(!sel.admin_setup_filtered);
    }

    #[test]
    fn test_pkg70_differentiated_sbf_priors_qualified_module_matching_and_oracle_cluster() {
        let priors = vec![
            // Protocol baseline rows emitted FIRST (matching Python recompute_leontief_priors_from_graph)
            LeontiefAtlasPrior {
                doc_package_key: "cetus-clmm".to_string(),
                move_package_digest:
                    "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb".to_string(),
                module_fn: "pool::swap".to_string(),
                stage_effort_x: 0.72,
                adjoint_y: 1.44,
                bounded_e1_prior: 0.1412,
                spectral_radius_hat: 0.42,
                kappa_cond: 3.1,
                truncated: false,
                ..Default::default()
            },
            LeontiefAtlasPrior {
                doc_package_key: "deepbook-v3".to_string(),
                move_package_digest:
                    "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809".to_string(),
                module_fn: "pool::place_limit_order".to_string(),
                stage_effort_x: 0.65,
                adjoint_y: 1.31,
                bounded_e1_prior: 0.1285,
                spectral_radius_hat: 0.42,
                kappa_cond: 3.1,
                truncated: false,
                ..Default::default()
            },
            LeontiefAtlasPrior {
                doc_package_key: "pyth-network".to_string(),
                move_package_digest:
                    "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e".to_string(),
                module_fn: "price_info::update_price_feeds".to_string(),
                stage_effort_x: 0.58,
                adjoint_y: 1.18,
                bounded_e1_prior: 0.1140,
                spectral_radius_hat: 0.42,
                kappa_cond: 3.1,
                truncated: false,
                ..Default::default()
            },
            // Function-granular rows emitted AFTER protocol baselines
            LeontiefAtlasPrior {
                doc_package_key: "cetus-clmm".to_string(),
                move_package_digest:
                    "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb".to_string(),
                module_fn: "pool::flash_swap".to_string(),
                stage_effort_x: 0.94,
                adjoint_y: 1.82,
                bounded_e1_prior: 0.1910,
                spectral_radius_hat: 0.48,
                kappa_cond: 4.2,
                truncated: false,
                ..Default::default()
            },
            LeontiefAtlasPrior {
                doc_package_key: "deepbook-v3".to_string(),
                move_package_digest:
                    "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809".to_string(),
                module_fn: "pool::borrow_flashloan_base".to_string(),
                stage_effort_x: 0.96,
                adjoint_y: 1.88,
                bounded_e1_prior: 0.1940,
                spectral_radius_hat: 0.48,
                kappa_cond: 4.2,
                truncated: false,
                ..Default::default()
            },
            LeontiefAtlasPrior {
                doc_package_key: "deepbook-v3".to_string(),
                move_package_digest:
                    "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809".to_string(),
                module_fn: "tick_pricing_reference_data::priced_at_ms".to_string(),
                stage_effort_x: 0.12,
                adjoint_y: 0.40,
                bounded_e1_prior: 0.0185,
                spectral_radius_hat: 0.48,
                kappa_cond: 4.2,
                truncated: false,
                ..Default::default()
            },
        ];

        // 1. SBF v1 encode + parse round-trip verifies canonical SBF_END1 + SHA-256 trailer
        let sbf_bytes = encode_leontief_atlas_priors_sbf(&priors, &[0x77u8; 32], 341_905_794, 42);
        let (_, decoded) = parse_leontief_atlas_priors_sbf(&sbf_bytes).expect("valid SBF trailer must parse");
        assert_eq!(decoded.len(), priors.len());

        let mut corrupted = sbf_bytes.clone();
        let last_idx = corrupted.len() - 1;
        corrupted[last_idx] ^= 0xFF;
        assert!(
            parse_leontief_atlas_priors_sbf(&corrupted).is_err(),
            "corrupted SBF trailer SHA-256 must fail closed"
        );
        let stripped_trailer = &sbf_bytes[..sbf_bytes.len() - 40];
        assert!(
            parse_leontief_atlas_priors_sbf(stripped_trailer).is_err(),
            "missing 40-byte SBF_END1+SHA256 trailer at exact record boundary must fail closed"
        );

        // 2. Qualified module name ("cetus_clmm::pool") matches leaf SBF row ("pool::flash_swap")
        let cetus_qualified = ConcreteExecutionSeed4D::new_canonical(
            "Cetus",
            "cetus_clmm::pool",
            "flash_swap",
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            341_905_794,
            1,
            0,
        );
        let p_cetus = lookup_bounded_leontief_e1_prior(&decoded, &cetus_qualified, 0);
        assert!((p_cetus - 0.1910).abs() < 1e-6, "got {p_cetus}");

        // 3. Read-only view matches its own attenuated function prior (0.0185), not 0.1940/0.2000
        let deepbook_view = ConcreteExecutionSeed4D::new_canonical(
            "DeepBook_v3",
            "deepbook::tick_pricing_reference_data",
            "priced_at_ms",
            "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
            341_905_794,
            2,
            0,
        );
        let p_view = lookup_bounded_leontief_e1_prior(&decoded, &deepbook_view, 0);
        assert!((p_view - 0.0185).abs() < 1e-6, "got {p_view}");

        // 4. Unmatched DeepBook function falls back to protocol baseline (0.1285), NOT borrow_flashloan_base (0.1940)
        let deepbook_unmatched = ConcreteExecutionSeed4D::new_canonical(
            "DeepBook_v3",
            "critbit",
            "borrow_leaf_by_key",
            "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
            341_905_794,
            3,
            0,
        );
        let p_unmatched = lookup_bounded_leontief_e1_prior(&decoded, &deepbook_unmatched, 0);
        assert!((p_unmatched - 0.1285).abs() < 1e-6, "got {p_unmatched}");

        // 5. Sui oracle cluster peer (x_oracle / Switchboard) resolves to pyth-network baseline (0.1140), never None -> 0.2000
        let x_oracle_seed = ConcreteExecutionSeed4D::new_canonical(
            "x_oracle",
            "x_oracle",
            "get_price",
            "0x1478a432123e4b3d61878b629f2c692969fdb375644f1251cd278a4b1e7d7cd6",
            341_905_794,
            4,
            0,
        );
        let p_oracle = lookup_bounded_leontief_e1_prior(&decoded, &x_oracle_seed, 0);
        assert!((p_oracle - 0.1140).abs() < 1e-6, "got {p_oracle}");

        // 6. Unknown protocol still fails closed to 0.0
        let unknown = ConcreteExecutionSeed4D::new_canonical(
            "UnregisteredProto",
            "vault",
            "withdraw",
            "0x9999",
            341_905_794,
            5,
            0,
        );
        assert_eq!(lookup_bounded_leontief_e1_prior(&decoded, &unknown, 0), 0.0);
    }

    #[test]
    fn test_parse_leontief_atlas_priors_arrow_ipc_38_col_real_file() {
        let arrow_path = std::path::Path::new("../data/memory/leontief_atlas_priors.arrow");
        if !arrow_path.is_file() {
            return;
        }
        let bytes = std::fs::read(arrow_path).expect("read leontief_atlas_priors.arrow");
        let (sha_opt, cp_opt, records) =
            parse_leontief_atlas_priors_arrow_ipc(&bytes).expect("38-col Arrow IPC must parse cleanly");
        assert!(sha_opt.is_some(), "expected snapshot_sha256 metadata");
        assert_eq!(cp_opt, Some(341_905_794));
        assert_eq!(records.len(), 196, "expected 196 rows in leontief_atlas_priors.arrow");
        assert_eq!(records[0].doc_package_key, "NAVI_Prime");
        assert!(records[0].bounded_e1_prior > 0.0);
    }
}
