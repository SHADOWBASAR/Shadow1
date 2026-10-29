//! Subprocess & Companion-Package (`specs/`) Adapter for Asymptotic Sui Move Prover, Z3/cvc5 & Certora cvlm.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SuiProverTelemetry {
    pub annotated_specs_count: u32,
    pub verified_targets: u32,
    pub boogie_vc_count: u32,
    pub vacuous_requires_check: bool,
    pub solver_family: String,
}

impl SuiProverTelemetry {
    pub fn is_non_vacuous_proof(&self) -> bool {
        self.verified_targets > 0 && !self.vacuous_requires_check
    }
}
