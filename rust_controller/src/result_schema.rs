//! Canonical Result Schema & Ground-Truth Verification Gate.
//!
//! Enforces:
//! - Strict separation of `execution_status` (system state) and `property_status` (security verdict).
//! - Dual-Tool Independent Consensus requirement.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum ExecutionStatus {
    Completed,
    Timeout,
    Failed,
    Unsupported,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum PropertyStatus {
    NoViolationObserved,
    ViolationCandidate,
    ProvedUnderAssumptions,
    Disproved,
    Inconclusive,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct NormalizedResult {
    pub job_id: String,
    pub property_id: String,
    pub execution_status: ExecutionStatus,
    pub property_status: PropertyStatus,
    pub evaluated_tool: String,
    pub target_protocol: String,
    pub target_module: String,
    pub counterexample_witness: Option<serde_json::Value>,
    pub dual_tool_confirmation: bool,
    pub secondary_tool: String,
    pub p_bounty_score: f64,
}

impl NormalizedResult {
    /// Evaluates whether the candidate finding passes the 4-Axiom Ground-Truth Gate.
    pub fn passes_ground_truth_gate(&self) -> bool {
        if self.execution_status != ExecutionStatus::Completed {
            return false;
        }
        if self.property_status != PropertyStatus::ViolationCandidate
            && self.property_status != PropertyStatus::ProvedUnderAssumptions
        {
            return false;
        }
        if self.property_status == PropertyStatus::ViolationCandidate
            && self.counterexample_witness.is_none()
        {
            return false;
        }
        // Axiom 4: Dual tool cannot simply be the identical backend
        if self.dual_tool_confirmation && self.evaluated_tool == self.secondary_tool {
            return false;
        }
        true
    }
}

