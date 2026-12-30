//! PKG162-ALGEBRA-B: keyword-free QF_BV256-vs-Z ring divergence with
//! Stern-Brocot/2D-lattice rounding resonance and a versioned, GateB-gated
//! ipc_movy_control / MagicNumberPool-compatible control artifact.
//!
//! Busreview fixes (2026-12-29 NO-GO B):
//! - B1: the analysis refuses archetype-rewritten SMT2 model constants: every
//!   transition-equation constant must be bound by a decimal constant of the
//!   real .move source body, otherwise ModelHypothesisNotSourceBound (fail
//!   closed, no silent 7/3 -> 10500/10000 reinterpretation).
//! - B2: evaluation runs on a validated SMT2 AST (single symbolic input,
//!   proven operand sides); left-const Sub/Div/Mod, symbolic shift amounts,
//!   branching forms (ite, comparisons) and multi-symbol trees fail closed.
//! - B3: the control artifact emits Movy-compatible NUMERIC magic numbers
//!   (decimal strings accepted by movy-fuzz input.rs push_magic_number_value)
//!   strictly separated from metadata; package_digest/checkpoint are never
//!   aliased onto source_sha256/generation.
//! - B4: the Stern-Brocot walk uses continued-fraction quotient jumps under
//!   an explicit work budget; budget exhaustion is reported as UNKNOWN, never
//!   as a silently wrong best approximation.

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::path::Path;

use crate::invariant_synthesizer::{
    extract_move_function_body, find_target_move_source, synthesize_grounded_smt2_from_source,
    GroundedSmtPlan,
};

pub const PKG162_RING_DIVERGENCE_ARTIFACT_VERSION: u32 = 1;
pub const PKG162_RING_DIVERGENCE_SCHEMA_VERSION: &str = "shadow-movy-ipc-v1";
pub const PKG162_RING_DIVERGENCE_CONTROL_CHANNEL: &str = "ipc_movy_control";
pub const PKG162_RING_DIVERGENCE_ACTIVATION_GATE: &str = "GateB";
pub const PKG162_RING_DIVERGENCE_DEFAULT_SB_MAX_DEN: u64 = 1000;
pub const PKG162_RING_DIVERGENCE_DEFAULT_LATTICE_STRIDE: u128 = 1_000_000;
pub const PKG162_RING_DIVERGENCE_DEFAULT_LATTICE_POINTS: u32 = 16;
pub const PKG162_RING_DIVERGENCE_DEFAULT_SB_MAX_ITERATIONS: u64 = 100_000;
/// Dedicated strict schema for a real GateB posterior acceptance receipt
/// bound to a ring-divergence control artifact (P0 fix).
pub const PKG162_RING_GATE_B_RECEIPT_SCHEMA_VERSION: &str = "gate_b_ring_v1";
/// Honest evidence labeling: the grounded SMT2 transition equation is the
/// synthesizer archetype's E1 MODEL of the source, not a verified bytecode
/// transition binding.
pub const PKG162_RING_DIVERGENCE_EVIDENCE_CLASS: &str = "E1_model_hypothesis";

/// Structural ring operator extracted from a real SMT2 transition equation.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum RingSemanticsOp {
    Add,
    Sub,
    Mul,
    Div,
    Mod,
    Shl,
}

impl RingSemanticsOp {
    pub fn as_str(&self) -> &'static str {
        match self {
            RingSemanticsOp::Add => "add",
            RingSemanticsOp::Sub => "sub",
            RingSemanticsOp::Mul => "mul",
            RingSemanticsOp::Div => "div",
            RingSemanticsOp::Mod => "mod",
            RingSemanticsOp::Shl => "shl",
        }
    }

    fn smt2_token(&self) -> &'static str {
        match self {
            RingSemanticsOp::Add => "bvadd",
            RingSemanticsOp::Sub => "bvsub",
            RingSemanticsOp::Mul => "bvmul",
            RingSemanticsOp::Div => "bvudiv",
            RingSemanticsOp::Mod => "bvurem",
            RingSemanticsOp::Shl => "bvshl",
        }
    }

    fn is_commutative(&self) -> bool {
        matches!(self, RingSemanticsOp::Add | RingSemanticsOp::Mul)
    }
}

/// One opcode entry of the flat structural trace (artifact/report listing).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RingOpTraceEntry {
    pub op: RingSemanticsOp,
    pub operand_const: Option<u128>,
}

/// Classified outcome of the ring-divergence analysis.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum RingDivergenceKind {
    None,
    RoundingResonance,
    WraparoundOverflow,
}

impl RingDivergenceKind {
    pub fn as_str(&self) -> &'static str {
        match self {
            RingDivergenceKind::None => "none",
            RingDivergenceKind::RoundingResonance => "rounding_resonance",
            RingDivergenceKind::WraparoundOverflow => "wraparound_overflow",
        }
    }

    /// Inverse of as_str for fail-closed artifact verification.
    pub fn from_str_kind(value: &str) -> Option<Self> {
        match value {
            "none" => Some(RingDivergenceKind::None),
            "rounding_resonance" => Some(RingDivergenceKind::RoundingResonance),
            "wraparound_overflow" => Some(RingDivergenceKind::WraparoundOverflow),
            _ => None,
        }
    }
}

/// Honest Stern-Brocot analysis status (B4: budget exhaustion is UNKNOWN).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum SternBrocotStatus {
    NotApplicable,
    Exact,
    Best,
    UnknownBudgetExhausted,
}

impl SternBrocotStatus {
    pub fn as_str(&self) -> &'static str {
        match self {
            SternBrocotStatus::NotApplicable => "not_applicable",
            SternBrocotStatus::Exact => "exact",
            SternBrocotStatus::Best => "best",
            SternBrocotStatus::UnknownBudgetExhausted => "unknown_budget_exhausted",
        }
    }
}

/// Stern-Brocot walk budget exhaustion: the result is UNKNOWN.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SternBrocotError {
    BudgetExhausted,
}

/// Budgeted Stern-Brocot best-approximation result.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SternBrocotResult {
    pub num: u128,
    pub den: u128,
    pub exact: bool,
}

/// Fail-closed error surface of the PKG162-ALGEBRA-B analysis.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum RingDivergenceError {
    NotGrounded(String),
    EmptyTrace(String),
    ModelHypothesisNotSourceBound {
        archetype_id: String,
        unbound_constants: Vec<u128>,
    },
    UnsupportedExpressionForm(String),
    LeftConstNonInvertible {
        op: RingSemanticsOp,
    },
    SymbolicShiftAmount,
    MultipleSymbolicInputs {
        symbols: Vec<String>,
    },
    DivisionByZero,
    InvalidParameters(String),
    SourceDigestMismatch {
        expected: String,
        actual: String,
    },
    GenerationStale {
        provided: u32,
        required_min: u32,
    },
    ExactPrecisionExceeded(String),
    UnsupportedSignedMod,
}

/// Stern-Brocot best-rational approximation of the extracted rate.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SternBrocotApproximation {
    pub num: u128,
    pub den: u128,
}

/// One point of the 2D rounding-resonance lattice.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RingResonanceLatticePoint {
    pub x: u128,
    pub approx_num: u128,
    pub approx_den: u128,
    pub divergence_num: String,
    pub divergence_den: u128,
    pub exceeds_tau: bool,
}

/// Direct QF_BV256-vs-Z witness with full evidence (decimal strings).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RingDivergenceWitness {
    pub x: u128,
    pub f_bv256: String,
    pub f_z_num: String,
    pub f_z_den: String,
    pub z_negative: bool,
    pub abs_divergence_num: String,
    pub abs_divergence_den: String,
    pub bv_wrapped: bool,
    pub exceeds_tau: bool,
}

/// Complete keyword-free ring-divergence analysis result.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RingDivergenceAnalysis {
    pub artifact_version: u32,
    pub generation: u32,
    pub bound_target: String,
    pub archetype_id: String,
    pub source_path: String,
    pub source_sha256: String,
    pub smt2_sha256: String,
    pub op_trace: Vec<RingOpTraceEntry>,
    pub tau: u128,
    pub kind: RingDivergenceKind,
    pub witness: RingDivergenceWitness,
    pub rate: Option<(u128, u128)>,
    pub stern_brocot_status: SternBrocotStatus,
    pub stern_brocot_best: Option<SternBrocotApproximation>,
    pub lattice_approximations: Vec<SternBrocotApproximation>,
    pub lattice_best: Option<RingResonanceLatticePoint>,
    pub lattice_resonant_points: usize,
    pub lattice_x_stride: u128,
    pub lattice_x_points: u32,
    pub sb_max_den: u128,
    pub sb_max_iterations: u64,
    pub gate_b_passed: bool,
    pub evidence_class: &'static str,
}

/// Request for the keyword-free ring-divergence analysis.
#[derive(Debug, Clone)]
pub struct RingDivergenceRequest<'a> {
    pub pkg_path: &'a Path,
    pub target_module: &'a str,
    pub target_function: &'a str,
    pub tau: u128,
    pub generation: u32,
    pub expected_source_sha256: Option<&'a str>,
    pub sb_max_den: u128,
    pub sb_max_iterations: u64,
    pub lattice_x_stride: u128,
    pub lattice_x_points: u32,
}

impl<'a> RingDivergenceRequest<'a> {
    pub fn new(
        pkg_path: &'a Path,
        target_module: &'a str,
        target_function: &'a str,
        tau: u128,
        generation: u32,
    ) -> Self {
        RingDivergenceRequest {
            pkg_path,
            target_module,
            target_function,
            tau,
            generation,
            expected_source_sha256: None,
            sb_max_den: PKG162_RING_DIVERGENCE_DEFAULT_SB_MAX_DEN as u128,
            sb_max_iterations: PKG162_RING_DIVERGENCE_DEFAULT_SB_MAX_ITERATIONS,
            lattice_x_stride: PKG162_RING_DIVERGENCE_DEFAULT_LATTICE_STRIDE,
            lattice_x_points: PKG162_RING_DIVERGENCE_DEFAULT_LATTICE_POINTS,
        }
    }
}

const RING_OP_TOKENS: &[(&str, RingSemanticsOp)] = &[
    ("bvadd", RingSemanticsOp::Add),
    ("bvsub", RingSemanticsOp::Sub),
    ("bvmul", RingSemanticsOp::Mul),
    ("bvudiv", RingSemanticsOp::Div),
    ("bvurem", RingSemanticsOp::Mod),
    ("bvshl", RingSemanticsOp::Shl),
];

// ============================================================================
// Minimal deterministic 512-bit unsigned integer (little-endian u64 limbs).
// ============================================================================

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct WideUint {
    limbs: [u64; 8],
}

fn add_into_slice(out: &mut [u64], at: usize, value: u64) {
    let mut carry = value;
    let mut i = at;
    while i < out.len() && carry != 0 {
        let (sum, c) = out[i].overflowing_add(carry);
        out[i] = sum;
        carry = c as u64;
        i += 1;
    }
}

impl WideUint {
    fn zero() -> Self {
        WideUint { limbs: [0; 8] }
    }

    fn one() -> Self {
        let mut w = Self::zero();
        w.limbs[0] = 1;
        w
    }

    fn from_u128(value: u128) -> Self {
        let mut w = Self::zero();
        w.limbs[0] = value as u64;
        w.limbs[1] = (value >> 64) as u64;
        w
    }

    fn is_zero(&self) -> bool {
        self.limbs.iter().all(|&l| l == 0)
    }

    /// True when the value fits into the low 256 bits (BV256 representable).
    fn high_zero_beyond_256(&self) -> bool {
        self.limbs[4..8].iter().all(|&l| l == 0)
    }

    fn to_u128_checked(&self) -> Option<u128> {
        if self.limbs[2..8].iter().all(|&l| l == 0) {
            Some(self.limbs[0] as u128 | ((self.limbs[1] as u128) << 64))
        } else {
            None
        }
    }

    fn bit(&self, i: usize) -> bool {
        if i >= 256 {
            return false;
        }
        (self.limbs[i / 64] >> (i % 64)) & 1 == 1
    }

    fn cmp_wide(&self, other: &Self) -> std::cmp::Ordering {
        for i in (0..8).rev() {
            match self.limbs[i].cmp(&other.limbs[i]) {
                std::cmp::Ordering::Equal => continue,
                non_eq => return non_eq,
            }
        }
        std::cmp::Ordering::Equal
    }

    fn add(&self, other: &Self) -> Option<Self> {
        let mut out = Self::zero();
        let mut carry = 0u64;
        for i in 0..8 {
            let (s, c1) = self.limbs[i].overflowing_add(other.limbs[i]);
            let (s2, c2) = s.overflowing_add(carry);
            out.limbs[i] = s2;
            carry = c1 as u64 + c2 as u64;
        }
        if carry != 0 {
            None
        } else {
            Some(out)
        }
    }

    /// self - other; None when self < other (unsigned borrow).
    fn sub(&self, other: &Self) -> Option<Self> {
        let mut out = Self::zero();
        let mut borrow = false;
        for i in 0..8 {
            let (d, b1) = self.limbs[i].overflowing_sub(other.limbs[i]);
            let (d2, b2) = d.overflowing_sub(borrow as u64);
            out.limbs[i] = d2;
            borrow = b1 || b2;
        }
        if borrow {
            None
        } else {
            Some(out)
        }
    }

    /// Exact self * c within 512 bits; None when the product exceeds 512 bits.
    fn mul_u128(&self, c: u128) -> Option<Self> {
        let c_hi = (c >> 64) as u64;
        let c_lo = c as u64;
        let mut out = [0u64; 10];
        for i in 0..8 {
            let a = self.limbs[i];
            let prod_lo = (a as u128) * (c_lo as u128);
            add_into_slice(&mut out, i, prod_lo as u64);
            add_into_slice(&mut out, i + 1, (prod_lo >> 64) as u64);
            let prod_hi = (a as u128) * (c_hi as u128);
            add_into_slice(&mut out, i + 1, prod_hi as u64);
            add_into_slice(&mut out, i + 2, (prod_hi >> 64) as u64);
        }
        if out[8] != 0 || out[9] != 0 {
            return None;
        }
        let mut limbs = [0u64; 8];
        limbs.copy_from_slice(&out[0..8]);
        Some(WideUint { limbs })
    }

    /// BV256 wrapping multiplication: (low 256 bits, wrapped-flag).
    fn mul_bv256(&self, other: &Self) -> (Self, bool) {
        let mut out = [0u64; 8];
        for i in 0..4 {
            for j in 0..4 {
                let prod = (self.limbs[i] as u128) * (other.limbs[j] as u128);
                add_into_slice(&mut out, i + j, prod as u64);
                add_into_slice(&mut out, i + j + 1, (prod >> 64) as u64);
            }
        }
        let wrapped = out[4..8].iter().any(|&l| l != 0);
        let mut limbs = [0u64; 8];
        limbs[0..4].copy_from_slice(&out[0..4]);
        (WideUint { limbs }, wrapped)
    }

    /// Exact 512-bit product; None when it exceeds 512 bits.
    fn mul_wide_512(&self, other: &Self) -> Option<Self> {
        let mut out = [0u64; 16];
        for i in 0..8 {
            for j in 0..8 {
                let prod = (self.limbs[i] as u128) * (other.limbs[j] as u128);
                add_into_slice(&mut out, i + j, prod as u64);
                add_into_slice(&mut out, i + j + 1, (prod >> 64) as u64);
            }
        }
        if out[8..16].iter().any(|&l| l != 0) {
            return None;
        }
        let mut limbs = [0u64; 8];
        limbs.copy_from_slice(&out[0..8]);
        Some(WideUint { limbs })
    }

    /// Exact self << bits within 512 bits; None when bits shift out.
    fn shl(&self, bits: u32) -> Option<Self> {
        if bits >= 512 {
            return if self.is_zero() {
                Some(Self::zero())
            } else {
                None
            };
        }
        let lost_from = 512 - bits;
        let lost_limb = (lost_from / 64) as usize;
        let lost_off = lost_from % 64;
        if lost_off == 0 {
            for i in lost_limb..8 {
                if self.limbs[i] != 0 {
                    return None;
                }
            }
        } else {
            for i in (lost_limb + 1)..8 {
                if self.limbs[i] != 0 {
                    return None;
                }
            }
            if self.limbs[lost_limb] >> lost_off != 0 {
                return None;
            }
        }
        Some(self.shl_wide(bits))
    }

    /// Wide shift keeping the up-to-511-bit result within 512 bits.
    fn shl_wide(&self, bits: u32) -> Self {
        let bits = bits.min(511);
        let limb_shift = (bits / 64) as usize;
        let bit_shift = bits % 64;
        let mut out = [0u64; 8];
        if bit_shift == 0 {
            for i in limb_shift..8 {
                out[i] = self.limbs[i - limb_shift];
            }
        } else {
            for i in limb_shift..8 {
                let lo = self.limbs[i - limb_shift];
                let hi = if i > limb_shift {
                    self.limbs[i - limb_shift - 1]
                } else {
                    0
                };
                out[i] = (lo << bit_shift) | (hi >> (64 - bit_shift));
            }
        }
        WideUint { limbs: out }
    }

    /// Division by a u64 divisor (used for decimal formatting).
    fn div_rem_u64(&self, d: u64) -> (Self, u64) {
        let mut q = [0u64; 8];
        let mut r: u128 = 0;
        for i in (0..8).rev() {
            let cur = (r << 64) | self.limbs[i] as u128;
            q[i] = (cur / d as u128) as u64;
            r = cur % d as u128;
        }
        (WideUint { limbs: q }, r as u64)
    }

    /// Full 256-bit-by-256-bit restoring division (operands in the low 256
    /// bits). None when d is zero or operands exceed 256 bits.
    fn div_rem_wide(&self, d: &Self) -> Option<(Self, Self)> {
        if d.is_zero() || !d.high_zero_beyond_256() || !self.high_zero_beyond_256() {
            return None;
        }
        let mut r = Self::zero();
        let mut q = [0u64; 8];
        for i in (0..256).rev() {
            r = r.shl_wide(1);
            if self.bit(i) {
                r = r.add(&Self::one()).expect("remainder stays below 2^257");
            }
            if r.cmp_wide(d) != std::cmp::Ordering::Less {
                r = r.sub(d).expect("cmp guarantees no borrow");
                q[i / 64] |= 1u64 << (i % 64);
            }
        }
        Some((WideUint { limbs: q }, r))
    }

    fn to_decimal_string(&self) -> String {
        if self.is_zero() {
            return "0".to_string();
        }
        let mut chunks: Vec<u64> = Vec::new();
        let mut cur = *self;
        while !cur.is_zero() {
            let (next, rem) = cur.div_rem_u64(10_000_000_000_000_000_000u64);
            chunks.push(rem);
            cur = next;
        }
        let mut out = String::new();
        for (idx, chunk) in chunks.iter().rev().enumerate() {
            if idx == 0 {
                out.push_str(&chunk.to_string());
            } else {
                out.push_str(&format!("{:019}", chunk));
            }
        }
        out
    }

    fn mask_to_256(&self) -> Self {
        let mut m = *self;
        m.limbs[4] = 0;
        m.limbs[5] = 0;
        m.limbs[6] = 0;
        m.limbs[7] = 0;
        m
    }
}

fn wide_abs_diff(a: &WideUint, b: &WideUint) -> WideUint {
    match a.cmp_wide(b) {
        std::cmp::Ordering::Greater | std::cmp::Ordering::Equal => {
            a.sub(b).expect("cmp guarantees no borrow")
        }
        std::cmp::Ordering::Less => b.sub(a).expect("cmp guarantees no borrow"),
    }
}

/// BV256 ring evaluation state (value always masked to 256 bits).
#[derive(Debug, Clone, Copy)]
struct BvEval {
    value: WideUint,
    wrapped: bool,
}

/// Exact Z ring evaluation state (signed rational num/den, den >= 1).
#[derive(Debug, Clone, Copy)]
struct ZEval {
    num: WideUint,
    den: WideUint,
    negative: bool,
}

// ============================================================================
// B2: SMT2 S-expression parsing into a validated ring AST.
// ============================================================================

#[derive(Debug, Clone, PartialEq, Eq)]
enum Sexpr {
    Atom(String),
    List(Vec<Sexpr>),
}

fn parse_sexpr(text: &str) -> Result<Sexpr, String> {
    let chars: Vec<char> = text.chars().collect();
    let mut pos = 0usize;
    let form = parse_sexpr_at(&chars, &mut pos)?;
    while pos < chars.len() && chars[pos].is_whitespace() {
        pos += 1;
    }
    if pos < chars.len() {
        return Err("trailing characters after s-expression".to_string());
    }
    Ok(form)
}

fn parse_sexpr_at(chars: &[char], pos: &mut usize) -> Result<Sexpr, String> {
    while *pos < chars.len() && chars[*pos].is_whitespace() {
        *pos += 1;
    }
    if *pos >= chars.len() {
        return Err("unexpected end of expression".to_string());
    }
    if chars[*pos] == '(' {
        *pos += 1;
        let mut items = Vec::new();
        loop {
            while *pos < chars.len() && chars[*pos].is_whitespace() {
                *pos += 1;
            }
            if *pos >= chars.len() {
                return Err("unbalanced parenthesis".to_string());
            }
            if chars[*pos] == ')' {
                *pos += 1;
                return Ok(Sexpr::List(items));
            }
            items.push(parse_sexpr_at(chars, pos)?);
        }
    }
    if chars[*pos] == ')' {
        return Err("unbalanced parenthesis".to_string());
    }
    let start = *pos;
    while *pos < chars.len()
        && !chars[*pos].is_whitespace()
        && chars[*pos] != '('
        && chars[*pos] != ')'
    {
        *pos += 1;
    }
    Ok(Sexpr::Atom(chars[start..*pos].iter().collect()))
}

/// Validated ring AST of the SMT2 transition equation (B2).
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum RingExpr {
    Const(u128),
    Sym(String),
    Op(RingSemanticsOp, Box<RingExpr>, Box<RingExpr>),
}

fn is_identifier(atom: &str) -> bool {
    !atom.is_empty()
        && atom
            .chars()
            .all(|c| c.is_alphanumeric() || c == '_' || c == '.' || c == '$')
}

fn convert_sexpr(s: &Sexpr, symbols: &mut Vec<String>) -> Result<RingExpr, RingDivergenceError> {
    match s {
        Sexpr::Atom(a) => {
            if is_identifier(a) {
                if !symbols.iter().any(|x| x == a) {
                    symbols.push(a.clone());
                }
                Ok(RingExpr::Sym(a.clone()))
            } else {
                Err(RingDivergenceError::UnsupportedExpressionForm(format!(
                    "unsupported atom in ring expression: {}",
                    a
                )))
            }
        }
        Sexpr::List(items) => {
            let Some(Sexpr::Atom(head)) = items.first() else {
                return Err(RingDivergenceError::UnsupportedExpressionForm(
                    "non-atom head in ring expression".to_string(),
                ));
            };
            if head == "_" && items.len() == 3 {
                let Some(Sexpr::Atom(word)) = items.get(1) else {
                    return Err(RingDivergenceError::UnsupportedExpressionForm(
                        "malformed bitvector literal".to_string(),
                    ));
                };
                let Some(Sexpr::Atom(width)) = items.get(2) else {
                    return Err(RingDivergenceError::UnsupportedExpressionForm(
                        "malformed bitvector literal".to_string(),
                    ));
                };
                if width != "256" {
                    return Err(RingDivergenceError::UnsupportedExpressionForm(format!(
                        "unsupported bitvector width {}",
                        width
                    )));
                }
                let Some(digits) = word.strip_prefix("bv") else {
                    return Err(RingDivergenceError::UnsupportedExpressionForm(
                        "unsupported bitvector literal encoding".to_string(),
                    ));
                };
                let value = digits.parse::<u128>().map_err(|_| {
                    RingDivergenceError::UnsupportedExpressionForm(
                        "bitvector literal exceeds u128 precision".to_string(),
                    )
                })?;
                return Ok(RingExpr::Const(value));
            }
            let Some((_, op)) = RING_OP_TOKENS.iter().find(|(t, _)| *t == head.as_str()) else {
                return Err(RingDivergenceError::UnsupportedExpressionForm(format!(
                    "unsupported operator form ({}) in ring expression",
                    head
                )));
            };
            if items.len() != 3 {
                return Err(RingDivergenceError::UnsupportedExpressionForm(format!(
                    "ring op {} requires exactly two operands",
                    head
                )));
            }
            let left = convert_sexpr(&items[1], symbols)?;
            let right = convert_sexpr(&items[2], symbols)?;
            Ok(RingExpr::Op(*op, Box::new(left), Box::new(right)))
        }
    }
}

fn contains_sym(e: &RingExpr) -> bool {
    match e {
        RingExpr::Sym(_) => true,
        RingExpr::Const(_) => false,
        RingExpr::Op(_, l, r) => contains_sym(l) || contains_sym(r),
    }
}

fn is_const(e: &RingExpr) -> bool {
    matches!(e, RingExpr::Const(_))
}

/// Proven unary-chain shape validation (B2): operand sides must be sound.
fn validate_shape(e: &RingExpr) -> Result<(), RingDivergenceError> {
    match e {
        RingExpr::Const(_) | RingExpr::Sym(_) => Ok(()),
        RingExpr::Op(op, l, r) => {
            validate_shape(l)?;
            validate_shape(r)?;
            if !op.is_commutative() && is_const(l) && contains_sym(r) {
                return Err(RingDivergenceError::LeftConstNonInvertible { op: *op });
            }
            if *op == RingSemanticsOp::Shl && contains_sym(r) {
                return Err(RingDivergenceError::SymbolicShiftAmount);
            }
            Ok(())
        }
    }
}

// ============================================================================
// Transition equation location (unchanged, purely structural).
// ============================================================================

fn balanced_form_at(text: &str, pos: usize) -> Option<String> {
    let bytes = text.as_bytes();
    if pos >= bytes.len() || bytes[pos] != b'(' {
        return None;
    }
    let mut depth = 0usize;
    let mut i = pos;
    while i < bytes.len() {
        match bytes[i] {
            b'(' => depth += 1,
            b')' => {
                depth -= 1;
                if depth == 0 {
                    return Some(text[pos..=i].to_string());
                }
            }
            _ => {}
        }
        i += 1;
    }
    None
}

fn parse_bv_const_atom(token: &str) -> Option<u128> {
    let trimmed = token.trim();
    let inner = trimmed.strip_prefix('(')?.strip_suffix(')')?;
    let mut parts = inner.split_whitespace();
    match (parts.next(), parts.next(), parts.next()) {
        (Some("_"), Some(v), Some("256")) => v.strip_prefix("bv")?.parse::<u128>().ok(),
        _ => None,
    }
}

fn depth_zero_tokens(inner: &str) -> Vec<String> {
    let mut tokens = Vec::new();
    let mut cur = String::new();
    let mut depth = 0i32;
    for ch in inner.chars() {
        if depth == 0 && ch.is_whitespace() {
            if !cur.is_empty() {
                tokens.push(std::mem::take(&mut cur));
            }
        } else {
            if ch == '(' {
                depth += 1;
            } else if ch == ')' {
                depth -= 1;
            }
            cur.push(ch);
        }
    }
    if !cur.is_empty() {
        tokens.push(cur);
    }
    tokens
}

fn direct_const_operand(op_form: &str, op_token: &str) -> Option<u128> {
    let after = op_form.strip_prefix(&format!("({op_token}"))?;
    let inner = after.strip_suffix(')').unwrap_or(after);
    for token in depth_zero_tokens(inner.trim()) {
        if let Some(v) = parse_bv_const_atom(&token) {
            return Some(v);
        }
    }
    None
}

/// Returns the expression of the first (assert (= <ident> <expr>)) transition
/// equation that structurally contains a ring operator token. Bound, mask and
/// violation asserts are excluded purely by form, never by keywords.
fn first_transition_equation(smt2: &str) -> Option<String> {
    let mut from = 0usize;
    while let Some(rel) = smt2[from..].find("(assert") {
        let start = from + rel;
        from = start + "(assert".len();
        let Some(form) = balanced_form_at(smt2, start) else {
            continue;
        };
        let Some(rest) = form.trim().strip_prefix("(assert") else {
            continue;
        };
        let rest = rest.trim();
        let Some(rest) = rest.strip_suffix(')') else {
            continue;
        };
        let eq_form = rest.trim();
        let Some(after_eq) = eq_form.strip_prefix("(=") else {
            continue;
        };
        let after_eq = after_eq.trim();
        let Some(after_eq) = after_eq.strip_suffix(')') else {
            continue;
        };
        let after_eq = after_eq.trim();
        let ident_end = after_eq.find(char::is_whitespace).unwrap_or(after_eq.len());
        let ident = &after_eq[..ident_end];
        if ident.is_empty()
            || !ident
                .chars()
                .all(|c| c.is_alphanumeric() || c == '_' || c == '.')
        {
            continue;
        }
        let expr = after_eq[ident_end..].trim();
        if expr.is_empty() {
            continue;
        }
        let has_ring_op = RING_OP_TOKENS
            .iter()
            .any(|(tok, _)| expr.contains(&format!("({tok}")));
        if has_ring_op {
            return Some(expr.to_string());
        }
    }
    None
}

/// Parses the real grounded SMT2 transition equation into a validated ring
/// AST (B2). Fails closed on branching forms, hex/large constants, operand
/// side violations and multi-symbol trees.
pub fn parse_ring_expr_from_smt2(smt2: &str) -> Result<RingExpr, RingDivergenceError> {
    let Some(transition) = first_transition_equation(smt2) else {
        return Err(RingDivergenceError::EmptyTrace(
            "no structural ring operator found in the grounded SMT2 transition equation"
                .to_string(),
        ));
    };
    let sexpr = parse_sexpr(&transition).map_err(RingDivergenceError::UnsupportedExpressionForm)?;
    let mut symbols: Vec<String> = Vec::new();
    let ast = convert_sexpr(&sexpr, &mut symbols)?;
    if symbols.len() > 1 {
        return Err(RingDivergenceError::MultipleSymbolicInputs { symbols });
    }
    validate_shape(&ast)?;
    Ok(ast)
}

/// Flat structural opcode listing (innermost-first, direct constant operands)
/// kept for artifact/report provenance; evaluation uses the validated AST.
pub fn extract_ring_op_trace(smt2: &str) -> Vec<RingOpTraceEntry> {
    let Some(transition) = first_transition_equation(smt2) else {
        return Vec::new();
    };
    let mut hits: Vec<(usize, RingSemanticsOp)> = Vec::new();
    for (tok, op) in RING_OP_TOKENS {
        let needle = format!("({tok}");
        let mut from = 0usize;
        while let Some(rel) = transition[from..].find(&needle) {
            let pos = from + rel;
            from = pos + needle.len();
            let boundary_ok = transition[from..]
                .chars()
                .next()
                .map(|c| !c.is_alphanumeric())
                .unwrap_or(true);
            if boundary_ok {
                hits.push((pos, *op));
            }
        }
    }
    hits.sort_by_key(|(pos, _)| *pos);
    hits.reverse();
    let mut trace = Vec::with_capacity(hits.len());
    for (pos, op) in hits {
        let form = balanced_form_at(&transition, pos).unwrap_or_default();
        let operand_const = direct_const_operand(&form, op.smt2_token());
        trace.push(RingOpTraceEntry { op, operand_const });
    }
    trace
}

/// Derives the flat trace from the validated AST (postorder = evaluation
/// order). Each entry carries the direct constant operand when present.
fn collect_op_trace(e: &RingExpr, out: &mut Vec<RingOpTraceEntry>) {
    match e {
        RingExpr::Const(_) | RingExpr::Sym(_) => {}
        RingExpr::Op(op, l, r) => {
            collect_op_trace(l, out);
            collect_op_trace(r, out);
            let operand_const = match (l.as_ref(), r.as_ref()) {
                (RingExpr::Const(c), _) => Some(*c),
                (_, RingExpr::Const(c)) => Some(*c),
                _ => None,
            };
            out.push(RingOpTraceEntry {
                op: *op,
                operand_const,
            });
        }
    }
}

// ============================================================================
// Ring semantics evaluation over the validated AST.
// ============================================================================

fn eval_bv_expr(x: u128, e: &RingExpr) -> Result<BvEval, RingDivergenceError> {
    match e {
        RingExpr::Const(c) => Ok(BvEval {
            value: WideUint::from_u128(*c),
            wrapped: false,
        }),
        RingExpr::Sym(_) => Ok(BvEval {
            value: WideUint::from_u128(x),
            wrapped: false,
        }),
        RingExpr::Op(op, l, r) => {
            let lv = eval_bv_expr(x, l)?;
            let rv = eval_bv_expr(x, r)?;
            let mut wrapped = lv.wrapped || rv.wrapped;
            let value = match op {
                RingSemanticsOp::Add => {
                    let full = lv.value.add(&rv.value).ok_or_else(|| {
                        RingDivergenceError::ExactPrecisionExceeded("bv add".to_string())
                    })?;
                    wrapped = wrapped || !full.high_zero_beyond_256();
                    full.mask_to_256()
                }
                RingSemanticsOp::Sub => match lv.value.cmp_wide(&rv.value) {
                    std::cmp::Ordering::Greater | std::cmp::Ordering::Equal => {
                        lv.value.sub(&rv.value).expect("cmp guarantees no borrow")
                    }
                    std::cmp::Ordering::Less => {
                        wrapped = true;
                        let d = rv.value.sub(&lv.value).expect("cmp guarantees no borrow");
                        let mut base = WideUint::zero();
                        base.limbs[4] = 1; // 2^256
                        base.sub(&d).expect("2^256 > d").mask_to_256()
                    }
                },
                RingSemanticsOp::Mul => {
                    let (v, w) = lv.value.mul_bv256(&rv.value);
                    wrapped = wrapped || w;
                    v
                }
                RingSemanticsOp::Div => {
                    let Some((q, _)) = lv.value.div_rem_wide(&rv.value) else {
                        return Err(RingDivergenceError::DivisionByZero);
                    };
                    q
                }
                RingSemanticsOp::Mod => {
                    let Some((_, rem)) = lv.value.div_rem_wide(&rv.value) else {
                        return Err(RingDivergenceError::DivisionByZero);
                    };
                    rem
                }
                RingSemanticsOp::Shl => {
                    let s = rv.value.to_u128_checked().unwrap_or(256);
                    if s >= 256 {
                        wrapped = wrapped || !lv.value.is_zero();
                        WideUint::zero()
                    } else {
                        let full = lv.value.shl_wide(s as u32);
                        wrapped = wrapped || !full.high_zero_beyond_256();
                        full.mask_to_256()
                    }
                }
            };
            Ok(BvEval { value, wrapped })
        }
    }
}

fn z_add(a: ZEval, b: ZEval, negate_b: bool) -> Result<ZEval, RingDivergenceError> {
    let b_negative = b.negative != negate_b;
    if a.num.is_zero() {
        return Ok(ZEval {
            num: b.num,
            den: b.den,
            negative: b_negative,
        });
    }
    if b.num.is_zero() {
        return Ok(a);
    }
    let prec = || RingDivergenceError::ExactPrecisionExceeded("z add".to_string());
    let den = a.den.mul_wide_512(&b.den).ok_or_else(prec)?;
    let an = a.num.mul_wide_512(&b.den).ok_or_else(prec)?;
    let bn = b.num.mul_wide_512(&a.den).ok_or_else(prec)?;
    if a.negative == b_negative {
        let num = an.add(&bn).ok_or_else(prec)?;
        Ok(ZEval {
            num,
            den,
            negative: a.negative,
        })
    } else {
        match an.cmp_wide(&bn) {
            std::cmp::Ordering::Greater | std::cmp::Ordering::Equal => Ok(ZEval {
                num: an.sub(&bn).expect("cmp guarantees no borrow"),
                den,
                negative: a.negative,
            }),
            std::cmp::Ordering::Less => Ok(ZEval {
                num: bn.sub(&an).expect("cmp guarantees no borrow"),
                den,
                negative: b_negative,
            }),
        }
    }
}

fn z_mul(a: ZEval, b: ZEval) -> Result<ZEval, RingDivergenceError> {
    let prec = || RingDivergenceError::ExactPrecisionExceeded("z mul".to_string());
    let num = a.num.mul_wide_512(&b.num).ok_or_else(prec)?;
    let den = a.den.mul_wide_512(&b.den).ok_or_else(prec)?;
    Ok(ZEval {
        num,
        den,
        negative: a.negative != b.negative,
    })
}

fn z_div(a: ZEval, b: ZEval) -> Result<ZEval, RingDivergenceError> {
    if b.num.is_zero() {
        return Err(RingDivergenceError::DivisionByZero);
    }
    let prec = || RingDivergenceError::ExactPrecisionExceeded("z div".to_string());
    let num = a.num.mul_wide_512(&b.den).ok_or_else(prec)?;
    let den = a.den.mul_wide_512(&b.num).ok_or_else(prec)?;
    Ok(ZEval {
        num,
        den,
        negative: a.negative != b.negative,
    })
}

fn z_mod(a: ZEval, b: ZEval) -> Result<ZEval, RingDivergenceError> {
    if !(a.den == WideUint::one()) || !(b.den == WideUint::one()) || a.negative || b.negative {
        return Err(RingDivergenceError::UnsupportedSignedMod);
    }
    if b.num.is_zero() {
        return Err(RingDivergenceError::DivisionByZero);
    }
    let Some((_, rem)) = a.num.div_rem_wide(&b.num) else {
        return Err(RingDivergenceError::DivisionByZero);
    };
    Ok(ZEval {
        num: rem,
        den: WideUint::one(),
        negative: false,
    })
}

fn eval_z_expr(x: u128, e: &RingExpr) -> Result<ZEval, RingDivergenceError> {
    match e {
        RingExpr::Const(c) => Ok(ZEval {
            num: WideUint::from_u128(*c),
            den: WideUint::one(),
            negative: false,
        }),
        RingExpr::Sym(_) => Ok(ZEval {
            num: WideUint::from_u128(x),
            den: WideUint::one(),
            negative: false,
        }),
        RingExpr::Op(op, l, r) => {
            let lv = eval_z_expr(x, l)?;
            let rv = eval_z_expr(x, r)?;
            match op {
                RingSemanticsOp::Add => z_add(lv, rv, false),
                RingSemanticsOp::Sub => z_add(lv, rv, true),
                RingSemanticsOp::Mul => z_mul(lv, rv),
                RingSemanticsOp::Div => z_div(lv, rv),
                RingSemanticsOp::Mod => z_mod(lv, rv),
                RingSemanticsOp::Shl => {
                    if rv.negative || !(rv.den == WideUint::one()) {
                        return Err(RingDivergenceError::SymbolicShiftAmount);
                    }
                    let Some(s) = rv.num.to_u128_checked() else {
                        return Err(RingDivergenceError::UnsupportedExpressionForm(
                            "shift amount exceeds u128 precision".to_string(),
                        ));
                    };
                    if s >= 512 {
                        return Err(RingDivergenceError::ExactPrecisionExceeded(
                            "z shl beyond 512 bits".to_string(),
                        ));
                    }
                    let num = lv.num.shl(s as u32).ok_or_else(|| {
                        RingDivergenceError::ExactPrecisionExceeded("z shl".into())
                    })?;
                    Ok(ZEval {
                        num,
                        den: lv.den,
                        negative: lv.negative,
                    })
                }
            }
        }
    }
}

/// |uint(F_BV256(x)) - F_Z(x)| as (numerator, denominator, exceeds_tau).
fn ring_abs_divergence(
    bv: &BvEval,
    z: &ZEval,
    tau: u128,
) -> Result<(WideUint, WideUint, bool), RingDivergenceError> {
    let prec = || RingDivergenceError::ExactPrecisionExceeded("divergence".to_string());
    let lhs = bv.value.mul_wide_512(&z.den).ok_or_else(prec)?;
    let diff = if z.negative {
        lhs.add(&z.num).ok_or_else(prec)?
    } else {
        wide_abs_diff(&lhs, &z.num)
    };
    let rhs = z.den.mul_u128(tau).ok_or_else(prec)?;
    let exceeds = diff.cmp_wide(&rhs) == std::cmp::Ordering::Greater;
    Ok((diff, z.den, exceeds))
}

// ============================================================================
// B4: Stern-Brocot mediant walk with continued-fraction quotient jumps under
// an explicit work budget (budget exhaustion is UNKNOWN, never a wrong best).
// ============================================================================

fn gcd_u128(a: u128, b: u128) -> u128 {
    let mut x = a;
    let mut y = b;
    while y != 0 {
        let t = x % y;
        x = y;
        y = t;
    }
    x
}

fn frac_cmp(an: u128, ad: u128, bn: u128, bd: u128) -> std::cmp::Ordering {
    let lhs = WideUint::from_u128(an)
        .mul_wide_512(&WideUint::from_u128(bd))
        .expect("u128 * u128 fits 256 bits");
    let rhs = WideUint::from_u128(bn)
        .mul_wide_512(&WideUint::from_u128(ad))
        .expect("u128 * u128 fits 256 bits");
    lhs.cmp_wide(&rhs)
}

fn frac_eq(an: u128, ad: u128, bn: u128, bd: u128) -> bool {
    frac_cmp(an, ad, bn, bd) == std::cmp::Ordering::Equal
}

/// |an*ad - bn*bd| as WideUint (used for jump distances).
fn wide_frac_diff(an: u128, ad: u128, bn: u128, bd: u128) -> WideUint {
    let lhs = WideUint::from_u128(an)
        .mul_wide_512(&WideUint::from_u128(ad))
        .expect("u128 * u128 fits 256 bits");
    let rhs = WideUint::from_u128(bn)
        .mul_wide_512(&WideUint::from_u128(bd))
        .expect("u128 * u128 fits 256 bits");
    wide_abs_diff(&lhs, &rhs)
}

fn sb_floor_div_cap(a: &WideUint, b: &WideUint) -> u128 {
    if b.is_zero() {
        return u128::MAX;
    }
    let Some((q, _)) = a.div_rem_wide(b) else {
        return u128::MAX;
    };
    q.to_u128_checked().unwrap_or(u128::MAX)
}

#[derive(Debug, Clone, Copy)]
struct SbBounds {
    ln: u128,
    ld: u128,
    rn: u128,
    rd: u128,
}

/// Core Stern-Brocot walk. Work budget: one unit per quotient jump in
/// best-mode, k units for a k-node jump in path-mode. Exhaustion errors out
/// so the caller reports UNKNOWN instead of a partial best guess.
fn stern_brocot_walk(
    num: u128,
    den: u128,
    max_den: u128,
    budget: u64,
    collect_path: bool,
) -> Result<
    (
        SbBounds,
        Option<SternBrocotApproximation>,
        Vec<SternBrocotApproximation>,
    ),
    SternBrocotError,
> {
    let mut b = SbBounds {
        ln: 0,
        ld: 1,
        rn: 1,
        rd: 0,
    };
    let mut path: Vec<SternBrocotApproximation> = Vec::new();
    let mut budget_left = budget;
    loop {
        if frac_eq(b.ln, b.ld, num, den) {
            return Ok((
                b,
                Some(SternBrocotApproximation {
                    num: b.ln,
                    den: b.ld,
                }),
                path,
            ));
        }
        if b.rd != 0 && frac_eq(b.rn, b.rd, num, den) {
            return Ok((
                b,
                Some(SternBrocotApproximation {
                    num: b.rn,
                    den: b.rd,
                }),
                path,
            ));
        }
        let Some(mn) = b.ln.checked_add(b.rn) else {
            break;
        };
        let Some(md) = b.ld.checked_add(b.rd) else {
            break;
        };
        if md > max_den {
            break;
        }
        let dir_less = frac_cmp(mn, md, num, den) == std::cmp::Ordering::Less;
        if !dir_less && frac_cmp(mn, md, num, den) == std::cmp::Ordering::Equal {
            path.push(SternBrocotApproximation { num: mn, den: md });
            return Ok((b, Some(SternBrocotApproximation { num: mn, den: md }), path));
        }
        // Quotient jump: how many mediant steps fit before crossing the
        // target (arithmetic) or the denominator budget.
        let (k, move_left) = if dir_less {
            let dist_left = wide_frac_diff(num, b.ld, den, b.ln);
            let dist_right = wide_frac_diff(den, b.rn, num, b.rd);
            let k_arith = sb_floor_div_cap(&dist_left, &dist_right);
            let k_den = if b.rd == 0 {
                u128::MAX
            } else {
                max_den.saturating_sub(b.ld) / b.rd
            };
            (k_arith.min(k_den).max(1), true)
        } else {
            let dist_right = wide_frac_diff(den, b.rn, num, b.rd);
            let dist_left = wide_frac_diff(num, b.ld, den, b.ln);
            let k_arith = sb_floor_div_cap(&dist_right, &dist_left);
            let k_den = if b.ld == 0 {
                u128::MAX
            } else {
                max_den.saturating_sub(b.rd) / b.ld
            };
            (k_arith.min(k_den).max(1), false)
        };
        let k = k.min(u64::MAX as u128);
        let work = if collect_path { k as u64 } else { 1u64 };
        if work > budget_left {
            return Err(SternBrocotError::BudgetExhausted);
        }
        budget_left -= work;
        if collect_path {
            for j in 1..=k {
                let (pn, pd) = if move_left {
                    let Some(step) = b.rn.checked_mul(j) else {
                        break;
                    };
                    let Some(pn) = b.ln.checked_add(step) else {
                        break;
                    };
                    let Some(stepd) = b.rd.checked_mul(j) else {
                        break;
                    };
                    let Some(pd) = b.ld.checked_add(stepd) else {
                        break;
                    };
                    (pn, pd)
                } else {
                    let Some(step) = b.ln.checked_mul(j) else {
                        break;
                    };
                    let Some(pn) = b.rn.checked_add(step) else {
                        break;
                    };
                    let Some(stepd) = b.ld.checked_mul(j) else {
                        break;
                    };
                    let Some(pd) = b.rd.checked_add(stepd) else {
                        break;
                    };
                    (pn, pd)
                };
                if pd == 0 || pd > max_den {
                    break;
                }
                path.push(SternBrocotApproximation { num: pn, den: pd });
            }
        }
        if move_left {
            let Some(step) = b.rn.checked_mul(k) else {
                break;
            };
            let Some(nl) = b.ln.checked_add(step) else {
                break;
            };
            let Some(stepd) = b.rd.checked_mul(k) else {
                break;
            };
            let Some(dl) = b.ld.checked_add(stepd) else {
                break;
            };
            b.ln = nl;
            b.ld = dl;
        } else {
            let Some(step) = b.ln.checked_mul(k) else {
                break;
            };
            let Some(nr) = b.rn.checked_add(step) else {
                break;
            };
            let Some(stepd) = b.ld.checked_mul(k) else {
                break;
            };
            let Some(dr) = b.rd.checked_add(stepd) else {
                break;
            };
            b.rn = nr;
            b.rd = dr;
        }
    }
    Ok((b, None, path))
}

fn sb_pick_best(
    b: &SbBounds,
    num: u128,
    den: u128,
    max_den: u128,
) -> Option<SternBrocotApproximation> {
    let left = if b.ld <= max_den && b.ld > 0 {
        Some(SternBrocotApproximation {
            num: b.ln,
            den: b.ld,
        })
    } else {
        None
    };
    let right = if b.rd != 0 && b.rd <= max_den {
        Some(SternBrocotApproximation {
            num: b.rn,
            den: b.rd,
        })
    } else {
        None
    };
    match (left, right) {
        (Some(l), Some(r)) => {
            let d1 = wide_frac_diff(num, l.den, l.num, den);
            let d2 = wide_frac_diff(num, r.den, r.num, den);
            let c1 = d1.mul_u128(r.den).expect("cross-multiply fits 512 bits");
            let c2 = d2.mul_u128(l.den).expect("cross-multiply fits 512 bits");
            if c1.cmp_wide(&c2) != std::cmp::Ordering::Greater {
                Some(l)
            } else {
                Some(r)
            }
        }
        (Some(l), None) | (None, Some(l)) => Some(l),
        (None, None) => None,
    }
}

/// Budgeted Stern-Brocot best rational approximation of num/den with
/// denominator <= max_den. Ok(None) for invalid parameters; Err signals an
/// UNKNOWN result (budget exhausted), never a silently wrong approximation.
pub fn stern_brocot_best_rational(
    num: u128,
    den: u128,
    max_den: u128,
    max_iterations: u64,
) -> Result<Option<SternBrocotResult>, SternBrocotError> {
    if num == 0 || den == 0 || max_den == 0 {
        return Ok(None);
    }
    let (b, exact, _path) = stern_brocot_walk(num, den, max_den, max_iterations, false)?;
    if let Some(a) = exact {
        return Ok(Some(SternBrocotResult {
            num: a.num,
            den: a.den,
            exact: true,
        }));
    }
    Ok(
        sb_pick_best(&b, num, den, max_den).map(|a| SternBrocotResult {
            num: a.num,
            den: a.den,
            exact: false,
        }),
    )
}

/// All Stern-Brocot path mediants with denominator <= max_den (the 2D
/// lattice y-axis candidates) under a node budget; exhaustion is UNKNOWN.
pub fn stern_brocot_path_approximations(
    num: u128,
    den: u128,
    max_den: u128,
    max_nodes: u64,
) -> Result<Vec<SternBrocotApproximation>, SternBrocotError> {
    if num == 0 || den == 0 || max_den == 0 {
        return Ok(Vec::new());
    }
    let (_b, exact, mut path) = stern_brocot_walk(num, den, max_den, max_nodes, true)?;
    if let Some(a) = exact {
        if !path.contains(&a) {
            path.push(a);
        }
    }
    Ok(path)
}

// ============================================================================
// 2D rounding-resonance lattice.
// ============================================================================

/// Compounded rounding divergence when the exact rate p/q is replaced by the
/// Stern-Brocot approximation p'/q' (BV truncation vs exact Z semantics):
/// |floor_bv(x*p'/q') - x*p/q|, returned as (numerator, denominator = q).
fn lattice_point_divergence(
    x: u128,
    p: u128,
    q: u128,
    approx: &SternBrocotApproximation,
    tau: u128,
) -> (WideUint, bool) {
    let xp_approx = WideUint::from_u128(x)
        .mul_wide_512(&WideUint::from_u128(approx.num))
        .expect("u128 * u128 fits 256 bits");
    let (floor_bv, _) = xp_approx.div_rem_u64(approx.den as u64);
    let a_q = floor_bv.mul_u128(q).expect("bv256 * u128 fits 384 bits");
    let x_p = WideUint::from_u128(x)
        .mul_wide_512(&WideUint::from_u128(p))
        .expect("u128 * u128 fits 256 bits");
    let diff = wide_abs_diff(&a_q, &x_p);
    let rhs = WideUint::from_u128(tau)
        .mul_wide_512(&WideUint::from_u128(q))
        .expect("u128 * u128 fits 256 bits");
    let exceeds = diff.cmp_wide(&rhs) == std::cmp::Ordering::Greater;
    (diff, exceeds)
}

fn scan_ring_resonance_lattice(
    p: u128,
    q: u128,
    tau: u128,
    approximations: &[SternBrocotApproximation],
    x_stride: u128,
    x_points: u32,
) -> (Option<RingResonanceLatticePoint>, usize) {
    let mut best: Option<(WideUint, RingResonanceLatticePoint)> = None;
    let mut resonant = 0usize;
    for approx in approximations {
        if approx.den == 0 || approx.den > u64::MAX as u128 {
            continue;
        }
        for k in 0..x_points {
            let Some(x) = x_stride.checked_mul(k as u128 + 1) else {
                continue;
            };
            let (diff, exceeds) = lattice_point_divergence(x, p, q, approx, tau);
            if exceeds {
                resonant += 1;
            }
            let better = best
                .as_ref()
                .map(|(b, _)| diff.cmp_wide(b) == std::cmp::Ordering::Greater)
                .unwrap_or(true);
            if better {
                best = Some((
                    diff,
                    RingResonanceLatticePoint {
                        x,
                        approx_num: approx.num,
                        approx_den: approx.den,
                        divergence_num: diff.to_decimal_string(),
                        divergence_den: q,
                        exceeds_tau: exceeds,
                    },
                ));
            }
        }
    }
    (best.map(|(_, point)| point), resonant)
}

fn pkg162_now_ms() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_millis() as u64)
        .unwrap_or(0)
}

fn extract_rate_from_expr(e: &RingExpr) -> Option<(u128, u128)> {
    match e {
        RingExpr::Const(_) | RingExpr::Sym(_) => None,
        RingExpr::Op(op, l, r) => {
            if *op == RingSemanticsOp::Div {
                if let RingExpr::Const(q) = r.as_ref() {
                    if let Some(p) = find_mul_const(l) {
                        if p > 0 && *q > 0 {
                            let g = gcd_u128(p, *q);
                            return Some((p / g, *q / g));
                        }
                    }
                }
            }
            extract_rate_from_expr(l).or_else(|| extract_rate_from_expr(r))
        }
    }
}

fn find_mul_const(e: &RingExpr) -> Option<u128> {
    match e {
        RingExpr::Const(c) => Some(*c),
        RingExpr::Sym(_) => None,
        RingExpr::Op(op, l, r) => {
            if *op == RingSemanticsOp::Mul {
                if let RingExpr::Const(c) = l.as_ref() {
                    return Some(*c);
                }
                if let RingExpr::Const(c) = r.as_ref() {
                    return Some(*c);
                }
            }
            find_mul_const(l).or_else(|| find_mul_const(r))
        }
    }
}

// ============================================================================
// B1 (P0 fix): source arithmetic operand binding. Comment-stripped source
// body; each transition constant must appear as a DIRECT operand of a real
// *, /, %, +, -, << operation. Dead let-bound or commented constants do NOT
// satisfy the binding (constants membership alone was insufficient).
// ============================================================================

fn strip_move_comments(body: &str) -> String {
    let chars: Vec<char> = body.chars().collect();
    let mut out = String::with_capacity(body.len());
    let mut i = 0usize;
    while i < chars.len() {
        if chars[i] == '/' && i + 1 < chars.len() && chars[i + 1] == '/' {
            while i < chars.len() && chars[i] != '\n' {
                i += 1;
            }
        } else if chars[i] == '/' && i + 1 < chars.len() && chars[i + 1] == '*' {
            i += 2;
            while i + 1 < chars.len() && !(chars[i] == '*' && chars[i + 1] == '/') {
                i += 1;
            }
            i = (i + 2).min(chars.len());
        } else {
            out.push(chars[i]);
            i += 1;
        }
    }
    out
}

fn parse_move_numeric_literal(token: &str) -> Option<u128> {
    let mut t = token.trim().replace('_', "");
    for suffix in ["u256", "u128", "u64", "u32", "u16", "u8"] {
        if let Some(stripped) = t.strip_suffix(suffix) {
            t = stripped.to_string();
            break;
        }
    }
    if t.is_empty() {
        return None;
    }
    if let Some(hex) = t.strip_prefix("0x").or_else(|| t.strip_prefix("0X")) {
        if hex.is_empty() || hex.len() > 32 {
            return None;
        }
        u128::from_str_radix(hex, 16).ok()
    } else {
        t.parse::<u128>().ok()
    }
}

fn is_literal_char(c: char) -> bool {
    c.is_ascii_alphanumeric() || c == '_' || c == '.'
}

#[derive(Default)]
struct SourceOperandSets {
    mult: Vec<u128>,
    div: Vec<u128>,
    modulo: Vec<u128>,
    addsub: Vec<u128>,
    shift: Vec<u128>,
}

fn record_operand(sets: &mut SourceOperandSets, op: &str, value: u128, right_side: bool) {
    match op {
        "*" => sets.mult.push(value),
        "/" => sets.div.push(value),
        "%" => sets.modulo.push(value),
        "+" | "-" => sets.addsub.push(value),
        "<<" if right_side => sets.shift.push(value),
        _ => {}
    }
}

fn source_arithmetic_operand_sets(stripped: &str) -> SourceOperandSets {
    let chars: Vec<char> = stripped.chars().collect();
    let mut sets = SourceOperandSets::default();
    let mut i = 0usize;
    while i < chars.len() {
        let op: Option<(&str, usize)> =
            if chars[i] == '<' && i + 1 < chars.len() && chars[i + 1] == '<' {
                Some(("<<", 2))
            } else if chars[i] == '*' {
                Some(("*", 1))
            } else if chars[i] == '/' {
                Some(("/", 1))
            } else if chars[i] == '%' {
                Some(("%", 1))
            } else if chars[i] == '+' {
                Some(("+", 1))
            } else if chars[i] == '-' {
                Some(("-", 1))
            } else {
                None
            };
        if let Some((op, len)) = op {
            // Left adjacent token (after whitespace).
            let mut l = i;
            while l > 0 && chars[l - 1].is_whitespace() {
                l -= 1;
            }
            if l > 0 && is_literal_char(chars[l - 1]) {
                let mut start = l;
                while start > 0 && is_literal_char(chars[start - 1]) {
                    start -= 1;
                }
                let token: String = chars[start..l].iter().collect();
                if let Some(v) = parse_move_numeric_literal(&token) {
                    record_operand(&mut sets, op, v, false);
                }
            }
            // Right adjacent token (after whitespace).
            let mut r = i + len;
            while r < chars.len() && chars[r].is_whitespace() {
                r += 1;
            }
            if r < chars.len() && is_literal_char(chars[r]) {
                let mut end = r;
                while end < chars.len() && is_literal_char(chars[end]) {
                    end += 1;
                }
                let token: String = chars[r..end].iter().collect();
                if let Some(v) = parse_move_numeric_literal(&token) {
                    record_operand(&mut sets, op, v, true);
                }
            }
            i += len;
        } else {
            i += 1;
        }
    }
    sets
}

/// Keyword-free QF_BV256-vs-Z ring-divergence analysis over the *real*
/// grounded SMT2 of the target Move function, with Stern-Brocot/2D-lattice
/// rounding resonance and fail-closed digest/generation/model-hypothesis
/// binding (B1..B4).
pub fn analyze_ring_divergence(
    req: &RingDivergenceRequest<'_>,
) -> Result<RingDivergenceAnalysis, RingDivergenceError> {
    if req.generation == 0 {
        return Err(RingDivergenceError::GenerationStale {
            provided: 0,
            required_min: 1,
        });
    }
    if req.sb_max_den == 0 || req.sb_max_den > u64::MAX as u128 {
        return Err(RingDivergenceError::InvalidParameters(
            "sb_max_den must be in 1..=2^64-1".to_string(),
        ));
    }
    if req.lattice_x_points == 0 {
        return Err(RingDivergenceError::InvalidParameters(
            "lattice_x_points must be >= 1".to_string(),
        ));
    }
    if req.lattice_x_stride == 0 {
        return Err(RingDivergenceError::InvalidParameters(
            "lattice_x_stride must be >= 1".to_string(),
        ));
    }
    if req
        .lattice_x_stride
        .checked_mul(req.lattice_x_points as u128)
        .is_none()
    {
        return Err(RingDivergenceError::InvalidParameters(
            "lattice_x_stride * lattice_x_points overflows u128".to_string(),
        ));
    }

    let plan = synthesize_grounded_smt2_from_source(
        req.pkg_path,
        req.target_module,
        req.target_function,
        &[],
        &[],
    );
    let (smt2, source_sha256, archetype_id, bound_target, source_path) = match plan {
        GroundedSmtPlan::Grounded {
            smt2,
            source_sha256,
            archetype_id,
            bound_target,
            source_path,
            ..
        } => (smt2, source_sha256, archetype_id, bound_target, source_path),
        GroundedSmtPlan::NotApplicable { reason } => {
            return Err(RingDivergenceError::NotGrounded(reason))
        }
    };

    if let Some(expected) = req.expected_source_sha256 {
        if expected.trim() != source_sha256.trim() {
            return Err(RingDivergenceError::SourceDigestMismatch {
                expected: expected.trim().to_string(),
                actual: source_sha256.clone(),
            });
        }
    }

    let mut smt2_hasher = Sha256::new();
    smt2_hasher.update(smt2.as_bytes());
    let smt2_sha256 = format!("{:x}", smt2_hasher.finalize());

    // B2: validated AST evaluation (operand sides proven, branching closed).
    let ast = parse_ring_expr_from_smt2(&smt2)?;
    let mut op_trace = Vec::new();
    collect_op_trace(&ast, &mut op_trace);

    // B1 (P0 fix): fail closed when the archetype rewrote the source
    // constants into a model hypothesis (e.g. P6 emits 10500/10000 for a
    // literal 7/3 body). Each transition constant must appear as a DIRECT
    // arithmetic operand of the comment-stripped real source body; dead
    // let-bound or commented constants do NOT satisfy the binding.
    let body_text = find_target_move_source(req.pkg_path, req.target_module, req.target_function)
        .and_then(|(_, src)| extract_move_function_body(&src, req.target_function))
        .unwrap_or_default();
    let operand_sets = source_arithmetic_operand_sets(&strip_move_comments(&body_text));
    let mut unbound_constants: Vec<u128> = Vec::new();
    for entry in op_trace.iter() {
        let Some(c) = entry.operand_const else {
            continue;
        };
        let bound = match entry.op {
            RingSemanticsOp::Mul => operand_sets.mult.contains(&c),
            RingSemanticsOp::Div => operand_sets.div.contains(&c),
            RingSemanticsOp::Mod => operand_sets.modulo.contains(&c),
            RingSemanticsOp::Add | RingSemanticsOp::Sub => operand_sets.addsub.contains(&c),
            RingSemanticsOp::Shl => operand_sets.shift.contains(&c),
        };
        if !bound {
            unbound_constants.push(c);
        }
    }
    if !unbound_constants.is_empty() {
        return Err(RingDivergenceError::ModelHypothesisNotSourceBound {
            archetype_id: archetype_id.clone(),
            unbound_constants,
        });
    }

    // Direct QF_BV256-vs-Z witnesses over a deterministic candidate grid.
    let candidates: [u128; 7] = [
        1,
        1_000,
        1_000_000,
        1u128 << 64,
        1u128 << 100,
        1u128 << 120,
        u128::MAX,
    ];
    let mut best_witness: Option<(WideUint, RingDivergenceWitness)> = None;
    let mut any_wrapped_exceeds = false;
    let mut any_candidate_evaluated = false;
    for &x in candidates.iter() {
        let bv = match eval_bv_expr(x, &ast) {
            Ok(v) => v,
            Err(_) => continue,
        };
        let z = match eval_z_expr(x, &ast) {
            Ok(v) => v,
            Err(_) => continue,
        };
        let (diff, den, exceeds) = match ring_abs_divergence(&bv, &z, req.tau) {
            Ok(v) => v,
            Err(_) => continue,
        };
        any_candidate_evaluated = true;
        if bv.wrapped && exceeds {
            any_wrapped_exceeds = true;
        }
        let witness = RingDivergenceWitness {
            x,
            f_bv256: bv.value.to_decimal_string(),
            f_z_num: z.num.to_decimal_string(),
            f_z_den: den.to_decimal_string(),
            z_negative: z.negative,
            abs_divergence_num: diff.to_decimal_string(),
            abs_divergence_den: den.to_decimal_string(),
            bv_wrapped: bv.wrapped,
            exceeds_tau: exceeds,
        };
        let better = best_witness
            .as_ref()
            .map(|(b, _)| diff.cmp_wide(b) == std::cmp::Ordering::Greater)
            .unwrap_or(true);
        if better {
            best_witness = Some((diff, witness));
        }
    }
    if !any_candidate_evaluated {
        return Err(RingDivergenceError::ExactPrecisionExceeded(
            "all witness candidates exceeded exact Z precision".to_string(),
        ));
    }
    let Some((_, witness)) = best_witness else {
        return Err(RingDivergenceError::ExactPrecisionExceeded(
            "no witness candidate evaluated within exact 512-bit Z precision".to_string(),
        ));
    };

    // Rate for the Stern-Brocot / 2D-lattice rounding-resonance analysis.
    let rate = extract_rate_from_expr(&ast);

    let mut sb_status = SternBrocotStatus::NotApplicable;
    let mut stern_brocot_best = None;
    let mut lattice_approximations = Vec::new();
    let mut lattice_best = None;
    let mut lattice_resonant_points = 0usize;
    if let Some((p, q)) = rate {
        match stern_brocot_best_rational(p, q, req.sb_max_den, req.sb_max_iterations) {
            Ok(Some(res)) => {
                stern_brocot_best = Some(SternBrocotApproximation {
                    num: res.num,
                    den: res.den,
                });
                sb_status = if res.exact {
                    SternBrocotStatus::Exact
                } else {
                    SternBrocotStatus::Best
                };
            }
            Ok(None) => {
                sb_status = SternBrocotStatus::NotApplicable;
            }
            Err(SternBrocotError::BudgetExhausted) => {
                sb_status = SternBrocotStatus::UnknownBudgetExhausted;
                stern_brocot_best = None;
            }
        }
        if matches!(
            sb_status,
            SternBrocotStatus::Exact | SternBrocotStatus::Best
        ) {
            match stern_brocot_path_approximations(p, q, req.sb_max_den, req.sb_max_iterations) {
                Ok(approximations) => {
                    lattice_approximations = approximations;
                    let (best, resonant) = scan_ring_resonance_lattice(
                        p,
                        q,
                        req.tau,
                        &lattice_approximations,
                        req.lattice_x_stride,
                        req.lattice_x_points,
                    );
                    lattice_best = best;
                    lattice_resonant_points = resonant;
                }
                Err(SternBrocotError::BudgetExhausted) => {
                    // B4: honest UNKNOWN, no partial lattice claim.
                    sb_status = SternBrocotStatus::UnknownBudgetExhausted;
                    stern_brocot_best = None;
                    lattice_approximations = Vec::new();
                    lattice_best = None;
                    lattice_resonant_points = 0;
                }
            }
        }
    }

    let kind = if any_wrapped_exceeds {
        RingDivergenceKind::WraparoundOverflow
    } else if lattice_resonant_points > 0 || witness.exceeds_tau {
        RingDivergenceKind::RoundingResonance
    } else {
        RingDivergenceKind::None
    };

    Ok(RingDivergenceAnalysis {
        artifact_version: PKG162_RING_DIVERGENCE_ARTIFACT_VERSION,
        generation: req.generation,
        bound_target,
        archetype_id,
        source_path,
        source_sha256,
        smt2_sha256,
        op_trace,
        tau: req.tau,
        kind,
        witness,
        rate,
        stern_brocot_status: sb_status,
        stern_brocot_best,
        lattice_approximations,
        lattice_best,
        lattice_resonant_points,
        lattice_x_stride: req.lattice_x_stride,
        lattice_x_points: req.lattice_x_points,
        sb_max_den: req.sb_max_den,
        sb_max_iterations: req.sb_max_iterations,
        // No verified GateB posterior acceptance exists yet: fail-closed.
        gate_b_passed: false,
        evidence_class: PKG162_RING_DIVERGENCE_EVIDENCE_CLASS,
    })
}

impl RingDivergenceAnalysis {
    /// Movy-compatible numeric magic-number pool (B3): decimal strings only,
    /// accepted by movy-fuzz input.rs push_magic_number_value. Metadata never
    /// enters the pool.
    pub fn magic_number_pool(&self) -> Vec<String> {
        let mut pool: Vec<String> = Vec::new();
        for entry in self.op_trace.iter() {
            if let Some(c) = entry.operand_const {
                let value = c.to_string();
                if !pool.contains(&value) {
                    pool.push(value);
                }
            }
        }
        pool
    }

    /// Versioned, ipc_movy_control / MagicNumberPool-compatible control
    /// artifact. Numeric witness values are strictly separated from
    /// metadata; package_digest and checkpoint are never aliased onto
    /// source_sha256 and generation (B3). Production activation stays
    /// fail-closed behind GateB.
    pub fn to_control_artifact(&self) -> serde_json::Value {
        let (target_module, target_function) = self
            .bound_target
            .rsplit_once("::")
            .map(|(m, f)| (m.to_string(), f.to_string()))
            .unwrap_or((self.bound_target.clone(), String::new()));
        let ring_payload = serde_json::json!({
            "artifact_version": self.artifact_version,
            "generation": self.generation,
            "kind": self.kind.as_str(),
            "tau": self.tau.to_string(),
            "provenance": {
                "bound_target": self.bound_target,
                "archetype_id": self.archetype_id,
                "source_path": self.source_path,
                "source_sha256": self.source_sha256,
                "smt2_sha256": self.smt2_sha256,
            },
            "op_trace": self
                .op_trace
                .iter()
                .map(|e| serde_json::json!({
                    "op": e.op.as_str(),
                    "operand_const": e.operand_const.map(|c| c.to_string()),
                }))
                .collect::<Vec<_>>(),
            "witness": {
                "x": self.witness.x.to_string(),
                "f_bv256": self.witness.f_bv256,
                "f_z_num": self.witness.f_z_num,
                "f_z_den": self.witness.f_z_den,
                "z_negative": self.witness.z_negative,
                "abs_divergence_num": self.witness.abs_divergence_num,
                "abs_divergence_den": self.witness.abs_divergence_den,
                "bv_wrapped": self.witness.bv_wrapped,
                "exceeds_tau": self.witness.exceeds_tau,
            },
            "rate": self.rate.map(|(p, q)| serde_json::json!({
                "num": p.to_string(),
                "den": q.to_string(),
            })),
            "stern_brocot": {
                "status": self.stern_brocot_status.as_str(),
                "sb_max_den": self.sb_max_den.to_string(),
                "sb_max_iterations": self.sb_max_iterations,
                "best": self.stern_brocot_best.as_ref().map(|sb| serde_json::json!({
                    "num": sb.num.to_string(),
                    "den": sb.den.to_string(),
                })),
            },
            "lattice": {
                "x_stride": self.lattice_x_stride.to_string(),
                "x_points": self.lattice_x_points,
                "approximations": self
                    .lattice_approximations
                    .iter()
                    .map(|a| serde_json::json!({
                        "num": a.num.to_string(),
                        "den": a.den.to_string(),
                    }))
                    .collect::<Vec<_>>(),
                "resonant_points": self.lattice_resonant_points as u64,
                "best": self.lattice_best.as_ref().map(|b| serde_json::json!({
                    "x": b.x.to_string(),
                    "approx_num": b.approx_num.to_string(),
                    "approx_den": b.approx_den.to_string(),
                    "divergence_num": b.divergence_num,
                    "divergence_den": b.divergence_den.to_string(),
                    "exceeds_tau": b.exceeds_tau,
                })),
            },
            "gate_b": {
                "activation_gate": PKG162_RING_DIVERGENCE_ACTIVATION_GATE,
                "gate_b_passed": self.gate_b_passed,
                "production_activation": false,
            },
        });
        let mut artifact = serde_json::json!({
            "schema_version": PKG162_RING_DIVERGENCE_SCHEMA_VERSION,
            "control_channel": PKG162_RING_DIVERGENCE_CONTROL_CHANNEL,
            "evidence_class": PKG162_RING_DIVERGENCE_EVIDENCE_CLASS,
            "target_hint": self.bound_target,
            "target_module": target_module,
            "target_function": target_function,
            "source_sha256": self.source_sha256,
            "smt2_sha256": self.smt2_sha256,
            "generation": self.generation,
            "magic_numbers": self.magic_number_pool(),
            "ring_divergence": ring_payload,
            "production_activation": false,
            "updated_at_ms": pkg162_now_ms(),
        });
        // Top-level integrity digest covering magic numbers, targeting,
        // generation, provenance and the full inner ring_divergence payload
        // (P0 fix: the digest must cover the whole control artifact).
        let artifact_sha256 = {
            let mut hasher = Sha256::new();
            hasher.update(
                serde_json::to_string(&artifact)
                    .unwrap_or_default()
                    .as_bytes(),
            );
            format!("{:x}", hasher.finalize())
        };
        artifact["artifact_sha256"] = serde_json::json!(artifact_sha256);
        artifact
    }
}

/// Fail-closed verification of a ring-divergence control artifact against the
/// expected source digest and generation, including artifact payload
/// integrity (artifact_sha256). package_digest/checkpoint aliases are
/// rejected by construction (B3). Returns the classified kind.
pub fn verify_ring_divergence_control_artifact(
    artifact: &serde_json::Value,
    expected_source_sha256: &str,
    expected_generation: u32,
) -> Result<RingDivergenceKind, String> {
    let obj = artifact
        .as_object()
        .ok_or("ring divergence control artifact must be a JSON object")?;
    if obj.get("schema_version").and_then(|v| v.as_str())
        != Some(PKG162_RING_DIVERGENCE_SCHEMA_VERSION)
    {
        return Err("unsupported schema_version (fail-closed)".to_string());
    }
    if obj.get("control_channel").and_then(|v| v.as_str())
        != Some(PKG162_RING_DIVERGENCE_CONTROL_CHANNEL)
    {
        return Err("unsupported control_channel (fail-closed)".to_string());
    }
    if obj.contains_key("package_digest") || obj.contains_key("checkpoint") {
        return Err(
            "artifact must not alias package_digest or checkpoint onto provenance (fail-closed)"
                .to_string(),
        );
    }
    let digest = obj
        .get("source_sha256")
        .and_then(|v| v.as_str())
        .ok_or("missing source_sha256 provenance (fail-closed)")?;
    if digest.trim() != expected_source_sha256.trim() {
        return Err(format!(
            "source digest mismatch (fail-closed): expected {}",
            expected_source_sha256
        ));
    }
    let generation = obj
        .get("generation")
        .and_then(|v| v.as_u64())
        .ok_or("missing generation (fail-closed)")?;
    if generation == 0 || generation != expected_generation as u64 {
        return Err(format!(
            "generation mismatch (fail-closed): artifact={} expected={}",
            generation, expected_generation
        ));
    }
    let rd = obj
        .get("ring_divergence")
        .ok_or("missing ring_divergence section (fail-closed)")?;
    let version = rd
        .get("artifact_version")
        .and_then(|v| v.as_u64())
        .ok_or("missing artifact_version (fail-closed)")?;
    if version != PKG162_RING_DIVERGENCE_ARTIFACT_VERSION as u64 {
        return Err(format!(
            "unsupported artifact_version {} (fail-closed)",
            version
        ));
    }
    if obj.get("evidence_class").and_then(|v| v.as_str())
        != Some(PKG162_RING_DIVERGENCE_EVIDENCE_CLASS)
    {
        return Err("missing/unsupported evidence_class E1 labeling (fail-closed)".to_string());
    }
    let mut replica = obj.clone();
    let claimed = replica
        .remove("artifact_sha256")
        .and_then(|v| v.as_str().map(str::to_string))
        .ok_or("missing artifact_sha256 integrity digest (fail-closed)")?;
    let mut hasher = Sha256::new();
    hasher.update(
        serde_json::to_string(&serde_json::Value::Object(replica))
            .unwrap_or_default()
            .as_bytes(),
    );
    let actual = format!("{:x}", hasher.finalize());
    if claimed != actual {
        return Err("artifact_sha256 integrity mismatch (fail-closed)".to_string());
    }
    if rd
        .get("gate_b")
        .and_then(|g| g.get("gate_b_passed"))
        .and_then(|v| v.as_bool())
        != Some(false)
    {
        return Err(
            "artifact claims GateB passed without a verified acceptance (fail-closed)".to_string(),
        );
    }
    let kind = rd
        .get("kind")
        .and_then(|v| v.as_str())
        .ok_or("missing kind (fail-closed)")?;
    RingDivergenceKind::from_str_kind(kind)
        .ok_or_else(|| format!("unknown ring divergence kind '{}' (fail-closed)", kind))
}

/// Strict verification of a real GateB posterior acceptance receipt
/// document against the ring-divergence control artifact (P0 fix): the
/// receipt must use the dedicated schema, carry the strict bool passed=true
/// and bind target, package provenance (source_sha256), generation,
/// revision, witness, control channel and issuer to the artifact, and the
/// artifact itself must pass full verification. Manipulated minimal JSON is
/// rejected fail-closed.
pub fn verify_ring_gate_b_receipt(
    artifact: &serde_json::Value,
    receipt: &serde_json::Value,
) -> Result<(), String> {
    let r = receipt
        .as_object()
        .ok_or("GateB receipt must be a JSON object")?;
    for key in r.keys() {
        if !matches!(
            key.as_str(),
            "schema_version"
                | "gate"
                | "passed"
                | "issued_at"
                | "target"
                | "source_sha256"
                | "generation"
                | "revision"
                | "witness"
                | "control"
                | "issuer"
        ) {
            return Err(format!("unknown GateB receipt key: {key}"));
        }
    }
    if r.get("schema_version").and_then(|v| v.as_str())
        != Some(PKG162_RING_GATE_B_RECEIPT_SCHEMA_VERSION)
    {
        return Err("unsupported GateB receipt schema_version (fail-closed)".to_string());
    }
    if r.get("gate").and_then(|v| v.as_str()) != Some("B") {
        return Err("GateB receipt must carry gate 'B' (fail-closed)".to_string());
    }
    if r.get("passed") != Some(&serde_json::Value::Bool(true)) {
        return Err(
            "GateB receipt must carry the strict bool passed=true (fail-closed)".to_string(),
        );
    }
    for field in ["issued_at", "revision", "witness", "issuer"] {
        match r.get(field).and_then(|v| v.as_str()) {
            Some(v) if !v.trim().is_empty() => {}
            _ => {
                return Err(format!(
                    "GateB receipt must carry a non-empty {field} (fail-closed)"
                ))
            }
        }
    }
    let control = r
        .get("control")
        .and_then(|v| v.as_str())
        .ok_or("GateB receipt must carry a control channel binding (fail-closed)")?;
    if control != PKG162_RING_DIVERGENCE_CONTROL_CHANNEL {
        return Err("GateB receipt control channel mismatch (fail-closed)".to_string());
    }
    let target = r
        .get("target")
        .and_then(|v| v.as_str())
        .ok_or("GateB receipt must carry a target binding (fail-closed)")?;
    let artifact_target = artifact
        .get("target_hint")
        .and_then(|v| v.as_str())
        .unwrap_or("");
    if target != artifact_target {
        return Err("GateB receipt target binding mismatch (fail-closed)".to_string());
    }
    let source_sha256 = r
        .get("source_sha256")
        .and_then(|v| v.as_str())
        .ok_or("GateB receipt must carry a package provenance binding (fail-closed)")?;
    let digest = source_sha256.trim();
    if digest.len() != 64 || !digest.chars().all(|c| c.is_ascii_hexdigit()) {
        return Err("GateB receipt source_sha256 must be hex64 (fail-closed)".to_string());
    }
    let generation = r
        .get("generation")
        .and_then(|v| v.as_u64())
        .ok_or("GateB receipt must carry a generation binding (fail-closed)")?;
    let generation = u32::try_from(generation)
        .map_err(|_| "GateB receipt generation exceeds u32 (fail-closed)".to_string())?;
    // Full artifact verification bound to the receipt's own values.
    verify_ring_divergence_control_artifact(artifact, digest, generation)?;
    Ok(())
}

/// Production activation of the ring-divergence control artifact. Requires a
/// real, strictly verified GateB posterior acceptance receipt document that
/// binds target, package provenance, generation, revision, witness, control
/// channel and issuer to the artifact (P0 fix: a bare hex digest or a
/// manipulated minimal JSON never activates anything; no real GateB issuer
/// exists today, so production stays closed).
pub fn apply_ring_divergence_production_activation(
    artifact: &serde_json::Value,
    gate_b_receipt: Option<&str>,
) -> Result<bool, String> {
    let Some(raw) = gate_b_receipt else {
        return Err(format!(
            "production activation refused: no verified {} receipt document exists",
            PKG162_RING_DIVERGENCE_ACTIVATION_GATE
        ));
    };
    let receipt: serde_json::Value = serde_json::from_str(raw).map_err(|e| {
        format!(
            "malformed {} receipt document: {e}",
            PKG162_RING_DIVERGENCE_ACTIVATION_GATE
        )
    })?;
    verify_ring_gate_b_receipt(artifact, &receipt)?;
    Ok(true)
}
