//! Adversarial Skeptic Agent Module: 5-Stage Gate & Dual-Solver-Family Falsifier.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct SkepticAdjudication {
    pub candidate_id: String,
    pub passed_5_stage_gate: bool,
    pub passed_7_release_rules: bool,
    #[serde(default)]
    pub passed_e2_technical_gate: bool,
    pub bounty_gate_score: f64,
    pub rejection_reasons: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CandidateEvidence {
    pub tool_family_1: String,
    pub confidence_1: f64,
    pub tool_family_2: String,
    pub confidence_2: f64,
    pub net_extraction_usd: f64,
    pub is_loop_free: bool,
    pub admin_cap_bypassed: bool,
    pub simulated_or_mock: bool,
}

pub struct SkepticAgent {
    pub gate_b_threshold: f64,
    pub gate_c_min_extraction_usd: f64,
    pub prior_v: f64,
}

impl Default for SkepticAgent {
    fn default() -> Self {
        Self {
            gate_b_threshold: 0.9346,
            gate_c_min_extraction_usd: 100.0,
            prior_v: 0.05,
        }
    }
}

impl SkepticAgent {
    pub fn new() -> Self {
        Self::default()
    }

    /// Calculates Bayesian Two-Witness Gate B posterior:
    /// P(V | E1, E2) = (P(E1|V)*P(E2|V)*P(V)) / (P(E1|V)*P(E2|V)*P(V) + P(E1|~V)*P(E2|~V)*P(~V))
    pub fn calculate_bayesian_posterior(&self, p_e1_given_v: f64, p_e2_given_v: f64) -> f64 {
        let p_v = self.prior_v;
        let p_not_v = 1.0 - p_v;

        // FPR assumption for independent formal verification tools: 0.05 each
        let p_e1_given_not_v = 0.05;
        let p_e2_given_not_v = 0.05;

        let num = p_e1_given_v * p_e2_given_v * p_v;
        let den = num + (p_e1_given_not_v * p_e2_given_not_v * p_not_v);

        if den == 0.0 {
            0.0
        } else {
            num / den
        }
    }

    pub fn adjudicate(&self, candidate_id: &str, ev: &CandidateEvidence) -> SkepticAdjudication {
        let mut rejection_reasons = Vec::new();

        // Zero-Mock Rule 1
        if ev.simulated_or_mock {
            rejection_reasons.push("ZERO_MOCK_VIOLATION: simulated or mock evidence detected".into());
        }

        // Distinct tool families check
        if ev.tool_family_1.to_lowercase() == ev.tool_family_2.to_lowercase() {
            rejection_reasons.push("GATE_B_FAIL: witnesses must come from distinct tool families".into());
        }

        // Bayesian Gate B calculation (fail-closed on NaN / non-finite inputs)
        let posterior = self.calculate_bayesian_posterior(ev.confidence_1, ev.confidence_2);
        if !posterior.is_finite() || posterior < self.gate_b_threshold {
            rejection_reasons.push(format!(
                "GATE_B_FAIL: posterior {posterior:.4} below required threshold {:.4}",
                self.gate_b_threshold
            ));
        }

        // Gate D: Circuit breaker (loop free)
        if !ev.is_loop_free {
            rejection_reasons.push("GATE_D_FAIL: infinite loop or cyclic trace detected".into());
        }

        // Gate C: Net extraction check (fail-closed on NaN / non-finite extraction)
        if !ev.net_extraction_usd.is_finite() || ev.net_extraction_usd <= self.gate_c_min_extraction_usd {
            rejection_reasons.push(format!(
                "GATE_C_FAIL: net extraction ${:.2} <= min threshold ${:.2}",
                ev.net_extraction_usd, self.gate_c_min_extraction_usd
            ));
        }

        // Admin cap bypass false positive check
        if ev.admin_cap_bypassed {
            rejection_reasons.push("ADMIN_PAUSE_CAP_FP: finding relies on unconstrained admin capability".into());
        }

        // E2 technical invariant gate: passes for real 2-witness non-mock findings across all
        // smart contracts, oracles, multi-protocol assets, and shared objects WITHOUT requiring >$100 extraction.
        let non_monetary_rejections = rejection_reasons
            .iter()
            .filter(|r| !r.starts_with("GATE_C_FAIL:"))
            .count();
        let passed_e2_technical = non_monetary_rejections == 0 && ev.net_extraction_usd.is_finite() && ev.net_extraction_usd >= 0.0;

        let passed_5_stage = rejection_reasons.is_empty();
        let passed_7_release = passed_5_stage;

        SkepticAdjudication {
            candidate_id: candidate_id.to_string(),
            passed_5_stage_gate: passed_5_stage,
            passed_7_release_rules: passed_7_release,
            passed_e2_technical_gate: passed_e2_technical,
            bounty_gate_score: posterior,
            rejection_reasons,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_e2_technical_finding_passes_without_100_usd_gate_and_nan_fails_closed() {
        let skeptic = SkepticAgent::new();
        let tech_ev = CandidateEvidence {
            tool_family_1: "sui_prover_smt".into(),
            confidence_1: 0.97,
            tool_family_2: "skry_datalog".into(),
            confidence_2: 0.96,
            net_extraction_usd: 0.0,
            is_loop_free: true,
            admin_cap_bypassed: false,
            simulated_or_mock: false,
        };
        let adj = skeptic.adjudicate("CAND-TECH-E2", &tech_ev);
        assert!(adj.passed_e2_technical_gate);
        assert!(!adj.passed_5_stage_gate);

        let nan_ev = CandidateEvidence {
            confidence_1: f64::NAN,
            net_extraction_usd: f64::NAN,
            ..tech_ev
        };
        let adj_nan = skeptic.adjudicate("CAND-NAN", &nan_ev);
        assert!(!adj_nan.passed_e2_technical_gate);
        assert!(!adj_nan.passed_5_stage_gate);
    }

    #[test]
    fn test_adjudication_success_passes_all_gates() {
        let skeptic = SkepticAgent::new();

        let valid_ev = CandidateEvidence {
            tool_family_1: "movy_fuzz".into(),
            confidence_1: 0.98,
            tool_family_2: "smt_cvc5_z3".into(),
            confidence_2: 0.95,
            net_extraction_usd: 15420.0,
            is_loop_free: true,
            admin_cap_bypassed: false,
            simulated_or_mock: false,
        };

        let adj = skeptic.adjudicate("CAND-001", &valid_ev);
        assert!(adj.passed_5_stage_gate);
        assert!(adj.passed_7_release_rules);
        assert!(adj.bounty_gate_score >= 0.9346);
        assert!(adj.rejection_reasons.is_empty());
    }

    #[test]
    fn test_adjudication_rejection_low_gate_b_or_low_extraction() {
        let skeptic = SkepticAgent::new();

        // Case 1: Low extraction ($50 <= $100)
        let low_extract = CandidateEvidence {
            tool_family_1: "movy_fuzz".into(),
            confidence_1: 0.98,
            tool_family_2: "smt_cvc5_z3".into(),
            confidence_2: 0.95,
            net_extraction_usd: 50.0,
            is_loop_free: true,
            admin_cap_bypassed: false,
            simulated_or_mock: false,
        };
        let adj1 = skeptic.adjudicate("CAND-002", &low_extract);
        assert!(!adj1.passed_5_stage_gate);
        assert!(adj1.rejection_reasons.iter().any(|r| r.contains("GATE_C_FAIL")));

        // Case 2: Identical tool families
        let same_family = CandidateEvidence {
            tool_family_1: "movy_fuzz".into(),
            confidence_1: 0.98,
            tool_family_2: "movy_fuzz".into(),
            confidence_2: 0.95,
            net_extraction_usd: 500.0,
            is_loop_free: true,
            admin_cap_bypassed: false,
            simulated_or_mock: false,
        };
        let adj2 = skeptic.adjudicate("CAND-003", &same_family);
        assert!(!adj2.passed_5_stage_gate);
        assert!(adj2.rejection_reasons.iter().any(|r| r.contains("GATE_B_FAIL")));
    }
}
