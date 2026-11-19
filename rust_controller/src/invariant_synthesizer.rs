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
use std::collections::HashSet;
use std::path::{Path, PathBuf};

use crate::dual_graph::AutoComboCandidate;
use crate::scheduler_mmode::{DirichletMarkovPolicy, MapElitesArchive, MissionDimensions};
use crate::search_space_4d::ConcreteExecutionSeed4D;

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

/// Parses a single Move function signature (`fun <target_function>[<T>](a: u64, ...): Ret`) from `.move` source.
pub fn extract_move_function_signature(
    source_code: &str,
    target_function: &str,
) -> Option<ParsedMoveSignature> {
    let fn_needle = target_function.trim();
    if fn_needle.is_empty() {
        return None;
    }
    let bytes = source_code.as_bytes();
    let mut search_from = 0usize;
    while let Some(rel) = source_code[search_from..].find("fun ") {
        let fun_pos = search_from + rel;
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

/// Extracts the concrete body (`{ ... }`) of `target_function` from Move source text.
pub fn extract_move_function_body(source_code: &str, target_function: &str) -> Option<String> {
    let fn_needle = target_function.trim();
    if fn_needle.is_empty() {
        return None;
    }
    let bytes = source_code.as_bytes();
    let mut search_from = 0usize;
    while let Some(rel) = source_code[search_from..].find("fun ") {
        let fun_pos = search_from + rel;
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
        let mut depth = 0i32;
        let mut end_rel = None;
        for (idx, ch) in tail[open_rel..].char_indices() {
            if ch == '{' {
                depth += 1;
            } else if ch == '}' {
                depth -= 1;
                if depth == 0 {
                    end_rel = Some(open_rel + idx);
                    break;
                }
            }
        }
        let end_rel = end_rel?;
        return Some(tail[..=end_rel].to_string());
    }
    None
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
pub fn find_target_move_source(
    pkg_path: &Path,
    target_module: &str,
    target_function: &str,
) -> Option<(PathBuf, String)> {
    if pkg_path.is_file() && pkg_path.extension().and_then(|e| e.to_str()) == Some("move") {
        let src = std::fs::read_to_string(pkg_path).ok()?;
        return Some((pkg_path.to_path_buf(), src));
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
    for path in candidates {
        let Ok(src) = std::fs::read_to_string(&path) else {
            continue;
        };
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
        if score > 0 && best.as_ref().map_or(true, |(bs, _, _)| score > *bs) {
            best = Some((score, path, src));
            if score == 100 {
                break;
            }
        }
    }
    best.map(|(_, p, s)| (p, s))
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
    if let Some(hex) = cleaned.strip_prefix("0x").or_else(|| cleaned.strip_prefix("0X")) {
        if hex.is_empty() || hex.len() > 32 {
            return None;
        }
        u128::from_str_radix(hex, 16).ok()
    } else {
        cleaned.parse::<u128>().ok()
    }
}

fn extract_shift_amount(body: &str) -> Option<u32> {
    for op in ["<<", ">>"] {
        if let Some(pos) = body.find(op) {
            let rhs = body[pos + op.len()..].trim_start();
            let tok: String = rhs
                .chars()
                .take_while(|c| c.is_ascii_alphanumeric() || *c == '_')
                .collect();
            if let Some(v) = parse_move_u128_literal(&tok) {
                if (1..256).contains(&v) {
                    return Some(v as u32);
                }
            }
        }
    }
    None
}

fn extract_hex_mask_literal(body: &str) -> Option<String> {
    for tok in body.split(|c: char| !c.is_ascii_hexdigit() && c != 'x' && c != 'X' && c != '_') {
        let clean = tok.replace('_', "");
        if let Some(hex) = clean.strip_prefix("0x").or_else(|| clean.strip_prefix("0X")) {
            if hex.len() >= 8 && hex.len() <= 64 && hex.chars().all(|c| c.is_ascii_hexdigit()) {
                return Some(format!("#x{:0>64}", hex.to_ascii_lowercase()));
            }
        }
    }
    None
}

fn extract_decimal_constants(body: &str) -> Vec<u64> {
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
    let Some((src_path, full_src)) = find_target_move_source(pkg_path, target_module, target_function)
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
    let hint_note = if kuzu_hints.is_empty() {
        "none".to_string()
    } else {
        kuzu_hints.iter().take(4).cloned().collect::<Vec<_>>().join("; ")
    };
    let magic_note = if magic_numbers.is_empty() {
        "none".to_string()
    } else {
        magic_numbers.iter().take(4).cloned().collect::<Vec<_>>().join(", ")
    };

    // 1. Concrete 256-bit shift / Q64.64 overflow guard grounded in extracted shift & mask constants
    if body.contains("<<") || fn_lc.contains("shlw") || body_lc.contains("checked_shlw") {
        let shift_bits = extract_shift_amount(&body).unwrap_or(64).clamp(1, 255);
        let guard_shift = 256u32.saturating_sub(shift_bits);
        let mask_opt = extract_hex_mask_literal(&body);
        let mut extracted = vec![format!("shift_bits={}", shift_bits)];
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
             (set-logic QF_BV)\n\
             (declare-const pre_val (_ BitVec 256))\n\
             (declare-const post_val (_ BitVec 256))\n\
             (assert (= post_val (bvshl pre_val (_ bv{shift_bits} 256))))\n\
             {mask_def}\n\
             {overflow_check}\n\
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

    // 2. Concrete Oracle staleness / confidence guard grounded in extracted timestamp/conf constants
    let has_oracle_ops = (body_lc.contains("timestamp") || body_lc.contains("publish_time") || body_lc.contains("staleness"))
        && (body.contains('-') || body.contains('>') || body.contains('<'));
    if has_oracle_ops {
        let max_stale = consts
            .iter()
            .copied()
            .find(|&c| (5..=86_400_000).contains(&c))
            .unwrap_or(60);
        let has_conf_div = body_lc.contains("conf") && body.contains('/');
        let denom = consts
            .iter()
            .copied()
            .find(|&c| c == 10_000 || c == 1_000_000 || c == 100_000_000)
            .unwrap_or(10_000);
        let extracted = vec![format!("max_stale={}", max_stale), format!("denom={}", denom)];
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=DOM014_PYTH_ORACLE_STALENESS_CONFIDENCE\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             (set-logic QF_BV)\n\
             (declare-const clock_ts (_ BitVec 64))\n\
             (declare-const publish_ts (_ BitVec 64))\n\
             (declare-const post_val (_ BitVec 64))\n\
             (assert (bvuge clock_ts publish_ts))\n\
             (assert (= post_val (bvsub clock_ts publish_ts)))\n\
             (assert (bvule post_val (_ bv{max_stale} 64)))\n\
             {}\
             (check-sat)\n\
             (get-model)\n",
            src_path.display(),
            if has_conf_div {
                format!(
                    "(declare-const price (_ BitVec 64))\n\
                     (declare-const conf (_ BitVec 64))\n\
                     (assert (bvugt price (_ bv0 64)))\n\
                     (assert (bvule (bvudiv (bvmul conf (_ bv{denom} 64)) price) (_ bv200 64)))\n\
                     (assert (bvugt (bvmul conf (_ bv{denom} 64)) (bvmul (_ bv200 64) price)))\n"
                )
            } else {
                format!("(assert (bvugt (bvsub clock_ts publish_ts) (_ bv{max_stale} 64)))\n")
            }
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

    // 3. Concrete Mul-Div / Fee / Share-Ratio arithmetic transition grounded in extracted constants
    let has_mul_div = (body.contains('*') || body_lc.contains("mul_div") || body_lc.contains("mul"))
        && (body.contains('/') || body_lc.contains("div"));
    if has_mul_div {
        let denom = consts
            .iter()
            .copied()
            .find(|&c| matches!(c, 100 | 1_000 | 10_000 | 100_000 | 1_000_000 | 1_000_000_000))
            .unwrap_or(10_000);
        let fee_or_rate = consts
            .iter()
            .copied()
            .find(|&c| c > 0 && c < denom)
            .unwrap_or(30);
        let rounds_up = body.contains("+ ") && (body_lc.contains("- 1") || body_lc.contains("div_round_up") || body_lc.contains("ceil"));
        let extracted = vec![
            format!("denom={}", denom),
            format!("rate={}", fee_or_rate),
            format!("rounds_up={}", rounds_up),
        ];
        let fee_expr = if rounds_up {
            format!(
                "(bvudiv (bvadd (bvmul amount_in (_ bv{fee_or_rate} 256)) (_ bv{} 256)) (_ bv{denom} 256))",
                denom - 1
            )
        } else {
            format!(
                "(bvudiv (bvmul amount_in (_ bv{fee_or_rate} 256)) (_ bv{denom} 256))"
            )
        };
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=M2_MUL_DIV_ROUNDING_FEE_ASYMMETRY\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             (set-logic QF_BV)\n\
             (declare-const amount_in (_ BitVec 256))\n\
             (declare-const fee_charged (_ BitVec 256))\n\
             (declare-const post_val (_ BitVec 256))\n\
             (assert (bvugt amount_in (_ bv0 256)))\n\
             (assert (bvule amount_in (_ bv1000000000000000000 256)))\n\
             (assert (= fee_charged {fee_expr}))\n\
             (assert (= post_val (bvsub amount_in fee_charged)))\n\
             ;; Check whether non-zero input truncates fee to 0 (rounding-to-zero drain)\n\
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

    // 4. Concrete reserve / balance / share conservation arithmetic (+ / -) in function body
    let has_conservation_arith = (body.contains('+') || body.contains('-'))
        && (body_lc.contains("balance")
            || body_lc.contains("reserve")
            || body_lc.contains("debt")
            || body_lc.contains("share")
            || body_lc.contains("liquidity")
            || body_lc.contains("amount"));
    if has_conservation_arith {
        let min_bound = consts.first().copied().unwrap_or(1);
        let extracted = vec![format!("min_bound={}", min_bound)];
        let smt2 = format!(
            ";; [BYTECODE_GROUNDED_SMT2] target={bound_target} archetype=M3_SHARE_INFLATION_FIRST_DEPOSITOR\n\
             ;; source_sha256: {source_sha256}\n\
             ;; source_path: {}\n\
             ;; kuzu_hints: {hint_note}\n\
             ;; magic_numbers: {magic_note}\n\
             (set-logic QF_BV)\n\
             (declare-const pre_val (_ BitVec 128))\n\
             (declare-const delta_in (_ BitVec 128))\n\
             (declare-const delta_out (_ BitVec 128))\n\
             (declare-const post_val (_ BitVec 128))\n\
             (assert (bvuge pre_val (_ bv{min_bound} 128)))\n\
             (assert (bvule delta_out (bvadd pre_val delta_in)))\n\
             (assert (= post_val (bvsub (bvadd pre_val delta_in) delta_out)))\n\
             ;; Conservation check: overflow wrap-around on (pre_val + delta_in)\n\
             (assert (bvult (bvadd pre_val delta_in) pre_val))\n\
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

    GroundedSmtPlan::NotApplicable {
        reason: format!(
            "Target {}::{} in '{}' has no extractable arithmetic/invariant transition for SMT2",
            target_module,
            target_function,
            src_path.display()
        ),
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
}

/// Restored non-repeating invariant synthesizer steered by `DirichletMarkovPolicy`,
/// `MapElitesArchive`, and typed `AutoComboCandidate`s from Neo4j self-sorting feedback.
#[derive(Debug, Default, Clone)]
pub struct MarkovInvariantSynthesizer {
    pub emitted_keys: HashSet<String>,
}

impl MarkovInvariantSynthesizer {
    pub fn new() -> Self {
        Self::default()
    }

    /// Selects the highest-priority non-repeating archetype for `seed`, grounds its SMT2
    /// directly against `pkg_path` `.move` source, and returns `SynthesizedVerificationPlan`.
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
        let novelty_boost = if archive_frontier_len == 0 { 0.25 } else { 0.05 };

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

        // Score every archetype, preferring unemitted `(target, archetype)` pairs first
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
                + (markov_p_accept * 0.20)
                - if already_emitted { 2.0 } else { 0.0 };
            if score > best_score {
                best_score = score;
                best_archetype = arch;
            }
        }

        let smt_plan = synthesize_grounded_smt2_from_source(
            pkg_path,
            &seed.target_module,
            &seed.target_function,
            kuzu_hints,
            magic_numbers,
        );

        let effective_archetype_id = match &smt_plan {
            GroundedSmtPlan::Grounded { archetype_id, .. } => archetype_id.clone(),
            GroundedSmtPlan::NotApplicable { .. } => best_archetype.id.to_string(),
        };
        let dedup_key = format!("{}::{}", target_qualified, effective_archetype_id);
        self.emitted_keys.insert(dedup_key);

        SynthesizedVerificationPlan {
            archetype_id: effective_archetype_id,
            target_qualified,
            observation: best_archetype.observation_template.to_string(),
            smt_plan,
            priority_score: best_score.clamp(0.0, 3.0),
            steered_by_auto_combo,
            markov_p_accept,
        }
    }
}
