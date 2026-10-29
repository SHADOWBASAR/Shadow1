//! Immutable Execution Evidence Lake & NormalizedExecutionResult Schema.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub enum ExecutionStatus {
    Completed,
    Timeout { elapsed_seconds: f64 },
    Failed { error_message: String },
    Unsupported { feature: String },
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub enum PropertyStatus {
    NoViolationObserved { iterations: u64 },
    ViolationCandidate { counterexample_digest: String },
    ProvedUnderAssumptions { proof_hash: String },
    Disproved { concrete_input: Vec<u8> },
    Inconclusive { reason: String },
}
