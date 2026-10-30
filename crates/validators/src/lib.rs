//! 5-Stage Falsification Gate, 7 Release Rules & 7-Factor Bounty Gate (>= 0.85).

pub mod anti_fp_gate;
pub mod seed_feedback;
pub mod continuous_falsification_loop;

pub use anti_fp_gate::*;
pub use seed_feedback::*;
pub use continuous_falsification_loop::*;

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AntiFpGateCheck {
    pub compiler_supported: bool,
    pub primary_completed: bool,
    pub secondary_completed: bool,
    pub independent_solver_families: bool,
    pub vacuous_requires_check_false: bool,
    pub patched_ground_truth_zero_fp: bool,
    pub fork_reproducibility_score: f64,
    pub delta_accum_net: f64,
    pub package_digest_matches: bool,
}

impl AntiFpGateCheck {
    pub fn passes_all_7_rules(&self) -> bool {
        self.compiler_supported
            && self.primary_completed
            && self.secondary_completed
            && self.independent_solver_families
            && self.vacuous_requires_check_false
            && self.patched_ground_truth_zero_fp
            && self.fork_reproducibility_score >= MIN_FORK_REPRODUCIBILITY
            && self.delta_accum_net > 0.0
            && self.package_digest_matches
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_valid_bounty_candidate_passes_all_stages() {
        let input = AntiFpEvaluationInput {
            compiler_supported: true,
            entry_setup_valid: true,
            primary_tool_completed: true,
            primary_property_violation: true,
            secondary_tool_completed: true,
            primary_tool_name: "Belobog_Concolic".to_string(),
            secondary_tool_name: "PARALLAX_Fork_Replay".to_string(),
            primary_solver_family: "Belobog_Concolic".to_string(),
            secondary_solver_family: "PARALLAX_RocksDB".to_string(),
            vacuous_requires_detected: false,
            counterexample_witness_present: true,
            patched_ground_truth_fp_count: 0,
            evidence_refs_count: 2,
            package_digest: "sha256_navi_prime_v2".to_string(),
            expected_package_digest: "sha256_navi_prime_v2".to_string(),
            fork_reproducibility_score: 0.98,
            delta_accum_net: 844.97,
            lcov_branch_coverage: 0.89,
        };

        let report = AntiFp5StageGateReport::evaluate(&input);
        assert!(report.is_released_for_bounty);
        assert!(report.total_bounty_score >= 0.85);
        assert!(report.rule_evaluations.iter().all(|r| r.passed));
    }

    #[test]
    fn test_rule_4_rejects_identical_solver_families() {
        let input = AntiFpEvaluationInput {
            compiler_supported: true,
            entry_setup_valid: true,
            primary_tool_completed: true,
            primary_property_violation: true,
            secondary_tool_completed: true,
            primary_tool_name: "Z3_Script1".to_string(),
            secondary_tool_name: "Z3_Script2".to_string(),
            primary_solver_family: "Z3_BV256".to_string(),
            secondary_solver_family: "Z3_BV256".to_string(), // Violates Axiom 4!
            vacuous_requires_detected: false,
            counterexample_witness_present: true,
            patched_ground_truth_fp_count: 0,
            evidence_refs_count: 2,
            package_digest: "sha256_pkg".to_string(),
            expected_package_digest: "sha256_pkg".to_string(),
            fork_reproducibility_score: 0.98,
            delta_accum_net: 500.0,
            lcov_branch_coverage: 0.85,
        };

        let report = AntiFp5StageGateReport::evaluate(&input);
        assert!(!report.is_released_for_bounty);
        let r4 = report.rule_evaluations.iter().find(|r| r.rule == ReleaseRule::Rule4SolverIndependence).unwrap();
        assert!(!r4.passed);
    }

    #[test]
    fn test_rule_3_rejects_vacuous_proof() {
        let input = AntiFpEvaluationInput {
            compiler_supported: true,
            entry_setup_valid: true,
            primary_tool_completed: true,
            primary_property_violation: true,
            secondary_tool_completed: true,
            primary_tool_name: "Sui_Move_Prover".to_string(),
            secondary_tool_name: "Belobog".to_string(),
            primary_solver_family: "Z3_BV256".to_string(),
            secondary_solver_family: "Belobog_Concolic".to_string(),
            vacuous_requires_detected: true, // Vacuous!
            counterexample_witness_present: true,
            patched_ground_truth_fp_count: 0,
            evidence_refs_count: 2,
            package_digest: "sha256_pkg".to_string(),
            expected_package_digest: "sha256_pkg".to_string(),
            fork_reproducibility_score: 0.98,
            delta_accum_net: 500.0,
            lcov_branch_coverage: 0.85,
        };

        let report = AntiFp5StageGateReport::evaluate(&input);
        assert!(!report.is_released_for_bounty);
        let r3 = report.rule_evaluations.iter().find(|r| r.rule == ReleaseRule::Rule3NonVacuousWitnessMandatory).unwrap();
        assert!(!r3.passed);
    }
}
