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
        let words = (node_count * node_count).div_ceil(64);
        Self {
            node_count,
            edge_count: 0,
            adjacency_bits: vec![0; words],
        }
    }
}

#[cfg(test)]
mod tests {
    use super::BitVectorProjection;

    #[test]
    fn allocates_zeroed_words_for_adjacency_matrix() {
        for (nodes, expected_words) in [(0, 0), (1, 1), (8, 1), (9, 2), (16, 4), (17, 5)] {
            let projection = BitVectorProjection::new(nodes);
            assert_eq!(projection.node_count, nodes);
            assert_eq!(projection.edge_count, 0);
            assert_eq!(projection.adjacency_bits, vec![0; expected_words]);
        }
    }
}
