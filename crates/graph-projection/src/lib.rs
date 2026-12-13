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

/// Error returned by Woodbury / Sherman-Morrison rank-1 inverse updates.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum WoodburyError {
    DimensionMismatch,
    NonFiniteInput,
    SingularUpdate,
}

/// Computes `(B + u * v^T)^(-1)` from `inv = B^(-1)` (row-major `n x n`) via Sherman-Morrison.
///
/// Fails closed if dimensions mismatch, any input is non-finite, or `|1 + v^T * inv * u| <= tol`.
pub fn woodbury_rank1_inverse_update(
    inv: &[f64],
    n: usize,
    u: &[f64],
    v: &[f64],
    tol: f64,
) -> Result<Vec<f64>, WoodburyError> {
    if n == 0 || inv.len() != n * n || u.len() != n || v.len() != n {
        return Err(WoodburyError::DimensionMismatch);
    }
    if !tol.is_finite()
        || tol < 0.0
        || inv.iter().any(|x| !x.is_finite())
        || u.iter().any(|x| !x.is_finite())
        || v.iter().any(|x| !x.is_finite())
    {
        return Err(WoodburyError::NonFiniteInput);
    }

    // z = inv * u
    let mut z = vec![0.0; n];
    for i in 0..n {
        let row = &inv[i * n..(i + 1) * n];
        let mut acc = 0.0;
        for j in 0..n {
            acc += row[j] * u[j];
        }
        if !acc.is_finite() {
            return Err(WoodburyError::NonFiniteInput);
        }
        z[i] = acc;
    }

    // w = v^T * inv
    let mut w = vec![0.0; n];
    for j in 0..n {
        let mut acc = 0.0;
        for i in 0..n {
            acc += v[i] * inv[i * n + j];
        }
        if !acc.is_finite() {
            return Err(WoodburyError::NonFiniteInput);
        }
        w[j] = acc;
    }

    // denom = 1 + v^T * inv * u = 1 + v^T * z
    let mut v_dot_z = 0.0;
    for i in 0..n {
        v_dot_z += v[i] * z[i];
    }
    let denom = 1.0 + v_dot_z;
    if !denom.is_finite() || denom.abs() <= tol {
        return Err(WoodburyError::SingularUpdate);
    }

    let mut updated = Vec::with_capacity(n * n);
    for i in 0..n {
        let zi = z[i];
        for j in 0..n {
            let val = inv[i * n + j] - (zi * w[j]) / denom;
            if !val.is_finite() {
                return Err(WoodburyError::NonFiniteInput);
            }
            updated.push(val);
        }
    }
    Ok(updated)
}

/// Computes `(I - (A + u * v^T))^(-1)` from `resolvent = (I - A)^(-1)` (row-major `n x n`).
pub fn woodbury_rank1_leontief_update(
    resolvent: &[f64],
    n: usize,
    u: &[f64],
    v: &[f64],
    tol: f64,
) -> Result<Vec<f64>, WoodburyError> {
    if u.iter().any(|x| !x.is_finite()) {
        return Err(WoodburyError::NonFiniteInput);
    }
    let neg_u: Vec<f64> = u.iter().map(|&x| -x).collect();
    woodbury_rank1_inverse_update(resolvent, n, &neg_u, v, tol)
}

/// Error returned by Max-Plus `(max, +)` tropical critical-path computation.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum MaxPlusError {
    InvalidNode,
    NonFiniteWeight,
    CycleDetected,
    Unreachable,
}

/// Result of a Max-Plus `(max, +)` tropical critical-path query.
#[derive(Debug, Clone, PartialEq)]
pub struct MaxPlusResult {
    pub critical_length: f64,
    pub path: Vec<usize>,
}

/// Computes the longest (critical) path from `source` to `target` in the `(max, +)` tropical semiring.
///
/// Fails closed on out-of-bounds nodes, non-finite edge weights, cycles, or unreachable targets.
pub fn max_plus_critical_path(
    node_count: usize,
    edges: &[(usize, usize, f64)],
    source: usize,
    target: usize,
) -> Result<MaxPlusResult, MaxPlusError> {
    if node_count == 0 || source >= node_count || target >= node_count {
        return Err(MaxPlusError::InvalidNode);
    }

    let mut adj: Vec<Vec<(usize, f64)>> = vec![Vec::new(); node_count];
    let mut indegree = vec![0usize; node_count];
    for &(src, dst, weight) in edges {
        if src >= node_count || dst >= node_count {
            return Err(MaxPlusError::InvalidNode);
        }
        if !weight.is_finite() {
            return Err(MaxPlusError::NonFiniteWeight);
        }
        adj[src].push((dst, weight));
        indegree[dst] += 1;
    }

    // Kahn's topological sort for DAG verification.
    let mut queue = std::collections::VecDeque::new();
    for (node, &deg) in indegree.iter().enumerate() {
        if deg == 0 {
            queue.push_back(node);
        }
    }
    let mut topo = Vec::with_capacity(node_count);
    while let Some(u) = queue.pop_front() {
        topo.push(u);
        for &(v, _) in &adj[u] {
            indegree[v] -= 1;
            if indegree[v] == 0 {
                queue.push_back(v);
            }
        }
    }
    if topo.len() != node_count {
        return Err(MaxPlusError::CycleDetected);
    }

    let mut dist = vec![f64::NEG_INFINITY; node_count];
    let mut parent = vec![None; node_count];
    dist[source] = 0.0;

    for &u in &topo {
        if !dist[u].is_finite() {
            continue;
        }
        for &(v, w) in &adj[u] {
            let cand = dist[u] + w;
            if !cand.is_finite() {
                return Err(MaxPlusError::NonFiniteWeight);
            }
            if cand > dist[v] {
                dist[v] = cand;
                parent[v] = Some(u);
            }
        }
    }

    if !dist[target].is_finite() {
        return Err(MaxPlusError::Unreachable);
    }

    let mut path = Vec::new();
    let mut cur = Some(target);
    while let Some(node) = cur {
        path.push(node);
        if node == source {
            break;
        }
        cur = parent[node];
    }
    path.reverse();

    Ok(MaxPlusResult {
        critical_length: dist[target],
        path,
    })
}

#[cfg(test)]
mod tests {
    use super::{
        max_plus_critical_path, woodbury_rank1_inverse_update, woodbury_rank1_leontief_update,
        BitVectorProjection, MaxPlusError, WoodburyError,
    };

    #[test]
    fn allocates_zeroed_words_for_adjacency_matrix() {
        for (nodes, expected_words) in [(0, 0), (1, 1), (8, 1), (9, 2), (16, 4), (17, 5)] {
            let projection = BitVectorProjection::new(nodes);
            assert_eq!(projection.node_count, nodes);
            assert_eq!(projection.edge_count, 0);
            assert_eq!(projection.adjacency_bits, vec![0; expected_words]);
        }
    }

    #[test]
    fn woodbury_rank1_inverse_matches_direct_inverse() {
        // B = [[2.0, 1.0], [0.5, 3.0]], det = 5.5
        // B^(-1) = [[3.0/5.5, -1.0/5.5], [-0.5/5.5, 2.0/5.5]]
        let b = [2.0, 1.0, 0.5, 3.0];
        let b_inv = [3.0 / 5.5, -1.0 / 5.5, -0.5 / 5.5, 2.0 / 5.5];
        let u = [0.4, -0.2];
        let v = [0.5, 1.5];

        let updated_inv =
            woodbury_rank1_inverse_update(&b_inv, 2, &u, &v, 1e-12).expect("valid update");

        // Verify (B + u*v^T) * updated_inv == I_2
        let b_prime = [
            b[0] + u[0] * v[0],
            b[1] + u[0] * v[1],
            b[2] + u[1] * v[0],
            b[3] + u[1] * v[1],
        ];
        for i in 0..2 {
            for j in 0..2 {
                let prod = b_prime[i * 2] * updated_inv[j] + b_prime[i * 2 + 1] * updated_inv[2 + j];
                let expected = if i == j { 1.0 } else { 0.0 };
                assert!((prod - expected).abs() < 1e-12, "mismatch at ({i},{j}): {prod}");
            }
        }
    }

    #[test]
    fn woodbury_rank1_leontief_matches_direct_resolvent() {
        // A = [[0.1, 0.2], [0.0, 0.25]], I - A = [[0.9, -0.2], [0.0, 0.75]]
        // (I - A)^(-1) = [[1/0.9, 0.2/(0.9*0.75)], [0.0, 1/0.75]]
        let a = [0.1, 0.2, 0.0, 0.25];
        let resolvent = [1.0 / 0.9, 0.2 / (0.9 * 0.75), 0.0, 1.0 / 0.75];
        let u = [0.05, 0.1];
        let v = [0.3, 0.2];

        let updated =
            woodbury_rank1_leontief_update(&resolvent, 2, &u, &v, 1e-12).expect("valid leontief");

        let i_minus_a_prime = [
            1.0 - (a[0] + u[0] * v[0]),
            -(a[1] + u[0] * v[1]),
            -(a[2] + u[1] * v[0]),
            1.0 - (a[3] + u[1] * v[1]),
        ];
        for i in 0..2 {
            for j in 0..2 {
                let prod = i_minus_a_prime[i * 2] * updated[j]
                    + i_minus_a_prime[i * 2 + 1] * updated[2 + j];
                let expected = if i == j { 1.0 } else { 0.0 };
                assert!((prod - expected).abs() < 1e-12, "leontief mismatch at ({i},{j}): {prod}");
            }
        }
    }

    #[test]
    fn woodbury_guards_dimension_nonfinite_and_singular() {
        assert_eq!(
            woodbury_rank1_inverse_update(&[], 0, &[], &[], 1e-12),
            Err(WoodburyError::DimensionMismatch)
        );
        assert_eq!(
            woodbury_rank1_inverse_update(&[1.0, 0.0, 0.0, 1.0], 2, &[1.0], &[1.0, 0.0], 1e-12),
            Err(WoodburyError::DimensionMismatch)
        );
        assert_eq!(
            woodbury_rank1_inverse_update(
                &[1.0, 0.0, 0.0, 1.0],
                2,
                &[f64::NAN, 0.0],
                &[1.0, 0.0],
                1e-12
            ),
            Err(WoodburyError::NonFiniteInput)
        );
        // Singular update: B = I_2, u = [-1, 0], v = [1, 0] => 1 + v^T I u = 0
        assert_eq!(
            woodbury_rank1_inverse_update(
                &[1.0, 0.0, 0.0, 1.0],
                2,
                &[-1.0, 0.0],
                &[1.0, 0.0],
                1e-12
            ),
            Err(WoodburyError::SingularUpdate)
        );
    }

    #[test]
    fn max_plus_critical_path_finds_exact_longest_path() {
        // DAG: 0 -> 1 (2.0), 0 -> 2 (1.0), 1 -> 3 (3.0), 2 -> 3 (5.0), 3 -> 4 (1.5), 1 -> 4 (4.0)
        // Paths 0..4:
        // 0->1->4: 6.0
        // 0->1->3->4: 6.5
        // 0->2->3->4: 7.5 (critical)
        let edges = vec![
            (0, 1, 2.0),
            (0, 2, 1.0),
            (1, 3, 3.0),
            (2, 3, 5.0),
            (3, 4, 1.5),
            (1, 4, 4.0),
        ];
        let res = max_plus_critical_path(5, &edges, 0, 4).expect("valid DAG");
        assert!((res.critical_length - 7.5).abs() < 1e-12);
        assert_eq!(res.path, vec![0, 2, 3, 4]);

        let trivial = max_plus_critical_path(5, &edges, 2, 2).expect("self path");
        assert_eq!(trivial.critical_length, 0.0);
        assert_eq!(trivial.path, vec![2]);
    }

    #[test]
    fn max_plus_guards_cycle_unreachable_and_invalid_inputs() {
        assert_eq!(
            max_plus_critical_path(0, &[], 0, 0),
            Err(MaxPlusError::InvalidNode)
        );
        assert_eq!(
            max_plus_critical_path(2, &[(0, 1, f64::INFINITY)], 0, 1),
            Err(MaxPlusError::NonFiniteWeight)
        );
        assert_eq!(
            max_plus_critical_path(3, &[(0, 1, 1.0), (1, 2, 1.0), (2, 0, 1.0)], 0, 2),
            Err(MaxPlusError::CycleDetected)
        );
        assert_eq!(
            max_plus_critical_path(3, &[(0, 1, 1.0)], 0, 2),
            Err(MaxPlusError::Unreachable)
        );
    }
}
