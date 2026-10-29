//! Dual Graph Architecture: Separation of Protocol Graph and Execution Graph.
//!
//! Enforces:
//! - 7 Assertion Statuses: Extracted, Inferred, Hypothesized, Tested, Confirmed, Contradicted, Stale
//! - Provenance on all elements
//! - Incremental package upgrade deltas (setting dependent edges to Stale)

use serde::{Deserialize, Serialize};
use std::collections::HashMap;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum AssertionStatus {
    Extracted,
    Inferred,
    Hypothesized,
    Tested,
    Confirmed,
    Contradicted,
    Stale,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DualGraphNode {
    pub id: String,
    pub label: String,
    pub graph_plane: String, // "PROTOCOL_GRAPH" or "EXECUTION_GRAPH"
    pub assertion_status: AssertionStatus,
    pub source_ref: String,
    pub observed_at: u64,
    pub package_digest: String,
    pub evidence_refs: Vec<String>,
    pub properties: HashMap<String, String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DualGraphEdge {
    pub id: String,
    pub source_id: String,
    pub target_id: String,
    pub relation: String,
    pub assertion_status: AssertionStatus,
    pub created_at: u64,
}

#[derive(Debug, Default, Clone, Serialize, Deserialize)]
pub struct DualGraphState {
    pub protocol_nodes: HashMap<String, DualGraphNode>,
    pub protocol_edges: Vec<DualGraphEdge>,
    pub execution_nodes: HashMap<String, DualGraphNode>,
    pub execution_edges: Vec<DualGraphEdge>,
}

impl DualGraphState {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn add_protocol_node(&mut self, mut node: DualGraphNode) {
        node.graph_plane = "PROTOCOL_GRAPH".to_string();
        self.protocol_nodes.insert(node.id.clone(), node);
    }

    pub fn add_execution_node(&mut self, mut node: DualGraphNode) {
        node.graph_plane = "EXECUTION_GRAPH".to_string();
        self.execution_nodes.insert(node.id.clone(), node);
    }

    pub fn add_protocol_edge(
        &mut self,
        id: impl Into<String>,
        src: impl Into<String>,
        dst: impl Into<String>,
        relation: impl Into<String>,
    ) {
        self.protocol_edges.push(DualGraphEdge {
            id: id.into(),
            source_id: src.into(),
            target_id: dst.into(),
            relation: relation.into(),
            assertion_status: AssertionStatus::Extracted,
            created_at: 0,
        });
    }

    /// Incremental upgrade delta: Sets all dependent edges from the old package to STALE.
    pub fn apply_package_upgrade(&mut self, old_pkg: &str, _new_pkg: &str) -> usize {
        let mut stale_count = 0;
        for edge in &mut self.protocol_edges {
            if edge.source_id.contains(old_pkg) || edge.target_id.contains(old_pkg) {
                edge.assertion_status = AssertionStatus::Stale;
                stale_count += 1;
            }
        }
        stale_count
    }
}
