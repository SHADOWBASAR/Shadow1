//! 5-Stage Anti-FP Gate, 7 Release Rules & 7-Factor Bounty Gate (>= 0.85).
//! Canonical specification according to docs/06, docs/08, docs/09, docs/10.

use serde::{Deserialize, Serialize};

pub const MIN_BOUNTY_GATE_SCORE: f64 = 0.85;
pub const MIN_FORK_REPRODUCIBILITY: f64 = 0.95;
pub const MIN_ECONOMIC_NET_PROFIT_USD: f64 = 0.01;

/// The 7 Release Rules of Project SHADOW (Preventing Self-Confirmation, Dead-End Loops & False Positives).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum ReleaseRule {
    /// Rule 1: Multi-Tool Corroboration (mindestens 2 unabhängige Tools & Solver-Familien, e.g. Concolic + Move-Prover or Z3 + Movy Taint).
    Rule1MultiToolCorroboration,
    /// Rule 2: Replay-Verifikation auf dem Sui-Fork (reproduced_on_fork == true, reproducibility score >= 0.95).
    Rule2ForkReplayVerification,
    /// Rule 3: Economic Viability Filter (Netto-Akkumulation > Gas-Kosten, kein Rundungs-Noise).
    Rule3EconomicViability,
    /// Rule 4: Capability & Authorization Sanity (kein Dummy-Sender mit unberechtigtem Admin-Cap).
    Rule4CapabilityAuthorizationSanity,
    /// Rule 5: Sophia III Anti-Loop Negative Cache (keine Re-Evaluation bereits abgewiesener Dead-Ends).
    Rule5SophiaAntiLoopNegativeCache,
    /// Rule 6: Invariant Strictness (Mindestens eine formal definierte Invariante verletzt, non-vacuous, concrete witness mandatory).
    Rule6InvariantStrictness,
    /// Rule 7: Confidence Threshold (7-Factor Bounty Score S >= 0.85, immutable package digest match).
    Rule7ConfidenceThreshold,

    // Backward-compatibility aliases for legacy test lookups:
    Rule1CleanExecution,
    Rule2PositiveVerdict,
    Rule3NonVacuousWitnessMandatory,
    Rule4SolverIndependence,
    Rule5PatchedGroundTruthInvariance,
    Rule6ImmutableEvidenceChain,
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
    /// Factor 4: Ground-truth calibration invariance & negative cache purity (weight: 0.15)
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
    /// Stage 1: Harness, Compiler Support & Authorization Setup Check
    pub stage1_compiler_and_setup: bool,
    /// Stage 2: Multi-Backend Tool Consensus (Dual-Tool confirmation & solver family independence)
    pub stage2_multi_backend_consensus: bool,
    /// Stage 3: Invariant Strictness & Non-Vacuous Preconditions
    pub stage3_solver_independence_non_vacuous: bool,
    /// Stage 4: Fork State-Replay Reproducibility (>= 0.95) & Net Accumulation > Gas Costs
    pub stage4_fork_reproducibility_net_accum: bool,
    /// Stage 5: Sophia III Anti-Loop Negative Cache & 7-Factor Bounty Score S >= 0.85
    pub stage5_provenance_and_bounty_score: bool,

    /// Individual assessments for all Release Rules
    pub rule_evaluations: Vec<ReleaseRuleEvaluation>,
    /// Detailed score breakdown
    pub score_breakdown: SevenFactorScoreBreakdown,
    /// Total computed score S
    pub total_bounty_score: f64,
    /// Final verdict: true if all 5 stages passed and all 7 canonical rules passed (S >= 0.85)
    pub is_released_for_bounty: bool,
    /// Human- and machine-readable rejection or acceptance summary
    pub verdict_summary: String,
}

/// Comprehensive input payload to evaluate candidate against the 5-Stage Anti-FP Gate.
/// All gate-critical booleans default fail-closed (`false`) on deserialization and `Default`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AntiFpEvaluationInput {
    #[serde(default)]
    pub compiler_supported: bool,
    #[serde(default)]
    pub entry_setup_valid: bool,
    #[serde(default)]
    pub primary_tool_completed: bool,
    #[serde(default)]
    pub primary_property_violation: bool,
    #[serde(default)]
    pub secondary_tool_completed: bool,
    #[serde(default)]
    pub primary_tool_name: String,
    #[serde(default)]
    pub secondary_tool_name: String,
    #[serde(default)]
    pub primary_solver_family: String,
    #[serde(default)]
    pub secondary_solver_family: String,
    #[serde(default)]
    pub vacuous_requires_detected: bool,
    #[serde(default)]
    pub counterexample_witness_present: bool,
    #[serde(default)]
    pub patched_ground_truth_fp_count: usize,
    #[serde(default)]
    pub evidence_refs_count: usize,
    #[serde(default)]
    pub package_digest: String,
    #[serde(default)]
    pub expected_package_digest: String,
    #[serde(default)]
    pub fork_reproducibility_score: f64,
    #[serde(default)]
    pub delta_accum_net: f64,
    #[serde(default)]
    pub lcov_branch_coverage: f64,

    // Specific 7-Rule Gate parameters (fail-closed defaults — never auto-pass omitted proofs)
    #[serde(default)]
    pub reproduced_on_fork: bool,
    #[serde(default)]
    pub gas_cost_usd: f64,
    #[serde(default)]
    pub capability_authorization_valid: bool,
    #[serde(default)]
    pub negative_cache_hit: bool,
    #[serde(default)]
    pub formal_invariant_violated: bool,
}

impl Default for AntiFpEvaluationInput {
    fn default() -> Self {
        Self {
            compiler_supported: false,
            entry_setup_valid: false,
            primary_tool_completed: false,
            primary_property_violation: false,
            secondary_tool_completed: false,
            primary_tool_name: String::new(),
            secondary_tool_name: String::new(),
            primary_solver_family: String::new(),
            secondary_solver_family: String::new(),
            vacuous_requires_detected: false,
            counterexample_witness_present: false,
            patched_ground_truth_fp_count: 0,
            evidence_refs_count: 0,
            package_digest: String::new(),
            expected_package_digest: String::new(),
            fork_reproducibility_score: 0.0,
            delta_accum_net: 0.0,
            lcov_branch_coverage: 0.0,
            reproduced_on_fork: false,
            gas_cost_usd: 0.0,
            capability_authorization_valid: false,
            negative_cache_hit: false,
            formal_invariant_violated: false,
        }
    }
}

impl AntiFp5StageGateReport {
    /// Evaluates all 5 stages and 7 release rules deterministically.
    pub fn evaluate(input: &AntiFpEvaluationInput) -> Self {
        let mut evaluations = Vec::new();

        // --------------------------------------------------------------------
        // Rule 1: Multi-Tool Corroboration (mindestens 2 unabhängige Tools)
        // --------------------------------------------------------------------
        let tools_distinct = !input.primary_tool_name.trim().is_empty()
            && !input.secondary_tool_name.trim().is_empty()
            && input.primary_tool_name.to_lowercase() != input.secondary_tool_name.to_lowercase();
        let solvers_distinct = !input.primary_solver_family.trim().is_empty()
            && !input.secondary_solver_family.trim().is_empty()
            && input.primary_solver_family.to_lowercase() != input.secondary_solver_family.to_lowercase();
        let execution_completed = input.primary_tool_completed && input.secondary_tool_completed;

        let r1_pass = execution_completed && tools_distinct && solvers_distinct;
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule1MultiToolCorroboration,
            passed: r1_pass,
            explanation: if r1_pass {
                format!(
                    "Rule 1 PASS: Multi-tool consensus confirmed between '{}' ({}) and '{}' ({})",
                    input.primary_tool_name, input.primary_solver_family, input.secondary_tool_name, input.secondary_solver_family
                )
            } else {
                format!(
                    "Rule 1 FAIL: Lack of multi-tool corroboration (exec_completed={}, tools_distinct={}, solvers_distinct={})",
                    execution_completed, tools_distinct, solvers_distinct
                )
            },
        });

        // Legacy aliases for Rule 1 & Rule 4
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule1CleanExecution,
            passed: input.compiler_supported && input.entry_setup_valid && execution_completed,
            explanation: if execution_completed {
                "Rule 1 (Legacy CleanExec) PASS: Clean execution without host crash".to_string()
            } else {
                "Rule 1 (Legacy CleanExec) FAIL: Tool execution incomplete or crashed".to_string()
            },
        });
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule4SolverIndependence,
            passed: tools_distinct && solvers_distinct,
            explanation: if tools_distinct && solvers_distinct {
                format!("Rule 4 (Legacy SolverIndependence) PASS: Distinct solver families ({} vs {})", input.primary_solver_family, input.secondary_solver_family)
            } else {
                format!("Rule 4 (Legacy SolverIndependence) FAIL: Shared solver family or identical tool ({} vs {})", input.primary_solver_family, input.secondary_solver_family)
            },
        });

        // --------------------------------------------------------------------
        // Rule 2: Replay-Verifikation auf dem Sui-Fork (reproduced_on_fork == true)
        // --------------------------------------------------------------------
        let r2_pass = input.reproduced_on_fork && input.fork_reproducibility_score >= MIN_FORK_REPRODUCIBILITY;
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule2ForkReplayVerification,
            passed: r2_pass,
            explanation: if r2_pass {
                format!(
                    "Rule 2 PASS: Replay verification succeeded on Sui fork (reproduced=true, score={:.3} >= {:.2})",
                    input.fork_reproducibility_score, MIN_FORK_REPRODUCIBILITY
                )
            } else {
                format!(
                    "Rule 2 FAIL: Sui-fork replay unconfirmed (reproduced={}, score={:.3} < {:.2})",
                    input.reproduced_on_fork, input.fork_reproducibility_score, MIN_FORK_REPRODUCIBILITY
                )
            },
        });
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule2PositiveVerdict,
            passed: input.primary_property_violation,
            explanation: if input.primary_property_violation {
                "Rule 2 (Legacy PositiveVerdict) PASS: Clear property breach candidate observed".to_string()
            } else {
                "Rule 2 (Legacy PositiveVerdict) FAIL: No violation observed or inconclusive verdict".to_string()
            },
        });

        // --------------------------------------------------------------------
        // Rule 3: Economic Viability Filter (Netto-Akkumulation > Gas-Kosten, kein Rundungs-Noise)
        // --------------------------------------------------------------------
        let net_profit_usd = input.delta_accum_net - input.gas_cost_usd;
        let r3_pass = input.delta_accum_net > input.gas_cost_usd
            && net_profit_usd >= MIN_ECONOMIC_NET_PROFIT_USD
            && input.delta_accum_net > 0.0;
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule3EconomicViability,
            passed: r3_pass,
            explanation: if r3_pass {
                format!(
                    "Rule 3 PASS: Economic net accumulation (${:.2}) > gas cost (${:.2}), net profit=${:.2} >= ${:.2}",
                    input.delta_accum_net, input.gas_cost_usd, net_profit_usd, MIN_ECONOMIC_NET_PROFIT_USD
                )
            } else {
                format!(
                    "Rule 3 FAIL: Insufficient economic extraction (delta_accum=${:.2}, gas=${:.2}, net_profit=${:.2})",
                    input.delta_accum_net, input.gas_cost_usd, net_profit_usd
                )
            },
        });

        // --------------------------------------------------------------------
        // Rule 4: Capability & Authorization Sanity (kein Dummy-Sender mit unberechtigtem Admin-Cap)
        // --------------------------------------------------------------------
        let r4_pass = input.capability_authorization_valid && input.entry_setup_valid;
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule4CapabilityAuthorizationSanity,
            passed: r4_pass,
            explanation: if r4_pass {
                "Rule 4 PASS: Capability & authorization verified; sender holds legitimate object permissions".to_string()
            } else {
                format!(
                    "Rule 4 FAIL: Unauthorized capability usage or invalid harness entry setup (auth_valid={}, entry_valid={})",
                    input.capability_authorization_valid, input.entry_setup_valid
                )
            },
        });

        // --------------------------------------------------------------------
        // Rule 5: Sophia III Anti-Loop Negative Cache (keine Re-Evaluation bereits abgewiesener Dead-Ends)
        // --------------------------------------------------------------------
        let r5_pass = !input.negative_cache_hit && input.patched_ground_truth_fp_count == 0;
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule5SophiaAntiLoopNegativeCache,
            passed: r5_pass,
            explanation: if r5_pass {
                "Rule 5 PASS: No Sophia III negative cache collision; candidate is novel and zero false positives on patched ground truth".to_string()
            } else {
                format!(
                    "Rule 5 FAIL: Negative cache hit or fires on patched ground truth (negative_cache_hit={}, patched_gt_fps={})",
                    input.negative_cache_hit, input.patched_ground_truth_fp_count
                )
            },
        });
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule5PatchedGroundTruthInvariance,
            passed: input.patched_ground_truth_fp_count == 0,
            explanation: if input.patched_ground_truth_fp_count == 0 {
                "Rule 5 (Legacy PatchedGT) PASS: Zero false positives observed on remediated/patched code version".to_string()
            } else {
                format!("Rule 5 (Legacy PatchedGT) FAIL: Spec fires on patched ground truth ({} false positives)", input.patched_ground_truth_fp_count)
            },
        });

        // --------------------------------------------------------------------
        // Rule 6: Invariant Strictness (Mindestens eine formal definierte Invariante verletzt, non-vacuous, witness mandatory)
        // --------------------------------------------------------------------
        let r6_pass = input.formal_invariant_violated
            && input.primary_property_violation
            && !input.vacuous_requires_detected
            && input.counterexample_witness_present;
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule6InvariantStrictness,
            passed: r6_pass,
            explanation: if r6_pass {
                "Rule 6 PASS: Formally defined security invariant breached with non-vacuous preconditions and concrete witness".to_string()
            } else {
                format!(
                    "Rule 6 FAIL: Invariant violation unconfirmed (formal_inv_violated={}, primary_viol={}, vacuous={}, witness_present={})",
                    input.formal_invariant_violated, input.primary_property_violation, input.vacuous_requires_detected, input.counterexample_witness_present
                )
            },
        });
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule3NonVacuousWitnessMandatory,
            passed: !input.vacuous_requires_detected && input.counterexample_witness_present,
            explanation: if !input.vacuous_requires_detected && input.counterexample_witness_present {
                "Rule 3 (Legacy NonVacuous) PASS: Non-vacuous specification with concrete counterexample witness verified".to_string()
            } else {
                format!(
                    "Rule 3 (Legacy NonVacuous) FAIL: Vacuous proof detected ({}) or witness missing ({})",
                    input.vacuous_requires_detected, !input.counterexample_witness_present
                )
            },
        });

        // --------------------------------------------------------------------
        // Rule 7: Confidence Threshold (Score >= 0.85 & Bytecode Digest Match)
        // --------------------------------------------------------------------
        let digest_match = !input.package_digest.is_empty()
            && input.package_digest == input.expected_package_digest;

        let score_breakdown = SevenFactorScoreBreakdown {
            fork_reproducibility: input.fork_reproducibility_score,
            solver_independence_quality: if tools_distinct && solvers_distinct { 1.0 } else { 0.2 },
            economic_accumulation_factor: if input.delta_accum_net > input.gas_cost_usd {
                ((input.delta_accum_net - input.gas_cost_usd) / 1000.0).clamp(0.5, 1.0)
            } else {
                0.0
            },
            ground_truth_invariance: if r5_pass { 1.0 } else { 0.0 },
            coverage_depth: input.lcov_branch_coverage.clamp(0.0, 1.0),
            provenance_exactness: if digest_match { 1.0 } else { 0.0 },
            spec_rigor_factor: if r6_pass { 1.0 } else { 0.0 },
        };

        let total_score = score_breakdown.compute_total_score();

        let r7_pass = digest_match
            && input.evidence_refs_count >= 2
            && total_score >= MIN_BOUNTY_GATE_SCORE;

        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule7ConfidenceThreshold,
            passed: r7_pass,
            explanation: if r7_pass {
                format!(
                    "Rule 7 PASS: Bounty score S = {:.3} >= {:.2}, package digest matched, evidence refs = {}",
                    total_score, MIN_BOUNTY_GATE_SCORE, input.evidence_refs_count
                )
            } else {
                format!(
                    "Rule 7 FAIL: Confidence or provenance check failed (Score={:.3} >= {:.2}, digest_match={}, evidence_refs={})",
                    total_score, MIN_BOUNTY_GATE_SCORE, digest_match, input.evidence_refs_count
                )
            },
        });
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule6ImmutableEvidenceChain,
            passed: input.evidence_refs_count >= 2,
            explanation: if input.evidence_refs_count >= 2 {
                format!("Rule 6 (Legacy EvidenceChain) PASS: Complete evidence references (count = {})", input.evidence_refs_count)
            } else {
                format!("Rule 6 (Legacy EvidenceChain) FAIL: Insufficient evidence references (count = {} < 2)", input.evidence_refs_count)
            },
        });
        evaluations.push(ReleaseRuleEvaluation {
            rule: ReleaseRule::Rule7DigestMatchAndBountyScore,
            passed: digest_match && input.fork_reproducibility_score >= MIN_FORK_REPRODUCIBILITY && input.delta_accum_net > 0.0,
            explanation: if digest_match && input.fork_reproducibility_score >= MIN_FORK_REPRODUCIBILITY && input.delta_accum_net > 0.0 {
                format!(
                    "Rule 7 (Legacy Digest&Score) PASS: Digest matched, repro={:.2}, net_accum=${:.2}",
                    input.fork_reproducibility_score, input.delta_accum_net
                )
            } else {
                format!(
                    "Rule 7 (Legacy Digest&Score) FAIL: digest_match={}, repro={:.2}, delta_accum=${:.2}",
                    digest_match, input.fork_reproducibility_score, input.delta_accum_net
                )
            },
        });

        // --------------------------------------------------------------------
        // 5-Stage Verification Assessment
        // --------------------------------------------------------------------
        let stage1 = input.compiler_supported && r4_pass;
        let stage2 = r1_pass;
        let stage3 = r6_pass;
        let stage4 = r2_pass && r3_pass;
        let stage5 = r5_pass && r7_pass;

        let all_stages_pass = stage1 && stage2 && stage3 && stage4 && stage5;
        let canonical_7_rules_pass = r1_pass && r2_pass && r3_pass && r4_pass && r5_pass && r6_pass && r7_pass;
        let is_released = all_stages_pass && canonical_7_rules_pass && total_score >= MIN_BOUNTY_GATE_SCORE;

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
