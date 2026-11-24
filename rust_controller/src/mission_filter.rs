//! Production DeFi Mission Filter & Adaptive 5-Memory-Ring Mission Selector.
//!
//! Eliminates Sui standard library (`0x1..0x8`), compiler test fixtures (`0x42`,
//! `0xdeadbeef`, `::specs`, `ReturnRefsIntoVec`), calibration/mock harnesses
//! (`*_defensive_audit`, `*_mock`, `*_for_testing`), and boilerplate modules
//! (`acl`, `constants`, `errors`, `version`, `events`, `display`, `bit_vector`)
//! from entering production verification missions.

use sha2::Digest;
use std::collections::HashMap;
use std::path::Path;

use crate::bandit_policy::{
    parse_movy_eval_metrics_file, validate_and_cap_leontief_e1_prior, LeontiefAtlasPrior,
};
use crate::invariant_synthesizer::DomainKnowledgeIndex;
use crate::search_space_4d::ConcreteExecutionSeed4D;
use crate::storage_router::{PersistedFeedbackState, SophiaMissionKey};
use crate::validation_gate::normalize_sui_address;

/// Known non-DeFi / stdlib / compiler-test / calibration package identifiers.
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
    "oracle_sets",
    "precision_loss",
    "overflow",
    "overflow_oracle",
    "transfer_vector",
    "variant",
    "vector_ref",
    "shadow_canary_pkg",
    "movy_isolated_markets",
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
const REJECTED_EXACT_MODULES: &[&str] = &[
    "acl",
    "constants",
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
    "precision_loss",
    "overflow",
    "overflow_oracle",
    "transfer_vector",
    "variant",
    "vector_ref",
    "test_coin",
];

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
    "typus",
    "volo",
    "haedal",
    "bluefin",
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
    if pkg_l.contains("defensive_audit")
        || pkg_l.contains("_mock")
        || pkg_l.contains("fixture")
        || pkg_l.contains("test_helper")
        || pkg_l.contains("test_util")
        || pkg_l.contains("for_testing")
        || pkg_l.contains("shadow_canary")
        || pkg_l.contains("isolated_markets")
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

/// Strict production DeFi target filter.
///
/// Rejects:
/// - All Sui stdlib/system/compiler-test packages (`0x1..0x8`, 64-hex padded forms,
///   `0x42`, `0xdeadbeef`, `::0x6`, `::0x7`, `::specs`).
/// - Module names containing `defensive_audit`, `mock`, `fixture`, `test_helper`,
///   `test_util`, `for_testing`, `returnrefs`, `bit_vector`, `display`,
///   `display_registry`, `sui_system`, or exact boilerplate modules (`acl`,
///   `constants`, `errors`, `version`, `events`).
/// - Function names starting with `test_` or ending with `_for_testing` / `_test`.
pub fn is_verified_production_defi_target(pkg_hint: &str, mod_name: &str, fn_name: &str) -> bool {
    let mod_trimmed = mod_name.trim();
    let fn_trimmed = fn_name.trim();
    if mod_trimmed.is_empty() || fn_trimmed.is_empty() {
        return false;
    }

    if is_sui_stdlib_or_compiler_test_package(pkg_hint) {
        return false;
    }
    if is_rejected_system_or_test_address(mod_trimmed) {
        return false;
    }

    let mod_l = mod_trimmed.to_ascii_lowercase();
    let fn_l = fn_trimmed.to_ascii_lowercase();

    // Check module name segments (handles qualified forms like `0x2::display` or `pkg::acl`).
    for seg in mod_l.split("::") {
        let s = seg.trim();
        if s.is_empty() {
            continue;
        }
        if is_rejected_system_or_test_address(s) || REJECTED_EXACT_MODULES.contains(&s) {
            return false;
        }
        if s.ends_with("_tests") || s.ends_with("_test") || s.starts_with("test_") {
            return false;
        }
    }

    if REJECTED_MODULE_SUBSTRINGS
        .iter()
        .any(|bad| mod_l.contains(bad))
    {
        return false;
    }

    if fn_l.starts_with("test_")
        || fn_l.ends_with("_for_testing")
        || fn_l.ends_with("_test")
        || fn_l.ends_with("_tests")
        || fn_l.contains("for_testing")
        || fn_l.contains("movy_post_")
    {
        return false;
    }

    true
}

/// Checks whether a raw `module_id` absent from `canonical_module_nodes_bulk.jsonl`
/// explicitly names a verified production DeFi protocol rather than an internal/audit harness.
pub fn is_verified_defi_module_id_hint(mod_id: &str) -> bool {
    let trimmed = mod_id.trim();
    if trimmed.is_empty() {
        return false;
    }
    if is_sui_stdlib_or_compiler_test_package(trimmed) {
        return false;
    }
    let lower = trimmed.to_ascii_lowercase();
    if REJECTED_MODULE_SUBSTRINGS
        .iter()
        .any(|bad| lower.contains(bad))
    {
        return false;
    }
    if lower.starts_with("mod_") && !VERIFIED_DEFI_PROTOCOL_TOKENS.iter().any(|tok| lower.contains(tok)) {
        return false;
    }
    VERIFIED_DEFI_PROTOCOL_TOKENS
        .iter()
        .any(|tok| lower.contains(tok))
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

fn canonical_protocol_token(raw: &str) -> String {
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
    } else if alnum.contains("kriya") {
        "kriya".to_string()
    } else if alnum.contains("volo") {
        "volo".to_string()
    } else if alnum.contains("haedal") {
        "haedal".to_string()
    } else if alnum.contains("bluefin") {
        "bluefin".to_string()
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

/// Loads validated, bounded Leontief + Quality Atlas E1 priors from `ipc_dir`
/// (`leontief_atlas_priors.json`, or `leontief_atlas_priors.arrow` if present).
/// Enforces `!move_package_digest.is_empty()`, `doc_package_key != move_package_digest`,
/// and the numerical Leontief spectral/conditioning guards (`0` UCB pulls).
pub fn load_leontief_atlas_priors(ipc_dir: &Path) -> Vec<LeontiefAtlasPrior> {
    let json_path = ipc_dir.join("leontief_atlas_priors.json");
    let raw_items: Vec<LeontiefAtlasPrior> = if json_path.is_file() {
        std::fs::read_to_string(&json_path)
            .ok()
            .and_then(|s| serde_json::from_str::<serde_json::Value>(&s).ok())
            .map(|val| {
                if let Some(arr) = val.as_array() {
                    arr.iter()
                        .filter_map(|item| serde_json::from_value::<LeontiefAtlasPrior>(item.clone()).ok())
                        .collect()
                } else if let Some(arr) = val.get("priors").and_then(|v| v.as_array()) {
                    arr.iter()
                        .filter_map(|item| serde_json::from_value::<LeontiefAtlasPrior>(item.clone()).ok())
                        .collect()
                } else {
                    Vec::new()
                }
            })
            .unwrap_or_default()
    } else {
        let arrow_path = ipc_dir.join("leontief_atlas_priors.arrow");
        if arrow_path.is_file() {
            let py_bin = [".venv/Scripts/python.exe", ".venv/bin/python3", "python3"]
                .into_iter()
                .find(|p| Path::new(p).exists())
                .unwrap_or("python3");
            let py_script = "import json, sys, pyarrow.ipc as ipc; r=ipc.open_file(sys.argv[1]).read_all(); print(json.dumps(r.to_pylist()))";
            std::process::Command::new(py_bin)
                .args(["-c", py_script, &arrow_path.to_string_lossy()])
                .output()
                .ok()
                .filter(|out| out.status.success())
                .and_then(|out| serde_json::from_slice::<Vec<LeontiefAtlasPrior>>(&out.stdout).ok())
                .unwrap_or_default()
        } else {
            Vec::new()
        }
    };

    raw_items
        .into_iter()
        .filter(|p| validate_and_cap_leontief_e1_prior(p, 0).is_some())
        .collect()
}

/// Computes the bounded E1 Leontief/Atlas prior for `seed` (`<= 0.20 / (1 + visits)`, `0` UCB pulls).
pub fn lookup_bounded_leontief_e1_prior(
    priors: &[LeontiefAtlasPrior],
    seed: &ConcreteExecutionSeed4D,
    visits: u64,
) -> f64 {
    let seed_dig = seed.package_digest.trim();
    if seed_dig.is_empty() {
        return 0.0;
    }
    let mod_fn = format!("{}::{}", seed.target_module.trim(), seed.target_function.trim());
    let mut best = 0.0f64;
    for p in priors {
        if !p.move_package_digest.trim().eq_ignore_ascii_case(seed_dig) {
            continue;
        }
        let p_mf = p.module_fn.trim();
        let matched = p_mf.is_empty()
            || p_mf.eq_ignore_ascii_case(&mod_fn)
            || p_mf.eq_ignore_ascii_case(seed.target_function.trim())
            || p_mf.ends_with(&format!("::{}", mod_fn));
        if matched {
            if let Some(val) = validate_and_cap_leontief_e1_prior(p, visits) {
                best = best.max(val);
            }
        }
    }
    best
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
    const MAX_VISITS_SOFT_CAP: u64 = 3;
    let total_len = dynamic_missions.len().max(1);
    let fallback_rot_idx = ((iter_count.saturating_sub(1)) as usize) % total_len;
    let mut sophia_skipped = 0usize;

    let mut best_under_cap: Option<AdaptiveMissionSelection> = None;
    let mut best_over_cap: Option<AdaptiveMissionSelection> = None;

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
            let focused_norm = (shadow_search_planner::FOCUSED_MISSION_SPACE as usize).max(pool_len);
            let base_prior = 1.00 - (step as f64 / (focused_norm as f64 * 4.0));
            let visit_decay = (total_visits as f64 * 0.22).min(0.88);
            let cand_score = (base_prior + cypher_boost + neo4j_ucb1_bonus + leontief_e1_prior + fb_offset
                - visit_decay
                - repeat_penalty
                - helper_penalty
                - reachability_penalty)
                .clamp(0.02, 2.0);
            let cand = AdaptiveMissionSelection {
                mission_idx: cand_idx,
                mission_score: cand_score,
                total_visits,
                fb_offset,
                sophia_skipped,
            };

            if total_visits < MAX_VISITS_SOFT_CAP {
                if best_under_cap
                    .as_ref()
                    .is_none_or(|b| cand.mission_score > b.mission_score)
                {
                    best_under_cap = Some(cand);
                }
            } else if best_over_cap
                .as_ref()
                .is_none_or(|b| cand.mission_score > b.mission_score)
            {
                best_over_cap = Some(cand);
            }
        }
        // Found a non-refuted candidate under soft visit cap in this tier -> use it immediately.
        if let Some(mut best) = best_under_cap.take() {
            best.sophia_skipped = sophia_skipped;
            return best;
        }
    }

    if let Some(mut best) = best_over_cap {
        best.sophia_skipped = sophia_skipped;
        return best;
    }

    AdaptiveMissionSelection {
        mission_idx: fallback_rot_idx,
        mission_score: 0.50,
        total_visits: *node_visit_counts.get(&fallback_rot_idx).unwrap_or(&0),
        fb_offset: 0.0,
        sophia_skipped,
    }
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
}
