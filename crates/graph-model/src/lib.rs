//! Dual-Graph Schema: Protocol Graph vs. Execution Graph with Provenance & AssertionStatus.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum AssertionStatus {
    Extracted,
    Inferred,
    Hypothesized,
    Tested,
    Confirmed,
    Contradicted,
    Stale,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum GraphPlane {
    ProtocolGraph,
    ExecutionGraph,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProvenanceMetadata {
    pub source_ref: String,
    pub observed_at: String,
    pub package_digest: String,
    pub tool_version: String,
    pub evidence_refs: Vec<String>,
    pub assertion_status: AssertionStatus,
}
