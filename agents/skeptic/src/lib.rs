//! Adversarial Skeptic Agent Module: 5-Stage Gate & Dual-Solver-Family Falsifier.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SkepticAdjudication {
    pub candidate_id: String,
    pub passed_5_stage_gate: bool,
    pub passed_7_release_rules: bool,
    pub bounty_gate_score: f64,
    pub rejection_reasons: Vec<String>,
}
