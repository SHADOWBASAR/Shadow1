//! PKG162-ALGEBRA-B: keyword-free QF_BV256-vs-Z ring divergence with
//! Stern-Brocot/2D-lattice rounding resonance.
//!
//! Busreview NO-GO B coverage: B1 model-hypothesis fail-closed (7/3 must not
//! be analyzed as 10500/10000), B2 AST operand-side/branching fail-closed,
//! B3 Movy-compatible numeric magic numbers + real-parser pool growth (the
//! Movy-side execution test lives in
//! external_frameworks/movy/crates/movy-fuzz/tests/), B4 budgeted
//! Stern-Brocot quotient jumps with UNKNOWN on budget exhaustion.
//!
//! E1 evidence only: all fixtures are temporary local Move packages; no
//! production activation, no synthetic success rewards, GateB stays closed.

use shadow_rust_controller::ring_resonance::{
    analyze_ring_divergence, apply_ring_divergence_production_activation, extract_ring_op_trace,
    parse_ring_expr_from_smt2, stern_brocot_best_rational, stern_brocot_path_approximations,
    verify_ring_divergence_control_artifact, RingDivergenceError, RingDivergenceKind,
    RingDivergenceRequest, RingExpr, RingOpTraceEntry, RingSemanticsOp, SternBrocotApproximation,
    SternBrocotError, SternBrocotStatus, PKG162_RING_DIVERGENCE_ACTIVATION_GATE,
    PKG162_RING_DIVERGENCE_ARTIFACT_VERSION, PKG162_RING_DIVERGENCE_CONTROL_CHANNEL,
    PKG162_RING_DIVERGENCE_SCHEMA_VERSION,
};
use std::path::PathBuf;

fn temp_pkg(tag: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!(
        "pkg162_ring_{}_{}_{}",
        tag,
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .expect("clock after epoch")
            .as_nanos()
    ));
    std::fs::create_dir_all(dir.join("sources")).expect("create temporary package");
    dir
}

/// P6 dust fixture with a literal 7/3 body. P6 synthesizes the MODEL
/// constants 10500/10000 (10000 + default bonus 500), which are NOT the
/// source expression constants: the analysis must fail closed (B1).
/// Parameter types are u32 because the pre-existing parse_move_u128_literal
/// quirk would read u256/u128/u64 parameter suffixes as decimal constants
/// (256/128/64) and perturb archetype constant selection.
fn write_dust_pkg(tag: &str) -> PathBuf {
    let dir = temp_pkg(tag);
    std::fs::write(
        dir.join("Move.toml"),
        r#"[package]
name = "pkg162_ring_a"
edition = "2024.beta"
"#,
    )
    .unwrap();
    std::fs::write(
        dir.join("sources").join("dust_math.move"),
        r#"module pkg162_ring_a::dust_math {
    public fun liquidate_dust_position(debt: u32, collateral: u32): u32 {
        let seized = (debt * 7) / 3;
        if (seized > collateral) { collateral } else { seized }
    }
}
"#,
    )
    .unwrap();
    dir
}

/// M2 rate fixture whose grounded transition equation uses the REAL source
/// constants: (bvudiv (bvmul amount_in (_ bv30 256)) (_ bv100 256)), so the
/// structural trace is Mul(30) -> Div(100), rate 3/10, source-bound.
fn write_rate_pkg(tag: &str) -> PathBuf {
    let dir = temp_pkg(tag);
    std::fs::write(
        dir.join("Move.toml"),
        r#"[package]
name = "pkg162_ring_c"
edition = "2024.beta"
"#,
    )
    .unwrap();
    std::fs::write(
        dir.join("sources").join("rate_math.move"),
        r#"module pkg162_ring_c::rate_math {
    public fun scale_basis_points(amount: u256): u256 {
        (amount * 30) / 100
    }
}
"#,
    )
    .unwrap();
    dir
}

/// A1 shift fixture: real transition (bvshl pre_val (_ bv200 256)); x << 200
/// wraps the BV256 ring while Z semantics stays exact.
fn write_shift_pkg(tag: &str) -> PathBuf {
    let dir = temp_pkg(tag);
    std::fs::write(
        dir.join("Move.toml"),
        r#"[package]
name = "pkg162_ring_b"
edition = "2024.beta"
"#,
    )
    .unwrap();
    std::fs::write(
        dir.join("sources").join("shift_math.move"),
        r#"module pkg162_ring_b::shift_math {
    public fun wide_shift_window(n: u256): u256 {
        (n << 200)
    }
}
"#,
    )
    .unwrap();
    dir
}

fn mul_entry(c: u128) -> RingOpTraceEntry {
    RingOpTraceEntry {
        op: RingSemanticsOp::Mul,
        operand_const: Some(c),
    }
}

fn div_entry(c: u128) -> RingOpTraceEntry {
    RingOpTraceEntry {
        op: RingSemanticsOp::Div,
        operand_const: Some(c),
    }
}

#[test]
fn pkg162_ring_trace_extraction_is_structural_and_keyword_free() {
    let smt2 = "(set-logic QF_BV)\n(assert (= post_val (bvudiv (bvmul pre_val (_ bv33 256)) (_ bv1000 256))))\n(assert (bvule pre_val (bvshl (_ bv1 256) (_ bv192 256))))\n(assert (= post_val (_ bv0 256)))\n";
    let trace = extract_ring_op_trace(smt2);
    assert_eq!(
        trace,
        vec![mul_entry(33), div_entry(1000)],
        "innermost-first evaluation order with direct constant operands"
    );
    let symbolic = "(assert (= post_val (bvmul pre_val other_sym)))";
    assert_eq!(
        extract_ring_op_trace(symbolic),
        vec![RingOpTraceEntry {
            op: RingSemanticsOp::Mul,
            operand_const: None,
        }]
    );
    assert!(extract_ring_op_trace("(assert (bvugt a b))").is_empty());
    assert!(extract_ring_op_trace("").is_empty());
}

#[test]
fn pkg162_ring_ast_left_const_non_invertible_fails_closed() {
    // (bvsub (_ bv10 256) pre_val) is 10 - x, not x - 10: fail closed (B2).
    assert_eq!(
        parse_ring_expr_from_smt2("(assert (= post_val (bvsub (_ bv10 256) pre_val)))"),
        Err(RingDivergenceError::LeftConstNonInvertible {
            op: RingSemanticsOp::Sub
        })
    );
    assert_eq!(
        parse_ring_expr_from_smt2("(assert (= post_val (bvudiv (_ bv3 256) pre_val)))"),
        Err(RingDivergenceError::LeftConstNonInvertible {
            op: RingSemanticsOp::Div
        })
    );
    assert_eq!(
        parse_ring_expr_from_smt2("(assert (= post_val (bvurem (_ bv7 256) pre_val)))"),
        Err(RingDivergenceError::LeftConstNonInvertible {
            op: RingSemanticsOp::Mod
        })
    );
    // Left-const non-invertible Shl: (bvshl (_ bv1 256) pre_val) shifts a
    // constant BY x, which is not a proven unary chain. Classification takes
    // precedence over the symbolic-shift check (VM2 busreview finding).
    assert_eq!(
        parse_ring_expr_from_smt2("(assert (= post_val (bvshl (_ bv1 256) pre_val)))"),
        Err(RingDivergenceError::LeftConstNonInvertible {
            op: RingSemanticsOp::Shl
        })
    );
    // A genuinely symbolic shift amount (x as the shift distance of a sym
    // expression) fails closed as SymbolicShiftAmount.
    assert_eq!(
        parse_ring_expr_from_smt2(
            "(assert (= post_val (bvshl (bvmul pre_val (_ bv2 256)) pre_val)))"
        ),
        Err(RingDivergenceError::SymbolicShiftAmount)
    );
}

#[test]
fn pkg162_ring_ast_branching_and_multi_symbol_fails_closed() {
    // Branching (ite) is not a proven ring chain.
    match parse_ring_expr_from_smt2(
        "(assert (= post_val (bvadd (ite pre_val (_ bv1 256) (_ bv2 256)) (_ bv3 256))))",
    ) {
        Err(RingDivergenceError::UnsupportedExpressionForm(_)) => {}
        other => panic!("expected UnsupportedExpressionForm, got {:?}", other),
    }
    // Two distinct symbolic inputs cannot fold to one ring variable.
    match parse_ring_expr_from_smt2("(assert (= post_val (bvmul pre_val other_sym)))") {
        Err(RingDivergenceError::MultipleSymbolicInputs { symbols }) => {
            assert!(symbols.contains(&"pre_val".to_string()));
            assert!(symbols.contains(&"other_sym".to_string()));
        }
        other => panic!("expected MultipleSymbolicInputs, got {:?}", other),
    }
    // Hex masks are not decimal bv literals: fail closed honestly.
    match parse_ring_expr_from_smt2(
        "(assert (= post_val (bvmul pre_val #x00000000000000000000000000000000000000000000000000000000000000ff)))",
    ) {
        Err(RingDivergenceError::UnsupportedExpressionForm(_)) => {}
        other => panic!("expected UnsupportedExpressionForm, got {:?}", other),
    }
}

#[test]
fn pkg162_ring_ast_accepts_proven_unary_chains() {
    // Commutative left-const Mul is sound: (bvmul (_ bv7 256) x) == x * 7.
    let ast = parse_ring_expr_from_smt2("(assert (= post_val (bvmul (_ bv7 256) pre_val)))")
        .expect("commutative left-const mul parses");
    assert!(matches!(ast, RingExpr::Op(RingSemanticsOp::Mul, _, _)));
    // Nested proven chains with a single symbolic input.
    parse_ring_expr_from_smt2(
        "(assert (= post_val (bvadd (bvmul pre_val (_ bv7 256)) (_ bv3 256))))",
    )
    .expect("nested unary chain parses");
    parse_ring_expr_from_smt2(
        "(assert (= post_val (bvudiv (bvmul pre_val (_ bv33 256)) (_ bv1000 256))))",
    )
    .expect("mul-div chain parses");
}

#[test]
fn pkg162_ring_model_hypothesis_7_over_3_fails_closed() {
    // B1: P6 grounds a literal (debt * 7) / 3 body into the MODEL constants
    // 10500/10000 (10000 + default bonus 500). That is a model hypothesis,
    // not the source expression: the analysis must fail closed and must NOT
    // silently analyze 7/3 as 10500/10000.
    let pkg = write_dust_pkg("b1");
    let req = RingDivergenceRequest::new(&pkg, "dust_math", "liquidate_dust_position", 1, 1);
    match analyze_ring_divergence(&req) {
        Err(RingDivergenceError::ModelHypothesisNotSourceBound {
            archetype_id,
            unbound_constants,
        }) => {
            assert_eq!(archetype_id, "P6_TOXIC_DUST_LIQUIDATION_SKEW");
            assert!(unbound_constants.contains(&10500));
            assert!(unbound_constants.contains(&10000));
            assert!(!unbound_constants.contains(&7));
            assert!(!unbound_constants.contains(&3));
        }
        other => panic!(
            "expected ModelHypothesisNotSourceBound, got {:?}",
            other.map(|a| a.kind)
        ),
    }
    let _ = std::fs::remove_dir_all(&pkg);
}

#[test]
fn pkg162_ring_non_divergence_reports_kind_none() {
    let pkg = write_rate_pkg("nondiv");
    let mut req =
        RingDivergenceRequest::new(&pkg, "rate_math", "scale_basis_points", 10u128.pow(30), 1);
    // Generous Stern-Brocot budget: the exact rate 3/10 is reachable.
    req.sb_max_den = 10_000;
    let analysis = analyze_ring_divergence(&req).expect("grounded ring analysis");
    assert_eq!(analysis.op_trace, vec![mul_entry(30), div_entry(100)]);
    assert_eq!(analysis.rate, Some((3, 10)));
    assert_eq!(
        analysis.stern_brocot_best,
        Some(SternBrocotApproximation { num: 3, den: 10 })
    );
    assert_eq!(analysis.stern_brocot_status, SternBrocotStatus::Exact);
    assert_eq!(analysis.kind, RingDivergenceKind::None);
    assert!(!analysis.witness.exceeds_tau);
    assert!(!analysis.witness.bv_wrapped);
    assert_eq!(analysis.lattice_resonant_points, 0);
    assert!(analysis.lattice_best.is_some());
    let _ = std::fs::remove_dir_all(&pkg);
}

#[test]
fn pkg162_ring_rounding_resonance_detected_on_2d_lattice() {
    let pkg = write_rate_pkg("resonance");
    let mut req = RingDivergenceRequest::new(&pkg, "rate_math", "scale_basis_points", 1, 1);
    // Coarse magic-number pool budget: the best approximation of 3/10 with
    // denominator <= 7 is 2/7; substituting it loses x/70 per input x.
    req.sb_max_den = 7;
    let analysis = analyze_ring_divergence(&req).expect("grounded ring analysis");
    assert_eq!(analysis.kind, RingDivergenceKind::RoundingResonance);
    assert!(analysis.lattice_resonant_points > 0);
    let best = analysis.lattice_best.as_ref().expect("best lattice point");
    assert!(best.exceeds_tau);
    assert!(best.x >= req.lattice_x_stride);
    assert_eq!(
        analysis.stern_brocot_best,
        Some(SternBrocotApproximation { num: 2, den: 7 })
    );
    assert_eq!(analysis.stern_brocot_status, SternBrocotStatus::Best);
    // The direct BV-vs-Z witness itself stays non-wrapping: the divergence
    // is purely rounding-driven, not a bitvector wraparound.
    assert!(!analysis.witness.bv_wrapped);
    let _ = std::fs::remove_dir_all(&pkg);
}

#[test]
fn pkg162_ring_wraparound_overflow_detected() {
    let pkg = write_shift_pkg("overflow");
    let req = RingDivergenceRequest::new(&pkg, "shift_math", "wide_shift_window", 1000, 1);
    let analysis = analyze_ring_divergence(&req).expect("grounded ring analysis");
    assert_eq!(
        analysis.op_trace,
        vec![RingOpTraceEntry {
            op: RingSemanticsOp::Shl,
            operand_const: Some(200),
        }]
    );
    assert_eq!(analysis.kind, RingDivergenceKind::WraparoundOverflow);
    assert!(analysis.witness.bv_wrapped);
    assert!(analysis.witness.exceeds_tau);
    assert_ne!(analysis.witness.f_bv256, analysis.witness.f_z_num);
    assert_ne!(analysis.witness.f_bv256, "0");
    assert_ne!(analysis.witness.f_z_num, "0");
    // No Mul->Div pair: no rate, Stern-Brocot honestly NotApplicable.
    assert!(analysis.rate.is_none());
    assert!(analysis.stern_brocot_best.is_none());
    assert_eq!(
        analysis.stern_brocot_status,
        SternBrocotStatus::NotApplicable
    );
    assert!(analysis.lattice_best.is_none());
    let _ = std::fs::remove_dir_all(&pkg);
}

#[test]
fn pkg162_ring_digest_mismatch_fails_closed() {
    let pkg = write_rate_pkg("digest");
    let mut req = RingDivergenceRequest::new(&pkg, "rate_math", "scale_basis_points", 1, 1);
    req.expected_source_sha256 = Some("deadbeefdeadbeef");
    match analyze_ring_divergence(&req) {
        Err(RingDivergenceError::SourceDigestMismatch { expected, actual }) => {
            assert_eq!(expected, "deadbeefdeadbeef");
            assert_eq!(actual.len(), 64, "real source_sha256 provenance is hex64");
        }
        other => panic!(
            "expected SourceDigestMismatch, got {:?}",
            other.map(|a| a.kind)
        ),
    }
    let _ = std::fs::remove_dir_all(&pkg);
}

#[test]
fn pkg162_ring_generation_stale_fails_closed() {
    let pkg = write_rate_pkg("gen");
    let req = RingDivergenceRequest::new(&pkg, "rate_math", "scale_basis_points", 1, 0);
    assert_eq!(
        analyze_ring_divergence(&req),
        Err(RingDivergenceError::GenerationStale {
            provided: 0,
            required_min: 1
        })
    );
    let _ = std::fs::remove_dir_all(&pkg);
}

#[test]
fn pkg162_ring_not_grounded_fails_closed() {
    let pkg = write_rate_pkg("missing");
    let req = RingDivergenceRequest::new(&pkg, "rate_math", "does_not_exist", 1, 1);
    match analyze_ring_divergence(&req) {
        Err(RingDivergenceError::NotGrounded(reason)) => {
            assert!(reason.contains("does_not_exist") || reason.contains("not found"))
        }
        other => panic!("expected NotGrounded, got {:?}", other.map(|a| a.kind)),
    }
    let _ = std::fs::remove_dir_all(&pkg);
}

#[test]
fn pkg162_stern_brocot_budgeted_quotient_jumps() {
    // Classic small cases.
    let best = stern_brocot_best_rational(21, 20, 7, 100).expect("walk ok");
    assert_eq!(
        best,
        Some(shadow_rust_controller::ring_resonance::SternBrocotResult {
            num: 1,
            den: 1,
            exact: false
        })
    );
    let exact = stern_brocot_best_rational(21, 20, 20, 100).expect("walk ok");
    assert_eq!(exact.map(|r| (r.num, r.den, r.exact)), Some((21, 20, true)));
    // B4 jump efficiency: N/1 with a tiny budget must terminate exactly via
    // a quotient jump instead of N naive mediant iterations.
    let jumped =
        stern_brocot_best_rational(1_000_000_000_000, 1, 1_000_000_000_000, 100).expect("walk ok");
    assert_eq!(
        jumped.map(|r| (r.num, r.den, r.exact)),
        Some((1_000_000_000_000, 1, true))
    );
    // Long continued fraction (Fibonacci ratio 6765/4181): budget exhaustion
    // is UNKNOWN, and a sufficient budget reaches the exact node.
    assert_eq!(
        stern_brocot_best_rational(6765, 4181, 100_000, 5),
        Err(SternBrocotError::BudgetExhausted)
    );
    let fib = stern_brocot_best_rational(6765, 4181, 100_000, 100).expect("walk ok");
    assert_eq!(
        fib.map(|r| (r.num, r.den, r.exact)),
        Some((6765, 4181, true))
    );
    // Invalid parameters are Ok(None), not an error.
    assert_eq!(stern_brocot_best_rational(0, 20, 10, 100), Ok(None));
    assert_eq!(stern_brocot_best_rational(21, 0, 10, 100), Ok(None));
    // Path approximations equal the naive mediant sequence for 21/20.
    let path = stern_brocot_path_approximations(21, 20, 7, 100).expect("path ok");
    let expected: Vec<(u128, u128)> = vec![
        (1, 1),
        (2, 1),
        (3, 2),
        (4, 3),
        (5, 4),
        (6, 5),
        (7, 6),
        (8, 7),
    ];
    assert_eq!(
        path.iter().map(|a| (a.num, a.den)).collect::<Vec<_>>(),
        expected
    );
    // Path node budget exhaustion is UNKNOWN.
    assert_eq!(
        stern_brocot_path_approximations(21, 20, 7, 5),
        Err(SternBrocotError::BudgetExhausted)
    );
}

#[test]
fn pkg162_ring_sb_budget_exhaustion_reports_unknown() {
    let pkg = write_rate_pkg("sbudget");
    let mut req =
        RingDivergenceRequest::new(&pkg, "rate_math", "scale_basis_points", 10u128.pow(30), 1);
    // One iteration is not enough for the 3/10 continued fraction walk.
    req.sb_max_iterations = 1;
    let analysis = analyze_ring_divergence(&req).expect("grounded ring analysis");
    assert_eq!(
        analysis.stern_brocot_status,
        SternBrocotStatus::UnknownBudgetExhausted
    );
    assert!(analysis.stern_brocot_best.is_none());
    assert!(analysis.lattice_best.is_none());
    assert!(analysis.lattice_approximations.is_empty());
    assert_eq!(analysis.lattice_resonant_points, 0);
    // Honest UNKNOWN: no resonance claim is derived from an exhausted walk.
    assert_eq!(analysis.kind, RingDivergenceKind::None);
    let _ = std::fs::remove_dir_all(&pkg);
}

#[test]
fn pkg162_ring_control_artifact_movy_compatible_and_gate_b_fail_closed() {
    let pkg = write_rate_pkg("artifact");
    let mut req = RingDivergenceRequest::new(&pkg, "rate_math", "scale_basis_points", 1, 3);
    req.sb_max_den = 7;
    let analysis = analyze_ring_divergence(&req).expect("grounded ring analysis");
    let artifact = analysis.to_control_artifact();

    assert_eq!(
        artifact["schema_version"],
        PKG162_RING_DIVERGENCE_SCHEMA_VERSION
    );
    assert_eq!(
        artifact["control_channel"],
        PKG162_RING_DIVERGENCE_CONTROL_CHANNEL
    );
    assert_eq!(artifact["target_module"], "rate_math");
    assert_eq!(artifact["target_function"], "scale_basis_points");
    assert_eq!(artifact["target_hint"], "rate_math::scale_basis_points");
    assert_eq!(artifact["generation"], 3);
    assert_eq!(artifact["evidence_class"], "E1_model_hypothesis");
    // B3: provenance fields are never aliased onto package_digest/checkpoint.
    let obj = artifact.as_object().expect("artifact object");
    assert!(!obj.contains_key("package_digest"));
    assert!(!obj.contains_key("checkpoint"));
    assert_eq!(artifact["source_sha256"], analysis.source_sha256.as_str());

    // B3: magic numbers are Movy-compatible NUMERIC decimal strings only.
    let magic = artifact["magic_numbers"].as_array().expect("magic pool");
    assert_eq!(magic.len(), 2);
    for entry in magic {
        let value = entry.as_str().expect("numeric string entry");
        assert!(!value.contains('='), "metadata must not enter the pool");
        assert!(value.parse::<u128>().is_ok());
    }
    assert_eq!(magic[0], "30");
    assert_eq!(magic[1], "100");

    assert_eq!(
        artifact["ring_divergence"]["artifact_version"],
        PKG162_RING_DIVERGENCE_ARTIFACT_VERSION
    );
    assert_eq!(artifact["ring_divergence"]["generation"], 3);
    assert_eq!(artifact["ring_divergence"]["kind"], "rounding_resonance");
    assert_eq!(
        artifact["ring_divergence"]["stern_brocot"]["status"],
        "best"
    );

    // GateB stays fail-closed: no production activation before GateB.
    assert_eq!(artifact["production_activation"], false);
    assert_eq!(
        artifact["ring_divergence"]["gate_b"]["gate_b_passed"],
        false
    );
    assert_eq!(
        artifact["ring_divergence"]["gate_b"]["activation_gate"],
        PKG162_RING_DIVERGENCE_ACTIVATION_GATE
    );

    // Roundtrip verification with correct digest + generation.
    let kind = verify_ring_divergence_control_artifact(&artifact, &analysis.source_sha256, 3)
        .expect("verify artifact");
    assert_eq!(kind, RingDivergenceKind::RoundingResonance);
    // Wrong digest / wrong generation fail closed.
    let wrong_digest = "0".repeat(64);
    assert!(verify_ring_divergence_control_artifact(&artifact, &wrong_digest, 3).is_err());
    assert!(
        verify_ring_divergence_control_artifact(&artifact, &analysis.source_sha256, 4).is_err()
    );
    // Payload tampering breaks artifact_sha256 integrity.
    let mut tampered = artifact.clone();
    tampered["ring_divergence"]["kind"] = serde_json::json!("none");
    assert!(
        verify_ring_divergence_control_artifact(&tampered, &analysis.source_sha256, 3).is_err()
    );
    // Top-level integrity: tampering the magic-number pool must also break
    // the whole-artifact digest.
    let mut tampered_pool = artifact.clone();
    tampered_pool["magic_numbers"] = serde_json::json!(["999999"]);
    assert!(
        verify_ring_divergence_control_artifact(&tampered_pool, &analysis.source_sha256, 3)
            .is_err()
    );

    // Production activation refused fail-closed without a GateB receipt.
    let err_none = apply_ring_divergence_production_activation(&artifact, None).unwrap_err();
    assert!(err_none.contains("GateB"));
    let fake_receipt = "a".repeat(64);
    let err_receipt =
        apply_ring_divergence_production_activation(&artifact, Some(&fake_receipt)).unwrap_err();
    assert!(err_receipt.contains("GateB"));
    assert_eq!(
        artifact["ring_divergence"]["gate_b"]["production_activation"],
        false
    );

    // B3 contract binding: the real Movy parser (movy-fuzz input.rs) accepts
    // exactly these numeric entry forms (u64/u128 decimal, 0x/#x hex). The
    // in-workspace execution test lives in the Movy workspace itself.
    let movy_input = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../external_frameworks/movy/crates/movy-fuzz/src/input.rs");
    if let Ok(content) = std::fs::read_to_string(&movy_input) {
        assert!(content.contains("fn push_magic_number_value"));
        assert!(content.contains("parse::<u64>()"));
        assert!(content.contains("magic_numbers"));
    }
    let _ = std::fs::remove_dir_all(&pkg);
}

#[test]
fn pkg162_ring_dead_constants_do_not_satisfy_binding() {
    // P0 B1 fix: constants membership alone is insufficient. The dead
    // let-bound model constants 10500/10000 appear in the source body, but
    // they are not arithmetic operands of the real expression: the analysis
    // must still fail closed as a model hypothesis.
    let pkg = temp_pkg("deadconst");
    std::fs::write(
        pkg.join("Move.toml"),
        r#"[package]
name = "pkg162_ring_d"
edition = "2024.beta"
"#,
    )
    .unwrap();
    std::fs::write(
        pkg.join("sources").join("dust_math.move"),
        r#"module pkg162_ring_d::dust_math {
    public fun liquidate_dust_position(debt: u32, collateral: u32): u32 {
        let seized = (debt * 7) / 3;
        let dead_mul = 10500;
        let dead_div = 10000;
        if (seized > collateral) { collateral } else { seized }
    }
}
"#,
    )
    .unwrap();
    let req = RingDivergenceRequest::new(&pkg, "dust_math", "liquidate_dust_position", 1, 1);
    match analyze_ring_divergence(&req) {
        Err(RingDivergenceError::ModelHypothesisNotSourceBound {
            unbound_constants, ..
        }) => {
            assert!(unbound_constants.contains(&10500));
            assert!(unbound_constants.contains(&10000));
        }
        other => panic!(
            "expected ModelHypothesisNotSourceBound, got {:?}",
            other.map(|a| a.kind)
        ),
    }
    let _ = std::fs::remove_dir_all(&pkg);
}

#[test]
fn pkg162_ring_activation_requires_bound_gate_b_receipt() {
    let pkg = write_rate_pkg("gateb");
    let mut req = RingDivergenceRequest::new(&pkg, "rate_math", "scale_basis_points", 1, 3);
    req.sb_max_den = 7;
    let analysis = analyze_ring_divergence(&req).expect("grounded ring analysis");
    let artifact = analysis.to_control_artifact();

    // P0 fix: manipulated minimal JSON is rejected. A forged artifact
    // claiming gate_b_passed plus a bare hex digest never activates.
    let forged: serde_json::Value =
        serde_json::from_str(r#"{"ring_divergence":{"gate_b":{"gate_b_passed":true}}}"#).unwrap();
    let bare_digest = "a".repeat(64);
    assert!(apply_ring_divergence_production_activation(&forged, Some(&bare_digest)).is_err());
    assert!(apply_ring_divergence_production_activation(&artifact, Some(&bare_digest)).is_err());
    let minimal = r#"{"passed":true,"witness":"w"}"#;
    assert!(apply_ring_divergence_production_activation(&artifact, Some(minimal)).is_err());

    let receipt = serde_json::json!({
        "schema_version": "gate_b_ring_v1",
        "gate": "B",
        "passed": true,
        "issued_at": "2026-12-29T03:10:00Z",
        "target": "rate_math::scale_basis_points",
        "source_sha256": analysis.source_sha256,
        "generation": 3,
        "revision": "deadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeef",
        "witness": "pkg162-schema-roundtrip-witness",
        "control": "ipc_movy_control",
        "issuer": "pkg162-schema-roundtrip-test"
    });
    // Schema roundtrip of the verification logic ONLY: no real GateB issuer
    // exists today, so this is not a production activation or success reward.
    assert_eq!(
        apply_ring_divergence_production_activation(&artifact, Some(&receipt.to_string())),
        Ok(true)
    );

    // Wrong bindings fail closed.
    let mut wrong_gen = receipt.clone();
    wrong_gen["generation"] = serde_json::json!(2);
    assert!(
        apply_ring_divergence_production_activation(&artifact, Some(&wrong_gen.to_string()))
            .is_err()
    );
    let mut wrong_target = receipt.clone();
    wrong_target["target"] = serde_json::json!("other::function");
    assert!(apply_ring_divergence_production_activation(
        &artifact,
        Some(&wrong_target.to_string())
    )
    .is_err());
    let mut wrong_digest = receipt.clone();
    wrong_digest["source_sha256"] = serde_json::json!("0".repeat(64));
    assert!(apply_ring_divergence_production_activation(
        &artifact,
        Some(&wrong_digest.to_string())
    )
    .is_err());
    // Missing issuer, unknown keys and passed=false fail closed.
    let mut missing_issuer = receipt.clone();
    missing_issuer.as_object_mut().unwrap().remove("issuer");
    assert!(apply_ring_divergence_production_activation(
        &artifact,
        Some(&missing_issuer.to_string())
    )
    .is_err());
    let mut unknown_key = receipt.clone();
    unknown_key["extra"] = serde_json::json!(1);
    assert!(
        apply_ring_divergence_production_activation(&artifact, Some(&unknown_key.to_string()))
            .is_err()
    );
    let mut unpassed = receipt.clone();
    unpassed["passed"] = serde_json::json!(false);
    assert!(
        apply_ring_divergence_production_activation(&artifact, Some(&unpassed.to_string()))
            .is_err()
    );
    let _ = std::fs::remove_dir_all(&pkg);
}
