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
            for (v, visited_slot) in visited.iter_mut().enumerate() {
                if !*visited_slot && self.has_edge(u, v) {
                    if v == dst {
                        return true;
                    }
                    *visited_slot = true;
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
        for (r, out_slot) in out.iter_mut().enumerate() {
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
            *out_slot = acc;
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
            && !self
                .doc_package_key
                .eq_ignore_ascii_case(&self.move_package_digest)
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

/// Error returned by the Eisenberg-Noe clearing vector solver (Operator 2).
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum EisenbergNoeError {
    DimensionMismatch,
    InvalidInput,
}

/// Result of an Eisenberg-Noe systemic clearing vector computation.
#[derive(Debug, Clone, PartialEq)]
pub struct EisenbergNoeResult {
    pub clearing_vector: Vec<f64>,
    pub shortfalls: Vec<f64>,
    pub iterations: usize,
    pub converged: bool,
}

/// Computes the greatest Eisenberg-Noe clearing vector `p*` in `[0, liabilities]`
/// via monotone Tarski fixed-point iteration:
/// `p_i <- min(liabilities[i], external_assets[i] + sum_j pi[j, i] * p_j)`.
pub fn eisenberg_noe_clearing_vector(
    n: usize,
    pi: &[f64],
    external_assets: &[f64],
    liabilities: &[f64],
    tol: f64,
    max_iters: usize,
) -> Result<EisenbergNoeResult, EisenbergNoeError> {
    if n == 0 || pi.len() != n * n || external_assets.len() != n || liabilities.len() != n {
        return Err(EisenbergNoeError::DimensionMismatch);
    }
    if !tol.is_finite()
        || tol <= 0.0
        || max_iters == 0
        || pi.iter().any(|&x| !x.is_finite() || x < 0.0)
        || external_assets.iter().any(|&x| !x.is_finite() || x < 0.0)
        || liabilities.iter().any(|&x| !x.is_finite() || x < 0.0)
    {
        return Err(EisenbergNoeError::InvalidInput);
    }
    for i in 0..n {
        let row_sum: f64 = pi[i * n..(i + 1) * n].iter().sum();
        if !row_sum.is_finite() || row_sum > 1.0 + 1e-9 {
            return Err(EisenbergNoeError::InvalidInput);
        }
    }

    let mut p = liabilities.to_vec();
    let mut next_p = vec![0.0; n];
    let mut converged = false;
    let mut iterations = 0;

    for iter in 1..=max_iters {
        iterations = iter;
        let mut max_diff = 0.0f64;
        for i in 0..n {
            let mut inflow = external_assets[i];
            for j in 0..n {
                inflow += pi[j * n + i] * p[j];
            }
            let val = inflow.min(liabilities[i]).max(0.0);
            let diff = (val - p[i]).abs();
            if diff > max_diff {
                max_diff = diff;
            }
            next_p[i] = val;
        }
        p.copy_from_slice(&next_p);
        if max_diff <= tol {
            converged = true;
            break;
        }
    }

    let shortfalls = liabilities
        .iter()
        .zip(p.iter())
        .map(|(&l, &pv)| (l - pv).max(0.0))
        .collect();

    Ok(EisenbergNoeResult {
        clearing_vector: p,
        shortfalls,
        iterations,
        converged,
    })
}

/// Error returned by the Supra-DIIM operator (Operator 3).
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum SupraDiimError {
    DimensionMismatch,
    InvalidInput,
}

/// Result of a Supra-DIIM discrete-time inoperability evolution.
#[derive(Debug, Clone, PartialEq)]
pub struct SupraDiimResult {
    pub state: Vec<f64>,
    pub steps_executed: usize,
    pub converged: bool,
}

/// Evolves the Supra-DIIM state `q_{t+1} = q_t + K * (A * q_t + c - q_t)`
/// for up to `steps` iterations or until `max |q_{t+1} - q_t| <= tol`.
pub fn supra_diim_solve(
    a: &CsrMatrixF64,
    k: &[f64],
    c: &[f64],
    q0: &[f64],
    steps: usize,
    tol: f64,
) -> Result<SupraDiimResult, SupraDiimError> {
    let n = a.nrows;
    if n == 0 || a.ncols != n || k.len() != n || c.len() != n || q0.len() != n {
        return Err(SupraDiimError::DimensionMismatch);
    }
    if !tol.is_finite()
        || tol < 0.0
        || a.data.iter().any(|&x| !x.is_finite())
        || k.iter().any(|&x| !x.is_finite() || x < 0.0 || x > 1.0)
        || c.iter().any(|&x| !x.is_finite())
        || q0.iter().any(|&x| !x.is_finite())
    {
        return Err(SupraDiimError::InvalidInput);
    }

    let mut q = q0.to_vec();
    let mut converged = false;
    let mut steps_executed = 0;

    for step in 1..=steps {
        steps_executed = step;
        let aq = a.matvec(&q);
        let mut max_diff = 0.0f64;
        for i in 0..n {
            let next_val = q[i] + k[i] * (aq[i] + c[i] - q[i]);
            if !next_val.is_finite() {
                return Err(SupraDiimError::InvalidInput);
            }
            let diff = (next_val - q[i]).abs();
            if diff > max_diff {
                max_diff = diff;
            }
            q[i] = next_val;
        }
        if max_diff <= tol {
            converged = true;
            break;
        }
    }

    Ok(SupraDiimResult {
        state: q,
        steps_executed,
        converged,
    })
}

#[cfg(test)]
mod tests {
    use super::{
        eisenberg_noe_clearing_vector, max_plus_critical_path, supra_diim_solve,
        woodbury_rank1_inverse_update, woodbury_rank1_leontief_update, BitVectorProjection,
        CsrMatrixF64, EisenbergNoeError, MaxPlusError, SupraDiimError, WoodburyError,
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
                let prod =
                    b_prime[i * 2] * updated_inv[j] + b_prime[i * 2 + 1] * updated_inv[2 + j];
                let expected = if i == j { 1.0 } else { 0.0 };
                assert!(
                    (prod - expected).abs() < 1e-12,
                    "mismatch at ({i},{j}): {prod}"
                );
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
                assert!(
                    (prod - expected).abs() < 1e-12,
                    "leontief mismatch at ({i},{j}): {prod}"
                );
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

    #[test]
    fn eisenberg_noe_clearing_vector_converges_to_exact_fixed_point() {
        // 2-node network: node 0 owes 100% of its 10.0 liability to node 1;
        // node 1 owes 50% of its 10.0 liability to node 0 (50% external).
        // External assets: e = [2.0, 1.0].
        // Fixed point: p0 = min(10, 2 + 0.5 * p1), p1 = min(10, 1 + 1.0 * p0)
        // => p0 = 2 + 0.5*(1 + p0) => 0.5*p0 = 2.5 => p0 = 5.0, p1 = 6.0.
        let pi = [0.0, 1.0, 0.5, 0.0];
        let ext = [2.0, 1.0];
        let liab = [10.0, 10.0];

        let res =
            eisenberg_noe_clearing_vector(2, &pi, &ext, &liab, 1e-12, 500).expect("valid clearing");
        assert!(res.converged);
        assert!((res.clearing_vector[0] - 5.0).abs() < 1e-9);
        assert!((res.clearing_vector[1] - 6.0).abs() < 1e-9);
        assert!((res.shortfalls[0] - 5.0).abs() < 1e-9);
        assert!((res.shortfalls[1] - 4.0).abs() < 1e-9);
    }

    #[test]
    fn eisenberg_noe_guards_invalid_inputs() {
        assert_eq!(
            eisenberg_noe_clearing_vector(0, &[], &[], &[], 1e-9, 10),
            Err(EisenbergNoeError::DimensionMismatch)
        );
        // Row sum > 1.0
        assert_eq!(
            eisenberg_noe_clearing_vector(
                2,
                &[0.6, 0.6, 0.0, 0.0],
                &[1.0, 1.0],
                &[5.0, 5.0],
                1e-9,
                10
            ),
            Err(EisenbergNoeError::InvalidInput)
        );
        // Negative external asset
        assert_eq!(
            eisenberg_noe_clearing_vector(
                2,
                &[0.0, 1.0, 0.0, 0.0],
                &[-1.0, 1.0],
                &[5.0, 5.0],
                1e-9,
                10
            ),
            Err(EisenbergNoeError::InvalidInput)
        );
    }

    #[test]
    fn supra_diim_converges_to_leontief_steady_state() {
        // A = [[0.0, 0.2], [0.1, 0.0]], c = [0.5, 0.2], k = [0.5, 0.5]
        // Steady state: q* = (I - A)^(-1) * c
        // q0* = 0.5 + 0.2*q1*, q1* = 0.2 + 0.1*q0*
        // => q0* = 0.5 + 0.04 + 0.02*q0* => 0.98*q0* = 0.54 => q0* = 0.54/0.98
        let a = CsrMatrixF64 {
            nrows: 2,
            ncols: 2,
            indptr: vec![0, 1, 2],
            indices: vec![1, 0],
            data: vec![0.2, 0.1],
        };
        let k = [0.5, 0.5];
        let c = [0.5, 0.2];
        let q0 = [0.0, 0.0];

        let res = supra_diim_solve(&a, &k, &c, &q0, 500, 1e-12).expect("valid supra-diim");
        assert!(res.converged);
        let expected_q0 = 0.54 / 0.98;
        let expected_q1 = 0.2 + 0.1 * expected_q0;
        assert!((res.state[0] - expected_q0).abs() < 1e-9);
        assert!((res.state[1] - expected_q1).abs() < 1e-9);
    }

    #[test]
    fn supra_diim_guards_invalid_inputs() {
        let a = CsrMatrixF64 {
            nrows: 2,
            ncols: 2,
            indptr: vec![0, 0, 0],
            indices: vec![],
            data: vec![],
        };
        assert_eq!(
            supra_diim_solve(&a, &[0.5], &[0.1, 0.1], &[0.0, 0.0], 10, 1e-9),
            Err(SupraDiimError::DimensionMismatch)
        );
        assert_eq!(
            supra_diim_solve(&a, &[1.5, 0.5], &[0.1, 0.1], &[0.0, 0.0], 10, 1e-9),
            Err(SupraDiimError::InvalidInput)
        );
    }
}
