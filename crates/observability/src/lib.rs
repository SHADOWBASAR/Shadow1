//! OpenTelemetry Tracing, System Reliability Matrix (A_total = 99.69%) & Poisson Yield Telemetry.
use serde::{Deserialize, Serialize};

pub const SYSTEM_TOTAL_AVAILABILITY: f64 = 0.9969;
pub const TOOL_CLUSTER_FAILURE_PROB: f64 = 0.00048;
pub const MONTHLY_HIGH_OR_CRIT_PROB: f64 = 0.8812;
pub const CASCADE_BOUNTY_GIVEN_DEFECT_PROB: f64 = 0.4120;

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
}
