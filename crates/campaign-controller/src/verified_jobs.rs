//! Canonical Verified Ground-Truth Jobs & Calibration Test Definitions.
//!
//! Reconstructs the canonical findings from data/memory/latest_verified_bounties.json,
//! docs/06, docs/09, and docs/10:
//! 1. JOB-TRUE-001: NAVI Prime Pyth Oracle Lag -> NAVI Liquidation Dust -> Cetus Flash Loan (E1xF2xF1)
//! 2. JOB-TRUE-002: Cetus CLMM checked_shlw Bitmask Inversion -> Hot-Potato Pool Substitution (A1xD1xF1)
//! 3. JOB-TRUE-003: Multi-Protocol 5-Bug Composite Cascade (NAVI x Cetus x Bucket)
//!
//! Plus False-Positive Calibration Jobs to verify the 5-Stage Anti-FP Gate absorbs into S7:
//! - JOB-FALSE-001: Identical solver families (Z3 + Z3 echo, violating Rule 4)
//! - JOB-FALSE-002: Vacuous requires proof (unsatisfiable precondition, violating Rule 3)
//! - JOB-FALSE-003: Zero or negative economic extraction (Delta_accum <= 0, violating Rule 7)

use crate::engine::AuditJobDefinition;

/// Returns the definition for JOB-TRUE-001 (NAVI Prime E1xF2xF1).
pub fn get_job_true_001() -> AuditJobDefinition {
    AuditJobDefinition {
        job_id: "JOB-TRUE-001-E1xF2xF1".to_string(),
        target_protocol: "NAVI_Prime".to_string(),
        target_module: "navi_prime::market".to_string(),
        target_function: "deposit_collateral".to_string(),
        package_digest: "sha256_navi_prime_v2".to_string(),
        target_version: "v2".to_string(),
        mission_triplet: ("E1_OracleLag".to_string(), "F2_DustLiquidation".to_string(), "F1_FlashLoan".to_string()),
        property_id: "PROP_E1_F2_F1_ORACLE_DUST_FLASH".to_string(),
        property_intent: "Oracle price lag combined with liquidation dust allows unbacked flash loan extraction".to_string(),
        observation_predicate: "pool.reserve() >= old_pool.reserve()".to_string(),
        concolic_crash_opcode: "Abort(104)".to_string(),
        inverting_branch_condition: "(bvugt x #x0000000000000000000000000000000000000000000000000000000000000000)".to_string(),
        expected_delta_accum_mist: 844_970_000,
        gas_cost_mist: 35_000,
        protocol_fee_mist: 12_000,
        primary_tool_name: "concolic_Engine".to_string(),
        secondary_tool_name: "PARALLAX_Fork_Replay".to_string(),
        primary_solver_family: "concolic_MoveVM".to_string(),
        secondary_solver_family: "PARALLAX_RocksDB".to_string(),
        evidence_refs: vec!["EVID-Concolic-001".to_string(), "EVID-PARALLAX-001".to_string()],
        fork_reproducibility_score: 0.98,
        patched_gt_fp_count: 0,
        vacuous_requires: false,
    }
}

/// Returns the definition for JOB-TRUE-002 (Cetus CLMM A1xD1xF1).
pub fn get_job_true_002() -> AuditJobDefinition {
    AuditJobDefinition {
        job_id: "JOB-TRUE-002-A1xD1xF1".to_string(),
        target_protocol: "Cetus_CLMM".to_string(),
        target_module: "cetus::clmm_math".to_string(),
        target_function: "checked_shlw".to_string(),
        package_digest: "sha256_cetus_clmm_v1".to_string(),
        target_version: "v1".to_string(),
        mission_triplet: ("A1_MathOverflow".to_string(), "D1_HotPotatoLeak".to_string(), "F1_PoolSubstitution".to_string()),
        property_id: "PROP_A1_D1_CETUS_SHLW_HOT_POTATO".to_string(),
        property_intent: "Bitmask inversion in checked_shlw wraps high bits and substitutes receipt pool".to_string(),
        observation_predicate: "result >= val".to_string(),
        concolic_crash_opcode: "ArithmeticOverflow".to_string(),
        inverting_branch_condition: "(assert (= limit (bvshl #x000000000000000000000000000000000000000000000000ffffffffffffffff (_ bv192 256))))".to_string(),
        expected_delta_accum_mist: 1_250_000_000,
        gas_cost_mist: 45_000,
        protocol_fee_mist: 15_000,
        primary_tool_name: "Sui_Move_Prover".to_string(),
        secondary_tool_name: "concolic_Engine".to_string(),
        primary_solver_family: "Z3_BV256".to_string(),
        secondary_solver_family: "concolic_MoveVM".to_string(),
        evidence_refs: vec!["EVID-PROVER-002".to_string(), "EVID-Concolic-002".to_string()],
        fork_reproducibility_score: 0.99,
        patched_gt_fp_count: 0,
        vacuous_requires: false,
    }
}

/// Returns the definition for JOB-TRUE-003 (MEGA Composite Cascade NAVI x Cetus x Bucket).
pub fn get_job_true_003() -> AuditJobDefinition {
    AuditJobDefinition {
        job_id: "JOB-TRUE-003-MEGA-A1xD1xE1xF2xF1".to_string(),
        target_protocol: "NAVI_Prime_x_Cetus_CLMM_x_Bucket".to_string(),
        target_module: "multi_router::cascade".to_string(),
        target_function: "execute_composite_ptb".to_string(),
        package_digest: "sha256_multi_router_v2".to_string(),
        target_version: "v2".to_string(),
        mission_triplet: ("A1_MathOverflow".to_string(), "E1_OracleLag".to_string(), "F1_FlashLoanAmplification".to_string()),
        property_id: "PROP_MEGA_A1xD1xE1xF2xF1".to_string(),
        property_intent: "5-Bug Composite cascade across NAVI, Cetus and Bucket drains multi-asset reserves".to_string(),
        observation_predicate: "aggregate_solvency_preserved(pools)".to_string(),
        concolic_crash_opcode: "SolvencyBreach".to_string(),
        inverting_branch_condition: "(assert (bvugt total_borrow total_collateral))".to_string(),
        expected_delta_accum_mist: 4_850_000_000,
        gas_cost_mist: 120_000,
        protocol_fee_mist: 40_000,
        primary_tool_name: "cvc5_SMT_BV256".to_string(),
        secondary_tool_name: "PARALLAX_Fork_Replay".to_string(),
        primary_solver_family: "CVC5_CRYPTOMINISAT".to_string(),
        secondary_solver_family: "PARALLAX_RocksDB".to_string(),
        evidence_refs: vec!["EVID-CVC5-003".to_string(), "EVID-PARALLAX-003".to_string()],
        fork_reproducibility_score: 0.995,
        patched_gt_fp_count: 0,
        vacuous_requires: false,
    }
}

/// Returns false-positive calibration job: Identical solver families (Z3 + Z3, Rule 4 violation).
pub fn get_job_false_001_identical_solvers() -> AuditJobDefinition {
    let mut job = get_job_true_001();
    job.job_id = "JOB-FALSE-001-SAME-SOLVER".to_string();
    job.primary_solver_family = "Z3_BV256".to_string();
    job.secondary_solver_family = "Z3_BV256".to_string(); // Echo confirmation!
    job
}

/// Returns false-positive calibration job: Vacuous requires (Rule 3 violation).
pub fn get_job_false_002_vacuous_requires() -> AuditJobDefinition {
    let mut job = get_job_true_002();
    job.job_id = "JOB-FALSE-002-VACUOUS-REQUIRES".to_string();
    job.vacuous_requires = true; // Vacuous truth!
    job
}

/// Returns false-positive calibration job: Zero net accumulation (Rule 7 violation).
pub fn get_job_false_003_zero_profit() -> AuditJobDefinition {
    let mut job = get_job_true_001();
    job.job_id = "JOB-FALSE-003-ZERO-PROFIT".to_string();
    job.expected_delta_accum_mist = 10_000;
    job.gas_cost_mist = 20_000;
    job.protocol_fee_mist = 5_000; // Net accumulation < 0!
    job
}
