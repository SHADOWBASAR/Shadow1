//! Zero-Latency Bit-Vector Graph Projection for Capability & Shared-Object Reachability (0 LLM Tokens).
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BitVectorProjection {
    pub node_count: usize,
    pub edge_count: usize,
    pub adjacency_bits: Vec<u64>,
}

impl BitVectorProjection {
    pub fn new(node_count: usize) -> Self {
        let words = (node_count * node_count + 63) / 64;
        Self {
            node_count,
            edge_count: 0,
            adjacency_bits: vec![0; words],
        }
    }
}
