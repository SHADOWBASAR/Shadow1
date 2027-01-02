//! Bytecode-/Source-Grounded SMT-LIB2 Invariant Synthesizer & `MarkovInvariantSynthesizer`.
//!
//! Eliminates ungrounded free-variable `post_val >= pre_val` templates by parsing actual
//! target `.move` (or Revela-decompiled `.move`) function bodies, extracting concrete shift
//! widths, bitmasks, fee bps denominators, staleness bounds, and share/reserve arithmetic,
//! and emitting `;; [BYTECODE_GROUNDED_SMT2]` theorems with concrete transition equations
//! `(= post_val (...))` and `source_sha256` provenance.
//!
//! When a target function has no extractable arithmetic/invariant transition in source,
//! returns `GroundedSmtPlan::NotApplicable` so `bandit_policy::build_arm_eligibility_mask`
//! adaptively excludes `Z3Cvc5Smt` for that iteration instead of producing trivial SAT!

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use shadow_domain::{
    canonical_14_protocols, canonical_30_defect_classes, load_domain_catalog_from_path,
    DefectClassDescriptor, DomainPatternEntry, ProtocolDescriptor,
};
use std::collections::{HashMap, HashSet};
use std::path::{Path, PathBuf};

use crate::dual_graph::AutoComboCandidate;
use crate::scheduler_mmode::{DirichletMarkovPolicy, MapElitesArchive, MissionDimensions};
use crate::search_space_4d::ConcreteExecutionSeed4D;

/// Resolves the maximum number of hints/constants/patterns included in SMT2 synthesis
/// (`SHADOW_SYNTH_MAX_TARGETS`, default `64`, minimum `1`).
pub fn resolve_synth_max_items() -> usize {
    std::env::var("SHADOW_SYNTH_MAX_TARGETS")
        .ok()
        .and_then(|v| v.trim().parse::<usize>().ok())
        .filter(|&n| n >= 1)
        .unwrap_or(64)
}

/// Canonical Sui Move DeFi invariant archetype definition.
#[derive(Debug, Clone, Copy)]
pub struct InvariantArchetype {
    pub id: &'static str,
    pub defect_family: &'static str,
    pub channel: &'static str,
    pub pattern_keywords: &'static [&'static str],
    pub observation_template: &'static str,
}

/// Restored canonical archetype catalog (`DOM038`, `DOM053`, `DOM014`, `DOM051`, `DOM077`,
/// Q64.64 shift, flash-loan receipt, oracle decimal/staleness, share inflation, rounding drain).
pub const INVARIANT_ARCHETYPES: &[InvariantArchetype] = &[
    InvariantArchetype {
        id: "A1_Q64_64_SHLW_OVERFLOW",
        defect_family: "MATH_01_OVERFLOW_SHLW",
        channel: "Amount",
        pattern_keywords: &["shlw", "checked_shlw", "<<", "sqrt_price", "tick_math", "full_math_u256"],
        observation_template: "upper_64_bits_zero_iff_shlw_no_overflow",
    },
    InvariantArchetype {
        id: "DOM077_FLASH_LOAN_RECEIPT_BIJECTION",
        defect_family: "FLASH_01_HOT_POTATO_EVASION",
        channel: "Object",
        pattern_keywords: &["flash", "receipt", "repay_flash", "borrow_flash", "hot_potato"],
        observation_template: "receipt.pool_id == object::id(pool) && repaid >= borrowed + fee",
    },
    InvariantArchetype {
        id: "DOM014_PYTH_ORACLE_STALENESS_CONFIDENCE",
        defect_family: "ORACLE_01_CONFIDENCE_LAG",
        channel: "Time",
        pattern_keywords: &["pyth", "oracle", "staleness", "publish_time", "clock", "timestamp_ms", "price_info"],
        observation_template: "clock_ms >= publish_ms && (clock_ms - publish_ms) <= max_staleness_ms && conf_bps <= max_conf_bps",
    },
    InvariantArchetype {
        id: "DOM053_ORACLE_DECIMAL_NORMALIZATION",
        defect_family: "ORACLE_02_EXPONENT_DESYNC",
        channel: "Amount",
        pattern_keywords: &["supra", "x_oracle", "xoracle", "decimal", "expo", "exponent", "scale", "price_feed"],
        observation_template: "normalized_price_drift_bps <= max_allowed_drift_bps",
    },
    InvariantArchetype {
        id: "DOM051_LST_EPOCH_UNSTAKE_RATE",
        defect_family: "TIME_12_CLOCK_DRIFT",
        channel: "Time",
        pattern_keywords: &["unstake", "epoch", "volo", "haedal", "afsui", "vsui", "exchange_rate", "slashing"],
        observation_template: "claimed_sui <= ticket_shares * post_slashed_epoch_rate",
    },
    InvariantArchetype {
        id: "M3_SHARE_INFLATION_FIRST_DEPOSITOR",
        defect_family: "MATH_03_ROUNDING_DIRECTION",
        channel: "Position",
        pattern_keywords: &["mint_shares", "deposit", "total_shares", "total_supply", "lp_supply", "vault", "redeem"],
        observation_template: "minted_shares == (deposit * total_shares) / total_assets && (deposit > 0 ==> minted_shares > 0)",
    },
    InvariantArchetype {
        id: "M2_MUL_DIV_ROUNDING_FEE_ASYMMETRY",
        defect_family: "MATH_02_PRECISION_LOSS_DIV",
        channel: "Amount",
        pattern_keywords: &["fee", "bps", "mul_div", "swap", "compute_swap", "protocol_fee", "10000"],
        observation_template: "protocol_fee_rounded_up >= exact_fee && amount_out_rounded_down <= exact_out",
    },
    InvariantArchetype {
        id: "DOM038_CFG_UNBOUNDED_LOOP_STARVATION",
        defect_family: "STATE_01_REENTRANCY_INTERLEAVE",
        channel: "Position",
        pattern_keywords: &["while", "loop", "next_tick", "liquidat", "iter", "watermark"],
        observation_template: "loop_step_progresses_strictly_monotonically_towards_termination",
    },
    InvariantArchetype {
        id: "DOM080_ACL_CAP_AUTHORIZATION",
        defect_family: "AUTH_01_CAP_HIJACK",
        channel: "Object",
        pattern_keywords: &["admin_cap", "auth", "acl", "cap", "permission", "only_admin"],
        observation_template: "tx_context::sender(ctx) == cap.authorized_holder",
    },
    InvariantArchetype {
        id: "DOM081_HOT_POTATO_CONSUMPTION_BARRIER",
        defect_family: "LINEAR_01_UNCONSUMED_RECEIPT",
        channel: "Object",
        pattern_keywords: &["destroy", "consume", "receipt", "potato", "hot_potato"],
        observation_template: "receipt_unpacked_and_consumed_in_same_ptb",
    },
    InvariantArchetype {
        id: "DOM082_MOVE_ABORT_ASSERT_GUARD",
        defect_family: "CONTROL_01_TARGETED_MOVE_ABORT",
        channel: "State",
        pattern_keywords: &["assert", "abort", "require", "invariant", "precondition"],
        observation_template: "precondition_holds_or_move_abort_code_nonzero",
    },
    InvariantArchetype {
        id: "DOM083_IMMUTABLE_FREEZE_OBJECT_PRESERVATION",
        defect_family: "OBJECT_01_FREEZE_LIFECYCLE",
        channel: "Object",
        pattern_keywords: &["freeze_object", "public_freeze_object", "frozen", "immutable"],
        observation_template: "object_immutable_after_freeze_and_no_mutation_permitted",
    },
];

/// Result of source-/bytecode-grounded SMT2 synthesis.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum GroundedSmtPlan {
    Grounded {
        smt2: String,
        source_sha256: String,
        extracted_consts: Vec<String>,
        archetype_id: String,
        bound_target: String,
        source_path: String,
    },
    NotApplicable {
        reason: String,
    },
}

impl GroundedSmtPlan {
    pub fn is_grounded(&self) -> bool {
        matches!(self, Self::Grounded { .. })
    }

    pub fn smt2_str(&self) -> Option<&str> {
        match self {
            Self::Grounded { smt2, .. } => Some(smt2.as_str()),
            Self::NotApplicable { .. } => None,
        }
    }
}

/// Parsed Move function signature extracted from target `.move` source for companion spec binding.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ParsedMoveSignature {
    pub function_name: String,
    pub type_params: String,
    pub params: Vec<(String, String)>,
    pub return_type: Option<String>,
}

/// Removes line and nested block comments while preserving strings, newlines and byte offsets.
fn strip_move_comments(source_code: &str) -> String {
    let bytes = source_code.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0usize;
    let mut block_depth = 0u32;
    let mut in_string = false;
    let mut escaped = false;
    while i < bytes.len() {
        let b = bytes[i];
        let next = bytes.get(i + 1).copied();
        if block_depth > 0 {
            match (b, next) {
                (b'/', Some(b'*')) => {
                    block_depth += 1;
                    out.extend_from_slice(b"  ");
                    i += 2;
                }
                (b'*', Some(b'/')) => {
                    block_depth -= 1;
                    out.extend_from_slice(b"  ");
                    i += 2;
                }
                _ => {
                    out.push(if b == b'\n' { b'\n' } else { b' ' });
                    i += 1;
                }
            }
            continue;
        }
        if in_string {
            out.push(b);
            if escaped {
                escaped = false;
            } else if b == b'\\' {
                escaped = true;
            } else if b == b'"' {
                in_string = false;
            }
            i += 1;
            continue;
        }
        match (b, next) {
            (b'"', _) => {
                in_string = true;
                out.push(b);
                i += 1;
            }
            (b'/', Some(b'/')) => {
                out.extend_from_slice(b"  ");
                i += 2;
                while i < bytes.len() && bytes[i] != b'\n' {
                    out.push(b' ');
                    i += 1;
                }
            }
            (b'/', Some(b'*')) => {
                block_depth = 1;
                out.extend_from_slice(b"  ");
                i += 2;
            }
            _ => {
                out.push(b);
                i += 1;
            }
        }
    }
    String::from_utf8(out).unwrap_or_else(|_| source_code.to_string())
}

/// Parses a single Move function signature (`fun <target_function>[<T>](a: u64, ...): Ret`) from `.move` source.
pub fn extract_move_function_signature(
    source_code: &str,
    target_function: &str,
) -> Option<ParsedMoveSignature> {
    let fn_needle = target_function.trim();
    if fn_needle.is_empty() {
        return None;
    }
    let source_code = strip_move_comments(source_code);
    let bytes = source_code.as_bytes();
    let mut search_from = 0usize;
    while let Some(fun_pos) = find_outside_string(&source_code, "fun ", search_from) {
        // Ensure `fun` is at a word boundary
        if fun_pos > 0 {
            let prev = bytes[fun_pos - 1];
            if prev.is_ascii_alphanumeric() || prev == b'_' {
                search_from = fun_pos + 4;
                continue;
            }
        }
        let after_fun = &source_code[fun_pos + 4..];
        let trimmed_after = after_fun.trim_start();
        let name_len = trimmed_after
            .bytes()
            .take_while(|b| b.is_ascii_alphanumeric() || *b == b'_')
            .count();
        let name = &trimmed_after[..name_len];
        if name != fn_needle {
            search_from = fun_pos + 4;
            continue;
        }
        let rest = &trimmed_after[name_len..];
        let rest_trim = rest.trim_start();

        // Optional generic type parameters `<...>`
        let (type_params, after_generics) = if rest_trim.starts_with('<') {
            let mut depth = 0i32;
            let mut end_idx = None;
            for (idx, ch) in rest_trim.char_indices() {
                if ch == '<' {
                    depth += 1;
                } else if ch == '>' {
                    depth -= 1;
                    if depth == 0 {
                        end_idx = Some(idx);
                        break;
                    }
                }
            }
            if let Some(end) = end_idx {
                (
                    rest_trim[..=end].to_string(),
                    rest_trim[end + 1..].trim_start(),
                )
            } else {
                return None;
            }
        } else {
            (String::new(), rest_trim)
        };

        if !after_generics.starts_with('(') {
            search_from = fun_pos + 4;
            continue;
        }

        // Match balanced parentheses for parameter list
        let mut p_depth = 0i32;
        let mut p_end = None;
        for (idx, ch) in after_generics.char_indices() {
            if ch == '(' {
                p_depth += 1;
            } else if ch == ')' {
                p_depth -= 1;
                if p_depth == 0 {
                    p_end = Some(idx);
                    break;
                }
            }
        }
        let p_end = p_end?;
        let params_raw = &after_generics[1..p_end];
        let mut params = Vec::new();
        // Split top-level commas (respecting `<...>` in generic types)
        let mut cur = String::new();
        let mut ang = 0i32;
        for ch in params_raw.chars() {
            match ch {
                '<' => {
                    ang += 1;
                    cur.push(ch);
                }
                '>' => {
                    ang = (ang - 1).max(0);
                    cur.push(ch);
                }
                ',' if ang == 0 => {
                    if let Some((k, v)) = cur.split_once(':') {
                        let pn = k.trim().trim_start_matches("mut ").trim().to_string();
                        let pt = v.trim().to_string();
                        if !pn.is_empty() && !pt.is_empty() {
                            params.push((pn, pt));
                        }
                    }
                    cur.clear();
                }
                _ => cur.push(ch),
            }
        }
        if let Some((k, v)) = cur.split_once(':') {
            let pn = k.trim().trim_start_matches("mut ").trim().to_string();
            let pt = v.trim().to_string();
            if !pn.is_empty() && !pt.is_empty() {
                params.push((pn, pt));
            }
        }

        let after_params = after_generics[p_end + 1..].trim_start();
        let return_type = if let Some(after_colon) = after_params.strip_prefix(':') {
            let ret_end = after_colon
                .find('{')
                .or_else(|| after_colon.find(';'))
                .unwrap_or(after_colon.len());
            let rt = after_colon[..ret_end].trim();
            if rt.is_empty() {
                None
            } else {
                Some(rt.to_string())
            }
        } else {
            None
        };

        return Some(ParsedMoveSignature {
            function_name: fn_needle.to_string(),
            type_params,
            params,
            return_type,
        });
    }
    None
}

/// Finds an ASCII token outside string literals without slicing at non-UTF-8 boundaries.
fn find_outside_string(source: &str, needle: &str, start: usize) -> Option<usize> {
    let bytes = source.as_bytes();
    let needle_bytes = needle.as_bytes();
    let mut in_string = false;
    let mut escaped = false;
    let mut i = start;
    while i + needle_bytes.len() <= bytes.len() {
        let b = bytes[i];
        if in_string {
            if escaped {
                escaped = false;
            } else if b == b'\\' {
                escaped = true;
            } else if b == b'"' {
                in_string = false;
            }
            i += 1;
            continue;
        }
        if b == b'"' {
            in_string = true;
            i += 1;
            continue;
        }
        if bytes[i..].starts_with(needle_bytes) {
            return Some(i);
        }
        i += 1;
    }
    None
}

/// Finds a balanced closing brace without counting braces inside string literals.
fn find_matching_brace(source: &str, open: usize) -> Option<usize> {
    if source.as_bytes().get(open) != Some(&b'{') {
        return None;
    }
    let mut depth = 0i32;
    let mut in_string = false;
    let mut escaped = false;
    for (idx, ch) in source[open..].char_indices() {
        if in_string {
            if escaped {
                escaped = false;
            } else if ch == '\\' {
                escaped = true;
            } else if ch == '"' {
                in_string = false;
            }
            continue;
        }
        match ch {
            '"' => in_string = true,
            '{' => depth += 1,
            '}' => {
                depth -= 1;
                if depth == 0 {
                    return Some(open + idx);
                }
            }
            _ => {}
        }
    }
    None
}

/// Extracts the concrete body (`{ ... }`) of `target_function` from Move source text.
pub fn extract_move_function_body(source_code: &str, target_function: &str) -> Option<String> {
    let fn_needle = target_function.trim();
    if fn_needle.is_empty() {
        return None;
    }
    let source_code = strip_move_comments(source_code);
    let bytes = source_code.as_bytes();
    let mut search_from = 0usize;
    while let Some(fun_pos) = find_outside_string(&source_code, "fun ", search_from) {
        if fun_pos > 0 {
            let prev = bytes[fun_pos - 1];
            if prev.is_ascii_alphanumeric() || prev == b'_' {
                search_from = fun_pos + 4;
                continue;
            }
        }
        let after_fun = &source_code[fun_pos + 4..];
        let trimmed_after = after_fun.trim_start();
        let ws_skip = after_fun.len() - trimmed_after.len();
        let name_len = trimmed_after
            .bytes()
            .take_while(|b| b.is_ascii_alphanumeric() || *b == b'_')
            .count();
        let name = &trimmed_after[..name_len];
        if name != fn_needle {
            search_from = fun_pos + 4;
            continue;
        }
        let body_search_start = fun_pos + 4 + ws_skip + name_len;
        let tail = &source_code[body_search_start..];
        let open_rel = tail.find('{')?;
        let semi_rel = tail.find(';');
        if let Some(s) = semi_rel {
            if s < open_rel {
                // Native/declaration without body
                search_from = body_search_start + s + 1;
                continue;
            }
        }
        let end_rel = find_matching_brace(tail, open_rel)?;
        return Some(tail[..=end_rel].to_string());
    }
    None
}

/// Extracts the modifier/visibility header preceding `fun <fn_name>` (e.g. `public(package) entry`)
/// up to the nearest preceding `;`, `{`, or `}` boundary.
fn extract_move_function_header(source_code: &str, fn_name: &str) -> String {
    let fn_needle = fn_name.trim();
    if fn_needle.is_empty() {
        return String::new();
    }
    let source_code = strip_move_comments(source_code);
    let bytes = source_code.as_bytes();
    let mut search_from = 0usize;
    while let Some(fun_pos) = find_outside_string(&source_code, "fun ", search_from) {
        if fun_pos > 0 {
            let prev = bytes[fun_pos - 1];
            if prev.is_ascii_alphanumeric() || prev == b'_' {
                search_from = fun_pos + 4;
                continue;
            }
        }
        let after_fun = &source_code[fun_pos + 4..];
        let trimmed_after = after_fun.trim_start();
        let name_len = trimmed_after
            .bytes()
            .take_while(|b| b.is_ascii_alphanumeric() || *b == b'_')
            .count();
        if &trimmed_after[..name_len] != fn_needle {
            search_from = fun_pos + 4;
            continue;
        }
        let prefix = &source_code[..fun_pos];
        let start = prefix
            .rfind(|c| c == ';' || c == '{' || c == '}')
            .map(|i| i + 1)
            .unwrap_or(0);
        return prefix[start..].trim().to_string();
    }
    String::new()
}

fn collect_move_files(dir: &Path, out: &mut Vec<PathBuf>, depth: usize) {
    if depth > 6 || !dir.is_dir() {
        return;
    }
    let Ok(entries) = std::fs::read_dir(dir) else {
        return;
    };
    for entry in entries.flatten() {
        let p = entry.path();
        let fname = p.file_name().and_then(|n| n.to_str()).unwrap_or("");
        if fname.starts_with('.')
            || fname == "dependencies"
            || fname == "locks"
            || fname == "tests"
            || fname.ends_with("_tests.move")
        {
            continue;
        }
        if p.is_file() && p.extension().and_then(|e| e.to_str()) == Some("move") {
            out.push(p);
        } else if p.is_dir() {
            collect_move_files(&p, out, depth + 1);
        }
    }
}

/// Locates the concrete `.move` (or Revela-decompiled `.move`) source file matching
/// `target_module` and/or `target_function` inside `pkg_path`.
/// Finds `module` with an identifier boundary and arbitrary following whitespace.
fn find_module_keyword(source_code: &str, start: usize) -> Option<usize> {
    let bytes = source_code.as_bytes();
    let mut search = start;
    while let Some(pos) = find_outside_string(source_code, "module", search) {
        let previous_ok =
            pos == 0 || !(bytes[pos - 1].is_ascii_alphanumeric() || bytes[pos - 1] == b'_');
        let whitespace_ok = bytes.get(pos + 6).is_some_and(|b| b.is_ascii_whitespace());
        if previous_ok && whitespace_ok {
            return Some(pos);
        }
        search = pos + 6;
    }
    None
}

/// Returns module paths declared outside comments and string literals.
fn module_declarations(source_code: &str) -> Vec<String> {
    let cleaned = strip_move_comments(source_code);
    let mut declarations = Vec::new();
    let mut search_from = 0usize;
    while let Some(pos) = find_module_keyword(&cleaned, search_from) {
        let previous_ok = pos == 0
            || !cleaned
                .as_bytes()
                .get(pos - 1)
                .is_some_and(|b| b.is_ascii_alphanumeric() || *b == b'_');
        if previous_ok {
            let after = &cleaned[pos + 6..];
            if let Some(end) = after.find([';', '{']) {
                let path = after[..end].split_whitespace().next().unwrap_or("");
                if !path.is_empty() {
                    declarations.push(path.to_string());
                }
                search_from = pos + 6 + end + 1;
                continue;
            }
        }
        search_from = pos + 6;
    }
    declarations
}

/// Requires exactly one module declaration and an exact target match.
fn target_module_matches(source_code: &str, target_module: &str) -> bool {
    let declarations = module_declarations(source_code);
    if declarations.len() != 1 {
        return false;
    }
    let target = target_module.trim();
    if target.contains("::") {
        declarations[0] == target
    } else {
        declarations[0].rsplit("::").next() == Some(target)
    }
}

pub fn find_target_move_source(
    pkg_path: &Path,
    target_module: &str,
    target_function: &str,
) -> Option<(PathBuf, String)> {
    if pkg_path.is_file() && pkg_path.extension().and_then(|e| e.to_str()) == Some("move") {
        let src = std::fs::read_to_string(pkg_path).ok()?;
        return target_module_matches(&src, target_module).then_some((pkg_path.to_path_buf(), src));
    }
    if !pkg_path.is_dir() {
        return None;
    }

    let mut candidates = Vec::new();
    for sub in ["sources", "decompiled", "revela_decompiled", "build"] {
        let d = pkg_path.join(sub);
        if d.is_dir() {
            collect_move_files(&d, &mut candidates, 0);
        }
    }
    if candidates.is_empty() {
        collect_move_files(pkg_path, &mut candidates, 0);
    }
    candidates.sort();
    candidates.dedup();

    let mod_leaf = target_module
        .rsplit("::")
        .next()
        .unwrap_or(target_module)
        .trim()
        .to_ascii_lowercase();
    let fn_needle = target_function.trim();

    let mut best: Option<(u32, PathBuf, String)> = None;
    let mut ambiguous = false;
    for path in candidates {
        let Ok(src) = std::fs::read_to_string(&path) else {
            continue;
        };
        if !target_module_matches(&src, target_module) {
            continue;
        }
        let stem = path
            .file_stem()
            .and_then(|s| s.to_str())
            .unwrap_or("")
            .to_ascii_lowercase();
        let src_lc = src.to_ascii_lowercase();
        let mod_decl_match = !mod_leaf.is_empty()
            && (stem == mod_leaf
                || src_lc.contains(&format!("::{mod_leaf};"))
                || src_lc.contains(&format!("::{mod_leaf} "))
                || src_lc.contains(&format!("::{mod_leaf}{{")));
        let has_fn = !fn_needle.is_empty() && extract_move_function_body(&src, fn_needle).is_some();

        let score = match (mod_decl_match, has_fn) {
            (true, true) => 100,
            (false, true) => 70,
            (true, false) => 40,
            (false, false) => 0,
        };
        if score == 0 {
            continue;
        }
        match best.as_ref() {
            None => best = Some((score, path, src)),
            Some((best_score, _, _)) if score > *best_score => {
                best = Some((score, path, src));
                ambiguous = false;
            }
            Some((best_score, _, _)) if score == *best_score => ambiguous = true,
            _ => {}
        }
    }
    if ambiguous {
        None
    } else {
        best.map(|(_, p, s)| (p, s))
    }
}

fn parse_move_u128_literal(tok: &str) -> Option<u128> {
    let cleaned = tok
        .trim()
        .trim_matches(|c: char| !c.is_ascii_hexdigit() && c != 'x' && c != 'X' && c != '_')
        .trim_end_matches("u256")
        .trim_end_matches("u128")
        .trim_end_matches("u64")
        .trim_end_matches("u32")
        .trim_end_matches("u16")
        .trim_end_matches("u8")
        .replace('_', "");
    if cleaned.is_empty() {
        return None;
    }
    if let Some(hex) = cleaned
        .strip_prefix("0x")
        .or_else(|| cleaned.strip_prefix("0X"))
    {
        if hex.is_empty() || hex.len() > 32 {
            return None;
        }
        u128::from_str_radix(hex, 16).ok()
    } else {
        cleaned.parse::<u128>().ok()
    }
}

fn extract_shift_amount(body: &str) -> Option<u32> {
    let mut first_valid: Option<u32> = None;
    for op in ["<<", ">>"] {
        let mut search_from = 0usize;
        while let Some(rel) = body[search_from..].find(op) {
            let pos = search_from + rel;
            let lhs_tail = body[..pos].trim_end();
            let is_hex_mask_shift = lhs_tail
                .rsplit(|c: char| !c.is_ascii_hexdigit() && c != 'x' && c != 'X' && c != '_')
                .next()
                .is_some_and(|tok| tok.starts_with("0x") || tok.starts_with("0X"));
            let rhs = body[pos + op.len()..].trim_start();
            let tok: String = rhs
                .chars()
                .take_while(|c| c.is_ascii_alphanumeric() || *c == '_')
                .collect();
            if let Some(v) = parse_move_u128_literal(&tok) {
                if (1..256).contains(&v) {
                    let v32 = v as u32;
                    if first_valid.is_none() {
                        first_valid = Some(v32);
                    }
                    if !is_hex_mask_shift {
                        return Some(v32);
                    }
                }
            }
            search_from = pos + op.len();
        }
    }
    first_valid
}

fn extract_hex_mask_literal(body: &str) -> Option<String> {
    for tok in body.split(|c: char| !c.is_ascii_hexdigit() && c != 'x' && c != 'X' && c != '_') {
        let clean = tok.replace('_', "");
        if let Some(hex) = clean
            .strip_prefix("0x")
            .or_else(|| clean.strip_prefix("0X"))
        {
            if hex.len() >= 8 && hex.len() <= 64 && hex.chars().all(|c| c.is_ascii_hexdigit()) {
                return Some(format!("#x{:0>64}", hex.to_ascii_lowercase()));
            }
        }
    }
    None
}

pub fn extract_decimal_constants(body: &str) -> Vec<u64> {
    let mut out = Vec::new();
    for raw in body.split(|c: char| !c.is_ascii_alphanumeric() && c != '_') {
        if raw.starts_with("0x") || raw.starts_with("0X") {
            continue;
        }
        if let Some(v) = parse_move_u128_literal(raw) {
            if v > 0 && v <= u64::MAX as u128 {
                let n = v as u64;
                if !out.contains(&n) {
                    out.push(n);
                }
            }
        }
    }
    out
}

/// Synthesizes a strictly source-/bytecode-grounded QF_BV SMT-LIB2 theorem from the real
/// `.move` (or Revela-decompiled `.move`) function in `pkg_path`.
///
/// Emits `;; [BYTECODE_GROUNDED_SMT2]` + `;; source_sha256: <hex>` with concrete transition
/// bindings `(= post_val (...))`. Returns `GroundedSmtPlan::NotApplicable` whenever the target
/// source is absent or contains no extractable arithmetic/invariant transition (zero fake SAT!).
pub fn synthesize_grounded_smt2_from_source(
    pkg_path: &Path,
    target_module: &str,
    target_function: &str,
    kuzu_hints: &[String],
    magic_numbers: &[String],
) -> GroundedSmtPlan {
    synthesize_grounded_smt2_from_source_with_mutation(
        pkg_path,
        target_module,
        target_function,
        kuzu_hints,
        magic_numbers,
        None,
    )
}

/// Parsed symbolic rule from `edge_memory/move_rules.metta` (PUMA Hyperon format).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PumaMettaRule {
    pub name: String,
    pub params: Vec<String>,
    pub body: String,
    pub is_violation_rule: bool,
}

/// Matched PUMA rule annotation attached to invariant synthesis output.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PumaRuleMatch {
    pub rule_name: String,
    pub tag: String,
    pub hint: String,
    pub is_fp_exclusion: bool,
}

/// Deterministic S-expression parser for PUMA `move_rules.metta`.
/// Extracts every top-level `(= (<rule-name> <params...>) <body>)` definition
/// while skipping `;;` line comments and respecting quoted strings.
pub fn parse_puma_metta_rules(content: &str) -> Vec<PumaMettaRule> {
    let mut stripped = String::with_capacity(content.len());
    for line in content.lines() {
        if let Some(pos) = line.find(";;") {
            stripped.push_str(&line[..pos]);
        } else {
            stripped.push_str(line);
        }
        stripped.push('\n');
    }

    let chars: Vec<char> = stripped.chars().collect();
    let mut rules = Vec::new();
    let mut i = 0usize;
    while i < chars.len() {
        if chars[i] != '(' {
            i += 1;
            continue;
        }
        let start = i;
        let mut depth = 0usize;
        let mut in_str = false;
        let mut esc = false;
        while i < chars.len() {
            let c = chars[i];
            if in_str {
                if esc {
                    esc = false;
                } else if c == '\\' {
                    esc = true;
                } else if c == '"' {
                    in_str = false;
                }
            } else if c == '"' {
                in_str = true;
            } else if c == '(' {
                depth += 1;
            } else if c == ')' {
                depth = depth.saturating_sub(1);
                if depth == 0 {
                    i += 1;
                    break;
                }
            }
            i += 1;
        }
        let form: String = chars[start..i].iter().collect();
        let inner = form
            .trim()
            .strip_prefix('(')
            .and_then(|s| s.strip_suffix(')'));
        let Some(inner) = inner else { continue };
        let inner = inner.trim();
        let Some(rest) = inner.strip_prefix('=') else {
            continue;
        };
        let rest = rest.trim_start();
        if !rest.starts_with('(') {
            continue;
        }
        // Extract head `(rule-name $arg1 ...)`
        let mut h_depth = 0usize;
        let mut h_end = None;
        for (idx, ch) in rest.char_indices() {
            if ch == '(' {
                h_depth += 1;
            } else if ch == ')' {
                h_depth -= 1;
                if h_depth == 0 {
                    h_end = Some(idx);
                    break;
                }
            }
        }
        let Some(h_end) = h_end else { continue };
        let head = &rest[1..h_end];
        let body = rest[h_end + 1..].trim().to_string();
        let mut parts = head.split_whitespace();
        let Some(name) = parts.next() else { continue };
        let params: Vec<String> = parts.map(|s| s.to_string()).collect();
        let is_violation_rule = body.contains("VIOLATION");
        rules.push(PumaMettaRule {
            name: name.to_string(),
            params,
            body,
            is_violation_rule,
        });
    }
    rules
}

/// Loads PUMA symbolic rules from `${SHADOW_DATA_ROOT}/data/memory/move_rules.metta`,
/// falling back to `edge_memory/move_rules.metta`.
pub fn load_puma_metta_rules(data_root: Option<&Path>) -> (Vec<PumaMettaRule>, Option<PathBuf>) {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(env_root) = std::env::var("SHADOW_DATA_ROOT") {
        let trimmed = env_root.trim();
        if !trimmed.is_empty() {
            let p = PathBuf::from(trimmed);
            candidates.push(p.join("data/memory/move_rules.metta"));
            candidates.push(p.join("memory/move_rules.metta"));
        }
    }
    if let Some(root) = data_root {
        candidates.push(root.join("data/memory/move_rules.metta"));
        candidates.push(root.join("memory/move_rules.metta"));
    }
    candidates.push(PathBuf::from("edge_memory/move_rules.metta"));
    candidates.push(PathBuf::from("../edge_memory/move_rules.metta"));
    for cand in candidates {
        if cand.is_file() {
            if let Ok(text) = std::fs::read_to_string(&cand) {
                let rules = parse_puma_metta_rules(&text);
                if !rules.is_empty() {
                    return (rules, Some(cand));
                }
            }
        }
    }
    (Vec::new(), None)
}

/// Deterministically matches loaded PUMA rules against a Move target's module, function,
/// and source body, emitting explicit `puma:<rule>` preconditions and FP-exclusion hints.
pub fn match_puma_rules_for_target(
    rules: &[PumaMettaRule],
    target_module: &str,
    target_function: &str,
    source_body: &str,
) -> Vec<PumaRuleMatch> {
    let haystack =
        format!("{} {} {}", target_module, target_function, source_body).to_ascii_lowercase();
    let mut matches = Vec::new();
    for rule in rules {
        let rname = rule.name.as_str();
        let matched = match rname {
            "is-hot-potato"
            | "validate-hot-potato-consumption"
            | "validate-hot-potato-bijection" => {
                haystack.contains("flash")
                    || haystack.contains("receipt")
                    || haystack.contains("potato")
                    || haystack.contains("repay")
                    || haystack.contains("borrow")
            }
            "can-public-transfer" | "validate-transfer-safety" => {
                haystack.contains("public_transfer")
                    || haystack.contains("transfer")
                    || haystack.contains("store")
            }
            "is-capability-safe" | "validate-capability-safety" => {
                haystack.contains("cap")
                    || haystack.contains("admin")
                    || haystack.contains("auth")
                    || haystack.contains("key")
            }
            "is-shared-object-valid" => {
                haystack.contains("share_object")
                    || haystack.contains("shared")
                    || haystack.contains("pool")
                    || haystack.contains("vault")
            }
            "is-verified-ground-truth" | "validate-context-hygiene" => {
                haystack.contains("confirmed")
                    || haystack.contains("extracted")
                    || haystack.contains("hypothesized")
            }
            _ => rname
                .split('-')
                .filter(|tok| tok.len() >= 4)
                .any(|tok| haystack.contains(tok)),
        };
        if matched {
            let is_fp_exclusion = rname == "validate-context-hygiene"
                || rname == "is-verified-ground-truth"
                || (rname == "validate-transfer-safety" && haystack.contains("public_transfer"));
            matches.push(PumaRuleMatch {
                rule_name: rname.to_string(),
                tag: format!("puma:{rname}"),
                hint: if rule.is_violation_rule {
                    format!("precondition({rname})")
                } else {
                    format!("predicate({rname})")
                },
                is_fp_exclusion,
            });
        }
    }
    matches
}

fn attach_puma_metta_rules(
    plan: GroundedSmtPlan,
    target_module: &str,
    target_function: &str,
    source_body: &str,
) -> GroundedSmtPlan {
    match plan {
        GroundedSmtPlan::Grounded {
            mut smt2,
            source_sha256,
            mut extracted_consts,
            archetype_id,
            bound_target,
            source_path,
        } => {
            let (rules, _src) = load_puma_metta_rules(None);
            let matched =
                match_puma_rules_for_target(&rules, target_module, target_function, source_body);
            if !matched.is_empty() {
                let tags: Vec<String> = matched.iter().map(|m| m.tag.clone()).collect();
                let header = format!(
                    ";; puma_rules_applied={} rules={}\n",
                    matched.len(),
                    tags.join(", ")
                );
                smt2 = format!("{header}{smt2}");
                for t in tags {
                    if !extracted_consts.contains(&t) {
                        extracted_consts.push(t);
                    }
                }
            }
            GroundedSmtPlan::Grounded {
                smt2,
                source_sha256,
                extracted_consts,
                archetype_id,
                bound_target,
                source_path,
            }
        }
        other => other,
    }
}

/// Variant of `synthesize_grounded_smt2_from_source` wired to `AdaptiveInvariantMutationState`
/// (`PKG-47/51`): after `>= 2` consecutive zero-crash cycles (`mutation_gen >= 1`), genuinely
/// mutates and tightens `QF_BV 256` bounds/thresholds across grounded archetypes.
pub fn synthesize_grounded_smt2_from_source_with_mutation(
    pkg_path: &Path,
    target_module: &str,
    target_function: &str,
    kuzu_hints: &[String],
    magic_numbers: &[String],
    mutation_state: Option<&AdaptiveInvariantMutationState>,
) -> GroundedSmtPlan {
    let plan = synthesize_grounded_smt2_from_source_with_mutation_inner(
        pkg_path,
        target_module,
        target_function,
        kuzu_hints,
        magic_numbers,
        mutation_state,
    );
    if !plan.is_grounded() {
        return plan;
    }
    let body_text = find_target_move_source(pkg_path, target_module, target_function)
        .and_then(|(_, src)| extract_move_function_body(&src, target_function))
        .unwrap_or_default();
    attach_puma_metta_rules(plan, target_module, target_function, &body_text)
}

fn synthesize_grounded_smt2_from_source_with_mutation_inner(
    pkg_path: &Path,
    target_module: &str,
    target_function: &str,
    kuzu_hints: &[String],
    magic_numbers: &[String],
    mutation_state: Option<&AdaptiveInvariantMutationState>,
) -> GroundedSmtPlan {
    let Some((src_path, full_src)) =
        find_target_move_source(pkg_path, target_module, target_function)
    else {
        return GroundedSmtPlan::NotApplicable {
            reason: format!(
                "No target .move source found in '{}' for {}::{}",
                pkg_path.display(),
                target_module,
                target_function
            ),
        };
    };

    let body = match extract_move_function_body(&full_src, target_function) {
        Some(b) => b,
        None => {
            return GroundedSmtPlan::NotApplicable {
                reason: format!(
                    "Function '{}' not found in '{}' (refusing ungrounded fallback template)",
                    target_function,
                    src_path.display()
                ),
            };
        }
    };

    let mut hasher = Sha256::new();
    hasher.update(full_src.as_bytes());
    let source_sha256 = format!("{:x}", hasher.finalize());
    let bound_target = format!("{}::{}", target_module.trim(), target_function.trim());
    let body_lc = body.to_ascii_lowercase();
    let fn_lc = target_function.to_ascii_lowercase();
    let consts = extract_decimal_constants(&body);
    let max_items = resolve_synth_max_items();
    let hint_note = if kuzu_hints.is_empty() {
        "none".to_string()
    } else {
        kuzu_hints
            .iter()
            .take(max_items)
            .cloned()
            .collect::<Vec<_>>()
            .join("; ")
    };
    let magic_note = if magic_numbers.is_empty() {
        "none".to_string()
    } else {
        magic_numbers
            .iter()
            .take(max_items)
            .cloned()
            .collect::<Vec<_>>()
            .join(", ")
    };
    let mutation_gen: u32 = mutation_state
        .map(|m| {
            if m.zero_crash_cycles >= 2 {
                m.oracle_mutation_generation.max(m.zero_crash_cycles / 2)
            } else {
                m.oracle_mutation_generation
            }
        })
        .unwrap_or(0);
    let mutation_family_label = mutation_state
        .map(|m| m.active_family.as_str())
        .unwrap_or("none");
    let mutation_zero_cycles = mutation_state.map(|m| m.zero_crash_cycles).unwrap_or(0);
    let mutation_header = format!(
        ";; graph_hint_policy: {}\n{}",
        crate::storage_router::LADYBUG_FIRST_GRAPH_HINT_POLICY,
        if mutation_gen > 0 {
            format!(
                ";; adaptive_mutation_gen={mutation_gen} family={mutation_family_label} zero_crash_cycles={mutation_zero_cycles}\n"
            )
        } else {
            String::new()
        }
    );
    let append_mutation_meta = |extracted: &mut Vec<String>| {
        if mutation_gen > 0 {
            extracted.push(format!("mutation_gen={mutation_gen}"));
            extracted.push(format!("mutation_family={mutation_family_label}"));
        }
    };

    // 1. Concrete 256-bit shift / Q64.64 overflow guard grounded in extracted shift & mask constants
    if body.contains("<<") || fn_lc.contains("shlw") || body_lc.contains("checked_shlw") {
        let shift_bits = extract_shift_amount(&body).unwrap_or(64).clamp(1, 255);
        let guard_shift = 256u32.saturating_sub(shift_bits);
        let mask_opt = extract_hex_mask_literal(&body);
        let mut extracted = vec![format!("shift_bits={}", shift_bits)];
        append_mutation_meta(&mut extracted);
        let mutation_bv256_bound = if mutation_gen > 0 {
            let lower_exp = guard_shift.saturating_sub(mutation_gen.min(8) * 8);
            extracted.push(format!("mutated_pre_val_min_exp={lower_exp}"));
            format!(
                "(assert (bvugt pre_val (_ bv0 256)))\n\
                 (assert (bvuge pre_val (bvshl (_ bv1 256) (_ bv{lower_exp} 256))))\n"
            )
        } else {
            String::new()
        };
        let (mask_def, overflow_check) = if let Some(ref mask_bv) = mask_opt {
            extracted.push(format!("mask={}", mask_bv));
            // Checks whether the source's mask guard disagrees with exact upper-bit overflow detection
            let shifted_mask_expr = if body.contains("<< 192") || body.contains("<<192") {
                format!("(bvshl {} (_ bv192 256))", mask_bv)
            } else {
                mask_bv.clone()
            };
            (
                format!("(define-fun src_mask () (_ BitVec 256) {})", shifted_mask_expr),
                "(define-fun src_guard_ov () Bool (bvugt pre_val src_mask))\n\
                 (define-fun exact_ov () Bool (not (= (bvlshr pre_val (_ bv{guard_shift} 256)) (_ bv0 256))))\n\
                 (assert (not (= src_guard_ov exact_ov)))"
                    .replace("{guard_shift}", &guard_shift.to_string()),
            )
        } else {
            // Check exact shift-left truncation transition against extracted shift_bits
            (
                format!(
                    "(define-fun src_mask () (_ BitVec 256) (bvsub (bvshl (_ bv1 256) (_ bv{} 256)) (_ bv1 256)))",
                    guard_shift
                ),
                format!(
                    "(assert (bvule pre_val src_mask))\n\
                     (assert (not (= (bvlshr post_val (_ bv{} 256)) pre_val)))",
                    shift_bits
                ),
            )
        };

        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=A1_Q64_64_SHLW_OVERFLOW\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             {mutation_header}\
             (set-logic QF_BV)\n\
             (declare-const pre_val (_ BitVec 256))\n\
             (declare-const post_val (_ BitVec 256))\n\
             (assert (= post_val (bvshl pre_val (_ bv{shift_bits} 256))))\n\
             {mask_def}\n\
             {overflow_check}\n\
             {mutation_bv256_bound}\
             (check-sat)\n\
             (get-model)\n",
            src_path.display()
        );
        return GroundedSmtPlan::Grounded {
            smt2,
            source_sha256,
            extracted_consts: extracted,
            archetype_id: "A1_Q64_64_SHLW_OVERFLOW".to_string(),
            bound_target,
            source_path: src_path.display().to_string(),
        };
    }

    // 2. Concrete Oracle staleness / confidence / M1 breaker-cap guard grounded in source
    let has_oracle_ops = (body_lc.contains("timestamp")
        || body_lc.contains("publish_time")
        || body_lc.contains("staleness"))
        && (body.contains('-') || body.contains('>') || body.contains('<'));
    if has_oracle_ops {
        let base_max_stale = consts
            .iter()
            .copied()
            .find(|&c| (5..=86_400_000).contains(&c))
            .unwrap_or(60);
        let max_stale = if mutation_gen > 0 {
            (base_max_stale >> mutation_gen.min(4)).max(1)
        } else {
            base_max_stale
        };
        let has_conf_div = body_lc.contains("conf") && body.contains('/');
        let has_stale_assert = (body_lc.contains("assert!") || body_lc.contains("abort"))
            && (body_lc.contains("max_age")
                || body_lc.contains("staleness")
                || body_lc.contains("publish_time")
                || body_lc.contains("timestamp"));
        let denom = consts
            .iter()
            .copied()
            .find(|&c| c == 10_000 || c == 1_000_000 || c == 100_000_000)
            .unwrap_or(10_000);
        let mut extracted = vec![
            format!("max_stale={}", max_stale),
            format!("denom={}", denom),
            format!("has_stale_assert={}", has_stale_assert),
        ];
        append_mutation_meta(&mut extracted);
        let mutated_conf_bps = if mutation_gen > 0 {
            (200u64 / (mutation_gen as u64 + 1)).max(10)
        } else {
            200
        };
        let mutated_bv256_oracle = if mutation_gen > 0 {
            let cap_256 = (1_000_000_000_000u64 >> mutation_gen.min(8)).max(1);
            format!(
                "(declare-const lag_256 (_ BitVec 256))\n\
                 (assert (= lag_256 ((_ zero_extend 192) post_val)))\n\
                 (assert (bvule lag_256 (_ bv{cap_256} 256)))\n"
            )
        } else {
            String::new()
        };
        // Honest transition modeling (NEVER tautologically UNSAT when source lacks assert!):
        // - If source checks confidence via floor division: check if floor((conf*denom)/price) <= conf_bps
        //   while exact (conf*denom) > conf_bps*price (precision truncation bypass).
        // - Else if source asserts staleness <= max_stale: enforce guard + verify M1 breaker-cap lag
        //   feasibility (clock_ts - publish_ts == max_stale & N <= breaker_cap & N*(sigma - fee) > 0).
        // - Else (missing staleness assert): check directly whether clock_ts - publish_ts > max_stale.
        let body_constraints = if has_conf_div {
            format!(
                "(assert (bvule post_val (_ bv{max_stale} 64)))\n\
                 (declare-const price (_ BitVec 64))\n\
                 (declare-const conf (_ BitVec 64))\n\
                 (assert (bvugt price (_ bv0 64)))\n\
                 (assert (bvule (bvudiv (bvmul conf (_ bv{denom} 64)) price) (_ bv{mutated_conf_bps} 64)))\n\
                 (assert (bvugt (bvmul conf (_ bv{denom} 64)) (bvmul (_ bv{mutated_conf_bps} 64) price)))\n"
            )
        } else if has_stale_assert {
            let cap_128 = if mutation_gen > 0 {
                (1_000_000_000_000u64 >> mutation_gen.min(8)).max(1_000)
            } else {
                1_000_000_000_000
            };
            format!(
                "(assert (bvule post_val (_ bv{max_stale} 64)))\n\
                 ;; M1 Lag-Window under Breaker-Cap: verify boundary lag (post_val == max_stale)\n\
                 ;; yields positive arbitrage profit N*(sigma_bps - fee_bps) > 0 within breaker_cap\n\
                 (declare-const notional (_ BitVec 128))\n\
                 (declare-const breaker_cap (_ BitVec 128))\n\
                 (declare-const sigma_bps (_ BitVec 128))\n\
                 (declare-const fee_bps (_ BitVec 128))\n\
                 (assert (= breaker_cap (_ bv{cap_128} 128)))\n\
                 (assert (= fee_bps (_ bv30 128)))\n\
                 (assert (bvugt notional (_ bv0 128)))\n\
                 (assert (bvule notional breaker_cap))\n\
                 (assert (= post_val (_ bv{max_stale} 64)))\n\
                 (assert (bvugt sigma_bps fee_bps))\n\
                 (assert (bvule sigma_bps (_ bv500 128)))\n\
                 (assert (bvugt (bvmul notional (bvsub sigma_bps fee_bps)) (_ bv0 128)))\n"
            )
        } else {
            format!(
                ";; Missing explicit staleness assert! in source body -> test unbounded lag violation\n\
                 (assert (bvugt post_val (_ bv{max_stale} 64)))\n"
            )
        };
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=DOM014_PYTH_ORACLE_STALENESS_CONFIDENCE\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             {mutation_header}\
             (set-logic QF_BV)\n\
             (declare-const clock_ts (_ BitVec 64))\n\
             (declare-const publish_ts (_ BitVec 64))\n\
             (declare-const post_val (_ BitVec 64))\n\
             (assert (bvuge clock_ts publish_ts))\n\
             (assert (= post_val (bvsub clock_ts publish_ts)))\n\
             {body_constraints}\
             {mutated_bv256_oracle}\
             (check-sat)\n\
             (get-model)\n",
            src_path.display(),
        );
        return GroundedSmtPlan::Grounded {
            smt2,
            source_sha256,
            extracted_consts: extracted,
            archetype_id: "DOM014_PYTH_ORACLE_STALENESS_CONFIDENCE".to_string(),
            bound_target,
            source_path: src_path.display().to_string(),
        };
    }

    // 2a. M8 Compound Ray-Math (10^27) Index Accrual Truncation Drift (NAVI / Lending ray_math)
    let has_ray_math_ops = (body_lc.contains("ray_mul")
        || body_lc.contains("ray_div")
        || body_lc.contains("1000000000000000000000000000")
        || (body_lc.contains("ray") && (body_lc.contains("index") || body_lc.contains("accrue"))))
        && (body.contains('*')
            || body.contains('/')
            || body_lc.contains("mul")
            || body_lc.contains("div"));
    if has_ray_math_ops {
        let rounds_half_up = body_lc.contains("half_ray") || body.contains("/ 2");
        let dt_upper = if mutation_gen > 0 {
            (86_400u64 >> mutation_gen.min(6)).max(1)
        } else {
            86_400
        };
        let rate_upper: u128 = if mutation_gen > 0 {
            (1_000_000_000_000_000_000_000u128 >> (mutation_gen.min(10) * 2)).max(1)
        } else {
            1_000_000_000_000_000_000_000u128
        };
        let mut extracted = vec![
            "ray_scale=1e27".to_string(),
            format!("rounds_half_up={}", rounds_half_up),
            format!("dt_upper={}", dt_upper),
        ];
        append_mutation_meta(&mut extracted);
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=M8_RAY_INDEX_DRIFT\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             {mutation_header}\
             (set-logic QF_BV)\n\
             (declare-const idx_prev (_ BitVec 256))\n\
             (declare-const rate_per_sec (_ BitVec 256))\n\
             (declare-const dt_sec (_ BitVec 256))\n\
             (declare-const post_val (_ BitVec 256))\n\
             ;; RAY = 10^27 = 0x33b2e3c9fd0803ce8000000\n\
             (assert (bvuge idx_prev #x0000000000000000000000000000000000000000033b2e3c9fd0803ce8000000))\n\
             (assert (bvule idx_prev #x00000000000000000000000000000000000000006765c793fa10079d00000000))\n\
             (assert (bvugt rate_per_sec (_ bv0 256)))\n\
             (assert (bvule rate_per_sec (_ bv{rate_upper} 256)))\n\
             (assert (bvugt dt_sec (_ bv0 256)))\n\
             (assert (bvule dt_sec (_ bv{dt_upper} 256)))\n\
             ;; Integer truncation in (idx_prev * rate_per_sec * dt_sec) / (RAY * 31536000)\n\
             (assert (= post_val (bvudiv (bvmul (bvmul idx_prev rate_per_sec) dt_sec) (bvmul #x0000000000000000000000000000000000000000033b2e3c9fd0803ce8000000 (_ bv31536000 256)))))\n\
             ;; Violation: non-zero interest accrual truncates to 0 index increment\n\
             (assert (= post_val (_ bv0 256)))\n\
             (check-sat)\n\
             (get-model)\n",
            src_path.display()
        );
        return GroundedSmtPlan::Grounded {
            smt2,
            source_sha256,
            extracted_consts: extracted,
            archetype_id: "M8_RAY_INDEX_DRIFT".to_string(),
            bound_target,
            source_path: src_path.display().to_string(),
        };
    }

    // 2b. P2 Reserve Invariant Deadlock: cash >= redeem && (cash - redeem < revenue)
    let has_reserve_deadlock_ops = (body_lc.contains("cash") || body_lc.contains("reserve"))
        && (body_lc.contains("revenue")
            || body_lc.contains("fee_reserve")
            || body_lc.contains("protocol_fee"))
        && (body_lc.contains("redeem") || body_lc.contains("withdraw"))
        && body.contains('-');
    if has_reserve_deadlock_ops {
        let base_rev_floor = consts.first().copied().unwrap_or(1);
        let rev_floor = if mutation_gen > 0 {
            base_rev_floor.saturating_mul(mutation_gen as u64 + 1)
        } else {
            base_rev_floor
        };
        let mut extracted = vec![format!("rev_floor={}", rev_floor)];
        append_mutation_meta(&mut extracted);
        let cash_cap_clause = if mutation_gen > 0 {
            let cash_cap = (1_000_000_000_000u64 >> mutation_gen.min(8)).max(rev_floor);
            format!("(assert (bvule cash (_ bv{cash_cap} 256)))\n")
        } else {
            String::new()
        };
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=P2_RESERVE_INVARIANT_DEADLOCK\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             {mutation_header}\
             (set-logic QF_BV)\n\
             (declare-const cash (_ BitVec 256))\n\
             (declare-const redeem (_ BitVec 256))\n\
             (declare-const revenue (_ BitVec 256))\n\
             (declare-const post_val (_ BitVec 256))\n\
             (assert (bvuge revenue (_ bv{rev_floor} 256)))\n\
             (assert (bvuge cash redeem))\n\
             {cash_cap_clause}\
             (assert (= post_val (bvsub cash redeem)))\n\
             ;; P2 Deadlock: withdrawal leaves cash < accrued revenue\n\
             (assert (bvult post_val revenue))\n\
             (check-sat)\n\
             (get-model)\n",
            src_path.display()
        );
        return GroundedSmtPlan::Grounded {
            smt2,
            source_sha256,
            extracted_consts: extracted,
            archetype_id: "P2_RESERVE_INVARIANT_DEADLOCK".to_string(),
            bound_target,
            source_path: src_path.display().to_string(),
        };
    }

    // 2c. P5 Hot-Potato Receipt Substitution (flash borrow/repay receipt without pool_id equality check)
    let has_hot_potato_ops = (fn_lc.contains("flash")
        || body_lc.contains("receipt")
        || body_lc.contains("hot_potato"))
        && (body_lc.contains("repay") || body_lc.contains("borrow") || body_lc.contains("pool"));
    if has_hot_potato_ops && !body_lc.contains("mul_div") {
        let checks_pool_id =
            body_lc.contains("pool_id") && (body.contains("==") || body_lc.contains("assert!"));
        let base_fee_min = consts.first().copied().unwrap_or(1);
        let fee_min = if mutation_gen > 0 {
            base_fee_min.saturating_mul(mutation_gen as u64 + 1)
        } else {
            base_fee_min
        };
        let mut extracted = vec![
            format!("checks_pool_id={}", checks_pool_id),
            format!("fee_min={}", fee_min),
        ];
        append_mutation_meta(&mut extracted);
        let borrow_cap_clause = if mutation_gen > 0 {
            let borrow_cap = (1_000_000_000_000u64 >> mutation_gen.min(8)).max(1);
            format!("(assert (bvule borrowed (_ bv{borrow_cap} 256)))\n")
        } else {
            String::new()
        };
        let pool_guard = if checks_pool_id {
            "(assert (= borrow_pool_id repay_pool_id))\n"
        } else {
            ";; Missing explicit pool_id equality check in source body\n"
        };
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=P5_HOT_POTATO_RECEIPT_SUBSTITUTION\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             {mutation_header}\
             (set-logic QF_BV)\n\
             (declare-const borrow_pool_id (_ BitVec 256))\n\
             (declare-const repay_pool_id (_ BitVec 256))\n\
             (declare-const borrowed (_ BitVec 256))\n\
             (declare-const repaid (_ BitVec 256))\n\
             (declare-const post_val (_ BitVec 256))\n\
             (assert (bvugt borrowed (_ bv0 256)))\n\
             {borrow_cap_clause}\
             (assert (bvuge repaid (bvadd borrowed (_ bv{fee_min} 256))))\n\
             (assert (= post_val (bvsub repaid borrowed)))\n\
             {pool_guard}\
             (assert (not (= borrow_pool_id repay_pool_id)))\n\
             (check-sat)\n\
             (get-model)\n",
            src_path.display()
        );
        return GroundedSmtPlan::Grounded {
            smt2,
            source_sha256,
            extracted_consts: extracted,
            archetype_id: "P5_HOT_POTATO_RECEIPT_SUBSTITUTION".to_string(),
            bound_target,
            source_path: src_path.display().to_string(),
        };
    }

    // 2d. P6 Toxic Dust Liquidation & Bonus Skew
    let has_dust_liq_ops = (fn_lc.contains("liquidat") || body_lc.contains("liquidat"))
        && (body_lc.contains("collateral") || body_lc.contains("debt"))
        && (body.contains('*') || body.contains('/') || body.contains('-'));
    if has_dust_liq_ops {
        let base_bonus_bps = consts
            .iter()
            .copied()
            .find(|&c| (50..=2_000).contains(&c))
            .unwrap_or(500);
        let base_dust_floor = consts
            .iter()
            .copied()
            .find(|&c| (1..=1_000_000).contains(&c))
            .unwrap_or(100_000);
        let bonus_bps = if mutation_gen > 0 {
            base_bonus_bps.saturating_add((mutation_gen as u64) * 50)
        } else {
            base_bonus_bps
        };
        let dust_floor = if mutation_gen > 0 {
            (base_dust_floor / (mutation_gen as u64 + 1)).max(1)
        } else {
            base_dust_floor
        };
        let mut extracted = vec![
            format!("bonus_bps={}", bonus_bps),
            format!("dust_floor={}", dust_floor),
        ];
        append_mutation_meta(&mut extracted);
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=P6_TOXIC_DUST_LIQUIDATION_SKEW\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             {mutation_header}\
             (set-logic QF_BV)\n\
             (declare-const debt (_ BitVec 256))\n\
             (declare-const collateral (_ BitVec 256))\n\
             (declare-const seized (_ BitVec 256))\n\
             (declare-const post_val (_ BitVec 256))\n\
             (assert (bvugt debt (_ bv0 256)))\n\
             (assert (bvult collateral (_ bv{dust_floor} 256)))\n\
             (assert (= seized (bvudiv (bvmul debt (_ bv{} 256)) (_ bv10000 256))))\n\
             (assert (= post_val (bvsub collateral (ite (bvule seized collateral) seized collateral))))\n\
             ;; P6 Dust bad debt: seized collateral caps at collateral leaving unbacked debt\n\
             (assert (bvugt seized collateral))\n\
             (check-sat)\n\
             (get-model)\n",
            src_path.display(),
            10_000u64.saturating_add(bonus_bps)
        );
        return GroundedSmtPlan::Grounded {
            smt2,
            source_sha256,
            extracted_consts: extracted,
            archetype_id: "P6_TOXIC_DUST_LIQUIDATION_SKEW".to_string(),
            bound_target,
            source_path: src_path.display().to_string(),
        };
    }

    // 2e. P8 Multi-Pool Flash Swap Conservation & 2-Hop Fee-Rounding Violation
    let has_multipool_flash_ops = (fn_lc.contains("swap") || body_lc.contains("swap"))
        && (body_lc.contains("fee") || body_lc.contains("amount_out"))
        && (body_lc.contains("pool") || body_lc.contains("balance"))
        && (body.contains('+') && body.contains('-'));
    if has_multipool_flash_ops && !body_lc.contains("mul_div") {
        let fee_bps = consts
            .iter()
            .copied()
            .find(|&c| (1..=1_000).contains(&c))
            .unwrap_or(30);
        let rounds_up =
            body_lc.contains("ceil") || body_lc.contains("round_up") || body_lc.contains("- 1");
        let min_bal = if mutation_gen > 0 {
            (1_000u64 / (mutation_gen as u64 + 1)).max(100)
        } else {
            1_000
        };
        let max_bal = if mutation_gen > 0 {
            (1_000_000_000_000_000_000u64 >> mutation_gen.min(12)).max(min_bal)
        } else {
            1_000_000_000_000_000_000u64
        };
        let mut extracted = vec![
            format!("fee_bps={}", fee_bps),
            format!("rounds_up={}", rounds_up),
            format!("min_bal={}", min_bal),
        ];
        append_mutation_meta(&mut extracted);
        let fee1_expr = if rounds_up {
            format!("(bvudiv (bvadd (bvmul bal_in (_ bv{fee_bps} 256)) (_ bv9999 256)) (_ bv10000 256))")
        } else {
            format!("(bvudiv (bvmul bal_in (_ bv{fee_bps} 256)) (_ bv10000 256))")
        };
        let fee2_expr = if rounds_up {
            format!("(bvudiv (bvadd (bvmul hop1_out (_ bv{fee_bps} 256)) (_ bv9999 256)) (_ bv10000 256))")
        } else {
            format!("(bvudiv (bvmul hop1_out (_ bv{fee_bps} 256)) (_ bv10000 256))")
        };
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=P8_MULTIPOOL_FLASH_CONSERVATION\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             {mutation_header}\
             (set-logic QF_BV)\n\
             (declare-const bal_in (_ BitVec 256))\n\
             (declare-const fee1 (_ BitVec 256))\n\
             (declare-const hop1_out (_ BitVec 256))\n\
             (declare-const fee2 (_ BitVec 256))\n\
             (declare-const bal_out (_ BitVec 256))\n\
             (declare-const post_val (_ BitVec 256))\n\
             (assert (bvuge bal_in (_ bv{min_bal} 256)))\n\
             (assert (bvule bal_in (_ bv{max_bal} 256)))\n\
             (assert (= fee1 {fee1_expr}))\n\
             (assert (= hop1_out (bvsub bal_in fee1)))\n\
             (assert (= fee2 {fee2_expr}))\n\
             (assert (= bal_out (bvsub hop1_out fee2)))\n\
             (assert (= post_val (bvadd fee1 fee2)))\n\
             ;; P8 Conservation / Zero-Fee Round-Trip Breach: 2-hop swap on >= {min_bal} collects 0 total fee OR leaks value\n\
             (assert (or (bvugt bal_out bal_in) (= post_val (_ bv0 256))))\n\
             (check-sat)\n\
             (get-model)\n",
            src_path.display()
        );
        return GroundedSmtPlan::Grounded {
            smt2,
            source_sha256,
            extracted_consts: extracted,
            archetype_id: "P8_MULTIPOOL_FLASH_CONSERVATION".to_string(),
            bound_target,
            source_path: src_path.display().to_string(),
        };
    }

    // 2f. M3 First-Depositor Share-Inflation (specific vault/share minting before generic M2 mul/div)
    let has_mul_div =
        (body.contains('*') || body_lc.contains("mul_div") || body_lc.contains("mul"))
            && (body.contains('/') || body_lc.contains("div"));
    let is_share_vault_mint = (body_lc.contains("share")
        || fn_lc.contains("share")
        || body_lc.contains("vault")
        || fn_lc.contains("deposit")
        || fn_lc.contains("mint_lp"))
        && (has_mul_div || body.contains('+') || body.contains('-'));
    if is_share_vault_mint {
        let has_virtual_offset = body_lc.contains("virtual")
            || body_lc.contains("offset")
            || body_lc.contains("dead_shares");
        let delta_s: u64 = if has_virtual_offset { 1_000 } else { 0 };
        let delta_a: u64 = if has_virtual_offset { 1 } else { 0 };
        let base_min_deposit = consts
            .iter()
            .copied()
            .find(|&c| (100..=1_000_000).contains(&c))
            .unwrap_or(1_000);
        let min_deposit = if mutation_gen > 0 {
            (base_min_deposit / (mutation_gen as u64 + 1)).max(10)
        } else {
            base_min_deposit
        };
        let min_assets = if mutation_gen > 0 {
            1u64.saturating_add((mutation_gen as u64) * 100)
        } else {
            1
        };
        let mut extracted = vec![
            format!("min_deposit={}", min_deposit),
            format!("virtual_delta_s={}", delta_s),
            format!("virtual_delta_a={}", delta_a),
        ];
        append_mutation_meta(&mut extracted);
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=M3_SHARE_INFLATION_FIRST_DEPOSITOR\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             {mutation_header}\
             (set-logic QF_BV)\n\
             (declare-const deposit_a (_ BitVec 256))\n\
             (declare-const total_shares_s (_ BitVec 256))\n\
             (declare-const total_assets_a (_ BitVec 256))\n\
             (declare-const direct_donation_d (_ BitVec 256))\n\
             (declare-const post_val (_ BitVec 256))\n\
             (assert (bvuge deposit_a (_ bv{min_deposit} 256)))\n\
             (assert (bvule deposit_a (_ bv1000000000000 256)))\n\
             (assert (bvuge total_shares_s (_ bv1 256)))\n\
             (assert (bvule total_shares_s (_ bv1000000000 256)))\n\
             (assert (bvuge total_assets_a (_ bv{min_assets} 256)))\n\
             (assert (bvule total_assets_a (_ bv1000000000000 256)))\n\
             (assert (bvule direct_donation_d (_ bv1000000000000000000 256)))\n\
             ;; Canonical M3 equation: s = floor(a * (S + delta_S) / (A + D + delta_A))\n\
             (assert (= post_val (bvudiv (bvmul deposit_a (bvadd total_shares_s (_ bv{delta_s} 256))) (bvadd (bvadd total_assets_a direct_donation_d) (_ bv{delta_a} 256)))))\n\
             ;; M3 First-Depositor Share-Inflation Breach: non-dust deposit mints 0 shares\n\
             (assert (= post_val (_ bv0 256)))\n\
             (check-sat)\n\
             (get-model)\n",
            src_path.display()
        );
        return GroundedSmtPlan::Grounded {
            smt2,
            source_sha256,
            extracted_consts: extracted,
            archetype_id: "M3_SHARE_INFLATION_FIRST_DEPOSITOR".to_string(),
            bound_target,
            source_path: src_path.display().to_string(),
        };
    }

    // 2g. P9 Move 2024 `public(package) entry` / `public(friend) entry` Visibility Trap
    //     (2026 Sui DeFi class: developers expect package-only visibility, but `entry` exposes
    //      the function directly to arbitrary external PTB callers without a capability guard.)
    let fn_header = extract_move_function_header(&full_src, target_function);
    let fn_header_lc = fn_header.to_ascii_lowercase();
    let sig_prefix = body.split('{').next().unwrap_or("");
    let sig_lc = sig_prefix.to_ascii_lowercase();
    let has_pkg_entry_trap = (fn_header_lc.contains("public(package)")
        || fn_header_lc.contains("public(friend)"))
        && fn_header_lc.contains("entry")
        && sig_lc.contains("&mut");
    if has_pkg_entry_trap {
        let has_cap_guard = sig_lc.contains("cap")
            || sig_lc.contains("admin")
            || sig_lc.contains("owner")
            || body_lc.contains("tx_context::sender")
            || body_lc.contains("ctx.sender()");
        let mut extracted = vec![
            "visibility=public(package)_entry".to_string(),
            format!("has_cap_guard={}", has_cap_guard),
        ];
        append_mutation_meta(&mut extracted);
        let mutated_caller_floor = if mutation_gen > 0 {
            format!(
                "(assert (bvuge caller_pkg_id (_ bv{} 256)))\n",
                1u64.saturating_add(mutation_gen as u64)
            )
        } else {
            String::new()
        };
        let cap_constraint = if has_cap_guard {
            "(assert (= caller_authorized (_ bv1 8)))\n"
        } else {
            ";; No explicit capability object or sender check in public(package) entry mutator\n\
             (assert (= caller_authorized (_ bv0 8)))\n"
        };
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=P9_PUBLIC_PACKAGE_ENTRY_VISIBILITY\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             {mutation_header}\
             (set-logic QF_BV)\n\
             (declare-const caller_pkg_id (_ BitVec 256))\n\
             (declare-const target_pkg_id (_ BitVec 256))\n\
             (declare-const entry_exposed (_ BitVec 8))\n\
             (declare-const caller_authorized (_ BitVec 8))\n\
             (declare-const post_val (_ BitVec 8))\n\
             (assert (= entry_exposed (_ bv1 8)))\n\
             {mutated_caller_floor}\
             (assert (not (= caller_pkg_id target_pkg_id)))\n\
             {cap_constraint}\
             (assert (= post_val (ite (and (= entry_exposed (_ bv1 8)) (= caller_authorized (_ bv0 8))) (_ bv1 8) (_ bv0 8))))\n\
             ;; Violation: external PTB caller reaches &mut state via public(package) entry without cap check\n\
             (assert (= post_val (_ bv1 8)))\n\
             (check-sat)\n\
             (get-model)\n",
            src_path.display()
        );
        return GroundedSmtPlan::Grounded {
            smt2,
            source_sha256,
            extracted_consts: extracted,
            archetype_id: "P9_PUBLIC_PACKAGE_ENTRY_VISIBILITY".to_string(),
            bound_target,
            source_path: src_path.display().to_string(),
        };
    }

    // 2h. P10 Pyth Pull-Oracle Arbitrary `PriceInfoObject` Feed-ID Spoofing or Generic `<T>` Pool Mismatch
    //     (2025-2026 Sui DeFi class: Nemo Protocol generic T pool mismatch & Pyth feed-ID spoofing.)
    let has_pyth_info =
        body_lc.contains("price_info_object") || body_lc.contains("priceinfoobject");
    let checks_feed_id = body_lc.contains("price_identifier")
        || body_lc.contains("get_price_identifier")
        || body_lc.contains("feed_id");
    let has_generic_pool_mut = sig_prefix.contains('<')
        && sig_prefix.contains('>')
        && sig_lc.contains("&mut")
        && (sig_lc.contains("pool")
            || sig_lc.contains("vault")
            || sig_lc.contains("market")
            || sig_lc.contains("reserve"))
        && (fn_lc.contains("borrow")
            || fn_lc.contains("withdraw")
            || fn_lc.contains("collateral")
            || fn_lc.contains("repay")
            || fn_lc.contains("redeem"));
    let checks_type_name = body_lc.contains("type_name::get")
        || body_lc.contains("type_name::with_defining_ids")
        || body_lc.contains("into_string")
        || body_lc.contains("assert_coin_type");
    if (has_pyth_info && !checks_feed_id)
        || (has_generic_pool_mut && !checks_type_name && !has_mul_div)
    {
        let mode = if has_pyth_info {
            "pyth_feed_id_unchecked"
        } else {
            "generic_type_pool_unchecked"
        };
        let mut extracted = vec![
            format!("binding_mode={}", mode),
            format!("checks_feed_id={}", checks_feed_id),
            format!("checks_type_name={}", checks_type_name),
        ];
        append_mutation_meta(&mut extracted);
        let expected_floor = 1u64.saturating_add(mutation_gen as u64);
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=P10_FEED_OR_GENERIC_TYPE_BINDING\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             {mutation_header}\
             (set-logic QF_BV)\n\
             (declare-const supplied_id (_ BitVec 256))\n\
             (declare-const expected_id (_ BitVec 256))\n\
             (declare-const post_val (_ BitVec 256))\n\
             (assert (bvuge expected_id (_ bv{expected_floor} 256)))\n\
             (assert (= post_val (bvxor supplied_id expected_id)))\n\
             ;; Violation: caller-supplied PriceInfoObject feed_id or generic <T> asset diverges from pool binding\n\
             (assert (not (= post_val (_ bv0 256))))\n\
             (check-sat)\n\
             (get-model)\n",
            src_path.display()
        );
        return GroundedSmtPlan::Grounded {
            smt2,
            source_sha256,
            extracted_consts: extracted,
            archetype_id: "P10_FEED_OR_GENERIC_TYPE_BINDING".to_string(),
            bound_target,
            source_path: src_path.display().to_string(),
        };
    }

    // 3. Generic Mul-Div / Fee Rounding Asymmetry fallback grounded in extracted constants (runs after specific P2/P5/P6/P8/M3/P9/P10)
    if has_mul_div {
        let denom = consts
            .iter()
            .copied()
            .find(|&c| {
                matches!(
                    c,
                    100 | 1_000 | 10_000 | 100_000 | 1_000_000 | 1_000_000_000
                )
            })
            .unwrap_or(10_000);
        let fee_or_rate = consts
            .iter()
            .copied()
            .find(|&c| c > 0 && c < denom)
            .unwrap_or(30);
        let rounds_up = body.contains("+ ")
            && (body_lc.contains("- 1")
                || body_lc.contains("div_round_up")
                || body_lc.contains("ceil"));
        // Avoid trivial `amount_in = 1` false positives: enforce extracted non-dust `min_lot`
        // (default 1000 when no explicit non-zero minimum lot constant appears in source).
        let has_min_guard = body_lc.contains("min_size")
            || body_lc.contains("min_amount")
            || body_lc.contains("min_lot")
            || body_lc.contains("dust");
        let base_min_lot = if has_min_guard {
            consts
                .iter()
                .copied()
                .find(|&c| c >= 100 && c != denom && c != fee_or_rate)
                .unwrap_or(1_000)
        } else {
            1_000
        };
        let min_lot = if mutation_gen > 0 {
            (base_min_lot / (mutation_gen as u64 + 1)).max(1)
        } else {
            base_min_lot
        };
        let max_amount_in = if mutation_gen > 0 {
            (1_000_000_000_000_000_000u64 >> mutation_gen.min(12)).max(min_lot)
        } else {
            1_000_000_000_000_000_000u64
        };
        let mut extracted = vec![
            format!("denom={}", denom),
            format!("rate={}", fee_or_rate),
            format!("rounds_up={}", rounds_up),
            format!("min_lot={}", min_lot),
        ];
        append_mutation_meta(&mut extracted);
        let fee_expr = if rounds_up {
            format!(
                "(bvudiv (bvadd (bvmul amount_in (_ bv{fee_or_rate} 256)) (_ bv{} 256)) (_ bv{denom} 256))",
                denom - 1
            )
        } else {
            format!("(bvudiv (bvmul amount_in (_ bv{fee_or_rate} 256)) (_ bv{denom} 256))")
        };
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=M2_MUL_DIV_ROUNDING_FEE_ASYMMETRY\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             {mutation_header}\
             (set-logic QF_BV)\n\
             (declare-const amount_in (_ BitVec 256))\n\
             (declare-const fee_charged (_ BitVec 256))\n\
             (declare-const post_val (_ BitVec 256))\n\
             (assert (bvuge amount_in (_ bv{min_lot} 256)))\n\
             (assert (bvule amount_in (_ bv{max_amount_in} 256)))\n\
             (assert (= fee_charged {fee_expr}))\n\
             (assert (= post_val (bvsub amount_in fee_charged)))\n\
             ;; Non-dust M2 violation: fee truncates to 0 even for amount_in >= min_lot ({min_lot})\n\
             (assert (= fee_charged (_ bv0 256)))\n\
             (check-sat)\n\
             (get-model)\n",
            src_path.display()
        );
        return GroundedSmtPlan::Grounded {
            smt2,
            source_sha256,
            extracted_consts: extracted,
            archetype_id: "M2_MUL_DIV_ROUNDING_FEE_ASYMMETRY".to_string(),
            bound_target,
            source_path: src_path.display().to_string(),
        };
    }

    // 4. General M3 Share/Reserve Conservation arithmetic (+ / -) fallback grounded in docs/64 Â§4.1
    let has_conservation_arith = (body.contains('+') || body.contains('-'))
        && (body_lc.contains("balance")
            || body_lc.contains("reserve")
            || body_lc.contains("debt")
            || body_lc.contains("share")
            || body_lc.contains("liquidity")
            || body_lc.contains("amount"));
    if has_conservation_arith {
        let has_virtual_offset = body_lc.contains("virtual")
            || body_lc.contains("offset")
            || body_lc.contains("dead_shares");
        let delta_s: u64 = if has_virtual_offset { 1_000 } else { 0 };
        let delta_a: u64 = if has_virtual_offset { 1 } else { 0 };
        let base_min_deposit = consts
            .iter()
            .copied()
            .find(|&c| (100..=1_000_000).contains(&c))
            .unwrap_or(1_000);
        let min_deposit = if mutation_gen > 0 {
            (base_min_deposit / (mutation_gen as u64 + 1)).max(10)
        } else {
            base_min_deposit
        };
        let min_assets = if mutation_gen > 0 {
            1u64.saturating_add((mutation_gen as u64) * 100)
        } else {
            1
        };
        let mut extracted = vec![
            format!("min_deposit={}", min_deposit),
            format!("virtual_delta_s={}", delta_s),
            format!("virtual_delta_a={}", delta_a),
        ];
        append_mutation_meta(&mut extracted);
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=M3_SHARE_INFLATION_FIRST_DEPOSITOR\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             {mutation_header}\
             (set-logic QF_BV)\n\
             (declare-const deposit_a (_ BitVec 256))\n\
             (declare-const total_shares_s (_ BitVec 256))\n\
             (declare-const total_assets_a (_ BitVec 256))\n\
             (declare-const direct_donation_d (_ BitVec 256))\n\
             (declare-const post_val (_ BitVec 256))\n\
             (assert (bvuge deposit_a (_ bv{min_deposit} 256)))\n\
             (assert (bvule deposit_a (_ bv1000000000000 256)))\n\
             (assert (bvuge total_shares_s (_ bv1 256)))\n\
             (assert (bvule total_shares_s (_ bv1000000000 256)))\n\
             (assert (bvuge total_assets_a (_ bv{min_assets} 256)))\n\
             (assert (bvule total_assets_a (_ bv1000000000000 256)))\n\
             (assert (bvule direct_donation_d (_ bv1000000000000000000 256)))\n\
             ;; Canonical M3 equation: s = floor(a * (S + delta_S) / (A + D + delta_A))\n\
             (assert (= post_val (bvudiv (bvmul deposit_a (bvadd total_shares_s (_ bv{delta_s} 256))) (bvadd (bvadd total_assets_a direct_donation_d) (_ bv{delta_a} 256)))))\n\
             ;; M3 First-Depositor Share-Inflation Breach: non-dust deposit mints 0 shares\n\
             (assert (= post_val (_ bv0 256)))\n\
             (check-sat)\n\
             (get-model)\n",
            src_path.display()
        );
        return GroundedSmtPlan::Grounded {
            smt2,
            source_sha256,
            extracted_consts: extracted,
            archetype_id: "M3_SHARE_INFLATION_FIRST_DEPOSITOR".to_string(),
            bound_target,
            source_path: src_path.display().to_string(),
        };
    }

    // 5. P4 Version Skew & Missing Version Check on shared object mutation
    let has_version_skew_ops = (body_lc.contains("version")
        || body_lc.contains("upgrade")
        || kuzu_hints.iter().any(|h| h.contains("W2")))
        && (body_lc.contains("&mut")
            || body_lc.contains("pool")
            || body_lc.contains("market")
            || body_lc.contains("vault"));
    if has_version_skew_ops {
        let has_version_assert =
            body_lc.contains("assert_version") || body_lc.contains("check_version");
        let base_pkg_ver = consts.first().copied().unwrap_or(2).max(2);
        let pkg_ver = if mutation_gen > 0 {
            base_pkg_ver.saturating_add(mutation_gen as u64)
        } else {
            base_pkg_ver
        };
        let mut extracted = vec![
            format!("has_version_assert={}", has_version_assert),
            format!("pkg_ver={}", pkg_ver),
        ];
        append_mutation_meta(&mut extracted);
        let ver_guard = if has_version_assert {
            "(assert (= obj_ver pkg_ver))\n"
        } else {
            ";; Missing assert_version / check_version guard in source body\n"
        };
        let bv256_ver_clause = if mutation_gen > 0 {
            "(declare-const version_skew_256 (_ BitVec 256))\n\
             (assert (= version_skew_256 ((_ zero_extend 192) post_val)))\n\
             (assert (bvugt version_skew_256 (_ bv0 256)))\n"
        } else {
            ""
        };
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=P4_VERSION_SKEW_MISSING_GUARD\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             {mutation_header}\
             (set-logic QF_BV)\n\
             (declare-const obj_ver (_ BitVec 64))\n\
             (declare-const pkg_ver (_ BitVec 64))\n\
             (declare-const post_val (_ BitVec 64))\n\
             (assert (= pkg_ver (_ bv{pkg_ver} 64)))\n\
             (assert (bvugt obj_ver (_ bv0 64)))\n\
             (assert (= post_val (ite (bvuge pkg_ver obj_ver) (bvsub pkg_ver obj_ver) (bvsub obj_ver pkg_ver))))\n\
             {ver_guard}\
             (assert (not (= obj_ver pkg_ver)))\n\
             {bv256_ver_clause}\
             (check-sat)\n\
             (get-model)\n",
            src_path.display()
        );
        return GroundedSmtPlan::Grounded {
            smt2,
            source_sha256,
            extracted_consts: extracted,
            archetype_id: "P4_VERSION_SKEW_MISSING_GUARD".to_string(),
            bound_target,
            source_path: src_path.display().to_string(),
        };
    }

    GroundedSmtPlan::NotApplicable {
        reason: format!(
            "Target {}::{} in '{}' has no extractable arithmetic/invariant transition for SMT2",
            target_module,
            target_function,
            src_path.display()
        ),
    }
}

/// Enriched domain catalog entry pairing `shadow_domain::DomainPatternEntry` with
/// target-binding metadata from `data/knowledge/advanced_domain_catalog.json`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DomainPatternMetadata {
    pub entry: DomainPatternEntry,
    pub protocols: Vec<String>,
    pub entry_protocol: String,
    pub module_name: String,
    pub function_name: String,
    pub causal_chain_mapping: String,
    pub ucb1_bandit_arm: String,
    pub oracle_feed: String,
    #[serde(default)]
    pub formal_invariant_spec: String,
    #[serde(default)]
    pub detection_heuristic: String,
    #[serde(default)]
    pub actual_code_truth: String,
    #[serde(default)]
    pub move_defect_class: String,
    #[serde(default)]
    pub touch_channel: String,
    #[serde(default)]
    pub is_placeholder_stub: bool,
}

/// Group 1 Move vulnerability record loaded read-only from
/// `data/cloud_results_backup/bigquery/domain_group1_move_findings.json` (`1,188` records).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Group1MoveFindingRecord {
    pub finding_id: String,
    pub pattern_code: String,
    pub protocol_name: String,
    pub module_name: String,
    pub function_name: String,
    pub move_defect_class: String,
    pub touch_channel: String,
    pub severity: String,
    pub formal_invariant: String,
    pub source_archive: String,
}

/// Group 2 executable `PropertySpec` template loaded read-only from
/// `data/cloud_results_backup/bigquery/property_spec_templates.json` (`20` templates `CAP-01..INV-20`).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PropertySpecTemplateRecord {
    pub template_id: String,
    pub property_id: String,
    pub template_name: String,
    pub move_defect_class: String,
    pub touch_channel: String,
    pub transition_scope: String,
    pub canonical_target_fn: String,
    pub intent: String,
    pub artifact1_belobog_oracle: String,
    pub artifact2_sui_prover_ext_spec: String,
    pub artifact3_move_regression_test: String,
    pub artifact4_parallax_replay_rpc: String,
    pub compiler_status: String,
}

/// Group 3 vulnerable-vs-patched ground-truth calibration pair loaded read-only from
/// `data/cloud_results_backup/bigquery/domain_group3_calibration_pairs.json` (`16` pairs `CALIB-01..16`).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CalibrationPairRecord {
    pub calibration_id: String,
    pub pattern_code: String,
    pub template_id: String,
    pub protocol_name: String,
    pub vuln_package_digest: String,
    pub patched_package_digest: String,
    pub vuln_reproduced_positive: bool,
    pub patched_false_positive_count: u64,
    pub verification_backends: String,
}

/// Real 3-tier focused mission record (`96 Tier 1 + 300 Tier 2 + 400 Tier 3 = 796`)
/// loaded read-only from `shadow_asi_arch__combinatorics_multi_defect_matrix.json` / `triplet_4d_missions.json`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TripletMission796Record {
    pub combo_id: String,
    pub tier: String,
    pub shared_channel: String,
    pub producer_class: String,
    pub propagator_class: String,
    pub monetizer_class: String,
    pub target_protocols: String,
    pub linked_pattern_code: String,
    pub linked_template_id: String,
    pub recommended_frameworks: String,
    pub bounty_quality_score: f64,
}

/// Local read-only record loaded from `data/knowledge/seed/*.json` (preserves pending/cloud flags).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct KnowledgeSeedRecord {
    pub id: String,
    pub kind: String,
    pub title: String,
    pub summary: String,
    pub domains: Vec<String>,
    pub defensive_guidance: String,
}

/// Summary record loaded read-only from `data/knowledge/domain_sources/*.json`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DomainSourceSummary {
    pub file_name: String,
    pub source_name: String,
    pub item_count: usize,
    pub keywords: Vec<String>,
}

/// Cross-protocol coupling specification loaded from `codex_model_router_8_couplings_specs.json`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CouplingSpecRecord {
    pub coupling_id: String,
    pub coupling_name: String,
    pub protocols: Vec<String>,
    pub defect_triplet: String,
    pub channels: Vec<String>,
    pub target_module_fn: String,
    pub intent: String,
    pub preconditions: Vec<String>,
    pub observation: String,
}

/// Graphnosis `.gai` security property linked to functions and confirmed assertions.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GraphnosisPropertyRecord {
    pub property_node_id: String,
    pub label: String,
    pub protocol_name: String,
    pub channel: String,
    pub linked_functions: Vec<String>,
    pub assertion_rules: Vec<String>,
}

/// Verification-knowledge rule loaded from `data/knowledge_stores/verifikationswissen/*.json`.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct VerificationKnowledgeRecord {
    pub record_id: String,
    pub title: String,
    pub domains: Vec<String>,
    pub defensive_guidance: String,
}

/// Aggregated match result returned by `DomainKnowledgeIndex::match_for_target`.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct DomainMatchSummary {
    pub matched_pattern_ids: Vec<String>,
    pub matched_seed_ids: Vec<String>,
    pub matched_source_names: Vec<String>,
    pub matched_coupling_ids: Vec<String>,
    pub matched_coupling_partners: Vec<String>,
    pub matched_graphnosis_props: Vec<String>,
    #[serde(default)]
    pub matched_verification_rule_ids: Vec<String>,
    #[serde(default)]
    pub matched_template_ids: Vec<String>,
    #[serde(default)]
    pub matched_template_intents: Vec<String>,
    #[serde(default)]
    pub matched_calibration_ids: Vec<String>,
    #[serde(default)]
    pub matched_796_combo_ids: Vec<String>,
    #[serde(default)]
    pub matched_group1_count: usize,
    #[serde(default)]
    pub kuzu_mapped_templates: Vec<String>,
    pub best_formal_invariant: Option<String>,
    pub best_archetype_override: Option<String>,
    pub recommended_bandit_arm: Option<String>,
    pub score_bonus: f64,
}

/// Canonical read-only domain knowledge index loaded from `shadow_domain` (`crates/domain`),
/// 3-Group datasets (`1,188` Group 1 findings, `20` Group 2 PropertySpec templates, `16` Group 3
/// calibration pairs), `796` 3-Tier missions, `167` clean Move/Sui advisories, all 5 local
/// `data/knowledge_stores/*`, `data/knowledge/{advanced_domain_catalog.json, seed/*.json,
/// domain_sources/*.json, codex_model_router_8_couplings_specs.json}`, and `data/memory/graphnosis.gai`.
#[derive(Debug, Clone, Default)]
pub struct DomainKnowledgeIndex {
    pub catalog_patterns: Vec<DomainPatternMetadata>,
    pub defect_classes: Vec<DefectClassDescriptor>,
    pub canonical_protocols: Vec<ProtocolDescriptor>,
    pub seed_records: Vec<KnowledgeSeedRecord>,
    pub domain_sources: Vec<DomainSourceSummary>,
    pub couplings: Vec<CouplingSpecRecord>,
    pub graphnosis_properties: Vec<GraphnosisPropertyRecord>,
    pub graphnosis_nodes_count: usize,
    pub graphnosis_edges_count: usize,
    pub graphnosis_assertions_count: usize,
    pub group1_findings: Vec<Group1MoveFindingRecord>,
    pub group2_templates: Vec<PropertySpecTemplateRecord>,
    pub group3_calibration_pairs: Vec<CalibrationPairRecord>,
    pub triplet_missions_796: Vec<TripletMission796Record>,
    pub clean_move_advisories_count: usize,
    pub loaded_knowledge_stores: Vec<String>,
    pub verification_rules: Vec<VerificationKnowledgeRecord>,
    pub knowledge_store_record_counts: HashMap<String, usize>,
}

fn normalize_protocol_key(raw: &str) -> String {
    let lc = raw.trim().to_ascii_lowercase();
    let stripped: String = lc.chars().filter(|c| c.is_ascii_alphanumeric()).collect();
    if stripped.contains("cetus") {
        "cetus".to_string()
    } else if stripped.contains("navi") {
        "navi".to_string()
    } else if stripped.contains("deepbook") {
        "deepbook".to_string()
    } else if stripped.contains("suilend") {
        "suilend".to_string()
    } else if stripped.contains("scallop") {
        "scallop".to_string()
    } else if stripped.contains("bucket") {
        "bucket".to_string()
    } else if stripped.contains("aftermath") {
        "aftermath".to_string()
    } else if stripped.contains("turbos") {
        "turbos".to_string()
    } else if stripped.contains("typus") {
        "typus".to_string()
    } else if stripped.contains("kriya") {
        "kriya".to_string()
    } else if stripped.contains("volo") {
        "volo".to_string()
    } else if stripped.contains("haedal") {
        "haedal".to_string()
    } else if stripped.contains("bluefin") {
        "bluefin".to_string()
    } else if stripped.contains("nemo") {
        "nemo".to_string()
    } else if stripped.contains("pyth") {
        "pyth".to_string()
    } else if stripped.contains("supra") {
        "supra".to_string()
    } else if stripped.contains("switchboard") {
        "switchboard".to_string()
    } else if stripped.contains("xoracle") {
        "x_oracle".to_string()
    } else if stripped.contains("wormhole") {
        "wormhole".to_string()
    } else {
        stripped
    }
}

fn extract_str_array(val: &serde_json::Value, key: &str) -> Vec<String> {
    val.get(key)
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|x| x.as_str().map(|s| s.trim().to_string()))
                .filter(|s| !s.is_empty())
                .collect()
        })
        .unwrap_or_default()
}

fn collect_keywords_from_json(val: &serde_json::Value, out: &mut HashSet<String>, depth: usize) {
    if depth > 4 || out.len() >= 120 {
        return;
    }
    match val {
        serde_json::Value::String(s) => {
            for tok in s.split(|c: char| !c.is_ascii_alphanumeric() && c != '_') {
                let tl = tok.trim().to_ascii_lowercase();
                if tl.len() >= 4
                    && !matches!(
                        tl.as_str(),
                        "http"
                            | "https"
                            | "true"
                            | "false"
                            | "null"
                            | "with"
                            | "from"
                            | "that"
                            | "this"
                            | "move"
                            | "json"
                    )
                {
                    out.insert(tl);
                    if out.len() >= 120 {
                        return;
                    }
                }
            }
        }
        serde_json::Value::Array(arr) => {
            for item in arr.iter().take(40) {
                collect_keywords_from_json(item, out, depth + 1);
            }
        }
        serde_json::Value::Object(map) => {
            for (k, v) in map {
                if matches!(
                    k.as_str(),
                    "protocol"
                        | "protocols"
                        | "target_protocol"
                        | "focus_protocols"
                        | "defect_class"
                        | "category"
                        | "title"
                        | "id"
                        | "cluster_id"
                        | "mwc_id"
                        | "mwc_mapping"
                        | "focus_domains"
                        | "focus_areas"
                        | "calibration_benchmark_clusters"
                        | "weaknesses"
                        | "protocol_audit_corpus"
                        | "verification_checklists"
                        | "curated_patterns"
                        | "records"
                ) {
                    collect_keywords_from_json(v, out, depth + 1);
                }
            }
        }
        _ => {}
    }
}

impl DomainKnowledgeIndex {
    /// Resolves the Shadow1 workspace root containing `data/knowledge` (supports repo root,
    /// `SHADOW_REPO_ROOT`/`SHADOW_DATA_ROOT`, canonical `/srv/shadow/prod/repo`, and
    /// `rust_controller/` test execution dirs).
    pub fn resolve_workspace_root(hint: &Path) -> PathBuf {
        let mut candidates = vec![hint.to_path_buf()];
        if let Some(parent) = hint.parent() {
            candidates.push(parent.to_path_buf());
        }
        for env_key in ["SHADOW_REPO_ROOT", "SHADOW_DATA_ROOT"] {
            if let Ok(val) = std::env::var(env_key) {
                let p = PathBuf::from(val.trim());
                if !val.trim().is_empty() {
                    candidates.push(p.clone());
                    if let Some(parent) = p.parent() {
                        candidates.push(parent.to_path_buf());
                    }
                }
            }
        }
        let resolved_data = crate::storage_router::resolve_data_root();
        if let Some(parent) = resolved_data.parent() {
            candidates.push(parent.to_path_buf());
        }
        candidates.push(resolved_data);
        candidates.push(PathBuf::from("."));
        candidates.push(PathBuf::from(".."));
        candidates.push(PathBuf::from("/srv/shadow/prod/repo"));
        candidates.push(PathBuf::from("/srv/shadow/prod"));
        candidates.push(PathBuf::from("/srv/shadow/ref"));
        for c in &candidates {
            let has_k = c.join("data").join("knowledge").is_dir() || c.join("knowledge").is_dir();
            let has_bq = c
                .join("data")
                .join("cloud_results_backup")
                .join("bigquery")
                .join("domain_group1_move_findings.json")
                .is_file()
                || c.join("cloud_results_backup")
                    .join("bigquery")
                    .join("domain_group1_move_findings.json")
                    .is_file();
            if has_k && has_bq {
                return c.clone();
            }
        }
        for c in candidates {
            if c.join("data").join("knowledge").is_dir() || c.join("knowledge").is_dir() {
                return c;
            }
        }
        hint.to_path_buf()
    }

    /// Loads the complete read-only domain knowledge index using `shadow_domain` (`crates/domain`)
    /// plus local `data/knowledge/{seed,domain_sources,codex_model_router_8_couplings_specs.json}`
    /// and `data/memory/graphnosis.gai`. Never mutates files on disk.
    pub fn load_from_root(root: &Path) -> Self {
        let mut idx = Self {
            catalog_patterns: Vec::new(),
            defect_classes: canonical_30_defect_classes(),
            canonical_protocols: canonical_14_protocols(),
            seed_records: Vec::new(),
            domain_sources: Vec::new(),
            couplings: Vec::new(),
            graphnosis_properties: Vec::new(),
            graphnosis_nodes_count: 0,
            graphnosis_edges_count: 0,
            graphnosis_assertions_count: 0,
            group1_findings: Vec::new(),
            group2_templates: Vec::new(),
            group3_calibration_pairs: Vec::new(),
            triplet_missions_796: Vec::new(),
            clean_move_advisories_count: 0,
            loaded_knowledge_stores: Vec::new(),
            verification_rules: Vec::new(),
            knowledge_store_record_counts: HashMap::new(),
        };

        let data_base = if root.join("data").join("knowledge").is_dir() {
            root.join("data")
        } else if root.join("knowledge").is_dir() {
            root.to_path_buf()
        } else {
            root.join("data")
        };
        let knowledge_dir = data_base.join("knowledge");

        // 1. Load canonical 94-pattern catalog via `crates/domain::load_domain_catalog_from_path`
        //    and enrich with protocol/module/function/causal metadata from the same JSON.
        let catalog_path = knowledge_dir.join("advanced_domain_catalog.json");
        if catalog_path.is_file() {
            if let Ok(base_entries) = load_domain_catalog_from_path(&catalog_path) {
                let raw_map: HashMap<String, serde_json::Value> =
                    std::fs::read_to_string(&catalog_path)
                        .ok()
                        .and_then(|txt| serde_json::from_str::<serde_json::Value>(&txt).ok())
                        .and_then(|v| v.get("patterns").and_then(|p| p.as_array()).cloned())
                        .map(|arr| {
                            arr.into_iter()
                                .filter_map(|item| {
                                    let pid = item
                                        .get("pattern_id")
                                        .and_then(|x| x.as_str())
                                        .map(|s| s.to_string())?;
                                    Some((pid, item))
                                })
                                .collect()
                        })
                        .unwrap_or_default();

                for entry in base_entries {
                    let meta = raw_map.get(&entry.pattern_id);
                    let protocols = meta
                        .map(|m| extract_str_array(m, "protocols"))
                        .unwrap_or_default();
                    let entry_protocol = meta
                        .and_then(|m| m.get("entry_protocol"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .trim()
                        .to_string();
                    let module_name = meta
                        .and_then(|m| m.get("module_name"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .trim()
                        .to_string();
                    let function_name = meta
                        .and_then(|m| m.get("function_name"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .trim()
                        .to_string();
                    let causal_chain_mapping = meta
                        .and_then(|m| m.get("causal_chain_mapping"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .trim()
                        .to_string();
                    let ucb1_bandit_arm = meta
                        .and_then(|m| m.get("ucb1_bandit_arm"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .trim()
                        .to_string();
                    let oracle_feed = meta
                        .and_then(|m| m.get("oracle_feed"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .trim()
                        .to_string();

                    let formal_invariant_spec = meta
                        .and_then(|m| {
                            m.get("formal_invariant_spec")
                                .or_else(|| m.get("formal_invariant"))
                        })
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .trim()
                        .to_string();
                    let detection_heuristic = meta
                        .and_then(|m| m.get("detection_heuristic"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .trim()
                        .to_string();
                    let actual_code_truth = meta
                        .and_then(|m| m.get("actual_code_truth"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .trim()
                        .to_string();
                    let move_defect_class = meta
                        .and_then(|m| m.get("move_defect_class").or_else(|| m.get("defect_class")))
                        .and_then(|v| v.as_str())
                        .unwrap_or(&entry.category)
                        .trim()
                        .to_string();
                    let touch_channel = meta
                        .and_then(|m| m.get("touch_channel").or_else(|| m.get("channel")))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .trim()
                        .to_string();
                    let is_placeholder_stub = entry.pattern_id.starts_with("DOM-INV-DOMAIN-")
                        || module_name.eq_ignore_ascii_case("formal_invariants")
                        || entry.formal_invariant.trim() == "assert!(invariant_holds, 0);"
                        || entry.category.eq_ignore_ascii_case("ARIT");

                    idx.catalog_patterns.push(DomainPatternMetadata {
                        entry,
                        protocols,
                        entry_protocol,
                        module_name,
                        function_name,
                        causal_chain_mapping,
                        ucb1_bandit_arm,
                        oracle_feed,
                        formal_invariant_spec,
                        detection_heuristic,
                        actual_code_truth,
                        move_defect_class,
                        touch_channel,
                        is_placeholder_stub,
                    });
                }
            }
        }

        // 2. Load local read-only seed JSONs (`data/knowledge/seed/*.json`, strictly local;
        //    never modifies `review.status` or `approved_for_cloud`).
        let seed_dir = knowledge_dir.join("seed");
        if seed_dir.is_dir() {
            if let Ok(entries) = std::fs::read_dir(&seed_dir) {
                let mut paths: Vec<PathBuf> = entries
                    .flatten()
                    .map(|e| e.path())
                    .filter(|p| {
                        p.is_file() && p.extension().and_then(|e| e.to_str()) == Some("json")
                    })
                    .collect();
                paths.sort();
                for p in paths {
                    if let Ok(txt) = std::fs::read_to_string(&p) {
                        if let Ok(val) = serde_json::from_str::<serde_json::Value>(&txt) {
                            let id = val
                                .get("id")
                                .or_else(|| val.get("record_id"))
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string();
                            if !id.is_empty() {
                                idx.seed_records.push(KnowledgeSeedRecord {
                                    id,
                                    kind: val
                                        .get("kind")
                                        .and_then(|v| v.as_str())
                                        .unwrap_or("invariant")
                                        .to_string(),
                                    title: val
                                        .get("title")
                                        .and_then(|v| v.as_str())
                                        .unwrap_or("")
                                        .to_string(),
                                    summary: val
                                        .get("summary")
                                        .and_then(|v| v.as_str())
                                        .unwrap_or("")
                                        .to_string(),
                                    domains: extract_str_array(&val, "domains"),
                                    defensive_guidance: val
                                        .get("defensive_guidance")
                                        .and_then(|v| v.as_str())
                                        .unwrap_or("")
                                        .to_string(),
                                });
                            }
                        }
                    }
                }
            }
        }

        // 3. Load all domain source benchmarks/checklists (`data/knowledge/domain_sources/*.json`).
        let sources_dir = knowledge_dir.join("domain_sources");
        if sources_dir.is_dir() {
            if let Ok(entries) = std::fs::read_dir(&sources_dir) {
                let mut paths: Vec<PathBuf> = entries
                    .flatten()
                    .map(|e| e.path())
                    .filter(|p| {
                        p.is_file() && p.extension().and_then(|e| e.to_str()) == Some("json")
                    })
                    .collect();
                paths.sort();
                for p in paths {
                    let fname = p
                        .file_name()
                        .and_then(|n| n.to_str())
                        .unwrap_or("")
                        .to_string();
                    if let Ok(txt) = std::fs::read_to_string(&p) {
                        if let Ok(val) = serde_json::from_str::<serde_json::Value>(&txt) {
                            let source_name = val
                                .get("source_name")
                                .or_else(|| val.get("taxonomy_name"))
                                .or_else(|| val.get("incident_title"))
                                .and_then(|v| v.as_str())
                                .unwrap_or(&fname)
                                .to_string();
                            let item_count = [
                                "calibration_benchmark_clusters",
                                "weaknesses",
                                "protocol_audit_corpus",
                                "verification_checklists",
                                "calibrated_prompt_templates",
                                "curated_patterns",
                                "records",
                            ]
                            .iter()
                            .filter_map(|k| val.get(*k).and_then(|a| a.as_array()).map(|a| a.len()))
                            .sum::<usize>()
                            .max(1);
                            let mut kw_set = HashSet::new();
                            collect_keywords_from_json(&val, &mut kw_set, 0);
                            let mut keywords: Vec<String> = kw_set.into_iter().collect();
                            keywords.sort();
                            idx.domain_sources.push(DomainSourceSummary {
                                file_name: fname,
                                source_name,
                                item_count,
                                keywords,
                            });
                        }
                    }
                }
            }
        }

        // 4. Load the 8 canonical cross-protocol couplings (`codex_model_router_8_couplings_specs.json`).
        let couplings_path = knowledge_dir.join("codex_model_router_8_couplings_specs.json");
        if couplings_path.is_file() {
            if let Ok(txt) = std::fs::read_to_string(&couplings_path) {
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(&txt) {
                    if let Some(arr) = val.get("couplings").and_then(|v| v.as_array()) {
                        for c in arr {
                            let coupling_id = c
                                .get("coupling_id")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string();
                            if coupling_id.is_empty() {
                                continue;
                            }
                            let pspec = c.get("property_spec");
                            idx.couplings.push(CouplingSpecRecord {
                                coupling_id,
                                coupling_name: c
                                    .get("coupling_name")
                                    .and_then(|v| v.as_str())
                                    .unwrap_or("")
                                    .to_string(),
                                protocols: extract_str_array(c, "protocols"),
                                defect_triplet: c
                                    .get("defect_triplet")
                                    .and_then(|v| v.as_str())
                                    .unwrap_or("")
                                    .to_string(),
                                channels: extract_str_array(c, "channels"),
                                target_module_fn: c
                                    .get("target_module_fn")
                                    .and_then(|v| v.as_str())
                                    .unwrap_or("")
                                    .to_string(),
                                intent: pspec
                                    .and_then(|p| p.get("intent"))
                                    .and_then(|v| v.as_str())
                                    .unwrap_or("")
                                    .to_string(),
                                preconditions: pspec
                                    .map(|p| extract_str_array(p, "preconditions"))
                                    .unwrap_or_default(),
                                observation: pspec
                                    .and_then(|p| p.get("observation"))
                                    .and_then(|v| v.as_str())
                                    .unwrap_or("")
                                    .to_string(),
                            });
                        }
                    }
                }
            }
        }

        // 5. Load Graphnosis `.gai` security property & assertion graph (`data/memory/graphnosis.gai` or /dev/shm/shadow_ipc/).
        let local_gai = data_base.join("memory").join("graphnosis.gai");
        let is_fixture_root =
            !root.join("Cargo.toml").is_file() && !root.join("rust_controller").is_dir();
        let graphnosis_path = if is_fixture_root && local_gai.is_file() {
            local_gai
        } else {
            let ipc_root = crate::kuzu_cache::resolve_shadow_ipc_root();
            let graphnosis_candidates = [
                ipc_root.join("graphnosis.gai"),
                std::path::PathBuf::from("/dev/shm/shadow_ipc/graphnosis.gai"),
                std::path::PathBuf::from("/dev/shm/shadow/graphnosis.gai"),
                local_gai.clone(),
            ];
            graphnosis_candidates
                .into_iter()
                .find(|p| p.is_file())
                .unwrap_or(local_gai)
        };
        if graphnosis_path.is_file() {
            if let Ok(txt) = std::fs::read_to_string(&graphnosis_path) {
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(&txt) {
                    let nodes_map = val.get("nodes").and_then(|v| v.as_object());
                    let edges_map = val.get("edges").and_then(|v| v.as_object());
                    let assertions_map = val.get("assertions").and_then(|v| v.as_object());
                    idx.graphnosis_nodes_count = nodes_map.map(|m| m.len()).unwrap_or(0);
                    idx.graphnosis_edges_count = edges_map.map(|m| m.len()).unwrap_or(0);
                    idx.graphnosis_assertions_count = assertions_map.map(|m| m.len()).unwrap_or(0);

                    let mut fn_labels_by_id: HashMap<String, String> = HashMap::new();
                    let mut prop_records: HashMap<String, GraphnosisPropertyRecord> =
                        HashMap::new();
                    if let Some(nodes) = nodes_map {
                        for (nid, nval) in nodes {
                            let kind = nval.get("kind").and_then(|v| v.as_str()).unwrap_or("");
                            let label = nval
                                .get("label")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .to_string();
                            if kind == "Function" {
                                fn_labels_by_id.insert(nid.clone(), label);
                            } else if kind == "SecurityProperty" || nid.starts_with("DG_PROP_") {
                                let props = nval.get("properties");
                                let protocol_name = props
                                    .and_then(|p| p.get("protocol_name"))
                                    .and_then(|v| v.as_str())
                                    .unwrap_or("")
                                    .to_string();
                                let channel = props
                                    .and_then(|p| p.get("channel"))
                                    .and_then(|v| v.as_str())
                                    .unwrap_or("")
                                    .to_string();
                                prop_records.insert(
                                    nid.clone(),
                                    GraphnosisPropertyRecord {
                                        property_node_id: nid.clone(),
                                        label,
                                        protocol_name,
                                        channel,
                                        linked_functions: Vec::new(),
                                        assertion_rules: Vec::new(),
                                    },
                                );
                            }
                        }
                    }
                    if let Some(edges) = edges_map {
                        for eval in edges.values() {
                            let src = eval.get("source_id").and_then(|v| v.as_str()).unwrap_or("");
                            let dst = eval.get("target_id").and_then(|v| v.as_str()).unwrap_or("");
                            if let Some(rec) = prop_records.get_mut(src) {
                                let fn_label = fn_labels_by_id
                                    .get(dst)
                                    .cloned()
                                    .unwrap_or_else(|| dst.to_string());
                                if !fn_label.is_empty() && !rec.linked_functions.contains(&fn_label)
                                {
                                    rec.linked_functions.push(fn_label);
                                }
                            }
                        }
                    }
                    if let Some(assertions) = assertions_map {
                        for aval in assertions.values() {
                            // Only confirmed assertions supply rules; structural edges are independent.
                            if aval.get("status").and_then(|v| v.as_str()) != Some("CONFIRMED") {
                                continue;
                            }
                            let subj = aval
                                .get("subject_node_id")
                                .and_then(|v| v.as_str())
                                .unwrap_or("");
                            let rule = aval
                                .get("invariant_rule")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim();
                            if let Some(rec) = prop_records.get_mut(subj) {
                                if !rule.is_empty()
                                    && !rec.assertion_rules.iter().any(|r| r == rule)
                                {
                                    rec.assertion_rules.push(rule.to_string());
                                }
                            }
                        }
                    }
                    let mut list: Vec<GraphnosisPropertyRecord> =
                        prop_records.into_values().collect();
                    list.sort_by(|a, b| a.property_node_id.cmp(&b.property_node_id));
                    idx.graphnosis_properties = list;
                }
            }
        }

        let bq_backup_dir = {
            let mut bq_candidates = vec![
                data_base.join("cloud_results_backup").join("bigquery"),
                root.join("data")
                    .join("cloud_results_backup")
                    .join("bigquery"),
                root.join("cloud_results_backup").join("bigquery"),
            ];
            if let Ok(dr) = std::env::var("SHADOW_DATA_ROOT") {
                let p = PathBuf::from(dr.trim());
                if !dr.trim().is_empty() {
                    bq_candidates.push(p.join("cloud_results_backup").join("bigquery"));
                    bq_candidates
                        .push(p.join("data").join("cloud_results_backup").join("bigquery"));
                }
            }
            let resolved_root = crate::storage_router::resolve_data_root();
            bq_candidates.push(resolved_root.join("cloud_results_backup").join("bigquery"));
            bq_candidates.push(PathBuf::from(
                "/srv/shadow/prod/data/cloud_results_backup/bigquery",
            ));
            bq_candidates.push(PathBuf::from(
                "/srv/shadow/ref/cloud_results_backup/bigquery",
            ));
            bq_candidates.push(PathBuf::from(
                "/srv/shadow/prod/data/cloud_results_backup/bigquery",
            ));
            bq_candidates
                .iter()
                .find(|d| d.join("domain_group1_move_findings.json").is_file())
                .cloned()
                .or_else(|| {
                    bq_candidates
                        .iter()
                        .find(|d| {
                            d.join("property_spec_templates.json").is_file()
                                || d.join("shadow_asi_arch__combinatorics_multi_defect_matrix.json")
                                    .is_file()
                        })
                        .cloned()
                })
                .or_else(|| bq_candidates.into_iter().find(|d| d.is_dir()))
                .unwrap_or_else(|| data_base.join("cloud_results_backup").join("bigquery"))
        };

        // 6. Load Group 1 Move findings (`domain_group1_move_findings.json` â€” 1,188 records)
        let g1_path = bq_backup_dir.join("domain_group1_move_findings.json");
        if g1_path.is_file() {
            if let Ok(txt) = std::fs::read_to_string(&g1_path) {
                if let Ok(serde_json::Value::Array(arr)) =
                    serde_json::from_str::<serde_json::Value>(&txt)
                {
                    for item in arr {
                        let finding_id = item
                            .get("finding_id")
                            .and_then(|v| v.as_str())
                            .unwrap_or("")
                            .trim()
                            .to_string();
                        if finding_id.is_empty() {
                            continue;
                        }
                        idx.group1_findings.push(Group1MoveFindingRecord {
                            finding_id,
                            pattern_code: item
                                .get("pattern_code")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            protocol_name: item
                                .get("protocol_name")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            module_name: item
                                .get("module_name")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            function_name: item
                                .get("function_name")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            move_defect_class: item
                                .get("move_defect_class")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            touch_channel: item
                                .get("touch_channel")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            severity: item
                                .get("severity")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            formal_invariant: item
                                .get("formal_invariant")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            source_archive: item
                                .get("source_archive")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                        });
                    }
                }
            }
        }

        // 7. Load Group 2 executable PropertySpec templates (`property_spec_templates.json` â€” 20 templates CAP-01..INV-20)
        let g2_path = bq_backup_dir.join("property_spec_templates.json");
        if g2_path.is_file() {
            if let Ok(txt) = std::fs::read_to_string(&g2_path) {
                if let Ok(serde_json::Value::Array(arr)) =
                    serde_json::from_str::<serde_json::Value>(&txt)
                {
                    for item in arr {
                        let template_id = item
                            .get("template_id")
                            .and_then(|v| v.as_str())
                            .unwrap_or("")
                            .trim()
                            .to_string();
                        if template_id.is_empty() {
                            continue;
                        }
                        idx.group2_templates.push(PropertySpecTemplateRecord {
                            template_id,
                            property_id: item
                                .get("property_id")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            template_name: item
                                .get("template_name")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            move_defect_class: item
                                .get("move_defect_class")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            touch_channel: item
                                .get("touch_channel")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            transition_scope: item
                                .get("transition_scope")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            canonical_target_fn: item
                                .get("canonical_target_fn")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            intent: item
                                .get("intent")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            artifact1_belobog_oracle: item
                                .get("artifact1_belobog_oracle")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            artifact2_sui_prover_ext_spec: item
                                .get("artifact2_sui_prover_ext_spec")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            artifact3_move_regression_test: item
                                .get("artifact3_move_regression_test")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            artifact4_parallax_replay_rpc: item
                                .get("artifact4_parallax_replay_rpc")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            compiler_status: item
                                .get("compiler_status")
                                .and_then(|v| v.as_str())
                                .unwrap_or("SUPPORTED")
                                .trim()
                                .to_string(),
                        });
                    }
                }
            }
        }

        // 8. Load Group 3 vulnerable-vs-patched calibration pairs (`domain_group3_calibration_pairs.json` â€” 16 pairs)
        let g3_path = bq_backup_dir.join("domain_group3_calibration_pairs.json");
        if g3_path.is_file() {
            if let Ok(txt) = std::fs::read_to_string(&g3_path) {
                if let Ok(serde_json::Value::Array(arr)) =
                    serde_json::from_str::<serde_json::Value>(&txt)
                {
                    for item in arr {
                        let calibration_id = item
                            .get("calibration_id")
                            .and_then(|v| v.as_str())
                            .unwrap_or("")
                            .trim()
                            .to_string();
                        if calibration_id.is_empty() {
                            continue;
                        }
                        idx.group3_calibration_pairs.push(CalibrationPairRecord {
                            calibration_id,
                            pattern_code: item
                                .get("pattern_code")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            template_id: item
                                .get("template_id")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            protocol_name: item
                                .get("protocol_name")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            vuln_package_digest: item
                                .get("vuln_package_digest")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            patched_package_digest: item
                                .get("patched_package_digest")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            vuln_reproduced_positive: item
                                .get("vuln_reproduced_positive")
                                .and_then(|v| v.as_bool())
                                .unwrap_or(false),
                            patched_false_positive_count: item
                                .get("patched_false_positive_count")
                                .and_then(|v| v.as_u64())
                                .unwrap_or(0),
                            verification_backends: item
                                .get("verification_backends")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                        });
                    }
                }
            }
        }

        // 9. Load canonical 796 3-tier missions (`combinatorics_multi_defect_matrix.json` / `triplet_4d_missions.json`)
        let t796_path =
            bq_backup_dir.join("shadow_asi_arch__combinatorics_multi_defect_matrix.json");
        let t796_fallback = bq_backup_dir.join("triplet_4d_missions.json");
        let active_796_path = if t796_path.is_file() {
            &t796_path
        } else {
            &t796_fallback
        };
        if active_796_path.is_file() {
            if let Ok(txt) = std::fs::read_to_string(active_796_path) {
                if let Ok(serde_json::Value::Array(arr)) =
                    serde_json::from_str::<serde_json::Value>(&txt)
                {
                    for item in arr {
                        let combo_id = item
                            .get("combo_id")
                            .or_else(|| item.get("mission_id"))
                            .and_then(|v| v.as_str())
                            .unwrap_or("")
                            .trim()
                            .to_string();
                        if combo_id.is_empty() {
                            continue;
                        }
                        idx.triplet_missions_796.push(TripletMission796Record {
                            combo_id,
                            tier: item
                                .get("tier")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            shared_channel: item
                                .get("shared_channel")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            producer_class: item
                                .get("class_1_producer")
                                .or_else(|| item.get("producer_class"))
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            propagator_class: item
                                .get("class_2_propagator")
                                .or_else(|| item.get("propagator_class"))
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            monetizer_class: item
                                .get("class_3_monetizer")
                                .or_else(|| item.get("monetizer_class"))
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            target_protocols: item
                                .get("target_protocols")
                                .or_else(|| item.get("target_protocol"))
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            linked_pattern_code: item
                                .get("linked_pattern_code")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            linked_template_id: item
                                .get("linked_template_id")
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            recommended_frameworks: item
                                .get("recommended_frameworks")
                                .or_else(|| item.get("assigned_framework"))
                                .and_then(|v| v.as_str())
                                .unwrap_or("")
                                .trim()
                                .to_string(),
                            bounty_quality_score: item
                                .get("bounty_quality_score")
                                .and_then(|v| v.as_f64())
                                .unwrap_or(0.0),
                        });
                    }
                }
            }
        }

        // 10. Load clean Move/Sui advisory count & verify all 5 local `data/knowledge_stores/*`
        let clean_vuln_path =
            bq_backup_dir.join("shadow_asi_arch__view_vuln_lake_sui_move_clean.json");
        if clean_vuln_path.is_file() {
            if let Ok(txt) = std::fs::read_to_string(&clean_vuln_path) {
                if let Ok(serde_json::Value::Array(arr)) =
                    serde_json::from_str::<serde_json::Value>(&txt)
                {
                    idx.clean_move_advisories_count = arr.len();
                }
            }
        }
        let ks_root = data_base.join("knowledge_stores");
        for store_name in [
            "dokuwissen",
            "codewissen",
            "laufzeitwissen",
            "verifikationswissen",
            "graphwissen",
        ] {
            let sdir = ks_root.join(store_name);
            if sdir.is_dir() && sdir.join("STORE_MANIFEST.json").is_file() {
                idx.loaded_knowledge_stores.push(store_name.to_string());
                let mut rec_count = 0usize;
                if let Ok(entries) = std::fs::read_dir(&sdir) {
                    let mut paths: Vec<PathBuf> = entries.flatten().map(|e| e.path()).collect();
                    paths.sort();
                    for p in paths {
                        if !p.is_file() {
                            continue;
                        }
                        let fname = p.file_name().and_then(|s| s.to_str()).unwrap_or("");
                        if fname == "STORE_MANIFEST.json" || fname.ends_with(".md") {
                            continue;
                        }
                        rec_count += 1;
                        if store_name == "verifikationswissen" && fname.ends_with(".json") {
                            if let Ok(raw) = std::fs::read_to_string(&p) {
                                if let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) {
                                    let record_id = val
                                        .get("record_id")
                                        .or_else(|| val.get("id"))
                                        .and_then(|v| v.as_str())
                                        .unwrap_or("")
                                        .trim()
                                        .to_string();
                                    if !record_id.is_empty() {
                                        let domains = val
                                            .get("domains")
                                            .and_then(|v| v.as_array())
                                            .map(|arr| {
                                                arr.iter()
                                                    .filter_map(|x| x.as_str().map(String::from))
                                                    .collect()
                                            })
                                            .unwrap_or_default();
                                        idx.verification_rules.push(VerificationKnowledgeRecord {
                                            record_id,
                                            title: val
                                                .get("title")
                                                .and_then(|v| v.as_str())
                                                .unwrap_or("")
                                                .to_string(),
                                            domains,
                                            defensive_guidance: val
                                                .get("defensive_guidance")
                                                .and_then(|v| v.as_str())
                                                .unwrap_or("")
                                                .to_string(),
                                        });
                                    }
                                }
                            }
                        }
                    }
                }
                idx.knowledge_store_record_counts
                    .insert(store_name.to_string(), rec_count);
            }
        }

        idx
    }

    pub fn valid_catalog_patterns_count(&self) -> usize {
        self.catalog_patterns
            .iter()
            .filter(|p| !p.is_placeholder_stub)
            .count()
    }

    pub fn placeholder_stub_patterns_count(&self) -> usize {
        self.catalog_patterns
            .iter()
            .filter(|p| p.is_placeholder_stub)
            .count()
    }

    /// Maps canonical KÃ¹zu L2 `W1..W10` Cypher predicates (`docs/64:144-165` + `shadow_movy_l0_l9_engine.py`
    /// `W1_UNCHECKED_SHARED_OBJECT`..`W10_OBJECT_WRAPPING_UNVERIFIED` + `W11_PUBLIC_PACKAGE_ENTRY`) to
    /// Group-2 `PropertySpecTemplateRecord` IDs (`CAP-01..INV-20`), keeping KÃ¹zu W1..W10 strictly
    /// decoupled from Movy worker names.
    pub fn map_kuzu_w_hints_to_template_ids(kuzu_hints: &[String]) -> Vec<&'static str> {
        let mut out: Vec<&'static str> = Vec::new();
        let mut add = |tid: &'static str| {
            if !out.contains(&tid) {
                out.push(tid);
            }
        };
        for h in kuzu_hints {
            let hu = h.trim().to_ascii_uppercase();
            if hu.starts_with("W1:")
                || hu.starts_with("W1_")
                || hu.starts_with("W11:")
                || hu.starts_with("W11_")
                || hu.contains("UNCHECKED_SHARED")
                || hu.contains("PUBLIC_PACKAGE_ENTRY")
                || (hu.contains("WRITES_SHARED") && (hu.contains("W1:") || hu.contains("W1_")))
            {
                add("CAP-01");
            }
            if hu.starts_with("W2:")
                || hu.starts_with("W2_")
                || hu.contains("UPGRADED_FROM")
                || hu.contains("VERSION_SKEW")
            {
                add("UPG-09");
            }
            if hu.starts_with("W3:") || hu.starts_with("W3_") || hu.contains("ROUNDING_FARM") {
                add("ARITH-04");
            }
            if hu.starts_with("W4:")
                || hu.starts_with("W4_")
                || hu.contains("LAG_WINDOW")
                || hu.contains("READS_FEED")
            {
                add("ORAC-05");
            }
            if hu.starts_with("W5:")
                || hu.starts_with("W5_")
                || hu.contains("SHARE_INFLATION")
                || hu.contains("MINTS_SHARES")
            {
                add("ECON-11");
            }
            if hu.starts_with("W6:")
                || hu.starts_with("W6_")
                || hu.contains("CAPABILITY_LEAK")
                || hu.contains("TAKES_CAP")
            {
                add("CAP-01");
            }
            if hu.starts_with("W7:") || hu.starts_with("W7_") || hu.contains("SPONSOR") {
                add("TIME-12");
            }
            if hu.starts_with("W8:")
                || hu.starts_with("W8_")
                || hu.contains("TYPE_CONFUSION")
                || hu.contains("TYPE_NAME")
                || hu.contains("PINNED_TO")
            {
                add("TYPE-06");
            }
            if hu.starts_with("W9:") || hu.starts_with("W9_") || hu.contains("DYNAMIC_FIELD") {
                add("OBJ-07");
            }
            if hu.starts_with("W10:")
                || hu.starts_with("W10_")
                || hu.contains("OBJECT_WRAPPING")
                || hu.contains("WRAPS_OBJECT")
            {
                add("HP-02");
            }
        }
        out
    }

    pub fn load_default() -> Self {
        let root = Self::resolve_workspace_root(Path::new("."));
        Self::load_from_root(&root)
    }

    pub fn is_loaded(&self) -> bool {
        !self.catalog_patterns.is_empty()
            || !self.couplings.is_empty()
            || !self.graphnosis_properties.is_empty()
    }

    /// Returns coupled partner protocol tokens and target module/function hints for `protocol`
    /// derived from `codex_model_router_8_couplings_specs.json` and `advanced_domain_catalog.json`.
    pub fn coupled_partner_tokens_for_protocol(&self, protocol: &str) -> Vec<String> {
        let proto_norm = normalize_protocol_key(protocol);
        if proto_norm.is_empty() {
            return Vec::new();
        }
        fn push_unique_partner(partners: &mut Vec<String>, proto_norm: &str, tok: String) {
            let trimmed = tok.trim().to_string();
            if !trimmed.is_empty()
                && normalize_protocol_key(&trimmed) != proto_norm
                && !partners.iter().any(|x| x.eq_ignore_ascii_case(&trimmed))
            {
                partners.push(trimmed);
            }
        }

        let mut partners = Vec::new();
        for c in &self.couplings {
            let involves = c
                .protocols
                .iter()
                .any(|p| normalize_protocol_key(p) == proto_norm)
                || normalize_protocol_key(&c.target_module_fn) == proto_norm;
            if involves {
                for p in &c.protocols {
                    let pn = normalize_protocol_key(p);
                    if !pn.is_empty() && pn != proto_norm && !pn.contains("clock") {
                        push_unique_partner(&mut partners, &proto_norm, p.clone());
                    }
                }
                if !c.target_module_fn.is_empty() {
                    if let Some(fn_leaf) = c.target_module_fn.rsplit("::").next() {
                        if !fn_leaf.is_empty()
                            && !partners.iter().any(|x| x.eq_ignore_ascii_case(fn_leaf))
                        {
                            partners.push(fn_leaf.to_string());
                        }
                    }
                }
            }
        }

        for pat in &self.catalog_patterns {
            let involves = normalize_protocol_key(&pat.entry_protocol) == proto_norm
                || pat
                    .protocols
                    .iter()
                    .any(|p| normalize_protocol_key(p) == proto_norm);
            if involves {
                for p in &pat.protocols {
                    let pn = normalize_protocol_key(p);
                    if !pn.is_empty() && pn != proto_norm {
                        push_unique_partner(&mut partners, &proto_norm, p.clone());
                    }
                }
            }
        }
        partners.truncate(12);
        partners
    }

    /// Matches real catalog patterns, seeds, domain sources, couplings, and Graphnosis properties
    /// against `(protocol, module, function, kuzu_hints)`.
    pub fn match_for_target(
        &self,
        protocol: &str,
        module: &str,
        function: &str,
        kuzu_hints: &[String],
    ) -> DomainMatchSummary {
        let mut summary = DomainMatchSummary::default();
        let proto_norm = normalize_protocol_key(protocol);
        let mod_lc = module.trim().to_ascii_lowercase();
        let fn_lc = function.trim().to_ascii_lowercase();
        let hints_lc = kuzu_hints.join(" ").to_ascii_lowercase();
        let haystack =
            format!("{} {} {} {}", protocol, mod_lc, fn_lc, hints_lc).to_ascii_lowercase();

        fn ident_matches_boundary(a: &str, b: &str) -> bool {
            if a.is_empty() || b.is_empty() {
                return false;
            }
            if a == b {
                return true;
            }
            // Prevent short-verb substring false positives like "take" matching "instant_unstake"
            // or "new" matching "new_pool_key". Require >= 5 chars AND underscore-delimited match.
            let (short, long) = if a.len() <= b.len() { (a, b) } else { (b, a) };
            if short.len() < 5 {
                return false;
            }
            long.split('_').any(|seg| seg == short)
                || long.starts_with(&format!("{}_", short))
                || long.ends_with(&format!("_{}", short))
                || long.contains(&format!("_{}_", short))
        }

        // 1. Score all valid catalog patterns (skipping placeholder stubs DOM-INV-DOMAIN-83..94).
        //    Protocol equality alone scores +1.5 (< 2.5 threshold) so unrelated functions in the
        //    same protocol NEVER blind-match every pattern without module/function/KÃ¹zu/domain overlap!
        let kuzu_template_ids = Self::map_kuzu_w_hints_to_template_ids(kuzu_hints);
        let mut scored_patterns: Vec<(f64, &DomainPatternMetadata)> = Vec::new();
        for pat in &self.catalog_patterns {
            if pat.is_placeholder_stub {
                continue;
            }
            let mut sc = 0.0f64;
            let pat_mod = pat.module_name.to_ascii_lowercase();
            let pat_fn = pat.function_name.to_ascii_lowercase();
            let fn_hit = ident_matches_boundary(&fn_lc, &pat_fn);
            let mod_hit = ident_matches_boundary(&mod_lc, &pat_mod);
            if fn_hit {
                sc += 6.0;
            }
            if mod_hit {
                sc += 3.5;
            }
            let proto_hit = !proto_norm.is_empty()
                && (normalize_protocol_key(&pat.entry_protocol) == proto_norm
                    || pat
                        .protocols
                        .iter()
                        .any(|p| normalize_protocol_key(p) == proto_norm));
            if proto_hit {
                sc += 1.5;
            }
            if proto_hit && !kuzu_template_ids.is_empty() {
                let dc = pat.move_defect_class.to_ascii_uppercase();
                let kuzu_class_aligned = kuzu_template_ids.iter().any(|tid| match *tid {
                    "CAP-01" => matches!(dc.as_str(), "C1" | "C2" | "C3" | "C4" | "C5"),
                    "UPG-09" => matches!(dc.as_str(), "D2" | "D5"),
                    "ARITH-04" => matches!(dc.as_str(), "A1" | "A2" | "A3" | "A4"),
                    "ORAC-05" => matches!(dc.as_str(), "E1" | "E2" | "E3" | "E4" | "E5"),
                    "ECON-11" => matches!(
                        dc.as_str(),
                        "A5" | "B1" | "B2" | "B3" | "B4" | "B5" | "F1" | "F2"
                    ),
                    "TYPE-06" => matches!(dc.as_str(), "C4" | "D5"),
                    "OBJ-07" => matches!(dc.as_str(), "D3" | "D4"),
                    "HP-02" => matches!(dc.as_str(), "D1" | "F1"),
                    _ => false,
                });
                if kuzu_class_aligned {
                    sc += 1.2;
                }
            }
            let title_lc = pat.entry.title.to_ascii_lowercase();
            let cat_lc = pat.entry.category.to_ascii_lowercase();
            let inv_lc = if !pat.formal_invariant_spec.is_empty() {
                pat.formal_invariant_spec.to_ascii_lowercase()
            } else {
                pat.entry.formal_invariant.to_ascii_lowercase()
            };
            let heur_lc = pat.detection_heuristic.to_ascii_lowercase();
            for kw in [
                "shlw",
                "flash",
                "oracle",
                "pyth",
                "supra",
                "liquidat",
                "borrow",
                "swap",
                "share",
                "vault",
                "upgrade",
                "clock",
                "fee",
                "round",
                "tick",
                "cap",
                "withdraw",
                "debt",
                "collateral",
                "receipt",
                "ray",
            ] {
                if haystack.contains(kw)
                    && (title_lc.contains(kw)
                        || cat_lc.contains(kw)
                        || inv_lc.contains(kw)
                        || heur_lc.contains(kw))
                {
                    sc += 0.8;
                }
            }
            if sc >= 2.5 {
                scored_patterns.push((sc, pat));
            }
        }
        scored_patterns.sort_by(|a, b| {
            b.0.partial_cmp(&a.0)
                .unwrap_or(std::cmp::Ordering::Equal)
                .then_with(|| a.1.entry.pattern_id.cmp(&b.1.entry.pattern_id))
        });
        if let Some((top_sc, top_pat)) = scored_patterns.first() {
            let best_inv = if !top_pat.formal_invariant_spec.trim().is_empty() {
                top_pat.formal_invariant_spec.clone()
            } else {
                top_pat.entry.formal_invariant.clone()
            };
            if !best_inv.trim().is_empty() {
                summary.best_formal_invariant = Some(best_inv);
            }
            summary.best_archetype_override = Some(top_pat.entry.pattern_id.clone());
            if !top_pat.ucb1_bandit_arm.is_empty() {
                summary.recommended_bandit_arm = Some(top_pat.ucb1_bandit_arm.clone());
            }
            summary.score_bonus += (*top_sc / 10.0).clamp(0.10, 0.80);
        }
        for (_, pat) in scored_patterns.into_iter().take(resolve_synth_max_items()) {
            summary
                .matched_pattern_ids
                .push(pat.entry.pattern_id.clone());
            for p in &pat.protocols {
                let pn = normalize_protocol_key(p);
                if !pn.is_empty()
                    && pn != proto_norm
                    && !summary
                        .matched_coupling_partners
                        .iter()
                        .any(|x| x.eq_ignore_ascii_case(p))
                {
                    summary.matched_coupling_partners.push(p.clone());
                }
            }
        }

        // 2. Match 8 cross-protocol couplings
        for c in &self.couplings {
            let proto_hit = !proto_norm.is_empty()
                && (c
                    .protocols
                    .iter()
                    .any(|p| normalize_protocol_key(p) == proto_norm)
                    || normalize_protocol_key(&c.target_module_fn) == proto_norm);
            let fn_hit =
                !fn_lc.is_empty() && c.target_module_fn.to_ascii_lowercase().contains(&fn_lc);
            if proto_hit || fn_hit {
                summary.matched_coupling_ids.push(c.coupling_id.clone());
                if summary.best_formal_invariant.is_none() && !c.observation.trim().is_empty() {
                    summary.best_formal_invariant = Some(c.observation.clone());
                }
                for p in &c.protocols {
                    let pn = normalize_protocol_key(p);
                    if !pn.is_empty()
                        && pn != proto_norm
                        && !pn.contains("clock")
                        && !summary
                            .matched_coupling_partners
                            .iter()
                            .any(|x| x.eq_ignore_ascii_case(p))
                    {
                        summary.matched_coupling_partners.push(p.clone());
                    }
                }
                summary.score_bonus += if fn_hit { 0.35 } else { 0.15 };
            }
        }

        // 3. Match Graphnosis `.gai` properties & assertions
        for gp in &self.graphnosis_properties {
            let proto_hit =
                !proto_norm.is_empty() && normalize_protocol_key(&gp.protocol_name) == proto_norm;
            let fn_hit = !fn_lc.is_empty()
                && gp
                    .linked_functions
                    .iter()
                    .any(|f| f.to_ascii_lowercase().contains(&fn_lc));
            let mod_hit = !mod_lc.is_empty()
                && gp
                    .linked_functions
                    .iter()
                    .any(|f| f.to_ascii_lowercase().contains(&mod_lc));
            if fn_hit || (proto_hit && mod_hit) || (proto_hit && !gp.assertion_rules.is_empty()) {
                summary
                    .matched_graphnosis_props
                    .push(gp.property_node_id.clone());
                if summary.best_formal_invariant.is_none() {
                    if let Some(rule) = gp.assertion_rules.first() {
                        summary.best_formal_invariant = Some(rule.clone());
                    }
                }
                summary.score_bonus += if fn_hit { 0.30 } else { 0.10 };
                if summary.matched_graphnosis_props.len() >= 4 {
                    break;
                }
            }
        }

        // 4. Match local read-only seed invariants (`data/knowledge/seed/*.json`)
        for seed in &self.seed_records {
            let hit = seed.domains.iter().any(|d| {
                let dl = d.to_ascii_lowercase();
                (dl.contains("oracle") && haystack.contains("oracle"))
                    || (dl.contains("arithmetic")
                        && (haystack.contains("math")
                            || haystack.contains("shlw")
                            || haystack.contains("fee")
                            || haystack.contains("mul")))
                    || (dl.contains("defi")
                        && (haystack.contains("pool")
                            || haystack.contains("borrow")
                            || haystack.contains("swap")
                            || haystack.contains("liquidat")
                            || haystack.contains("deposit")
                            || haystack.contains("balance")
                            || haystack.contains("margin")
                            || haystack.contains("mint")
                            || haystack.contains("withdraw")))
                    || ((dl.contains("shared") || dl.contains("object_model"))
                        && (haystack.contains("shared")
                            || haystack.contains("writes_shared")
                            || haystack.contains("pool")
                            || haystack.contains("balance_manager")
                            || haystack.contains("wraps")))
                    || ((dl.contains("capability") || dl.contains("access_control"))
                        && (haystack.contains("cap")
                            || haystack.contains("takes_cap")
                            || haystack.contains("admin")
                            || haystack.contains("mint")
                            || haystack.contains("sender")
                            || haystack.contains("auth")))
                    || (dl.contains("upgrade")
                        && (haystack.contains("upgrade") || haystack.contains("version")))
                    || (dl.contains("ptb")
                        && (haystack.contains("flash") || haystack.contains("receipt")))
                    || (dl.contains("bridge")
                        && (haystack.contains("bridge") || haystack.contains("wormhole")))
            });
            if hit {
                summary.matched_seed_ids.push(seed.id.clone());
                if summary.matched_seed_ids.len() >= 3 {
                    break;
                }
            }
        }

        // 4b. Match `data/knowledge_stores/verifikationswissen/*.json` (`KNOW-SUI-*`) rules
        for vrule in &self.verification_rules {
            let hit = vrule.domains.iter().any(|d| {
                let dl = d.to_ascii_lowercase();
                (dl.contains("oracle") && haystack.contains("oracle"))
                    || (dl.contains("arithmetic")
                        && (haystack.contains("math")
                            || haystack.contains("shlw")
                            || haystack.contains("fee")
                            || haystack.contains("mul")
                            || haystack.contains("round")))
                    || (dl.contains("defi")
                        && (haystack.contains("pool")
                            || haystack.contains("borrow")
                            || haystack.contains("swap")
                            || haystack.contains("liquidat")
                            || haystack.contains("deposit")
                            || haystack.contains("balance")
                            || haystack.contains("vault")))
                    || (dl.contains("capability")
                        && (haystack.contains("cap")
                            || haystack.contains("admin")
                            || haystack.contains("auth")))
                    || (dl.contains("upgrade")
                        && (haystack.contains("upgrade") || haystack.contains("version")))
                    || (dl.contains("ptb")
                        && (haystack.contains("flash")
                            || haystack.contains("receipt")
                            || haystack.contains("ptb")))
                    || (dl.contains("bridge")
                        && (haystack.contains("bridge") || haystack.contains("wormhole")))
                    || (dl.contains("shared")
                        && (haystack.contains("shared")
                            || haystack.contains("pool")
                            || haystack.contains("storage")))
            });
            if hit
                && !summary
                    .matched_verification_rule_ids
                    .contains(&vrule.record_id)
            {
                summary
                    .matched_verification_rule_ids
                    .push(vrule.record_id.clone());
                if summary.matched_verification_rule_ids.len() >= 4 {
                    break;
                }
            }
        }

        // 5. Match domain source benchmarks (`data/knowledge/domain_sources/*.json`)
        for src in &self.domain_sources {
            let hit = (!proto_norm.is_empty()
                && src.keywords.iter().any(|k| k.contains(&proto_norm)))
                || (!fn_lc.is_empty()
                    && fn_lc.len() >= 4
                    && src.keywords.iter().any(|k| k == &fn_lc));
            if hit {
                summary.matched_source_names.push(src.file_name.clone());
                if summary.matched_source_names.len() >= 3 {
                    break;
                }
            }
        }

        // 6. Match Group 2 PropertySpec templates (`CAP-01..INV-20`) driven by KÃ¹zu W1..W10 hints,
        //    canonical target function boundary, or matched defect class
        summary.kuzu_mapped_templates = kuzu_template_ids.iter().map(|s| s.to_string()).collect();
        for tmpl in &self.group2_templates {
            let kuzu_hit = kuzu_template_ids
                .iter()
                .any(|tid| tid.eq_ignore_ascii_case(&tmpl.template_id));
            let target_leaf = tmpl
                .canonical_target_fn
                .rsplit("::")
                .next()
                .unwrap_or("")
                .to_ascii_lowercase();
            let fn_hit = ident_matches_boundary(&fn_lc, &target_leaf);
            let intent_lc = tmpl.intent.to_ascii_lowercase();
            let kw_hit = [
                "shlw",
                "flash",
                "oracle",
                "staleness",
                "round",
                "upgrade",
                "version",
                "receipt",
                "cap",
                "share",
                "dust",
                "epoch",
            ]
            .iter()
            .any(|kw| haystack.contains(kw) && intent_lc.contains(kw));
            if kuzu_hit || fn_hit || kw_hit {
                if !summary.matched_template_ids.contains(&tmpl.template_id) {
                    summary.matched_template_ids.push(tmpl.template_id.clone());
                }
                if !tmpl.intent.is_empty() && summary.matched_template_intents.len() < 4 {
                    summary
                        .matched_template_intents
                        .push(format!("{}: {}", tmpl.template_id, tmpl.intent));
                }
                if summary.best_formal_invariant.is_none() && !tmpl.intent.is_empty() {
                    summary.best_formal_invariant = Some(tmpl.intent.clone());
                }
                if summary.matched_template_ids.len() >= 4 {
                    break;
                }
            }
        }

        // 7. Count corroborating Group 1 Move findings (1,188 records) matching protocol + module/fn/class
        summary.matched_group1_count = self
            .group1_findings
            .iter()
            .filter(|f| {
                let p_ok = !proto_norm.is_empty()
                    && normalize_protocol_key(&f.protocol_name) == proto_norm;
                let fn_ok = ident_matches_boundary(&fn_lc, &f.function_name.to_ascii_lowercase());
                let mod_ok = ident_matches_boundary(&mod_lc, &f.module_name.to_ascii_lowercase());
                let pat_ok = summary
                    .matched_pattern_ids
                    .iter()
                    .any(|pid| pid.eq_ignore_ascii_case(&f.pattern_code));
                pat_ok || (p_ok && (fn_ok || mod_ok))
            })
            .count();

        // 8. Link matching Group 3 ground-truth calibration pairs (`CALIB-01..16`)
        for cal in &self.group3_calibration_pairs {
            let pat_ok = summary
                .matched_pattern_ids
                .iter()
                .any(|pid| pid.eq_ignore_ascii_case(&cal.pattern_code));
            let tmpl_ok = summary
                .matched_template_ids
                .iter()
                .any(|tid| tid.eq_ignore_ascii_case(&cal.template_id));
            let proto_ok =
                !proto_norm.is_empty() && normalize_protocol_key(&cal.protocol_name) == proto_norm;
            if pat_ok || (proto_ok && tmpl_ok) {
                summary
                    .matched_calibration_ids
                    .push(cal.calibration_id.clone());
                if summary.matched_calibration_ids.len() >= 3 {
                    break;
                }
            }
        }

        // 9. Link matching canonical 796 3-tier missions (`combinatorics_multi_defect_matrix`)
        let matched_defect_classes: HashSet<String> = self
            .catalog_patterns
            .iter()
            .filter(|p| {
                summary
                    .matched_pattern_ids
                    .iter()
                    .any(|pid| pid.eq_ignore_ascii_case(&p.entry.pattern_id))
            })
            .map(|p| p.move_defect_class.trim().to_ascii_uppercase())
            .filter(|c| !c.is_empty())
            .collect();
        for m796 in &self.triplet_missions_796 {
            let pat_ok = !m796.linked_pattern_code.is_empty()
                && summary
                    .matched_pattern_ids
                    .iter()
                    .any(|pid| pid.eq_ignore_ascii_case(&m796.linked_pattern_code));
            let tmpl_ok = !m796.linked_template_id.is_empty()
                && summary
                    .matched_template_ids
                    .iter()
                    .any(|tid| tid.eq_ignore_ascii_case(&m796.linked_template_id));
            let class_ok = !matched_defect_classes.is_empty()
                && [
                    m796.producer_class.trim().to_ascii_uppercase(),
                    m796.propagator_class.trim().to_ascii_uppercase(),
                    m796.monetizer_class.trim().to_ascii_uppercase(),
                ]
                .iter()
                .any(|c| !c.is_empty() && matched_defect_classes.contains(c));
            let proto_ok = !proto_norm.is_empty()
                && m796
                    .target_protocols
                    .to_ascii_lowercase()
                    .contains(&proto_norm);
            if pat_ok || (proto_ok && (tmpl_ok || class_ok)) {
                summary.matched_796_combo_ids.push(m796.combo_id.clone());
                if summary.matched_796_combo_ids.len() >= 4 {
                    break;
                }
            }
        }
        if summary.matched_796_combo_ids.is_empty()
            && !proto_norm.is_empty()
            && (!summary.matched_pattern_ids.is_empty() || !summary.matched_template_ids.is_empty())
        {
            for m796 in &self.triplet_missions_796 {
                if m796
                    .target_protocols
                    .to_ascii_lowercase()
                    .contains(&proto_norm)
                {
                    summary.matched_796_combo_ids.push(m796.combo_id.clone());
                    if summary.matched_796_combo_ids.len() >= 4 {
                        break;
                    }
                }
            }
        }

        summary.matched_coupling_partners.truncate(8);
        summary.score_bonus = summary.score_bonus.clamp(0.0, 1.25);
        summary
    }
}

fn sanitize_move_ident(raw: &str) -> String {
    let mut out: String = raw
        .chars()
        .map(|c| {
            if c.is_ascii_alphanumeric() {
                c.to_ascii_lowercase()
            } else {
                '_'
            }
        })
        .collect();
    while out.contains("__") {
        out = out.replace("__", "_");
    }
    let trimmed = out.trim_matches('_').to_string();
    if trimmed.is_empty() || trimmed.as_bytes()[0].is_ascii_digit() {
        format!("fn_{}", trimmed)
    } else {
        trimmed
    }
}

/// Synthesizes a target-bound Movy `--extra-sources` Move 2024 oracle (`0xdeadbeef::shadow_oracle`)
/// using `movy_pre_*` / `movy_post_*` + `0xdeadbeef::oracle::crash_because` (per MD 70 Â§10.2 & Â§11.4).
///
/// Only emitted when either a real `.move` signature is parsed from `pkg_path` OR at least one
/// grounded `DomainKnowledgeIndex` pattern matched (never ungrounded boilerplate for unknown targets).
pub fn synthesize_movy_extra_source_oracle(
    target_protocol: &str,
    target_module: &str,
    target_function: &str,
    pkg_path: &Path,
    archetype_id: &str,
    observation: &str,
    matched_pattern_ids: &[String],
) -> Option<String> {
    synthesize_movy_extra_source_oracle_with_mutation(
        target_protocol,
        target_module,
        target_function,
        pkg_path,
        archetype_id,
        observation,
        matched_pattern_ids,
        None,
    )
}

pub fn synthesize_movy_extra_source_oracle_with_mutation(
    target_protocol: &str,
    target_module: &str,
    target_function: &str,
    pkg_path: &Path,
    archetype_id: &str,
    observation: &str,
    matched_pattern_ids: &[String],
    mutation_state: Option<&AdaptiveInvariantMutationState>,
) -> Option<String> {
    let parsed_sig =
        find_target_move_source(pkg_path, target_module, target_function).and_then(|(p, src)| {
            let mut h = Sha256::new();
            h.update(src.as_bytes());
            let digest = format!("{:x}", h.finalize());
            extract_move_function_signature(&src, target_function).map(|sig| (p, digest, sig))
        });

    if parsed_sig.is_none() && matched_pattern_ids.is_empty() {
        return None;
    }

    let fn_ident = sanitize_move_ident(target_function);
    let mod_ident = sanitize_move_ident(target_module);
    let (src_note, sig_comment) = match &parsed_sig {
        Some((p, sha, sig)) => (
            format!("{} (sha256={})", p.display(), &sha[..16.min(sha.len())]),
            format!(
                "fun {}{}({})",
                sig.function_name,
                sig.type_params,
                sig.params
                    .iter()
                    .map(|(n, t)| format!("{}: {}", n, t))
                    .collect::<Vec<_>>()
                    .join(", ")
            ),
        ),
        None => (
            format!("domain_catalog_only:{}", pkg_path.display()),
            format!(
                "{}::{}::{}",
                target_protocol, target_module, target_function
            ),
        ),
    };
    let patterns_str = if matched_pattern_ids.is_empty() {
        archetype_id.to_string()
    } else {
        matched_pattern_ids.join(", ")
    };
    let safe_obs = observation.replace('\n', " ").replace('"', "'");
    let mutation_gen = mutation_state
        .map(|m| {
            if m.zero_crash_cycles >= 2 {
                m.oracle_mutation_generation.max(m.zero_crash_cycles / 2)
            } else {
                m.oracle_mutation_generation
            }
        })
        .unwrap_or(0);
    let mutation_comment = match mutation_state {
        Some(m) if mutation_gen > 0 => format!(
            "// adaptive_mutation_gen={mutation_gen} family={} predicates=[{}]\n",
            m.active_family.as_str(),
            m.mutated_predicates.join(", ")
        ),
        _ => String::new(),
    };
    let mutation_const = if mutation_gen > 0 {
        format!("const SHADOW_MUTATION_GEN: u64 = {mutation_gen};\n")
    } else {
        String::new()
    };

    // ABI-exact hook contract (`external_frameworks/movy/crates/movy-fuzz/src/mutators/sequence/hooks.rs:118-181`):
    // When the target function has no generic type parameters and every parameter is either a Move
    // primitive or `&TxContext` / `&mut TxContext`, mirror the exact parameter signature (including
    // `TxContext`!) so Movy's `hook_abi.parameters.len() == target_abi.parameters.len()` check succeeds.
    // Because `movy_post_<fn>` only receives immutable primitive inputs (never return values or mutated
    // object state), keep `post_check` observational (`if (false)`) so it never false-aborts on valid
    // `x == 0` inputs or patched `checked_shlw` (`n >> 192 != 0`) during coupled negative-control checks.
    let (uses_tx_ctx, abi_exact_hooks) = parsed_sig
        .as_ref()
        .and_then(|(_, _, sig)| {
            if !sig.type_params.trim().is_empty() {
                return None;
            }
            let mut has_primitive = false;
            let mut has_tx_ctx = false;
            let mut exact_params: Vec<(String, String, bool)> =
                Vec::with_capacity(sig.params.len());
            for (n, raw_ty) in &sig.params {
                let ty = raw_ty.trim();
                let is_ctx = ty.ends_with("TxContext")
                    && (ty.starts_with('&')
                        || ty == "TxContext"
                        || ty.contains("tx_context::TxContext"));
                if is_ctx {
                    let norm_ctx = if ty.starts_with("&mut") {
                        "&mut TxContext".to_string()
                    } else if ty.starts_with('&') {
                        "&TxContext".to_string()
                    } else {
                        return None;
                    };
                    has_tx_ctx = true;
                    exact_params.push((sanitize_move_ident(n), norm_ctx, true));
                } else if matches!(
                    ty,
                    "bool" | "u8" | "u16" | "u32" | "u64" | "u128" | "u256" | "address"
                ) {
                    has_primitive = true;
                    exact_params.push((sanitize_move_ident(n), ty.to_string(), false));
                } else {
                    return None;
                }
            }
            if !has_primitive {
                return None;
            }
            let param_list = exact_params
                .iter()
                .map(|(n, ty, _)| format!("{n}: {ty}"))
                .collect::<Vec<_>>()
                .join(", ");
            let bind_unused = exact_params
                .iter()
                .map(|(n, _, _)| format!("    let _ = {n};"))
                .collect::<Vec<_>>()
                .join("\n");
            let post_check = format!(
                "    // Grounded observation (oracle_mode=observational_input_only): {safe_obs}\n\
                 \x20   let invariant_violated = false;\n\
                 \x20   if (invariant_violated) {{\n\
                 \x20       oracle::crash_because(SHADOW_ERR_INVARIANT_BREACH);\n\
                 \x20   }}"
            );
            Some((
                has_tx_ctx,
                format!(
                    "public fun movy_pre_{fn_ident}({param_list}) {{\n\
                     {bind_unused}\n\
                     }}\n\n\
                     public fun movy_post_{fn_ident}({param_list}) {{\n\
                     {bind_unused}\n\
                     {post_check}\n\
                     }}\n"
                ),
            ))
        })
        .map_or((false, None), |(ctx, body)| (ctx, Some(body)));

    let tx_ctx_import = if uses_tx_ctx {
        "use sui::tx_context::TxContext;\n"
    } else {
        ""
    };

    let hook_fns = abi_exact_hooks.unwrap_or_else(|| {
        format!(
            "public fun movy_pre_{fn_ident}(pre_metric: u64): u64 {{\n\
             \x20   pre_metric\n\
             }}\n\n\
             public fun movy_post_{fn_ident}(pre_metric: u64, post_metric: u64, invariant_holds: bool) {{\n\
             \x20   // Grounded observation: {safe_obs}\n\
             \x20   if (!invariant_holds || (pre_metric > 0 && post_metric == 0)) {{\n\
             \x20       oracle::crash_because(SHADOW_ERR_INVARIANT_BREACH);\n\
             \x20   }}\n\
             }}\n"
        )
    });

    Some(format!(
        "// [SHADOW_MOVY_ORACLE] target={target_protocol}::{target_module}::{target_function}\n\
         // archetype={archetype_id} patterns=[{patterns_str}]\n\
         {mutation_comment}\
         // source={src_note}\n\
         // signature={sig_comment}\n\
         module 0xdeadbeef::shadow_oracle_{mod_ident};\n\n\
         use 0xdeadbeef::oracle;\n\
         {tx_ctx_import}\n\
         const SHADOW_ERR_INVARIANT_BREACH: u64 = 9001;\n\
         {mutation_const}\n\
         {hook_fns}"
    ))
}

/// Extracts numeric fields from one unambiguous state struct declaration.
/// Ambiguous modules, duplicate declarations, block comments and strings fail closed.
/// R2 (2026-12-31): the MODULE IDENTITY of the state type is preserved - a qualified
/// state type ('addr::module::Struct<..>' / 'module::Struct<..>') only binds to the
/// struct declared in this source when its module segment matches the source's single
/// module declaration; a foreign module's same-named struct fails closed instead of
/// silently rebinding to the local leaf name.
fn extract_numeric_state_fields(source_code: &str, state_type: &str) -> Option<Vec<String>> {
    let mut ty = state_type.trim();
    if let Some(rest) = ty.strip_prefix('&') {
        ty = rest.trim_start();
    }
    if let Some(rest) = ty.strip_prefix("mut ") {
        ty = rest.trim_start();
    }
    let type_head = ty.split('<').next()?.trim();
    let (type_module, struct_name) = match type_head.rsplit_once("::") {
        Some((module_path, leaf)) => (Some(module_path.trim()), leaf.trim()),
        None => (None, type_head),
    };
    if struct_name.is_empty()
        || !struct_name
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_')
    {
        return None;
    }
    let cleaned = strip_move_comments(source_code);
    let declarations = module_declarations(&cleaned);
    if declarations.len() != 1 {
        return None;
    }
    if let Some(type_module) = type_module {
        let declared_leaf = declarations[0]
            .rsplit("::")
            .next()
            .unwrap_or(declarations[0].as_str())
            .trim();
        let type_module_leaf = type_module.rsplit("::").next().unwrap_or(type_module).trim();
        if declared_leaf.is_empty()
            || type_module_leaf.is_empty()
            || type_module_leaf != declared_leaf
        {
            return None;
        }
    }
    let needle = format!("struct {struct_name}");
    let mut declarations = Vec::new();
    let mut search_from = 0usize;
    while let Some(pos) = find_outside_string(&cleaned, &needle, search_from) {
        let previous_ok = pos == 0
            || !cleaned
                .as_bytes()
                .get(pos - 1)
                .is_some_and(|b| b.is_ascii_alphanumeric() || *b == b'_');
        let next_ok = cleaned
            .as_bytes()
            .get(pos + needle.len())
            .is_some_and(|b| b.is_ascii_whitespace() || *b == b'<' || *b == b'{');
        if previous_ok && next_ok {
            declarations.push(pos);
        }
        search_from = pos + needle.len();
    }
    let struct_pos = declarations.first().copied()?;
    if declarations.len() > 1 {
        return None;
    }
    let after_struct = &cleaned[struct_pos + needle.len()..];
    let open = after_struct.find('{')?;
    let close = after_struct[open + 1..].find('}')? + open + 1;
    let body = &after_struct[open + 1..close];
    if body.contains('"') || body.contains("/*") {
        return None;
    }
    let mut fields = Vec::new();
    for raw in body.split(',') {
        if let Some((name, field_type)) = raw.split_once(':') {
            let name = name.trim();
            let field_type = field_type.trim();
            if !name.is_empty()
                && name.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
                && matches!(field_type, "u8" | "u16" | "u32" | "u64" | "u128" | "u256")
            {
                fields.push(name.to_string());
            }
        }
    }
    Some(fields)
}

/// Synthesizes a stateful `Movy --extra-sources` Move 2024 harness grounded on real `.move` source
/// signatures, `KNOW-SUI-*` verification rules, cross-protocol couplings, and the 10 `SignedU256`
/// micro-drain metrics (`#91`). Emits explicit pre/post reserve, rounding-remainder, and oracle-lag
/// state checks (never false-aborting on valid `x == 0` or patched `checked_shlw`).
#[allow(clippy::too_many_arguments)]
pub fn synthesize_stateful_movy_oracle_harness(
    target_protocol: &str,
    target_module: &str,
    target_function: &str,
    package_path: &Path,
    archetype_id: &str,
    observation: &str,
    coupling_id: Option<&str>,
    verification_rule_id: Option<&str>,
    accumulation: Option<&crate::accumulation_engine::TenAccumulationMetrics>,
) -> Option<String> {
    let (src_path, src_code) =
        find_target_move_source(package_path, target_module, target_function)?;
    if !target_module_matches(&src_code, target_module) {
        return None;
    }
    let sig = extract_move_function_signature(&src_code, target_function)?;
    let has_mutable_state_obj = sig.params.iter().any(|(_, ty)| {
        let tl = ty.trim().to_ascii_lowercase();
        tl.starts_with("&mut")
            && (tl.contains("pool")
                || tl.contains("vault")
                || tl.contains("storage")
                || tl.contains("market")
                || tl.contains("reserve")
                || tl.contains("balance")
                || tl.contains("coin")
                || tl.contains("account"))
    });
    let mod_ident = sanitize_move_ident(target_module);
    let fn_ident = sanitize_move_ident(&sig.function_name);
    let coupling_note = coupling_id.unwrap_or("SINGLE_PROTOCOL");
    let rule_note = verification_rule_id.unwrap_or("KNOW-SUI-DEFI-ACCOUNTING-001");
    let max_dust = accumulation
        .map(|m| m.rounding_remainder_sum.unsigned_abs().max(1_000))
        .unwrap_or(100_000);
    let max_oracle_lag_ms: u64 = 15_000;
    let dominant_note = accumulation
        .and_then(|m| m.dominant_micro_drain_signal())
        .map(|(k, v)| format!("{k}(limbs={:?})", v.limbs))
        .unwrap_or_else(|| "NONE".to_string());
    let safe_obs = observation.replace('\n', " ").replace('\r', " ");
    let mode_tag = if has_mutable_state_obj {
        "STATEFUL_MUTABLE_SHARED_OBJECT"
    } else {
        "STATEFUL_OBSERVATIONAL_HARNESS"
    };

    // PKG161 P1-8 (protocol-bound stateful oracle): the generic
    // pre_reserve/post_reserve parameters carry no binding to the target
    // protocol's REAL state object.  Extract the actual mutable state
    // parameter and the fields the target source really accesses, classify
    // them (solvency balance / fee / dust / oracle-lag) and emit a second,
    // PROTOCOL-BOUND assert function over those concrete field names.
    let state_param = sig
        .params
        .iter()
        .find(|(_, ty)| {
            let tl = ty.trim().to_ascii_lowercase();
            tl.starts_with("&mut")
                && (tl.contains("pool")
                    || tl.contains("vault")
                    || tl.contains("storage")
                    || tl.contains("market")
                    || tl.contains("reserve")
                    || tl.contains("balance")
                    || tl.contains("coin")
                    || tl.contains("account"))
        })
        .map(|(n, _)| n.trim().to_string());
    let cleaned_source = strip_move_comments(&src_code);
    let target_body = extract_move_function_body(&cleaned_source, target_function)?;
    if target_body.contains('"') || target_body.contains("/*") {
        return None;
    }
    let declared_numeric_fields = state_param.as_deref().and_then(|param| {
        sig.params
            .iter()
            .find(|(name, _)| name.trim() == param)
            .and_then(|(_, ty)| extract_numeric_state_fields(&cleaned_source, ty))
    });
    let mut bound_fields: Vec<String> = Vec::new();
    if let Some(param) = state_param.as_deref() {
        let needle = format!("{param}.");
        let mut idx = 0usize;
        while let Some(pos) = target_body[idx..].find(&needle) {
            let absolute = idx + pos;
            let previous_ok = absolute == 0
                || !target_body
                    .as_bytes()
                    .get(absolute - 1)
                    .is_some_and(|b| b.is_ascii_alphanumeric() || *b == b'_');
            let after = &target_body[absolute + needle.len()..];
            let ident: String = after
                .chars()
                .take_while(|c| c.is_ascii_alphanumeric() || *c == '_')
                .collect();
            let declared = declared_numeric_fields
                .as_ref()
                .is_some_and(|fields| fields.contains(&ident));
            if previous_ok
                && !ident.is_empty()
                && !bound_fields.contains(&ident)
                && bound_fields.len() < 8
                && (declared_numeric_fields.is_none() || declared)
            {
                bound_fields.push(ident);
            }
            idx = absolute + needle.len();
        }
    }
    if let Some(fields) = declared_numeric_fields.as_ref() {
        for field in fields {
            if bound_fields.len() >= 8 {
                break;
            }
            if !bound_fields.contains(field) {
                bound_fields.push(field.clone());
            }
        }
    }
    let field_class = |f: &str| -> &'static str {
        let fl = f.to_ascii_lowercase();
        if fl.contains("dust") || fl.contains("remainder") || fl.contains("rounding") {
            "dust"
        } else if fl.contains("oracle")
            || fl.contains("price")
            || fl.contains("twap")
            || fl.contains("lag")
            || fl.contains("timestamp")
        {
            "oracle_lag"
        } else if fl.contains("fee") {
            "fee"
        } else if fl.contains("reserve")
            || fl.contains("balance")
            || fl.contains("liquidity")
            || fl.contains("asset")
            || fl.contains("coin")
            || fl.contains("amount")
            || fl.contains("value")
        {
            "solvency"
        } else {
            "observed_only"
        }
    };
    let mut protocol_bound = String::new();
    if let Some(param) = state_param.as_deref() {
        let fields_note = bound_fields.join(",");
        let classes: Vec<String> = bound_fields
            .iter()
            .map(|f| format!("{f}={}", field_class(f)))
            .collect();
        protocol_bound.push_str(&format!(
            "public fun assert_post_{fn_ident}_protocol_bound(\n"
        ));
        for f in &bound_fields {
            protocol_bound.push_str(&format!("    pre_{param}_{f}: u128,\n"));
            protocol_bound.push_str(&format!("    post_{param}_{f}: u128,\n"));
        }
        protocol_bound.push_str("    fee_paid: u128,\n");
        protocol_bound.push_str("    oracle_lag_ms: u64,\n");
        protocol_bound.push_str(") {\n");
        for f in &bound_fields {
            match field_class(f) {
                "solvency" | "fee" => protocol_bound.push_str(&format!(
                    "    // protocol-bound solvency on the real state field {param}.{f}\n    if (pre_{param}_{f} > 0 && (post_{param}_{f} + fee_paid) < pre_{param}_{f}) {{\n        oracle::crash_because(SHADOW_ERR_STATEFUL_SOLVENCY);\n    }};\n"
                )),
                "dust" => protocol_bound.push_str(&format!(
                    "    // protocol-bound micro-drain dust bound on the real state field {param}.{f}\n    if (post_{param}_{f} > pre_{param}_{f} + (SHADOW_MAX_ROUNDING_DUST as u128)) {{\n        oracle::crash_because(SHADOW_ERR_MICRO_DRAIN_DUST);\n    }};\n"
                )),
                "oracle_lag" => protocol_bound.push_str(&format!(
                    "    // protocol-bound oracle freshness on the real state field {param}.{f}\n    if (oracle_lag_ms > SHADOW_MAX_ORACLE_LAG_MS && post_{param}_{f} < pre_{param}_{f}) {{\n        oracle::crash_because(SHADOW_ERR_ORACLE_STALE);\n    }};\n"
                )),
                _ => protocol_bound.push_str(&format!(
                    "    // observed-only real state field {param}.{f}: recorded, no generic claim fabricated\n"
                )),
            }
        }
        protocol_bound.push_str("}\n\n");
        let classes_note = classes.join(",");
        protocol_bound.push_str(&format!(
            "// state_object={param} bound_fields=[{fields_note}] classification=[{classes_note}]\n"
        ));
    } else {
        protocol_bound.push_str(
            "// state_object=NONE bound_fields=[] (observational harness: no mutable shared object in the target signature; generic solvency only)\n",
        );
    }

    Some(format!(
        "// [SHADOW_STATEFUL_MOVY_HARNESS] mode={mode_tag} target={target_protocol}::{target_module}::{fn_ident}\n\
         // archetype={archetype_id} coupling={coupling_note} verification_rule={rule_note}\n\
         // micro_drain_signal={dominant_note} source={}\n\
         // observation={safe_obs}\n\
         module 0xdeadbeef::shadow_stateful_oracle_{mod_ident};\n\n\
         use 0xdeadbeef::oracle;\n\n\
         const SHADOW_ERR_STATEFUL_SOLVENCY: u64 = 9101;\n\
         const SHADOW_ERR_MICRO_DRAIN_DUST: u64 = 9102;\n\
         const SHADOW_ERR_ORACLE_STALE: u64 = 9103;\n\
         const SHADOW_MAX_ROUNDING_DUST: u64 = {max_dust};\n\
         const SHADOW_MAX_ORACLE_LAG_MS: u64 = {max_oracle_lag_ms};\n\n\
         public fun assert_post_{fn_ident}_solvency(\n\
             pre_reserve: u128,\n\
             post_reserve: u128,\n\
             fee_paid: u128,\n\
             rounding_dust_acc: u64,\n\
             oracle_lag_ms: u64,\n\
         ) {{\n\
             if (pre_reserve > 0 && (post_reserve + fee_paid) < pre_reserve) {{\n\
                 oracle::crash_because(SHADOW_ERR_STATEFUL_SOLVENCY);\n\
             }};\n\
             if (rounding_dust_acc > SHADOW_MAX_ROUNDING_DUST && post_reserve < pre_reserve) {{\n\
                 oracle::crash_because(SHADOW_ERR_MICRO_DRAIN_DUST);\n\
             }};\n\
             if (oracle_lag_ms > SHADOW_MAX_ORACLE_LAG_MS && post_reserve < pre_reserve) {{\n\
                 oracle::crash_because(SHADOW_ERR_ORACLE_STALE);\n\
             }};\n\
         }}\n\
         \n\
         {protocol_bound}",
        src_path.display()
    ))
}

/// Synthesizes a bytecode-/source-grounded `QF_BV256` SMT2 plan enriched with concrete
/// `SignedU256` 10-metric micro-drain bounds, `codex_model_router_8_couplings_specs.json`
/// coupling constraints, and `KNOW-SUI-*` verification-rule provenance (`#91`).
#[allow(clippy::too_many_arguments)]
pub fn synthesize_grounded_smt2_with_accumulation_and_couplings(
    package_path: &Path,
    target_module: &str,
    target_function: &str,
    kuzu_hints: &[String],
    magic_numbers: &[String],
    coupling_id: Option<&str>,
    verification_rule_id: Option<&str>,
    accumulation: Option<&crate::accumulation_engine::TenAccumulationMetrics>,
) -> GroundedSmtPlan {
    let base = synthesize_grounded_smt2_from_source(
        package_path,
        target_module,
        target_function,
        kuzu_hints,
        magic_numbers,
    );
    match base {
        GroundedSmtPlan::Grounded {
            mut smt2,
            source_sha256,
            mut extracted_consts,
            archetype_id,
            bound_target,
            source_path,
        } => {
            let mut extra_comments = Vec::new();
            if let Some(cid) = coupling_id {
                extra_comments.push(format!(";; [COUPLING_BOUND] coupling_id={cid}"));
                extracted_consts.push(format!("coupling:{cid}"));
            }
            if let Some(rid) = verification_rule_id {
                extra_comments.push(format!(";; [VERIFICATION_STORE_RULE] rule_id={rid}"));
                extracted_consts.push(format!("rule:{rid}"));
            }
            if let Some(acc) = accumulation {
                let u256_vec = acc.to_signed_u256_vector();
                let dust_limbs = u256_vec[5].limbs;
                let dominant = acc
                    .dominant_micro_drain_signal()
                    .map(|(k, _)| k)
                    .unwrap_or("NONE");
                extra_comments.push(format!(
                    ";; [ACCUMULATION_10D_SIGNED_U256] dominant={dominant} m1_val={} m6_dust={} m8_ver_mix={} m9_cross_hops={} dust_limbs={:?}",
                    acc.cumulative_value_delta,
                    acc.rounding_remainder_sum,
                    acc.version_mix,
                    acc.cross_protocol_path_count,
                    dust_limbs
                ));
                extracted_consts.push(format!("micro_drain:{dominant}"));
            }
            if !extra_comments.is_empty() {
                smt2 = format!("{}\n{}", extra_comments.join("\n"), smt2);
            }
            GroundedSmtPlan::Grounded {
                smt2,
                source_sha256,
                extracted_consts,
                archetype_id,
                bound_target,
                source_path,
            }
        }
        not_app => not_app,
    }
}

/// Verification plan synthesized by `MarkovInvariantSynthesizer`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SynthesizedVerificationPlan {
    pub archetype_id: String,
    pub target_qualified: String,
    pub observation: String,
    pub smt_plan: GroundedSmtPlan,
    pub priority_score: f64,
    pub steered_by_auto_combo: Option<String>,
    pub markov_p_accept: f64,
    #[serde(default)]
    pub matched_domain_pattern_ids: Vec<String>,
    #[serde(default)]
    pub matched_seed_ids: Vec<String>,
    #[serde(default)]
    pub matched_source_names: Vec<String>,
    #[serde(default)]
    pub matched_coupling_ids: Vec<String>,
    #[serde(default)]
    pub matched_coupling_partners: Vec<String>,
    #[serde(default)]
    pub matched_graphnosis_props: Vec<String>,
    #[serde(default)]
    pub matched_verification_rule_ids: Vec<String>,
    #[serde(default)]
    pub matched_template_ids: Vec<String>,
    #[serde(default)]
    pub matched_template_intents: Vec<String>,
    #[serde(default)]
    pub matched_calibration_ids: Vec<String>,
    #[serde(default)]
    pub matched_796_combo_ids: Vec<String>,
    #[serde(default)]
    pub matched_group1_count: usize,
    #[serde(default)]
    pub kuzu_mapped_templates: Vec<String>,
    #[serde(default)]
    pub recommended_bandit_arm: Option<String>,
    /// Read-only E1 catalog match strength; never a measured reward or evidence score.
    #[serde(default)]
    pub score_bonus: f64,
    #[serde(default)]
    pub custom_movy_oracle_move: Option<String>,
    #[serde(default)]
    pub stateful_movy_harness_move: Option<String>,
    #[serde(default)]
    pub move2024_spec_prove_module: Option<String>,
}

/// Canonical adaptive invariant escalation ladder rotated on `>= 2` consecutive zero-crash cycles (`PKG-20A`).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum AdaptiveInvariantFamily {
    ArithmeticRounding,
    OracleStaleness,
    FlashLoanSolvency,
    SharedObjectVersionSkew,
}

impl AdaptiveInvariantFamily {
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::ArithmeticRounding => "Arithmetic/Rounding",
            Self::OracleStaleness => "Oracle-Staleness",
            Self::FlashLoanSolvency => "Flash-Loan-Solvency",
            Self::SharedObjectVersionSkew => "Shared-Object-Version-Skew",
        }
    }

    pub fn next_in_ladder(self) -> Self {
        match self {
            Self::ArithmeticRounding => Self::OracleStaleness,
            Self::OracleStaleness => Self::FlashLoanSolvency,
            Self::FlashLoanSolvency => Self::SharedObjectVersionSkew,
            Self::SharedObjectVersionSkew => Self::ArithmeticRounding,
        }
    }

    pub fn predicates(self) -> Vec<String> {
        match self {
            Self::ArithmeticRounding => vec![
                "M1_ARITH_SHIFT_ROUNDING_NONZERO".to_string(),
                "M3_SHARE_INFLATION_ROUNDING_FLOOR".to_string(),
            ],
            Self::OracleStaleness => vec![
                "M2_ORACLE_STALENESS_DEPEG_BOUND".to_string(),
                "M6_PYTH_CHECKPOINT_CONFIDENCE_RATIO".to_string(),
            ],
            Self::FlashLoanSolvency => vec![
                "M5_FLASH_LOAN_HOT_POTATO_SOLVENCY".to_string(),
                "M7_CROSS_POOL_RECEIPT_REPAY_CONSERVATION".to_string(),
            ],
            Self::SharedObjectVersionSkew => vec![
                "M8_SHARED_OBJECT_VERSION_SKEW_UPGRADE".to_string(),
                "M9_LEGACY_PACKAGE_MUTABLE_SHARED_DESYNC".to_string(),
            ],
        }
    }
}

/// Per-target adaptive invariant mutation record persisted into `movy_control_<target>.json` (`PKG-20A`).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct AdaptiveInvariantMutationState {
    pub target_name: String,
    pub zero_crash_cycles: u32,
    pub oracle_mutation_generation: u32,
    pub active_family: AdaptiveInvariantFamily,
    pub mutated_predicates: Vec<String>,
}

/// Cross-module sheaf tension hotspot used to steer closed-loop invariant recombination (`PKG-55`).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct SheafTensionHotspot {
    pub source_module: String,
    pub target_module: String,
    /// One of `Decimals` | `FlashLoan-Receipt` | `Oracle-Timestamp` | `Version-Skew`.
    pub interface_kind: String,
    pub tension_score: f64,
    pub adjoint_sensitivity: f64,
    #[serde(default)]
    pub recommended_defect_classes: Vec<String>,
}

/// Strategy pivot / stagnation telemetry emitted by the closed-loop fuzzing orchestrator (`PKG-55`).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct StrategyPivotSignal {
    pub target: String,
    pub executions: u64,
    pub abort_rate: f64,
    pub coverage_hits: u64,
    pub ig_per_sec: f64,
    pub zero_crash_cycles: u32,
    pub stagnant: bool,
    #[serde(default)]
    pub active_strategy_label: String,
}

/// Recombined multi-tier verification plan combining Move 2024 oracle + grounded `QF_BV` 256-bit SMT2 (`PKG-55`).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct RecombinedMultiTierPlan {
    pub recombination_slug: String,
    /// One of `T1_SAME_CHANNEL` | `T2_CROSS_CHANNEL` | `T3_CROSS_PROTOCOL_FLASH_PTB`.
    pub tier: String,
    pub oracle_module_filename: String,
    pub move_oracle_source: String,
    pub smt_plan: GroundedSmtPlan,
    pub composed_predicates: Vec<String>,
    pub selected_interface: String,
    pub sheaf_tension_score: f64,
    pub adjoint_sensitivity: f64,
    pub skipped_falsified_count: usize,
}

/// Restored non-repeating invariant synthesizer steered by `DirichletMarkovPolicy`,
/// `MapElitesArchive`, typed `AutoComboCandidate`s from Neo4j/DualGraph feedback,
/// and the real `DomainKnowledgeIndex` (`94+12+8+8` + `Graphnosis .gai`).
#[derive(Debug, Default, Clone)]
pub struct MarkovInvariantSynthesizer {
    pub emitted_keys: HashSet<String>,
    pub knowledge_index: DomainKnowledgeIndex,
    pub zero_crash_mutation_tracker:
        std::collections::HashMap<String, AdaptiveInvariantMutationState>,
}

impl MarkovInvariantSynthesizer {
    pub fn new() -> Self {
        Self {
            emitted_keys: HashSet::new(),
            knowledge_index: DomainKnowledgeIndex::load_default(),
            zero_crash_mutation_tracker: std::collections::HashMap::new(),
        }
    }

    pub fn with_knowledge_root(root: &Path) -> Self {
        let resolved = DomainKnowledgeIndex::resolve_workspace_root(root);
        Self {
            emitted_keys: HashSet::new(),
            knowledge_index: DomainKnowledgeIndex::load_from_root(&resolved),
            zero_crash_mutation_tracker: std::collections::HashMap::new(),
        }
    }

    /// Observes a target's crash count for one daemon cycle (`PKG-20A`).
    /// When a target records `0 Crashes` for `>= 2` consecutive cycles, rotates/escalates
    /// `active_family` along `Arithmetic/Rounding -> Oracle-Staleness -> Flash-Loan-Solvency -> Shared-Object-Version-Skew`,
    /// increments `oracle_mutation_generation`, and emits fresh family-specific predicates.
    pub fn observe_target_crash_cycle_and_mutate(
        &mut self,
        target_name: &str,
        crashes_observed: u64,
    ) -> AdaptiveInvariantMutationState {
        let key = target_name.trim().to_ascii_lowercase();
        let entry = self
            .zero_crash_mutation_tracker
            .entry(key)
            .or_insert_with(|| AdaptiveInvariantMutationState {
                target_name: target_name.trim().to_string(),
                zero_crash_cycles: 0,
                oracle_mutation_generation: 0,
                active_family: AdaptiveInvariantFamily::ArithmeticRounding,
                mutated_predicates: AdaptiveInvariantFamily::ArithmeticRounding.predicates(),
            });

        if crashes_observed > 0 {
            entry.zero_crash_cycles = 0;
        } else {
            entry.zero_crash_cycles = entry.zero_crash_cycles.saturating_add(1);
            if entry.zero_crash_cycles >= 2 && entry.zero_crash_cycles % 2 == 0 {
                entry.oracle_mutation_generation =
                    entry.oracle_mutation_generation.saturating_add(1);
                entry.active_family = entry.active_family.next_in_ladder();
                entry.mutated_predicates = entry.active_family.predicates();
            }
        }
        entry.clone()
    }

    pub fn current_mutation_state(
        &self,
        target_name: &str,
    ) -> Option<&AdaptiveInvariantMutationState> {
        let key = target_name.trim().to_ascii_lowercase();
        self.zero_crash_mutation_tracker.get(&key)
    }

    /// Selects the highest-priority non-repeating archetype & matched domain catalog pattern for
    /// `seed`, grounds its SMT2 directly against `pkg_path` `.move` source, synthesizes a
    /// target-bound Movy `--extra-sources` oracle when grounded, and returns `SynthesizedVerificationPlan`.
    #[allow(clippy::too_many_arguments)]
    pub fn synthesize_next_plan(
        &mut self,
        pkg_path: &Path,
        seed: &ConcreteExecutionSeed4D,
        policy: &DirichletMarkovPolicy,
        archive: &MapElitesArchive,
        auto_combos: &[AutoComboCandidate],
        kuzu_hints: &[String],
        magic_numbers: &[String],
    ) -> SynthesizedVerificationPlan {
        let target_qualified = format!(
            "{}::{}::{}",
            seed.target_protocol.trim(),
            seed.target_module.trim(),
            seed.target_function.trim()
        );
        let haystack = format!(
            "{} {} {} {}",
            seed.target_protocol,
            seed.target_module,
            seed.target_function,
            kuzu_hints.join(" ")
        )
        .to_ascii_lowercase();

        let markov_p_accept = policy
            .absorption_probabilities_b()
            .map(|b| b[3][1])
            .unwrap_or(0.5);

        let dims = MissionDimensions::new(
            seed.target_protocol.clone(),
            [
                format!("DT_{}", seed.defect_triple_id),
                seed.target_module.clone(),
                seed.target_function.clone(),
            ],
            seed.package_digest.clone(),
            seed.checkpoint.to_string(),
        );
        let archive_frontier_len = archive.pareto_frontier_for_mission(&dims).len();
        let novelty_boost = if archive_frontier_len == 0 {
            0.25
        } else {
            0.05
        };

        let matched_combo = auto_combos.iter().find(|c| {
            let fn_lc = seed.target_function.to_ascii_lowercase();
            let mod_lc = seed.target_module.to_ascii_lowercase();
            c.producer_id.to_ascii_lowercase().contains(&fn_lc)
                || c.propagator_id.to_ascii_lowercase().contains(&fn_lc)
                || c.monetizer_id.to_ascii_lowercase().contains(&fn_lc)
                || c.producer_id.to_ascii_lowercase().contains(&mod_lc)
        });
        let combo_boost = matched_combo
            .map(|c| c.priority_hint.clamp(0.0, 1.0) * 0.35)
            .unwrap_or(0.0);
        let steered_by_auto_combo = matched_combo.map(|c| {
            format!(
                "{} -> {} -> {}",
                c.producer_id, c.propagator_id, c.monetizer_id
            )
        });

        // Query real DomainKnowledgeIndex (`94` catalog + `12` seeds + `8` sources + `8` couplings + Graphnosis)
        let domain_match = self.knowledge_index.match_for_target(
            &seed.target_protocol,
            &seed.target_module,
            &seed.target_function,
            kuzu_hints,
        );

        // Score every fallback archetype, preferring unemitted `(target, archetype)` pairs first
        let mut best_archetype = &INVARIANT_ARCHETYPES[0];
        let mut best_score = f64::NEG_INFINITY;
        for arch in INVARIANT_ARCHETYPES {
            let key = format!("{}::{}", target_qualified, arch.id);
            let already_emitted = self.emitted_keys.contains(&key);
            let kw_hits = arch
                .pattern_keywords
                .iter()
                .filter(|kw| haystack.contains(**kw))
                .count();
            let score = (kw_hits as f64 * 0.35)
                + novelty_boost
                + combo_boost
                + domain_match.score_bonus
                + (markov_p_accept * 0.20)
                - if already_emitted { 2.0 } else { 0.0 };
            if score > best_score {
                best_score = score;
                best_archetype = arch;
            }
        }

        let pkg_leaf = pkg_path.file_name().and_then(|s| s.to_str()).unwrap_or("");
        let mutation_state = self
            .current_mutation_state(&seed.target_protocol)
            .or_else(|| self.current_mutation_state(pkg_leaf))
            .or_else(|| self.current_mutation_state(&seed.target_module))
            .cloned();

        let live_acc = crate::accumulation_engine::TenAccumulationMetrics {
            rounding_remainder_sum: if haystack.contains("round")
                || haystack.contains("fee")
                || haystack.contains("swap")
            {
                100_000
            } else {
                0
            },
            version_mix: if haystack.contains("upgrade") || haystack.contains("v2") {
                2
            } else {
                1
            },
            cross_protocol_path_count: domain_match.matched_coupling_partners.len() as u32,
            ..Default::default()
        };
        let top_coupling_id = domain_match
            .matched_coupling_ids
            .first()
            .map(String::as_str);
        let top_verif_rule_id = domain_match
            .matched_verification_rule_ids
            .first()
            .map(String::as_str);

        let smt_plan = if mutation_state.is_some() {
            synthesize_grounded_smt2_from_source_with_mutation(
                pkg_path,
                &seed.target_module,
                &seed.target_function,
                kuzu_hints,
                magic_numbers,
                mutation_state.as_ref(),
            )
        } else {
            synthesize_grounded_smt2_with_accumulation_and_couplings(
                pkg_path,
                &seed.target_module,
                &seed.target_function,
                kuzu_hints,
                magic_numbers,
                top_coupling_id,
                top_verif_rule_id,
                Some(&live_acc),
            )
        };

        let effective_archetype_id = match &smt_plan {
            GroundedSmtPlan::Grounded { archetype_id, .. } => archetype_id.clone(),
            GroundedSmtPlan::NotApplicable { .. } => domain_match
                .best_archetype_override
                .clone()
                .unwrap_or_else(|| best_archetype.id.to_string()),
        };
        let effective_observation = domain_match
            .best_formal_invariant
            .clone()
            .unwrap_or_else(|| best_archetype.observation_template.to_string());

        let custom_movy_oracle_move = synthesize_movy_extra_source_oracle_with_mutation(
            &seed.target_protocol,
            &seed.target_module,
            &seed.target_function,
            pkg_path,
            &effective_archetype_id,
            &effective_observation,
            &domain_match.matched_pattern_ids,
            mutation_state.as_ref(),
        );
        let stateful_movy_harness_move = synthesize_stateful_movy_oracle_harness(
            &seed.target_protocol,
            &seed.target_module,
            &seed.target_function,
            pkg_path,
            &effective_archetype_id,
            &effective_observation,
            top_coupling_id,
            top_verif_rule_id,
            Some(&live_acc),
        );
        let move2024_spec_prove_module =
            crate::prover_smt::ProverSmtRunner::synthesize_move2024_spec_prove_module(
                pkg_path,
                &seed.target_module,
                &seed.target_function,
                &effective_archetype_id,
                &effective_observation,
                top_coupling_id,
                top_verif_rule_id,
                Some(&live_acc),
            );

        let dedup_key = format!("{}::{}", target_qualified, effective_archetype_id);
        self.emitted_keys.insert(dedup_key);

        SynthesizedVerificationPlan {
            archetype_id: effective_archetype_id,
            target_qualified,
            observation: effective_observation,
            smt_plan,
            priority_score: best_score.clamp(0.0, 3.0),
            steered_by_auto_combo,
            markov_p_accept,
            matched_domain_pattern_ids: domain_match.matched_pattern_ids,
            matched_seed_ids: domain_match.matched_seed_ids,
            matched_source_names: domain_match.matched_source_names,
            matched_coupling_ids: domain_match.matched_coupling_ids,
            matched_coupling_partners: domain_match.matched_coupling_partners,
            matched_graphnosis_props: domain_match.matched_graphnosis_props,
            matched_verification_rule_ids: domain_match.matched_verification_rule_ids,
            matched_template_ids: domain_match.matched_template_ids,
            matched_template_intents: domain_match.matched_template_intents,
            matched_calibration_ids: domain_match.matched_calibration_ids,
            matched_796_combo_ids: domain_match.matched_796_combo_ids,
            matched_group1_count: domain_match.matched_group1_count,
            kuzu_mapped_templates: domain_match.kuzu_mapped_templates,
            recommended_bandit_arm: domain_match.recommended_bandit_arm,
            score_bonus: domain_match.score_bonus,
            custom_movy_oracle_move,
            stateful_movy_harness_move,
            move2024_spec_prove_module,
        }
    }

    /// Loads `StrategyPivotSignal` records from a JSONL file line-by-line, skipping invalid lines fail-closed.
    pub fn load_strategy_pivot_signals(path: &Path) -> Vec<StrategyPivotSignal> {
        let Ok(file) = std::fs::File::open(path) else {
            return Vec::new();
        };
        let reader = std::io::BufReader::new(file);
        let mut signals = Vec::new();
        for line_res in std::io::BufRead::lines(reader) {
            let Ok(line) = line_res else {
                continue;
            };
            let trimmed = line.trim();
            if trimmed.is_empty() {
                continue;
            }
            if let Ok(sig) = serde_json::from_str::<StrategyPivotSignal>(trimmed) {
                signals.push(sig);
            }
        }
        signals
    }

    /// Evaluates a `StrategyPivotSignal` and `SheafTensionHotspot` slice for stagnation,
    /// escalating `active_family` and incrementing `oracle_mutation_generation` when triggered.
    pub fn observe_pivot_and_sheaf_hotspots(
        &mut self,
        target_name: &str,
        pivot: &StrategyPivotSignal,
        hotspots: &[SheafTensionHotspot],
    ) -> AdaptiveInvariantMutationState {
        let key = target_name.trim().to_ascii_lowercase();
        let entry = self
            .zero_crash_mutation_tracker
            .entry(key)
            .or_insert_with(|| AdaptiveInvariantMutationState {
                target_name: target_name.trim().to_string(),
                zero_crash_cycles: 0,
                oracle_mutation_generation: 0,
                active_family: AdaptiveInvariantFamily::ArithmeticRounding,
                mutated_predicates: AdaptiveInvariantFamily::ArithmeticRounding.predicates(),
            });

        entry.zero_crash_cycles = entry.zero_crash_cycles.max(pivot.zero_crash_cycles);

        let should_escalate = pivot.stagnant
            || pivot.zero_crash_cycles >= 2
            || (pivot.executions >= 1000 && pivot.abort_rate > 0.95 && pivot.coverage_hits <= 5)
            || pivot.ig_per_sec < 1e-4;

        if should_escalate {
            entry.oracle_mutation_generation = entry.oracle_mutation_generation.saturating_add(1);
            entry.active_family = entry.active_family.next_in_ladder();
            let mut preds = entry.active_family.predicates();
            if let Some(top_hotspot) = hotspots.iter().max_by(|a, b| {
                let sa = a.tension_score * (1.0 + a.adjoint_sensitivity);
                let sb = b.tension_score * (1.0 + b.adjoint_sensitivity);
                sa.total_cmp(&sb)
            }) {
                for dc in &top_hotspot.recommended_defect_classes {
                    if !preds.contains(dc) {
                        preds.push(dc.clone());
                    }
                }
            }
            entry.mutated_predicates = preds;
        }

        entry.clone()
    }

    /// Synthesizes a closed-loop recombined Move-2024 oracle + grounded `QF_BV` 256-bit SMT2 theorem,
    /// skipping any slug in `falsified_slugs` (`UNPROVEN != FALSIFIED`).
    #[allow(clippy::too_many_arguments)]
    pub fn synthesize_recombined_oracle_and_smt2(
        &mut self,
        pkg_path: &Path,
        seed: &ConcreteExecutionSeed4D,
        pivot: Option<&StrategyPivotSignal>,
        hotspots: &[SheafTensionHotspot],
        falsified_slugs: &HashSet<String>,
        kuzu_hints: &[String],
        magic_numbers: &[String],
    ) -> RecombinedMultiTierPlan {
        let pkg_leaf = pkg_path.file_name().and_then(|s| s.to_str()).unwrap_or("");

        let mutation_state = if let Some(p) = pivot {
            Some(self.observe_pivot_and_sheaf_hotspots(&seed.target_protocol, p, hotspots))
        } else {
            self.current_mutation_state(&seed.target_protocol)
                .or_else(|| self.current_mutation_state(pkg_leaf))
                .or_else(|| self.current_mutation_state(&seed.target_module))
                .cloned()
        };

        let mutation_gen = mutation_state
            .as_ref()
            .map(|m| {
                if m.zero_crash_cycles >= 2 {
                    m.oracle_mutation_generation.max(m.zero_crash_cycles / 2)
                } else {
                    m.oracle_mutation_generation
                }
            })
            .unwrap_or(0);

        let mut skipped_falsified_count = 0usize;
        let mut ranked_hotspots: Vec<&SheafTensionHotspot> = hotspots.iter().collect();
        ranked_hotspots.sort_by(|a, b| {
            let sa = a.tension_score * (1.0 + a.adjoint_sensitivity);
            let sb = b.tension_score * (1.0 + b.adjoint_sensitivity);
            sb.total_cmp(&sa)
        });

        let mut selected: Option<(
            String,
            &'static str,
            String,
            f64,
            f64,
            Vec<String>,
            String,
            String,
        )> = None;

        for h in ranked_hotspots {
            let iface = normalize_interface_kind(&h.interface_kind);
            let tier = classify_recombination_tier(
                &h.source_module,
                &h.target_module,
                iface,
                h.tension_score,
                h.adjoint_sensitivity,
                mutation_gen,
            );
            let base_slug =
                build_recombination_base_slug(&h.source_module, &h.target_module, iface);
            let slug = format!("{}_{}_g{}", base_slug, tier_short_tag(tier), mutation_gen);
            if falsified_slugs.contains(&slug) || falsified_slugs.contains(&base_slug) {
                skipped_falsified_count += 1;
                continue;
            }
            selected = Some((
                slug,
                tier,
                iface.to_string(),
                h.tension_score,
                h.adjoint_sensitivity,
                h.recommended_defect_classes.clone(),
                h.source_module.clone(),
                h.target_module.clone(),
            ));
            break;
        }

        let (
            recombination_slug,
            tier,
            selected_interface,
            sheaf_tension_score,
            adjoint_sensitivity,
            hotspot_defects,
            src_mod,
            dst_mod,
        ) = match selected {
            Some(v) => v,
            None => {
                // Fallback to DomainKnowledgeIndex + escalation family, cycling interfaces to avoid falsified_slugs
                let domain_match = self.knowledge_index.match_for_target(
                    &seed.target_protocol,
                    &seed.target_module,
                    &seed.target_function,
                    kuzu_hints,
                );
                let interfaces = [
                    "Decimals",
                    "Oracle-Timestamp",
                    "FlashLoan-Receipt",
                    "Version-Skew",
                ];
                let start_idx = match mutation_state.as_ref().map(|m| m.active_family) {
                    Some(AdaptiveInvariantFamily::ArithmeticRounding) | None => 0,
                    Some(AdaptiveInvariantFamily::OracleStaleness) => 1,
                    Some(AdaptiveInvariantFamily::FlashLoanSolvency) => 2,
                    Some(AdaptiveInvariantFamily::SharedObjectVersionSkew) => 3,
                };
                let partner_mod = domain_match
                    .matched_coupling_partners
                    .first()
                    .cloned()
                    .unwrap_or_else(|| seed.target_module.clone());
                let mut chosen = None;
                for offset in 0..interfaces.len() {
                    let iface = interfaces[(start_idx + offset) % interfaces.len()];
                    let tier = classify_recombination_tier(
                        &seed.target_module,
                        &partner_mod,
                        iface,
                        0.5,
                        0.25,
                        mutation_gen,
                    );
                    let base_slug =
                        build_recombination_base_slug(&seed.target_module, &partner_mod, iface);
                    let slug = format!("{}_{}_g{}", base_slug, tier_short_tag(tier), mutation_gen);
                    if falsified_slugs.contains(&slug) || falsified_slugs.contains(&base_slug) {
                        skipped_falsified_count += 1;
                        continue;
                    }
                    chosen = Some((
                        slug,
                        tier,
                        iface.to_string(),
                        0.5,
                        0.25,
                        domain_match.matched_pattern_ids.clone(),
                        seed.target_module.clone(),
                        partner_mod.clone(),
                    ));
                    break;
                }
                chosen.unwrap_or_else(|| {
                    let iface = interfaces[start_idx];
                    let tier = classify_recombination_tier(
                        &seed.target_module,
                        &partner_mod,
                        iface,
                        0.5,
                        0.25,
                        mutation_gen,
                    );
                    let base_slug =
                        build_recombination_base_slug(&seed.target_module, &partner_mod, iface);
                    let mut suffix = mutation_gen.saturating_add(1);
                    let mut slug = format!("{}_{}_g{}", base_slug, tier_short_tag(tier), suffix);
                    while falsified_slugs.contains(&slug) {
                        skipped_falsified_count += 1;
                        suffix = suffix.saturating_add(1);
                        slug = format!("{}_{}_g{}", base_slug, tier_short_tag(tier), suffix);
                    }
                    (
                        slug,
                        tier,
                        iface.to_string(),
                        0.5,
                        0.25,
                        domain_match.matched_pattern_ids,
                        seed.target_module.clone(),
                        partner_mod,
                    )
                })
            }
        };

        let mut composed_predicates =
            interface_predicates(&selected_interface, mutation_state.as_ref());
        for dc in hotspot_defects {
            if !composed_predicates.contains(&dc) {
                composed_predicates.push(dc);
            }
        }

        let oracle_module_filename = format!("shadow_oracle_{recombination_slug}.move");
        let move_oracle_source = build_recombined_move_oracle(
            seed,
            &recombination_slug,
            tier,
            &selected_interface,
            &src_mod,
            &dst_mod,
            sheaf_tension_score,
            adjoint_sensitivity,
            mutation_gen,
            &composed_predicates,
        );

        let smt_plan = synthesize_recombined_grounded_smt2(
            pkg_path,
            seed,
            &recombination_slug,
            tier,
            &selected_interface,
            &src_mod,
            &dst_mod,
            mutation_gen,
            &composed_predicates,
            kuzu_hints,
            magic_numbers,
        );

        let dedup_key = format!(
            "{}::{}::{}::{}",
            seed.target_protocol.trim(),
            seed.target_module.trim(),
            seed.target_function.trim(),
            recombination_slug
        );
        self.emitted_keys.insert(dedup_key);

        RecombinedMultiTierPlan {
            recombination_slug,
            tier: tier.to_string(),
            oracle_module_filename,
            move_oracle_source,
            smt_plan,
            composed_predicates,
            selected_interface,
            sheaf_tension_score,
            adjoint_sensitivity,
            skipped_falsified_count,
        }
    }
}

fn normalize_interface_kind(raw: &str) -> &'static str {
    let lc = raw.trim().to_ascii_lowercase();
    if lc.contains("flash") || lc.contains("receipt") {
        "FlashLoan-Receipt"
    } else if lc.contains("oracle") || lc.contains("timestamp") || lc.contains("stale") {
        "Oracle-Timestamp"
    } else if lc.contains("version") || lc.contains("skew") {
        "Version-Skew"
    } else {
        "Decimals"
    }
}

fn classify_recombination_tier(
    source_module: &str,
    target_module: &str,
    interface_kind: &str,
    tension_score: f64,
    adjoint_sensitivity: f64,
    mutation_gen: u32,
) -> &'static str {
    if interface_kind == "FlashLoan-Receipt"
        || interface_kind == "Version-Skew"
        || (source_module != target_module
            && (adjoint_sensitivity >= 0.5 || tension_score >= 0.8 || mutation_gen >= 2))
    {
        "T3_CROSS_PROTOCOL_FLASH_PTB"
    } else if source_module != target_module
        || interface_kind == "Oracle-Timestamp"
        || mutation_gen >= 1
    {
        "T2_CROSS_CHANNEL"
    } else {
        "T1_SAME_CHANNEL"
    }
}

fn tier_short_tag(tier: &str) -> &'static str {
    match tier {
        "T3_CROSS_PROTOCOL_FLASH_PTB" => "t3",
        "T2_CROSS_CHANNEL" => "t2",
        _ => "t1",
    }
}

fn build_recombination_base_slug(
    source_module: &str,
    target_module: &str,
    interface_kind: &str,
) -> String {
    let s = sanitize_move_ident(source_module);
    let t = sanitize_move_ident(target_module);
    let i = sanitize_move_ident(interface_kind);
    format!("{s}_{t}_{i}")
}

fn interface_predicates(
    interface_kind: &str,
    mutation_state: Option<&AdaptiveInvariantMutationState>,
) -> Vec<String> {
    let mut preds = match interface_kind {
        "FlashLoan-Receipt" => vec![
            "SHEAF_FLASH_RECEIPT_POOL_ID_BIJECTION".to_string(),
            "SHEAF_FLASH_REPAY_PRINCIPAL_PLUS_FEE".to_string(),
        ],
        "Oracle-Timestamp" => vec![
            "SHEAF_ORACLE_PUBLISH_CLOCK_STALENESS".to_string(),
            "SHEAF_ORACLE_CONF_RATIO_BPS_BOUND".to_string(),
        ],
        "Version-Skew" => vec![
            "SHEAF_VERSION_SKEW_V1_V2_ASSERT".to_string(),
            "SHEAF_SHARED_OBJECT_MIGRATION_GUARD".to_string(),
        ],
        _ => vec![
            "SHEAF_DECIMALS_Q64_64_SCALE_DRIFT".to_string(),
            "SHEAF_DECIMALS_ROUNDING_CONSERVATION".to_string(),
        ],
    };
    if let Some(ms) = mutation_state {
        for p in &ms.mutated_predicates {
            if !preds.contains(p) {
                preds.push(p.clone());
            }
        }
    }
    preds
}

#[allow(clippy::too_many_arguments)]
fn build_recombined_move_oracle(
    seed: &ConcreteExecutionSeed4D,
    slug: &str,
    tier: &str,
    interface_kind: &str,
    src_mod: &str,
    dst_mod: &str,
    tension_score: f64,
    adjoint_sensitivity: f64,
    mutation_gen: u32,
    composed_predicates: &[String],
) -> String {
    let fn_ident = sanitize_move_ident(&seed.target_function);
    let preds_joined = composed_predicates.join(", ");
    let (extra_params, interface_check) = match interface_kind {
        "FlashLoan-Receipt" => (
            "receipt_pool_id: u64, expected_pool_id: u64, borrowed_amount: u64, repaid_amount: u64, fee_amount: u64",
            "        if (receipt_pool_id != expected_pool_id || repaid_amount < borrowed_amount + fee_amount) {\n\
                         oracle::crash_because(SHADOW_ERR_INVARIANT_BREACH);\n\
                     };",
        ),
        "Oracle-Timestamp" => (
            "clock_ms: u64, publish_ms: u64, max_staleness_ms: u64, conf_bps: u64, max_conf_bps: u64",
            "        if (clock_ms < publish_ms || (clock_ms - publish_ms) > max_staleness_ms || conf_bps > max_conf_bps) {\n\
                         oracle::crash_because(SHADOW_ERR_INVARIANT_BREACH);\n\
                     };",
        ),
        "Version-Skew" => (
            "object_version: u64, expected_package_version: u64, legacy_epoch: u64, current_epoch: u64",
            "        if (object_version != expected_package_version || legacy_epoch > current_epoch) {\n\
                         oracle::crash_because(SHADOW_ERR_INVARIANT_BREACH);\n\
                     };",
        ),
        _ => (
            "q64_scaled_out: u64, expected_scaled_out: u64, scale_drift_bps: u64, max_drift_bps: u64",
            "        if (q64_scaled_out > expected_scaled_out || scale_drift_bps > max_drift_bps) {\n\
                         oracle::crash_because(SHADOW_ERR_INVARIANT_BREACH);\n\
                     };",
        ),
    };

    format!(
        "// [SHADOW_RECOMBINED_MOVY_ORACLE] target={}::{}::{}\n\
         // slug={slug} tier={tier} interface={interface_kind} edge={src_mod}->{dst_mod}\n\
         // tension={tension_score:.4} adjoint_sensitivity={adjoint_sensitivity:.4}\n\
         // predicates=[{preds_joined}]\n\
         module 0xdeadbeef::shadow_oracle_{slug};\n\n\
         use 0xdeadbeef::oracle;\n\n\
         const SHADOW_ERR_INVARIANT_BREACH: u64 = 9001;\n\
         const SHADOW_MUTATION_GEN: u64 = {mutation_gen};\n\n\
         public fun movy_pre_{fn_ident}(pre_metric: u64): u64 {{\n\
             pre_metric\n\
         }}\n\n\
         public fun movy_post_{fn_ident}(\n\
             pre_metric: u64,\n\
             post_metric: u64,\n\
             invariant_holds: bool,\n\
             {extra_params}\n\
         ) {{\n\
             if (!invariant_holds || (pre_metric > 0 && post_metric == 0)) {{\n\
                 oracle::crash_because(SHADOW_ERR_INVARIANT_BREACH);\n\
             }};\n\
         {interface_check}\n\
         }}\n",
        seed.target_protocol.trim(),
        seed.target_module.trim(),
        seed.target_function.trim(),
    )
}

#[allow(clippy::too_many_arguments)]
fn synthesize_recombined_grounded_smt2(
    pkg_path: &Path,
    seed: &ConcreteExecutionSeed4D,
    slug: &str,
    tier: &str,
    interface_kind: &str,
    src_mod: &str,
    dst_mod: &str,
    mutation_gen: u32,
    composed_predicates: &[String],
    kuzu_hints: &[String],
    magic_numbers: &[String],
) -> GroundedSmtPlan {
    let Some((src_path, full_src)) =
        find_target_move_source(pkg_path, &seed.target_module, &seed.target_function)
    else {
        return GroundedSmtPlan::NotApplicable {
            reason: format!(
                "No target .move source found in '{}' for {}::{}",
                pkg_path.display(),
                seed.target_module,
                seed.target_function
            ),
        };
    };

    let body = match extract_move_function_body(&full_src, &seed.target_function) {
        Some(b) => b,
        None => {
            return GroundedSmtPlan::NotApplicable {
                reason: format!(
                    "Function '{}' not found in '{}' (refusing ungrounded fallback template)",
                    seed.target_function,
                    src_path.display()
                ),
            };
        }
    };

    let mut hasher = Sha256::new();
    hasher.update(full_src.as_bytes());
    let source_sha256 = format!("{:x}", hasher.finalize());
    let bound_target = format!(
        "{}::{}",
        seed.target_module.trim(),
        seed.target_function.trim()
    );
    let consts = extract_decimal_constants(&body);
    let max_items = resolve_synth_max_items();
    let mut extracted_consts: Vec<String> = consts
        .iter()
        .take(max_items)
        .map(|c| format!("const={c}"))
        .collect();
    extracted_consts.push(format!("recombination_slug={slug}"));
    extracted_consts.push(format!("tier={tier}"));
    extracted_consts.push(format!("interface={interface_kind}"));
    extracted_consts.push(format!("mutation_gen={mutation_gen}"));

    let hint_note = if kuzu_hints.is_empty() {
        "none".to_string()
    } else {
        kuzu_hints
            .iter()
            .take(max_items)
            .cloned()
            .collect::<Vec<_>>()
            .join("; ")
    };
    let magic_note = if magic_numbers.is_empty() {
        "none".to_string()
    } else {
        magic_numbers
            .iter()
            .take(max_items)
            .cloned()
            .collect::<Vec<_>>()
            .join(", ")
    };
    let preds_note = composed_predicates.join(", ");

    let interface_smt_body = match interface_kind {
        "FlashLoan-Receipt" => {
            let fee_bps = consts
                .iter()
                .copied()
                .find(|&c| c > 0 && c <= 1000)
                .unwrap_or(30);
            let min_borrow = 1000u64
                .saturating_sub((mutation_gen as u64).min(5) * 100)
                .max(100);
            format!(
                "(declare-const receipt_pool_id (_ BitVec 256))\n\
                 (declare-const expected_pool_id (_ BitVec 256))\n\
                 (declare-const borrowed_amount (_ BitVec 256))\n\
                 (declare-const repaid_amount (_ BitVec 256))\n\
                 (declare-const fee_amount (_ BitVec 256))\n\
                 (assert (bvuge borrowed_amount (_ bv{min_borrow} 256)))\n\
                 (assert (= fee_amount (bvudiv (bvmul borrowed_amount (_ bv{fee_bps} 256)) (_ bv10000 256))))\n\
                 (assert (or (not (= receipt_pool_id expected_pool_id)) (bvult repaid_amount (bvadd borrowed_amount fee_amount))))\n"
            )
        }
        "Oracle-Timestamp" => {
            let max_stale = 60_000u64
                .saturating_sub((mutation_gen as u64).min(5) * 5_000)
                .max(5_000);
            let max_conf_bps = 200u64
                .saturating_sub((mutation_gen as u64).min(5) * 20)
                .max(25);
            format!(
                "(declare-const clock_ms (_ BitVec 256))\n\
                 (declare-const publish_ms (_ BitVec 256))\n\
                 (declare-const conf_bps (_ BitVec 256))\n\
                 (assert (bvuge clock_ms publish_ms))\n\
                 (assert (or (bvugt (bvsub clock_ms publish_ms) (_ bv{max_stale} 256)) (bvugt conf_bps (_ bv{max_conf_bps} 256))))\n"
            )
        }
        "Version-Skew" => {
            let min_ver = 1u64.saturating_add(mutation_gen as u64);
            format!(
                "(declare-const object_version (_ BitVec 256))\n\
                 (declare-const package_version (_ BitVec 256))\n\
                 (assert (bvuge package_version (_ bv{min_ver} 256)))\n\
                 (assert (not (= object_version package_version)))\n"
            )
        }
        _ => {
            let scale_shift = extract_shift_amount(&body).unwrap_or(64).clamp(1, 255);
            let max_drift_bps = 50u64
                .saturating_sub((mutation_gen as u64).min(4) * 10)
                .max(5);
            format!(
                "(declare-const raw_amount (_ BitVec 256))\n\
                 (declare-const scaled_amount (_ BitVec 256))\n\
                 (declare-const expected_scaled (_ BitVec 256))\n\
                 (assert (bvugt raw_amount (_ bv0 256)))\n\
                 (assert (= expected_scaled (bvshl raw_amount (_ bv{scale_shift} 256))))\n\
                 (assert (bvugt (bvsub expected_scaled scaled_amount) (bvudiv (bvmul expected_scaled (_ bv{max_drift_bps} 256)) (_ bv10000 256))))\n"
            )
        }
    };

    let smt2 = format!(
        ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=RECOMBINED_{interface_kind}\n\
         ;; source_sha256: {source_sha256}\n\
         ;; source_path: {}\n\
         ;; recombination_slug: {slug} tier={tier} edge={src_mod}->{dst_mod}\n\
         ;; adaptive_mutation_gen={mutation_gen} predicates=[{preds_note}]\n\
         ;; kuzu_hints: {hint_note}\n\
         ;; magic_numbers: {magic_note}\n\
         (set-logic QF_BV)\n\
         {interface_smt_body}\
         (check-sat)\n\
         (get-model)\n",
        src_path.display()
    );

    GroundedSmtPlan::Grounded {
        smt2,
        source_sha256,
        extracted_consts,
        archetype_id: format!(
            "RECOMBINED_{}",
            sanitize_move_ident(interface_kind).to_ascii_uppercase()
        ),
        bound_target,
        source_path: src_path.display().to_string(),
    }
}

// PKG162-ALGEBRA-B: thin re-export caller - the keyword-free QF_BV256-vs-Z ring
// divergence with Stern-Brocot/2D-lattice rounding resonance lives in the wired
// ring_resonance module of this crate (single-writer provenance unchanged).
pub use crate::ring_resonance::{
    analyze_ring_divergence, apply_ring_divergence_production_activation, extract_ring_op_trace,
    parse_ring_expr_from_smt2, stern_brocot_best_rational, stern_brocot_path_approximations,
    verify_ring_divergence_control_artifact, verify_ring_gate_b_receipt, RingDivergenceAnalysis,
    RingDivergenceError, RingDivergenceKind, RingDivergenceRequest, RingDivergenceWitness,
    RingExpr, RingOpTraceEntry, RingResonanceLatticePoint, RingSemanticsOp,
    SternBrocotApproximation, SternBrocotError, SternBrocotResult, SternBrocotStatus,
    PKG162_RING_DIVERGENCE_ACTIVATION_GATE, PKG162_RING_DIVERGENCE_ARTIFACT_VERSION,
    PKG162_RING_DIVERGENCE_CONTROL_CHANNEL, PKG162_RING_DIVERGENCE_DEFAULT_LATTICE_POINTS,
    PKG162_RING_DIVERGENCE_DEFAULT_LATTICE_STRIDE, PKG162_RING_DIVERGENCE_DEFAULT_SB_MAX_DEN,
    PKG162_RING_DIVERGENCE_DEFAULT_SB_MAX_ITERATIONS, PKG162_RING_DIVERGENCE_EVIDENCE_CLASS,
    PKG162_RING_DIVERGENCE_SCHEMA_VERSION, PKG162_RING_GATE_B_RECEIPT_SCHEMA_VERSION,
};

#[cfg(test)]
mod tests {

    use super::*;

    #[test]
    fn module_declarations_accept_whitespace_and_ignore_block_comments() {
        let source = "module\ncetus::pool {\n    public struct Pool { reserve: u64 }\n    public fun swap(pool: &mut Pool) { pool.reserve; }\n}\n/* module old::pool { public fun swap() {} } */\n";
        assert_eq!(module_declarations(source), vec!["cetus::pool".to_string()]);
        assert!(target_module_matches(source, "pool"));
    }

    #[test]
    fn struct_declaration_inside_string_is_not_grounded() {
        let source = r#"module cetus::pool {
    public fun swap(pool: &mut Pool) { let fake = b"struct Pool { reserve: u64 }"; }
}
"#;
        assert!(extract_numeric_state_fields(source, "&mut Pool").is_none());
    }

    #[test]
    fn qualified_state_type_preserves_module_identity() {
        let source = "module cetus::pool {
    public struct Pool { reserve: u64, fee_bps: u64 }
    public fun swap(pool: &mut Pool) { pool.reserve; }
}
";
        // a qualified state type of THIS module binds to the local struct
        assert_eq!(
            extract_numeric_state_fields(source, "cetus::pool::Pool"),
            Some(vec!["reserve".to_string(), "fee_bps".to_string()])
        );
        assert_eq!(
            extract_numeric_state_fields(source, "0x1eab::pool::Pool"),
            Some(vec!["reserve".to_string(), "fee_bps".to_string()])
        );
        // a FOREIGN module's same-named struct must fail closed (identity preserved,
        // never silently rebound to the local leaf name)
        assert!(extract_numeric_state_fields(source, "0x2::balance::Pool").is_none());
        assert!(extract_numeric_state_fields(source, "&mut 0x2::balance::Pool").is_none());
        assert!(extract_numeric_state_fields(source, "vault::Pool").is_none());
        // an unqualified local state type keeps binding (current behavior)
        assert_eq!(
            extract_numeric_state_fields(source, "&mut Pool"),
            Some(vec!["reserve".to_string(), "fee_bps".to_string()])
        );
    }

    #[test]
    fn adaptive_zero_crash_mutation_tightens_qf_bv_256_bounds_in_smt2_and_oracle() {
        let tmp =
            std::env::temp_dir().join(format!("shadow_pkg47_adaptive_smt_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(tmp.join("sources")).expect("create sources");
        std::fs::write(
            tmp.join("Move.toml"),
            "[package]\nname = \"demo_swap\"\nedition = \"2024.beta\"\n",
        )
        .expect("write Move.toml");
        std::fs::write(
            tmp.join("sources").join("pool.move"),
            "module demo_swap::pool {\n\
                 public fun swap_fee(amount_in: u64): u64 {\n\
                     (amount_in * 30) / 10000\n\
                 }\n\
                 public fun checked_shlw(n: u256): u256 {\n\
                     let mask = 0xffffffffffffffff << 192;\n\
                     if (n > mask) { abort 1 };\n\
                     n << 64\n\
                 }\n\
             }\n",
        )
        .expect("write pool.move");

        let mut synth = MarkovInvariantSynthesizer::with_knowledge_root(Path::new("."));
        let policy = DirichletMarkovPolicy::default();
        let archive = MapElitesArchive::default();
        let seed_swap = ConcreteExecutionSeed4D::new_canonical(
            "demo_swap",
            "pool",
            "swap_fee",
            "0x1111",
            341_905_794,
            1,
            0,
        );

        let plan_gen0 =
            synth.synthesize_next_plan(&tmp, &seed_swap, &policy, &archive, &[], &[], &[]);
        let smt_gen0 = plan_gen0.smt_plan.smt2_str().expect("grounded gen0 smt2");
        assert!(smt_gen0.contains("(assert (bvuge amount_in (_ bv1000 256)))"));
        assert!(!smt_gen0.contains("adaptive_mutation_gen="));

        // Simulate 2 consecutive zero-crash cycles -> mutation generation 1
        let _ = synth.observe_target_crash_cycle_and_mutate("demo_swap", 0);
        let state_gen1 = synth.observe_target_crash_cycle_and_mutate("demo_swap", 0);
        assert_eq!(state_gen1.zero_crash_cycles, 2);
        assert_eq!(state_gen1.oracle_mutation_generation, 1);

        let plan_gen1 =
            synth.synthesize_next_plan(&tmp, &seed_swap, &policy, &archive, &[], &[], &[]);
        let smt_gen1 = plan_gen1.smt_plan.smt2_str().expect("grounded gen1 smt2");
        assert_ne!(
            smt_gen0, smt_gen1,
            "SMT2 must mutate after >= 2 zero-crash cycles"
        );
        assert!(smt_gen1.contains("adaptive_mutation_gen=1"));
        assert!(
            smt_gen1.contains("(assert (bvuge amount_in (_ bv500 256)))"),
            "min_lot QF_BV 256 lower bound must tighten from 1000 -> 500 on gen=1:\n{smt_gen1}"
        );
        assert!(
            !smt_gen1.contains("(assert (bvule amount_in (_ bv1000000000000000000 256)))"),
            "amount_in QF_BV 256 upper bound must tighten on gen=1"
        );
        let oracle_src = plan_gen1
            .custom_movy_oracle_move
            .as_deref()
            .expect("oracle move source");
        assert!(oracle_src.contains("SHADOW_MUTATION_GEN: u64 = 1"));

        // Also verify Q64.64 shift QF_BV 256 mutation
        let shlw_gen0 =
            synthesize_grounded_smt2_from_source(&tmp, "pool", "checked_shlw", &[], &[]);
        let shlw_gen1 = synthesize_grounded_smt2_from_source_with_mutation(
            &tmp,
            "pool",
            "checked_shlw",
            &[],
            &[],
            Some(&state_gen1),
        );
        assert_ne!(shlw_gen0.smt2_str(), shlw_gen1.smt2_str());
        assert!(shlw_gen1
            .smt2_str()
            .unwrap()
            .contains("(assert (bvuge pre_val (bvshl (_ bv1 256) (_ bv184 256))))"));

        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn bq_backup_dir_skips_empty_dir_and_loads_direct_data_root() {
        let tmp =
            std::env::temp_dir().join(format!("shadow_domain_root_direct_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(tmp.join("knowledge").join("seed")).unwrap();
        std::fs::create_dir_all(tmp.join("cloud_results_backup").join("bigquery")).unwrap();
        std::fs::write(
            tmp.join("knowledge").join("seed").join("cap.json"),
            r#"{"id":"KNOW-CAP-1","kind":"invariant","title":"Cap","summary":"Cap","domains":["access_control"]}"#,
        )
        .unwrap();
        std::fs::write(
            tmp.join("cloud_results_backup").join("bigquery").join("domain_group1_move_findings.json"),
            r#"[{"finding_id":"F1","pattern_code":"DOM-CAP-1","protocol_name":"DeepBook_v3","module_name":"balance_manager","function_name":"mint_deposit_cap","move_defect_class":"C1","touch_channel":"Berechtigung","severity":"HIGH","formal_invariant":"check","source_archive":"test"}]"#,
        )
        .unwrap();

        let idx = DomainKnowledgeIndex::load_from_root(&tmp);
        assert_eq!(idx.seed_records.len(), 1);
        assert_eq!(idx.group1_findings.len(), 1);

        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn deepbook_mint_deposit_cap_with_kuzu_w1_w6_hints_matches_domain_knowledge() {
        let root = DomainKnowledgeIndex::resolve_workspace_root(Path::new("."));
        let idx = DomainKnowledgeIndex::load_from_root(&root);
        let summary = idx.match_for_target(
            "DeepBook_v3",
            "balance_manager",
            "mint_deposit_cap",
            &[
                "W1_UNCHECKED_SHARED_OBJECT:BalanceManager".to_string(),
                "W6_CAPABILITY_LEAK:DepositCap".to_string(),
            ],
        );
        assert!(
            !summary.matched_pattern_ids.is_empty(),
            "Expected catalog pattern match with Kuzu W1/W6 hints, got {:?}",
            summary.matched_pattern_ids
        );
        assert!(
            summary.recommended_bandit_arm.is_some(),
            "Expected recommended_bandit_arm for DeepBook_v3::balance_manager::mint_deposit_cap"
        );
        assert!(
            !summary.matched_seed_ids.is_empty(),
            "Expected matched seed invariants for DeepBook_v3::balance_manager::mint_deposit_cap"
        );
        assert!(!summary.matched_template_ids.is_empty());
        assert!(!summary.matched_796_combo_ids.is_empty());
    }

    #[test]
    fn closed_loop_pivot_and_sheaf_recombination_mutates_oracle_and_smt2_and_skips_falsified() {
        let tmp =
            std::env::temp_dir().join(format!("shadow_pkg55_recombine_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(tmp.join("sources")).expect("create sources");
        std::fs::write(
            tmp.join("Move.toml"),
            "[package]\nname = \"scallop_demo\"\nedition = \"2024.beta\"\n",
        )
        .expect("write Move.toml");
        std::fs::write(
            tmp.join("sources").join("pool.move"),
            "module scallop_demo::pool {\n\
                 public fun swap_fee(amount_in: u64): u64 {\n\
                     (amount_in * 30) / 10000\n\
                 }\n\
             }\n",
        )
        .expect("write pool.move");

        // Write JSONL pivot file with one invalid line + one valid stagnant line
        let pivot_path = tmp.join("strategy_pivots.jsonl");
        std::fs::write(
            &pivot_path,
            "{invalid_json}\n\
             {\"target\":\"scallop_demo\",\"executions\":1500,\"abort_rate\":0.99,\"coverage_hits\":2,\"ig_per_sec\":0.00001,\"zero_crash_cycles\":2,\"stagnant\":true,\"active_strategy_label\":\"fn-filter-swap-borrow\"}\n",
        )
        .expect("write pivot jsonl");

        let signals = MarkovInvariantSynthesizer::load_strategy_pivot_signals(&pivot_path);
        assert_eq!(
            signals.len(),
            1,
            "invalid JSONL lines must be skipped fail-closed"
        );
        let pivot = &signals[0];

        let hotspots = vec![
            SheafTensionHotspot {
                source_module: "pool".to_string(),
                target_module: "flash_vault".to_string(),
                interface_kind: "FlashLoan-Receipt".to_string(),
                tension_score: 0.92,
                adjoint_sensitivity: 0.65,
                recommended_defect_classes: vec!["FLASH_01_HOT_POTATO_EVASION".to_string()],
            },
            SheafTensionHotspot {
                source_module: "pool".to_string(),
                target_module: "pyth_adapter".to_string(),
                interface_kind: "Oracle-Timestamp".to_string(),
                tension_score: 0.78,
                adjoint_sensitivity: 0.30,
                recommended_defect_classes: vec!["ORACLE_01_CONFIDENCE_LAG".to_string()],
            },
        ];

        let mut synth = MarkovInvariantSynthesizer::with_knowledge_root(Path::new("."));
        let seed = ConcreteExecutionSeed4D::new_canonical(
            "scallop_demo",
            "pool",
            "swap_fee",
            "0x2222",
            341_905_794,
            1,
            0,
        );

        // Baseline Gen0 plan for comparison
        let gen0_plan = synthesize_grounded_smt2_from_source(&tmp, "pool", "swap_fee", &[], &[]);
        let gen0_smt = gen0_plan.smt2_str().expect("gen0 smt");

        // First recombined plan (with pivot escalation -> gen1, selects highest tension FlashLoan-Receipt)
        let falsified_empty = HashSet::new();
        let plan1 = synth.synthesize_recombined_oracle_and_smt2(
            &tmp,
            &seed,
            Some(pivot),
            &hotspots,
            &falsified_empty,
            &[],
            &[],
        );
        assert_eq!(plan1.selected_interface, "FlashLoan-Receipt");
        assert_eq!(plan1.tier, "T3_CROSS_PROTOCOL_FLASH_PTB");
        assert_eq!(plan1.skipped_falsified_count, 0);
        assert!(plan1.move_oracle_source.contains(&format!(
            "module 0xdeadbeef::shadow_oracle_{};",
            plan1.recombination_slug
        )));
        assert!(plan1
            .move_oracle_source
            .contains("SHADOW_MUTATION_GEN: u64 = 1"));
        assert!(plan1
            .move_oracle_source
            .contains("receipt_pool_id != expected_pool_id"));

        let smt1 = plan1.smt_plan.smt2_str().expect("grounded recombined smt1");
        assert!(smt1.contains(";; [BYTECODE_GROUNDED_SMT2]"));
        assert!(smt1.contains("(_ BitVec 256)"));
        assert!(smt1.contains("receipt_pool_id"));
        assert_ne!(gen0_smt, smt1, "Recombined SMT2 must differ from Gen0 SMT2");

        // Second call: mark plan1's slug as FALSIFIED -> must skip it and pick Oracle-Timestamp hotspot
        let mut falsified = HashSet::new();
        falsified.insert(plan1.recombination_slug.clone());
        let plan2 = synth.synthesize_recombined_oracle_and_smt2(
            &tmp,
            &seed,
            None,
            &hotspots,
            &falsified,
            &[],
            &[],
        );
        assert_ne!(plan2.recombination_slug, plan1.recombination_slug);
        assert_eq!(plan2.selected_interface, "Oracle-Timestamp");
        assert_eq!(plan2.skipped_falsified_count, 1);
        assert!(plan2.move_oracle_source.contains("clock_ms < publish_ms"));

        let smt2 = plan2.smt_plan.smt2_str().expect("grounded recombined smt2");
        assert!(smt2.contains("clock_ms"));
        assert_ne!(smt1, smt2);

        // Missing source -> honest NotApplicable (no fake grounding)
        let missing_seed = ConcreteExecutionSeed4D::new_canonical(
            "scallop_demo",
            "nonexistent_mod",
            "missing_fn",
            "0x3333",
            341_905_794,
            1,
            0,
        );
        let plan_missing = synth.synthesize_recombined_oracle_and_smt2(
            &tmp,
            &missing_seed,
            None,
            &hotspots,
            &falsified_empty,
            &[],
            &[],
        );
        assert!(!plan_missing.smt_plan.is_grounded());

        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_pkg132_puma_metta_rules_load_and_match() {
        let (rules, src_path) = super::load_puma_metta_rules(None);
        assert!(
            !rules.is_empty(),
            "expected PUMA rules from edge_memory/move_rules.metta (src={:?})",
            src_path
        );
        assert!(rules
            .iter()
            .any(|r| r.name == "validate-hot-potato-consumption"));
        assert!(rules.iter().any(|r| r.name == "validate-capability-safety"));

        let matches = super::match_puma_rules_for_target(
            &rules,
            "flash_pool",
            "borrow_flash",
            "public fun borrow_flash(pool: &mut Pool, cap: &AdminCap): Receipt { public_transfer(r); }",
        );
        assert!(!matches.is_empty(), "expected matched PUMA rules");
        assert!(matches
            .iter()
            .any(|m| m.tag == "puma:validate-hot-potato-consumption"));
        assert!(matches
            .iter()
            .any(|m| m.tag == "puma:validate-capability-safety"));
        assert!(matches
            .iter()
            .any(|m| m.tag == "puma:validate-transfer-safety"));
    }
}
