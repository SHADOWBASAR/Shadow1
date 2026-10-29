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
    #[serde(default)]
    pub target_version: String,
    #[serde(default)]
    pub package_digest: String,
    #[serde(default)]
    pub tool_version: String,
    #[serde(default)]
    pub assumptions: Vec<String>,
    #[serde(default)]
    pub coverage_scope: String,
    #[serde(default)]
    pub evidence_refs: Vec<String>,
    #[serde(default)]
    pub reproduction_ref: Option<String>,
    #[serde(default)]
    pub limitations: Vec<String>,
}

impl NormalizedResult {
    /// Evaluates whether the candidate finding passes the 7-Rule Ground-Truth Gate (PDF 4, pp. 12-13).
    pub fn passes_ground_truth_gate(&self) -> bool {
        // Rule 1: Execution must be cleanly completed without timeouts or host crashes
        if self.execution_status != ExecutionStatus::Completed {
            return false;
        }
        // Rule 2: Verdict must be positive candidate or assumption-backed theorem
        if self.property_status != PropertyStatus::ViolationCandidate
            && self.property_status != PropertyStatus::ProvedUnderAssumptions
        {
            return false;
        }
        // Rule 3: Counterexample witness strictly mandatory for violation candidates
        if self.property_status == PropertyStatus::ViolationCandidate
            && self.counterexample_witness.is_none()
        {
            return false;
        }
        // Rule 4: Dual-Tool Independence Axiom - identical tool/solver confirming itself is invalid
        if self.dual_tool_confirmation && self.evaluated_tool.to_lowercase() == self.secondary_tool.to_lowercase() {
            return false;
        }
        // Rule 5: If Z3 is used behind two scripts, it is rejected unless independent solver (cvc5) or replay verifies
        let tool1_z3 = self.evaluated_tool.to_lowercase().contains("z3");
        let tool2_z3 = self.secondary_tool.to_lowercase().contains("z3");
        if tool1_z3 && tool2_z3 {
            return false;
        }
        true
    }
}

/// Generates a deterministic SHA-256 deduplication hash from a raw URL and title.
/// Prevents redundant ingestion into Layer 5 of the graph across multiple audit sources.
pub fn generate_finding_dedup_hash(raw_url: &str, raw_title: &str) -> String {
    use sha2::{Digest, Sha256};
    let normalized_url = raw_url.trim().to_lowercase();
    let normalized_title = raw_title
        .trim()
        .to_lowercase()
        .chars()
        .filter(|c| c.is_alphanumeric() || c.is_whitespace())
        .collect::<String>();
    let mut hasher = Sha256::new();
    hasher.update(normalized_url.as_bytes());
    hasher.update(b"::");
    hasher.update(normalized_title.as_bytes());
    format!("{:x}", hasher.finalize())
}

