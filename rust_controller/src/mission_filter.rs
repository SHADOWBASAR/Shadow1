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
        });
    }

    Ok((header, records))
}

/// Extracts `snapshot_sha256` and `checkpoint_seq` metadata from raw Arrow IPC file bytes.
pub fn extract_arrow_ipc_generation_metadata(bytes: &[u8]) -> Option<(String, u64)> {
    if bytes.len() < 8 || &bytes[0..6] != b"ARROW1" {
        return None;
    }
    let key_sha = b"snapshot_sha256";
    let key_cp = b"checkpoint_seq";
    let pos_sha = bytes.windows(key_sha.len()).position(|w| w == key_sha)?;
    let pos_cp = bytes.windows(key_cp.len()).position(|w| w == key_cp)?;

    let extract_val = |pos: usize, max_len: usize| -> Option<String> {
        let after = &bytes[pos..bytes.len().min(pos + max_len)];
        let mut start = None;
        let mut end = None;
        for (i, &b) in after.iter().enumerate() {
            if b.is_ascii_alphanumeric() || b == b'_' || b == b'-' {
                if start.is_none() {
                    start = Some(i);
                }
                end = Some(i + 1);
            } else if start.is_some() {
                break;
            }
        }
        if let (Some(s), Some(e)) = (start, end) {
            String::from_utf8(after[s..e].to_vec()).ok()
        } else {
            None
        }
    };

    let sha_str = extract_val(pos_sha + key_sha.len(), 128)?;
    let cp_str = extract_val(pos_cp + key_cp.len(), 32)?;
    let cp_seq = cp_str.parse::<u64>().ok().unwrap_or(0);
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
pub fn load_leontief_atlas_priors(ipc_dir: &Path) -> Vec<LeontiefAtlasPrior> {
    load_leontief_atlas_priors_with_generation(ipc_dir, None, None)
}

/// Loads validated Leontief/Atlas priors with explicit generation verification (`snapshot_sha256` / `checkpoint_seq`).
pub fn load_leontief_atlas_priors_with_generation(
    ipc_dir: &Path,
    expected_checkpoint_seq: Option<u64>,
    expected_snapshot_sha: Option<&str>,
) -> Vec<LeontiefAtlasPrior> {
    // 1. Native Binary Format First: .sbf (Shadow Binary Format)
    let sbf_path = ipc_dir.join("leontief_atlas_priors.sbf");
    if sbf_path.is_file() {
        if let Ok(bytes) = std::fs::read(&sbf_path) {
            if let Ok((header, records)) = parse_leontief_atlas_priors_sbf(&bytes) {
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
                    return records
                        .into_iter()
                        .filter(|p| validate_and_cap_leontief_e1_prior(p, 0).is_some())
                        .collect();
                } else {
                    eprintln!(
                        "[Atlas Prior SBF] Generation check failed (cp={}, expected={:?}, sha={}, expected_sha={:?}) - rejecting stale/corrupt generation",
                        header.checkpoint_seq, expected_checkpoint_seq, hex_sha, expected_snapshot_sha
                    );
                    return Vec::new();
                }
            }
        }
    }

    // 2. Arrow Binary Frame Second (.arrow)
    let arrow_path = ipc_dir.join("leontief_atlas_priors.arrow");
    if arrow_path.is_file() {
        if let Ok(bytes) = std::fs::read(&arrow_path) {
            if let Some((sha_str, cp_seq)) = extract_arrow_ipc_generation_metadata(&bytes) {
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
                    return Vec::new();
                }
            }
            let py_bin = [".venv/Scripts/python.exe", ".venv/bin/python3", "python3"]
                .into_iter()
                .find(|p| Path::new(p).exists())
                .unwrap_or("python3");
            let py_script = "import json, sys, pyarrow.ipc as ipc; r=ipc.open_file(sys.argv[1]).read_all(); print(json.dumps(r.to_pylist()))";
            if let Ok(out) = std::process::Command::new(py_bin)
                .args(["-c", py_script, &arrow_path.to_string_lossy()])
                .output()
            {
                if out.status.success() {
                    if let Ok(records) = serde_json::from_slice::<Vec<LeontiefAtlasPrior>>(&out.stdout) {
                        return records
                            .into_iter()
                            .filter(|p| validate_and_cap_leontief_e1_prior(p, 0).is_some())
                            .collect();
                    }
                }
            }
        }
    }

    // 3. Explicit Legacy Fallback ONLY: leontief_atlas_priors.json
    let json_path = ipc_dir.join("leontief_atlas_priors.json");
    if json_path.is_file() {
        eprintln!("[Atlas Prior] Notice: Falling back to explicit legacy JSON: {}", json_path.display());
        let raw_items: Vec<LeontiefAtlasPrior> = std::fs::read_to_string(&json_path)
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
            .unwrap_or_default();

        return raw_items
            .into_iter()
            .filter(|p| validate_and_cap_leontief_e1_prior(p, 0).is_some())
            .collect();
    }

    Vec::new()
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
    let norm_seed = seed_dig.strip_prefix("0x").unwrap_or(seed_dig);
    let mod_fn = format!("{}::{}", seed.target_module.trim(), seed.target_function.trim());
    let mut best = 0.0f64;
    for p in priors {
        let p_dig = p.move_package_digest.trim();
        let norm_p = p_dig.strip_prefix("0x").unwrap_or(p_dig);
        if !norm_p.eq_ignore_ascii_case(norm_seed) {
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
