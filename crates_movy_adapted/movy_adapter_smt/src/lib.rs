//! `movy_adapter_smt`: 256-Bit `QF_BV` Dual-Solver Racer Bridge (`cvc5 1.4.2` + `Z3 4.13.4`).
//!
//! Bridges Movy v0.0.4's `ConcolicState` (`movy-fuzz/src/executor/concolic.rs`) with
//! external `cvc5` (`--bitblast=eager`) and `Z3` for 256-bit Q64.64 shift/mul/div constraints
//! (`checked_shlw`, `div_round`, `mul_div`, `create_from_rational`) without 64-bit truncation.

use serde::{Deserialize, Serialize};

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
