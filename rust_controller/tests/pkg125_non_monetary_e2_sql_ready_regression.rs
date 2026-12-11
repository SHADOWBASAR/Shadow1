//! PKG-125: Regression tests for Non-Monetary E2 `sql_e2_ready` Gate Fix.
//!
//! Verifies:
//! 1. Non-monetary technical witness with verified patched control -> `sql_e2_ready == true` (not downgraded to `UNPROVEN`).
//! 2. Monetary witness with positive unpatched profit & zero-loss patched control -> `sql_e2_ready == true`.
//! 3. Ungrounded / failed-control / timeout / mock / vacuous / low-Bayes witness -> `sql_e2_ready == false` (strict fail-closed).
//! 4. Full end-to-end evidence aggregation and gate disposition preservation for non-monetary defect aborts.

#[path = "../src/main.rs"]
mod controller;

use controller::{
    aggregate_framework_validation, classify_gate_disposition,
    compute_effective_patched_profit_usd, evaluate_sql_e2_readiness, is_sql_e2_ready,
    CandidateGateDisposition, FrameworkValidationEvidence, SqlE2ReadinessInput,
};
use shadow_rust_controller::framework_adapters::FullForkPtbVerifier;
use shadow_rust_controller::result_schema::StrictGateVerdict;

#[test]
fn test_non_monetary_technical_witness_with_verified_patched_control_sql_e2_ready() {
    // Non-monetary technical witness (e.g. DoS, assertion failure, freeze, auth bypass)
    // where delta_accum_usd / unpatched_profit is None ($0.0 extraction),
    // patched control is verified pass / zero-loss, but patched_profit is None.
    let input = SqlE2ReadinessInput {
        has_disjoint_second: true,
        is_technical_witness: true,
        unpatched_profit_usd: None,
        measured_patched_profit: None,
        patched_control_status: "ZERO_LOSS_PASS".to_string(),
        p_bounty_score: 0.9500,
        non_vacuous: true,
        patched_control_executed: true,
        patched_reproduced_fp: false,
        is_mock_or_synthetic: false,
        is_timeout_or_error: false,
        gate_d_tripped: false,
    };

    assert!(
        is_sql_e2_ready(&input),
        "Non-monetary technical witness with verified patched control must have sql_e2_ready == true"
    );

    // Also test through explicit argument helper
    assert!(
        evaluate_sql_e2_readiness(
            true,
            true,
            None,
            None,
            "ZERO_LOSS_PASS",
            0.9500,
            true,
            true,
            false,
            false,
            false,
            false,
        ),
        "evaluate_sql_e2_readiness must succeed for verified non-monetary witness"
    );

    // Verify effective patched profit is Some(0.0) so patched_ok is true in FrameworkValidationEvidence
    let effective = compute_effective_patched_profit_usd(
        None,
        true,
        "ZERO_LOSS_PASS",
        true,
        false,
    );
    assert_eq!(
        effective,
        Some(0.0),
        "Effective patched profit must be Some(0.0) for verified non-monetary technical witness"
    );
}

#[test]
fn test_monetary_witness_with_positive_profit_and_zero_loss_patched_control() {
    // Monetary witness with positive unpatched profit ($500.00) & measured zero-loss patched control
    let input = SqlE2ReadinessInput {
        has_disjoint_second: true,
        is_technical_witness: false,
        unpatched_profit_usd: Some(500.0),
        measured_patched_profit: Some(0.0),
        patched_control_status: "ZERO_LOSS_PASS".to_string(),
        p_bounty_score: 0.9800,
        non_vacuous: true,
        patched_control_executed: true,
        patched_reproduced_fp: false,
        is_mock_or_synthetic: false,
        is_timeout_or_error: false,
        gate_d_tripped: false,
    };

    assert!(
        is_sql_e2_ready(&input),
        "Monetary witness with positive profit and zero-loss patched control must be sql_e2_ready"
    );
}

#[test]
fn test_ungrounded_witness_fails_closed() {
    // Missing disjoint second witness family -> must fail closed
    let input = SqlE2ReadinessInput {
        has_disjoint_second: false,
        is_technical_witness: true,
        unpatched_profit_usd: None,
        measured_patched_profit: None,
        patched_control_status: "ZERO_LOSS_PASS".to_string(),
        p_bounty_score: 0.9500,
        non_vacuous: true,
        patched_control_executed: true,
        patched_reproduced_fp: false,
        is_mock_or_synthetic: false,
        is_timeout_or_error: false,
        gate_d_tripped: false,
    };

    assert!(
        !is_sql_e2_ready(&input),
        "Ungrounded witness (no disjoint second family) must fail closed (sql_e2_ready == false)"
    );
}

#[test]
fn test_failed_patched_control_reproduced_fp_fails_closed() {
    // Patched control reproduced the defect/profit -> fail closed
    let mut input = SqlE2ReadinessInput {
        has_disjoint_second: true,
        is_technical_witness: true,
        unpatched_profit_usd: None,
        measured_patched_profit: None,
        patched_control_status: "REPRODUCED_FP".to_string(),
        p_bounty_score: 0.9500,
        non_vacuous: true,
        patched_control_executed: true,
        patched_reproduced_fp: true,
        is_mock_or_synthetic: false,
        is_timeout_or_error: false,
        gate_d_tripped: false,
    };

    assert!(
        !is_sql_e2_ready(&input),
        "Patched control reproducing FP must fail closed"
    );

    // Also test if measured patched profit > 0.0
    input.patched_reproduced_fp = false;
    input.patched_control_status = "ZERO_LOSS_PASS".to_string();
    input.measured_patched_profit = Some(15.50);
    assert!(
        !is_sql_e2_ready(&input),
        "Positive measured patched profit must fail closed (exploit reproduced on patched fork)"
    );
}

#[test]
fn test_timeout_and_error_witness_fails_closed() {
    // Timeout or infrastructure error -> fail closed
    let mut input = SqlE2ReadinessInput {
        has_disjoint_second: true,
        is_technical_witness: true,
        unpatched_profit_usd: None,
        measured_patched_profit: None,
        patched_control_status: "ERROR".to_string(),
        p_bounty_score: 0.9500,
        non_vacuous: true,
        patched_control_executed: true,
        patched_reproduced_fp: false,
        is_mock_or_synthetic: false,
        is_timeout_or_error: true,
        gate_d_tripped: false,
    };

    assert!(
        !is_sql_e2_ready(&input),
        "Timeout or error must fail closed"
    );

    input.is_timeout_or_error = false;
    input.patched_control_status = "TIMEOUT".to_string();
    assert!(
        !is_sql_e2_ready(&input),
        "TIMEOUT status must fail closed"
    );
}

#[test]
fn test_mock_or_synthetic_witness_fails_closed() {
    // Mock or synthetic witness -> fail closed
    let input = SqlE2ReadinessInput {
        has_disjoint_second: true,
        is_technical_witness: true,
        unpatched_profit_usd: None,
        measured_patched_profit: None,
        patched_control_status: "ZERO_LOSS_PASS".to_string(),
        p_bounty_score: 0.9500,
        non_vacuous: true,
        patched_control_executed: true,
        patched_reproduced_fp: false,
        is_mock_or_synthetic: true,
        is_timeout_or_error: false,
        gate_d_tripped: false,
    };

    assert!(
        !is_sql_e2_ready(&input),
        "Mock or synthetic witness must fail closed"
    );
}

#[test]
fn test_gate_d_tripped_circuit_breaker_fails_closed() {
    // Tripped circuit breaker -> fail closed
    let input = SqlE2ReadinessInput {
        has_disjoint_second: true,
        is_technical_witness: true,
        unpatched_profit_usd: None,
        measured_patched_profit: None,
        patched_control_status: "ZERO_LOSS_PASS".to_string(),
        p_bounty_score: 0.9500,
        non_vacuous: true,
        patched_control_executed: true,
        patched_reproduced_fp: false,
        is_mock_or_synthetic: false,
        is_timeout_or_error: false,
        gate_d_tripped: true,
    };

    assert!(
        !is_sql_e2_ready(&input),
        "Gate D tripped circuit breaker must fail closed"
    );
}

#[test]
fn test_low_bayes_confidence_fails_closed() {
    // Bayes posterior below 0.9346 -> fail closed
    let input = SqlE2ReadinessInput {
        has_disjoint_second: true,
        is_technical_witness: true,
        unpatched_profit_usd: None,
        measured_patched_profit: None,
        patched_control_status: "ZERO_LOSS_PASS".to_string(),
        p_bounty_score: 0.9100, // < 0.9346
        non_vacuous: true,
        patched_control_executed: true,
        patched_reproduced_fp: false,
        is_mock_or_synthetic: false,
        is_timeout_or_error: false,
        gate_d_tripped: false,
    };

    assert!(
        !is_sql_e2_ready(&input),
        "Low Bayes confidence (< 0.9346) must fail closed"
    );
}

#[test]
fn test_vacuous_witness_fails_closed() {
    // Vacuous candidate -> fail closed
    let input = SqlE2ReadinessInput {
        has_disjoint_second: true,
        is_technical_witness: true,
        unpatched_profit_usd: None,
        measured_patched_profit: None,
        patched_control_status: "ZERO_LOSS_PASS".to_string(),
        p_bounty_score: 0.9500,
        non_vacuous: false,
        patched_control_executed: true,
        patched_reproduced_fp: false,
        is_mock_or_synthetic: false,
        is_timeout_or_error: false,
        gate_d_tripped: false,
    };

    assert!(
        !is_sql_e2_ready(&input),
        "Vacuous witness must fail closed"
    );
}

#[test]
fn test_unexecuted_patched_control_fails_closed() {
    // Patched control was never run -> fail closed
    let input = SqlE2ReadinessInput {
        has_disjoint_second: true,
        is_technical_witness: true,
        unpatched_profit_usd: None,
        measured_patched_profit: None,
        patched_control_status: "NOT_RUN".to_string(),
        p_bounty_score: 0.9500,
        non_vacuous: true,
        patched_control_executed: false,
        patched_reproduced_fp: false,
        is_mock_or_synthetic: false,
        is_timeout_or_error: false,
        gate_d_tripped: false,
    };

    assert!(
        !is_sql_e2_ready(&input),
        "Unexecuted patched control (NOT_RUN) must fail closed"
    );
}

#[test]
fn test_full_pipeline_non_monetary_defect_abort_not_downgraded() {
    // 1. Verify targeted defect abort is confirmed by FullForkPtbVerifier
    let is_defect = FullForkPtbVerifier::is_targeted_defect_abort(
        "MoveAbort",
        Some("assertion failure at offset 12: invalid invariant"),
        "A1",
        "",
    );
    assert!(is_defect, "MoveAbort must be confirmed as targeted defect abort");

    // 2. StrictGateVerdict for non-monetary finding ($0.0 extraction, Bayes 0.95, Gates A, B, D pass)
    let strict_verdict = StrictGateVerdict::evaluate(
        None,   // Gate A passes
        0.9500, // Gate B passes (>= 0.9346)
        false,  // Gate D not tripped
        0.0,    // Gate C net extraction = $0.0
        0.0,    // attacker equity = $0.0
    );
    assert!(strict_verdict.technical_verified, "technical_verified must be true");
    assert!(!strict_verdict.economic_bounty_eligible, "economic_bounty_eligible must be false");
    assert_eq!(strict_verdict.classification, "TECHNICAL_WITNESS_CONFIRMED");

    // 3. Patched control passed with zero loss, but patched_profit is None (non-monetary)
    let measured_patched_profit: Option<f64> = None;
    let cycle_patched_control = "ZERO_LOSS_PASS";
    let effective_patched_profit = compute_effective_patched_profit_usd(
        measured_patched_profit,
        strict_verdict.technical_verified,
        cycle_patched_control,
        true,
        false,
    );
    assert_eq!(effective_patched_profit, Some(0.0));

    // 4. Evidence aggregation with effective patched profit
    let real_gate = aggregate_framework_validation(
        true,
        &FrameworkValidationEvidence {
            target_digest: "0xdeadbeef1234".to_string(),
            witness_digests: vec![
                ("Movy_Fuzzer".to_string(), "0xdeadbeef1234".to_string()),
                ("Z3".to_string(), "0xdeadbeef1234".to_string()),
            ],
            patched_profit_usd: effective_patched_profit,
            unpatched_profit_usd: None, // non-monetary -> None
            parallax_mainnet_fork_reproduced: true,
            verifier_signed_off: false,
            checkpoint: Some(341905794),
            provenance: "formal_property_spec".to_string(),
            synthetic: false,
        },
    );
    assert_eq!(real_gate.tier, "E2", "Evidence tier must be E2 (not downgraded to E1)");

    // 5. Gate disposition classification: must be VerifiedE2, NOT Unproven
    let disposition = classify_gate_disposition(&strict_verdict, Some(&real_gate), false);
    assert_eq!(
        disposition,
        CandidateGateDisposition::VerifiedE2,
        "Disposition must be VerifiedE2 (NOT Unproven!)"
    );

    // 6. SQL readiness check
    let readiness_input = SqlE2ReadinessInput {
        has_disjoint_second: true,
        is_technical_witness: strict_verdict.technical_verified,
        unpatched_profit_usd: None,
        measured_patched_profit: effective_patched_profit,
        patched_control_status: cycle_patched_control.to_string(),
        p_bounty_score: 0.9500,
        non_vacuous: true,
        patched_control_executed: true,
        patched_reproduced_fp: false,
        is_mock_or_synthetic: false,
        is_timeout_or_error: false,
        gate_d_tripped: false,
    };
    let sql_ready = is_sql_e2_ready(&readiness_input);
    assert!(sql_ready, "sql_e2_ready must be true for verified non-monetary defect");

    // 7. Verify match outcome for SQL IPC queue insertion
    let (bus_status, bus_tier, bus_pc, bus_pc_exec, non_vac) = match disposition {
        CandidateGateDisposition::VerifiedE3
            if sql_ready && 0.0 > 100.0 =>
        {
            ("VERIFIED_E3", "E3", "ZERO_LOSS_PASS", true, true)
        }
        CandidateGateDisposition::VerifiedE2 | CandidateGateDisposition::VerifiedE3
            if sql_ready =>
        {
            ("VERIFIED_E2", "E2", "ZERO_LOSS_PASS", true, true)
        }
        _ => ("UNPROVEN", "NONE", "NOT_RUN", false, false),
    };

    assert_eq!(bus_status, "VERIFIED_E2");
    assert_eq!(bus_tier, "E2");
    assert_eq!(bus_pc, "ZERO_LOSS_PASS");
    assert!(bus_pc_exec);
    assert!(non_vac);
}

#[test]
fn test_aggregate_framework_validation_non_monetary_e3_zero_day_unblocked() {
    let base_evidence = FrameworkValidationEvidence {
        target_digest: "0xdeadbeef9999".to_string(),
        witness_digests: vec![
            ("Movy_Fuzzer".to_string(), "0xdeadbeef9999".to_string()),
            ("Z3".to_string(), "0xdeadbeef9999".to_string()),
        ],
        patched_profit_usd: Some(0.0),
        unpatched_profit_usd: None, // Non-monetary technical zero day ($0 extraction)
        parallax_mainnet_fork_reproduced: true,
        verifier_signed_off: true,
        checkpoint: Some(341905794),
        provenance: "formal_property_spec".to_string(),
        synthetic: false,
    };

    // 1. None unpatched profit (e.g. TVL freeze / DoS deadlock / assertion abort) with verifier signoff
    let res_none = aggregate_framework_validation(true, &base_evidence);
    assert_eq!(
        res_none.tier, "E3",
        "Non-monetary technical zero-day with unpatched_profit=None must reach E3 when verifier signs off"
    );
    assert_eq!(res_none.reward, 1.0);
    assert!(res_none.real_validation_score >= 0.95);

    // 2. Some(0.0) unpatched profit (explicit $0.0 delta) with verifier signoff
    let mut ev_zero = base_evidence.clone();
    ev_zero.unpatched_profit_usd = Some(0.0);
    let res_zero = aggregate_framework_validation(true, &ev_zero);
    assert_eq!(
        res_zero.tier, "E3",
        "Non-monetary technical zero-day with unpatched_profit=Some(0.0) must reach E3 when verifier signs off"
    );
    assert_eq!(res_zero.reward, 1.0);

    // 3. Sub-threshold monetary profit (Some(100.0)) must NOT reach E3 (stays E2)
    let mut ev_sub = base_evidence.clone();
    ev_sub.unpatched_profit_usd = Some(100.0);
    let res_sub = aggregate_framework_validation(true, &ev_sub);
    assert_eq!(
        res_sub.tier, "E2",
        "Monetary exploit with exactly $100.0 profit must remain E2"
    );
    assert_eq!(res_sub.reward, 0.75);

    // 4. Supra-threshold monetary profit (Some(101.0)) reaches E3
    let mut ev_supra = base_evidence.clone();
    ev_supra.unpatched_profit_usd = Some(101.0);
    let res_supra = aggregate_framework_validation(true, &ev_supra);
    assert_eq!(
        res_supra.tier, "E3",
        "Monetary exploit with $101.0 profit must reach E3"
    );
    assert_eq!(res_supra.reward, 1.0);

    // 5. Without verifier signoff, non-monetary technical zero day stays E2
    let mut ev_no_signoff = base_evidence.clone();
    ev_no_signoff.verifier_signed_off = false;
    let res_no_signoff = aggregate_framework_validation(true, &ev_no_signoff);
    assert_eq!(
        res_no_signoff.tier, "E2",
        "Non-monetary zero-day without verifier signoff must remain E2"
    );
    assert_eq!(res_no_signoff.reward, 0.75);

    // 6. Without checkpoint, stays E2
    let mut ev_no_cp = base_evidence.clone();
    ev_no_cp.checkpoint = None;
    let res_no_cp = aggregate_framework_validation(true, &ev_no_cp);
    assert_eq!(
        res_no_cp.tier, "E2",
        "Non-monetary zero-day without checkpoint must remain E2"
    );
}
