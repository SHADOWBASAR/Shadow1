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
    #[serde(default)]
    pub compiler_supported: bool,
    #[serde(default)]
    pub primary_completed: bool,
    #[serde(default)]
    pub secondary_completed: bool,
    #[serde(default)]
    pub independent_solver_families: bool,
    #[serde(default)]
    pub vacuous_requires_check_false: bool,
    #[serde(default)]
    pub patched_ground_truth_zero_fp: bool,
    #[serde(default)]
    pub fork_reproducibility_score: f64,
    #[serde(default)]
    pub delta_accum_net: f64,
    #[serde(default)]
    pub package_digest_matches: bool,
    #[serde(default)]
    pub reproduced_on_fork: bool,
    #[serde(default)]
    pub capability_authorization_valid: bool,
    #[serde(default)]
    pub negative_cache_hit: bool,
    #[serde(default)]
    pub formal_invariant_violated: bool,
}

impl AntiFpGateCheck {
    pub fn passes_all_7_rules(&self) -> bool {
        self.compiler_supported
            && self.primary_completed
            && self.secondary_completed
            && self.independent_solver_families
            && self.vacuous_requires_check_false
            && self.patched_ground_truth_zero_fp
            && self.reproduced_on_fork
            && self.fork_reproducibility_score >= MIN_FORK_REPRODUCIBILITY
            && self.delta_accum_net > 0.0
            && self.capability_authorization_valid
            && !self.negative_cache_hit
            && self.formal_invariant_violated
            && self.package_digest_matches
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn valid_test_input() -> AntiFpEvaluationInput {
        AntiFpEvaluationInput {
            compiler_supported: true,
            entry_setup_valid: true,
            primary_tool_completed: true,
            primary_property_violation: true,
            secondary_tool_completed: true,
            primary_tool_name: "concolic_Engine".to_string(),
            secondary_tool_name: "PARALLAX_Fork_Replay".to_string(),
            primary_solver_family: "concolic_Engine".to_string(),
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
            reproduced_on_fork: true,
            gas_cost_usd: 0.05,
            capability_authorization_valid: true,
            negative_cache_hit: false,
            formal_invariant_violated: true,
        }
    }

    #[test]
    fn test_valid_bounty_candidate_passes_all_stages() {
        let input = valid_test_input();
        let report = AntiFp5StageGateReport::evaluate(&input);
        assert!(report.is_released_for_bounty);
        assert!(report.total_bounty_score >= 0.85);
        assert!(report.rule_evaluations.iter().all(|r| r.passed));
    }

    #[test]
    fn test_rule_1_multi_tool_corroboration_rejects_identical_solvers() {
        let mut input = valid_test_input();
        input.primary_solver_family = "Z3_BV256".to_string();
        input.secondary_solver_family = "Z3_BV256".to_string();

        let report = AntiFp5StageGateReport::evaluate(&input);
        assert!(!report.is_released_for_bounty);
        let r1 = report.rule_evaluations.iter().find(|r| r.rule == ReleaseRule::Rule1MultiToolCorroboration).unwrap();
        assert!(!r1.passed);
        let r4_legacy = report.rule_evaluations.iter().find(|r| r.rule == ReleaseRule::Rule4SolverIndependence).unwrap();
        assert!(!r4_legacy.passed);
    }

    #[test]
    fn test_rule_2_fork_replay_rejects_unreproduced_candidate() {
        let mut input = valid_test_input();
        input.reproduced_on_fork = false;

        let report = AntiFp5StageGateReport::evaluate(&input);
        assert!(!report.is_released_for_bounty);
        let r2 = report.rule_evaluations.iter().find(|r| r.rule == ReleaseRule::Rule2ForkReplayVerification).unwrap();
        assert!(!r2.passed);
    }

    #[test]
    fn test_rule_3_economic_viability_rejects_negative_or_rounding_noise() {
        let mut input = valid_test_input();
        input.delta_accum_net = 0.05;
        input.gas_cost_usd = 0.10; // Net profit < 0!

        let report = AntiFp5StageGateReport::evaluate(&input);
        assert!(!report.is_released_for_bounty);
        let r3 = report.rule_evaluations.iter().find(|r| r.rule == ReleaseRule::Rule3EconomicViability).unwrap();
        assert!(!r3.passed);
    }

    #[test]
    fn test_rule_4_capability_sanity_rejects_unauthorized_admin_cap() {
        let mut input = valid_test_input();
        input.capability_authorization_valid = false; // Dummy sender with unheld AdminCap!

        let report = AntiFp5StageGateReport::evaluate(&input);
        assert!(!report.is_released_for_bounty);
        let r4 = report.rule_evaluations.iter().find(|r| r.rule == ReleaseRule::Rule4CapabilityAuthorizationSanity).unwrap();
        assert!(!r4.passed);
    }

    #[test]
    fn test_rule_5_sophia_negative_cache_rejects_dead_end_loop() {
        let mut input = valid_test_input();
        input.negative_cache_hit = true; // Stagnant dead-end loop!

        let report = AntiFp5StageGateReport::evaluate(&input);
        assert!(!report.is_released_for_bounty);
        let r5 = report.rule_evaluations.iter().find(|r| r.rule == ReleaseRule::Rule5SophiaAntiLoopNegativeCache).unwrap();
        assert!(!r5.passed);
    }

    #[test]
    fn test_rule_6_invariant_strictness_rejects_vacuous_proof() {
        let mut input = valid_test_input();
        input.vacuous_requires_detected = true;

        let report = AntiFp5StageGateReport::evaluate(&input);
        assert!(!report.is_released_for_bounty);
        let r6 = report.rule_evaluations.iter().find(|r| r.rule == ReleaseRule::Rule6InvariantStrictness).unwrap();
        assert!(!r6.passed);
        let r3_legacy = report.rule_evaluations.iter().find(|r| r.rule == ReleaseRule::Rule3NonVacuousWitnessMandatory).unwrap();
        assert!(!r3_legacy.passed);
    }

    #[test]
    fn test_rule_7_confidence_threshold_rejects_digest_mismatch() {
        let mut input = valid_test_input();
        input.package_digest = "sha256_unmatched_digest".to_string();

        let report = AntiFp5StageGateReport::evaluate(&input);
        assert!(!report.is_released_for_bounty);
        let r7 = report.rule_evaluations.iter().find(|r| r.rule == ReleaseRule::Rule7ConfidenceThreshold).unwrap();
        assert!(!r7.passed);
    }

    #[test]
    fn test_anti_fp_input_fails_closed_on_default_and_empty_json() {
        let from_json: AntiFpEvaluationInput = serde_json::from_str("{}").unwrap();
        assert!(!from_json.reproduced_on_fork);
        assert!(!from_json.capability_authorization_valid);
        assert!(!from_json.formal_invariant_violated);
        let r_json = AntiFp5StageGateReport::evaluate(&from_json);
        assert!(!r_json.is_released_for_bounty);

        let r_def = AntiFp5StageGateReport::evaluate(&AntiFpEvaluationInput::default());
        assert!(!r_def.is_released_for_bounty);
    }
}
