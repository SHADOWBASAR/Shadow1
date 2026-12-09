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

/// TOKI Bi-temporal interval separating on-chain checkpoint validity from transaction ingestion time.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct BitemporalInterval {
    pub valid_from_cp: u64,
    pub valid_to_cp: Option<u64>,
    pub tx_recorded_ms: u64,
}

/// THF Temporal Hyperedge connecting 2+ protocol/function nodes across a shared causal channel.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct TemporalHyperedge {
    pub hyperedge_id: String,
    pub incident_nodes: Vec<String>,
    pub channel: String,
    pub weight: f64,
    pub bitemporal: BitemporalInterval,
}
