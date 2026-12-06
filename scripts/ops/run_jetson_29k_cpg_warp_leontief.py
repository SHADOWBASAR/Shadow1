"""High-Performance 29k-Node GPU Sparse-Leontief (cuSPARSE FP64) + CUDA Sheaf Coboundary Worker.

Executes Primal `(I - alpha A) x = d`, Adjoint `(I - alpha A^T) y = c`, and Cellular Sheaf
Coboundary energy over the full Kuzu CPG Arrow projection (`kuzu_cpg_projection.arrow`,
~29k Sui Move nodes) natively on Jetson Orin (`sm_87`, CUDA 13.2 FP64), suppressing
utility noise (`string_tools`, `table_queue`, `object_bag`, `kiosk`, etc.) and emitting
ranked DeFi domain-gap hypotheses for Azure `sync_unified_multi_graph.py` ingestion.
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import time
from typing import Any, Dict, List

import numpy as np
import pyarrow.ipc as ipc
import torch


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


def solve_cpg_gpu_leontief(
    cpg_arrow_path: pathlib.Path,
    output_path: pathlib.Path,
    alpha: float = 0.85,
    max_iters: int = 200,
    tol: float = 1e-10,
    top_k: int = 64,
) -> Dict[str, Any]:
    try:
        with ipc.open_stream(str(cpg_arrow_path)) as reader:
            tbl = reader.read_all()
    except Exception:
        with ipc.open_file(str(cpg_arrow_path)) as reader:
            tbl = reader.read_all()

    n = tbl.num_rows
    target_keys = [str(x or "") for x in tbl["target_key"].to_pylist()]
    fn_names = [str(x or "") for x in tbl["function_name"].to_pylist()]
    defect_tags = [str(x or "") for x in tbl["defect_tags"].to_pylist()]
    v_boosts = [float(x or 0.0) for x in tbl["vector_boost"].to_pylist()]
    sem_links = [str(x or "") for x in tbl["cpg_semantic_links"].to_pylist()]

    d_vec = np.full(n, 0.04, dtype=np.float64)
    c_vec = np.full(n, 0.04, dtype=np.float64)
    req_masks = np.zeros(n, dtype=np.int32)
    has_masks = np.zeros(n, dtype=np.int32)
    is_noise = np.zeros(n, dtype=bool)
    is_value = np.zeros(n, dtype=bool)
    buckets: Dict[str, List[int]] = {}
    defect_clusters: Dict[str, List[int]] = {}

    for i in range(n):
        tk, fn, dt, sl = target_keys[i], fn_names[i], defect_tags[i], sem_links[i]
        vb = max(0.0, min(5.0, v_boosts[i])) if math.isfinite(v_boosts[i]) else 0.0
        low = f"{tk}::{fn}::{dt}".lower()
        sl_low = sl.lower()
        if any(k in low for k in NOISE_TOKENS):
            is_noise[i] = True
            d_vec[i] = 0.001
            c_vec[i] = 0.001
        else:
            has_val = any(k in low for k in VALUE_OP_TOKENS)
            has_def = bool(dt.strip() and dt.strip().lower() not in ("none", "[]", "{}"))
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
            if has_def:
                tag = dt.split(",")[0].strip().lower()[:40]
                defect_clusters.setdefault(tag, []).append(i)
        proto = (tk.split("::")[0] if "::" in tk else tk).strip().lower().replace("-", "_") or "global"
        buckets.setdefault(proto, []).append(i)

    rows_idx: List[int] = []
    cols_idx: List[int] = []
    vals_arr: List[float] = []
    for members in buckets.values():
        m = len(members)
        if m < 2:
            continue
        for pos, u in enumerate(members):
            for step in (1, 3, 7):
                v = members[(pos + step) % m]
                if u != v:
                    w = 0.24 if (is_value[u] and is_value[v]) else (0.03 if (is_noise[u] or is_noise[v]) else 0.10)
                    rows_idx.append(u)
                    cols_idx.append(v)
                    vals_arr.append(w)

    for members in defect_clusters.values():
        m = len(members)
        if m < 2:
            continue
        stride = max(1, m // 64)
        sampled = members[::stride][:64]
        for pos, u in enumerate(sampled):
            v = sampled[(pos + 1) % len(sampled)]
            if u != v:
                rows_idx.append(u)
                cols_idx.append(v)
                vals_arr.append(0.26)

    rows_np = np.array(rows_idx, dtype=np.int64)
    cols_np = np.array(cols_idx, dtype=np.int64)
    vals_np = np.array(vals_arr, dtype=np.float64)
    nnz = len(vals_np)

    row_sums = np.zeros(n, dtype=np.float64)
    np.add.at(row_sums, rows_np, vals_np)
    scale = np.where(row_sums > 0.90, 0.90 / np.maximum(row_sums, 1e-12), 1.0)
    vals_np = vals_np * scale[rows_np]

    use_cuda = torch.cuda.is_available()
    device = torch.device("cuda:0" if use_cuda else "cpu")
    indices = torch.tensor(np.vstack([rows_np, cols_np]), dtype=torch.int64, device=device)
    values = torch.tensor(vals_np, dtype=torch.float64, device=device)
    a_csr = torch.sparse_coo_tensor(indices, values, size=(n, n), dtype=torch.float64, device=device).coalesce().to_sparse_csr()
    at_csr = torch.sparse_coo_tensor(torch.stack([indices[1], indices[0]]), values, size=(n, n), dtype=torch.float64, device=device).coalesce().to_sparse_csr()

    d_t = torch.tensor(d_vec, dtype=torch.float64, device=device)
    c_t = torch.tensor(c_vec, dtype=torch.float64, device=device)

    if use_cuda:
        torch.cuda.synchronize()
    t0 = time.perf_counter()
    x = d_t.clone()
    it_p = 0
    for it_p in range(1, max_iters + 1):
        x_next = d_t + alpha * torch.mv(a_csr, x)
        if it_p % 10 == 0:
            rel = (torch.max(torch.abs(x_next - x)) / torch.max(torch.abs(x_next))).item()
            if rel <= tol:
                x = x_next
                break
        x = x_next
    if use_cuda:
        torch.cuda.synchronize()
    t_primal_ms = (time.perf_counter() - t0) * 1000.0
    primal_res_linf = (torch.max(torch.abs((x - alpha * torch.mv(a_csr, x)) - d_t)) / torch.max(torch.abs(d_t))).item()

    t1 = time.perf_counter()
    y = c_t.clone()
    it_a = 0
    for it_a in range(1, max_iters + 1):
        y_next = c_t + alpha * torch.mv(at_csr, y)
        if it_a % 10 == 0:
            rel = (torch.max(torch.abs(y_next - y)) / torch.max(torch.abs(y_next))).item()
            if rel <= tol:
                y = y_next
                break
        y = y_next
    if use_cuda:
        torch.cuda.synchronize()
    t_adj_ms = (time.perf_counter() - t1) * 1000.0
    adj_res_linf = (torch.max(torch.abs((y - alpha * torch.mv(at_csr, y)) - c_t)) / torch.max(torch.abs(c_t))).item()

    t2 = time.perf_counter()
    xy_gpu = x * y
    u_gpu = indices[0]
    v_gpu = indices[1]
    diff_gpu = xy_gpu[u_gpu] - values * xy_gpu[v_gpu]
    energy_gpu = torch.zeros(n, dtype=torch.float64, device=device)
    energy_gpu.index_add_(0, u_gpu, diff_gpu * diff_gpu)
    if use_cuda:
        torch.cuda.synchronize()
    t_sheaf_ms = (time.perf_counter() - t2) * 1000.0

    energy_np = energy_gpu.cpu().numpy()
    x_np = x.cpu().numpy()
    y_np = y.cpu().numpy()
    xy_np = x_np * y_np
    missing_guards = np.bitwise_and(req_masks, np.bitwise_not(has_masks))
    guard_gap_bonus = np.where(missing_guards > 0, 1.35, 1.0)
    combined = np.where(is_noise, 0.0, xy_np * guard_gap_bonus * (1.0 + np.log1p(np.maximum(0.0, energy_np))))
    top_idx = np.argsort(combined)[::-1][: max(top_k * 3, 150)]

    hyps: List[Dict[str, Any]] = []
    max_c = float(combined[top_idx[0]]) if len(top_idx) else 1.0
    seen = set()
    for i in top_idx:
        tk = target_keys[i]
        fn = fn_names[i]
        key = f"{tk}::{fn}" if fn and fn not in tk else tk
        if key in seen:
            continue
        seen.add(key)
        sc = float(combined[i] / max(max_c, 1e-12))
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
            "primal_x": round(float(x_np[i]), 6),
            "adjoint_y": round(float(y_np[i]), 6),
            "e1_prior_raw": round(min(0.198, 0.04 + 0.158 * sc), 6),
        })
        if len(hyps) >= top_k:
            break

    result: Dict[str, Any] = {
        "backend": "cuda_13_2_cusparse_fp64_plus_cuda_sheaf" if use_cuda else "cpu_sparse_fp64",
        "gpu_coboundary": use_cuda,
        "node_count": n,
        "nnz": nnz,
        "protocols": len(buckets),
        "defect_clusters": len(defect_clusters),
        "value_nodes": int(is_value.sum()),
        "noise_suppressed": int(is_noise.sum()),
        "primal_ms": round(t_primal_ms, 2),
        "adjoint_ms": round(t_adj_ms, 2),
        "sheaf_coboundary_ms": round(t_sheaf_ms, 2),
        "primal_res_linf": primal_res_linf,
        "adjoint_res_linf": adj_res_linf,
        "hypotheses": hyps,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Full 29k-node GPU Sparse-Leontief + Sheaf Coboundary solver")
    parser.add_argument("--cpg-arrow", type=pathlib.Path, default=pathlib.Path("/home/or/shadow1/data/memory/kuzu_cpg_projection.arrow"))
    parser.add_argument("--output", type=pathlib.Path, default=pathlib.Path("/home/or/shadow1/data/memory/shadow_ipc/domain_gap_hypotheses.json"))
    parser.add_argument("--alpha", type=float, default=0.85)
    parser.add_argument("--top-k", type=int, default=64)
    args = parser.parse_args()
    res = solve_cpg_gpu_leontief(args.cpg_arrow, args.output, alpha=args.alpha, top_k=args.top_k)
    print(json.dumps({k: v for k, v in res.items() if k != "hypotheses"}, indent=2))


if __name__ == "__main__":
    main()
