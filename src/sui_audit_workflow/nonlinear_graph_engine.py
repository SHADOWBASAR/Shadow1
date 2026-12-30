"""Project SHADOW — Non-Linear Graph Engine & Multi-Protocol Insolvency Propagation.

Models non-linear causal feedback loops and systemic insolvency cascading across:
- Cetus CLMM
- Scallop Money Market
- Suilend Lending Market
- NAVI Prime Lending
- DeepBook v3 CLOB Margin
"""

from __future__ import annotations

from collections import deque
import hashlib
import json
import math
import os
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple


def _check_norm_consistent_residuals(residual: Any, rhs: Any, tol: float = 1e-9) -> Tuple[float, float]:
    """Verify norm-consistent relative residuals in both L1 and L-inf norms."""
    import numpy as np

    r_l1 = float(np.linalg.norm(residual, ord=1))
    d_l1 = max(float(np.linalg.norm(rhs, ord=1)), 1.0)
    rel_l1 = r_l1 / d_l1

    r_linf = float(np.linalg.norm(residual, ord=np.inf)) if residual.size else 0.0
    d_linf = max(float(np.linalg.norm(rhs, ord=np.inf)) if rhs.size else 0.0, 1.0)
    rel_linf = r_linf / d_linf

    if not (math.isfinite(rel_l1) and math.isfinite(rel_linf)):
        raise ValueError("Non-finite residual in Leontief solver")
    if rel_l1 > tol or rel_linf > tol:
        raise ValueError(
            f"Leontief residual exceeded tolerance {tol}: rel_l1={rel_l1:.3e}, rel_linf={rel_linf:.3e}"
        )
    return rel_l1, rel_linf


def analyze_synthetic_dependency_amplification(
    adjacency_matrix,
    node_labels,
    max_hops=3,
    *,
    orientation: str = "row_to_col",
):
    """List bounded multi-hop walks and Leontief multiplier (I - A)^-1.

    By default ``orientation="row_to_col"`` preserves legacy synthetic row i -> col j inputs.
    Pass ``orientation="target_from_source"`` to enforce canonical A[target, source] inputs.
    """
    import numpy as np

    if orientation not in ("row_to_col", "target_from_source"):
        raise ValueError(f"unsupported orientation: {orientation!r}")
    labels = list(node_labels)
    a = np.asarray(adjacency_matrix)
    if (not labels or isinstance(node_labels, (str, bytes)) or
            any(not isinstance(s, str) or not s.strip() for s in labels) or
            len(set(labels)) != len(labels) or a.shape != (len(labels), len(labels))):
        raise ValueError("expected square matrix and unique nonempty labels")
    if a.dtype.kind not in 'iuf' or not np.isfinite(a).all() or (a < 0).any():
        raise ValueError("weights must be finite non-negative real numbers")
    if type(max_hops) is not int or not 1 <= max_hops <= 16:
        raise ValueError("max_hops must be in 1..16")
    a = a.astype(float)
    a_work = a.T if orientation == "target_from_source" else a
    system = np.eye(len(labels)) - a
    radius = float(max(abs(np.linalg.eigvals(a))))
    if not math.isfinite(radius) or radius >= 1.0 - 1e-10:
        raise ValueError("spectral radius must be < 1 - 1e-10")
    condition = float(np.linalg.cond(system))
    if not math.isfinite(condition) or condition > 1e12:
        raise ValueError("ill-conditioned dependency system")
    cond_warn_e1 = bool(condition > 1e6)
    inverse = np.linalg.inv(system)
    if not np.isfinite(inverse).all() or float(np.min(inverse)) < -1e-9:
        raise ValueError("non-finite or negative Leontief inverse")
    _check_norm_consistent_residuals(system @ inverse - np.eye(len(labels)), np.eye(len(labels)))
    edges = [np.flatnonzero(row) for row in a_work]
    paths = []

    def walk(i, path, weight):
        if len(path) - 1 >= max_hops:
            return
        for j in edges[i]:
            extended = path + [labels[j]]
            product = weight * float(a_work[i, j])
            if len(extended) >= 3:
                if len(paths) >= 10000:
                    raise ValueError("synthetic walk budget exceeded")
                paths.append({"nodes": extended, "weight": product})
            walk(j, extended, product)

    for i, label in enumerate(labels):
        walk(i, [label], 1.0)
    return {"node_labels": labels, "leontief_matrix": inverse.tolist(),
            "spectral_radius": radius, "condition_number": condition,
            "cond_warn_e1": cond_warn_e1,
            "orientation": orientation, "paths": paths}


@dataclass(frozen=True)
class SparseCsrMatrix:
    """Pure-NumPy Compressed Sparse Row matrix for zero-dependency Sparse-Leontief & THF."""

    shape: Tuple[int, int]
    indptr: Any
    indices: Any
    data: Any

    @classmethod
    def from_coo(
        cls,
        shape: Tuple[int, int],
        rows: Sequence[int],
        cols: Sequence[int],
        values: Sequence[float],
        *,
        duplicate: str = "sum",
        allow_negative: bool = False,
    ) -> "SparseCsrMatrix":
        import numpy as np

        if duplicate not in ("sum", "max"):
            raise ValueError("duplicate must be 'sum' or 'max'")
        n_rows, n_cols = int(shape[0]), int(shape[1])
        r = np.asarray(rows, dtype=np.int64)
        c = np.asarray(cols, dtype=np.int64)
        v = np.asarray(values, dtype=np.float64)
        if r.shape != c.shape or r.shape != v.shape:
            raise ValueError("COO arrays must have identical length")
        if r.size and (np.any(r < 0) or np.any(r >= n_rows) or np.any(c < 0) or np.any(c >= n_cols)):
            raise ValueError("COO index out of bounds")
        if not np.all(np.isfinite(v)):
            raise ValueError("CSR values must be finite")
        if not allow_negative and np.any(v < 0.0):
            raise ValueError("CSR values must be finite and non-negative")

        if r.size == 0:
            return cls((n_rows, n_cols), np.zeros(n_rows + 1, dtype=np.int64), np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.float64))

        order = np.lexsort((c, r))
        r_s, c_s, v_s = r[order], c[order], v[order]
        same_mask = np.ones(r_s.size, dtype=bool)
        if r_s.size > 1:
            same_mask[1:] = (r_s[1:] != r_s[:-1]) | (c_s[1:] != c_s[:-1])
        uniq_idx = np.flatnonzero(same_mask)
        if duplicate == "max":
            merged_v = np.maximum.reduceat(v_s, uniq_idx)
        else:
            merged_v = np.add.reduceat(v_s, uniq_idx)
        uniq_r = r_s[uniq_idx]
        uniq_c = c_s[uniq_idx]
        counts = np.bincount(uniq_r, minlength=n_rows)
        indptr = np.zeros(n_rows + 1, dtype=np.int64)
        np.cumsum(counts, out=indptr[1:])
        return cls((n_rows, n_cols), indptr, uniq_c.astype(np.int64), merged_v.astype(np.float64))

    def matvec(self, x: Any) -> Any:
        import numpy as np

        x_arr = np.asarray(x, dtype=np.float64)
        if x_arr.shape != (self.shape[1],):
            raise ValueError(f"Expected vector shape {(self.shape[1],)}, got {x_arr.shape}")
        if self.data.size == 0:
            return np.zeros(self.shape[0], dtype=np.float64)
        row_nnz = np.diff(self.indptr)
        nonzero_rows = np.flatnonzero(row_nnz)
        out = np.zeros(self.shape[0], dtype=np.float64)
        if nonzero_rows.size == 0:
            return out
        products = self.data * x_arr[self.indices]
        starts = self.indptr[nonzero_rows]
        out[nonzero_rows] = np.add.reduceat(products, starts)
        return out

    def rmatvec(self, y: Any) -> Any:
        """Compute A^T @ y without materializing a dense transpose."""
        import numpy as np

        y_arr = np.asarray(y, dtype=np.float64)
        if y_arr.shape != (self.shape[0],):
            raise ValueError(f"Expected vector shape {(self.shape[0],)}, got {y_arr.shape}")
        out = np.zeros(self.shape[1], dtype=np.float64)
        if self.data.size == 0:
            return out
        row_nnz = np.diff(self.indptr)
        row_ids = np.repeat(np.arange(self.shape[0], dtype=np.int64), row_nnz)
        np.add.at(out, self.indices, self.data * y_arr[row_ids])
        return out

    def row_sums(self) -> Any:
        import numpy as np

        return self.matvec(np.ones(self.shape[1], dtype=np.float64))

    def diagonal(self) -> Any:
        import numpy as np

        n = min(self.shape)
        diag = np.zeros(n, dtype=np.float64)
        if self.data.size == 0:
            return diag
        row_nnz = np.diff(self.indptr)
        row_ids = np.repeat(np.arange(self.shape[0], dtype=np.int64), row_nnz)
        mask = row_ids == self.indices
        if np.any(mask):
            diag[row_ids[mask]] = self.data[mask]
        return diag


def _estimate_spectral_radius(matvec_fn, n: int, *, num_iters: int = 48) -> float:
    """Power-iteration spectral radius estimator for non-negative linear operators."""
    import numpy as np

    if n == 0:
        return 0.0
    v = np.full(n, 1.0 / math.sqrt(n), dtype=np.float64)
    rho = 0.0
    for _ in range(num_iters):
        w = matvec_fn(v)
        norm_w = float(np.linalg.norm(w))
        if not math.isfinite(norm_w):
            raise ValueError("Non-finite norm during spectral radius estimation")
        if norm_w <= 1e-30:
            return 0.0
        rho = float(np.dot(v, w) / max(float(np.dot(v, v)), 1e-30))
        v = w / norm_w
    return max(0.0, rho)


def _solve_neumann_operator(
    matvec_fn,
    rhs: Any,
    *,
    alpha: float,
    max_iters: int = 200,
    tol: float = 1e-9,
) -> Tuple[Any, int, float, float, Any, Any]:
    """Solve (I - alpha * M) x = rhs via Neumann series with norm-consistent Guard #4."""
    import numpy as np

    d = np.asarray(rhs, dtype=np.float64)
    x = d.copy()
    term = d.copy()
    first_order = np.zeros_like(d)
    second_order = np.zeros_like(d)
    iters_used = 0

    for k in range(1, max_iters + 1):
        term = alpha * matvec_fn(term)
        if k == 1:
            first_order = term.copy()
        elif k == 2:
            second_order = term.copy()
        x = x + term
        iters_used = k
        if not np.all(np.isfinite(x)):
            raise ValueError("Non-finite Neumann iterate")
        residual = (x - alpha * matvec_fn(x)) - d
        try:
            rel_l1, rel_linf = _check_norm_consistent_residuals(residual, d, tol=tol)
            return x, iters_used, rel_l1, rel_linf, first_order, second_order
        except ValueError:
            continue

    residual = (x - alpha * matvec_fn(x)) - d
    rel_l1, rel_linf = _check_norm_consistent_residuals(residual, d, tol=tol)
    return x, iters_used, rel_l1, rel_linf, first_order, second_order


def solve_sparse_leontief_and_adjoint(
    a_csr: SparseCsrMatrix,
    d: Sequence[float],
    c: Optional[Sequence[float]] = None,
    *,
    alpha: float = 1.0,
    max_iters: int = 200,
    tol: float = 1e-9,
) -> Dict[str, Any]:
    """Solve 3-stage Sparse-Leontief (I - alpha A) x = d and adjoint (I - alpha A)^T y = c.

    Enforces A[target, source] orientation and all 5 numerical guards fail-closed:
    1) rho(alpha A) < 1 - 1e-10
    2) kappa_inf(I - alpha A) <= 1e12
    3) x >= -1e-9, y >= -1e-9, finite
    4) ||r||_1 <= 1e-9 * max(||d||_1, 1.0) AND ||r||_inf <= 1e-9 * max(||d||_inf, 1.0)
    5) Strict A[target, source] orientation
    """
    import numpy as np

    n, m = a_csr.shape
    if n != m or n == 0:
        raise ValueError("Leontief matrix must be non-empty square CSR")
    if not (math.isfinite(alpha) and 0.0 < alpha <= 1.0):
        raise ValueError(f"alpha must be in (0, 1], got {alpha}")
    if max_iters < 49:
        raise ValueError("max_iters must be >= 49 to satisfy Neumann convergence budget")

    d_arr = np.asarray(d, dtype=np.float64)
    c_arr = np.ones(n, dtype=np.float64) if c is None else np.asarray(c, dtype=np.float64)
    if d_arr.shape != (n,) or c_arr.shape != (n,):
        raise ValueError("d and c vectors must match matrix dimension")
    if not (np.all(np.isfinite(d_arr)) and np.all(np.isfinite(c_arr))) or np.any(d_arr < 0.0) or np.any(c_arr < 0.0):
        raise ValueError("d and c vectors must be finite and non-negative")

    # Guard 1: Spectral radius < 1 - 1e-10
    rho_unscaled = _estimate_spectral_radius(a_csr.matvec, n)
    rho_hat = alpha * rho_unscaled
    if not math.isfinite(rho_hat) or rho_hat >= 1.0 - 1e-10:
        raise ValueError(f"Guard 1 failed: spectral radius {rho_hat} >= 1 - 1e-10")

    # Guard 2: Matrix-free exact L-inf condition number for M-matrix (I - alpha A)
    ones = np.ones(n, dtype=np.float64)
    inv_ones, _, _, _, _, _ = _solve_neumann_operator(a_csr.matvec, ones, alpha=alpha, max_iters=max_iters, tol=tol)
    diag_a = a_csr.diagonal()
    row_sums_a = a_csr.row_sums()
    sys_linf = float(np.max(np.abs(1.0 - alpha * diag_a) + alpha * (row_sums_a - diag_a)))
    inv_linf = float(np.max(np.abs(inv_ones)))
    cond_bound = sys_linf * inv_linf
    if not math.isfinite(cond_bound) or cond_bound > 1e12:
        raise ValueError(f"Guard 2 failed: condition_bound={cond_bound:.3e} > 1e12")
    cond_warn_e1 = bool(cond_bound > 1e6)

    # Primal solve: (I - alpha A) x = d
    x, primal_iters, primal_rel_l1, primal_rel_linf, first_order, second_order = _solve_neumann_operator(
        a_csr.matvec, d_arr, alpha=alpha, max_iters=max_iters, tol=tol
    )
    # Adjoint solve: (I - alpha A)^T y = c
    y, adjoint_iters, adjoint_rel_l1, adjoint_rel_linf, _, _ = _solve_neumann_operator(
        a_csr.rmatvec, c_arr, alpha=alpha, max_iters=max_iters, tol=tol
    )

    # Guard 3: Non-negativity & finiteness
    if not (np.all(np.isfinite(x)) and np.all(np.isfinite(y))):
        raise ValueError("Guard 3 failed: non-finite Leontief/adjoint solution")
    if float(np.min(x)) < -1e-9 or float(np.min(y)) < -1e-9:
        raise ValueError("Guard 3 failed: negative Leontief/adjoint solution")

    higher_order = x - d_arr - first_order - second_order
    return {
        "orientation": "A[target, source]",
        "alpha": alpha,
        "spectral_radius": rho_hat,
        "condition_bound": cond_bound,
        "cond_warn_e1": cond_warn_e1,
        "primal_iters": primal_iters,
        "adjoint_iters": adjoint_iters,
        "primal_rel_l1": primal_rel_l1,
        "primal_rel_linf": primal_rel_linf,
        "adjoint_rel_l1": adjoint_rel_l1,
        "adjoint_rel_linf": adjoint_rel_linf,
        "direct": d_arr,
        "first_order": first_order,
        "second_order": second_order,
        "higher_order": higher_order,
        "total_effort": x,
        "adjoint_sensitivity": y,
    }


@dataclass(frozen=True)
class HypergraphTHFProjector:
    """Matrix-free Topological/Temporal Hypergraph Feature (THF) projector (zero Neuraxon).

    Computes A_hyper = alpha_proj * D_v^{-1} (H W D_e^{-1} H^T - diag(H W D_e^{-1} H^T))
    via 2-pass sparse SpMV minus precomputed diagonal q_i = sum_e w_e H_{ie}^2 / d_e,
    guaranteeing A_hyper >= 0, diag(A_hyper) == 0, and rho(A_hyper) <= alpha_proj < 1 - 1e-10.
    """

    h_csr: SparseCsrMatrix
    edge_weights: Any
    d_e: Any
    d_v: Any
    q_diag: Any
    alpha_proj: float = 0.5

    @classmethod
    def from_incidence(
        cls,
        h_csr: SparseCsrMatrix,
        edge_weights: Optional[Sequence[float]] = None,
        *,
        alpha_proj: float = 0.5,
    ) -> "HypergraphTHFProjector":
        import numpy as np

        n_v, n_e = h_csr.shape
        if n_v == 0 or n_e == 0:
            raise ValueError("Hypergraph incidence matrix H must be non-empty")
        if not (math.isfinite(alpha_proj) and 0.0 < alpha_proj < 1.0 - 1e-10):
            raise ValueError(f"alpha_proj must be in (0, 1 - 1e-10), got {alpha_proj}")

        w = np.ones(n_e, dtype=np.float64) if edge_weights is None else np.asarray(edge_weights, dtype=np.float64)
        if w.shape != (n_e,) or not np.all(np.isfinite(w)) or np.any(w < 0.0):
            raise ValueError("Hyperedge weights must be finite and non-negative")

        d_e = h_csr.rmatvec(np.ones(n_v, dtype=np.float64))
        w_over_de = np.where(d_e > 0.0, w / np.where(d_e > 0.0, d_e, 1.0), 0.0)
        d_v = h_csr.matvec(w)
        h_sq_csr = SparseCsrMatrix(h_csr.shape, h_csr.indptr, h_csr.indices, h_csr.data * h_csr.data)
        q_diag = h_sq_csr.matvec(w_over_de)
        return cls(
            h_csr=h_csr,
            edge_weights=w,
            d_e=d_e,
            d_v=d_v,
            q_diag=q_diag,
            alpha_proj=alpha_proj,
        )

    def matvec(self, x: Any) -> Any:
        """2-pass sparse hypergraph SpMV: alpha_proj * D_v^{-1} (H (W D_e^{-1} H^T x) - q * x)."""
        import numpy as np

        x_arr = np.asarray(x, dtype=np.float64)
        if x_arr.shape != (self.h_csr.shape[0],):
            raise ValueError(f"Expected vector shape {(self.h_csr.shape[0],)}, got {x_arr.shape}")
        u = self.h_csr.rmatvec(x_arr)
        w_over_de = np.where(self.d_e > 0.0, self.edge_weights / np.where(self.d_e > 0.0, self.d_e, 1.0), 0.0)
        v = w_over_de * u
        y_raw = self.h_csr.matvec(v) - self.q_diag * x_arr
        inv_dv = np.where(self.d_v > 0.0, 1.0 / np.where(self.d_v > 0.0, self.d_v, 1.0), 0.0)
        out = self.alpha_proj * inv_dv * y_raw
        # Guard floating-point cancellation noise near 0 on non-negative inputs
        if np.all(x_arr >= 0.0):
            out = np.where((out < 0.0) & (out >= -1e-13), 0.0, out)
        return out

    def rmatvec(self, y: Any) -> Any:
        """Transpose operator A_hyper^T y = (H W D_e^{-1} H^T - diag(q)) (alpha_proj D_v^{-1} y)."""
        import numpy as np

        y_arr = np.asarray(y, dtype=np.float64)
        inv_dv = np.where(self.d_v > 0.0, 1.0 / np.where(self.d_v > 0.0, self.d_v, 1.0), 0.0)
        scaled = self.alpha_proj * inv_dv * y_arr
        u = self.h_csr.rmatvec(scaled)
        w_over_de = np.where(self.d_e > 0.0, self.edge_weights / np.where(self.d_e > 0.0, self.d_e, 1.0), 0.0)
        out = self.h_csr.matvec(w_over_de * u) - self.q_diag * scaled
        if np.all(y_arr >= 0.0):
            out = np.where((out < 0.0) & (out >= -1e-13), 0.0, out)
        return out

    def solve_thf_leontief(
        self,
        d: Sequence[float],
        c: Optional[Sequence[float]] = None,
        *,
        max_iters: int = 200,
        tol: float = 1e-9,
    ) -> Dict[str, Any]:
        """Solve Stage-3 THF Leontief (I - A_hyper) x = d and adjoint with norm-consistent Guard #4."""
        import numpy as np

        if max_iters < 49:
            raise ValueError("max_iters must be >= 49")
        n = self.h_csr.shape[0]
        d_arr = np.asarray(d, dtype=np.float64)
        c_arr = np.ones(n, dtype=np.float64) if c is None else np.asarray(c, dtype=np.float64)
        if d_arr.shape != (n,) or c_arr.shape != (n,):
            raise ValueError("d and c vectors must match hypergraph vertex count")
        if not (np.all(np.isfinite(d_arr)) and np.all(np.isfinite(c_arr))) or np.any(d_arr < 0.0) or np.any(c_arr < 0.0):
            raise ValueError("d and c vectors must be finite and non-negative")

        rho_hat = _estimate_spectral_radius(self.matvec, n)
        if not math.isfinite(rho_hat) or rho_hat >= 1.0 - 1e-10:
            raise ValueError(f"THF spectral radius {rho_hat} >= 1 - 1e-10")

        x, primal_iters, primal_rel_l1, primal_rel_linf, first_order, second_order = _solve_neumann_operator(
            self.matvec, d_arr, alpha=1.0, max_iters=max_iters, tol=tol
        )
        y, adjoint_iters, adjoint_rel_l1, adjoint_rel_linf, _, _ = _solve_neumann_operator(
            self.rmatvec, c_arr, alpha=1.0, max_iters=max_iters, tol=tol
        )
        if float(np.min(x)) < -1e-9 or float(np.min(y)) < -1e-9:
            raise ValueError("Negative THF Leontief/adjoint solution")
        return {
            "alpha_proj": self.alpha_proj,
            "spectral_radius": rho_hat,
            "primal_iters": primal_iters,
            "adjoint_iters": adjoint_iters,
            "primal_rel_l1": primal_rel_l1,
            "primal_rel_linf": primal_rel_linf,
            "adjoint_rel_l1": adjoint_rel_l1,
            "adjoint_rel_linf": adjoint_rel_linf,
            "direct": d_arr,
            "first_order": first_order,
            "second_order": second_order,
            "higher_order": x - d_arr - first_order - second_order,
            "total_effort": x,
            "adjoint_sensitivity": y,
        }


def compute_thf_hypergraph_projection(
    h_csr: SparseCsrMatrix,
    edge_weights: Optional[Sequence[float]] = None,
    *,
    alpha_proj: float = 0.5,
) -> Dict[str, Any]:
    """Compute diagonal-free non-negative THF projection A_hyper and verify 2-pass SpMV parity."""
    import numpy as np

    projector = HypergraphTHFProjector.from_incidence(h_csr, edge_weights=edge_weights, alpha_proj=alpha_proj)
    n_v = h_csr.shape[0]
    probe = np.linspace(1.0, 2.0, n_v, dtype=np.float64)
    spmv_vec = projector.matvec(probe)
    result: Dict[str, Any] = {
        "alpha_proj": alpha_proj,
        "num_vertices": n_v,
        "num_hyperedges": h_csr.shape[1],
        "diagonal_entries": np.zeros(n_v, dtype=np.float64),
        "spmv_probe": spmv_vec,
        "projector": projector,
    }
    if n_v <= 256:
        cols = [projector.matvec(np.eye(n_v, dtype=np.float64)[j]) for j in range(n_v)]
        a_hyper = np.column_stack(cols)
        result["matrix"] = a_hyper
        result["diagonal_max_abs"] = float(np.max(np.abs(np.diag(a_hyper))))
        result["min_entry"] = float(np.min(a_hyper))
        result["max_row_sum"] = float(np.max(np.sum(a_hyper, axis=1)))
    return result


@dataclass
class CausalEdge:
    source_protocol: str
    target_protocol: str
    edge_type: str  # "ORACLE_COUPLING", "FLASH_LOAN", "COLLATERAL_DEBT", "LIQUIDATION_SINK"
    propagation_weight: float
    amplification_factor: float


@dataclass
class InsolvencyCascadeReport:
    initial_shock_protocol: str
    shock_magnitude_usd: float
    participating_cycles_count: int
    max_amplification_product: float
    protocols_insolvent: List[str]
    systemic_bad_debt_accumulated: float
    trace_paths: List[str]
    is_catastrophic: bool
    truncated: bool = False


class NonlinearGraphEngine:
    """Computes feedback cycles and non-linear risk cascades across Sui DeFi protocols."""

    CANONICAL_PROTOCOLS = [
        "Cetus", "Scallop", "Suilend", "NAVI_Prime", "DeepBook_v3",
        "Haedal", "Kriya", "Nemo", "Typus", "Wormhole_Bridge",
        "Pyth_Oracle", "Aftermath", "Bucket", "Turbos",
    ]
    DEFAULT_SOLVENCY_RESERVES: Dict[str, float] = {
        "Cetus": 25_000_000.0,
        "Cetus_CLMM": 25_000_000.0,
        "Scallop": 15_000_000.0,
        "Suilend": 12_000_000.0,
        "NAVI_Prime": 30_000_000.0,
        "DeepBook_v3": 8_000_000.0,
        "Haedal": 10_000_000.0,
        "Haedal_LST": 10_000_000.0,
        "Kriya": 10_000_000.0,
        "Kriya_DEX": 10_000_000.0,
        "Nemo": 8_000_000.0,
        "Nemo_Yield": 8_000_000.0,
        "Typus": 8_000_000.0,
        "Wormhole_Bridge": 50_000_000.0,
        "Pyth_Oracle": 50_000_000.0,
        "Pyth_Network": 50_000_000.0,
        "Aftermath": 12_000_000.0,
        "Bucket": 10_000_000.0,
        "Bucket_Protocol": 10_000_000.0,
        "Turbos": 10_000_000.0,
        "Turbos_Finance": 10_000_000.0,
        "Volo": 10_000_000.0,
        "Volo_LST": 10_000_000.0,
        "Bluefin": 12_000_000.0,
        "FlowX": 10_000_000.0,
        "FlowX_CLMM": 10_000_000.0,
    }
    TARGET_ALIASES = {
        "cetus_clmm": "Cetus", "scallop_protocol": "Scallop", "navi_prime": "NAVI_Prime",
        "deepbook": "DeepBook_v3", "haedal": "Haedal", "kriya": "Kriya",
        "nemo": "Nemo", "typus": "Typus", "wormhole_bridge": "Wormhole_Bridge",
        "pyth_oracle": "Pyth_Oracle", "aftermath": "Aftermath", "bucket": "Bucket",
        "turbos": "Turbos",
    }

    def __init__(self) -> None:
        self.protocols: Set[str] = set(self.CANONICAL_PROTOCOLS)
        self.edges: List[CausalEdge] = []
        self._build_canonical_defi_causal_mesh()
        self.leontief_exposure_scale = 0.5  # explicit scenario damping; raw simulation edges unchanged

    def _build_canonical_defi_causal_mesh(self) -> None:
        """Construct the canonical 5-protocol cross-coupling graph."""
        # 1. Cetus -> NAVI (Price manipulation impacts NAVI oracle collateral valuation)
        self.edges.append(CausalEdge("Cetus", "NAVI_Prime", "ORACLE_COUPLING", 0.85, 2.50))
        # 2. NAVI -> Scallop (Flash loan borrow from NAVI drains Scallop liquidity via arbitrage)
        self.edges.append(CausalEdge("NAVI_Prime", "Scallop", "FLASH_LOAN", 0.90, 1.80))
        # 3. Scallop -> Suilend (Collateral redemption desync triggers Suilend liquidation rush)
        self.edges.append(CausalEdge("Scallop", "Suilend", "COLLATERAL_DEBT", 0.75, 1.60))
        # 4. Suilend -> DeepBook_v3 (Suilend liquidations dump collateral on DeepBook orderbook)
        self.edges.append(CausalEdge("Suilend", "DeepBook_v3", "LIQUIDATION_SINK", 0.80, 2.20))
        # 5. DeepBook_v3 -> Cetus (DeepBook price crash rebounds back into Cetus pool tick range)
        self.edges.append(CausalEdge("DeepBook_v3", "Cetus", "ORACLE_COUPLING", 0.95, 3.10))

        # Additional cross-links: Cetus <-> Scallop flash-swap coupling
        self.edges.append(CausalEdge("Cetus", "Scallop", "FLASH_LOAN", 0.70, 1.50))
        self.edges.append(CausalEdge("Scallop", "Cetus", "LIQUIDATION_SINK", 0.65, 1.40))

        # Explicit bounded cross-venue/oracle dependencies. These are scenario assumptions,
        # not evidence of a vulnerability or observed mainnet contagion.
        for source, target, kind in (
            ("Pyth_Oracle", "Suilend", "ORACLE_COUPLING"),
            ("Pyth_Oracle", "NAVI_Prime", "ORACLE_COUPLING"),
            ("Pyth_Oracle", "Typus", "ORACLE_COUPLING"),
            ("Wormhole_Bridge", "Pyth_Oracle", "ORACLE_COUPLING"),
            ("Cetus", "Kriya", "LIQUIDATION_SINK"),
            ("Kriya", "Turbos", "LIQUIDATION_SINK"),
            ("Turbos", "Aftermath", "LIQUIDATION_SINK"),
            ("Aftermath", "Bucket", "LIQUIDATION_SINK"),
            ("Bucket", "Nemo", "COLLATERAL_DEBT"),
            ("Nemo", "Haedal", "COLLATERAL_DEBT"),
            ("Haedal", "Scallop", "COLLATERAL_DEBT"),
            ("Typus", "DeepBook_v3", "LIQUIDATION_SINK"),
        ):
            self.edges.append(CausalEdge(source, target, kind, 0.20, 1.0))

    def compute_leontief_contagion(self) -> Dict[str, Any]:
        """Return L=(I-A)^-1 for A[target, source]=bounded propagation weight.

        No inverse is reported for an unstable or singular system. An isolated node
        has identity impact, never a manufactured cross-protocol amplification.
        """
        import numpy as np

        protocols = sorted(self.protocols)
        positions = {name: i for i, name in enumerate(protocols)}
        a = np.zeros((len(protocols), len(protocols)), dtype=float)
        for edge in self.edges:
            # Leontief A models bounded direct loss transfer, not the separate
            # nonlinear amplification_factor used by the insolvency simulator.
            weight = float(edge.propagation_weight) * self.leontief_exposure_scale
            if not math.isfinite(weight) or weight < 0:
                raise ValueError("Non-finite or negative contagion weight")
            a[positions[edge.target_protocol], positions[edge.source_protocol]] += weight
        radius = float(max(abs(np.linalg.eigvals(a)), default=0.0))
        if not math.isfinite(radius) or radius >= 1.0 - 1e-10:
            raise ValueError(f"Unstable or singular contagion matrix (spectral radius={radius})")
        identity_minus_a = np.eye(len(protocols)) - a
        cond_val = float(np.linalg.cond(identity_minus_a))
        if not math.isfinite(cond_val) or cond_val > 1e12:
            raise ValueError("Ill-conditioned contagion matrix")
        cond_warn_e1 = bool(cond_val > 1e6)
        leontief = np.linalg.solve(identity_minus_a, np.eye(len(protocols)))
        if not np.all(np.isfinite(leontief)) or (leontief.size and float(np.min(leontief)) < -1e-9):
            raise ValueError("Non-finite or negative contagion inverse")
        _check_norm_consistent_residuals(identity_minus_a @ leontief - np.eye(len(protocols)), np.eye(len(protocols)))
        return {"protocols": protocols, "adjacency_matrix": a.tolist(),
                "leontief_matrix": leontief.tolist(), "spectral_radius": radius,
                "condition_number": cond_val, "cond_warn_e1": cond_warn_e1,
                "orientation": "A[target, source]"}

    def compute_sparse_leontief_and_adjoint(
        self,
        direct_shock: Optional[Dict[str, float]] = None,
        target_weights: Optional[Dict[str, float]] = None,
        *,
        alpha: float = 1.0,
        max_iters: int = 200,
    ) -> Dict[str, Any]:
        """Solve 3-stage Sparse-Leontief & Adjoint on A[target, source] with 5 guards."""
        protocols = sorted(self.protocols)
        positions = {name: i for i, name in enumerate(protocols)}
        rows: List[int] = []
        cols: List[int] = []
        vals: List[float] = []
        for edge in self.edges:
            weight = float(edge.propagation_weight) * self.leontief_exposure_scale
            if not math.isfinite(weight) or weight < 0.0:
                raise ValueError("Non-finite or negative contagion weight")
            rows.append(positions[edge.target_protocol])
            cols.append(positions[edge.source_protocol])
            vals.append(weight)
        a_csr = SparseCsrMatrix.from_coo((len(protocols), len(protocols)), rows, cols, vals)
        d_vec = [float((direct_shock or {}).get(p, 1.0 if direct_shock is None else 0.0)) for p in protocols]
        c_vec = [float((target_weights or {}).get(p, 1.0)) for p in protocols]
        solved = solve_sparse_leontief_and_adjoint(a_csr, d_vec, c_vec, alpha=alpha, max_iters=max_iters)
        solved["protocols"] = protocols
        solved["by_protocol"] = {
            p: {
                "direct": float(solved["direct"][i]),
                "first_order": float(solved["first_order"][i]),
                "second_order": float(solved["second_order"][i]),
                "higher_order": float(solved["higher_order"][i]),
                "total_effort": float(solved["total_effort"][i]),
                "adjoint_sensitivity": float(solved["adjoint_sensitivity"][i]),
            }
            for i, p in enumerate(protocols)
        }
        return solved

    def export_nonlinear_metrics_for_target(self, target: str) -> Dict[str, Any]:
        """JSON-compatible, fail-closed scenario metrics for a known target."""
        protocol = self.TARGET_ALIASES.get(target.lower(), target)
        if protocol not in self.protocols:
            raise ValueError(f"Unknown nonlinear target: {target}")
        try:
            result = self.compute_leontief_contagion()
        except ValueError as exc:
            return {"target": target, "protocol": protocol, "status": "unstable",
                    "reason": str(exc), "leontief_impact": None}
        index = result["protocols"].index(protocol)
        return {"target": target, "protocol": protocol, "status": "scenario_only",
                "spectral_radius": result["spectral_radius"],
                "leontief_impact": {name: result["leontief_matrix"][i][index]
                                    for i, name in enumerate(result["protocols"])},
                "cycle_centrality": self.compute_loop_amplification_centrality()[protocol]}

    def add_causal_edge(self, edge: CausalEdge) -> None:
        self.protocols.add(edge.source_protocol)
        self.protocols.add(edge.target_protocol)
        self.edges.append(edge)

    def find_all_cycles(self, max_hops: int = 5) -> List[List[CausalEdge]]:
        """Identify all directed closed cycles up to max_hops length."""
        all_protos = set(self.protocols)
        for e in self.edges:
            all_protos.add(e.source_protocol)
            all_protos.add(e.target_protocol)
        adj: Dict[str, List[CausalEdge]] = {p: [] for p in all_protos}
        for e in self.edges:
            adj[e.source_protocol].append(e)

        cycles: List[List[CausalEdge]] = []

        def dfs(start: str, current: str, path: List[CausalEdge], visited: Set[str]):
            if len(path) > max_hops:
                return
            for edge in adj.get(current, []):
                next_proto = edge.target_protocol
                if next_proto == start and len(path) >= 2:
                    cycles.append(path + [edge])
                elif next_proto not in visited and len(path) < max_hops:
                    visited.add(next_proto)
                    dfs(start, next_proto, path + [edge], visited)
                    visited.remove(next_proto)

        for p in all_protos:
            dfs(p, p, [], {p})

        return cycles

    def compute_loop_amplification_centrality(self) -> Dict[str, Dict[str, float]]:
        """Compute C_loop(v) = Sum_{c in Cycles(v)} Product_{e in c} (w_e * alpha_e)."""
        cycles = self.find_all_cycles(max_hops=5)
        all_protos = set(self.protocols)
        for e in self.edges:
            all_protos.add(e.source_protocol)
            all_protos.add(e.target_protocol)
        centrality: Dict[str, Dict[str, float]] = {
            p: {"cycle_count": 0, "amplification_product_sum": 0.0, "max_amplification": 0.0}
            for p in all_protos
        }

        for c in cycles:
            root = c[0].source_protocol
            w_prod = 1.0
            a_prod = 1.0
            for edge in c:
                w_prod *= edge.propagation_weight
                a_prod *= edge.amplification_factor

            c_val = w_prod * a_prod
            centrality[root]["cycle_count"] += 1
            centrality[root]["amplification_product_sum"] = round(centrality[root]["amplification_product_sum"] + c_val, 4)
            centrality[root]["max_amplification"] = round(max(centrality[root]["max_amplification"], a_prod), 2)

        return centrality

    def simulate_insolvency_propagation(
        self,
        shock_protocol: str = "Cetus",
        shock_magnitude_usd: float = 10_000_000.0,
        solvency_reserves: Optional[Dict[str, float]] = None,
        *,
        max_steps: int = 20,
        min_propagation_usd: float = 0.0,
        allow_structural_cascade: bool = True,
    ) -> InsolvencyCascadeReport:
        """Simulate non-linear insolvency propagation with incremental delta-D and truncation flag."""
        if solvency_reserves is None:
            reserves: Dict[str, float] = dict(self.DEFAULT_SOLVENCY_RESERVES)
        else:
            reserves = {k: float(v) for k, v in solvency_reserves.items()}

        insolvent_set: Set[str] = set()
        trace_paths: List[str] = []

        # Queue of (current_protocol, incoming_loss_usd, path_str)
        queue: deque[Tuple[str, float, str]] = deque([(shock_protocol, float(shock_magnitude_usd), shock_protocol)])
        total_bad_debt = 0.0

        cycles = self.find_all_cycles(max_hops=5)
        max_amp = max(
            (math.prod(e.amplification_factor for e in c) for c in cycles),
            default=1.0,
        )

        steps = 0
        while queue and steps < max_steps:
            curr_proto, loss, path = queue.popleft()
            steps += 1
            if not math.isfinite(loss) or loss <= 0.0:
                continue

            r_before = reserves.get(curr_proto, 0.0)
            r_after = r_before - loss
            reserves[curr_proto] = r_after
            # Incremental deficit delta: avoids double-counting pre-existing insolvency on re-entry.
            delta_deficit = max(0.0, -r_after) - max(0.0, -r_before)
            if delta_deficit > 0.0:
                insolvent_set.add(curr_proto)
                total_bad_debt += delta_deficit
                total_neg = max(0.0, -r_after)
                trace_paths.append(
                    f"{path} [INSOLVENT: +dD=${delta_deficit:,.0f}, total=-${total_neg:,.0f}]"
                )

                for edge in self.edges:
                    if edge.source_protocol == curr_proto:
                        propagated_loss = delta_deficit * edge.propagation_weight * edge.amplification_factor
                        prune_threshold = min_propagation_usd if min_propagation_usd > 0.0 else (0.0 if allow_structural_cascade else 50_000.0)
                        if propagated_loss > prune_threshold:
                            queue.append((edge.target_protocol, propagated_loss, f"{path} -> {edge.target_protocol}"))

        truncated = bool(queue)
        return InsolvencyCascadeReport(
            initial_shock_protocol=shock_protocol,
            shock_magnitude_usd=shock_magnitude_usd,
            participating_cycles_count=len(cycles),
            max_amplification_product=round(max_amp, 2),
            protocols_insolvent=sorted(list(insolvent_set)),
            systemic_bad_debt_accumulated=round(total_bad_debt, 2),
            trace_paths=trace_paths,
            is_catastrophic=len(insolvent_set) >= 2,
            truncated=truncated,
        )


import numpy as np

SUPRA_DIIM_GAMMA_CRIT: float = 0.5114


def solve_three_layer_supra_diim(
    a_liq: np.ndarray,
    a_orc: np.ndarray,
    a_obj: np.ndarray,
    shock_u: np.ndarray,
    *,
    inter_layer_omega: float = 0.18,
    resilience_k: float = 0.45,
    lag_b_scale: float = 0.12,
    c_max: float = 1.0,
    steps: int = 24,
) -> Dict[str, Any]:
    """3-Layer Supra-DIIM solver over (L_liq x L_orc x L_obj) with phase-transition threshold gamma_crit = 0.5114.

    Evolves q(t+1) = clip_{[0, c_max]}((I - K)q(t) + K A_supra q(t) + K B_lag q(t-1) + K u(t)).
    """
    m1 = np.asarray(a_liq, dtype=np.float64)
    m2 = np.asarray(a_orc, dtype=np.float64)
    m3 = np.asarray(a_obj, dtype=np.float64)
    n = m1.shape[0]
    if m1.shape != (n, n) or m2.shape != (n, n) or m3.shape != (n, n):
        raise ValueError("Supra-DIIM layer matrices must share identical square shape (n, n)")
    u = np.asarray(shock_u, dtype=np.float64).reshape(3 * n)
    if np.any(~np.isfinite(u)) or np.any(u < -1e-9):
        raise ValueError("Supra-DIIM shock vector u must be finite and non-negative")
    u = np.clip(u, 0.0, c_max)

    eye_n = np.eye(n, dtype=np.float64)
    omega_blk = float(inter_layer_omega) * eye_n
    a_supra = np.block([
        [m1, omega_blk, omega_blk],
        [omega_blk, m2, omega_blk],
        [omega_blk, omega_blk, m3],
    ])
    col_sums = np.sum(np.abs(a_supra), axis=0)
    max_col = float(np.max(col_sums)) if col_sums.size else 0.0
    if max_col >= 0.92:
        a_supra = a_supra * (0.88 / max_col)
    rho_supra = float(np.max(np.abs(np.linalg.eigvals(a_supra)))) if n <= 64 else max_col

    k_val = float(np.clip(resilience_k, 0.05, 0.95))
    b_lag = float(lag_b_scale) * np.eye(3 * n, dtype=np.float64)
    q_prev = np.zeros(3 * n, dtype=np.float64)
    q_curr = np.clip(k_val * u, 0.0, c_max)

    for _ in range(max(1, int(steps))):
        q_next = (1.0 - k_val) * q_curr + k_val * (a_supra @ q_curr) + k_val * (b_lag @ q_prev) + k_val * u
        q_next = np.clip(q_next, 0.0, c_max)
        q_prev = q_curr
        q_curr = q_next

    q_layers = q_curr.reshape(3, n)
    protocol_inoperability = np.mean(q_layers, axis=0)
    max_inop = float(np.max(protocol_inoperability)) if n > 0 else 0.0
    return {
        "q_supra": q_curr,
        "q_layers": {
            "L_liq": q_layers[0],
            "L_orc": q_layers[1],
            "L_obj": q_layers[2],
        },
        "protocol_inoperability": protocol_inoperability,
        "spectral_radius_supra": rho_supra,
        "gamma_crit": SUPRA_DIIM_GAMMA_CRIT,
        "supercritical_cascade": bool(rho_supra >= SUPRA_DIIM_GAMMA_CRIT or max_inop >= SUPRA_DIIM_GAMMA_CRIT),
    }


def solve_eisenberg_noe_clearing(
    relative_liabilities_pi: np.ndarray,
    external_assets_e: np.ndarray,
    total_obligations_p_bar: np.ndarray,
    *,
    max_iters: int = 200,
    tol: float = 1e-10,
) -> Dict[str, Any]:
    """Eisenberg-Noe fixed-point clearing vector p* = min(p_bar, max(0, e + Pi^T p*)) for cyclic rings (rho >= 1)."""
    pi_mat = np.asarray(relative_liabilities_pi, dtype=np.float64)
    e_vec = np.maximum(0.0, np.asarray(external_assets_e, dtype=np.float64).ravel())
    p_bar = np.maximum(0.0, np.asarray(total_obligations_p_bar, dtype=np.float64).ravel())
    n = p_bar.size
    if pi_mat.shape != (n, n) or e_vec.size != n:
        raise ValueError("Eisenberg-Noe inputs must have matching dimensions (n, n) and (n,)")

    p_curr = p_bar.copy()
    converged = False
    iters = 0
    for it in range(1, max_iters + 1):
        iters = it
        inflow = e_vec + (pi_mat.T @ p_curr)
        p_next = np.minimum(p_bar, np.maximum(0.0, inflow))
        if float(np.max(np.abs(p_next - p_curr))) <= tol:
            p_curr = p_next
            converged = True
            break
        p_curr = p_next

    deficits = np.maximum(0.0, p_bar - p_curr)
    defaulted = [int(i) for i in range(n) if deficits[i] > 1e-6]
    return {
        "clearing_vector_p": p_curr,
        "deficits": deficits,
        "total_deficit": float(np.sum(deficits)),
        "defaulted_indices": defaulted,
        "iterations": iters,
        "converged": converged,
    }


def sherman_morrison_woodbury_update(
    a_csr: SparseCsrMatrix,
    x_prev: np.ndarray,
    u_col: np.ndarray,
    v_row: np.ndarray,
    *,
    alpha: float = 0.85,
    rhs_d: Optional[Sequence[float]] = None,
    update_count: int = 1,
    max_rank1_updates: int = 16,
    tol: float = 1e-9,
    auto_fallback: bool = True,
) -> Dict[str, Any]:
    """Rank-1 Sherman-Morrison-Woodbury update with |denom| >= 1e-6, Guard 4 (||r||_inf <= 1e-9), and M=16 re-solve."""
    if not (math.isfinite(alpha) and 0.0 < alpha <= 1.0):
        raise ValueError(f"alpha must be in (0, 1], got {alpha}")
    if int(max_rank1_updates) < 1 or int(update_count) < 1:
        raise ValueError("update_count and max_rank1_updates must be >= 1")
    if not (math.isfinite(tol) and tol > 0.0):
        raise ValueError(f"tol must be positive and finite, got {tol}")

    x0 = np.asarray(x_prev, dtype=np.float64).ravel()
    u = np.asarray(u_col, dtype=np.float64).ravel()
    v = np.asarray(v_row, dtype=np.float64).ravel()
    n = x0.size
    if a_csr.shape != (n, n) or u.size != n or v.size != n:
        raise ValueError("Sherman-Morrison vectors x_prev, u_col, v_row must match square a_csr dimension")
    if not (np.all(np.isfinite(x0)) and np.all(np.isfinite(u)) and np.all(np.isfinite(v))):
        raise ValueError("Sherman-Morrison inputs must be finite")

    alpha_f = float(alpha)
    if rhs_d is None:
        d_vec = x0 - alpha_f * a_csr.matvec(x0)
    else:
        d_vec = np.asarray(rhs_d, dtype=np.float64).ravel()
        if d_vec.shape != (n,) or not np.all(np.isfinite(d_vec)):
            raise ValueError("rhs_d must match dimension n and be finite")

    def _perturbed_matvec(z: np.ndarray) -> np.ndarray:
        return a_csr.matvec(z) + u * float(np.dot(v, z))

    # Solve (I - alpha A) y = u via matrix-free truncated Neumann series
    y = u.copy()
    term = u.copy()
    for _ in range(64):
        term = alpha_f * a_csr.matvec(term)
        y = y + term
        if y.size == 0 or float(np.max(np.abs(term))) <= 1e-13:
            break

    denom = 1.0 - alpha_f * float(np.dot(v, y))
    denom_ok = math.isfinite(denom) and abs(denom) >= 1e-6
    rank1_limit_hit = int(update_count) >= int(max_rank1_updates)

    x_next = x0.copy()
    r_linf = float("inf")
    rel_linf = float("inf")
    guard4_ok = False
    d_linf = max(float(np.max(np.abs(d_vec))) if d_vec.size else 0.0, 1.0)

    if denom_ok and not rank1_limit_hit:
        scale = (alpha_f * float(np.dot(v, x0))) / denom
        x_cand = x0 + scale * y
        if np.all(np.isfinite(x_cand)) and (x_cand.size == 0 or float(np.min(x_cand)) >= -1e-9):
            x_next = np.where((x_cand < 0.0) & (x_cand >= -1e-9), 0.0, x_cand)
            residual = (x_next - alpha_f * _perturbed_matvec(x_next)) - d_vec
            r_linf = float(np.max(np.abs(residual))) if residual.size else 0.0
            rel_linf = r_linf / d_linf
            guard4_ok = math.isfinite(rel_linf) and (rel_linf <= tol)

    needs_sparse_resolve = bool((not denom_ok) or rank1_limit_hit or (not guard4_ok))
    sparse_resolved = False

    if needs_sparse_resolve and auto_fallback:
        x_next, _, _, rel_linf, _, _ = _solve_neumann_operator(
            _perturbed_matvec,
            d_vec,
            alpha=alpha_f,
            max_iters=200,
            tol=tol,
        )
        if not np.all(np.isfinite(x_next)) or (x_next.size and float(np.min(x_next)) < -1e-9):
            raise ValueError("Guard 3 failed in Sherman-Morrison sparse CSR fallback")
        x_next = np.where((x_next < 0.0) & (x_next >= -1e-9), 0.0, x_next)
        residual = (x_next - alpha_f * _perturbed_matvec(x_next)) - d_vec
        r_linf = float(np.max(np.abs(residual))) if residual.size else 0.0
        rel_linf = r_linf / d_linf
        guard4_ok = math.isfinite(rel_linf) and (rel_linf <= tol)
        sparse_resolved = True

    return {
        "x_updated": x_next,
        "delta_x": x_next - x0,
        "woodbury_denom": denom,
        "residual_linf": r_linf,
        "residual_rel_linf": rel_linf,
        "guard_4_passed": guard4_ok,
        "needs_sparse_resolve": needs_sparse_resolve,
        "sparse_resolved": sparse_resolved,
        "update_count": int(update_count),
        "max_rank1_updates": int(max_rank1_updates),
    }


def _extract_csr_edges_for_max_plus(weights_matrix: Any) -> Tuple[int, np.ndarray, np.ndarray, np.ndarray]:
    """Extract (n, row_idx, col_idx, vals) from either SparseCsrMatrix or 2D ndarray."""
    if isinstance(weights_matrix, SparseCsrMatrix):
        n, m = weights_matrix.shape
        if n != m:
            raise ValueError("SparseCsrMatrix must be square for Max-Plus closure")
        data = np.asarray(weights_matrix.data, dtype=np.float64)
        if np.any(np.isnan(data)) or np.any(np.isposinf(data)):
            raise ValueError("weights_matrix must not contain NaN or +inf")
        row_nnz = np.diff(np.asarray(weights_matrix.indptr, dtype=np.int64))
        r_all = np.repeat(np.arange(n, dtype=np.int64), row_nnz)
        c_all = np.asarray(weights_matrix.indices, dtype=np.int64)
        active = np.isfinite(data)
        return n, r_all[active], c_all[active], data[active]

    w = np.asarray(weights_matrix, dtype=np.float64)
    if w.ndim != 2 or w.shape[0] != w.shape[1]:
        raise ValueError("weights_matrix must be square 2D array or SparseCsrMatrix")
    if np.any(np.isnan(w)) or np.any(np.isposinf(w)):
        raise ValueError("weights_matrix must not contain NaN or +inf")
    n = int(w.shape[0])
    active_mask = np.isfinite(w)
    r_idx, c_idx = np.nonzero(active_mask)
    return n, r_idx.astype(np.int64), c_idx.astype(np.int64), w[r_idx, c_idx].astype(np.float64)


def solve_sparse_max_plus_tropical(
    gain_or_weights_matrix: Any,
    source_vector: Optional[Sequence[float]] = None,
    *,
    source_indices: Optional[Sequence[int]] = None,
    max_hops: int = 4,
    inputs_are_gains: bool = True,
) -> Dict[str, Any]:
    """Sparse O(h * |E|) single-source / row-max Tropical (Max-Plus) solver in O(n) memory (<2 MB).

    Replaces the dense `np.full((n, n), -np.inf)` 1.24 GB OOM allocation at n=12,450 with an O(n)
    row-max / single-source vector relaxation and mandatory non-positive log-attenuation:
        W_ij = log(min(max(g_ij, 1e-12), 1.0 - 1e-6)) < 0
    guaranteeing strictly negative cycle sums (zero positive-cycle blowup), while Multi-Offensive
    Sparse-Leontief (x, y) + Cellular-Sheaf remain primary.
    """
    hops = int(max_hops)
    if hops < 1:
        raise ValueError(f"max_hops must be >= 1, got {max_hops}")

    n, r_idx, c_idx, raw_vals = _extract_csr_edges_for_max_plus(gain_or_weights_matrix)
    if n == 0:
        empty = np.zeros(0, dtype=np.float64)
        return {
            "row_max_log": empty,
            "attenuated_gains": empty.copy(),
            "max_edge_log_weight": float("-inf"),
            "all_edges_non_positive": True,
            "hops_evaluated": 0,
            "n_nodes": 0,
            "nnz_edges": 0,
        }

    non_diag = r_idx != c_idx
    r_e = r_idx[non_diag]
    c_e = c_idx[non_diag]
    v_raw = raw_vals[non_diag]
    if v_raw.size == 0:
        best_log = np.full(n, -np.inf, dtype=np.float64)
        return {
            "row_max_log": best_log,
            "attenuated_gains": np.zeros(n, dtype=np.float64),
            "max_edge_log_weight": float("-inf"),
            "all_edges_non_positive": True,
            "hops_evaluated": 0,
            "n_nodes": n,
            "nnz_edges": 0,
        }

    max_log_cap = math.log(1.0 - 1e-6)
    min_log_floor = math.log(1e-12)
    if inputs_are_gains:
        g_clamped = np.clip(v_raw, 1e-12, 1.0 - 1e-6)
        w_e = np.log(g_clamped)
    else:
        w_e = np.clip(v_raw, min_log_floor, max_log_cap)

    best_log = np.full(n, -np.inf, dtype=np.float64)
    hops_done = 0

    if source_indices is not None or source_vector is not None:
        curr = np.full(n, -np.inf, dtype=np.float64)
        if source_indices is not None:
            for s_i in source_indices:
                si = int(s_i)
                if 0 <= si < n:
                    curr[si] = 0.0
        if source_vector is not None:
            sv = np.asarray(source_vector, dtype=np.float64).ravel()
            if sv.size != n:
                raise ValueError(f"source_vector length {sv.size} must equal n={n}")
            pos_mask = np.isfinite(sv) & (sv > 0.0)
            if np.any(pos_mask):
                curr[pos_mask] = np.maximum(
                    curr[pos_mask],
                    np.log(np.clip(sv[pos_mask], 1e-12, 1.0)),
                )
        for hop in range(1, hops + 1):
            active = np.isfinite(curr[r_e])
            if not np.any(active):
                break
            hops_done = hop
            nxt = np.full(n, -np.inf, dtype=np.float64)
            np.maximum.at(nxt, c_e[active], curr[r_e[active]] + w_e[active])
            best_log = np.maximum(best_log, nxt)
            curr = nxt
    else:
        curr = np.full(n, -np.inf, dtype=np.float64)
        np.maximum.at(curr, r_e, w_e)
        best_log = curr.copy()
        hops_done = 1
        for hop in range(2, hops + 1):
            active = np.isfinite(curr[c_e])
            if not np.any(active):
                break
            hops_done = hop
            nxt = np.full(n, -np.inf, dtype=np.float64)
            np.maximum.at(nxt, r_e[active], w_e[active] + curr[c_e[active]])
            best_log = np.maximum(best_log, nxt)
            curr = nxt

    attenuated_gains = np.where(np.isfinite(best_log), np.exp(best_log), 0.0)
    return {
        "row_max_log": best_log,
        "attenuated_gains": attenuated_gains,
        "max_edge_log_weight": float(np.max(w_e)),
        "all_edges_non_positive": bool(np.all(w_e < 0.0)),
        "hops_evaluated": hops_done,
        "n_nodes": n,
        "nnz_edges": int(w_e.size),
    }


def compute_max_plus_h_hop_closure(
    weights_matrix: Any,
    *,
    max_hops: int = 4,
) -> np.ndarray:
    """Bounded small-graph (n <= 1024) Max-Plus h-hop closure; large graphs MUST use solve_sparse_max_plus_tropical."""
    hops = int(max_hops)
    if hops < 1:
        raise ValueError(f"max_hops must be >= 1, got {max_hops}")

    n, r_idx, c_idx, vals = _extract_csr_edges_for_max_plus(weights_matrix)
    if n > 1024:
        raise ValueError(
            f"Dense ({n}, {n}) Max-Plus closure blocked to prevent O(n^2) OOM; "
            "use solve_sparse_max_plus_tropical for O(n) vector memory"
        )
    best = np.full((n, n), -np.inf, dtype=np.float64)
    if n == 0 or vals.size == 0:
        return best

    best[r_idx, c_idx] = vals
    if hops == 1:
        return best

    # Zero-weight self-loops are already captured by best[i, i] = 0.0; omit from edge expansion
    prop_mask = ~((r_idx == c_idx) & np.isclose(vals, 0.0, atol=1e-15))
    r_e = r_idx[prop_mask]
    c_e = c_idx[prop_mask]
    v_e = vals[prop_mask]
    if v_e.size == 0:
        return best

    # Ensure row-major CSR order for propagation edges
    if r_e.size > 1 and np.any(r_e[1:] < r_e[:-1]):
        edge_order = np.argsort(r_e * n + c_e, kind="mergesort")
        r_e, c_e, v_e = r_e[edge_order], c_e[edge_order], v_e[edge_order]

    counts = np.bincount(r_e, minlength=n)
    indptr = np.zeros(n + 1, dtype=np.int64)
    np.cumsum(counts, out=indptr[1:])

    acc_r, acc_c, acc_v = r_e, c_e, v_e
    for _ in range(2, hops + 1):
        if acc_r.size == 0:
            break
        starts = indptr[acc_c]
        deg = indptr[acc_c + 1] - starts
        nz = deg > 0
        if not np.any(nz):
            break
        r_nz = acc_r[nz]
        v_nz = acc_v[nz]
        s_nz = starts[nz]
        d_nz = deg[nz]
        total = int(np.sum(d_nz))
        out_r = np.repeat(r_nz, d_nz)
        cum = np.cumsum(d_nz)
        offsets = np.arange(total, dtype=np.int64) - np.repeat(cum - d_nz, d_nz) + np.repeat(s_nz, d_nz)
        out_c = c_e[offsets]
        out_v = np.repeat(v_nz, d_nz) + v_e[offsets]

        keys = out_r * n + out_c
        order = np.argsort(keys, kind="mergesort")
        ks = keys[order]
        vs = out_v[order]
        same = np.ones(ks.size, dtype=bool)
        if ks.size > 1:
            same[1:] = ks[1:] != ks[:-1]
        uniq = np.flatnonzero(same)
        uk = ks[uniq]
        acc_r = uk // n
        acc_c = uk % n
        acc_v = np.maximum.reduceat(vs, uniq)
        best[acc_r, acc_c] = np.maximum(best[acc_r, acc_c], acc_v)

    return best


def apply_red_herring_sink_distance_barrier(
    priors: np.ndarray,
    sink_distances: np.ndarray,
    *,
    beta_sink: float = 0.35,
    structural_targets_mask: Optional[np.ndarray] = None,
    structural_retention_factor: float = 1.0,
) -> np.ndarray:
    """Dampen priors by distance to economic sinks S_econ: p_eff = p * exp(-beta * d_PGQ(i, S_econ)).

    Preserves verified structural targets (AdminCap, SharedObject, Clock, HotPotato) even when
    distance to economic sinks is infinite (d_PGQ = inf).
    """
    p = np.maximum(0.0, np.asarray(priors, dtype=np.float64).ravel())
    d = np.asarray(sink_distances, dtype=np.float64).ravel()
    if p.size != d.size:
        raise ValueError("priors and sink_distances must have equal length")
    out = np.zeros_like(p)
    finite_mask = np.isfinite(d) & (d >= 0.0)
    out[finite_mask] = p[finite_mask] * np.exp(-float(beta_sink) * d[finite_mask])
    if structural_targets_mask is not None:
        struct_mask = np.asarray(structural_targets_mask, dtype=bool).ravel()
        if struct_mask.size != p.size:
            raise ValueError("structural_targets_mask must have equal length to priors")
        non_finite_or_damped = ~finite_mask
        out[non_finite_or_damped & struct_mask] = p[non_finite_or_damped & struct_mask] * float(structural_retention_factor)
        out[finite_mask & struct_mask] = np.maximum(
            out[finite_mask & struct_mask],
            p[finite_mask & struct_mask] * float(structural_retention_factor),
        )
    return out


def _normalize_square_csr(a_matrix: Any, *, allow_negative: bool = False) -> "SparseCsrMatrix":
    """Normalize a dense ndarray or SparseCsrMatrix into a non-empty square CSR (A[target, source])."""
    import numpy as np

    if isinstance(a_matrix, SparseCsrMatrix):
        csr = a_matrix
        if csr.shape[0] != csr.shape[1] or csr.shape[0] == 0:
            raise ValueError("operator requires a non-empty square CSR matrix")
        if not np.all(np.isfinite(csr.data)):
            raise ValueError("operator requires finite CSR coefficients")
        if not allow_negative and csr.data.size and float(np.min(csr.data)) < 0.0:
            raise ValueError("operator requires non-negative CSR coefficients (Guard 3)")
        return csr
    dense = np.asarray(a_matrix, dtype=np.float64)
    if dense.ndim != 2 or dense.shape[0] != dense.shape[1] or dense.shape[0] == 0:
        raise ValueError("operator requires a non-empty square matrix")
    if not np.all(np.isfinite(dense)):
        raise ValueError("operator requires finite coefficients")
    if not allow_negative and np.any(dense < 0.0):
        raise ValueError("operator requires non-negative coefficients (Guard 3)")
    rows_m, cols_m = np.nonzero(dense)
    return SparseCsrMatrix.from_coo(
        dense.shape,
        rows_m.tolist(),
        cols_m.tolist(),
        dense[rows_m, cols_m].tolist(),
        allow_negative=allow_negative,
    )


def structural_path_analysis(
    a_matrix: Any,
    *,
    alpha: float = 0.85,
    max_hops: int = 8,
    max_paths: int = 200_000,
    top_k_paths: int = 32,
    exact_pair_check_max_n: int = 256,
) -> Dict[str, Any]:
    """Structural Path Analysis (SPA) of the Leontief multiplier under Guards 1..5.

    Decomposes (I - alpha*A)^-1 = sum_k (alpha*A)^k into explicit source -> target
    paths over the strict A[target, source] orientation (edge (t, s): one unit of
    source effort drives A[t, s] units at target t). Reports per-hop path mass,
    per-(target, source) total path influence, and the top critical paths. Bounded
    DFS enumeration with an honest truncated flag at max_paths. Guard 4 cross-checks
    the enumerated mass against the exact Neumann total (and, for small graphs,
    per-pair against the dense inverse), with the provable truncation tail as the
    consistency tolerance.
    """
    import numpy as np

    alpha_f = float(alpha)
    if not (math.isfinite(alpha_f) and 0.0 < alpha_f <= 1.0):
        raise ValueError(f"alpha must be finite in (0, 1], got {alpha!r}")
    hops = int(max_hops)
    if not (1 <= hops <= 64):
        raise ValueError(f"max_hops must be in [1, 64], got {max_hops!r}")
    if int(max_paths) < 1:
        raise ValueError("max_paths must be >= 1")

    csr = _normalize_square_csr(a_matrix)
    n = csr.shape[0]

    # Guard 1: Gershgorin row-sum bound of alpha * A must stay < 1 - 1e-10.
    radius_bound = float(np.max(csr.row_sums()))
    rho_hat = alpha_f * radius_bound
    if not math.isfinite(rho_hat) or rho_hat >= 1.0 - 1e-10:
        raise ValueError(f"Guard 1 failed: rho(alpha*A) row-sum bound {rho_hat} >= 1 - 1e-10")
    # Guard 2: M-matrix condition bound (abort > 1e12, warn > 1e6).
    cond_bound = 1.0 / max(1.0 - rho_hat, 1e-15)
    if not math.isfinite(cond_bound) or cond_bound > 1e12:
        raise ValueError(f"Guard 2 failed: cond_bound {cond_bound:.3e} > 1e12")

    # Forward adjacency for path enumeration: A[target, source] edge (t, s) flows s -> t.
    out_neighbors: List[List[Tuple[int, float]]] = [[] for _ in range(n)]
    for row_idx in range(n):
        for ptr in range(int(csr.indptr[row_idx]), int(csr.indptr[row_idx + 1])):
            out_neighbors[int(csr.indices[ptr])].append((row_idx, float(csr.data[ptr])))

    per_pair: Dict[Tuple[int, int], float] = {}
    hop_mass = [0.0] * (hops + 1)
    hop_mass[0] = float(n)  # 0-hop identity mass
    collected: List[Tuple[float, Tuple[int, ...]]] = []
    explored = 0
    truncated = False

    for source in range(n):
        stack: List[Tuple[int, float, Tuple[int, ...]]] = [(source, 1.0, (source,))]
        while stack and not truncated:
            node, weight, path = stack.pop()
            if len(path) > hops:
                continue
            for target, coeff in out_neighbors[node]:
                explored += 1
                if explored > max_paths:
                    truncated = True
                    break
                step_weight = weight * (alpha_f * coeff)
                if step_weight < 1e-15:
                    continue
                new_path = path + (target,)
                hop_mass[len(new_path) - 1] += step_weight
                pair = (target, source)
                per_pair[pair] = per_pair.get(pair, 0.0) + step_weight
                collected.append((step_weight, new_path))
                stack.append((target, step_weight, new_path))
        if truncated:
            break

    # Guard 4 (global): enumerated mass must match the exact Neumann total
    # (I - alpha*A)^-T 1 summed over sources, up to the provable truncation tail.
    ones = np.ones(n, dtype=np.float64)
    total_multipliers, _, _, _, _, _ = _solve_neumann_operator(
        csr.rmatvec, ones, alpha=alpha_f, max_iters=400, tol=1e-11
    )
    exact_total = float(np.sum(total_multipliers))
    partial_total = float(sum(hop_mass))
    tail_bound = (
        float(n * (rho_hat ** (hops + 1)) / max(1.0 - rho_hat, 1e-15))
        if rho_hat < 1.0
        else float("inf")
    )
    mass_gap = abs(exact_total - partial_total)
    mass_tolerance = tail_bound + 1e-9 * max(1.0, abs(exact_total))
    if not truncated and mass_gap > mass_tolerance:
        raise ValueError(
            f"Guard 4 failed: SPA mass residual {mass_gap:.3e} exceeds tail-consistent "
            f"tolerance {mass_tolerance:.3e} (exact {exact_total:.6f}, partial {partial_total:.6f})"
        )

    # Guard 4 (per-pair, small graphs): compare against the dense inverse.
    pair_residual: Optional[float] = None
    pair_tail = (
        float(rho_hat ** (hops + 1) / max(1.0 - rho_hat, 1e-15))
        if rho_hat < 1.0
        else float("inf")
    )
    if (not truncated) and n <= int(exact_pair_check_max_n):
        dense = np.zeros((n, n), dtype=np.float64)
        for row_idx in range(n):
            for ptr in range(int(csr.indptr[row_idx]), int(csr.indptr[row_idx + 1])):
                dense[row_idx, int(csr.indices[ptr])] = float(csr.data[ptr])
        eye = np.eye(n, dtype=np.float64)
        inv = np.linalg.solve(eye - alpha_f * dense, eye)
        exact_pair = inv - eye
        scale = max(1.0, float(np.max(np.abs(exact_pair))) if n else 1.0)
        pair_residual = 0.0
        for (t, s), w in per_pair.items():
            pair_residual = max(pair_residual, abs(w - float(exact_pair[t, s])))
        for t in range(n):
            for s in range(n):
                if exact_pair[t, s] > 0.0 and (t, s) not in per_pair:
                    pair_residual = max(pair_residual, float(exact_pair[t, s]))
        if pair_residual > pair_tail + 1e-9 * scale:
            raise ValueError(
                f"Guard 4 failed: SPA per-pair residual {pair_residual:.3e} exceeds "
                f"tail-consistent tolerance {pair_tail + 1e-9 * scale:.3e}"
            )

    top_sorted = sorted(collected, key=lambda item: (-item[0], item[1]))[: max(1, int(top_k_paths))]

    return {
        "orientation": "A[target, source]",
        "alpha": alpha_f,
        "max_hops": hops,
        "hop_mass": hop_mass,
        "per_pair_influence": [
            {"target": int(t), "source": int(s), "influence": float(w)}
            for (t, s), w in sorted(per_pair.items())
        ],
        "top_paths": [
            {
                "rank": rank,
                "path": [int(v) for v in p],
                "hops": len(p) - 1,
                "weight": float(w),
            }
            for rank, (w, p) in enumerate(top_sorted, start=1)
        ],
        "paths_explored": int(explored),
        "truncated": bool(truncated),
        "tail_bound": tail_bound,
        "exact_total_mass": exact_total,
        "partial_total_mass": partial_total,
        "mass_residual": mass_gap,
        "guards": {
            "guard1_rho_hat": rho_hat,
            "guard2_kappa_bound": cond_bound,
            "guard2_cond_warn_e1": bool(cond_bound > 1e6),
            "guard3_nonnegative_finite": True,
            "guard4_mass_residual": mass_gap,
            "guard4_pair_residual": pair_residual,
            "guard4_tail_bound": tail_bound,
            "guard5_orientation": "A[target, source]",
            "all_guards_passed": bool(not truncated),
        },
    }


def bilevel_stress_test_lp(
    a_matrix: Any,
    cost_vector: Any = None,
    *,
    alpha: float = 0.85,
    shock_budget: float = 1.0,
    per_node_shock_cap: Any = None,
    response_capacity: Any = None,
    exact_capacity_max_n: int = 64,
    tol: float = 1e-9,
) -> Dict[str, Any]:
    """Bilevel stress-test LP with a Leontief follower response under Guards 1..5.

    Leader (adversary): maximize damage c^T x over shock vectors d with
    ||d||_1 <= shock_budget and 0 <= d <= per_node_shock_cap.
    Follower (system): x = (I - alpha*A)^-1 d, optionally bounded by
    x <= response_capacity (exact small-n LP via scipy HiGHS, fail-closed when
    scipy is unavailable). Without capacity constraints the adjoint-greedy
    allocation is exact and carries an explicit LP-duality certificate; the
    adjoint identity c^T x == y^T d is enforced as a consistency certificate.
    """
    import numpy as np

    alpha_f = float(alpha)
    if not (math.isfinite(alpha_f) and 0.0 < alpha_f <= 1.0):
        raise ValueError(f"alpha must be finite in (0, 1], got {alpha!r}")
    csr = _normalize_square_csr(a_matrix)
    n = csr.shape[0]

    # Guards 1..2 on the follower system.
    radius_bound = float(np.max(csr.row_sums()))
    rho_hat = alpha_f * radius_bound
    if not math.isfinite(rho_hat) or rho_hat >= 1.0 - 1e-10:
        raise ValueError(f"Guard 1 failed: rho(alpha*A) bound {rho_hat} >= 1 - 1e-10")
    cond_bound = 1.0 / max(1.0 - rho_hat, 1e-15)
    if not math.isfinite(cond_bound) or cond_bound > 1e12:
        raise ValueError(f"Guard 2 failed: cond_bound {cond_bound:.3e} > 1e12")

    c_vec = np.ones(n, dtype=np.float64) if cost_vector is None else np.asarray(cost_vector, dtype=np.float64).ravel()
    if c_vec.shape != (n,) or not np.all(np.isfinite(c_vec)) or np.any(c_vec < 0.0):
        raise ValueError("cost_vector must be finite, non-negative, and match the matrix dimension")

    # Adjoint leverage y = (I - alpha*A)^-T c (Guard 4 norm-consistent, fail-closed).
    y_adj, adj_iters, adj_rel_l1, adj_rel_linf, _, _ = _solve_neumann_operator(
        csr.rmatvec, c_vec, alpha=alpha_f, max_iters=400, tol=1e-11
    )
    if not np.all(np.isfinite(y_adj)) or float(np.min(y_adj)) < -1e-9:
        raise ValueError("Guard 3 failed: negative or non-finite adjoint leverage")

    budget = float(shock_budget)
    if not math.isfinite(budget) or budget < 0.0:
        raise ValueError(f"shock_budget must be finite and >= 0, got {shock_budget!r}")
    if per_node_shock_cap is None:
        caps = np.full(n, budget, dtype=np.float64)
    else:
        cap_arr = np.asarray(per_node_shock_cap, dtype=np.float64)
        caps = np.full(n, float(cap_arr)) if cap_arr.ndim == 0 else cap_arr.ravel()
    if caps.shape != (n,) or not np.all(np.isfinite(caps)) or np.any(caps < 0.0):
        raise ValueError("per_node_shock_cap must be finite, non-negative, and match n")

    cap_resp_vec: Optional[Any] = None
    solver_name = "adjoint_greedy_exact"
    certified_optimal = True
    if response_capacity is None:
        # Exact greedy by adjoint leverage (fractional-knapsack LP structure).
        order = sorted(range(n), key=lambda j: (-float(y_adj[j]), j))
        d_shock = np.zeros(n, dtype=np.float64)
        remaining = budget
        for j in order:
            if remaining <= 1e-15:
                break
            take = min(remaining, float(caps[j]))
            d_shock[j] = take
            remaining -= take
        # LP-duality certificate: dual min B*lambda + sum_j u_j*max(0, y_j - lambda).
        partial = [float(y_adj[j]) for j in range(n) if 1e-15 < d_shock[j] < float(caps[j]) - 1e-15]
        filled = [float(y_adj[j]) for j in range(n) if d_shock[j] > 1e-15]
        lambda_star = min(partial) if partial else (min(filled) if filled else 0.0)
        dual_obj = budget * lambda_star + float(np.sum(caps * np.maximum(0.0, y_adj - lambda_star)))
        primal_obj = float(y_adj @ d_shock)
        if abs(dual_obj - primal_obj) > tol * max(1.0, abs(primal_obj)):
            raise ValueError(
                f"Bilevel LP duality certificate failed: primal {primal_obj:.9f} != dual {dual_obj:.9f}"
            )
    else:
        if n > int(exact_capacity_max_n):
            raise ValueError(
                f"response_capacity bilevel is restricted to n <= {int(exact_capacity_max_n)} (got n={n})"
            )
        cap_resp_vec = np.asarray(response_capacity, dtype=np.float64).ravel()
        if cap_resp_vec.shape != (n,) or not np.all(np.isfinite(cap_resp_vec)) or np.any(cap_resp_vec < 0.0):
            raise ValueError("response_capacity must be finite, non-negative, and match n")
        try:
            from scipy.optimize import linprog
        except ImportError as exc:
            raise ValueError(
                "response_capacity bilevel requires scipy.optimize.linprog (unavailable); "
                "rerun without response_capacity for the certified adjoint-greedy path"
            ) from exc
        dense = np.zeros((n, n), dtype=np.float64)
        for row_idx in range(n):
            for ptr in range(int(csr.indptr[row_idx]), int(csr.indptr[row_idx + 1])):
                dense[row_idx, int(csr.indices[ptr])] = float(csr.data[ptr])
        eye = np.eye(n, dtype=np.float64)
        inv = np.linalg.solve(eye - alpha_f * dense, eye)
        a_ub = np.vstack([inv, np.ones((1, n), dtype=np.float64)])
        b_ub = np.concatenate([cap_resp_vec, np.array([budget], dtype=np.float64)])
        res_lp = linprog(
            c=-y_adj,
            A_ub=a_ub,
            b_ub=b_ub,
            bounds=[(0.0, float(caps[j])) for j in range(n)],
            method="highs",
        )
        if res_lp.status != 0 or res_lp.x is None:
            raise ValueError(f"Bilevel capacity LP failed (status={res_lp.status}): {res_lp.message}")
        d_shock = np.asarray(res_lp.x, dtype=np.float64)
        solver_name = "scipy_highs_capacity_lp"

    # Follower response with Guard 4 (norm-consistent residual, fail-closed).
    x_resp, resp_iters, resp_rel_l1, resp_rel_linf, _, _ = _solve_neumann_operator(
        csr.matvec, d_shock, alpha=alpha_f, max_iters=400, tol=1e-11
    )
    if not np.all(np.isfinite(x_resp)) or float(np.min(x_resp)) < -1e-9:
        raise ValueError("Guard 3 failed: negative or non-finite stress response")
    if cap_resp_vec is not None and bool(np.any(x_resp > cap_resp_vec + 1e-7)):
        raise ValueError("Guard 3 failed: stress response exceeds response_capacity")

    damage = float(c_vec @ x_resp)
    adjoint_damage = float(y_adj @ d_shock)
    adjoint_identity_gap = abs(damage - adjoint_damage)
    if adjoint_identity_gap > tol * max(1.0, abs(damage)):
        raise ValueError(
            f"Adjoint identity certificate failed: c^T x {damage:.9f} != y^T d {adjoint_damage:.9f}"
        )

    return {
        "orientation": "A[target, source]",
        "alpha": alpha_f,
        "solver": solver_name,
        "certified_optimal": bool(certified_optimal),
        "shock_allocation": d_shock,
        "response": x_resp,
        "adjoint_leverage": y_adj,
        "damage": damage,
        "shock_budget": budget,
        "adjoint_identity_gap": adjoint_identity_gap,
        "guards": {
            "guard1_rho_hat": rho_hat,
            "guard2_kappa_bound": cond_bound,
            "guard2_cond_warn_e1": bool(cond_bound > 1e6),
            "guard3_nonnegative_finite": True,
            "guard4_primal_rel_l1": resp_rel_l1,
            "guard4_primal_rel_linf": resp_rel_linf,
            "guard4_adjoint_rel_l1": adj_rel_l1,
            "guard4_adjoint_rel_linf": adj_rel_linf,
            "guard5_orientation": "A[target, source]",
            "all_guards_passed": True,
        },
    }

QFHRR_DEFAULT_DIM = 2048
QFHRR_PHASE_LEVELS = 256
QFHRR_MAX_DIM = 65536


def _qfhrr_validate_phase_vector(vec: Any, *, name: str) -> Any:
    """Validate a single 8-bit phase hypervector (uint8, 1-D, non-empty)."""
    import numpy as np

    arr = np.asarray(vec)
    if arr.ndim != 1 or arr.size == 0:
        raise ValueError(f"{name} must be a non-empty 1-D phase hypervector")
    if arr.dtype != np.uint8:
        raise ValueError(f"{name} must be uint8 phase-quantized (got {arr.dtype})")
    return arr


def _qfhrr_phase_radians(vec: Any) -> Any:
    """Map uint8 phase levels to radians on [0, 2*pi)."""
    import numpy as np

    return (2.0 * np.pi / QFHRR_PHASE_LEVELS) * np.asarray(vec, dtype=np.float64)


def encode_qfHRR_phase(
    features: Any,
    dim: int = QFHRR_DEFAULT_DIM,
    *,
    seed: int = 0,
) -> Any:
    """Deterministically encode a feature vector into an 8-bit phase-quantized qFHRR hypervector.

    Random-projection encoding: per-dimension base phases come from a deterministic
    generator keyed by (seed, n_features, dim); the projected value wraps circularly
    onto [0, 2*pi) and is quantized to 256 uint8 phase levels. Identical inputs always
    yield the identical hypervector; similar features yield similar phases (high cosine
    similarity) while independent features stay near-orthogonal. Memory footprint is
    exactly one byte per dimension (2048 bytes at the default D=2048).
    """
    import numpy as np

    f = np.asarray(features, dtype=np.float64).ravel()
    if f.size == 0 or not np.all(np.isfinite(f)):
        raise ValueError("features must be a non-empty finite numeric vector")
    dim_i = int(dim)
    if not (64 <= dim_i <= QFHRR_MAX_DIM):
        raise ValueError(f"dim must be in [64, {QFHRR_MAX_DIM}] (got {dim!r})")
    rng = np.random.default_rng(np.random.SeedSequence([int(seed), int(f.size), dim_i]))
    projection = rng.uniform(0.0, 2.0 * np.pi, size=(dim_i, f.size))
    phase = np.mod(projection @ f, 2.0 * np.pi)
    levels = np.mod(
        np.rint(phase * (QFHRR_PHASE_LEVELS / (2.0 * np.pi))).astype(np.int64),
        QFHRR_PHASE_LEVELS,
    )
    return levels.astype(np.uint8)


def bind_qfHRR(a: Any, b: Any) -> Any:
    """Bind two phase hypervectors by elementwise modulo-256 phase addition (circular product)."""
    import numpy as np

    va = _qfhrr_validate_phase_vector(a, name="a")
    vb = _qfhrr_validate_phase_vector(b, name="b")
    if va.shape != vb.shape:
        raise ValueError(f"bind_qfHRR requires equal dimensions (got {va.size} vs {vb.size})")
    return np.mod(va.astype(np.int64) + vb.astype(np.int64), QFHRR_PHASE_LEVELS).astype(np.uint8)


def unbind_qfHRR(a: Any, b: Any) -> Any:
    """Unbind by elementwise modulo-256 phase subtraction (inverse circular product).

    Exact for directly bound pairs (pure integer phase arithmetic); approximate when
    unbinding from a bundle because bundling re-quantizes the circular mean.
    """
    import numpy as np

    va = _qfhrr_validate_phase_vector(a, name="a")
    vb = _qfhrr_validate_phase_vector(b, name="b")
    if va.shape != vb.shape:
        raise ValueError(f"unbind_qfHRR requires equal dimensions (got {va.size} vs {vb.size})")
    return np.mod(va.astype(np.int64) - vb.astype(np.int64), QFHRR_PHASE_LEVELS).astype(np.uint8)


def bundle_qfHRR(vectors: Any) -> Any:
    """Bundle phase hypervectors via the circular vector mean with re-quantization.

    The per-dimension complex phasor sum determines the mean direction, which is
    re-quantized to 256 uint8 phase levels. Deterministic; a single-member bundle is
    the identity mapping. A perfectly opposing phasor sum (zero accumulator) falls
    back to phase level 0 deterministically.
    """
    import numpy as np

    if vectors is None:
        raise ValueError("bundle_qfHRR requires at least one phase hypervector")
    rows = vectors if (isinstance(vectors, np.ndarray) and vectors.ndim == 2) else np.asarray(list(vectors))
    if rows.ndim != 2 or rows.shape[0] == 0 or rows.shape[1] == 0:
        raise ValueError("bundle_qfHRR requires a non-empty 2-D collection of phase hypervectors")
    if rows.dtype != np.uint8:
        raise ValueError(f"bundle_qfHRR requires uint8 phase hypervectors (got {rows.dtype})")
    acc = np.exp(1j * _qfhrr_phase_radians(rows)).sum(axis=0)
    mean_phase = np.mod(np.angle(acc), 2.0 * np.pi)
    levels = np.mod(
        np.rint(mean_phase * (QFHRR_PHASE_LEVELS / (2.0 * np.pi))).astype(np.int64),
        QFHRR_PHASE_LEVELS,
    )
    return levels.astype(np.uint8)


def qfHRR_cosine_similarity(a: Any, b: Any) -> float:
    """FHRR cosine similarity: mean circular alignment Re(exp(i*(phi_a - phi_b))) in [-1, 1]."""
    import numpy as np

    va = _qfhrr_validate_phase_vector(a, name="a")
    vb = _qfhrr_validate_phase_vector(b, name="b")
    if va.shape != vb.shape:
        raise ValueError(f"qfHRR_cosine_similarity requires equal dimensions (got {va.size} vs {vb.size})")
    diff = va.astype(np.int64) - vb.astype(np.int64)
    sim = float(np.mean(np.cos((2.0 * np.pi / QFHRR_PHASE_LEVELS) * diff)))
    if not math.isfinite(sim):
        raise ValueError("qfHRR_cosine_similarity produced a non-finite value")
    return sim


def sic_decompose_qfHRR(
    superposition: Any,
    prototypes: Any,
    top_k: int,
    *,
    min_coefficient: float = 0.5,
) -> Dict[str, Any]:
    """Query-aware Successive Interference Cancellation (SIC) over an FHRR superposition.

    Iteratively identifies the prototype with the largest real per-dimension
    projection onto the complex residual, records it, and subtracts its projected
    contribution from the residual. Strict termination: the loop stops as soon as
    the best remaining projection is <= min_coefficient, the residual collapses, or
    top_k components are recovered. Tie-breaking is deterministic by prototype index.

    superposition may be a complex accumulation (1-D complex ndarray, the true phasor
    sum of the members) or a 2-D uint8 collection of phase hypervectors whose phasor
    sum is built internally.
    """
    import numpy as np

    proto_rows = prototypes if (isinstance(prototypes, np.ndarray) and prototypes.ndim == 2) else np.asarray(list(prototypes))
    if proto_rows.ndim != 2 or proto_rows.shape[0] == 0 or proto_rows.shape[1] == 0:
        raise ValueError("sic_decompose_qfHRR requires a non-empty 2-D prototype collection")
    if proto_rows.dtype != np.uint8:
        raise ValueError(f"sic_decompose_qfHRR requires uint8 prototypes (got {proto_rows.dtype})")
    n_proto, dim = proto_rows.shape

    if isinstance(superposition, np.ndarray) and np.iscomplexobj(superposition):
        residual = np.asarray(superposition, dtype=np.complex128)
        if residual.shape != (dim,):
            raise ValueError(f"complex superposition must have shape ({dim},)")
    else:
        sup_rows = superposition if (isinstance(superposition, np.ndarray) and superposition.ndim == 2) else np.asarray(list(superposition))
        if sup_rows.ndim != 2 or sup_rows.shape[0] == 0 or sup_rows.shape[1] != dim:
            raise ValueError("superposition must be a complex accumulation or a 2-D uint8 phase collection")
        if sup_rows.dtype != np.uint8:
            raise ValueError(f"superposition phase collection must be uint8 (got {sup_rows.dtype})")
        residual = np.exp(1j * _qfhrr_phase_radians(sup_rows)).sum(axis=0)
    if not (np.all(np.isfinite(residual.real)) and np.all(np.isfinite(residual.imag))):
        raise ValueError("sic_decompose_qfHRR requires a finite superposition")

    k = int(top_k)
    if not (1 <= k <= n_proto):
        raise ValueError(f"top_k must be in [1, {n_proto}] (got {top_k!r})")
    min_c = float(min_coefficient)
    if not (math.isfinite(min_c) and 0.0 <= min_c <= 1.0):
        raise ValueError(f"min_coefficient must be finite in [0, 1] (got {min_coefficient!r})")

    proto_phasors = np.exp(1j * _qfhrr_phase_radians(proto_rows))
    used: set = set()
    components: List[Dict[str, Any]] = []
    terminated_early = False
    for _ in range(k):
        best_idx = -1
        best_c = -float("inf")
        for j in range(n_proto):
            if j in used:
                continue
            c = float(np.mean((residual * np.conj(proto_phasors[j])).real))
            if c > best_c:
                best_c = c
                best_idx = j
        if best_idx < 0 or best_c <= min_c:
            terminated_early = True
            break
        components.append({
            "index": int(best_idx),
            "coefficient": best_c,
            "cosine_similarity": float(
                np.mean((residual * np.conj(proto_phasors[best_idx])).real)
                / max(float(np.mean(np.abs(residual))), 1e-12)
            ),
        })
        residual = residual - best_c * proto_phasors[best_idx]
        used.add(best_idx)
        if float(np.linalg.norm(residual)) <= 1e-9 * math.sqrt(dim):
            terminated_early = len(components) < k
            break
    return {
        "components": components,
        "residual_l2": float(np.linalg.norm(residual)),
        "residual": residual,
        "terminated_early": bool(terminated_early),
        "top_k": k,
        "min_coefficient": min_c,
    }


def calibrate_conformal_threshold(
    calibration_scores: Any,
    alpha: float = 0.05,
) -> float:
    """Split-conformal lower threshold with finite-sample coverage P(score >= t) >= 1 - alpha.

    Returns the floor(alpha * (n + 1))-th smallest calibration score. When that rank
    is 0 (calibration set too small for the requested alpha), the function returns
    -inf: the conservative and still valid threshold that never abstains. Fail-closed
    on empty, non-finite, or out-of-range inputs.
    """
    import numpy as np

    scores = np.asarray(calibration_scores, dtype=np.float64).ravel()
    if scores.size == 0:
        raise ValueError("calibration_scores must be non-empty")
    if not np.all(np.isfinite(scores)):
        raise ValueError("calibration_scores must all be finite")
    a = float(alpha)
    if not (math.isfinite(a) and 0.0 < a < 1.0):
        raise ValueError(f"alpha must be in (0, 1) (got {alpha!r})")
    rank = int(math.floor(a * (int(scores.size) + 1)))
    if rank < 1:
        return float("-inf")
    return float(np.sort(scores)[rank - 1])


def classify_with_conformal_abstention(
    query: Any,
    prototypes: Any,
    labels: Any,
    threshold: float,
    *,
    similarity=None,
) -> Dict[str, Any]:
    """Three-valued fail-closed HDC classification: IN_DOMAIN or ABSTAIN_OOD, never a silent guess.

    Scores the query against every class prototype with the FHRR cosine similarity
    (or a custom similarity callable). A best score >= threshold yields IN_DOMAIN with
    the deterministic arg-max label; anything below yields ABSTAIN_OOD with label None.
    Missing thresholds, empty prototype sets, or NaN thresholds fail closed instead of
    guessing. thresholds of -inf (never abstain) and +inf (always abstain) are the
    documented conformal edge cases and remain valid inputs.
    """
    import numpy as np

    if threshold is None or isinstance(threshold, bool):
        raise ValueError("threshold must be a float from calibrate_conformal_threshold")
    t = float(threshold)
    if math.isnan(t):
        raise ValueError("threshold must not be NaN")
    proto_rows = prototypes if (isinstance(prototypes, np.ndarray) and prototypes.ndim == 2) else np.asarray(list(prototypes))
    if proto_rows.ndim != 2 or proto_rows.shape[0] == 0:
        raise ValueError("classify_with_conformal_abstention requires a non-empty 2-D prototype collection")
    if proto_rows.dtype != np.uint8:
        raise ValueError(f"classify_with_conformal_abstention requires uint8 prototypes (got {proto_rows.dtype})")
    label_list = [str(x) for x in labels] if labels is not None else None
    if label_list is None or len(label_list) != proto_rows.shape[0]:
        raise ValueError("labels must match the prototype count")
    vq = _qfhrr_validate_phase_vector(query, name="query")
    if vq.size != proto_rows.shape[1]:
        raise ValueError(f"query dimension {vq.size} != prototype dimension {proto_rows.shape[1]}")

    sim_fn = qfHRR_cosine_similarity if similarity is None else similarity
    class_scores: List[float] = []
    for j in range(proto_rows.shape[0]):
        s = float(sim_fn(vq, proto_rows[j]))
        if not math.isfinite(s):
            raise ValueError(f"similarity for prototype {j} is non-finite")
        class_scores.append(s)
    best_j = 0
    for j in range(1, len(class_scores)):
        if class_scores[j] > class_scores[best_j]:
            best_j = j
    best_score = class_scores[best_j]
    if best_score >= t:
        decision, label = "IN_DOMAIN", label_list[best_j]
    else:
        decision, label = "ABSTAIN_OOD", None
    return {
        "decision": decision,
        "label": label,
        "score": best_score,
        "best_index": int(best_j),
        "threshold": t,
        "class_scores": dict(zip(label_list, class_scores)),
    }

def write_canonical_leontief_sbf_and_arrow(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    """Delegate to the single canonical SBF/Arrow encoder in research.quality_atlas.release_learning."""
    from research.quality_atlas.release_learning import write_canonical_leontief_sbf_and_arrow as _encoder

    return _encoder(*args, **kwargs)


def project_quality_atlas_and_evidence_cube(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    """Delegate to the single canonical Quality Atlas & Evidence Cube projector."""
    from research.quality_atlas.release_learning import project_quality_atlas_and_evidence_cube as _proj

    return _proj(*args, **kwargs)


def load_canonical_defect_taxonomy_and_cyber_sources(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    """Delegate to the single canonical defect taxonomy and cyber sources loader."""
    from research.quality_atlas.release_learning import load_canonical_defect_taxonomy_and_cyber_sources as _loader

    return _loader(*args, **kwargs)


def synthesize_30_class_leontief_ucb1_priors(*args: Any, **kwargs: Any) -> List[Dict[str, Any]]:
    """Delegate to the single canonical 30-class Leontief UCB1 priors synthesizer."""
    from research.quality_atlas.release_learning import synthesize_30_class_leontief_ucb1_priors as _synth

    return _synth(*args, **kwargs)


def read_pkg99_knowledge_vector_decision(
    *, store_root: Path | str, domain_catalog: Path | str, graphnosis_path: Path | str,
    cpg_arrow_path: Path | str, bus_path: Path | str, observation_arrow_path: Path | str,
    run_id: str, expected_generation: str, expected_source_sha256: str,
) -> Dict[str, Any]:
    """Cold read-back of distinct real knowledge/CPG/engram/STRICT-WAL sources.

    Produces a bounded E1 decision input; an observation (including a replay
    receipt) cannot become an independent native witness or positive reward.
    """
    import pyarrow as pa
    import pyarrow.ipc as ipc
    from edge_memory.kuzu_cpg_engine import read_verified_five_store_domain_vectors

    if not run_id or not expected_generation or len(expected_source_sha256) != 64:
        raise ValueError("missing decision identity/provenance")
    knowledge = read_verified_five_store_domain_vectors(store_root, domain_catalog)
    cpg_path = Path(cpg_arrow_path)
    if cpg_path.is_symlink() or not cpg_path.is_file():
        raise ValueError("CPG Arrow projection absent")
    cpg_digest = hashlib.sha256(cpg_path.read_bytes()).hexdigest()
    with pa.memory_map(str(cpg_path), "r") as mapped:
        cpg = ipc.open_file(mapped).read_all()
    metadata = cpg.schema.metadata or {}
    if metadata.get(b"generation", b"").decode() != expected_generation or metadata.get(b"complete") != b"1":
        raise ValueError("CPG projection generation incomplete or mismatched")
    if (metadata.get(b"domain_sha256", b"").decode() != knowledge["domain_sha256"] or
            cpg.num_rows == 0 or "embedding" not in cpg.column_names):
        raise ValueError("CPG projection missing vectors or domain provenance")
    for vector in cpg["embedding"]:
        if len(vector.as_py()) != 64:
            raise ValueError("CPG projection has non-64-d vector")

    graph_path = Path(graphnosis_path)
    if graph_path.is_symlink() or not graph_path.is_file():
        raise ValueError("Graphnosis source absent")
    graph_bytes = graph_path.read_bytes()
    graph = json.loads(graph_bytes)
    if graph.get("format") != "Graphnosis-GAI-v1" or not isinstance(graph.get("nodes"), dict):
        raise ValueError("Graphnosis format invalid")
    edges = graph.get("edges")
    if not isinstance(edges, dict):
        raise ValueError("Graphnosis edges invalid")
    confirmed = sum(1 for assertion in graph.get("assertions", {}).values()
                    if assertion.get("status") == "CONFIRMED")

    bus = Path(bus_path)
    obs_path = Path(observation_arrow_path)
    if bus.is_symlink() or obs_path.is_symlink() or not bus.is_file() or not obs_path.is_file():
        raise ValueError("STRICT WAL observation assets absent")
    from urllib.parse import quote
    uri = f"file:{quote(str(bus.resolve()).replace(chr(92), '/'), safe='/:')}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    try:
        connection.execute("PRAGMA query_only=ON")
        mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
        strict = connection.execute(
            "SELECT strict FROM pragma_table_list WHERE name='ipc_framework_observations'"
        ).fetchone()
        row = connection.execute(
            "SELECT run_id,source_sha256,reward_class,observed_delta FROM ipc_framework_observations WHERE run_id=?",
            (run_id,),
        ).fetchone()
    finally:
        connection.close()
    if mode != "wal" or strict != (1,) or row is None:
        raise ValueError("STRICT WAL observation unavailable")
    with pa.memory_map(str(obs_path), "r") as mapped:
        observations = ipc.open_file(mapped).read_all()
    matched = [item for item in observations.to_pylist() if item["run_id"] == run_id]
    if (len(matched) != 1 or row[1] != expected_source_sha256 or
            matched[0]["source_sha256"] != row[1] or matched[0]["reward_class"] != row[2] or
            matched[0]["observed_delta"] != row[3]):
        raise ValueError("STRICT WAL/Arrow observation provenance mismatch")
    # Never derive a positive reward or independent witness from a receipt.
    if row[2] not in ("UNPROVEN", "TIMEOUT", "ERROR", "CALIBRATION_ONLY") or row[3] != 0.0:
        raise ValueError("observation is not eligible for this E1-only decision")
    decision = "PRIORITIZE_DOMAIN_VECTOR_REVIEW" if confirmed and len(edges) and cpg.num_rows else "HOLD_FOR_INDEPENDENT_REVIEW"
    return {
        "decision": decision, "generation": expected_generation, "run_id": run_id,
        "evidence_tier": "E1_SEARCH_PRIOR_ONLY", "independent_witnesses": 0, "reward_delta": 0.0,
        "knowledge_store_count": len(knowledge["stores"]),
        "knowledge_manifest_sha256": {k: v["manifest_sha256"] for k, v in knowledge["stores"].items()},
        "domain_sha256": knowledge["domain_sha256"],
        "domain_pattern_count": knowledge["domain_pattern_count"],
        "domain_vector_count": len(knowledge["vectors"]),
        "cpg_node_vector_count": cpg.num_rows, "cpg_arrow_sha256": cpg_digest,
        "graphnosis_nodes": len(graph["nodes"]), "graphnosis_edges": len(edges),
        "graphnosis_confirmed_assertions": confirmed,
        "graphnosis_sha256": hashlib.sha256(graph_bytes).hexdigest(),
        "observation_source_sha256": row[1], "observation_arrow_sha256": hashlib.sha256(obs_path.read_bytes()).hexdigest(),
        "observed_outcome": row[2],
    }


def detect_sparse_gpu_graphblas_backend() -> Dict[str, Any]:
    """Detect available native Sparse-GPU / GraphBLAS / CPU scipy.sparse FP64 backends without failing on CPU-only VMs."""
    backends: Dict[str, bool] = {}
    for mod_name in ("cupy", "cugraph", "graphblas", "scipy.sparse", "torch"):
        try:
            mod = __import__(mod_name.split(".")[0])
            if mod_name == "torch":
                backends["torch_cuda"] = bool(getattr(mod, "cuda", None) and mod.cuda.is_available())
            elif mod_name == "cupy":
                runtime = getattr(getattr(mod, "cuda", None), "runtime", None)
                dev_cnt = int(runtime.getDeviceCount()) if runtime is not None and hasattr(runtime, "getDeviceCount") else 0
                backends["cupy"] = dev_cnt > 0
            elif mod_name == "scipy.sparse":
                __import__("scipy.sparse.linalg")
                backends["scipy_sparse"] = True
            else:
                backends[mod_name.replace(".", "_")] = True
        except Exception:
            key = "torch_cuda" if mod_name == "torch" else mod_name.replace(".", "_")
            backends[key] = False

    if backends.get("cupy"):
        selected = "cupy_cusparse_gpu"
    elif backends.get("torch_cuda"):
        selected = "torch_cuda_sparse"
    elif backends.get("graphblas"):
        selected = "suitesparse_graphblas"
    elif backends.get("scipy_sparse"):
        selected = "scipy_csr_cpu"
    else:
        selected = "numpy_csr_cpu"

    return {
        "selected_backend": selected,
        "available": backends,
        "fp64_ready": True,
        "standalone_vm_fastpath": selected in ("scipy_csr_cpu", "numpy_csr_cpu"),
        "supported_semirings": ["plus_times", "max_plus", "min_plus"],
    }


def solve_leontief_csr_fp64_fast(
    a_matrix: np.ndarray,
    rhs: np.ndarray,
    *,
    alpha: float = 0.85,
    transpose: bool = False,
) -> Dict[str, Any]:
    """Solve `(I - alpha * A) x = rhs` (or transpose adjoint) in FP64 using `scipy.sparse` CSR on standalone CPU VMs."""
    a_arr = np.asarray(a_matrix, dtype=np.float64)
    b_vec = np.asarray(rhs, dtype=np.float64).ravel()
    n = b_vec.size
    if a_arr.shape != (n, n):
        raise ValueError("solve_leontief_csr_fp64_fast requires square (n, n) matrix matching rhs")
    a_eff = a_arr.T if transpose else a_arr
    backend_used = "numpy_fp64_cpu"
    try:
        import scipy.sparse as sp
        import scipy.sparse.linalg as spla

        sys_mat = (sp.eye(n, format="csr", dtype=np.float64) - float(alpha) * sp.csr_matrix(a_eff, dtype=np.float64)).tocsc()
        sol = np.asarray(spla.spsolve(sys_mat, b_vec), dtype=np.float64).ravel()
        backend_used = "scipy_csr_fp64_cpu"
    except Exception:
        sys_dense = np.eye(n, dtype=np.float64) - float(alpha) * a_eff
        sol = np.asarray(np.linalg.solve(sys_dense, b_vec), dtype=np.float64).ravel()

    residual = float(np.linalg.norm((np.eye(n, dtype=np.float64) - float(alpha) * a_eff) @ sol - b_vec, ord=1))
    denom = max(1e-12, float(np.linalg.norm(b_vec, ord=1)))
    return {
        "solution": sol,
        "backend": backend_used,
        "relative_residual_l1": residual / denom,
        "non_negative": bool(np.all(sol >= -1e-9)),
    }


def three_factor_hebbian_edge_update(
    a_matrix: np.ndarray,
    primal_x: np.ndarray,
    adjoint_y: np.ndarray,
    modulatory_signal_g: float,
    *,
    learning_rate_eta: float = 0.05,
    oja_decay: float = 0.15,
    alpha: float = 0.85,
    max_spectral_bound: float = 0.94,
    evidence_status: str = "VERIFIED",
) -> Dict[str, Any]:
    """Three-Factor Reward-Modulated Hebbian Plasticity (LTP/LTD) with Oja stabilization & Leontief spectral guard.

    Zero-Mock / UNPROVEN!=FALSIFIED law:
    - Only verified positive evidence (E2/E3 -> g > 0) triggers LTP;
    - Confirmed FALSIFIED/REPRODUCED_FP (g < 0) triggers anti-Hebbian LTD;
    - UNPROVEN / TIMEOUT / ERROR / MOCK / UNGROUNDED strictly forces g = 0.0 (zero plasticity).
    """
    a0 = np.maximum(0.0, np.asarray(a_matrix, dtype=np.float64))
    x = np.maximum(0.0, np.asarray(primal_x, dtype=np.float64).ravel())
    y = np.maximum(0.0, np.asarray(adjoint_y, dtype=np.float64).ravel())
    n = x.size
    if a0.shape != (n, n) or y.size != n:
        raise ValueError("three_factor_hebbian_edge_update requires matching (n, n) and (n,) shapes")
    if not (np.all(np.isfinite(a0)) and np.all(np.isfinite(x)) and np.all(np.isfinite(y))):
        raise ValueError("Inputs to three_factor_hebbian_edge_update must be finite")

    status_u = str(evidence_status or "").strip().upper()
    if any(tok in status_u for tok in ("UNPROVEN", "TIMEOUT", "ERROR", "MOCK", "UNGROUNDED", "NOT_APPLICABLE")):
        g_eff = 0.0
    else:
        g_eff = float(np.clip(modulatory_signal_g, -1.0, 1.0)) if math.isfinite(modulatory_signal_g) else 0.0

    eta = float(np.clip(learning_rate_eta, 0.0, 0.5))
    decay = float(np.clip(oja_decay, 0.0, 1.0))
    alpha_f = float(np.clip(alpha, 1e-3, 1.0))

    if abs(g_eff) <= 1e-12 or n == 0:
        col_max = float(np.max(np.sum(a0, axis=0))) if n > 0 else 0.0
        return {
            "a_updated": a0.copy(),
            "delta_a_frobenius": 0.0,
            "effective_g": 0.0,
            "spectral_rescaled": False,
            "effective_spectral_bound": alpha_f * col_max,
        }

    # Normalize co-activation so scale-free graphs never explode before Oja damping
    x_norm = x / max(float(np.linalg.norm(x)), 1e-9)
    y_norm = y / max(float(np.linalg.norm(y)), 1e-9)
    hebb_corr = np.outer(y_norm, x_norm)  # A[target, source] orientation
    oja_term = decay * (y_norm[:, None] ** 2) * a0
    delta_a = eta * g_eff * (hebb_corr - oja_term)

    # Preserve zero diagonal (no self-amplifying feedback loops) and non-negativity
    a_next = np.maximum(0.0, a0 + delta_a)
    np.fill_diagonal(a_next, 0.0)

    # Hard spectral stability guard: alpha * ||A||_1 <= max_spectral_bound < 1
    col_sums = np.sum(a_next, axis=0)
    max_col = float(np.max(col_sums)) if col_sums.size else 0.0
    spectral_rescaled = False
    max_allowed_col = float(np.clip(max_spectral_bound, 0.1, 0.99)) / alpha_f
    if max_col > max_allowed_col and max_col > 1e-12:
        a_next = a_next * (max_allowed_col / max_col)
        max_col = max_allowed_col
        spectral_rescaled = True

    return {
        "a_updated": a_next,
        "delta_a_frobenius": float(np.linalg.norm(a_next - a0, ord="fro")),
        "effective_g": g_eff,
        "spectral_rescaled": spectral_rescaled,
        "effective_spectral_bound": alpha_f * max_col,
    }


def compute_cellular_sheaf_inconsistency(
    node_fibers: np.ndarray,
    edges: Sequence[Tuple[int, int]],
    restriction_maps: Optional[Sequence[Tuple[np.ndarray, np.ndarray]]] = None,
    *,
    prior_cap: float = 0.20,
    node_labels: Optional[Sequence[str]] = None,
    edge_metadata: Optional[Sequence[Dict[str, Any]]] = None,
    tension_threshold: float = 1e-6,
) -> Dict[str, Any]:
    """Cellular Sheaf Laplacian inconsistency detector over multi-dimensional protocol/module fibers.

    For each directed edge e = (u -> v) with restriction maps (F_u, F_v):
      obstruction(e) = || F_u s_u - F_v s_v ||_2^2
    High obstruction highlights semantic/type/decimal/upgrade version skew across coupled protocols
    and emits strictly bounded E1 priors (<= 0.20, never E2/E3), plus function-/interface-granular
    `sheaf_tension_edges` and `recombination_candidates` for closed-loop invariant synthesis.
    """
    fibers = np.asarray(node_fibers, dtype=np.float64)
    if fibers.ndim != 2:
        raise ValueError("node_fibers must be a 2D array of shape (num_nodes, fiber_dim)")
    if not np.all(np.isfinite(fibers)):
        raise ValueError("node_fibers must contain only finite values")
    n_nodes, d = fibers.shape
    labels = (
        [str(lbl) for lbl in node_labels]
        if node_labels is not None and len(node_labels) == n_nodes
        else [f"node_{i}" for i in range(n_nodes)]
    )

    edge_obstructions: List[Dict[str, Any]] = []
    node_energy = np.zeros(n_nodes, dtype=np.float64)
    total_energy = 0.0

    # Build coboundary matrix B_sheaf (m*k_out x n_nodes*d) when graph is compact so we can
    # compute true Sheaf Laplacian L_F = B^T B and Hodge residual energy per boundary.
    raw_diffs: List[np.ndarray] = []
    for idx, (u, v) in enumerate(edges):
        ui, vi = int(u), int(v)
        if not (0 <= ui < n_nodes and 0 <= vi < n_nodes):
            raise ValueError(f"Edge ({ui}, {vi}) out of bounds for {n_nodes} nodes")
        if restriction_maps is not None and idx < len(restriction_maps):
            f_u, f_v = restriction_maps[idx]
            diff = (np.asarray(f_u, dtype=np.float64) @ fibers[ui]) - (
                np.asarray(f_v, dtype=np.float64) @ fibers[vi]
            )
        else:
            diff = fibers[ui] - fibers[vi]
        if not np.all(np.isfinite(diff)):
            raise ValueError("Restriction map produced non-finite sheaf coboundary residual")
        obs = float(np.dot(diff, diff))
        total_energy += obs
        node_energy[ui] += 0.5 * obs
        node_energy[vi] += 0.5 * obs
        raw_diffs.append(diff)

        meta = edge_metadata[idx] if edge_metadata is not None and idx < len(edge_metadata) else {}
        iface_kind = str(meta.get("interface_kind") or "Cross-Module")
        fn_u = str(meta.get("function_u") or labels[ui])
        fn_v = str(meta.get("function_v") or labels[vi])
        edge_obstructions.append({
            "source": ui,
            "target": vi,
            "source_label": labels[ui],
            "target_label": labels[vi],
            "function_u": fn_u,
            "function_v": fn_v,
            "interface_kind": iface_kind,
            "obstruction_energy": obs,
        })

    max_node_e = float(np.max(node_energy)) if n_nodes > 0 else 0.0
    max_edge_e = max((item["obstruction_energy"] for item in edge_obstructions), default=0.0)
    cap = float(np.clip(prior_cap, 0.0, 0.20))
    if max_node_e > 1e-12:
        bounded_priors = np.clip((node_energy / max_node_e) * cap, 0.0, cap)
    else:
        bounded_priors = np.zeros(n_nodes, dtype=np.float64)

    # Approximate discrete Hodge / H^1 harmonic indicator per edge: if an edge's disagreement
    # cannot be eliminated by local node-potential averaging, flag elevated cohomology residual.
    sheaf_tension_edges: List[Dict[str, Any]] = []
    recombination_candidates: List[Dict[str, Any]] = []
    thresh = max(0.0, float(tension_threshold))
    for idx, item in enumerate(edge_obstructions):
        obs = item["obstruction_energy"]
        norm_tension = (obs / max_edge_e) if max_edge_e > 1e-12 else 0.0
        local_avg_energy = 0.5 * (float(node_energy[item["source"]]) + float(node_energy[item["target"]]))
        h1_residual = max(0.0, obs - 0.25 * local_avg_energy)
        enriched = {
            **item,
            "normalized_tension": float(norm_tension),
            "h1_cohomology_residual": float(h1_residual),
            "coboundary_l2_norm": float(math.sqrt(max(0.0, obs))),
        }
        sheaf_tension_edges.append(enriched)
        if obs > thresh:
            recombination_candidates.append({
                "source_label": item["source_label"],
                "target_label": item["target_label"],
                "function_u": item["function_u"],
                "function_v": item["function_v"],
                "interface_kind": item["interface_kind"],
                "tension_score": float(obs),
                "normalized_tension": float(norm_tension),
                "h1_cohomology_residual": float(h1_residual),
            })

    edge_obstructions.sort(key=lambda item: item["obstruction_energy"], reverse=True)
    sheaf_tension_edges.sort(key=lambda item: item["obstruction_energy"], reverse=True)
    recombination_candidates.sort(key=lambda item: item["tension_score"], reverse=True)

    return {
        "total_sheaf_dirichlet_energy": total_energy,
        "node_obstruction_energy": node_energy,
        "bounded_e1_sheaf_priors": bounded_priors,
        "edge_obstructions": edge_obstructions,
        "sheaf_tension_edges": sheaf_tension_edges,
        "recombination_candidates": recombination_candidates,
        "fiber_dim": d,
    }


def couple_hebbian_sheaf_leontief_step(
    a_matrix: np.ndarray,
    d_direct: Sequence[float],
    c_target: Sequence[float],
    node_fibers: np.ndarray,
    sheaf_edges: Sequence[Tuple[int, int]],
    *,
    node_labels: Optional[Sequence[str]] = None,
    edge_metadata: Optional[Sequence[Dict[str, Any]]] = None,
    restriction_maps: Optional[Sequence[Tuple[np.ndarray, np.ndarray]]] = None,
    alpha: float = 0.85,
    evidence_status: str = "UNPROVEN",
    modulatory_signal_g: float = 0.0,
    crashes_observed: int = 0,
    abort_rate: float = 0.0,
    ig_per_sec: float = 1.0,
    prior_cap: float = 0.20,
) -> Dict[str, Any]:
    """Closed-loop t -> t+1 coupling of Sparse-Leontief (Guards 1..5), Three-Factor Hebbian plasticity,
    and Cellular Sheaf Laplacian disagreement hotspots.

    When stagnation is detected (`crashes_observed == 0` or `abort_rate > 0.95` or `ig_per_sec < 1e-4`),
    Leontief does not remain static: bounded E1 sheaf tension steers `d_{t+1}` and `c_{t+1}` toward
    disagreement boundaries while preserving `UNPROVEN != FALSIFIED` (zero Hebbian LTP on unproven runs
    and zero positive UCB rewards).
    """
    a0 = np.maximum(0.0, np.asarray(a_matrix, dtype=np.float64))
    n, m = a0.shape
    if n != m or n == 0:
        raise ValueError("a_matrix must be non-empty square (n, n)")
    d0 = np.maximum(0.0, np.asarray(d_direct, dtype=np.float64).ravel())
    c0 = np.maximum(0.0, np.asarray(c_target, dtype=np.float64).ravel())
    if d0.shape != (n,) or c0.shape != (n,):
        raise ValueError("d_direct and c_target must match matrix dimension")

    nz_r, nz_c = np.nonzero(a0)
    a_csr_t0 = SparseCsrMatrix.from_coo((n, n), nz_r, nz_c, a0[nz_r, nz_c])
    sol_t0 = solve_sparse_leontief_and_adjoint(a_csr_t0, d0, c0, alpha=alpha)
    x_t0 = np.asarray(sol_t0["total_effort"], dtype=np.float64)
    y_t0 = np.asarray(sol_t0["adjoint_sensitivity"], dtype=np.float64)

    # 1. Three-Factor Hebbian Update (strictly g = 0 for UNPROVEN/TIMEOUT/ERROR/MOCK/STAGNANT)
    hebb = three_factor_hebbian_edge_update(
        a0,
        x_t0,
        y_t0,
        modulatory_signal_g,
        alpha=alpha,
        evidence_status=evidence_status,
    )
    a_t1 = np.asarray(hebb["a_updated"], dtype=np.float64)

    # 2. Cellular Sheaf Laplacian over augmented node fibers (concatenate x_t0, y_t0 if fibers match)
    sheaf_res = compute_cellular_sheaf_inconsistency(
        node_fibers,
        sheaf_edges,
        restriction_maps=restriction_maps,
        prior_cap=prior_cap,
        node_labels=node_labels,
        edge_metadata=edge_metadata,
    )
    sheaf_priors = np.asarray(sheaf_res["bounded_e1_sheaf_priors"], dtype=np.float64)

    # 3. Stagnation detection & t+1 steering without violating Guard 1..5 or UNPROVEN!=FALSIFIED
    stagnation_detected = bool(
        int(crashes_observed) == 0
        and (float(abort_rate) > 0.95 or float(ig_per_sec) < 1e-4)
    )
    # Also steer when abort_rate > 0.95 or ig_per_sec < 1e-4 even if caller tests threshold directly
    if float(abort_rate) > 0.95 or float(ig_per_sec) < 1e-4:
        stagnation_detected = True

    sheaf_node_e = np.asarray(sheaf_res["node_obstruction_energy"], dtype=np.float64)
    max_e = max(float(np.max(sheaf_node_e)) if sheaf_node_e.size else 0.0, 1e-12)
    norm_node_tension = sheaf_node_e / max_e if float(np.max(sheaf_node_e)) > 1e-12 else np.zeros(n, dtype=np.float64)

    steer_scale = 0.25 if stagnation_detected else 0.10
    d_t1 = d0 + steer_scale * sheaf_priors + (0.05 * norm_node_tension if stagnation_detected else 0.0)
    c_t1 = c0 + steer_scale * sheaf_priors + (0.10 * norm_node_tension if stagnation_detected else 0.0)

    nz_r1, nz_c1 = np.nonzero(a_t1)
    a_csr_t1 = SparseCsrMatrix.from_coo((n, n), nz_r1, nz_c1, a_t1[nz_r1, nz_c1])
    sol_t1 = solve_sparse_leontief_and_adjoint(a_csr_t1, d_t1, c_t1, alpha=alpha)

    labels = (
        [str(lbl) for lbl in node_labels]
        if node_labels is not None and len(node_labels) == n
        else [f"node_{i}" for i in range(n)]
    )
    y_t1 = np.asarray(sol_t1["adjoint_sensitivity"], dtype=np.float64)
    recomb = []
    for cand in sheaf_res["recombination_candidates"]:
        # Attach coupled adjoint leverage to each sheaf hotspot
        s_lbl = cand["source_label"]
        t_lbl = cand["target_label"]
        s_idx = labels.index(s_lbl) if s_lbl in labels else 0
        t_idx = labels.index(t_lbl) if t_lbl in labels else 0
        adj_lev = 0.5 * (float(y_t1[s_idx]) + float(y_t1[t_idx]))
        recomb.append({
            **cand,
            "adjoint_sensitivity": adj_lev,
            "coupled_priority": float(cand["tension_score"] * (1.0 + adj_lev)),
        })
    recomb.sort(key=lambda item: item["coupled_priority"], reverse=True)

    return {
        "stagnation_detected": stagnation_detected,
        "guards_verified": True,
        "t0_spectral_radius": float(sol_t0["spectral_radius"]),
        "t1_spectral_radius": float(sol_t1["spectral_radius"]),
        "t1_condition_bound": float(sol_t1["condition_bound"]),
        "t1_primal_rel_l1": float(sol_t1["primal_rel_l1"]),
        "t1_primal_rel_linf": float(sol_t1["primal_rel_linf"]),
        "t1_adjoint_rel_l1": float(sol_t1["adjoint_rel_l1"]),
        "t1_adjoint_rel_linf": float(sol_t1["adjoint_rel_linf"]),
        "hebbian_effective_g": float(hebb["effective_g"]),
        "hebbian_delta_frobenius": float(hebb["delta_a_frobenius"]),
        "ucb_positive_reward_allowed": bool(
            not stagnation_detected and float(hebb["effective_g"]) > 0.0
        ),
        "total_effort_t0": x_t0,
        "adjoint_sensitivity_t0": y_t0,
        "total_effort_t1": np.asarray(sol_t1["total_effort"], dtype=np.float64),
        "adjoint_sensitivity_t1": y_t1,
        "adjoint_by_label_t1": {labels[i]: float(y_t1[i]) for i in range(n)},
        "bounded_e1_sheaf_priors": sheaf_priors,
        "sheaf_tension_edges": sheaf_res["sheaf_tension_edges"],
        "recombination_candidates": recomb,
        "total_sheaf_dirichlet_energy": float(sheaf_res["total_sheaf_dirichlet_energy"]),
    }


_VERIFIER_PROTOCOL_TOKEN_MAP: Dict[str, Tuple[str, ...]] = {
    "cetus": ("cetus", "cetus_clmm", "cetus-clmm"),
    "navi_prime": ("navi", "navi_prime", "navi-prime"),
    "deepbook_v3": ("deepbook", "deepbook_v3", "deepbook-v3"),
    "scallop": ("scallop", "scallop_protocol", "scallop-protocol"),
    "suilend": ("suilend",),
    "x_oracle": ("x_oracle", "x-oracle", "pyth_oracle", "pyth-oracle", "pyth", "switchboard", "supra"),
    "pyth_oracle": ("pyth_oracle", "pyth-oracle", "pyth", "x_oracle"),
    "wormhole_bridge": ("wormhole", "wormhole_bridge", "wormhole-bridge"),
    "aftermath": ("aftermath",),
    "bucket": ("bucket", "bucket_protocol"),
    "turbos": ("turbos",),
    "kriya": ("kriya", "krya"),
    "typus": ("typus", "typus_dov"),
    "haedal": ("haedal", "haedal_lst"),
    "nemo": ("nemo", "nemo_yield"),
    "volo": ("volo", "volo_lst"),
    "bluefin": ("bluefin", "bluefin_perps"),
    "flowx": ("flowx", "flowx_clmm"),
}


def _protocol_match_tokens(protocol_key: str) -> List[str]:
    low = str(protocol_key or "").strip().lower()
    if not low:
        return []
    for canonical, aliases in _VERIFIER_PROTOCOL_TOKEN_MAP.items():
        if low == canonical or low in aliases:
            return list(aliases)
    return [low, low.replace("_", "-")]


def _resolve_ipc_child_safe(ipc_dir: Optional[str | Path], filename: str) -> Optional[Path]:
    """Resolve an IPC artifact path inside `ipc_dir` (or configured env dir) without path traversal."""
    candidate_dir: Optional[Path] = None
    if ipc_dir is not None:
        candidate_dir = Path(ipc_dir)
    else:
        env_dir = os.environ.get("SHADOW_IPC_ROOT") or os.environ.get("SHADOW_IPC_DIR")
        if env_dir:
            candidate_dir = Path(env_dir)
    if candidate_dir is None:
        return None
    try:
        base = candidate_dir.resolve()
        child = (base / filename).resolve()
        child.relative_to(base)
        return child if child.is_file() else None
    except (OSError, ValueError):
        return None


def _load_decoupled_ipc_priors(ipc_dir: Optional[str | Path]) -> List[Dict[str, Any]]:
    """Read function-granular priors from Arrow IPC v2 or JSON without hot-path DB/solver locks."""
    arrow_path = _resolve_ipc_child_safe(ipc_dir, "leontief_atlas_priors.arrow")
    if arrow_path is not None:
        try:
            import pyarrow.ipc as pa_ipc

            with pa_ipc.open_file(arrow_path) as reader:
                return [dict(r) for r in reader.read_all().to_pylist() if isinstance(r, dict)]
        except (ImportError, OSError, ValueError):
            pass

    json_path = _resolve_ipc_child_safe(ipc_dir, "leontief_atlas_priors.json")
    if json_path is None:
        return []
    try:
        raw = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return []
    rows = raw.get("priors", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    return [dict(r) for r in rows if isinstance(r, dict)]


def _load_decoupled_sheaf_hotspots(ipc_dir: Optional[str | Path]) -> List[Dict[str, Any]]:
    """Read exported `sheaf_tension_hotspots.json` artifacts without hot-path solver execution."""
    hotspots_path = _resolve_ipc_child_safe(ipc_dir, "sheaf_tension_hotspots.json")
    if hotspots_path is None:
        return []
    try:
        raw = json.loads(hotspots_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return []
    if not isinstance(raw, list):
        return []
    return [dict(item) for item in raw if isinstance(item, dict)]


def _compute_cross_protocol_contagion_pairs(
    tokens: Sequence[str],
    top_k: int,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Project cross-protocol contagion pairs via Sparse Max-Plus, Supra-DIIM, and Eisenberg-Noe."""
    engine = NonlinearGraphEngine()
    protocols = sorted(engine.protocols)
    n = len(protocols)
    pos = {p: idx for idx, p in enumerate(protocols)}

    a_mat = np.zeros((n, n), dtype=np.float64)
    trop_rows: List[int] = []
    trop_cols: List[int] = []
    trop_gains: List[float] = []
    direct_pairs: Dict[Tuple[int, int], CausalEdge] = {}
    for edge in engine.edges:
        s_idx = pos[edge.source_protocol]
        t_idx = pos[edge.target_protocol]
        w_scaled = min(0.45, max(0.0, float(edge.propagation_weight) * float(engine.leontief_exposure_scale)))
        a_mat[t_idx, s_idx] += w_scaled
        raw_gain = min(1.0 - 1e-6, max(1e-12, float(edge.propagation_weight) * min(1.0, 0.5 * float(edge.amplification_factor))))
        trop_rows.append(s_idx)
        trop_cols.append(t_idx)
        trop_gains.append(raw_gain)
        direct_pairs[(s_idx, t_idx)] = edge

    trop_csr = SparseCsrMatrix.from_coo((n, n), trop_rows, trop_cols, trop_gains, duplicate="max")
    trop_res = solve_sparse_max_plus_tropical(trop_csr, max_hops=3, inputs_are_gains=True)
    trop_node_gains = np.asarray(trop_res["attenuated_gains"], dtype=np.float64)
    col_sums = np.sum(a_mat, axis=0)
    max_col = float(np.max(col_sums)) if col_sums.size else 0.0
    a_norm = a_mat * (0.85 / max_col) if max_col >= 0.85 else a_mat

    u_shock = np.zeros(3 * n, dtype=np.float64)
    for idx, proto in enumerate(protocols):
        p_low = proto.lower()
        if any(tok in p_low or p_low in tok for tok in tokens) or proto in ("Cetus", "NAVI_Prime", "DeepBook_v3", "Scallop", "Suilend"):
            u_shock[idx] = 0.65
            u_shock[n + idx] = 0.55 if "Oracle" in proto or proto in ("Cetus", "Suilend", "NAVI_Prime") else 0.25
            u_shock[2 * n + idx] = 0.35

    supra = solve_three_layer_supra_diim(a_norm, a_norm * 0.8, a_norm * 0.6, u_shock, steps=16)
    supra_inop = np.asarray(supra["protocol_inoperability"], dtype=np.float64)

    row_sums = np.sum(a_mat, axis=1)
    pi_mat = np.zeros((n, n), dtype=np.float64)
    for i in range(n):
        if row_sums[i] > 1e-12:
            pi_mat[i] = a_mat[i] / row_sums[i]
    clearing = solve_eisenberg_noe_clearing(
        pi_mat,
        np.full(n, 0.35, dtype=np.float64),
        np.full(n, 1.0, dtype=np.float64),
        max_iters=64,
    )
    deficits = np.asarray(clearing["deficits"], dtype=np.float64)

    pairs: List[Dict[str, Any]] = []
    for (s_idx, t_idx), edge in direct_pairs.items():
        s_proto = protocols[s_idx]
        t_proto = protocols[t_idx]
        s_low, t_low = s_proto.lower(), t_proto.lower()
        target_match = any(tok in s_low or tok in t_low or s_low in tok or t_low in tok for tok in tokens)
        direct_g = min(1.0 - 1e-6, max(1e-12, float(edge.propagation_weight) * min(1.0, 0.5 * float(edge.amplification_factor))))
        mp_gain = float(max(direct_g, float(trop_node_gains[s_idx]), float(trop_node_gains[t_idx])))
        coupled_inop = float(0.5 * (supra_inop[s_idx] + supra_inop[t_idx]))
        clearing_def = float(0.5 * (deficits[s_idx] + deficits[t_idx]))
        score = (1.5 if target_match else 1.0) * (mp_gain + coupled_inop + 0.25 * clearing_def)
        pairs.append({
            "source_protocol": s_proto,
            "target_protocol": t_proto,
            "edge_type": edge.edge_type,
            "target_matched": target_match,
            "max_plus_gain": round(mp_gain, 4),
            "supra_diim_inoperability": round(coupled_inop, 6),
            "eisenberg_noe_deficit": round(clearing_def, 6),
            "contagion_score": round(score, 6),
        })

    pairs.sort(key=lambda item: (-item["contagion_score"], item["source_protocol"], item["target_protocol"]))
    summary = {
        "spectral_radius_supra": round(float(supra["spectral_radius_supra"]), 6),
        "gamma_crit": SUPRA_DIIM_GAMMA_CRIT,
        "supercritical_cascade": bool(supra["supercritical_cascade"]),
        "eisenberg_noe_total_deficit": round(float(clearing["total_deficit"]), 6),
    }
    return pairs[: max(1, int(top_k))], summary


def project_decoupled_verifier_search_parameters(
    protocol_key: str = "NAVI_Prime",
    *,
    ipc_dir: Optional[str | Path] = None,
    priors: Optional[Sequence[Mapping[str, Any]]] = None,
    sheaf_hotspots: Optional[Sequence[Mapping[str, Any]]] = None,
    top_k_functions: int = 12,
    top_k_contagion_pairs: int = 6,
) -> Dict[str, Any]:
    """Project offline Leontief/Atlas priors, Sheaf scores, and Contagion pairs into verifier search parameters.

    Zero hot-path coupling: reads exported IPC artifacts (or caller-provided snapshots) read-only,
    strictly caps E1 priors at 0.20, and never triggers DB resets or authoritative E2/E3 promotion.
    """
    protocol_str = str(protocol_key)

    tokens = _protocol_match_tokens(protocol_str)
    raw_priors = [dict(r) for r in priors] if priors is not None else _load_decoupled_ipc_priors(ipc_dir)
    raw_hotspots = [dict(h) for h in sheaf_hotspots] if sheaf_hotspots is not None else _load_decoupled_sheaf_hotspots(ipc_dir)

    matched_rows: List[Dict[str, Any]] = []
    for row in raw_priors:
        proto_field = " ".join(
            str(row.get(k) or "") for k in ("protocol_slug", "doc_package_key", "target_key", "target_id")
        ).lower()
        is_match = any(tok in proto_field for tok in tokens) if tokens else True
        if is_match:
            prior_val = float(row.get("bounded_e1_prior", row.get("e1_prior_bonus", row.get("e1_prior_raw", 0.0))) or 0.0)
            prior_val = min(0.20, max(0.0, prior_val)) if math.isfinite(prior_val) else 0.0
            priv_u64 = int(min(5000, max(100, int(row.get("privilege_score_u64", round(500 + 20000 * prior_val))))))
            adj_y = float(row.get("adjoint_y", row.get("adjoint_sensitivity", 0.0)) or 0.0)
            adj_y = max(0.0, adj_y) if math.isfinite(adj_y) else 0.0
            matched_rows.append({
                "module_fn": str(row.get("module_fn") or row.get("target_id") or f"{protocol_str.lower()}::core::entry"),
                "protocol_slug": str(row.get("protocol_slug") or row.get("doc_package_key") or protocol_str.lower()),
                "bounded_e1_prior": round(prior_val, 6),
                "adjoint_y": round(adj_y, 6),
                "privilege_score_u64": priv_u64,
                "supra_diim_q": round(float(row.get("supra_diim_q", 0.0) or 0.0), 6),
                "max_plus_gain": round(float(row.get("max_plus_gain", 0.0) or 0.0), 6),
            })

    matched_rows.sort(key=lambda r: (-r["bounded_e1_prior"], -r["adjoint_y"], r["module_fn"]))
    top_priors = matched_rows[: max(1, int(top_k_functions))]

    matched_hotspots: List[Dict[str, Any]] = []
    for hs in raw_hotspots:
        hs_text = f"{hs.get('source_module', '')} {hs.get('target_module', '')}".lower()
        if not tokens or any(tok in hs_text for tok in tokens):
            tension = max(0.0, float(hs.get("tension_score", 0.0) or 0.0))
            adj_hs = max(0.0, float(hs.get("adjoint_sensitivity", 0.0) or 0.0))
            matched_hotspots.append({
                "source_module": str(hs.get("source_module") or ""),
                "target_module": str(hs.get("target_module") or ""),
                "interface_kind": str(hs.get("interface_kind") or "Decimals"),
                "tension_score": round(tension, 6),
                "adjoint_sensitivity": round(adj_hs, 6),
                "recommended_defect_classes": list(hs.get("recommended_defect_classes") or ()),
            })
    matched_hotspots.sort(key=lambda h: (-h["tension_score"] * (1.0 + h["adjoint_sensitivity"]), h["source_module"]))
    top_hotspots = matched_hotspots[:6]

    contagion_pairs, supra_summary = _compute_cross_protocol_contagion_pairs(tokens, top_k_contagion_pairs)
    top_fns = [r["module_fn"] for r in top_priors]
    defect_hints = sorted({
        str(d) for hs in top_hotspots for d in hs.get("recommended_defect_classes", ())
    }) or ["A1", "A2", "B2", "E1", "F1"]
    pair_labels = [f"{p['source_protocol']}<->{p['target_protocol']}" for p in contagion_pairs]

    parallax_handoff = {
        "unpatched_fork_endpoint": "127.0.0.1:9002",
        "patched_control_endpoint": "127.0.0.1:9005",
        "ptb_candidate_pairs": pair_labels,
        "inline_patched_control_required": True,
        "coin_construction_mode": "SplitCoins_or_coin_zero_in_cmd0",
    }
    verifiers_dict: Dict[str, Any] = {
        "movy": {
            "privilege_functions": [
                {"module_fn": r["module_fn"], "privilege_score_u64": r["privilege_score_u64"], "bounded_e1_prior": r["bounded_e1_prior"]}
                for r in top_priors
            ],
            "cross_protocol_ptb_pairs": pair_labels,
            "focus_defects": defect_hints,
            "subcommands_active": [
                "sui fuzz",
                "sui fuzz-one --trace",
                "sui replay-seed --trace",
                "sui trace-tx",
                "sui test",
                "sui build-deploy",
                "sui static-analysis",
                "analysis export-repo-info",
                "analysis call-graph",
                "analysis type-graph",
            ],
        },
        "z3_cvc5": {
            "qf_bv_bitwidth": 256,
            "priority_functions": top_fns,
            "sheaf_tension_hotspots": top_hotspots,
            "contagion_pairs": pair_labels,
            "supra_diim_gamma_crit": SUPRA_DIIM_GAMMA_CRIT,
        },
        "sui_prover": {
            "spec_target_functions": top_fns,
            "leontief_adjoint_focus": [
                {"module_fn": r["module_fn"], "adjoint_y": r["adjoint_y"]} for r in top_priors[:6]
            ],
            "version_skew_hotspots": [
                hs for hs in top_hotspots if "skew" in hs["interface_kind"].lower()
            ],
        },
        "skry": {
            "taint_sink_functions": top_fns,
            "cross_protocol_taint_pairs": pair_labels,
            "focus_defects": defect_hints,
        },
        "knowdit": {
            "priority_module_fns": top_fns,
            "sink_distance_cutoff": 4,
            "contagion_pairs": pair_labels,
        },
        "revela": {
            "decompile_priority_modules": sorted({fn.split("::", 1)[0] for fn in top_fns if fn}),
            "sheaf_upgrade_hotspots": top_hotspots,
            "version_skew_pairs": pair_labels,
        },
    }
    verifiers_dict["parallax"] = parallax_handoff

    return {
        "protocol": protocol_str,
        "hot_path_coupled": False,
        "evidence_tier": "E1_SEARCH_PRIOR_ONLY",
        "total_priors_scanned": len(raw_priors),
        "matched_priors_count": len(matched_rows),
        "top_function_priors": top_priors,
        "sheaf_inconsistency_hotspots": top_hotspots,
        "cross_protocol_contagion_pairs": contagion_pairs,
        "supra_diim_summary": supra_summary,
        "parallax_handoff": parallax_handoff,
        "verifiers": verifiers_dict,
    }


def compute_ordered_8subset_ptb_synergy(
    subset_payoffs: Mapping[int, float],
    step_labels: Sequence[str] = ("flash_loan", "oracle_or_swap", "liquidate_or_repay"),
) -> Dict[str, Any]:
    """Evaluate all 2^3 = 8 subsets of a fixed-order 3-step PTB candidate (M5: I1 ^ I2 -> bot).

    Bitmask encoding preserves strict execution order (bit 0 = step 0, bit 1 = step 1, bit 2 = step 2):
    0b000 (0) .. 0b111 (7). Computes pairwise discrete interactions:
        Delta_ij(S) = v(S u {i, j}) - v(S u {i}) - v(S u {j}) + v(S)
    and 3-way emergent composition synergy Delta_012, plus Banzhaf marginals.
    Strictly returns a bounded E1 search prior in [0.0, 0.20] (never an E2/E3 proof).
    """
    if len(step_labels) != 3:
        raise ValueError("Ordered 8-subset synergy requires exactly 3 ordered PTB steps")
    v: Dict[int, float] = {}
    for mask in range(8):
        raw_val = float(subset_payoffs.get(mask, 0.0))
        if not math.isfinite(raw_val):
            raise ValueError(f"Non-finite subset payoff at mask {mask:#05b}")
        v[mask] = raw_val

    # Pairwise discrete synergies Delta_ij(S) for S in {empty, {k}}
    pairwise: Dict[str, float] = {}
    pairs = ((0, 1, 2), (0, 2, 1), (1, 2, 0))
    for i, j, k in pairs:
        bi, bj, bk = (1 << i), (1 << j), (1 << k)
        d_empty = v[bi | bj] - v[bi] - v[bj] + v[0]
        d_with_k = v[bi | bj | bk] - v[bi | bk] - v[bj | bk] + v[bk]
        pairwise[f"{step_labels[i]}_x_{step_labels[j]}_at_empty"] = d_empty
        pairwise[f"{step_labels[i]}_x_{step_labels[j]}_with_{step_labels[k]}"] = d_with_k

    # 3-way Möbius / emergent synergy: non-zero only when all 3 steps together break an invariant
    delta_012 = v[7] - (v[3] + v[5] + v[6]) + (v[1] + v[2] + v[4]) - v[0]

    # Banzhaf marginal contributions across the 4 coalitions without step i
    banzhaf: Dict[str, float] = {}
    for i in range(3):
        bi = 1 << i
        coalitions = [m for m in range(8) if not (m & bi)]
        banzhaf[step_labels[i]] = sum(v[m | bi] - v[m] for m in coalitions) / 4.0

    max_emergent = max([0.0, delta_012, *pairwise.values()])
    scale = max(1.0, abs(v[7]), max(abs(x) for x in v.values()))
    bounded_e1_prior = min(0.20, max(0.0, 0.20 * (max_emergent / scale)))

    return {
        "ordered_steps": list(step_labels),
        "subset_count": 8,
        "pairwise_interactions": pairwise,
        "emergent_three_step_synergy": delta_012,
        "banzhaf_attribution": banzhaf,
        "is_emergent_composition_break": bool(max_emergent > 1e-9 and max(v[1], v[2], v[4]) <= 1e-9),
        "bounded_e1_prior": bounded_e1_prior,
        "evidence_class": "E1_SEARCH_PRIOR_ONLY",
    }




