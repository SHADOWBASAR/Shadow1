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

/// Telemetry inspecting internal tool execution mechanics to catch hollow or failed runs
/// (e.g. Belobog failing at entry setup, Movy running 0 oracle assertions, or sui-prover with vacuous requires).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Default)]
pub struct FrameworkLogicTelemetry {
    pub paths_explored: usize,
    pub branches_inverted: usize,
    pub oracle_assertions_checked: usize,
    pub vacuous_requires_check: bool,
    pub solver_family: String,
    #[serde(default)]
    pub hot_potato_paired: Option<bool>,
    #[serde(default)]
    pub entry_abort_rate: Option<f64>,
    #[serde(default)]
    pub boogie_vc_count: Option<usize>,
    #[serde(default)]
    pub cvlm_assert_hit_count: Option<usize>,
}

pub type NormalizedExecutionResult = NormalizedResult;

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
    #[serde(default)]
    pub primary_solver_family: String,
    #[serde(default)]
    pub secondary_solver_family: String,
    #[serde(default)]
    pub vacuous_requires_check: bool,
    #[serde(default)]
    pub patched_gt_false_positives: usize,
    #[serde(default)]
    pub telemetry: Option<FrameworkLogicTelemetry>,
}

impl Default for NormalizedResult {
    fn default() -> Self {
        Self {
            job_id: String::new(),
            property_id: String::new(),
            execution_status: ExecutionStatus::Completed,
            property_status: PropertyStatus::Inconclusive,
            evaluated_tool: String::new(),
            target_protocol: String::new(),
            target_module: String::new(),
            counterexample_witness: None,
            dual_tool_confirmation: false,
            secondary_tool: String::new(),
            p_bounty_score: 0.0,
            target_version: String::new(),
            package_digest: String::new(),
            tool_version: String::new(),
            assumptions: Vec::new(),
            coverage_scope: String::new(),
            evidence_refs: Vec::new(),
            reproduction_ref: None,
            limitations: Vec::new(),
            primary_solver_family: String::new(),
            secondary_solver_family: String::new(),
            vacuous_requires_check: false,
            patched_gt_false_positives: 0,
            telemetry: None,
        }
    }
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
        // Rule 3: Vacuous requires check must be false AND witness strictly mandatory for violation candidates
        if self.vacuous_requires_check || self.telemetry.as_ref().map(|t| t.vacuous_requires_check).unwrap_or(false) {
            return Err("REJECTED_RULE3_VACUOUS_PROOF: Vacuous truth detected (vacuous_requires_check == true or unsatisfiable requires)".to_string());
        }
        if self.property_status == PropertyStatus::ViolationCandidate
            && self.counterexample_witness.is_none()
        {
            return Err("REJECTED_RULE3_MISSING_WITNESS: ViolationCandidate has no concrete counterexample_witness".to_string());
        }
        let t1 = self.evaluated_tool.trim().to_lowercase();
        let t2 = self.secondary_tool.trim().to_lowercase();

        // Rule 4: Dual-Tool Independence Axiom - requires disjoint backends and distinct solver families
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
        // Rule 4 (continued): Distinct solver families (secondary_solver_family != primary_solver_family)
        if !self.primary_solver_family.is_empty()
            && !self.secondary_solver_family.is_empty()
            && self.primary_solver_family == self.secondary_solver_family
        {
            return Err(format!(
                "REJECTED_RULE4_SAME_SOLVER_FAMILY: Primary solver family '{}' and secondary '{}' are identical",
                self.primary_solver_family, self.secondary_solver_family
            ));
        }
        // Solver family independence - Z3 behind two scripts is rejected without independent concolic/fork/cvc5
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

        // Rule 5: Ground-truth calibration check (patched_gt_false_positives == 0)
        if self.patched_gt_false_positives > 0 {
            return Err(format!(
                "REJECTED_RULE5_PATCHED_GT_FP: Spec fires on patched ground truth ({} false positives observed)",
                self.patched_gt_false_positives
            ));
        }

        // Rule 6: Evidence references strictly mandatory
        if self.evidence_refs.is_empty() {
            return Err("REJECTED_RULE6_MISSING_EVIDENCE: Missing immutable evidence_refs".to_string());
        }

        // Rule 7: Strict version digest binding & 7-Factor Bounty Score (>= 0.85)
        if self.package_digest.trim().is_empty() {
            return Err("REJECTED_RULE7_MISSING_PROVENANCE: Missing immutable package_digest".to_string());
        }
        if !self.target_version.trim().is_empty() && self.package_digest.trim().is_empty() {
            return Err("REJECTED_RULE7_DIGEST_MISMATCH: Target version does not match package digest".to_string());
        }
        if self.property_status == PropertyStatus::ViolationCandidate && self.p_bounty_score < 0.85 {
            return Err(format!(
                "REJECTED_BOUNTY_GATE: 7-Factor bounty score {:.3} < 0.85 threshold",
                self.p_bounty_score
            ));
        }

        // Framework-Logic-Inspection Telemetry validation
        if let Some(tel) = &self.telemetry {
            if tel.solver_family.to_lowercase().contains("belobog")
                && tel.paths_explored <= 1
                && tel.entry_abort_rate.unwrap_or(0.0) > 0.98
            {
                return Err("REJECTED_TELEMETRY_BELOBOG_HARNESS_BLOCKED: Belobog explored <= 1 path with entry abort rate > 0.98 (type harness block)".to_string());
            }
            if tel.solver_family.to_lowercase().contains("movy") && tel.oracle_assertions_checked == 0 {
                return Err("REJECTED_TELEMETRY_MOVY_NO_ORACLE: Movy fuzzer ran with 0 oracle assertions checked".to_string());
            }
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
