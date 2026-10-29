//! 5-Stage Falsification Gate, 7 Release Rules & 7-Factor Bounty Gate (>= 0.85).
use serde::{Deserialize, Serialize};

pub const MIN_BOUNTY_GATE_SCORE: f64 = 0.85;
pub const MIN_FORK_REPRODUCIBILITY: f64 = 0.95;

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
