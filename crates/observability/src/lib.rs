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
