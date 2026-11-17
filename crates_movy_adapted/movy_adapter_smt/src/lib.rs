//! `movy_adapter_smt`: 256-Bit `QF_BV` Dual-Solver Racer Bridge (`cvc5 1.4.2` + `Z3 4.13.4`).
//!
//! Bridges Movy v0.0.4's `ConcolicState` with external `cvc5` (`--bitblast=eager`) and `Z3`
//! for 256-bit Q64.64 shift/mul/div constraints without 64-bit truncation.
//! Parses SMT-LIB2 models into `[u64; 4]` words and BCS seed bytes for `movy sui replay-seed --trace`.

use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct QfBv256RaceWitness {
    pub property_id: String,
    pub winning_solver: String,
    pub solve_time_ms: f64,
    pub is_sat: bool,
    pub witness_values_u256: Vec<String>,
    pub smt2_query: String,
}

impl QfBv256RaceWitness {
    /// Generates the exact 256-Bit `QF_BV` SMT-LIB2 theorem for Cetus `integer_mate::math_u256::checked_shlw`.
    pub fn build_cetus_checked_shlw_qf_bv256() -> String {
        r#"(set-logic QF_BV)
(declare-const n (_ BitVec 256))
(declare-const mask (_ BitVec 256))
(assert (= mask (bvshl (_ bv1 256) (_ bv192 256))))
; Upstream mask checks n > (1 << 192) instead of n >= (1 << 192) or non-zero upper 64 bits
(assert (bvugt n (_ bv0 256)))
(assert (bvule n mask))
(assert (= (bvshl n (_ bv64 256)) (_ bv0 256)))
(check-sat)
(get-model)
"#
        .to_string()
    }
}

/// Parses a 256-bit bitvector literal (hex `#x...`, binary `#b...`, or decimal `(_ bv12345 256)`)
/// into 4 `u64` words in little-endian word order (Move u256 BCS format: words[0] is least significant).
pub fn parse_bv256_literal(literal: &str) -> Option<[u64; 4]> {
    let trimmed = literal.trim();
    if let Some(hex_part) = trimmed.strip_prefix("#x") {
        let clean = hex_part.trim_matches(|c| c == ')' || c == '(' || c == ' ' || c == '\n' || c == '\r');
        if clean.is_empty() {
            return None;
        }
        let mut padded = clean.to_string();
        if padded.len() < 64 {
            padded = format!("{:0>64}", padded);
        }
        if padded.len() > 64 {
            padded = padded[padded.len() - 64..].to_string();
        }
        let w3 = u64::from_str_radix(&padded[0..16], 16).ok()?;
        let w2 = u64::from_str_radix(&padded[16..32], 16).ok()?;
        let w1 = u64::from_str_radix(&padded[32..48], 16).ok()?;
        let w0 = u64::from_str_radix(&padded[48..64], 16).ok()?;
        Some([w0, w1, w2, w3])
    } else if let Some(bin_part) = trimmed.strip_prefix("#b") {
        let clean = bin_part.trim_matches(|c| c == ')' || c == '(' || c == ' ' || c == '\n' || c == '\r');
        if clean.is_empty() || !clean.chars().all(|c| c == '0' || c == '1') {
            return None;
        }
        let mut padded = clean.to_string();
        if padded.len() < 256 {
            padded = format!("{:0>256}", padded);
        }
        if padded.len() > 256 {
            padded = padded[padded.len() - 256..].to_string();
        }
        let w3 = u64::from_str_radix(&padded[0..64], 2).ok()?;
        let w2 = u64::from_str_radix(&padded[64..128], 2).ok()?;
        let w1 = u64::from_str_radix(&padded[128..192], 2).ok()?;
        let w0 = u64::from_str_radix(&padded[192..256], 2).ok()?;
        Some([w0, w1, w2, w3])
    } else if trimmed.starts_with("(_ bv") {
        let inner = trimmed.trim_start_matches("(_ bv").trim();
        let num_str = inner.split_whitespace().next()?.trim_matches(')');
        // Decimal parse (supports values up to 2^256 via 128-bit chunks if small, or custom)
        // For general big decimal strings:
        parse_decimal_u256_to_words(num_str)
    } else {
        None
    }
}

fn parse_decimal_u256_to_words(s: &str) -> Option<[u64; 4]> {
    let mut words = [0u64; 4];
    for ch in s.chars() {
        let digit = ch.to_digit(10)? as u64;
        let mut carry = digit;
        for word in &mut words {
            let mul = (*word as u128) * 10 + (carry as u128);
            *word = mul as u64;
            carry = (mul >> 64) as u64;
        }
    }
    Some(words)
}

/// Converts `[u64; 4]` words into standard Move 32-byte little-endian BCS bytes.
pub fn u256_words_to_bcs_bytes(words: &[u64; 4]) -> [u8; 32] {
    let mut bytes = [0u8; 32];
    for (i, &w) in words.iter().enumerate() {
        bytes[i * 8..(i + 1) * 8].copy_from_slice(&w.to_le_bytes());
    }
    bytes
}

/// Converts `[u64; 4]` words into hex BCS bytes string suitable for `movy sui replay-seed --trace`.
pub fn u256_words_to_bcs_hex(words: &[u64; 4]) -> String {
    let bytes = u256_words_to_bcs_bytes(words);
    let mut hex = String::with_capacity(64);
    for b in bytes {
        hex.push_str(&format!("{:02x}", b));
    }
    hex
}

/// Parses an SMT-LIB2 model string output from Z3 or cvc5 extracting all 256-bit bitvector definitions.
pub fn parse_qf_bv256_model(model_str: &str) -> BTreeMap<String, [u64; 4]> {
    let mut map = BTreeMap::new();
    let lines: Vec<&str> = model_str.lines().collect();

    for i in 0..lines.len() {
        let line = lines[i].trim();
        if line.contains("define-fun") {
            let parts: Vec<&str> = line.split_whitespace().collect();
            if parts.len() >= 4 {
                let var_name = parts[1].trim_matches(|c| c == '(' || c == ')');
                let rest_of_block = lines[i..std::cmp::min(i + 4, lines.len())].join(" ");
                let search_area = rest_of_block
                    .find(var_name)
                    .map(|p| &rest_of_block[p + var_name.len()..])
                    .unwrap_or(&rest_of_block);
                let token = if let Some(pos) = search_area.find("#x") {
                    Some(
                        search_area[pos..]
                            .split(|c: char| c.is_whitespace() || c == ')')
                            .next()
                            .unwrap_or(""),
                    )
                } else if let Some(pos) = search_area.find("#b") {
                    Some(
                        search_area[pos..]
                            .split(|c: char| c.is_whitespace() || c == ')')
                            .next()
                            .unwrap_or(""),
                    )
                } else if let Some(pos) = search_area.find("(_ bv") {
                    let end_pos = search_area[pos..]
                        .find(')')
                        .unwrap_or(search_area[pos..].len().saturating_sub(1));
                    Some(&search_area[pos..std::cmp::min(pos + end_pos + 1, search_area.len())])
                } else {
                    None
                };
                if let Some(tok) = token {
                    if let Some(words) = parse_bv256_literal(tok) {
                        map.insert(var_name.to_string(), words);
                    }
                }
            }
        }
    }

    map
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_parse_hex_model_to_words_and_bcs() {
        // Shift overflow counterexample: 1 << 192
        let hex = "#x0000000000000001000000000000000000000000000000000000000000000000";
        let words = parse_bv256_literal(hex).expect("must parse hex");
        assert_eq!(words[0], 0);
        assert_eq!(words[1], 0);
        assert_eq!(words[2], 0);
        assert_eq!(words[3], 1); // high 64 bits = 1

        let bcs = u256_words_to_bcs_bytes(&words);
        assert_eq!(bcs.len(), 32);
        // Little endian: byte 24 is 1
        assert_eq!(bcs[24], 1);
        let hex_str = u256_words_to_bcs_hex(&words);
        assert_eq!(hex_str.len(), 64);
    }

    #[test]
    fn test_parse_decimal_bv256_model() {
        let dec = "(_ bv1048576 256)";
        let words = parse_bv256_literal(dec).expect("must parse decimal");
        assert_eq!(words[0], 1048576);
        assert_eq!(words[1], 0);
        assert_eq!(words[2], 0);
        assert_eq!(words[3], 0);
    }

    #[test]
    fn test_parse_binary_bv256_model() {
        // cvc5 256-bit binary output representing 1 << 192
        let bin_192 = format!("#b{}1{}", "0".repeat(63), "0".repeat(192));
        let words = parse_bv256_literal(&bin_192).expect("must parse 256-bit binary literal");
        assert_eq!(words, [0, 0, 0, 1]);

        let short_bin = "#b10101)";
        let short_words = parse_bv256_literal(short_bin).expect("must parse short binary literal");
        assert_eq!(short_words, [21, 0, 0, 0]);
        assert!(parse_bv256_literal("#b").is_none());
        assert!(parse_bv256_literal("#b102").is_none());
    }

    #[test]
    fn test_parse_qf_bv256_model_cvc5_binary_to_bcs() {
        let cvc5_model = format!(
            "(\n(define-fun n () (_ BitVec 256)\n  #b{}1{})\n(define-fun mask () (_ BitVec 256)\n  #b{}1111{})\n)",
            "0".repeat(63),
            "0".repeat(192),
            "0".repeat(60),
            "0".repeat(192)
        );
        let parsed = parse_qf_bv256_model(&cvc5_model);
        assert_eq!(parsed.get("n").copied(), Some([0, 0, 0, 1]));
        assert_eq!(parsed.get("mask").copied(), Some([0, 0, 0, 15]));
        let bcs = u256_words_to_bcs_bytes(parsed.get("n").unwrap());
        assert_eq!(bcs[24], 1);
    }

    #[test]
    fn test_cetus_checked_shlw_and_model_extraction() {
        let query = QfBv256RaceWitness::build_cetus_checked_shlw_qf_bv256();
        assert!(query.contains("(set-logic QF_BV)"));
        assert!(query.contains("bvshl"));

        let z3_model = r#"
(model
  (define-fun n () (_ BitVec 256)
    #x0000000000000001000000000000000000000000000000000000000000000000)
  (define-fun mask () (_ BitVec 256)
    #x0000000000000001000000000000000000000000000000000000000000000000)
)
"#;
        let parsed = parse_qf_bv256_model(z3_model);
        assert!(parsed.contains_key("n"));
        let n_words = parsed.get("n").unwrap();
        assert_eq!(n_words[3], 1);
    }
}
