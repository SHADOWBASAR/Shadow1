//! 5-Stage Anti-FP Gate, 7 Release Rules & 7-Factor Bounty Gate (>= 0.85).
//! Canonical specification according to docs/06, docs/08, docs/09, docs/10.

use serde::{Deserialize, Serialize};

pub const MIN_BOUNTY_GATE_SCORE: f64 = 0.85;
pub const MIN_FORK_REPRODUCIBILITY: f64 = 0.95;

/// The 7 Release Rules of Project SHADOW (Preventing Self-Confirmation & False Positives).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum ReleaseRule {
    /// Rule 1: Clean, complete tool execution without timeouts or host crashes.
    Rule1CleanExecution,
    /// Rule 2: Positive security verdict (ViolationCandidate or ProvedUnderAssumptions, never Inconclusive).
    Rule2PositiveVerdict,
    /// Rule 3: Non-vacuous specification and mandatory concrete counterexample witness.
    Rule3NonVacuousWitnessMandatory,
    /// Rule 4: True multi-backend & solver family independence (disjoint tools, e.g. Belobog != Z3/Boogie).
    Rule4SolverIndependence,
    /// Rule 5: Zero false positives when calibrated against patched ground-truth code.
    Rule5PatchedGroundTruthInvariance,
    /// Rule 6: Immutable evidence chain (provenance, LCOV, Z3 trace, replay digest).
    Rule6ImmutableEvidenceChain,
    /// Rule 7: Exact bytecode package digest match and 7-Factor Bounty Score S >= 0.85.
    Rule7DigestMatchAndBountyScore,
}

/// Evaluation record for each of the 7 Release Rules.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ReleaseRuleEvaluation {
    pub rule: ReleaseRule,
    pub passed: bool,
    pub explanation: String,
}

/// The 7 evaluation factors contributing to the final Bounty Score S.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SevenFactorScoreBreakdown {
    /// Factor 1: Fork snapshot reproducibility score (weight: 0.20)
    pub fork_reproducibility: f64,
    /// Factor 2: Dual-tool & solver independence strength (weight: 0.20)
    pub solver_independence_quality: f64,
    /// Factor 3: Economic net profit accumulation factor (weight: 0.20)
    pub economic_accumulation_factor: f64,
    /// Factor 4: Ground-truth calibration invariance (weight: 0.15)
    pub ground_truth_invariance: f64,
    /// Factor 5: Execution LCOV branch & line coverage depth (weight: 0.10)
    pub coverage_depth: f64,
    /// Factor 6: Provenance & bytecode digest exactness (weight: 0.10)
    pub provenance_exactness: f64,
    /// Factor 7: Specification rigor & non-vacuity assurance (weight: 0.05)
    pub spec_rigor_factor: f64,
}

impl Default for SevenFactorScoreBreakdown {
    fn default() -> Self {
        Self {
            fork_reproducibility: 0.0,
            solver_independence_quality: 0.0,
            economic_accumulation_factor: 0.0,
            ground_truth_invariance: 0.0,
            coverage_depth: 0.0,
            provenance_exactness: 0.0,
            spec_rigor_factor: 0.0,
        }
    }
}

impl SevenFactorScoreBreakdown {
    /// Computes the weighted overall bounty score S in [0.0, 1.0].
    pub fn compute_total_score(&self) -> f64 {
        let s1 = self.fork_reproducibility.clamp(0.0, 1.0) * 0.20;
        let s2 = self.solver_independence_quality.clamp(0.0, 1.0) * 0.20;
        let s3 = self.economic_accumulation_factor.clamp(0.0, 1.0) * 0.20;
        let s4 = self.ground_truth_invariance.clamp(0.0, 1.0) * 0.15;
        let s5 = self.coverage_depth.clamp(0.0, 1.0) * 0.10;
        let s6 = self.provenance_exactness.clamp(0.0, 1.0) * 0.10;
        let s7 = self.spec_rigor_factor.clamp(0.0, 1.0) * 0.05;
        s1 + s2 + s3 + s4 + s5 + s6 + s7
    }
}

/// The 5-Stage Anti-False-Positive Gate Report.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AntiFp5StageGateReport {
    /// Stage 1: Harness & Compiler Support Check
    pub stage1_compiler_and_setup: bool,
    /// Stage 2: Multi-Backend Tool Consensus (Dual-Tool confirmation)
    pub stage2_multi_backend_consensus: bool,
    /// Stage 3: Independent Solver Families & Non-Vacuous Requires
    pub stage3_solver_independence_non_vacuous: bool,
    /// Stage 4: Fork State-Replay Reproducibility (>= 0.95) & Net Accumulation (> 0.0)
    pub stage4_fork_reproducibility_net_accum: bool,
    /// Stage 5: Exact Provenance Binding & 7-Factor Bounty Score S >= 0.85
    pub stage5_provenance_and_bounty_score: bool,

    /// Individual assessments for all 7 Release Rules
    pub rule_evaluations: Vec<ReleaseRuleEvaluation>,
    /// Detailed score breakdown
    pub score_breakdown: SevenFactorScoreBreakdown,
    /// Total computed score S
    pub total_bounty_score: f64,
    /// Final verdict: true if all 5 stages passed and total score S >= 0.85
    pub is_released_for_bounty: bool,
    /// Human- and machine-readable rejection or acceptance summary
    pub verdict_summary: String,
}

/// Comprehensive input payload to evaluate candidate against the 5-Stage Anti-FP Gate.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AntiFpEvaluationInput {
    pub compiler_supported: bool,
    pub entry_setup_valid: bool,
    pub primary_tool_completed: bool,
    pub primary_property_violation: bool,
    pub secondary_tool_completed: bool,
    pub primary_tool_name: String,
    pub secondary_tool_name: String,
    pub primary_solver_family: String,
    pub secondary_solver_family: String,
    pub vacuous_requires_detected: bool,
    pub counterexample_witness_present: bool,
    pub patched_ground_truth_fp_count: usize,
    pub evidence_refs_count: usize,
    pub package_digest: String,
    pub expected_package_digest: String,
    pub fork_reproducibility_score: f64,
    pub delta_accum_net: f64,
    pub lcov_branch_coverage: f64,
}

impl AntiFp5StageGateReport {
    /// Evaluates all 5 stages and 7 release rules deterministically.
    pub fn evaluate(input: &AntiFpEvaluationInput) -> Self {
        let mut evaluations = Vec::new();

        // Rule 1: Clean execution
        let r1_pass = input.compiler_supported
            && input.entry_setup_valid
            && input.primary_tool_completed
            && input.secondary_tool_completed;
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule1CleanExecution,
            passed: r1_pass,
            explanation: if r1_pass {
                "Rule 1 PASS: Both primary and secondary tools executed cleanly without host failure or early abort".to_string()
            } else {
                format!(
                    "Rule 1 FAIL: Incomplete execution (compiler={}, setup={}, primary={}, secondary={})",
                    input.compiler_supported, input.entry_setup_valid, input.primary_tool_completed, input.secondary_tool_completed
                )
            },
        });

        // Rule 2: Positive security verdict
        let r2_pass = input.primary_property_violation;
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule2PositiveVerdict,
            passed: r2_pass,
            explanation: if r2_pass {
                "Rule 2 PASS: Clear property violation / anomaly candidate identified".to_string()
            } else {
                "Rule 2 FAIL: No violation observed or inconclusive verdict".to_string()
            },
        });

        // Rule 3: Non-vacuous & witness mandatory
        let r3_pass = !input.vacuous_requires_detected && input.counterexample_witness_present;
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule3NonVacuousWitnessMandatory,
            passed: r3_pass,
            explanation: if r3_pass {
                "Rule 3 PASS: Non-vacuous specification with concrete counterexample witness verified".to_string()
            } else {
                format!(
                    "Rule 3 FAIL: Vacuous proof detected ({}) or witness missing ({})",
                    input.vacuous_requires_detected, !input.counterexample_witness_present
                )
            },
        });

        // Rule 4: Solver & tool independence
        let tools_distinct = !input.primary_tool_name.trim().is_empty()
            && !input.secondary_tool_name.trim().is_empty()
            && input.primary_tool_name.to_lowercase() != input.secondary_tool_name.to_lowercase();
        let solvers_distinct = !input.primary_solver_family.trim().is_empty()
            && !input.secondary_solver_family.trim().is_empty()
            && input.primary_solver_family.to_lowercase() != input.secondary_solver_family.to_lowercase();
        let r4_pass = tools_distinct && solvers_distinct;
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule4SolverIndependence,
            passed: r4_pass,
            explanation: if r4_pass {
                format!(
                    "Rule 4 PASS: Disjoint backends ({} vs {}) and distinct solver families ({} vs {})",
                    input.primary_tool_name, input.secondary_tool_name, input.primary_solver_family, input.secondary_solver_family
                )
            } else {
                format!(
                    "Rule 4 FAIL: Lack of independence (tools_distinct={}, solvers_distinct={})",
                    tools_distinct, solvers_distinct
                )
            },
        });

        // Rule 5: Patched ground truth FP invariance
        let r5_pass = input.patched_ground_truth_fp_count == 0;
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule5PatchedGroundTruthInvariance,
            passed: r5_pass,
            explanation: if r5_pass {
                "Rule 5 PASS: Zero false positives observed on remediated/patched code version".to_string()
            } else {
                format!("Rule 5 FAIL: Spec fires on patched ground truth ({} false positives)", input.patched_ground_truth_fp_count)
            },
        });

        // Rule 6: Immutable evidence chain
        let r6_pass = input.evidence_refs_count >= 2;
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule6ImmutableEvidenceChain,
            passed: r6_pass,
            explanation: if r6_pass {
                format!("Rule 6 PASS: Complete evidence references (count = {})", input.evidence_refs_count)
            } else {
                format!("Rule 6 FAIL: Insufficient evidence references (count = {} < 2)", input.evidence_refs_count)
            },
        });

        // Rule 7: Digest match & Net economic profit
        let digest_match = !input.package_digest.is_empty()
            && input.package_digest == input.expected_package_digest;
        let r7_pass = digest_match && input.fork_reproducibility_score >= MIN_FORK_REPRODUCIBILITY && input.delta_accum_net > 0.0;
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule7DigestMatchAndBountyScore,
            passed: r7_pass,
            explanation: if r7_pass {
                format!(
                    "Rule 7 PASS: Package digest matches, fork reproducibility {:.2} >= 0.95, and net accumulation ${:.2} > 0",
                    input.fork_reproducibility_score, input.delta_accum_net
                )
            } else {
                format!(
                    "Rule 7 FAIL: Digest match={}, repro_score={:.2}, delta_accum_net=${:.2}",
                    digest_match, input.fork_reproducibility_score, input.delta_accum_net
                )
            },
        });

        // Build 7-Factor breakdown
        let score_breakdown = SevenFactorScoreBreakdown {
            fork_reproducibility: input.fork_reproducibility_score,
            solver_independence_quality: if r4_pass { 1.0 } else { 0.2 },
            economic_accumulation_factor: if input.delta_accum_net > 0.0 {
                (input.delta_accum_net / 1000.0).clamp(0.5, 1.0)
            } else {
                0.0
            },
            ground_truth_invariance: if r5_pass { 1.0 } else { 0.0 },
            coverage_depth: input.lcov_branch_coverage.clamp(0.0, 1.0),
            provenance_exactness: if digest_match { 1.0 } else { 0.0 },
            spec_rigor_factor: if r3_pass { 1.0 } else { 0.0 },
        };

        let total_score = score_breakdown.compute_total_score();

        // 5 Stages
        let stage1 = r1_pass;
        let stage2 = r2_pass && tools_distinct;
        let stage3 = r3_pass && solvers_distinct;
        let stage4 = input.fork_reproducibility_score >= MIN_FORK_REPRODUCIBILITY && input.delta_accum_net > 0.0;
        let stage5 = digest_match && total_score >= MIN_BOUNTY_GATE_SCORE;

        let all_stages_pass = stage1 && stage2 && stage3 && stage4 && stage5;
        let all_rules_pass = evaluations.iter().all(|e| e.passed);
        let is_released = all_stages_pass && all_rules_pass && total_score >= MIN_BOUNTY_GATE_SCORE;

        let verdict_summary = if is_released {
            format!(
                "ACCEPTED: Finding passed all 5 stages & 7 release rules with Bounty Score S = {:.3} (>= 0.85)",
                total_score
            )
        } else {
            let failed_rules: Vec<String> = evaluations
                .iter()
                .filter(|e| !e.passed)
                .map(|e| format!("{:?}", e.rule))
                .collect();
            format!(
                "REJECTED: Failed gate criteria (Score = {:.3}, Failed Rules: [{}])",
                total_score,
                failed_rules.join(", ")
            )
        };

        Self {
            stage1_compiler_and_setup: stage1,
            stage2_multi_backend_consensus: stage2,
            stage3_solver_independence_non_vacuous: stage3,
            stage4_fork_reproducibility_net_accum: stage4,
            stage5_provenance_and_bounty_score: stage5,
            rule_evaluations: evaluations,
            score_breakdown,
            total_bounty_score: total_score,
            is_released_for_bounty: is_released,
            verdict_summary,
        }
    }
}
