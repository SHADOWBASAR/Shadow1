//! Canonical Result Schema, 7-Rule Ground-Truth Verification Gate & Anti-False-Positive Filter ($\Phi_{\text{filter}}$).
//!
//! Enforces:
//! - Strict separation of `execution_status` (system state) and `property_status` (security verdict).
//! - Dual-Tool Independent Consensus requirement (Axiom 4: two disjoint backends).
//! - Anti-False-Positive Filter ($\Phi_{\text{filter}}$) rejecting single-tool alarms, Z3-echo confirmations,
//!   static-only warnings, missing witnesses, loop-stalled campaigns, and unversioned results.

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

/// Summary report emitted by the Anti-False-Positive Filter ($\Phi_{\text{filter}}$).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AntiFpFilterReport {
    pub total_candidates_evaluated: usize,
    pub passed_verified_findings: Vec<NormalizedResult>,
    pub rejected_false_positives: Vec<(String, String)>,
    pub filter_rejection_rate_pct: f64,
}

impl NormalizedResult {
    /// Returns `Ok(())` if the result passes all 7 Ground-Truth Gate rules and is not loop-stalled,
    /// or `Err(reason)` explaining the exact rejection rule triggered.
    pub fn explain_gate_verdict(&self, is_loop_stalled: bool) -> Result<(), String> {
        if is_loop_stalled {
            return Err("REJECTED_LOOP_STALL: Anti-Loop Circuit Breaker tripped (>= 3 stagnant iterations)".to_string());
        }
        // Rule 1: Execution must be cleanly completed without timeouts or host crashes
        if self.execution_status != ExecutionStatus::Completed {
            return Err(format!(
                "REJECTED_RULE1_EXECUTION_INCOMPLETE: execution_status is {:?}",
                self.execution_status
            ));
        }
        // Rule 2: Verdict must be positive candidate or assumption-backed theorem
        if self.property_status != PropertyStatus::ViolationCandidate
            && self.property_status != PropertyStatus::ProvedUnderAssumptions
        {
            return Err(format!(
                "REJECTED_RULE2_NON_VIOLATION_STATUS: property_status is {:?}",
                self.property_status
            ));
        }
        // Rule 3: Counterexample witness strictly mandatory for violation candidates
        if self.property_status == PropertyStatus::ViolationCandidate
            && self.counterexample_witness.is_none()
        {
            return Err("REJECTED_RULE3_MISSING_WITNESS: ViolationCandidate has no concrete counterexample_witness".to_string());
        }
        let t1 = self.evaluated_tool.trim().to_lowercase();
        let t2 = self.secondary_tool.trim().to_lowercase();

        // Rule 4: Dual-Tool Independence Axiom - ViolationCandidate requires two disjoint backends
        if self.property_status == PropertyStatus::ViolationCandidate
            && (!self.dual_tool_confirmation || t2.is_empty())
        {
            return Err("REJECTED_RULE4_SINGLE_TOOL_UNCONFIRMED: Dual-tool confirmation with secondary backend required".to_string());
        }
        if self.dual_tool_confirmation && (t1 == t2 || t1.is_empty() || t2.is_empty()) {
            return Err(format!(
                "REJECTED_RULE4_SAME_BACKEND: Primary tool '{}' and secondary tool '{}' are identical or empty",
                self.evaluated_tool, self.secondary_tool
            ));
        }
        // Rule 5: Solver family independence - Z3 behind two scripts is rejected without independent concolic/fork/cvc5
        let tool1_z3 = t1.contains("z3") || t1 == "sui_move_prover" || t1 == "move prover";
        let tool2_z3 = t2.contains("z3") || t2 == "sui_move_prover" || t2 == "move prover";
        if tool1_z3 && tool2_z3 && !t1.contains("cvc5") && !t2.contains("cvc5") {
            return Err(format!(
                "REJECTED_RULE5_Z3_SOLVER_ECHO: Both '{}' and '{}' rely on Z3 SMT solver family without independent runtime/cvc5 confirmation",
                self.evaluated_tool, self.secondary_tool
            ));
        }
        // Static-only tool guard (Skry / Revela cannot confirm without dynamic/formal partner)
        let t1_static_only = t1.contains("skry") || t1.contains("revela") || t1.contains("treesitter");
        let t2_static_only = t2.contains("skry") || t2.contains("revela") || t2.contains("treesitter");
        if t1_static_only && (t2_static_only || t2.is_empty()) {
            return Err("REJECTED_STATIC_ONLY: Static AST/Decompiler warnings cannot reach CONFIRMED without dynamic/formal proof".to_string());
        }
        // Rule 6 & 7: Strict version digest binding, evidence reference & 7-Factor Bounty Score (>= 0.85)
        if self.package_digest.trim().is_empty() || self.evidence_refs.is_empty() {
            return Err("REJECTED_RULE7_MISSING_PROVENANCE: Missing immutable package_digest or evidence_refs".to_string());
        }
        if self.property_status == PropertyStatus::ViolationCandidate && self.p_bounty_score < 0.85 {
            return Err(format!(
                "REJECTED_BOUNTY_GATE: 7-Factor bounty score {:.3} < 0.85 threshold",
                self.p_bounty_score
            ));
        }
        Ok(())
    }

    /// Evaluates whether the candidate finding passes the 7-Rule Ground-Truth Gate (PDF 4, pp. 12-13).
    pub fn passes_ground_truth_gate(&self) -> bool {
        self.explain_gate_verdict(false).is_ok()
    }
}

/// Applies the canonical Anti-False-Positive Filter ($\Phi_{\text{filter}}$) across a batch of candidate results,
/// rejecting loop-stalled jobs and any candidate violating the 7 Ground-Truth Gate rules.
pub fn apply_phi_anti_fp_filter(
    candidates: &[NormalizedResult],
    circuit_breaker_tripped_jobs: &[String],
) -> AntiFpFilterReport {
    let mut passed = Vec::new();
    let mut rejected = Vec::new();

    for cand in candidates {
        let is_stalled = circuit_breaker_tripped_jobs.iter().any(|id| id == &cand.job_id);
        match cand.explain_gate_verdict(is_stalled) {
            Ok(()) => passed.push(cand.clone()),
            Err(reason) => rejected.push((cand.job_id.clone(), reason)),
        }
    }

    let total = candidates.len();
    let rejection_rate = if total > 0 {
        (rejected.len() as f64 / total as f64) * 100.0
    } else {
        0.0
    };

    AntiFpFilterReport {
        total_candidates_evaluated: total,
        passed_verified_findings: passed,
        rejected_false_positives: rejected,
        filter_rejection_rate_pct: rejection_rate,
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
