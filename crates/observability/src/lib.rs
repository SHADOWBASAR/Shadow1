//! OpenTelemetry Tracing, System Reliability Matrix (A_total = 99.69%) & Poisson Yield Telemetry.
use serde::{Deserialize, Serialize};

pub const SYSTEM_TOTAL_AVAILABILITY: f64 = 0.9969;
pub const TOOL_CLUSTER_FAILURE_PROB: f64 = 0.00048;
pub const MONTHLY_HIGH_OR_CRIT_PROB: f64 = 0.8812;
pub const CASCADE_BOUNTY_GIVEN_DEFECT_PROB: f64 = 0.4120;
pub const DEFAULT_MIN_HANDOFF_IG_PER_SEC: f64 = 1e-4;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TelemetrySpan {
    pub trace_id: String,
    pub component: String,
    pub latency_ms: f64,
    pub tokens_consumed: u32,
    pub success: bool,
}

/// W3C Trace-Context Inter-Framework Handoff Span measuring Information Gain per CPU Second (`IG/s`, `PKG-51`).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct FrameworkHandoffSpan {
    pub trace_id: String,
    pub span_id: String,
    pub parent_span_id: Option<String>,
    pub source_framework: String,
    pub target_framework: String,
    pub generation_id: u64,
    pub move_package_digest: String,
    pub prior_entropy_bits: f64,
    pub posterior_entropy_bits: f64,
    pub kl_divergence_bits: f64,
    pub cpu_seconds: f64,
}

impl FrameworkHandoffSpan {
    pub fn compute_ig_per_sec(&self) -> f64 {
        let ig = if self.kl_divergence_bits.is_finite() && self.kl_divergence_bits > 0.0 {
            self.kl_divergence_bits
        } else {
            (self.prior_entropy_bits - self.posterior_entropy_bits).max(0.0)
        };
        let denom = self.cpu_seconds.max(1e-3);
        if ig.is_finite() { ig / denom } else { 0.0 }
    }

    pub fn should_early_abort(&self, min_cpu_sec: f64, min_ig_per_sec: f64) -> bool {
        self.cpu_seconds >= min_cpu_sec && self.compute_ig_per_sec() < min_ig_per_sec
    }

    pub fn is_early_abort_ig_threshold(&self, min_cpu_sec: f64) -> bool {
        self.should_early_abort(min_cpu_sec, DEFAULT_MIN_HANDOFF_IG_PER_SEC)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn handoff_span_early_abort_triggers_below_1e4_ig_per_sec() {
        let low_ig = FrameworkHandoffSpan {
            trace_id: "t1".to_string(),
            span_id: "s1".to_string(),
            parent_span_id: None,
            source_framework: "Movy_Fuzzer".to_string(),
            target_framework: "Z3_cvc5_SMT".to_string(),
            generation_id: 1,
            move_package_digest: "0x1".to_string(),
            prior_entropy_bits: 8.0,
            posterior_entropy_bits: 8.0,
            kl_divergence_bits: 1e-5,
            cpu_seconds: 2.0,
        };
        assert!(low_ig.is_early_abort_ig_threshold(1.0));

        let high_ig = FrameworkHandoffSpan {
            kl_divergence_bits: 0.5,
            ..low_ig
        };
        assert!(!high_ig.is_early_abort_ig_threshold(1.0));
    }
}
