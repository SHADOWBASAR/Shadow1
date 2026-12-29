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
    Unknown,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum PropertyStatus {
    NoViolationObserved,
    ViolationCandidate,
    ProvedUnderAssumptions,
    Disproved,
    Inconclusive,
    InformationalLint,
}

/// Telemetry inspecting internal tool execution mechanics to catch hollow or failed runs
/// (e.g. Movy running 0 oracle assertions, or sui-prover with vacuous requires).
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

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq)]
pub enum NonVacuityStatus {
    ConfirmedNonVacuous,
    Vacuous,
    Unchecked,
}

impl Default for NonVacuityStatus {
    fn default() -> Self {
        Self::Unchecked
    }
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
    pub reproduced_on_fork: bool,
    pub capability_authorization_valid: bool,
    #[serde(default)]
    pub negative_cache_hit: bool,
    pub formal_invariant_violated: bool,
    #[serde(default)]
    pub delta_accum_usd: f64,
    #[serde(default)]
    pub gas_cost_usd: f64,
    #[serde(default)]
    pub non_vacuity_status: NonVacuityStatus,
    #[serde(default)]
    pub canonical_finding_key: String,
    #[serde(default)]
    pub artifact_digest_sha256: String,
}

impl Default for NormalizedResult {
    fn default() -> Self {
        Self {
            job_id: String::new(),
            property_id: String::new(),
            execution_status: ExecutionStatus::Unknown,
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
            reproduced_on_fork: false,
            capability_authorization_valid: false,
            negative_cache_hit: false,
            formal_invariant_violated: false,
            delta_accum_usd: 0.0,
            gas_cost_usd: 0.0,
            non_vacuity_status: NonVacuityStatus::Unchecked,
            canonical_finding_key: String::new(),
            artifact_digest_sha256: String::new(),
        }
    }
}

/// Canonical mapping from subprocess exit code to `(execution_status_label, ExecutionStatus)`.
/// Ensures exit 124 (timeout) is ALWAYS `"Timeout"` (never `"Completed"`) and exit 127 is `"ToolUnavailable"`.
pub fn classify_exit_code_status(exit_code: i32) -> (&'static str, ExecutionStatus) {
    match exit_code {
        0 => ("Completed", ExecutionStatus::Completed),
        124 => ("Timeout", ExecutionStatus::Timeout),
        127 => ("ToolUnavailable", ExecutionStatus::Unsupported),
        _ => ("Failed", ExecutionStatus::Failed),
    }
}

/// Summary report emitted by the Anti-False-Positive Filter ($\Phi_{\text{filter}}$).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AntiFpFilterReport {
    pub total_candidates_evaluated: usize,
    pub passed_verified_findings: Vec<NormalizedResult>,
    #[serde(default)]
    pub technical_witnesses_sub_threshold: Vec<NormalizedResult>,
    pub rejected_false_positives: Vec<(String, String)>,
    pub filter_rejection_rate_pct: f64,
}

/// A failed admission gate is not automatically a disproved hypothesis.
/// Only independently contradicted evidence may enter FP reward/negative-cache paths.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum EvidenceDisposition {
    Unverified,
    Falsified,
}

pub fn classify_evidence_disposition(
    result: &NormalizedResult,
    reason: &str,
) -> EvidenceDisposition {
    if result.patched_gt_false_positives > 0 && reason.contains("REJECTED_RULE5_PATCHED_GT_FP") {
        EvidenceDisposition::Falsified
    } else {
        EvidenceDisposition::Unverified
    }
}

impl AntiFpFilterReport {
    /// Count only proven false positives, not merely withheld E1 candidates.
    pub fn confirmed_false_positive_count(&self, candidates: &[NormalizedResult]) -> usize {
        self.rejected_false_positives
            .iter()
            .filter(|(id, reason)| {
                candidates.iter().any(|candidate| {
                    candidate.job_id == *id
                        && classify_evidence_disposition(candidate, reason)
                            == EvidenceDisposition::Falsified
                })
            })
            .count()
    }
}

impl NormalizedResult {
    /// Returns `Ok(())` if the result passes all 7 Ground-Truth Gate rules and is not loop-stalled,
    /// or `Err(reason)` explaining the exact rejection rule triggered.
    pub fn explain_gate_verdict(&self, is_loop_stalled: bool) -> Result<(), String> {
        // --------------------------------------------------------------------
        // Rule 9: Anti-Markdown-20 Guard (Upfront rejection of static catalog rows)
        // --------------------------------------------------------------------
        if self.is_markdown20_static_catalog_row() {
            return Err("REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG: Static markdown catalog row with Tool: None/Belobog, Module: N/A, or placeholder property cannot serve as Gate B/Gate C execution witness".to_string());
        }

        // --------------------------------------------------------------------
        // Rule 1: Multi-Tool Corroboration (mindestens 2 unabhängige Tools & Solver-Familien)
        // --------------------------------------------------------------------
        if self.execution_status != ExecutionStatus::Completed {
            return Err(format!(
                "REJECTED_RULE1_EXECUTION_INCOMPLETE: execution_status is {:?}",
                self.execution_status
            ));
        }
        let t1 = self.evaluated_tool.trim().to_lowercase();
        let t2 = self.secondary_tool.trim().to_lowercase();

        if t1.contains("belobog") || t2.contains("belobog") {
            return Err("REJECTED_RULE1_BELOBOG_BLOCKED: 'belobog' is a historical capability alias and cannot serve as an independent witness family for E2; concolic execution belongs to Movy".to_string());
        }
        let f1 = self.primary_solver_family.trim().to_lowercase();
        let f2 = self.secondary_solver_family.trim().to_lowercase();
        if f1.contains("belobog") || f2.contains("belobog") {
            return Err("REJECTED_RULE1_BELOBOG_BLOCKED: 'belobog' is a historical capability alias and cannot serve as an independent witness family for E2; concolic execution belongs to Movy".to_string());
        }

        if self.property_status == PropertyStatus::ViolationCandidate
            && (!self.dual_tool_confirmation || t2.is_empty())
        {
            return Err("REJECTED_RULE1_SINGLE_TOOL_UNCONFIRMED (REJECTED_RULE4_SINGLE_TOOL_UNCONFIRMED): Dual-tool confirmation with independent secondary backend required".to_string());
        }
        if self.dual_tool_confirmation && (t1 == t2 || t1.is_empty() || t2.is_empty()) {
            return Err(format!(
                "REJECTED_RULE1_SAME_BACKEND: Primary tool '{}' and secondary tool '{}' are identical or empty",
                self.evaluated_tool, self.secondary_tool
            ));
        }
        if !self.primary_solver_family.is_empty()
            && !self.secondary_solver_family.is_empty()
            && self.primary_solver_family == self.secondary_solver_family
        {
            return Err(format!(
                "REJECTED_RULE1_SAME_SOLVER_FAMILY (REJECTED_RULE4_SAME_SOLVER_FAMILY): Primary solver family '{}' and secondary '{}' are identical",
                self.primary_solver_family, self.secondary_solver_family
            ));
        }
        let tool1_z3 = t1.contains("z3") || t1 == "sui_move_prover" || t1 == "move prover";
        let tool2_z3 = t2.contains("z3") || t2 == "sui_move_prover" || t2 == "move prover";
        if tool1_z3 && tool2_z3 && !t1.contains("cvc5") && !t2.contains("cvc5") {
            return Err(format!(
                "REJECTED_RULE1_Z3_SOLVER_ECHO (REJECTED_RULE5_Z3_SOLVER_ECHO): Both '{}' and '{}' rely on Z3 SMT solver family without independent runtime/cvc5 confirmation",
                self.evaluated_tool, self.secondary_tool
            ));
        }
        let t1_static_only =
            t1.contains("skry") || t1.contains("revela") || t1.contains("treesitter");
        let t2_static_only =
            t2.contains("skry") || t2.contains("revela") || t2.contains("treesitter");
        if t1_static_only && (t2_static_only || t2.is_empty()) {
            return Err("REJECTED_RULE1_STATIC_ONLY (REJECTED_STATIC_ONLY): Static AST/Decompiler warnings cannot reach CONFIRMED without dynamic/formal proof".to_string());
        }

        // --------------------------------------------------------------------
        // Rule 2: Replay-Verifikation auf dem Sui-Fork (reproduced_on_fork == true)
        // --------------------------------------------------------------------
        if self.property_status == PropertyStatus::ViolationCandidate && !self.reproduced_on_fork {
            return Err("REJECTED_RULE2_FORK_REPLAY_FAILED: Finding candidate could not be reproduced on Sui fork (reproduced_on_fork == false)".to_string());
        }

        // --------------------------------------------------------------------
        // Rule 3 (V13 E2 != E3 Separation): Technical verification (E2) is strictly separated
        // from economic $100 bounty prioritization (E3). Non-monetary or sub-$100 technical bugs
        // (e.g., DoS, fund freeze, auth bypass, or <$100 extraction) MUST NOT be rejected here
        // as False Positives; economic bounty eligibility is evaluated separately at Gate C (E3).
        // --------------------------------------------------------------------
        if !self.delta_accum_usd.is_finite() || self.delta_accum_usd < 0.0 {
            return Err(format!(
                "REJECTED_RULE3_INVALID_EXTRACTION_METRIC: delta_accum_usd ({}) must be finite and non-negative",
                self.delta_accum_usd
            ));
        }

        // --------------------------------------------------------------------
        // Rule 4: Capability & Authorization Sanity (kein Dummy-Sender mit unberechtigtem Admin-Cap)
        // --------------------------------------------------------------------
        if !self.capability_authorization_valid
            || self.assumptions.iter().any(|a| {
                let al = a.to_lowercase();
                al.contains("dummy_admin_cap")
                    || al.contains("unauthorized_admin")
                    || al.contains("synthetic_capability")
            })
        {
            return Err("REJECTED_RULE4_CAPABILITY_AUTHORIZATION_SANITY: Finding relies on unauthorized AdminCap or synthetic dummy sender capability".to_string());
        }

        // --------------------------------------------------------------------
        // Rule 5: Sophia III Anti-Loop Negative Cache (keine Re-Evaluation bereits abgewiesener Dead-Ends)
        // --------------------------------------------------------------------
        if is_loop_stalled || self.negative_cache_hit {
            return Err("REJECTED_RULE5_SOPHIA_NEGATIVE_CACHE: Circuit Breaker tripped or candidate hits Sophia III negative cache (dead-end re-evaluation)".to_string());
        }
        if self.patched_gt_false_positives > 0 {
            return Err(format!(
                "REJECTED_RULE5_PATCHED_GT_FP: Spec fires on patched ground truth ({} false positives observed)",
                self.patched_gt_false_positives
            ));
        }

        // --------------------------------------------------------------------
        // Rule 6: Invariant Strictness (Mindestens eine formal definierte Invariante verletzt)
        // --------------------------------------------------------------------
        if self.property_status != PropertyStatus::ViolationCandidate
            && self.property_status != PropertyStatus::ProvedUnderAssumptions
        {
            return Err(format!(
                "REJECTED_RULE6_NON_VIOLATION_STATUS: property_status is {:?}",
                self.property_status
            ));
        }
        if !self.formal_invariant_violated {
            return Err("REJECTED_RULE6_NO_FORMAL_INVARIANT: No formally defined security invariant was breached".to_string());
        }
        if self.vacuous_requires_check
            || self.non_vacuity_status == NonVacuityStatus::Vacuous
            || self
                .telemetry
                .as_ref()
                .map(|t| t.vacuous_requires_check)
                .unwrap_or(false)
        {
            return Err("REJECTED_RULE6_VACUOUS_PROOF (REJECTED_RULE3_VACUOUS_PROOF): Vacuous truth detected (vacuous_requires_check == true or unsatisfiable requires)".to_string());
        }
        if self.property_status == PropertyStatus::ViolationCandidate
            && self.counterexample_witness.is_none()
        {
            return Err("REJECTED_RULE6_MISSING_WITNESS (REJECTED_RULE3_MISSING_WITNESS): Counterexample witness missing for violation candidate".to_string());
        }

        // --------------------------------------------------------------------
        // Rule 7: Confidence Threshold (Score >= 0.85 & Bytecode Digest Match)
        // --------------------------------------------------------------------
        if self.evidence_refs.is_empty() {
            return Err("REJECTED_RULE7_MISSING_EVIDENCE (REJECTED_RULE6_MISSING_EVIDENCE): Missing immutable evidence_refs".to_string());
        }
        if self.package_digest.trim().is_empty() {
            return Err(
                "REJECTED_RULE7_MISSING_PROVENANCE: Missing immutable package_digest".to_string(),
            );
        }
        let tv = self.target_version.trim();
        let pd = self.package_digest.trim();
        if !tv.is_empty() {
            if let Some((_, embedded_digest)) = tv.split_once('@') {
                let emb = embedded_digest.trim();
                if !emb.is_empty() && !emb.eq_ignore_ascii_case(pd) {
                    return Err("REJECTED_RULE7_DIGEST_MISMATCH: Target version does not match package digest".to_string());
                }
            } else if tv.starts_with("0x") && pd.starts_with("0x") && !tv.eq_ignore_ascii_case(pd) {
                return Err(
                    "REJECTED_RULE7_DIGEST_MISMATCH: Target version does not match package digest"
                        .to_string(),
                );
            }
        }
        if self.property_status == PropertyStatus::ViolationCandidate && self.p_bounty_score < 0.85
        {
            return Err(format!(
                "REJECTED_RULE7_BOUNTY_GATE: 7-Factor bounty score {:.3} < 0.85 threshold",
                self.p_bounty_score
            ));
        }

        // Framework-Logic-Inspection Telemetry validation
        if let Some(tel) = &self.telemetry {
            if tel.solver_family.to_lowercase().contains("movy")
                && tel.paths_explored <= 1
                && tel.entry_abort_rate.unwrap_or(0.0) > 0.98
            {
                return Err("REJECTED_TELEMETRY_MOVY_HARNESS_BLOCKED: Movy explored <= 1 path with entry abort rate > 0.98 (type harness block)".to_string());
            }
            if tel.solver_family.to_lowercase().contains("movy")
                && tel.oracle_assertions_checked == 0
            {
                return Err("REJECTED_TELEMETRY_MOVY_NO_ORACLE: Movy fuzzer ran with 0 oracle assertions checked".to_string());
            }
        }

        // Rule 8: Move Linear Type & Linter Guard (Anti-FP for non-exploits)
        // Discarded return value of `balance::join` is standard Move idiom (linear resource preservation
        // guarantees full deposit credit; compiler emits `unused_value` warning). Pure compiler linter
        // signals or dead constant declarations without executable state divergence are downgraded to InformationalLint.
        let is_pure_lint = self.assumptions.iter().any(|a| {
            let al = a.to_lowercase();
            al.contains("balance::join")
                || al.contains("staticuncheckedreturn")
                || al.contains("unused_value")
        }) || self.property_id.to_lowercase().contains("unchecked_return")
            || self.target_module.to_lowercase().contains("dead_constant")
            || self
                .target_module
                .to_lowercase()
                .contains("unused_constant");

        if is_pure_lint && self.property_status == PropertyStatus::ViolationCandidate {
            let has_dynamic_solvency_breach = self
                .counterexample_witness
                .as_ref()
                .map(|w| {
                    let ws = w.to_string().to_lowercase();
                    ws.contains("solvency_loss") || ws.contains("uncollateralized_borrow")
                })
                .unwrap_or(false);

            if !has_dynamic_solvency_breach {
                return Err("REJECTED_LINT_FP: Discarded return value of balance::join or unused constant is standard Move idiom / compiler lint warning (linear resource preservation ensures full balance credit). Downgraded to InformationalLint.".to_string());
            }
        }

        Ok(())
    }

    /// Evaluates whether this finding meets the E3 economic bounty threshold (`net_extraction > $100`),
    /// strictly independent of E2 technical verification soundness.
    pub fn is_economic_bounty_eligible(&self, attacker_self_equity_usd: f64) -> bool {
        self.delta_accum_usd.is_finite()
            && self.gas_cost_usd.is_finite()
            && attacker_self_equity_usd.is_finite()
            && (self.delta_accum_usd - self.gas_cost_usd - attacker_self_equity_usd) > 100.0
    }

    /// Evaluates whether the candidate finding passes the 9-Rule Ground-Truth Gate (PDF 4, pp. 12-13 + Move Linter Guard + Anti-Markdown-20 Guard).
    pub fn passes_ground_truth_gate(&self) -> bool {
        self.explain_gate_verdict(false).is_ok()
    }

    /// Returns true if this candidate is an unexecuted static catalog row from Markdown-20.
    pub fn is_markdown20_static_catalog_row(&self) -> bool {
        let t = self.evaluated_tool.trim();
        let m = self.target_module.trim();
        let p = self.property_id.trim();
        let t_lower = t.to_ascii_lowercase();
        t.eq_ignore_ascii_case("none")
            || t.is_empty()
            || t_lower.contains("belobog")
            || m.eq_ignore_ascii_case("n/a")
            || m.eq_ignore_ascii_case("none")
            || p.eq_ignore_ascii_case("none")
            || p.is_empty()
    }

    /// Returns true if this candidate is an intentional historical benchmark used for prover/fuzzer calibration
    /// (e.g. Cetus shift overflow `checked_shlw` n=2^192, patched on Cetus Mainnet on May 22, 2025).
    pub fn is_calibration_benchmark(&self) -> bool {
        let j = self.job_id.to_lowercase();
        let p = self.property_id.to_lowercase();
        let m = self.target_module.to_lowercase();
        j.contains("cetus-shlw") || p.contains("checked_shlw") || m.contains("checked_shlw")
    }

    /// Returns true if this candidate represents a benign compiler lint warning or code smell.
    pub fn is_informational_lint(&self) -> bool {
        self.property_status == PropertyStatus::InformationalLint
            || self.property_id.to_lowercase().contains("unchecked_return")
            || self
                .assumptions
                .iter()
                .any(|a| a.to_lowercase().contains("balance::join"))
    }

    /// Maps `NormalizedResult.execution_status` to `shadow_evidence_store::ExecutionStatus`.
    pub fn to_evidence_execution_status(
        &self,
        elapsed_seconds: f64,
    ) -> shadow_evidence_store::ExecutionStatus {
        match self.execution_status {
            ExecutionStatus::Completed => shadow_evidence_store::ExecutionStatus::Completed,
            ExecutionStatus::Timeout => {
                shadow_evidence_store::ExecutionStatus::Timeout { elapsed_seconds }
            }
            ExecutionStatus::Failed => shadow_evidence_store::ExecutionStatus::Failed {
                error_message: self
                    .limitations
                    .first()
                    .cloned()
                    .unwrap_or_else(|| "execution_failed".to_string()),
            },
            ExecutionStatus::Unsupported | ExecutionStatus::Unknown => {
                shadow_evidence_store::ExecutionStatus::Unsupported {
                    feature: if self.evaluated_tool.trim().is_empty() {
                        "unknown_tool".to_string()
                    } else {
                        self.evaluated_tool.clone()
                    },
                }
            }
        }
    }

    /// Maps `NormalizedResult.property_status` to `shadow_evidence_store::PropertyStatus`.
    pub fn to_evidence_property_status(&self) -> shadow_evidence_store::PropertyStatus {
        match self.property_status {
            PropertyStatus::NoViolationObserved => {
                shadow_evidence_store::PropertyStatus::NoViolationObserved {
                    iterations: self
                        .telemetry
                        .as_ref()
                        .map(|t| (t.paths_explored as u64).max(1))
                        .unwrap_or(1),
                }
            }
            PropertyStatus::ViolationCandidate => {
                let digest = self
                    .evidence_refs
                    .first()
                    .cloned()
                    .filter(|s| !s.trim().is_empty())
                    .unwrap_or_else(|| self.package_digest.clone());
                shadow_evidence_store::PropertyStatus::ViolationCandidate {
                    counterexample_digest: digest,
                }
            }
            PropertyStatus::ProvedUnderAssumptions => {
                shadow_evidence_store::PropertyStatus::ProvedUnderAssumptions {
                    proof_hash: self.package_digest.clone(),
                }
            }
            PropertyStatus::Disproved => shadow_evidence_store::PropertyStatus::Disproved {
                concrete_input: self
                    .counterexample_witness
                    .as_ref()
                    .map(|w| w.to_string().into_bytes())
                    .unwrap_or_default(),
            },
            PropertyStatus::Inconclusive | PropertyStatus::InformationalLint => {
                shadow_evidence_store::PropertyStatus::Inconclusive {
                    reason: self
                        .limitations
                        .first()
                        .cloned()
                        .unwrap_or_else(|| "inconclusive".to_string()),
                }
            }
        }
    }

    /// Builds a `shadow_evidence_store::ZeroCopyCheckpointDescriptor` probing `CHECKPOINT_FULL_SHM_ROOT`
    /// (`/dev/shm/shadow/checkpoint_full`), `resolve_shadow_checkpoint_root()`, and Azure-first
    /// `AZURE_CHECKPOINT_REF_ROOT` (`/srv/shadow/ref/checkpoint_full`) before legacy GCP `CHECKPOINT_FULL_SSD_ROOT`.
    pub fn build_checkpoint_descriptor(
        checkpoint_seq: u64,
        epoch: u64,
        shared_objects_count: usize,
        dynamic_fields_count: usize,
    ) -> shadow_evidence_store::ZeroCopyCheckpointDescriptor {
        Self::build_checkpoint_descriptor_with_probe(
            checkpoint_seq,
            epoch,
            shared_objects_count,
            dynamic_fields_count,
            std::env::var_os("SHADOW_CHECKPOINT_ROOT")
                .filter(|v| !v.is_empty())
                .map(std::path::PathBuf::from),
            std::path::Path::new(shadow_evidence_store::CHECKPOINT_FULL_SHM_ROOT).exists(),
            std::path::Path::new("/srv/shadow").exists(),
        )
    }

    pub(crate) fn build_checkpoint_descriptor_with_probe(
        checkpoint_seq: u64,
        epoch: u64,
        shared_objects_count: usize,
        dynamic_fields_count: usize,
        explicit_override: Option<std::path::PathBuf>,
        shm_exists: bool,
        azure_root_exists: bool,
    ) -> shadow_evidence_store::ZeroCopyCheckpointDescriptor {
        let resolved_cp_root = explicit_override
            .clone()
            .unwrap_or_else(crate::storage_router::resolve_shadow_checkpoint_root);
        let shm_root = if let Some(explicit) = explicit_override {
            explicit.to_string_lossy().into_owned()
        } else if shm_exists {
            shadow_evidence_store::CHECKPOINT_FULL_SHM_ROOT.to_string()
        } else if resolved_cp_root.exists() {
            resolved_cp_root.to_string_lossy().into_owned()
        } else if azure_root_exists {
            shadow_evidence_store::AZURE_CHECKPOINT_REF_ROOT.to_string()
        } else {
            shadow_evidence_store::CHECKPOINT_FULL_SSD_ROOT.to_string()
        };
        shadow_evidence_store::ZeroCopyCheckpointDescriptor {
            checkpoint_seq: if checkpoint_seq == 0 {
                341_905_794
            } else {
                checkpoint_seq
            },
            epoch: if epoch == 0 { 1304 } else { epoch },
            shm_root,
            read_only_protected: true,
            shared_objects_count,
            dynamic_fields_count,
        }
    }

    /// Builds a `shadow_evidence_store::TgmsTrustBoundaryDescriptor` (`PKG-51`) evaluating Two-Witness + Patched-Control E2 readiness.
    pub fn build_tgms_trust_boundary(
        finding_id: impl Into<String>,
        witness_families_mask: u32,
        patched_control_passed: bool,
        bayes_confidence: f64,
        checkpoint_seq: u64,
    ) -> shadow_evidence_store::TgmsTrustBoundaryDescriptor {
        shadow_evidence_store::TgmsTrustBoundaryDescriptor {
            finding_id: finding_id.into(),
            witness_families_mask,
            patched_control_passed,
            bayes_confidence,
            checkpoint_seq: if checkpoint_seq == 0 {
                341_905_794
            } else {
                checkpoint_seq
            },
        }
    }

    /// Computes and binds an algorithm-prefixed `sha256:<hex>` digest over exact raw artifact bytes,
    /// strictly separate from the logical RFC-8785 `canonical_finding_key` (`TGMS` readback integrity).
    pub fn bind_artifact_bytes_sha256(&mut self, raw_bytes: &[u8]) -> String {
        use sha2::{Digest, Sha256};
        let mut hasher = Sha256::new();
        hasher.update(raw_bytes);
        let tagged = format!("sha256:{:x}", hasher.finalize());
        self.artifact_digest_sha256 = tagged.clone();
        tagged
    }

    /// Fail-closed verification that `raw_bytes` are non-empty and match the bound `artifact_digest_sha256`.
    /// Any mutated byte is rejected even if `canonical_finding_key` remains unchanged.
    pub fn verify_artifact_bytes_sha256(&self, raw_bytes: &[u8]) -> bool {
        if raw_bytes.is_empty() || self.artifact_digest_sha256.is_empty() {
            return false;
        }
        use sha2::{Digest, Sha256};
        let mut hasher = Sha256::new();
        hasher.update(raw_bytes);
        let computed_hex = format!("{:x}", hasher.finalize());
        let expected_hex = self
            .artifact_digest_sha256
            .strip_prefix("sha256:")
            .unwrap_or(self.artifact_digest_sha256.as_str());
        expected_hex.len() == 64 && expected_hex.eq_ignore_ascii_case(&computed_hex)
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
        let is_stalled = circuit_breaker_tripped_jobs
            .iter()
            .any(|id| id == &cand.job_id);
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
        technical_witnesses_sub_threshold: Vec::new(),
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

/// Computes the canonical cross-language RFC-8785 finding key SHA-256 hex digest.
/// Byte-identical to Python `compute_canonical_finding_key_sha256`:
/// Domain-prefixed `"SHADOW_FINDING_KEY_RFC8785_V1:"` + compact UTF-8 JSON with the 5
/// alphabetically sorted keys (`defect_class`, `package_digest` [trimmed lowercase],
/// `property_id`, `target_function`, `target_module`), values trimmed.
pub fn compute_canonical_finding_key_sha256(
    defect_class: &str,
    package_digest: &str,
    property_id: &str,
    target_function: &str,
    target_module: &str,
) -> String {
    use sha2::{Digest, Sha256};

    #[derive(Serialize)]
    struct CanonicalFindingKeyPayload<'a> {
        defect_class: &'a str,
        package_digest: String,
        property_id: &'a str,
        target_function: &'a str,
        target_module: &'a str,
    }

    let payload = CanonicalFindingKeyPayload {
        defect_class: defect_class.trim(),
        package_digest: package_digest.trim().to_lowercase(),
        property_id: property_id.trim(),
        target_function: target_function.trim(),
        target_module: target_module.trim(),
    };
    let canonical_json = serde_json::to_string(&payload)
        .expect("CanonicalFindingKeyPayload serialization cannot fail");
    let mut hasher = Sha256::new();
    hasher.update(b"SHADOW_FINDING_KEY_RFC8785_V1:");
    hasher.update(canonical_json.as_bytes());
    format!("{:x}", hasher.finalize())
}

/// Computes the domain-separated SHA-256 hex digest over raw artifact bytes.
/// Byte-identical to Python `compute_artifact_digest_sha256`:
/// `SHA-256(b"SHADOW_ARTIFACT_BYTES_V1:" + raw_bytes)`.
pub fn compute_artifact_digest_sha256(raw_bytes: &[u8]) -> String {
    use sha2::{Digest, Sha256};
    let mut hasher = Sha256::new();
    hasher.update(b"SHADOW_ARTIFACT_BYTES_V1:");
    hasher.update(raw_bytes);
    format!("{:x}", hasher.finalize())
}

/// Calibrated per-tool likelihood parameters (TPR, FPR) for Gate-B Bayesian update.
pub fn tool_calibrated_likelihoods(tool_family: &str) -> (f64, f64) {
    let normalized = tool_family.trim().to_ascii_lowercase().replace('-', "_");
    match normalized.as_str() {
        "sui_prover" | "suiprover" | "prover" | "boogie" => (0.95, 0.05),
        "z3_cvc5" | "smt" | "z3" | "cvc5" | "cvc5_z3" | "dual_solver" => (0.94, 0.06),
        "movy_fuzzer" | "movy" | "fuzzer" => (0.90, 0.08),
        "revela" | "decompiler" => (0.88, 0.10),
        "skry" | "datalog" => (0.89, 0.09),
        "knowdit" | "scanner" | "movescanner" => (0.85, 0.12),
        _ => (0.90, 0.10),
    }
}

/// Computes the exact Bayesian posterior probability of an exploit hypothesis given two independent orthogonal witnesses.
/// Formula: P(H | W1, W2) = P(H)*P(W1|H)*P(W2|H) / [ P(H)*P(W1|H)*P(W2|H) + P(~H)*P(W1|~H)*P(W2|~H) ]
pub fn compute_two_witness_posterior(
    prior: f64,
    tpr1: f64,
    fpr1: f64,
    tpr2: f64,
    fpr2: f64,
) -> f64 {
    let p_true = prior * tpr1 * tpr2;
    let p_false = (1.0 - prior) * fpr1 * fpr2;
    let denom = p_true + p_false;
    if denom <= 0.0 {
        0.0
    } else {
        p_true / denom
    }
}

/// Computes the calibrated two-witness posterior using tool-specific likelihoods.
pub fn compute_calibrated_two_witness_posterior(prior: f64, tool1: &str, tool2: &str) -> f64 {
    let (tpr1, fpr1) = tool_calibrated_likelihoods(tool1);
    let (tpr2, fpr2) = tool_calibrated_likelihoods(tool2);
    compute_two_witness_posterior(prior, tpr1, fpr1, tpr2, fpr2)
}

/// Quarantine reasons enforced at Gate A (Isolation & Module Target Guard).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum GateAQuarantineReason {
    LocalInitSharedVersion9,
    WitTablePc1PseudoLoop,
    MockOrTestModule,
    AdminOnlyEntry,
}

/// Strict 4-Gate Pipeline Verdict strictly separating:
/// - **E2 (`technical_verified`)**: Gate A + Gate B (Bayesian Posterior >= 0.9346) + Gate D (Circuit Breaker != Tripped)
///   — INDEPENDENT of the economic `$100` bounty threshold!
/// - **E3 (`economic_bounty_eligible` / `overall_verified`)**: E2 + Gate C (`Net Extraction - Attacker Self Equity > $100`).
/// Technically valid findings with `<= $100` net extraction (e.g., DoS, freeze, auth bypass) are classified as
/// `TECHNICAL_WITNESS_SUB_THRESHOLD` and MUST NOT be treated as False Positives.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct StrictGateVerdict {
    pub gate_a_passed: bool,
    pub gate_a_quarantine_reason: Option<GateAQuarantineReason>,
    pub gate_b_posterior: f64,
    pub gate_b_passed: bool,
    pub gate_d_circuit_breaker_tripped: bool,
    pub gate_c_net_extraction_usd: f64,
    pub gate_c_passed: bool,
    #[serde(default)]
    pub technical_verified: bool,
    #[serde(default)]
    pub economic_bounty_eligible: bool,
    #[serde(default)]
    pub classification: String,
    pub overall_verified: bool,
    pub rejection_reason: Option<String>,
}

impl StrictGateVerdict {
    pub fn evaluate(
        gate_a_quarantine: Option<GateAQuarantineReason>,
        gate_b_posterior: f64,
        gate_d_tripped: bool,
        net_extraction_usd: f64,
        attacker_self_equity_usd: f64,
    ) -> Self {
        let is_numeric_finite = gate_b_posterior.is_finite()
            && net_extraction_usd.is_finite()
            && attacker_self_equity_usd.is_finite();
        let gate_a_passed = is_numeric_finite && gate_a_quarantine.is_none();
        let gate_b_passed = is_numeric_finite && gate_b_posterior >= 0.9346;
        let gate_c_net = if is_numeric_finite {
            net_extraction_usd - attacker_self_equity_usd
        } else {
            0.0
        };
        let gate_c_passed = is_numeric_finite && gate_c_net.is_finite() && gate_c_net > 100.0;
        let technical_verified =
            is_numeric_finite && gate_a_passed && gate_b_passed && !gate_d_tripped;
        let economic_bounty_eligible = technical_verified && gate_c_passed;
        let overall_verified = technical_verified || economic_bounty_eligible;
        let classification = if !is_numeric_finite {
            "REJECTED_FP".to_string()
        } else if economic_bounty_eligible {
            "VERIFIED_BOUNTY_E3".to_string()
        } else if technical_verified {
            "TECHNICAL_WITNESS_CONFIRMED".to_string()
        } else {
            "REJECTED_FP".to_string()
        };
        let rejection_reason = if !is_numeric_finite {
            Some("REJECTED_NON_FINITE_NUMERIC_INPUT".to_string())
        } else if !gate_a_passed {
            Some(format!(
                "REJECTED_GATE_A_QUARANTINE: {:?}",
                gate_a_quarantine.unwrap()
            ))
        } else if !gate_b_passed {
            Some(format!(
                "REJECTED_GATE_B_POSTERIOR_LOW: {:.6} < 0.9346",
                gate_b_posterior
            ))
        } else if gate_d_tripped {
            Some("REJECTED_GATE_D_CIRCUIT_BREAKER_TRIPPED".to_string())
        } else if overall_verified {
            None
        } else {
            Some("REJECTED_FP".to_string())
        };
        Self {
            gate_a_passed,
            gate_a_quarantine_reason: gate_a_quarantine,
            gate_b_posterior,
            gate_b_passed,
            gate_d_circuit_breaker_tripped: gate_d_tripped,
            gate_c_net_extraction_usd: gate_c_net,
            gate_c_passed,
            technical_verified,
            economic_bounty_eligible,
            classification,
            overall_verified,
            rejection_reason,
        }
    }

    /// Returns `true` when the finding is technically verified (E2) but below the `$100` E3 bounty threshold.
    /// Such findings MUST NOT be routed to `rejected_fps`, `S7NegativeCache`, or negative Cognee FP penalties.
    pub fn is_technical_witness_sub_threshold(&self) -> bool {
        self.technical_verified && !self.economic_bounty_eligible
    }

    /// Returns `true` only when a technical verification gate (A, B, or D) failed.
    pub fn is_false_positive_rejection(&self) -> bool {
        !self.technical_verified
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FrameworkValidationResult {
    pub tier: &'static str,
    pub real_validation_score: f64,
    pub reward: f64,
    pub independent_witnesses: usize,
    pub parallel_verifier_dispatch: Vec<&'static str>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum CandidateGateDisposition {
    VerifiedE3,
    VerifiedE2,
    Unproven,
    Falsified,
}

pub fn is_corroboration_pending_reason(reason: &str) -> bool {
    [
        "SINGLE_TOOL_UNCONFIRMED",
        "SAME_SOLVER_FAMILY",
        "Z3_SOLVER_ECHO",
        "STATIC_ONLY",
    ]
    .iter()
    .any(|marker| reason.contains(marker))
}

pub fn classify_gate_disposition(
    strict_verdict: &StrictGateVerdict,
    real_gate: Option<&FrameworkValidationResult>,
    patched_control_reproduced_fp: bool,
) -> CandidateGateDisposition {
    if strict_verdict.gate_a_quarantine_reason.is_some() || patched_control_reproduced_fp {
        return CandidateGateDisposition::Falsified;
    }
    // A strict arithmetic verdict alone cannot attest an independently measured
    // framework witness or patched negative control.
    let tier_e3 = real_gate.is_some_and(|g| g.tier == "E3");
    let tier_e2_or_e3 = real_gate.is_some_and(|g| g.tier == "E2" || g.tier == "E3");
    if strict_verdict.economic_bounty_eligible && tier_e3 {
        CandidateGateDisposition::VerifiedE3
    } else if strict_verdict.technical_verified && tier_e2_or_e3 {
        CandidateGateDisposition::VerifiedE2
    } else {
        CandidateGateDisposition::Unproven
    }
}

#[cfg(test)]
mod evidence_store_wiring_tests {
    use super::*;

    #[test]
    fn test_evidence_store_status_and_checkpoint_descriptor_mapping() {
        let mut res = NormalizedResult::default();
        res.execution_status = ExecutionStatus::Completed;
        res.property_status = PropertyStatus::ViolationCandidate;
        res.package_digest = "0x1eabed72".to_string();
        res.evidence_refs = vec!["sha256:deadbeef".to_string()];

        assert_eq!(
            res.to_evidence_execution_status(12.5),
            shadow_evidence_store::ExecutionStatus::Completed
        );
        assert_eq!(
            res.to_evidence_property_status(),
            shadow_evidence_store::PropertyStatus::ViolationCandidate {
                counterexample_digest: "sha256:deadbeef".to_string(),
            }
        );

        let desc = NormalizedResult::build_checkpoint_descriptor(341_905_794, 1304, 13, 42);
        assert_eq!(desc.checkpoint_seq, 341_905_794);
        assert_eq!(desc.epoch, 1304);
        assert!(desc.read_only_protected);
        assert_eq!(desc.shared_objects_count, 13);
        assert_eq!(desc.dynamic_fields_count, 42);
        assert!(
            desc.shm_root == shadow_evidence_store::CHECKPOINT_FULL_SHM_ROOT
                || desc.shm_root == shadow_evidence_store::CHECKPOINT_FULL_SSD_ROOT
                || desc.shm_root == shadow_evidence_store::AZURE_CHECKPOINT_REF_ROOT
        );

        let azure_desc = NormalizedResult::build_checkpoint_descriptor_with_probe(
            0, 0, 7, 19, None, false, true,
        );
        assert_eq!(
            azure_desc.shm_root,
            shadow_evidence_store::AZURE_CHECKPOINT_REF_ROOT
        );

        let override_desc = NormalizedResult::build_checkpoint_descriptor_with_probe(
            42,
            9,
            3,
            5,
            Some(std::path::PathBuf::from("/mnt/shadow-stage/cp_canary")),
            false,
            true,
        );
        assert_eq!(override_desc.shm_root, "/mnt/shadow-stage/cp_canary");

        res.canonical_finding_key = "logical_key_unchanged".to_string();
        let digest = res.bind_artifact_bytes_sha256(b"witness_bcs_payload_v1");
        assert!(digest.starts_with("sha256:"));
        assert!(res.verify_artifact_bytes_sha256(b"witness_bcs_payload_v1"));
        assert!(!res.verify_artifact_bytes_sha256(b"witness_bcs_payload_v2"));
        assert!(!res.verify_artifact_bytes_sha256(b""));
    }
}
