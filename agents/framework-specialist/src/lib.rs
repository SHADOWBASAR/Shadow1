//! Framework Specialist Agent Module: Tool-Logic Telemetry Inspector & Counterexample Translator.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FrameworkDiagnostic {
    pub tool_name: String,
    pub logic_valid: bool,
    pub diagnostic_summary: String,
    pub recommended_harness_repair: Option<String>,
}
