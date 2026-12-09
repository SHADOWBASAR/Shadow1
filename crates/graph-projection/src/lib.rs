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

    pub fn set_edge(&mut self, src: usize, dst: usize) -> bool {
        if src >= self.node_count || dst >= self.node_count {
            return false;
        }
        let bit_idx = src * self.node_count + dst;
        let word = bit_idx / 64;
        let mask = 1u64 << (bit_idx % 64);
        if (self.adjacency_bits[word] & mask) == 0 {
            self.adjacency_bits[word] |= mask;
            self.edge_count += 1;
        }
        true
    }

    pub fn has_edge(&self, src: usize, dst: usize) -> bool {
        if src >= self.node_count || dst >= self.node_count {
            return false;
        }
        let bit_idx = src * self.node_count + dst;
        (self.adjacency_bits[bit_idx / 64] & (1u64 << (bit_idx % 64))) != 0
    }

    pub fn is_reachable(&self, src: usize, dst: usize) -> bool {
        if src >= self.node_count || dst >= self.node_count {
            return false;
        }
        if src == dst {
            return true;
        }
        let mut visited = vec![false; self.node_count];
        let mut queue = std::collections::VecDeque::new();
        visited[src] = true;
        queue.push_back(src);
        while let Some(u) = queue.pop_front() {
            for v in 0..self.node_count {
                if !visited[v] && self.has_edge(u, v) {
                    if v == dst {
                        return true;
                    }
                    visited[v] = true;
                    queue.push_back(v);
                }
            }
        }
        false
    }
}

/// Compressed Sparse Row (CSR) matrix with `A[target, source]` orientation for Sparse-Leontief & Supra-DIIM.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct CsrMatrixF64 {
    pub nrows: usize,
    pub ncols: usize,
    pub indptr: Vec<usize>,
    pub indices: Vec<usize>,
    pub data: Vec<f64>,
}

impl CsrMatrixF64 {
    pub fn matvec(&self, x: &[f64]) -> Vec<f64> {
        let mut out = vec![0.0; self.nrows];
        for r in 0..self.nrows {
            let start = self.indptr.get(r).copied().unwrap_or(0);
            let end = self.indptr.get(r + 1).copied().unwrap_or(start);
            let mut acc = 0.0;
            for idx in start..end {
                if let (Some(&c), Some(&val)) = (self.indices.get(idx), self.data.get(idx)) {
                    if let Some(&xv) = x.get(c) {
                        acc += val * xv;
                    }
                }
            }
            out[r] = acc;
        }
        out
    }
}

/// Validated Leontief + Quality Atlas prior snapshot row enforcing the 5 Fail-Closed Numerical Guards.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct LeontiefPriorSnapshot {
    pub doc_package_key: String,
    pub move_package_digest: String,
    pub module_fn: String,
    pub stage_effort_x: f64,
    pub adjoint_y: f64,
    pub bounded_e1_prior: f64,
    pub spectral_radius_hat: f64,
    pub kappa_cond: f64,
    pub truncated: bool,
}

impl LeontiefPriorSnapshot {
    pub fn passes_five_guards(&self) -> bool {
        !self.doc_package_key.is_empty()
            && !self.move_package_digest.is_empty()
            && !self.doc_package_key.eq_ignore_ascii_case(&self.move_package_digest)
            && self.spectral_radius_hat.is_finite()
            && self.spectral_radius_hat >= 0.0
            && self.spectral_radius_hat < 1.0 - 1e-10
            && self.kappa_cond.is_finite()
            && self.kappa_cond > 0.0
            && self.kappa_cond <= 1e12
            && self.stage_effort_x.is_finite()
            && self.stage_effort_x >= -1e-9
            && self.adjoint_y.is_finite()
            && self.adjoint_y >= -1e-9
            && self.bounded_e1_prior.is_finite()
            && (0.0..=0.20).contains(&self.bounded_e1_prior)
            && !self.truncated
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
