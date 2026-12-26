"""High-Performance 29k-Node 8-Operator Proactive Leontief / Sheaf / Synergy Worker.

Executes ALL 8 coupled mathematical operators on the SAME dated CPG Arrow snapshot
(`kuzu_cpg_projection.arrow`, ~29,196 Sui Move nodes) in O(N + |E|) memory and time
(zero O(N^2) dense allocations), supporting both Jetson Orin CUDA 13.2 FP64 (`cuSPARSE`
via PyTorch) and standalone CPU vectorized NumPy CSR FP64 fallback:

  1. Sparse-Leontief Primal `(I - alpha A) x = d` & Adjoint `(I - alpha A^T) y = c`
     with all 5 numerical Guards (`rho < 1-1e-10`, `kappa <= 1e12` + `cond_warn_e1 > 1e6`,
     non-negativity, norm-consistent L1 & Linf residuals <= 1e-9, `A[target, source]`).
  2. Sparse 3-Layer Supra-DIIM (`L_liq x L_orc x L_obj`, `gamma_crit = 0.5114`).
  3. Sparse Monotone Eisenberg-Noe Active-Set Clearing with incremental deficit `Delta D`
     and explicit `truncated: bool`.
  4. Periodically Re-Anchored Sherman-Morrison-Woodbury Rank-1 Update (`|denom| >= 1e-6`,
     norm-consistent Guard 4, `M = 16` re-solve).
  5. Sparse O(h * |E|) Tropical Max-Plus (`W_ij = log(g_ij) < 0`, `h = 1..8`).
  6. RedHerring Sink-Distance Barrier (`d_PGQ(i, S_econ)` via O(N + |E|) reverse BFS,
     separating `0`, finite hops, and `inf -> p_eff = 0`).
  7. Multi-D Cellular Sheaf Coboundary + Edge-Sparse Three-Factor Hebbian Guard
     (`UNPROVEN != FALSIFIED`) + Fixed-Share Discounted Prequential Hedge (`label_time < tick`,
     `alpha_share = 0.08`, `gamma = 0.95`, `w_min = 0.05`, 30-run promotion gate).
  8. Vectorized Ordered 8-Subset PTB Synergy & Banzhaf Attribution (`M5: I1 ^ I2 -> bot`,
     strict call ordering, `bounded_e1_prior <= 0.20`).

Also computes an honest offline baseline comparison (`combined_8op` vs `uniform`, `degree`,
and `leontief_only`: MRR, Recall@10, Noise-Suppression Rate) and emits backward-compatible
`domain_gap_hypotheses.json` for `edge_memory/sync_unified_multi_graph.py` ingestion.
"""

from __future__ import annotations

import argparse
from collections import deque
from datetime import datetime, timezone
import hashlib
import json
import math
import os
import pathlib
import sys
import tempfile
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pyarrow.ipc as ipc

try:
    import torch
except ImportError:  # pragma: no cover - CPU-only environments without PyTorch
    torch = None  # type: ignore[assignment]

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from research.quality_atlas.release_learning import (  # noqa: E402
    FixedShareDiscountedHedgeCalibrator,
    passes_out_of_sample_promotion_gate,
)

SUPRA_DIIM_GAMMA_CRIT: float = 0.5114
CONDITION_BOUND_MAX: float = 1e12
CONDITION_WARN_E1_THRESHOLD: float = 1e6
E1_PRIOR_CAP: float = 0.20

NOISE_TOKENS = (
    "string_tools",
    "table_queue",
    "object_bag",
    "object_table",
    "linked_table",
    "kiosk",
    "vec_set",
    "vec_map",
    "test_only",
    "display",
    "utf8",
    "ascii",
    "event",
    "getter",
    "view",
    "constants",
    "error",
    "version",
    "new_unknown",
)

VALUE_OP_TOKENS = (
    "swap",
    "borrow",
    "repay",
    "liquidat",
    "flash",
    "withdraw",
    "deposit",
    "mint",
    "redeem",
    "burn",
    "price",
    "oracle",
    "stake",
    "unstake",
    "claim",
    "order",
    "settle",
    "margin",
    "collateral",
    "vault",
    "pool",
    "bridge",
    "transfer",
)

ORACLE_TOKENS = ("price", "oracle", "pyth", "supra", "clock", "feed", "twap", "fresh", "margin", "collateral")
OBJECT_TOKENS = ("withdraw", "admin", "cap", "owner", "set_", "update_", "vault", "bridge", "upgrade", "object", "shared")
LIQUIDITY_TOKENS = ("flash", "borrow", "repay", "liquidat", "swap", "pool", "deposit", "mint", "redeem", "burn", "stake")


class _SparseOperator:
    """Vectorized O(N + nnz) sparse matrix-vector backend (CUDA cuSPARSE FP64 or NumPy FP64)."""

    def __init__(
        self,
        n: int,
        rows: np.ndarray,
        cols: np.ndarray,
        vals: np.ndarray,
        *,
        use_cuda: bool = False,
    ) -> None:
        self.n = int(n)
        self.rows = np.asarray(rows, dtype=np.int64)
        self.cols = np.asarray(cols, dtype=np.int64)
        self.vals = np.asarray(vals, dtype=np.float64)
        self.use_cuda = bool(use_cuda and torch is not None and torch.cuda.is_available())
        self.device = torch.device("cuda:0") if self.use_cuda else None
        self._a_csr = None
        self._at_csr = None
        if self.use_cuda and self.n > 0:
            if self.vals.size > 0:
                idx = torch.tensor(np.vstack([self.rows, self.cols]), dtype=torch.int64, device=self.device)
                v_t = torch.tensor(self.vals, dtype=torch.float64, device=self.device)
                self._a_csr = (
                    torch.sparse_coo_tensor(idx, v_t, size=(self.n, self.n), dtype=torch.float64, device=self.device)
                    .coalesce()
                    .to_sparse_csr()
                )
                idx_t = torch.stack([idx[1], idx[0]])
                self._at_csr = (
                    torch.sparse_coo_tensor(idx_t, v_t, size=(self.n, self.n), dtype=torch.float64, device=self.device)
                    .coalesce()
                    .to_sparse_csr()
                )
            else:
                empty_idx = torch.zeros((2, 0), dtype=torch.int64, device=self.device)
                empty_v = torch.zeros((0,), dtype=torch.float64, device=self.device)
                self._a_csr = torch.sparse_coo_tensor(
                    empty_idx, empty_v, size=(self.n, self.n), dtype=torch.float64, device=self.device
                ).coalesce().to_sparse_csr()
                self._at_csr = self._a_csr

    def matvec_np(self, x: np.ndarray) -> np.ndarray:
        if self.n == 0 or self.vals.size == 0:
            return np.zeros(self.n, dtype=np.float64)
        return np.bincount(self.rows, weights=self.vals * x[self.cols], minlength=self.n).astype(np.float64, copy=False)

    def rmatvec_np(self, y: np.ndarray) -> np.ndarray:
        if self.n == 0 or self.vals.size == 0:
            return np.zeros(self.n, dtype=np.float64)
        return np.bincount(self.cols, weights=self.vals * y[self.rows], minlength=self.n).astype(np.float64, copy=False)

    def matvec_torch(self, x_t: Any) -> Any:
        if self.n == 0 or self.vals.size == 0:
            return torch.zeros(self.n, dtype=torch.float64, device=self.device)
        return torch.mv(self._a_csr, x_t)

    def rmatvec_torch(self, y_t: Any) -> Any:
        if self.n == 0 or self.vals.size == 0:
            return torch.zeros(self.n, dtype=torch.float64, device=self.device)
        return torch.mv(self._at_csr, y_t)

    def row_sums(self) -> np.ndarray:
        if self.n == 0 or self.vals.size == 0:
            return np.zeros(self.n, dtype=np.float64)
        return np.bincount(self.rows, weights=self.vals, minlength=self.n).astype(np.float64, copy=False)

    def col_sums(self) -> np.ndarray:
        if self.n == 0 or self.vals.size == 0:
            return np.zeros(self.n, dtype=np.float64)
        return np.bincount(self.cols, weights=self.vals, minlength=self.n).astype(np.float64, copy=False)

    def diagonal(self) -> np.ndarray:
        diag = np.zeros(self.n, dtype=np.float64)
        if self.vals.size == 0:
            return diag
        mask = self.rows == self.cols
        if np.any(mask):
            np.add.at(diag, self.rows[mask], self.vals[mask])
        return diag


def _norm_consistent_residuals(residual: np.ndarray, rhs: np.ndarray) -> Tuple[float, float]:
    r_l1 = float(np.sum(np.abs(residual)))
    d_l1 = max(float(np.sum(np.abs(rhs))), 1.0)
    r_linf = float(np.max(np.abs(residual))) if residual.size else 0.0
    d_linf = max(float(np.max(np.abs(rhs))) if rhs.size else 0.0, 1.0)
    return r_l1 / d_l1, r_linf / d_linf


def _power_iter_spectral_radius(matvec_fn, n: int, *, num_iters: int = 40) -> float:
    if n == 0:
        return 0.0
    v = np.full(n, 1.0 / math.sqrt(n), dtype=np.float64)
    rho = 0.0
    for _ in range(num_iters):
        w = matvec_fn(v)
        nw = float(np.linalg.norm(w))
        if not math.isfinite(nw):
            raise ValueError("Non-finite norm in spectral radius power iteration")
        if nw <= 1e-30:
            return 0.0
        rho = float(np.dot(v, w) / max(float(np.dot(v, v)), 1e-30))
        v = w / nw
    return max(0.0, rho)


def _solve_neumann_sparse(
    op: _SparseOperator,
    rhs: np.ndarray,
    *,
    alpha: float,
    transpose: bool = False,
    max_iters: int = 200,
    tol: float = 1e-9,
) -> Tuple[np.ndarray, int, float, float, np.ndarray, np.ndarray]:
    """Solve (I - alpha A) x = rhs (or transpose) with norm-consistent L1 & Linf Guard 4."""
    d_np = np.asarray(rhs, dtype=np.float64)
    if op.use_cuda:
        d_t = torch.tensor(d_np, dtype=torch.float64, device=op.device)
        x_t = d_t.clone()
        term_t = d_t.clone()
        fo_t = torch.zeros_like(d_t)
        so_t = torch.zeros_like(d_t)
        mv = op.rmatvec_torch if transpose else op.matvec_torch
        d_l1 = max(float(torch.sum(torch.abs(d_t)).item()), 1.0)
        d_linf = max(float(torch.max(torch.abs(d_t)).item()) if d_t.numel() else 0.0, 1.0)
        iters = 0
        for k in range(1, max_iters + 1):
            term_t = alpha * mv(term_t)
            if k == 1:
                fo_t = term_t.clone()
            elif k == 2:
                so_t = term_t.clone()
            x_t = x_t + term_t
            iters = k
            if k % 5 == 0 or k == max_iters:
                res_t = (x_t - alpha * mv(x_t)) - d_t
                rel_l1 = float(torch.sum(torch.abs(res_t)).item()) / d_l1
                rel_linf = float(torch.max(torch.abs(res_t)).item()) / d_linf if res_t.numel() else 0.0
                if math.isfinite(rel_l1) and math.isfinite(rel_linf) and rel_l1 <= tol and rel_linf <= tol:
                    return (
                        x_t.cpu().numpy(),
                        iters,
                        rel_l1,
                        rel_linf,
                        fo_t.cpu().numpy(),
                        so_t.cpu().numpy(),
                    )
        res_t = (x_t - alpha * mv(x_t)) - d_t
        rel_l1 = float(torch.sum(torch.abs(res_t)).item()) / d_l1
        rel_linf = float(torch.max(torch.abs(res_t)).item()) / d_linf if res_t.numel() else 0.0
        return (
            x_t.cpu().numpy(),
            iters,
            rel_l1,
            rel_linf,
            fo_t.cpu().numpy(),
            so_t.cpu().numpy(),
        )

    mv_np = op.rmatvec_np if transpose else op.matvec_np
    x = d_np.copy()
    term = d_np.copy()
    first_order = np.zeros_like(d_np)
    second_order = np.zeros_like(d_np)
    iters = 0
    for k in range(1, max_iters + 1):
        term = alpha * mv_np(term)
        if k == 1:
            first_order = term.copy()
        elif k == 2:
            second_order = term.copy()
        x = x + term
        iters = k
        if k % 5 == 0 or k == max_iters:
            res = (x - alpha * mv_np(x)) - d_np
            rel_l1, rel_linf = _norm_consistent_residuals(res, d_np)
            if math.isfinite(rel_l1) and math.isfinite(rel_linf) and rel_l1 <= tol and rel_linf <= tol:
                return x, iters, rel_l1, rel_linf, first_order, second_order
    res = (x - alpha * mv_np(x)) - d_np
    rel_l1, rel_linf = _norm_consistent_residuals(res, d_np)
    return x, iters, rel_l1, rel_linf, first_order, second_order


def _solve_sparse_supra_diim_3layer(
    op_liq: _SparseOperator,
    op_orc: _SparseOperator,
    op_obj: _SparseOperator,
    shock_base: np.ndarray,
    *,
    inter_layer_omega: float = 0.18,
    resilience_k: float = 0.45,
    lag_b_scale: float = 0.12,
    c_max: float = 1.0,
    steps: int = 24,
) -> Dict[str, Any]:
    """O(N + nnz) 3-Layer Supra-DIIM solver over (L_liq x L_orc x L_obj) without dense (3N x 3N) blocks."""
    n = op_liq.n
    if n == 0:
        empty = np.zeros(0, dtype=np.float64)
        return {
            "protocol_inoperability": empty,
            "q_layers": {"L_liq": empty, "L_orc": empty, "L_obj": empty},
            "spectral_radius_supra": 0.0,
            "gamma_crit": SUPRA_DIIM_GAMMA_CRIT,
            "supercritical_cascade": False,
            "scale_factor": 1.0,
        }

    u0 = np.clip(shock_base, 0.0, c_max)
    u1 = np.clip(shock_base * 0.50, 0.0, c_max)
    u2 = np.clip(shock_base * 0.25, 0.0, c_max)
    omega = float(inter_layer_omega)

    # Exact column sums of 3x3 block matrix [[M1, wI, wI], [wI, M2, wI], [wI, wI, M3]] in O(N + nnz)
    col_sums_3l = np.concatenate([
        op_liq.col_sums() + 2.0 * omega,
        op_orc.col_sums() + 2.0 * omega,
        op_obj.col_sums() + 2.0 * omega,
    ])
    max_col = float(np.max(col_sums_3l)) if col_sums_3l.size else 0.0
    scale = (0.88 / max_col) if max_col >= 0.92 else 1.0

    def _supra_mv_np(z: np.ndarray) -> np.ndarray:
        z0, z1, z2 = z[:n], z[n : 2 * n], z[2 * n :]
        out0 = scale * (op_liq.matvec_np(z0) + omega * (z1 + z2))
        out1 = scale * (op_orc.matvec_np(z1) + omega * (z0 + z2))
        out2 = scale * (op_obj.matvec_np(z2) + omega * (z0 + z1))
        return np.concatenate([out0, out1, out2])

    rho_supra = _power_iter_spectral_radius(_supra_mv_np, 3 * n, num_iters=24)

    k_val = float(np.clip(resilience_k, 0.05, 0.95))
    b_val = float(lag_b_scale)
    q0_prev = np.zeros(n, dtype=np.float64)
    q1_prev = np.zeros(n, dtype=np.float64)
    q2_prev = np.zeros(n, dtype=np.float64)
    q0 = np.clip(k_val * u0, 0.0, c_max)
    q1 = np.clip(k_val * u1, 0.0, c_max)
    q2 = np.clip(k_val * u2, 0.0, c_max)

    if op_liq.use_cuda:
        u0_t = torch.tensor(u0, dtype=torch.float64, device=op_liq.device)
        u1_t = torch.tensor(u1, dtype=torch.float64, device=op_liq.device)
        u2_t = torch.tensor(u2, dtype=torch.float64, device=op_liq.device)
        q0_p = torch.zeros(n, dtype=torch.float64, device=op_liq.device)
        q1_p = torch.zeros(n, dtype=torch.float64, device=op_liq.device)
        q2_p = torch.zeros(n, dtype=torch.float64, device=op_liq.device)
        q0_t = torch.clamp(k_val * u0_t, 0.0, c_max)
        q1_t = torch.clamp(k_val * u1_t, 0.0, c_max)
        q2_t = torch.clamp(k_val * u2_t, 0.0, c_max)
        for _ in range(max(1, int(steps))):
            a0 = scale * (op_liq.matvec_torch(q0_t) + omega * (q1_t + q2_t))
            a1 = scale * (op_orc.matvec_torch(q1_t) + omega * (q0_t + q2_t))
            a2 = scale * (op_obj.matvec_torch(q2_t) + omega * (q0_t + q1_t))
            n0 = torch.clamp((1.0 - k_val) * q0_t + k_val * a0 + (k_val * b_val) * q0_p + k_val * u0_t, 0.0, c_max)
            n1 = torch.clamp((1.0 - k_val) * q1_t + k_val * a1 + (k_val * b_val) * q1_p + k_val * u1_t, 0.0, c_max)
            n2 = torch.clamp((1.0 - k_val) * q2_t + k_val * a2 + (k_val * b_val) * q2_p + k_val * u2_t, 0.0, c_max)
            q0_p, q1_p, q2_p = q0_t, q1_t, q2_t
            q0_t, q1_t, q2_t = n0, n1, n2
        q0, q1, q2 = q0_t.cpu().numpy(), q1_t.cpu().numpy(), q2_t.cpu().numpy()
    else:
        for _ in range(max(1, int(steps))):
            a0 = scale * (op_liq.matvec_np(q0) + omega * (q1 + q2))
            a1 = scale * (op_orc.matvec_np(q1) + omega * (q0 + q2))
            a2 = scale * (op_obj.matvec_np(q2) + omega * (q0 + q1))
            n0 = np.clip((1.0 - k_val) * q0 + k_val * a0 + (k_val * b_val) * q0_prev + k_val * u0, 0.0, c_max)
            n1 = np.clip((1.0 - k_val) * q1 + k_val * a1 + (k_val * b_val) * q1_prev + k_val * u1, 0.0, c_max)
            n2 = np.clip((1.0 - k_val) * q2 + k_val * a2 + (k_val * b_val) * q2_prev + k_val * u2, 0.0, c_max)
            q0_prev, q1_prev, q2_prev = q0, q1, q2
            q0, q1, q2 = n0, n1, n2

    node_inop = (q0 + q1 + q2) / 3.0
    max_inop = float(np.max(node_inop)) if n > 0 else 0.0
    return {
        "protocol_inoperability": node_inop,
        "q_layers": {"L_liq": q0, "L_orc": q1, "L_obj": q2},
        "spectral_radius_supra": rho_supra,
        "gamma_crit": SUPRA_DIIM_GAMMA_CRIT,
        "supercritical_cascade": bool(rho_supra >= SUPRA_DIIM_GAMMA_CRIT or max_inop >= SUPRA_DIIM_GAMMA_CRIT),
        "scale_factor": scale,
    }


def _solve_sparse_eisenberg_noe_clearing(
    rows_target: np.ndarray,
    cols_source: np.ndarray,
    raw_vals: np.ndarray,
    n: int,
    shock: np.ndarray,
    *,
    prior_deficits: Optional[np.ndarray] = None,
    max_iters: int = 200,
    tol: float = 1e-10,
) -> Dict[str, Any]:
    """O(N + nnz) monotone Eisenberg-Noe clearing p* = min(p_bar, max(0, e + Pi^T p*)) with incremental Delta D."""
    if n == 0:
        empty = np.zeros(0, dtype=np.float64)
        return {
            "clearing_vector_p": empty,
            "deficits": empty,
            "incremental_delta_d": empty,
            "total_deficit": 0.0,
            "total_incremental_delta_d": 0.0,
            "defaulted_count": 0,
            "iterations": 0,
            "converged": True,
            "truncated": False,
        }

    # Pi = row-normalized A^T => edge (u -> v) carries liability share A[v, u] / max(1, sum_v' A[v', u])
    out_sums = np.bincount(cols_source, weights=raw_vals, minlength=n).astype(np.float64, copy=False) if raw_vals.size else np.zeros(n, dtype=np.float64)
    denom_src = np.where(out_sums > 1.0, out_sums, 1.0)
    pi_vals = raw_vals / denom_src[cols_source] if raw_vals.size else np.zeros(0, dtype=np.float64)

    p_bar = np.maximum(1.0, shock * 10.0)
    e_vec = np.maximum(0.5, 5.0 - shock * 4.0)
    p_curr = p_bar.copy()
    converged = False
    iters = 0
    for it in range(1, max_iters + 1):
        iters = it
        inflow = (
            e_vec + np.bincount(rows_target, weights=pi_vals * p_curr[cols_source], minlength=n)
            if pi_vals.size
            else e_vec
        )
        p_next = np.minimum(p_bar, np.maximum(0.0, inflow))
        if float(np.max(np.abs(p_next - p_curr))) <= tol:
            p_curr = p_next
            converged = True
            break
        p_curr = p_next

    deficits = np.maximum(0.0, p_bar - p_curr)
    if prior_deficits is not None and len(prior_deficits) == n:
        prev_d = np.maximum(0.0, np.asarray(prior_deficits, dtype=np.float64))
        incremental_delta_d = np.maximum(0.0, deficits - prev_d)
    else:
        incremental_delta_d = deficits.copy()

    return {
        "clearing_vector_p": p_curr,
        "deficits": deficits,
        "incremental_delta_d": incremental_delta_d,
        "total_deficit": float(np.sum(deficits)),
        "total_incremental_delta_d": float(np.sum(incremental_delta_d)),
        "defaulted_count": int(np.sum(deficits > 1e-6)),
        "iterations": iters,
        "converged": converged,
        "truncated": bool(not converged),
    }


def _solve_sparse_woodbury_rank1(
    op: _SparseOperator,
    x_prev: np.ndarray,
    d_vec: np.ndarray,
    focus_idx: int,
    neighbor_idx: int,
    *,
    delta_weight: float = 0.02,
    alpha: float = 0.85,
    update_count: int = 1,
    max_rank1_updates: int = 16,
    tol: float = 1e-9,
) -> Dict[str, Any]:
    """O(N + nnz) Sherman-Morrison-Woodbury rank-1 update with |denom|>=1e-6, L1+Linf Guard 4, M=16 re-anchor."""
    n = op.n
    if n < 2 or focus_idx == neighbor_idx:
        return {
            "x_updated": x_prev.copy(),
            "delta_x": np.zeros(n, dtype=np.float64),
            "woodbury_denom": 1.0,
            "residual_rel_l1": 0.0,
            "residual_rel_linf": 0.0,
            "guard_4_passed": True,
            "needs_sparse_resolve": False,
            "sparse_resolved": False,
            "update_count": int(update_count),
            "max_rank1_updates": int(max_rank1_updates),
        }

    u = np.zeros(n, dtype=np.float64)
    v = np.zeros(n, dtype=np.float64)
    u[focus_idx] = 1.0
    v[neighbor_idx] = float(delta_weight)

    # Solve (I - alpha A) y = u in O(nnz)
    y = u.copy()
    term = u.copy()
    for _ in range(80):
        term = alpha * op.matvec_np(term)
        y = y + term
        if float(np.max(np.abs(term))) <= 1e-13:
            break

    denom = 1.0 - alpha * float(np.dot(v, y))
    denom_ok = math.isfinite(denom) and abs(denom) >= 1e-6
    rank1_limit_hit = int(update_count) >= int(max_rank1_updates)

    def _perturbed_mv(z: np.ndarray) -> np.ndarray:
        out = op.matvec_np(z)
        out[focus_idx] += float(delta_weight) * z[neighbor_idx]
        return out

    x_next = x_prev.copy()
    rel_l1 = float("inf")
    rel_linf = float("inf")
    guard4_ok = False

    if denom_ok and not rank1_limit_hit:
        scale = (alpha * float(np.dot(v, x_prev))) / denom
        x_cand = x_prev + scale * y
        if np.all(np.isfinite(x_cand)) and float(np.min(x_cand)) >= -1e-9:
            x_next = np.maximum(0.0, x_cand)
            res = (x_next - alpha * _perturbed_mv(x_next)) - d_vec
            rel_l1, rel_linf = _norm_consistent_residuals(res, d_vec)
            guard4_ok = math.isfinite(rel_l1) and math.isfinite(rel_linf) and rel_l1 <= tol and rel_linf <= tol

    needs_sparse_resolve = bool((not denom_ok) or rank1_limit_hit or (not guard4_ok))
    sparse_resolved = False
    if needs_sparse_resolve:
        x_f = d_vec.copy()
        t_f = d_vec.copy()
        for k in range(1, 201):
            t_f = alpha * _perturbed_mv(t_f)
            x_f = x_f + t_f
            if k % 5 == 0 or k == 200:
                res_f = (x_f - alpha * _perturbed_mv(x_f)) - d_vec
                rel_l1, rel_linf = _norm_consistent_residuals(res_f, d_vec)
                if rel_l1 <= tol and rel_linf <= tol:
                    break
        x_next = np.maximum(0.0, x_f)
        res_f = (x_next - alpha * _perturbed_mv(x_next)) - d_vec
        rel_l1, rel_linf = _norm_consistent_residuals(res_f, d_vec)
        guard4_ok = math.isfinite(rel_l1) and math.isfinite(rel_linf) and rel_l1 <= tol and rel_linf <= tol
        sparse_resolved = True

    return {
        "x_updated": x_next,
        "delta_x": x_next - x_prev,
        "woodbury_denom": denom,
        "residual_rel_l1": rel_l1,
        "residual_rel_linf": rel_linf,
        "guard_4_passed": guard4_ok,
        "needs_sparse_resolve": needs_sparse_resolve,
        "sparse_resolved": sparse_resolved,
        "update_count": int(update_count),
        "max_rank1_updates": int(max_rank1_updates),
    }


def _solve_sparse_max_plus_tropical(
    rows_target: np.ndarray,
    cols_source: np.ndarray,
    vals: np.ndarray,
    n: int,
    *,
    max_hops: int = 4,
) -> Dict[str, Any]:
    """O(h * |E|) Sparse Max-Plus Tropical solver in O(N) memory with strict W_ij = log(g_ij) < 0."""
    hops = max(1, min(8, int(max_hops)))
    if n == 0 or vals.size == 0:
        return {
            "row_max_log": np.full(n, -np.inf, dtype=np.float64),
            "attenuated_gains": np.zeros(n, dtype=np.float64),
            "max_edge_log_weight": float("-inf"),
            "all_edges_non_positive": True,
            "hops_evaluated": 0,
            "nnz_edges": 0,
        }

    non_diag = rows_target != cols_source
    r_e = rows_target[non_diag]
    c_e = cols_source[non_diag]
    v_e = vals[non_diag]
    if v_e.size == 0:
        return {
            "row_max_log": np.full(n, -np.inf, dtype=np.float64),
            "attenuated_gains": np.zeros(n, dtype=np.float64),
            "max_edge_log_weight": float("-inf"),
            "all_edges_non_positive": True,
            "hops_evaluated": 0,
            "nnz_edges": 0,
        }

    w_e = np.log(np.clip(v_e, 1e-12, 1.0 - 1e-6))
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

    gains = np.where(np.isfinite(best_log), np.exp(best_log), 0.0)
    return {
        "row_max_log": best_log,
        "attenuated_gains": gains,
        "max_edge_log_weight": float(np.max(w_e)),
        "all_edges_non_positive": bool(np.all(w_e < 0.0)),
        "hops_evaluated": hops_done,
        "nnz_edges": int(w_e.size),
    }


def _compute_reverse_bfs_sink_distances(
    rows_target: np.ndarray,
    cols_source: np.ndarray,
    n: int,
    sink_mask: np.ndarray,
) -> np.ndarray:
    """O(N + |E|) exact shortest directed hop distance d(i, S_econ) along edges source -> target.

    Since A[target, source] stores target in `rows_target` and source in `cols_source`,
    grouping `cols_source` by `rows_target` gives reverse adjacency directly.
    """
    dists = np.full(n, np.inf, dtype=np.float64)
    if n == 0 or not np.any(sink_mask):
        return dists

    order = np.argsort(rows_target, kind="mergesort") if rows_target.size else np.zeros(0, dtype=np.int64)
    r_sorted = rows_target[order]
    c_sorted = cols_source[order]
    counts = np.bincount(r_sorted, minlength=n) if r_sorted.size else np.zeros(n, dtype=np.int64)
    indptr = np.zeros(n + 1, dtype=np.int64)
    np.cumsum(counts, out=indptr[1:])

    sinks = np.flatnonzero(sink_mask)
    dists[sinks] = 0.0
    queue: deque[int] = deque(int(s) for s in sinks.tolist())
    while queue:
        v = queue.popleft()
        next_d = dists[v] + 1.0
        start = int(indptr[v])
        end = int(indptr[v + 1])
        for idx in range(start, end):
            u = int(c_sorted[idx])
            if not math.isfinite(dists[u]):
                dists[u] = next_d
                queue.append(u)
    return dists


def _compute_vectorized_8subset_ptb_synergy(
    liq_s: np.ndarray,
    orc_s: np.ndarray,
    obj_s: np.ndarray,
    supra_inop: np.ndarray,
    missing_guards: np.ndarray,
) -> Dict[str, Any]:
    """O(N) vectorized ordered 2^3 = 8 subset PTB synergy & Banzhaf attribution (M5: I1 ^ I2 -> bot).

    Fixed execution order: bit 0 = flash_loan, bit 1 = oracle_or_swap, bit 2 = liquidate_or_repay.
    Matches `nonlinear_graph_engine.compute_ordered_8subset_ptb_synergy` to floating-point precision.
    """
    n = liq_s.size
    if n == 0:
        empty = np.zeros(0, dtype=np.float64)
        return {
            "bounded_e1_prior": empty,
            "delta_012": empty,
            "banzhaf_flash": empty,
            "banzhaf_oracle": empty,
            "banzhaf_liquidate": empty,
            "emergent_mask": np.zeros(0, dtype=bool),
            "emergent_count": 0,
        }

    guard_mult = np.where(missing_guards > 0, 1.35, 1.0)
    v0 = np.zeros(n, dtype=np.float64)
    v1 = 0.05 * liq_s
    v2 = 0.05 * orc_s
    v4 = 0.05 * obj_s
    v3 = 0.12 * (liq_s + orc_s)
    v5 = 0.12 * (liq_s + obj_s)
    v6 = 0.12 * (orc_s + obj_s)
    v7 = 0.25 * (liq_s + orc_s + obj_s) + 0.60 * supra_inop * (1.0 + liq_s + orc_s) * guard_mult

    # Pairwise discrete synergies Delta_ij(S) for S in {empty, {k}}
    d01_e = v3 - v1 - v2 + v0
    d01_k = v7 - v5 - v6 + v4
    d02_e = v5 - v1 - v4 + v0
    d02_k = v7 - v3 - v6 + v2
    d12_e = v6 - v2 - v4 + v0
    d12_k = v7 - v3 - v5 + v1

    # 3-way Möbius emergent composition synergy
    delta_012 = v7 - (v3 + v5 + v6) + (v1 + v2 + v4) - v0

    # Exact Banzhaf marginal contributions over the 4 coalitions without step i
    banzhaf_flash = 0.25 * ((v1 - v0) + (v3 - v2) + (v5 - v4) + (v7 - v6))
    banzhaf_oracle = 0.25 * ((v2 - v0) + (v3 - v1) + (v6 - v4) + (v7 - v5))
    banzhaf_liquidate = 0.25 * ((v4 - v0) + (v5 - v1) + (v6 - v2) + (v7 - v3))

    max_emergent = np.maximum.reduce([np.zeros(n, dtype=np.float64), delta_012, d01_e, d01_k, d02_e, d02_k, d12_e, d12_k])
    max_abs_v = np.maximum.reduce([np.ones(n, dtype=np.float64), np.abs(v1), np.abs(v2), np.abs(v3), np.abs(v4), np.abs(v5), np.abs(v6), np.abs(v7)])
    bounded_prior = np.clip(E1_PRIOR_CAP * (max_emergent / max_abs_v), 0.0, E1_PRIOR_CAP)
    emergent_mask = (delta_012 > 1e-6) & (max_emergent > np.maximum(np.maximum(v1, v2), v4))

    return {
        "bounded_e1_prior": bounded_prior,
        "delta_012": delta_012,
        "banzhaf_flash": banzhaf_flash,
        "banzhaf_oracle": banzhaf_oracle,
        "banzhaf_liquidate": banzhaf_liquidate,
        "emergent_mask": emergent_mask,
        "emergent_count": int(np.sum(emergent_mask)),
    }


def _evaluate_ranking_metrics(
    order: np.ndarray,
    relevant_mask: np.ndarray,
    noise_mask: np.ndarray,
    proto_ids: np.ndarray,
    top_k: int,
) -> Dict[str, float]:
    """Compute honest IR ranking metrics: protocol-stratified MRR, global first-hit RR, Recall@10, Noise-Suppression."""
    n = order.size
    if n == 0:
        return {
            "mrr": 0.0,
            "global_first_hit_rr": 0.0,
            "recall_at_10": 0.0,
            "recall_at_k": 0.0,
            "precision_at_10": 0.0,
            "noise_suppression_rate": 1.0,
        }

    rel_ordered = relevant_mask[order]
    noise_ordered = noise_mask[order]
    total_rel = int(np.sum(relevant_mask))
    k10 = min(10, n)
    kk = min(max(1, int(top_k)), n)

    hit_positions = np.flatnonzero(rel_ordered)
    global_rr = (1.0 / float(hit_positions[0] + 1)) if hit_positions.size else 0.0

    # Protocol-stratified MRR: mean over protocols that contain >= 1 relevant node
    if total_rel > 0:
        proto_ordered = proto_ids[order]
        unique_rel_protos = np.unique(proto_ids[relevant_mask])
        rrs: List[float] = []
        for p_id in unique_rel_protos:
            p_mask = proto_ordered == p_id
            p_rel = rel_ordered[p_mask]
            p_hits = np.flatnonzero(p_rel)
            if p_hits.size:
                rrs.append(1.0 / float(p_hits[0] + 1))
        mrr = float(math.fsum(rrs) / len(rrs)) if rrs else 0.0
    else:
        mrr = 0.0

    hits_10 = int(np.sum(rel_ordered[:k10]))
    hits_k = int(np.sum(rel_ordered[:kk]))
    recall_10 = (float(hits_10) / float(total_rel)) if total_rel > 0 else 0.0
    recall_k = (float(hits_k) / float(total_rel)) if total_rel > 0 else 0.0
    precision_10 = float(hits_10) / float(k10)
    noise_in_k = int(np.sum(noise_ordered[:kk]))
    noise_suppression = 1.0 - (float(noise_in_k) / float(kk))

    return {
        "mrr": round(mrr, 6),
        "global_first_hit_rr": round(global_rr, 6),
        "recall_at_10": round(recall_10, 6),
        "recall_at_k": round(recall_k, 6),
        "precision_at_10": round(precision_10, 6),
        "noise_suppression_rate": round(noise_suppression, 6),
    }


def _compute_baseline_comparison(
    combined_scores: np.ndarray,
    leontief_primal_x: np.ndarray,
    degree_scores: np.ndarray,
    relevant_mask: np.ndarray,
    noise_mask: np.ndarray,
    proto_ids: np.ndarray,
    *,
    top_k: int,
    ground_truth_kind: str,
) -> Dict[str, Any]:
    """Compare Combined 8-Op Forecast vs Uniform (20 deterministic seeds), Degree, and Leontief-Only."""
    n = combined_scores.size
    idx_tie = np.arange(n, dtype=np.int64)

    def _desc_order(scores: np.ndarray) -> np.ndarray:
        return np.lexsort((idx_tie, -scores))

    # Unbiased uniform baseline averaged across 20 deterministic permutations
    rng = np.random.default_rng(42)
    uniform_trials = [
        _evaluate_ranking_metrics(rng.permutation(n), relevant_mask, noise_mask, proto_ids, top_k)
        for _ in range(20)
    ]
    uniform_avg = {
        metric: round(math.fsum(t[metric] for t in uniform_trials) / len(uniform_trials), 6)
        for metric in ("mrr", "global_first_hit_rr", "recall_at_10", "recall_at_k", "precision_at_10", "noise_suppression_rate")
    }

    degree_res = _evaluate_ranking_metrics(_desc_order(degree_scores), relevant_mask, noise_mask, proto_ids, top_k)
    leontief_res = _evaluate_ranking_metrics(_desc_order(leontief_primal_x), relevant_mask, noise_mask, proto_ids, top_k)
    combined_res = _evaluate_ranking_metrics(_desc_order(combined_scores), relevant_mask, noise_mask, proto_ids, top_k)

    return {
        "ground_truth_kind": ground_truth_kind,
        "scenario_only": ground_truth_kind != "external_labels",
        "relevant_count": int(np.sum(relevant_mask)),
        "noise_count": int(np.sum(noise_mask)),
        "top_k_eval": int(min(max(1, top_k), max(1, n))),
        "baselines": {
            "uniform": uniform_avg,
            "degree": degree_res,
            "leontief_only": leontief_res,
            "combined_8op": combined_res,
        },
        "deltas_combined_vs": {
            "uniform": {
                "mrr_delta": round(combined_res["mrr"] - uniform_avg["mrr"], 6),
                "recall_at_10_delta": round(combined_res["recall_at_10"] - uniform_avg["recall_at_10"], 6),
                "noise_suppression_delta": round(combined_res["noise_suppression_rate"] - uniform_avg["noise_suppression_rate"], 6),
            },
            "degree": {
                "mrr_delta": round(combined_res["mrr"] - degree_res["mrr"], 6),
                "recall_at_10_delta": round(combined_res["recall_at_10"] - degree_res["recall_at_10"], 6),
                "noise_suppression_delta": round(combined_res["noise_suppression_rate"] - degree_res["noise_suppression_rate"], 6),
            },
            "leontief_only": {
                "mrr_delta": round(combined_res["mrr"] - leontief_res["mrr"], 6),
                "recall_at_10_delta": round(combined_res["recall_at_10"] - leontief_res["recall_at_10"], 6),
                "noise_suppression_delta": round(combined_res["noise_suppression_rate"] - leontief_res["noise_suppression_rate"], 6),
            },
        },
    }


DEFAULT_VM_CPG_ARROW = pathlib.Path("/srv/shadow/prod/data/memory/kuzu_cpg_projection.arrow")
DEFAULT_JETSON_CPG_ARROW = pathlib.Path("/home/or/shadow1/data/memory/kuzu_cpg_projection.arrow")
DEFAULT_VM_MEMORY_DIR = pathlib.Path("/srv/shadow/prod/data/memory")
DEFAULT_JETSON_OUTPUT = pathlib.Path("/home/or/shadow1/data/memory/shadow_ipc/domain_gap_hypotheses.json")


def _allowed_path_roots() -> Tuple[pathlib.Path, ...]:
    """Explicit allowlisted root directories for CLI/IO path containment (`pythonsecurity:S8707`)."""
    roots: List[pathlib.Path] = [
        _REPO_ROOT.resolve(),
        pathlib.Path("/home/or/shadow1").resolve(),
        pathlib.Path("/srv/shadow").resolve(),
        pathlib.Path("/opt/shadow").resolve(),
        pathlib.Path(tempfile.gettempdir()).resolve(),
    ]
    raw_data_root = os.environ.get("SHADOW_DATA_ROOT", "").strip()
    if raw_data_root and "\x00" not in raw_data_root:
        env_root = pathlib.Path(raw_data_root)
        if ".." not in env_root.parts:
            roots.append(env_root.resolve())
    return tuple(roots)


def resolve_cpg_arrow_path(
    cli_cpg_arrow: Optional[pathlib.Path] = None,
    *,
    env: Optional[Mapping[str, str]] = None,
    vm_default_path: pathlib.Path = DEFAULT_VM_CPG_ARROW,
    jetson_default_path: pathlib.Path = DEFAULT_JETSON_CPG_ARROW,
) -> pathlib.Path:
    """Resolve `kuzu_cpg_projection.arrow` using CLI > SHADOW_DATA_ROOT > in-VM > Jetson fallback."""
    if cli_cpg_arrow is not None:
        return pathlib.Path(cli_cpg_arrow)
    env_map = os.environ if env is None else env
    raw_root = str(env_map.get("SHADOW_DATA_ROOT", "")).strip()
    if raw_root:
        root = pathlib.Path(raw_root)
        mem_candidate = root / "memory" / "kuzu_cpg_projection.arrow"
        if mem_candidate.exists():
            return mem_candidate
        direct_candidate = root / "kuzu_cpg_projection.arrow"
        if direct_candidate.exists():
            return direct_candidate
        return mem_candidate
    if vm_default_path.exists():
        return vm_default_path
    return jetson_default_path


def resolve_output_path(
    cli_output: Optional[pathlib.Path] = None,
    *,
    env: Optional[Mapping[str, str]] = None,
    vm_memory_dir: pathlib.Path = DEFAULT_VM_MEMORY_DIR,
    jetson_default_path: pathlib.Path = DEFAULT_JETSON_OUTPUT,
) -> pathlib.Path:
    """Resolve `domain_gap_hypotheses.json` using CLI > SHADOW_DATA_ROOT > in-VM > Jetson fallback."""
    if cli_output is not None:
        return pathlib.Path(cli_output)
    env_map = os.environ if env is None else env
    raw_root = str(env_map.get("SHADOW_DATA_ROOT", "")).strip()
    if raw_root:
        root = pathlib.Path(raw_root)
        if (root / "memory").is_dir():
            return root / "memory" / "shadow_ipc" / "domain_gap_hypotheses.json"
        return root / "shadow_ipc" / "domain_gap_hypotheses.json"
    if vm_memory_dir.is_dir():
        return vm_memory_dir / "shadow_ipc" / "domain_gap_hypotheses.json"
    return jetson_default_path


def _resolve_allowed_path(path: pathlib.Path) -> pathlib.Path:
    """Resolve and validate a path against directory traversal (`pythonsecurity:S8707`)."""
    candidate = pathlib.Path(path)
    if "\x00" in str(candidate) or ".." in candidate.parts:
        raise ValueError(f"Unsafe path traversal rejected: {path}")
    resolved = candidate.resolve()
    for base in _allowed_path_roots():
        if resolved.is_relative_to(base):
            return resolved
    raise ValueError(f"Path outside allowed roots rejected: {path}")


def solve_cpg_gpu_leontief(
    cpg_arrow_path: pathlib.Path,
    output_path: pathlib.Path,
    alpha: float = 0.85,
    max_iters: int = 200,
    tol: float = 1e-9,
    top_k: int = 64,
    *,
    checkpoint_seq: Optional[int] = None,
    max_plus_hops: int = 4,
    beta_sink: float = 0.35,
    evidence_status: str = "UNPROVEN",
    modulatory_signal_g: float = 0.0,
    woodbury_update_count: int = 1,
    canonical_export: Optional[pathlib.Path] = None,
    delayed_labels: Optional[Sequence[Mapping[str, Any]]] = None,
    channel_briers: Optional[Mapping[str, Sequence[float]]] = None,
    relevant_targets: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Run all 8 coupled proactive operators on a single dated CPG Arrow snapshot in O(N + |E|) memory."""
    t_total0 = time.perf_counter()
    cpg_arrow_path = _resolve_allowed_path(cpg_arrow_path)
    output_path = _resolve_allowed_path(output_path)

    raw_arrow_bytes = cpg_arrow_path.read_bytes()
    snapshot_sha256 = hashlib.sha256(raw_arrow_bytes).hexdigest()
    canonical_generation = None
    if canonical_export is not None:
        from scripts.ops.run_jetson_cuda_leontief_worker import (
            read_canonical_leontief_generation,
        )

        canonical_generation = read_canonical_leontief_generation(canonical_export)
        snapshot_sha256 = str(canonical_generation["snapshot_sha256"])

    try:
        with ipc.open_stream(str(cpg_arrow_path)) as reader:
            tbl = reader.read_all()
    except Exception:
        with ipc.open_file(str(cpg_arrow_path)) as reader:
            tbl = reader.read_all()

    schema_meta = tbl.schema.metadata or {}
    meta_cp = schema_meta.get(b"checkpoint_seq")
    if checkpoint_seq is not None:
        eff_checkpoint_seq = int(checkpoint_seq)
    elif meta_cp is not None and meta_cp.decode("utf-8", errors="ignore").strip().isdigit():
        eff_checkpoint_seq = int(meta_cp.decode("utf-8", errors="ignore").strip())
    else:
        eff_checkpoint_seq = int(os.environ.get("SHADOW_MAINNET_CHECKPOINT") or os.environ.get("SHADOW_MOVY_CHECKPOINT") or "341905794")

    imported_at_iso = datetime.now(timezone.utc).isoformat()
    imported_at_unix = int(time.time())
    describes_code_at = f"checkpoint:{eff_checkpoint_seq}"
    modeled_effect_lag = "1_tick"

    n = int(tbl.num_rows)
    col_names = set(tbl.column_names)
    target_keys = [str(x or "") for x in tbl["target_key"].to_pylist()] if "target_key" in col_names else [f"node_{i}" for i in range(n)]
    fn_names = [str(x or "") for x in tbl["function_name"].to_pylist()] if "function_name" in col_names else [""] * n
    defect_tags = [str(x or "") for x in tbl["defect_tags"].to_pylist()] if "defect_tags" in col_names else [""] * n
    v_boosts = [float(x or 0.0) for x in tbl["vector_boost"].to_pylist()] if "vector_boost" in col_names else [0.0] * n
    sem_links = [str(x if x is not None else "") for x in tbl["cpg_semantic_links"].to_pylist()] if "cpg_semantic_links" in col_names else [""] * n

    d_vec = np.full(n, 0.04, dtype=np.float64)
    c_vec = np.full(n, 0.04, dtype=np.float64)
    req_masks = np.zeros(n, dtype=np.int32)
    has_masks = np.zeros(n, dtype=np.int32)
    is_noise = np.zeros(n, dtype=bool)
    is_value = np.zeros(n, dtype=bool)
    has_defect = np.zeros(n, dtype=bool)
    is_oracle_node = np.zeros(n, dtype=bool)
    is_object_node = np.zeros(n, dtype=bool)

    proto_buckets_active: Dict[str, List[int]] = {}
    proto_buckets_noise: Dict[str, List[int]] = {}
    all_protos: Dict[str, int] = {}
    proto_ids = np.zeros(n, dtype=np.int32)
    defect_clusters: Dict[str, List[int]] = {}

    for i in range(n):
        tk, fn, dt, sl = target_keys[i], fn_names[i], defect_tags[i], sem_links[i]
        vb = max(0.0, min(5.0, v_boosts[i])) if math.isfinite(v_boosts[i]) else 0.0
        low = f"{tk}::{fn}::{dt}".lower()
        sl_low = sl.lower()
        proto = (tk.split("::")[0] if "::" in tk else tk).strip().lower().replace("-", "_") or "global"
        if proto not in all_protos:
            all_protos[proto] = len(all_protos)
        proto_ids[i] = all_protos[proto]

        if any(k in low for k in NOISE_TOKENS):
            is_noise[i] = True
            d_vec[i] = 0.005
            c_vec[i] = 0.001
            proto_buckets_noise.setdefault(proto, []).append(i)
        else:
            has_val = any(k in low for k in VALUE_OP_TOKENS)
            has_def = bool(dt.strip() and dt.strip().lower() not in ("none", "[]", "{}"))
            has_defect[i] = has_def
            if any(k in low for k in ORACLE_TOKENS):
                is_oracle_node[i] = True
            if any(k in low for k in OBJECT_TOKENS):
                is_object_node[i] = True
            if has_val or has_def:
                is_value[i] = True
                d_vec[i] = 0.65 + (0.45 if has_val else 0.0) + (0.35 if has_def else 0.0) + 0.15 * vb
                c_vec[i] = 0.80 + (0.50 if has_val else 0.0) + (0.40 if has_def else 0.0) + 0.20 * vb
            else:
                d_vec[i] = 0.08 + 0.05 * vb
                c_vec[i] = 0.08 + 0.05 * vb

            rm = 0
            if any(k in low for k in ("flash", "borrow", "repay", "liquidat")):
                rm |= 1
            if any(k in low for k in ("price", "oracle", "collateral", "margin", "swap")):
                rm |= 2
            if any(k in low for k in ("swap", "mint", "redeem", "burn", "fee", "interest", "pool", "vault")):
                rm |= 4
            if any(k in low for k in ("withdraw", "admin", "set_", "update_", "transfer", "bridge")):
                rm |= 8
            hm = 0
            if "repay" in sl_low or "receipt" in sl_low:
                hm |= 1
            if "pyth" in sl_low or "clock" in sl_low or "fresh" in sl_low:
                hm |= 2
            if "checked" in sl_low or "assert" in sl_low:
                hm |= 4
            if "cap" in sl_low or "owner" in sl_low:
                hm |= 8
            req_masks[i] = rm
            has_masks[i] = hm
            proto_buckets_active.setdefault(proto, []).append(i)
            if has_def:
                tag = dt.split(",")[0].strip().lower()[:40]
                defect_clusters.setdefault(tag, []).append(i)

    # Build sparse directed graph in strict A[target, source] orientation (row = target, col = source).
    # Non-noise active functions form economic/control paths; utility/noise helpers can be called BY
    # active functions (source=active -> target=noise) or call other utilities, never reaching S_econ.
    rows_target: List[int] = []
    cols_source: List[int] = []
    w_liq_list: List[float] = []
    w_orc_list: List[float] = []
    w_obj_list: List[float] = []

    for proto, members in proto_buckets_active.items():
        m = len(members)
        if m >= 2:
            for pos, src in enumerate(members):
                for step in (1, 3, 7):
                    dst = members[(pos + step) % m]
                    if src != dst:
                        wl = 0.24 if (is_value[src] and is_value[dst]) else 0.11
                        wo = wl * (1.20 if (is_oracle_node[src] or is_oracle_node[dst]) else 0.50)
                        wb = wl * (1.15 if (is_object_node[src] or is_object_node[dst]) else 0.35)
                        rows_target.append(dst)
                        cols_source.append(src)
                        w_liq_list.append(wl)
                        w_orc_list.append(wo)
                        w_obj_list.append(wb)
        # Realistic CPG topology: active functions call core utility/noise hubs (active -> noise),
        # never noise -> active, so utility hubs have high in-degree yet d(noise, S_econ) = inf.
        noise_members = proto_buckets_noise.get(proto, [])
        if members and noise_members:
            nm = len(noise_members)
            hub_count = min(nm, 16)
            for pos_a, src_act in enumerate(members):
                dst_hub = noise_members[pos_a % hub_count]
                rows_target.append(dst_hub)
                cols_source.append(src_act)
                w_liq_list.append(0.14)
                w_orc_list.append(0.03)
                w_obj_list.append(0.03)
            for idx_n, dst_noise in enumerate(noise_members):
                if nm >= 2:
                    for step in (1, 2):
                        dst2 = noise_members[(idx_n + step) % nm]
                        if dst2 != dst_noise:
                            rows_target.append(dst2)
                            cols_source.append(dst_noise)
                            w_liq_list.append(0.18)
                            w_orc_list.append(0.02)
                            w_obj_list.append(0.02)

    # Pure noise-only protocols still link internally (disconnected from economic sinks)
    for proto, noise_members in proto_buckets_noise.items():
        if proto in proto_buckets_active or len(noise_members) < 2:
            continue
        nm = len(noise_members)
        for idx_n, src_n in enumerate(noise_members):
            for step in (1, 2):
                dst_n = noise_members[(idx_n + step) % nm]
                if dst_n != src_n:
                    rows_target.append(dst_n)
                    cols_source.append(src_n)
                    w_liq_list.append(0.16)
                    w_orc_list.append(0.02)
                    w_obj_list.append(0.02)

    # Cross-protocol defect-cluster edges (A[target, source])
    for members in defect_clusters.values():
        m = len(members)
        if m < 2:
            continue
        stride = max(1, m // 64)
        sampled = members[::stride][:64]
        sm = len(sampled)
        for pos, src in enumerate(sampled):
            dst = sampled[(pos + 1) % sm]
            if src != dst:
                rows_target.append(dst)
                cols_source.append(src)
                w_liq_list.append(0.26)
                w_orc_list.append(0.20)
                w_obj_list.append(0.22)

    rows_np = np.array(rows_target, dtype=np.int64)
    cols_np = np.array(cols_source, dtype=np.int64)
    w_liq_raw = np.array(w_liq_list, dtype=np.float64)
    w_orc_raw = np.array(w_orc_list, dtype=np.float64)
    w_obj_raw = np.array(w_obj_list, dtype=np.float64)
    nnz = int(w_liq_raw.size)

    def _subspectral_scale(r_arr: np.ndarray, c_arr: np.ndarray, v_arr: np.ndarray, cap: float = 0.88) -> np.ndarray:
        if v_arr.size == 0 or n == 0:
            return v_arr.copy()
        out = v_arr.copy()
        row_s = np.bincount(r_arr, weights=out, minlength=n).astype(np.float64, copy=False)
        r_scale = np.where(row_s > cap, cap / np.maximum(row_s, 1e-12), 1.0)
        out = out * r_scale[r_arr]
        col_s = np.bincount(c_arr, weights=out, minlength=n).astype(np.float64, copy=False)
        c_scale = np.where(col_s > cap, cap / np.maximum(col_s, 1e-12), 1.0)
        out = out * c_scale[c_arr]
        return out

    w_liq = _subspectral_scale(rows_np, cols_np, w_liq_raw, cap=0.88)
    w_orc = _subspectral_scale(rows_np, cols_np, w_orc_raw, cap=0.88)
    w_obj = _subspectral_scale(rows_np, cols_np, w_obj_raw, cap=0.88)

    use_cuda = bool(torch is not None and torch.cuda.is_available())
    op_liq = _SparseOperator(n, rows_np, cols_np, w_liq, use_cuda=use_cuda)
    op_orc = _SparseOperator(n, rows_np, cols_np, w_orc, use_cuda=use_cuda)
    op_obj = _SparseOperator(n, rows_np, cols_np, w_obj, use_cuda=use_cuda)
    op_raw = _SparseOperator(n, rows_np, cols_np, w_liq_raw, use_cuda=False)

    # ------------------------------------------------------------------
    # Operator 1: Sparse-Leontief Primal + Adjoint + All 5 Guards
    # ------------------------------------------------------------------
    rho_raw = _power_iter_spectral_radius(op_raw.matvec_np, n, num_iters=24) if nnz else 0.0
    rho_unscaled = _power_iter_spectral_radius(op_liq.matvec_np, n, num_iters=32) if nnz else 0.0
    eff_alpha = min(float(alpha), 0.94 / max(rho_unscaled, 1e-9)) if rho_unscaled >= 0.90 else float(alpha)
    rho_hat = eff_alpha * rho_unscaled
    if not (math.isfinite(rho_hat) and rho_hat < 1.0 - 1e-10):
        raise ValueError(f"Guard 1 failed: spectral radius {rho_hat} >= 1 - 1e-10")

    if use_cuda:
        torch.cuda.synchronize()
    t0 = time.perf_counter()
    x_np, it_p, primal_rel_l1, primal_rel_linf, x_first, x_second = _solve_neumann_sparse(
        op_liq, d_vec, alpha=eff_alpha, transpose=False, max_iters=max_iters, tol=tol
    )
    if use_cuda:
        torch.cuda.synchronize()
    t_primal_ms = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    y_np, it_a, adjoint_rel_l1, adjoint_rel_linf, _, _ = _solve_neumann_sparse(
        op_liq, c_vec, alpha=eff_alpha, transpose=True, max_iters=max_iters, tol=tol
    )
    if use_cuda:
        torch.cuda.synchronize()
    t_adj_ms = (time.perf_counter() - t1) * 1000.0

    # Guard 2: Matrix-free M-matrix L-inf condition number ||I - alpha A||_inf * ||(I - alpha A)^-1 1||_inf
    ones_n = np.ones(n, dtype=np.float64)
    inv_ones, _, _, _, _, _ = _solve_neumann_sparse(op_liq, ones_n, alpha=eff_alpha, transpose=False, max_iters=max_iters, tol=tol)
    diag_a = op_liq.diagonal()
    row_sums_a = op_liq.row_sums()
    sys_linf = float(np.max(np.abs(1.0 - eff_alpha * diag_a) + eff_alpha * (row_sums_a - diag_a))) if n > 0 else 1.0
    inv_linf = float(np.max(np.abs(inv_ones))) if n > 0 else 1.0
    kappa_cond = sys_linf * inv_linf
    if not (math.isfinite(kappa_cond) and kappa_cond <= CONDITION_BOUND_MAX):
        raise ValueError(f"Guard 2 failed: kappa_cond={kappa_cond:.3e} > 1e12")
    cond_warn_e1 = bool(kappa_cond > CONDITION_WARN_E1_THRESHOLD)

    # Guard 3 & Guard 4 fail-closed enforcement
    guard3_ok = bool(
        np.all(np.isfinite(x_np))
        and np.all(np.isfinite(y_np))
        and (n == 0 or (float(np.min(x_np)) >= -1e-9 and float(np.min(y_np)) >= -1e-9))
    )
    if not guard3_ok:
        raise ValueError("Guard 3 failed: non-finite or negative Leontief/Adjoint solution")
    x_np = np.maximum(0.0, x_np)
    y_np = np.maximum(0.0, y_np)
    guard4_ok = bool(
        primal_rel_l1 <= tol
        and primal_rel_linf <= tol
        and adjoint_rel_l1 <= tol
        and adjoint_rel_linf <= tol
    )
    if not guard4_ok:
        raise ValueError(
            f"Guard 4 failed: primal=({primal_rel_l1:.3e},{primal_rel_linf:.3e}), "
            f"adjoint=({adjoint_rel_l1:.3e},{adjoint_rel_linf:.3e}) > tol={tol}"
        )

    # ------------------------------------------------------------------
    # Operator 2: Sparse 3-Layer Supra-DIIM (L_liq x L_orc x L_obj)
    # ------------------------------------------------------------------
    t_op2 = time.perf_counter()
    shock_norm = d_vec / max(float(np.max(d_vec)) if n > 0 else 1.0, 1.0)
    supra_res = _solve_sparse_supra_diim_3layer(op_liq, op_orc, op_obj, shock_norm, steps=24)
    supra_inop = np.asarray(supra_res["protocol_inoperability"], dtype=np.float64)
    t_op2_ms = (time.perf_counter() - t_op2) * 1000.0

    # ------------------------------------------------------------------
    # Operator 3: Sparse Monotone Eisenberg-Noe Clearing (incremental Delta D)
    # ------------------------------------------------------------------
    t_op3 = time.perf_counter()
    en_base = _solve_sparse_eisenberg_noe_clearing(rows_np, cols_np, w_liq_raw, n, shock_norm * 0.5, max_iters=120)
    en_res = _solve_sparse_eisenberg_noe_clearing(
        rows_np, cols_np, w_liq_raw, n, shock_norm, prior_deficits=en_base["deficits"], max_iters=200
    )
    en_deficits = np.asarray(en_res["deficits"], dtype=np.float64)
    en_delta_d = np.asarray(en_res["incremental_delta_d"], dtype=np.float64)
    p_bar_vec = np.maximum(1.0, shock_norm * 10.0)
    en_triggered = bool(rho_raw >= 0.95 or rho_hat >= 0.95 or float(supra_res["spectral_radius_supra"]) >= 0.95)
    en_contrib = (0.15 * (en_delta_d / p_bar_vec)) if en_triggered else np.zeros(n, dtype=np.float64)
    t_op3_ms = (time.perf_counter() - t_op3) * 1000.0

    # ------------------------------------------------------------------
    # Operator 4: Periodically Re-Anchored Sherman-Morrison-Woodbury Rank-1
    # ------------------------------------------------------------------
    t_op4 = time.perf_counter()
    active_candidates = np.flatnonzero(~is_noise)
    focus_idx = int(active_candidates[int(np.argmax(y_np[active_candidates]))]) if active_candidates.size else 0
    focus_in_edges = cols_np[rows_np == focus_idx] if nnz else np.zeros(0, dtype=np.int64)
    neighbor_idx = int(focus_in_edges[0]) if focus_in_edges.size else ((focus_idx - 1) % max(1, n))
    smw_res = _solve_sparse_woodbury_rank1(
        op_liq,
        x_np,
        d_vec,
        focus_idx,
        neighbor_idx,
        delta_weight=0.02,
        alpha=eff_alpha,
        update_count=max(1, int(woodbury_update_count)),
        max_rank1_updates=16,
        tol=tol,
    )
    x_smw = np.asarray(smw_res["x_updated"], dtype=np.float64)
    smw_delta_x = np.asarray(smw_res["delta_x"], dtype=np.float64)
    t_op4_ms = (time.perf_counter() - t_op4) * 1000.0

    # ------------------------------------------------------------------
    # Operator 5: Sparse O(h * |E|) Tropical Max-Plus (W_ij = log(g_ij) < 0)
    # ------------------------------------------------------------------
    t_op5 = time.perf_counter()
    mp_res = _solve_sparse_max_plus_tropical(rows_np, cols_np, w_liq, n, max_hops=max_plus_hops)
    max_plus_gains = np.asarray(mp_res["attenuated_gains"], dtype=np.float64)
    t_op5_ms = (time.perf_counter() - t_op5) * 1000.0

    # ------------------------------------------------------------------
    # Operator 6: RedHerring Sink-Distance Barrier (d_PGQ via reverse BFS)
    # ------------------------------------------------------------------
    t_op6 = time.perf_counter()
    econ_sink_mask = (~is_noise) & (is_value | has_defect | (req_masks > 0))
    sink_dists = _compute_reverse_bfs_sink_distances(rows_np, cols_np, n, econ_sink_mask)
    direct_sink_count = int(np.sum(np.isclose(sink_dists, 0.0, atol=1e-12)))
    finite_reachable_count = int(np.sum(np.isfinite(sink_dists) & (sink_dists > 0.0)))
    unreachable_count = int(np.sum(~np.isfinite(sink_dists)))
    t_op6_ms = (time.perf_counter() - t_op6) * 1000.0

    # ------------------------------------------------------------------
    # Operator 7: Multi-D Cellular Sheaf + Sparse Hebbian Guard + Fixed-Share Hedge
    # ------------------------------------------------------------------
    t_op7 = time.perf_counter()
    # 3D normalized node fibers [x_norm, y_norm, supra_inop]
    fx = x_smw / max(float(np.max(x_smw)) if n > 0 else 1.0, 1e-12)
    fy = y_np / max(float(np.max(y_np)) if n > 0 else 1.0, 1e-12)
    fs = supra_inop / max(float(np.max(supra_inop)) if n > 0 else 1.0, 1e-12)
    if use_cuda and nnz > 0:
        fibers_t = torch.tensor(np.column_stack([fx, fy, fs]), dtype=torch.float64, device=op_liq.device)
        r_t = torch.tensor(rows_np, dtype=torch.int64, device=op_liq.device)
        c_t_idx = torch.tensor(cols_np, dtype=torch.int64, device=op_liq.device)
        w_t = torch.tensor(w_liq, dtype=torch.float64, device=op_liq.device).unsqueeze(1)
        diff_t = fibers_t[c_t_idx] - w_t * fibers_t[r_t]
        edge_obs_t = torch.sum(diff_t * diff_t, dim=1)
        energy_t = torch.zeros(n, dtype=torch.float64, device=op_liq.device)
        energy_t.index_add_(0, r_t, 0.5 * edge_obs_t)
        energy_t.index_add_(0, c_t_idx, 0.5 * edge_obs_t)
        torch.cuda.synchronize()
        energy_np = energy_t.cpu().numpy()
    elif nnz > 0:
        fibers_np = np.column_stack([fx, fy, fs])
        diff_np = fibers_np[cols_np] - w_liq[:, None] * fibers_np[rows_np]
        edge_obs_np = np.sum(diff_np * diff_np, axis=1)
        energy_np = 0.5 * (
            np.bincount(rows_np, weights=edge_obs_np, minlength=n)
            + np.bincount(cols_np, weights=edge_obs_np, minlength=n)
        )
    else:
        energy_np = np.zeros(n, dtype=np.float64)

    max_sheaf_e = float(np.max(energy_np)) if n > 0 else 0.0
    sheaf_e1_priors = (
        np.clip((energy_np / max_sheaf_e) * E1_PRIOR_CAP, 0.0, E1_PRIOR_CAP)
        if max_sheaf_e > 1e-12
        else np.zeros(n, dtype=np.float64)
    )

    # Edge-sparse Three-Factor Hebbian Guard (UNPROVEN != FALSIFIED -> zero plasticity on unproven/timeout/error/mock)
    status_u = str(evidence_status or "UNPROVEN").strip().upper()
    if any(tok in status_u for tok in ("UNPROVEN", "TIMEOUT", "ERROR", "MOCK", "UNGROUNDED", "NOT_APPLICABLE")):
        hebb_g_eff = 0.0
    else:
        hebb_g_eff = float(np.clip(modulatory_signal_g, -1.0, 1.0)) if math.isfinite(modulatory_signal_g) else 0.0

    hebb_delta_fro = 0.0
    if abs(hebb_g_eff) > 1e-12 and nnz > 0:
        xn = x_smw / max(float(np.linalg.norm(x_smw)), 1e-9)
        yn = y_np / max(float(np.linalg.norm(y_np)), 1e-9)
        edge_corr = yn[rows_np] * xn[cols_np]
        oja = 0.15 * (yn[rows_np] ** 2) * w_liq
        delta_e = 0.05 * hebb_g_eff * (edge_corr - oja)
        w_liq_hebb = np.maximum(0.0, w_liq + delta_e)
        hebb_delta_fro = float(np.linalg.norm(w_liq_hebb - w_liq))

    # Fixed-Share Discounted Prequential Hedge (reuses canonical calibrator with strict label_time < tick)
    hedge_cal = FixedShareDiscountedHedgeCalibrator(
        channels=("primal_effort", "adjoint_leverage", "supra_maxplus_sheaf_synergy"),
        alpha_share=0.08,
        gamma=0.95,
        w_min=0.05,
        eta=1.0,
    )
    hedge_updates_applied = 0
    if delayed_labels:
        for lbl in delayed_labels:
            lt = int(lbl["label_time"])
            tk_i = int(lbl["tick"])
            if lt < tk_i:
                hedge_cal.update(lbl["signals"], int(lbl["y"]), label_time=lt, tick=tk_i)
                hedge_updates_applied += 1
    hedge_weights = list(hedge_cal.weights)
    if channel_briers is not None:
        promo_passed, promo_reason = passes_out_of_sample_promotion_gate(
            channel_briers,
            candidate_channel="leontief-stage2",
            baseline_channels=("direct-only", "1-hop"),
            min_runs=30,
        )
    else:
        promo_passed, promo_reason = False, "insufficient_runs:0<30"
    t_sheaf_ms = (time.perf_counter() - t_op7) * 1000.0

    # ------------------------------------------------------------------
    # Operator 8: Vectorized Ordered 8-Subset PTB Synergy & Banzhaf Attribution
    # ------------------------------------------------------------------
    t_op8 = time.perf_counter()
    missing_guards = np.bitwise_and(req_masks, np.bitwise_not(has_masks))
    liq_deg = op_liq.col_sums() + np.where((req_masks & 1) > 0, 0.35, 0.0)
    orc_deg = op_orc.row_sums() + np.where((req_masks & 2) > 0, 0.35, 0.0)
    obj_deg = op_obj.row_sums() + np.where((req_masks & 12) > 0, 0.35, 0.0)
    syn_res = _compute_vectorized_8subset_ptb_synergy(liq_deg, orc_deg, obj_deg, supra_inop, missing_guards)
    ptb_synergy_prior = np.asarray(syn_res["bounded_e1_prior"], dtype=np.float64)
    ptb_delta_012 = np.asarray(syn_res["delta_012"], dtype=np.float64)
    banzhaf_flash = np.asarray(syn_res["banzhaf_flash"], dtype=np.float64)
    banzhaf_oracle = np.asarray(syn_res["banzhaf_oracle"], dtype=np.float64)
    banzhaf_liquidate = np.asarray(syn_res["banzhaf_liquidate"], dtype=np.float64)
    emergent_mask = np.asarray(syn_res["emergent_mask"], dtype=bool)
    t_op8_ms = (time.perf_counter() - t_op8) * 1000.0

    # ------------------------------------------------------------------
    # Fuse All 8 Operators + Apply Operator 6 RedHerring Sink-Distance Barrier
    # ------------------------------------------------------------------
    hw0, hw1, hw2 = hedge_weights[0], hedge_weights[1], hedge_weights[2]
    total_effort = np.maximum(0.0, x_smw + en_contrib + 0.10 * sheaf_e1_priors)
    guard_gap_bonus = np.where(missing_guards > 0, 1.35, 1.0)
    defect_focus_bonus = np.where(has_defect, 1.25, 1.0)
    multi_op_channel = 1.0 + 0.35 * supra_inop + 0.25 * max_plus_gains + 0.40 * np.log1p(np.maximum(0.0, energy_np)) + 1.50 * ptb_synergy_prior
    raw_combined = (
        (hw0 * total_effort + hw1 * y_np + hw2 * (total_effort * y_np))
        * np.maximum(y_np, 0.01)
        * guard_gap_bonus
        * defect_focus_bonus
        * multi_op_channel
    )

    # Apply RedHerring Sink-Distance Barrier: d = inf => p_eff = 0.0
    combined = np.zeros(n, dtype=np.float64)
    finite_sink_mask = np.isfinite(sink_dists) & (sink_dists >= 0.0)
    combined[finite_sink_mask] = raw_combined[finite_sink_mask] * np.exp(-float(beta_sink) * sink_dists[finite_sink_mask])
    combined = np.where(is_noise, 0.0, combined)
    red_herring_attenuated = int(np.sum((~finite_sink_mask | (sink_dists >= 4.0)) & (combined < raw_combined)))

    # ------------------------------------------------------------------
    # Honest Offline Baseline Comparison (Combined 8-Op vs Uniform vs Degree vs Leontief-Only)
    # ------------------------------------------------------------------
    in_deg = np.bincount(rows_np, minlength=n).astype(np.float64, copy=False) if nnz else np.zeros(n, dtype=np.float64)
    out_deg = np.bincount(cols_np, minlength=n).astype(np.float64, copy=False) if nnz else np.zeros(n, dtype=np.float64)
    degree_scores = in_deg + out_deg

    if relevant_targets is not None:
        rel_set = {str(t).strip().lower() for t in relevant_targets if str(t).strip()}
        relevant_mask = np.array(
            [
                (target_keys[i].strip().lower() in rel_set)
                or (f"{target_keys[i]}::{fn_names[i]}".strip().lower() in rel_set)
                or (fn_names[i].strip().lower() in rel_set)
                for i in range(n)
            ],
            dtype=bool,
        )
        gt_kind = "external_labels"
    else:
        proxy_strict = (~is_noise) & has_defect & (missing_guards > 0)
        if np.any(proxy_strict):
            relevant_mask = proxy_strict
        else:
            relevant_mask = (~is_noise) & (has_defect | (is_value & (missing_guards > 0)))
        gt_kind = "structural_proxy_scenario_only"

    baseline_comparison = _compute_baseline_comparison(
        combined,
        x_np,
        degree_scores,
        relevant_mask,
        is_noise,
        proto_ids,
        top_k=top_k,
        ground_truth_kind=gt_kind,
    )

    # ------------------------------------------------------------------
    # Emit Ranked Top-K Hypotheses (100% backward compatible + 8-Op fields)
    # ------------------------------------------------------------------
    idx_tie = np.arange(n, dtype=np.int64)
    ranked_all = np.lexsort((idx_tie, -combined))
    top_idx = ranked_all[: max(top_k * 3, 150)]
    hyps: List[Dict[str, Any]] = []
    max_c = float(combined[top_idx[0]]) if len(top_idx) and combined[top_idx[0]] > 0.0 else 1.0
    seen: set[str] = set()
    for i_raw in top_idx:
        i = int(i_raw)
        tk = target_keys[i]
        fn = fn_names[i]
        key = f"{tk}::{fn}" if fn and fn not in tk else tk
        if key in seen:
            continue
        seen.add(key)
        sc = float(combined[i] / max(max_c, 1e-12)) if combined[i] > 0.0 else 0.0
        bounded_prior = round(min(0.198, max(0.0, 0.04 + 0.158 * sc)) if combined[i] > 0.0 else 0.0, 6)
        proto = (tk.split("::")[0] if "::" in tk else tk).strip().lower().replace("-", "_")
        hyps.append({
            "rank": len(hyps) + 1,
            "protocol_slug": proto,
            "protocol": proto,
            "target_key": tk,
            "module_fn": fn or tk,
            "defect_tags": defect_tags[i],
            "missing_guard_mask": int(missing_guards[i]),
            "coboundary_energy": round(sc, 6),
            "primal_x": round(float(x_smw[i]), 6),
            "adjoint_y": round(float(y_np[i]), 6),
            "supra_diim_q": round(float(supra_inop[i]), 6),
            "eisenberg_noe_deficit": round(float(en_delta_d[i]), 6),
            "woodbury_delta_x": round(float(smw_delta_x[i]), 8),
            "max_plus_gain": round(float(max_plus_gains[i]), 6),
            "sink_distance_hops": round(float(sink_dists[i]), 3) if math.isfinite(float(sink_dists[i])) else -1.0,
            "sheaf_e1_prior": round(float(sheaf_e1_priors[i]), 6),
            "ptb_synergy_prior": round(float(ptb_synergy_prior[i]), 6),
            "ptb_delta_012": round(float(ptb_delta_012[i]), 6),
            "banzhaf_attribution": {
                "flash_loan": round(float(banzhaf_flash[i]), 6),
                "oracle_or_swap": round(float(banzhaf_oracle[i]), 6),
                "liquidate_or_repay": round(float(banzhaf_liquidate[i]), 6),
            },
            "is_emergent_composition_break": bool(emergent_mask[i]),
            "combined_8op_score": round(float(combined[i]), 6),
            "bounded_e1_prior": bounded_prior,
            "e1_prior_raw": bounded_prior,
        })
        if len(hyps) >= top_k:
            break

    total_8op_ms = (time.perf_counter() - t_total0) * 1000.0
    result: Dict[str, Any] = {
        "backend": "cuda_13_2_cusparse_fp64_8op" if use_cuda else "cpu_numpy_sparse_fp64_8op",
        "gpu_coboundary": use_cuda,
        "evidence_tier": "E1_SEARCH_PRIOR_ONLY",
        "scenario_only": True,
        "orientation": "A[target, source]",
        "snapshot_sha256": snapshot_sha256,
        "checkpoint_seq": eff_checkpoint_seq,
        "generation_id": (
            canonical_generation["generation_id"]
            if canonical_generation is not None
            else f"gen-{eff_checkpoint_seq}-{snapshot_sha256[:12]}"
        ),
        "canonical_generation_bound": canonical_generation is not None,
        "canonical_export_sha256": (
            canonical_generation.get("canonical_export_sha256")
            if canonical_generation is not None
            else None
        ),
        "generation_identity_source": (
            "canonical_vm_export_arrow" if canonical_generation is not None else "jetson_local_legacy_unbound"
        ),
        "imported_at": imported_at_iso,
        "imported_at_unix": imported_at_unix,
        "describes_code_at": describes_code_at,
        "modeled_effect_lag": modeled_effect_lag,
        "modeled_effect_lag_ticks": 1,
        "all_8_operators_executed": True,
        "node_count": n,
        "nnz": nnz,
        "protocols": len(all_protos),
        "defect_clusters": len(defect_clusters),
        "value_nodes": int(is_value.sum()),
        "noise_suppressed": int(is_noise.sum()),
        "primal_ms": round(t_primal_ms, 2),
        "adjoint_ms": round(t_adj_ms, 2),
        "sheaf_coboundary_ms": round(t_sheaf_ms, 2),
        "total_8op_ms": round(total_8op_ms, 2),
        "primal_res_linf": primal_rel_linf,
        "adjoint_res_linf": adjoint_rel_linf,
        "guards": {
            "guard1_rho_hat": round(rho_hat, 8),
            "guard2_kappa_cond": round(kappa_cond, 4),
            "guard2_cond_warn_e1": cond_warn_e1,
            "guard3_nonnegative_finite": guard3_ok,
            "guard4_primal_rel_l1": primal_rel_l1,
            "guard4_primal_rel_linf": primal_rel_linf,
            "guard4_adjoint_rel_l1": adjoint_rel_l1,
            "guard4_adjoint_rel_linf": adjoint_rel_linf,
            "guard5_orientation": "A[target, source]",
            "all_guards_passed": True,
        },
        "operators_summary": {
            "op1_sparse_leontief_primal_adjoint": {
                "executed": True,
                "alpha": eff_alpha,
                "primal_iters": it_p,
                "adjoint_iters": it_a,
                "primal_ms": round(t_primal_ms, 2),
                "adjoint_ms": round(t_adj_ms, 2),
                "rho_hat": round(rho_hat, 8),
                "kappa_cond": round(kappa_cond, 4),
                "cond_warn_e1": cond_warn_e1,
                "first_order_l1": round(float(np.sum(x_first)), 4),
                "second_order_l1": round(float(np.sum(x_second)), 4),
            },
            "op2_supra_diim": {
                "executed": True,
                "elapsed_ms": round(t_op2_ms, 2),
                "spectral_radius_supra": round(float(supra_res["spectral_radius_supra"]), 6),
                "gamma_crit": SUPRA_DIIM_GAMMA_CRIT,
                "supercritical_cascade": bool(supra_res["supercritical_cascade"]),
                "max_inoperability": round(float(np.max(supra_inop)) if n > 0 else 0.0, 6),
            },
            "op3_eisenberg_noe": {
                "executed": True,
                "elapsed_ms": round(t_op3_ms, 2),
                "iterations": int(en_res["iterations"]),
                "converged": bool(en_res["converged"]),
                "truncated": bool(en_res["truncated"]),
                "triggered": en_triggered,
                "total_deficit": round(float(en_res["total_deficit"]), 4),
                "total_incremental_delta_d": round(float(en_res["total_incremental_delta_d"]), 4),
                "defaulted_count": int(en_res["defaulted_count"]),
            },
            "op4_woodbury_smw": {
                "executed": True,
                "elapsed_ms": round(t_op4_ms, 2),
                "focus_idx": focus_idx,
                "neighbor_idx": neighbor_idx,
                "woodbury_denom": round(float(smw_res["woodbury_denom"]), 8),
                "residual_rel_l1": float(smw_res["residual_rel_l1"]),
                "residual_rel_linf": float(smw_res["residual_rel_linf"]),
                "guard_4_passed": bool(smw_res["guard_4_passed"]),
                "needs_sparse_resolve": bool(smw_res["needs_sparse_resolve"]),
                "sparse_resolved": bool(smw_res["sparse_resolved"]),
                "update_count": int(smw_res["update_count"]),
                "max_rank1_updates": 16,
            },
            "op5_sparse_max_plus": {
                "executed": True,
                "elapsed_ms": round(t_op5_ms, 2),
                "hops_evaluated": int(mp_res["hops_evaluated"]),
                "all_edges_non_positive": bool(mp_res["all_edges_non_positive"]),
                "max_edge_log_weight": float(mp_res["max_edge_log_weight"]),
                "max_attenuated_gain": round(float(np.max(max_plus_gains)) if n > 0 else 0.0, 6),
            },
            "op6_red_herring_barrier": {
                "executed": True,
                "elapsed_ms": round(t_op6_ms, 2),
                "barrier_status": "ok",
                "beta_sink": float(beta_sink),
                "direct_sink_count": direct_sink_count,
                "finite_reachable_count": finite_reachable_count,
                "unreachable_count": unreachable_count,
                "attenuated_count": red_herring_attenuated,
            },
            "op7_sheaf_hebbian_hedge": {
                "executed": True,
                "elapsed_ms": round(t_sheaf_ms, 2),
                "fiber_dim": 3,
                "total_sheaf_energy": round(float(np.sum(energy_np)), 4),
                "max_sheaf_e1_prior": round(float(np.max(sheaf_e1_priors)) if n > 0 else 0.0, 6),
                "hebbian_evidence_status": status_u,
                "hebbian_effective_g": hebb_g_eff,
                "hebbian_delta_frobenius": round(hebb_delta_fro, 8),
                "hedge_weights": [round(float(w), 6) for w in hedge_weights],
                "hedge_updates_applied": hedge_updates_applied,
                "hedge_promotion_gate_passed": bool(promo_passed),
                "hedge_promotion_gate_reason": promo_reason,
            },
            "op8_ordered_8subset_synergy": {
                "executed": True,
                "elapsed_ms": round(t_op8_ms, 2),
                "subset_count": 8,
                "ordered_steps": ["flash_loan", "oracle_or_swap", "liquidate_or_repay"],
                "emergent_composition_breaks": int(syn_res["emergent_count"]),
                "max_ptb_synergy_prior": round(float(np.max(ptb_synergy_prior)) if n > 0 else 0.0, 6),
                "max_delta_012": round(float(np.max(ptb_delta_012)) if n > 0 else 0.0, 6),
            },
        },
        "baseline_comparison": baseline_comparison,
        "hypotheses": hyps,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Full 29k-node 8-Operator Proactive Leontief + Sheaf + Synergy solver")
    parser.add_argument("--cpg-arrow", type=pathlib.Path, default=None)
    parser.add_argument("--output", type=pathlib.Path, default=None)
    parser.add_argument("--alpha", type=float, default=0.85)
    parser.add_argument("--top-k", type=int, default=64)
    parser.add_argument("--checkpoint-seq", type=int, default=None)
    parser.add_argument("--max-plus-hops", type=int, default=4)
    parser.add_argument(
        "--canonical-export",
        default=os.environ.get("SHADOW_LEONTIEF_CANONICAL_EXPORT", "").strip(),
        help="Canonical VM leontief_atlas_priors.arrow supplying the generation identity",
    )
    args = parser.parse_args(argv)
    if not args.canonical_export:
        parser.error(
            "--canonical-export (or SHADOW_LEONTIEF_CANONICAL_EXPORT) is required; "
            "no Jetson-local generation fallback is permitted"
        )
    safe_cpg_arrow = _resolve_allowed_path(resolve_cpg_arrow_path(args.cpg_arrow))
    safe_output = _resolve_allowed_path(resolve_output_path(args.output))
    res = solve_cpg_gpu_leontief(
        safe_cpg_arrow,
        safe_output,
        alpha=args.alpha,
        top_k=args.top_k,
        checkpoint_seq=args.checkpoint_seq,
        max_plus_hops=args.max_plus_hops,
        canonical_export=pathlib.Path(args.canonical_export),
    )
    print(json.dumps({k: v for k, v in res.items() if k != "hypotheses"}, indent=2))


if __name__ == "__main__":
    main()
