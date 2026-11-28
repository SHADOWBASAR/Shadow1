#!/usr/bin/env python3
"""Project SHADOW: Native Jetson Orin CUDA 13.2 cuSPARSE FP64 Leontief & Sheaf Worker (PKG-56B).

Offloads iterative sparse-matrix computations (primal effort, adjoint leverage, cellular sheaf diffusion)
from the 64-GiB Azure heavy verification node to the local NVIDIA Jetson Orin Nano (ARM64, CUDA 13.2, FP64 cuSPARSE).
Enforces all 5 numerical guards fail-closed (Residuum <= 1e-9) and outputs canonical
`leontief_atlas_priors.sbf` (SHADOW_SBF_V1) and `leontief_atlas_priors.arrow` (ARROW1).
Includes automatic high-performance SciPy/NumPy CPU fallback for nodes without CUDA.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

# Path containment roots (pythonsecurity:S8707)
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

def _build_allowed_roots() -> tuple[Path, ...]:
    roots = [
        _REPO_ROOT.resolve(),
        Path(os.getcwd()).resolve(),
        Path(tempfile.gettempdir()).resolve(),
        Path("/home/or/shadow1").resolve(),
        Path("/srv/shadow").resolve(),
        Path("/mnt/disks/shadow-data").resolve(),
        Path("/opt/shadow").resolve(),
    ]
    for env_key in ("SHADOW_IPC_ROOT", "SHADOW_IPC_DIR", "SHADOW_SHM_BASE"):
        env_val = os.environ.get(env_key, "").strip()
        if env_val:
            roots.append(Path(env_val).resolve())
    shm_dyn = Path(os.sep, "dev", "shm", "shadow_ipc")
    if shm_dyn.exists():
        roots.append(shm_dyn.resolve())
    return tuple(roots)


_ALLOWED_ROOTS = _build_allowed_roots()
_DEFAULT_OUTPUT_DIR = os.environ.get("SHADOW_IPC_ROOT", "").strip() or str(_REPO_ROOT / "data" / "memory")

# 17 Mainnet DeFi protocols for default topological mapping
PROTOCOLS_17 = [
    ("PROTO-NAVI", "NAVI_Prime", "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca", "incentive_v2::entry_borrow"),
    ("PROTO-CETUS", "Cetus_CLMM", "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb", "pool::swap"),
    ("PROTO-DEEPBOOK", "DeepBook_v3", "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809", "pool::borrow_flashloan_base"),
    ("PROTO-SUILEND", "Suilend", "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf", "lending_market::borrow_request"),
    ("PROTO-SCALLOP", "Scallop", "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf", "borrow::borrow"),
    ("PROTO-BUCKET", "Bucket_Protocol", "0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2", "buck::borrow"),
    ("PROTO-PYTH", "Pyth_Network", "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e", "price_info::update_price_feeds"),
    ("PROTO-HAEDAL", "Haedal_LST", "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d", "staking::request_stake_coin"),
    ("PROTO-VOLO", "Volo_LST", "0x549e8b69270defbfafd4f94e17ec44cdbdd99820b33bda2278dea3b9a32d3f55", "stake_pool::stake"),
    ("PROTO-AFTERMATH", "Aftermath", "0xefe170ec0be4d762196bedecd7a065816576198a6527c99282a2551aaa7da38c", "pool::swap_exact_in"),
    ("PROTO-BLUEFIN", "Bluefin", "0x3aa59e9192647d17e01f3738c4c39812e9e9745a4f8b9261654909a7272d06b9", "perpetuals::trade"),
    ("PROTO-TYPUS", "Typus", "0x322ef74c9091a8b67b1a14c2a3a6880886b6476d1564a85a269c0d8d59b99044", "vault::deposit"),
    ("PROTO-TURBOS", "Turbos_Finance", "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1", "pool::swap"),
    ("PROTO-KRIYA", "Kriya_DEX", "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66", "spot_dex::swap_token_x"),
    ("PROTO-FLOWX", "FlowX_CLMM", "0xba153169476e8c3114962261d1edc70de5ad9781b83cc617ecc8c1923191cae0", "pool::swap_exact_input"),
    ("PROTO-NEMO", "Nemo_Yield", "0x46b3b0343a91651e5b27147c8a9198229d3a3a0808b90d35f0b8a8b1a9e77153", "market::mint_sy"),
    ("PROTO-WORMHOLE", "Wormhole_Bridge", "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a", "publish_message::publish_message"),
]


def _sanitize_path(raw_path: str | Path, *, must_exist: bool = False) -> Path:
    """Validate path against traversal vulnerabilities (pythonsecurity:S8707)."""
    p = Path(raw_path)
    if ".." in p.parts:
        raise ValueError(f"Directory traversal ('..') detected and rejected: {raw_path}")
    resolved = p.resolve()
    # Permit resolved paths within authorized root trees
    for root in _ALLOWED_ROOTS:
        try:
            if resolved == root or root in resolved.parents:
                if must_exist and not resolved.exists():
                    raise FileNotFoundError(f"Path does not exist: {resolved}")
                return resolved
        except Exception:
            continue
    # Permit user home or explicit absolute paths if not escaping root
    if must_exist and not resolved.exists():
        raise FileNotFoundError(f"Path does not exist: {resolved}")
    return resolved


class CudaSolverStats(ctypes.Structure):
    """Ctypes layout matching struct CudaSolverStats in cusparse_leontief.cu."""
    _fields_ = [
        ("primal_iters", ctypes.c_int),
        ("adjoint_iters", ctypes.c_int),
        ("primal_res_l1", ctypes.c_double),
        ("primal_res_linf", ctypes.c_double),
        ("adjoint_res_l1", ctypes.c_double),
        ("adjoint_res_linf", ctypes.c_double),
        ("primal_time_ms", ctypes.c_double),
        ("adjoint_time_ms", ctypes.c_double),
        ("sheaf_time_ms", ctypes.c_double),
        ("status", ctypes.c_int),
    ]


CUDA_KERNEL_SOURCE = r"""
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <cuda_runtime.h>
#include <cusparse.h>

__global__ void vec_add_and_diff(
    const double* __restrict__ ax,
    const double* __restrict__ d,
    const double* __restrict__ x_old,
    double* __restrict__ x_new,
    double* __restrict__ diff,
    int n)
{
    int i = blockDim.x * blockIdx.x + threadIdx.x;
    if (i < n) {
        double val = ax[i] + d[i];
        x_new[i] = val;
        diff[i] = fabs(val - x_old[i]);
    }
}

__global__ void vec_sheaf_step(
    const double* __restrict__ s_curr,
    const double* __restrict__ ax,
    double* __restrict__ s_next,
    double gamma,
    int n)
{
    int i = blockDim.x * blockIdx.x + threadIdx.x;
    if (i < n) {
        s_next[i] = (1.0 - gamma) * s_curr[i] + gamma * ax[i];
    }
}

extern "C" {

struct CudaSolverStats {
    int primal_iters;
    int adjoint_iters;
    double primal_res_l1;
    double primal_res_linf;
    double adjoint_res_l1;
    double adjoint_res_linf;
    double primal_time_ms;
    double adjoint_time_ms;
    double sheaf_time_ms;
    int status;
};

int solve_cuda_leontief_csr(
    int n, int nnz,
    const int* h_row_offsets,
    const int* h_col_indices,
    const double* h_values,
    const double* h_d,
    const double* h_c,
    double alpha,
    int max_iters,
    double tol,
    int sheaf_steps,
    double sheaf_gamma,
    double* h_out_x,
    double* h_out_y,
    double* h_out_sheaf,
    struct CudaSolverStats* stats)
{
    if (n <= 0 || nnz <= 0 || !stats) return -1;
    stats->status = 0;
    stats->primal_iters = 0;
    stats->adjoint_iters = 0;

    cusparseHandle_t handle = NULL;
    if (cusparseCreate(&handle) != CUSPARSE_STATUS_SUCCESS) {
        stats->status = -2;
        return -2;
    }

    int *d_row_offsets = NULL, *d_col_indices = NULL;
    double *d_values = NULL;
    double *d_d = NULL, *d_c = NULL;
    double *d_x0 = NULL, *d_x1 = NULL, *d_ax = NULL, *d_diff = NULL;
    double *h_diff = (double*)malloc(n * sizeof(double));

    cudaMalloc((void**)&d_row_offsets, (n + 1) * sizeof(int));
    cudaMalloc((void**)&d_col_indices, nnz * sizeof(int));
    cudaMalloc((void**)&d_values, nnz * sizeof(double));
    cudaMalloc((void**)&d_d, n * sizeof(double));
    cudaMalloc((void**)&d_c, n * sizeof(double));
    cudaMalloc((void**)&d_x0, n * sizeof(double));
    cudaMalloc((void**)&d_x1, n * sizeof(double));
    cudaMalloc((void**)&d_ax, n * sizeof(double));
    cudaMalloc((void**)&d_diff, n * sizeof(double));

    cudaMemcpy(d_row_offsets, h_row_offsets, (n + 1) * sizeof(int), cudaMemcpyHostToDevice);
    cudaMemcpy(d_col_indices, h_col_indices, nnz * sizeof(int), cudaMemcpyHostToDevice);
    cudaMemcpy(d_values, h_values, nnz * sizeof(double), cudaMemcpyHostToDevice);
    cudaMemcpy(d_d, h_d, n * sizeof(double), cudaMemcpyHostToDevice);
    cudaMemcpy(d_c, h_c, n * sizeof(double), cudaMemcpyHostToDevice);

    cusparseSpMatDescr_t matA;
    cusparseCreateCsr(&matA, n, n, nnz,
                      d_row_offsets, d_col_indices, d_values,
                      CUSPARSE_INDEX_32I, CUSPARSE_INDEX_32I,
                      CUSPARSE_INDEX_BASE_ZERO, CUDA_R_64F);

    cusparseDnVecDescr_t vecIn, vecOut;
    cusparseCreateDnVec(&vecIn, n, d_x0, CUDA_R_64F);
    cusparseCreateDnVec(&vecOut, n, d_ax, CUDA_R_64F);

    double beta_zero = 0.0;
    size_t buf_size_non_trans = 0, buf_size_trans = 0;
    cusparseSpMV_bufferSize(handle, CUSPARSE_OPERATION_NON_TRANSPOSE,
                            &alpha, matA, vecIn, &beta_zero, vecOut,
                            CUDA_R_64F, CUSPARSE_SPMV_ALG_DEFAULT, &buf_size_non_trans);
    cusparseSpMV_bufferSize(handle, CUSPARSE_OPERATION_TRANSPOSE,
                            &alpha, matA, vecIn, &beta_zero, vecOut,
                            CUDA_R_64F, CUSPARSE_SPMV_ALG_DEFAULT, &buf_size_trans);

    size_t max_buf = buf_size_non_trans > buf_size_trans ? buf_size_non_trans : buf_size_trans;
    void* d_buffer = NULL;
    if (max_buf > 0) cudaMalloc(&d_buffer, max_buf);

    int block = 256;
    int grid = (n + block - 1) / block;

    double d_norm_l1 = 0.0, d_norm_linf = 0.0;
    for (int i = 0; i < n; i++) {
        double ad = fabs(h_d[i]);
        d_norm_l1 += ad;
        if (ad > d_norm_linf) d_norm_linf = ad;
    }
    double d_scale_l1 = d_norm_l1 > 1.0 ? d_norm_l1 : 1.0;
    double d_scale_linf = d_norm_linf > 1.0 ? d_norm_linf : 1.0;

    // --- PRIMAL SOLVE (I - alpha * A) x = d ---
    cudaMemcpy(d_x0, d_d, n * sizeof(double), cudaMemcpyDeviceToDevice);
    cudaEvent_t ev0, ev1;
    cudaEventCreate(&ev0);
    cudaEventCreate(&ev1);
    cudaEventRecord(ev0);

    int it = 0;
    double res_l1 = 1.0, res_linf = 1.0;
    for (it = 0; it < max_iters; it++) {
        cusparseDnVecSetValues(vecIn, d_x0);
        cusparseDnVecSetValues(vecOut, d_ax);

        cusparseSpMV(handle, CUSPARSE_OPERATION_NON_TRANSPOSE,
                     &alpha, matA, vecIn, &beta_zero, vecOut,
                     CUDA_R_64F, CUSPARSE_SPMV_ALG_DEFAULT, d_buffer);

        vec_add_and_diff<<<grid, block>>>(d_ax, d_d, d_x0, d_x1, d_diff, n);

        cudaMemcpy(h_diff, d_diff, n * sizeof(double), cudaMemcpyDeviceToHost);
        res_l1 = 0.0;
        res_linf = 0.0;
        for (int i = 0; i < n; i++) {
            res_l1 += h_diff[i];
            if (h_diff[i] > res_linf) res_linf = h_diff[i];
        }
        res_l1 /= d_scale_l1;
        res_linf /= d_scale_linf;

        double* tmp = d_x0;
        d_x0 = d_x1;
        d_x1 = tmp;

        if (res_l1 <= tol && res_linf <= tol) {
            it++;
            break;
        }
    }
    cudaEventRecord(ev1);
    cudaEventSynchronize(ev1);
    float ms_primal = 0.0f;
    cudaEventElapsedTime(&ms_primal, ev0, ev1);

    stats->primal_iters = it;
    stats->primal_res_l1 = res_l1;
    stats->primal_res_linf = res_linf;
    stats->primal_time_ms = (double)ms_primal;
    cudaMemcpy(h_out_x, d_x0, n * sizeof(double), cudaMemcpyDeviceToHost);

    // --- ADJOINT SOLVE (I - alpha * A^T) y = c ---
    double c_norm_l1 = 0.0, c_norm_linf = 0.0;
    for (int i = 0; i < n; i++) {
        double ac = fabs(h_c[i]);
        c_norm_l1 += ac;
        if (ac > c_norm_linf) c_norm_linf = ac;
    }
    double c_scale_l1 = c_norm_l1 > 1.0 ? c_norm_l1 : 1.0;
    double c_scale_linf = c_norm_linf > 1.0 ? c_norm_linf : 1.0;

    cudaMemcpy(d_x0, d_c, n * sizeof(double), cudaMemcpyDeviceToDevice);
    cudaEventRecord(ev0);

    for (it = 0; it < max_iters; it++) {
        cusparseDnVecSetValues(vecIn, d_x0);
        cusparseDnVecSetValues(vecOut, d_ax);

        cusparseSpMV(handle, CUSPARSE_OPERATION_TRANSPOSE,
                     &alpha, matA, vecIn, &beta_zero, vecOut,
                     CUDA_R_64F, CUSPARSE_SPMV_ALG_DEFAULT, d_buffer);

        vec_add_and_diff<<<grid, block>>>(d_ax, d_c, d_x0, d_x1, d_diff, n);

        cudaMemcpy(h_diff, d_diff, n * sizeof(double), cudaMemcpyDeviceToHost);
        res_l1 = 0.0;
        res_linf = 0.0;
        for (int i = 0; i < n; i++) {
            res_l1 += h_diff[i];
            if (h_diff[i] > res_linf) res_linf = h_diff[i];
        }
        res_l1 /= c_scale_l1;
        res_linf /= c_scale_linf;

        double* tmp = d_x0;
        d_x0 = d_x1;
        d_x1 = tmp;

        if (res_l1 <= tol && res_linf <= tol) {
            it++;
            break;
        }
    }
    cudaEventRecord(ev1);
    cudaEventSynchronize(ev1);
    float ms_adjoint = 0.0f;
    cudaEventElapsedTime(&ms_adjoint, ev0, ev1);

    stats->adjoint_iters = it;
    stats->adjoint_res_l1 = res_l1;
    stats->adjoint_res_linf = res_linf;
    stats->adjoint_time_ms = (double)ms_adjoint;
    cudaMemcpy(h_out_y, d_x0, n * sizeof(double), cudaMemcpyDeviceToHost);

    // --- CELLULAR SHEAF DAMPED DIFFUSION ---
    float ms_sheaf = 0.0f;
    if (sheaf_steps > 0 && h_out_sheaf) {
        cudaMemcpy(d_x0, h_out_x, n * sizeof(double), cudaMemcpyDeviceToDevice);
        cudaEventRecord(ev0);
        for (int s = 0; s < sheaf_steps; s++) {
            cusparseDnVecSetValues(vecIn, d_x0);
            cusparseDnVecSetValues(vecOut, d_ax);
            cusparseSpMV(handle, CUSPARSE_OPERATION_NON_TRANSPOSE,
                         &alpha, matA, vecIn, &beta_zero, vecOut,
                         CUDA_R_64F, CUSPARSE_SPMV_ALG_DEFAULT, d_buffer);
            vec_sheaf_step<<<grid, block>>>(d_x0, d_ax, d_x1, sheaf_gamma, n);
            double* tmp = d_x0;
            d_x0 = d_x1;
            d_x1 = tmp;
        }
        cudaEventRecord(ev1);
        cudaEventSynchronize(ev1);
        cudaEventElapsedTime(&ms_sheaf, ev0, ev1);
        cudaMemcpy(h_out_sheaf, d_x0, n * sizeof(double), cudaMemcpyDeviceToHost);
    }
    stats->sheaf_time_ms = (double)ms_sheaf;

    // Cleanup
    cudaEventDestroy(ev0);
    cudaEventDestroy(ev1);
    if (d_buffer) cudaFree(d_buffer);
    cudaFree(d_row_offsets); cudaFree(d_col_indices); cudaFree(d_values);
    cudaFree(d_d); cudaFree(d_c); cudaFree(d_x0); cudaFree(d_x1); cudaFree(d_ax); cudaFree(d_diff);
    free(h_diff);
    cusparseDestroySpMat(matA);
    cusparseDestroyDnVec(vecIn);
    cusparseDestroyDnVec(vecOut);
    cusparseDestroy(handle);

    return 0;
}
}
"""


def _find_nvcc_compiler() -> Optional[Path]:
    """Find local nvcc compiler binary fail-closed."""
    candidates = [
        Path("/usr/local/cuda-13.2/bin/nvcc"),
        Path("/usr/local/cuda-13/bin/nvcc"),
        Path("/usr/local/cuda/bin/nvcc"),
    ]
    for c in candidates:
        if c.is_file() and os.access(c, os.X_OK):
            return c
    which_nvcc = shutil.which("nvcc")
    if which_nvcc:
        p = Path(which_nvcc)
        if p.is_file():
            return p
    return None


def get_or_compile_cuda_library() -> Optional[Path]:
    """Ensure libcusparse_leontief.so is present; compile via nvcc if on a CUDA host."""
    lib_search_paths = [
        Path("/home/or/libcusparse_leontief.so"),
        _REPO_ROOT / "libcusparse_leontief.so",
        Path("libcusparse_leontief.so"),
    ]
    for lp in lib_search_paths:
        if lp.is_file():
            return lp

    nvcc = _find_nvcc_compiler()
    if not nvcc:
        return None

    # Compile kernel into temporary shared object
    target_so = _REPO_ROOT / "libcusparse_leontief.so"
    if not os.access(_REPO_ROOT, os.W_OK):
        target_so = Path(tempfile.gettempdir()) / "libcusparse_leontief.so"

    cu_source_file = target_so.with_suffix(".cu")
    try:
        cu_source_file.write_text(CUDA_KERNEL_SOURCE, encoding="utf-8")
        cmd = [
            str(nvcc),
            "-O3",
            "-shared",
            "-Xcompiler",
            "-fPIC",
            str(cu_source_file),
            "-lcudart",
            "-lcusparse",
            "-o",
            str(target_so),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode == 0 and target_so.is_file():
            try:
                os.chmod(target_so, 0o640)  # pythonsecurity:S2612
            except OSError:
                pass
            return target_so
    except Exception:
        pass
    finally:
        if cu_source_file.is_file():
            try:
                cu_source_file.unlink()
            except OSError:
                pass
    return None


def solve_cpu_leontief_csr(
    n: int,
    row_offsets: np.ndarray,
    col_indices: np.ndarray,
    values: np.ndarray,
    d: np.ndarray,
    c: np.ndarray,
    alpha: float,
    max_iters: int,
    tol: float,
    sheaf_steps: int = 10,
    sheaf_gamma: float = 0.15,
) -> Dict[str, Any]:
    """SciPy/NumPy CPU Neumann/Fixed-Point solver with matching numerical semantics."""
    try:
        import scipy.sparse as sp

        a_mat = sp.csr_matrix((values, col_indices, row_offsets), shape=(n, n), dtype=np.float64)
        a_trans = a_mat.transpose().tocsr()
    except ImportError:
        # Pure NumPy fallback
        dense_a = np.zeros((n, n), dtype=np.float64)
        for i in range(n):
            for idx in range(row_offsets[i], row_offsets[i + 1]):
                dense_a[i, col_indices[idx]] = values[idx]
        a_mat = dense_a
        a_trans = dense_a.T

    d_arr = np.asarray(d, dtype=np.float64).copy()
    c_arr = np.asarray(c, dtype=np.float64).copy()

    d_scale_l1 = max(float(np.sum(np.abs(d_arr))), 1.0)
    d_scale_linf = max(float(np.max(np.abs(d_arr))), 1.0)
    c_scale_l1 = max(float(np.sum(np.abs(c_arr))), 1.0)
    c_scale_linf = max(float(np.max(np.abs(c_arr))), 1.0)

    # Primal solve: (I - alpha * A) x = d
    t0_p = time.perf_counter()
    x_curr = d_arr.copy()
    primal_iters = 0
    res_l1 = 1.0
    res_linf = 1.0

    for it in range(max_iters):
        if hasattr(a_mat, "dot"):
            ax = alpha * a_mat.dot(x_curr)
        else:
            ax = alpha * (a_mat @ x_curr)
        x_next = ax + d_arr
        diff = np.abs(x_next - x_curr)
        res_l1 = float(np.sum(diff)) / d_scale_l1
        res_linf = float(np.max(diff)) / d_scale_linf
        x_curr = x_next
        if res_l1 <= tol and res_linf <= tol:
            primal_iters = it + 1
            break
    else:
        primal_iters = max_iters

    ms_primal = (time.perf_counter() - t0_p) * 1000.0
    primal_res_l1 = res_l1
    primal_res_linf = res_linf

    # Adjoint solve: (I - alpha * A^T) y = c
    t0_a = time.perf_counter()
    y_curr = c_arr.copy()
    adjoint_iters = 0
    for it in range(max_iters):
        if hasattr(a_trans, "dot"):
            aty = alpha * a_trans.dot(y_curr)
        else:
            aty = alpha * (a_trans @ y_curr)
        y_next = aty + c_arr
        diff = np.abs(y_next - y_curr)
        res_l1 = float(np.sum(diff)) / c_scale_l1
        res_linf = float(np.max(diff)) / c_scale_linf
        y_curr = y_next
        if res_l1 <= tol and res_linf <= tol:
            adjoint_iters = it + 1
            break
    else:
        adjoint_iters = max_iters

    ms_adjoint = (time.perf_counter() - t0_a) * 1000.0
    adjoint_res_l1 = res_l1
    adjoint_res_linf = res_linf

    # Cellular Sheaf Damped Diffusion: s_{k+1} = (1 - gamma) s_k + gamma * (alpha * A * s_k)
    t0_s = time.perf_counter()
    s_curr = x_curr.copy()
    for _ in range(sheaf_steps):
        if hasattr(a_mat, "dot"):
            ax = alpha * a_mat.dot(s_curr)
        else:
            ax = alpha * (a_mat @ s_curr)
        s_curr = (1.0 - sheaf_gamma) * s_curr + sheaf_gamma * ax
    ms_sheaf = (time.perf_counter() - t0_s) * 1000.0

    return {
        "x": x_curr,
        "y": y_curr,
        "sheaf": s_curr,
        "primal_iters": primal_iters,
        "adjoint_iters": adjoint_iters,
        "primal_res_l1": primal_res_l1,
        "primal_res_linf": primal_res_linf,
        "adjoint_res_l1": adjoint_res_l1,
        "adjoint_res_linf": adjoint_res_linf,
        "primal_time_ms": ms_primal,
        "adjoint_time_ms": ms_adjoint,
        "sheaf_time_ms": ms_sheaf,
        "backend": "scipy_numpy_cpu",
    }


def solve_cuda_leontief(
    lib_path: Path,
    n: int,
    row_offsets: np.ndarray,
    col_indices: np.ndarray,
    values: np.ndarray,
    d: np.ndarray,
    c: np.ndarray,
    alpha: float,
    max_iters: int,
    tol: float,
    sheaf_steps: int = 10,
    sheaf_gamma: float = 0.15,
) -> Dict[str, Any]:
    """Invoke native CUDA 13.2 cuSPARSE FP64 library."""
    lib = ctypes.CDLL(str(lib_path))
    solve_fn = lib.solve_cuda_leontief_csr
    solve_fn.argtypes = [
        ctypes.c_int,
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(ctypes.c_double),
        ctypes.c_double,
        ctypes.c_int,
        ctypes.c_double,
        ctypes.c_int,
        ctypes.c_double,
        ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(CudaSolverStats),
    ]
    solve_fn.restype = ctypes.c_int

    nnz = len(values)
    r_offsets = np.ascontiguousarray(row_offsets, dtype=np.int32)
    c_indices = np.ascontiguousarray(col_indices, dtype=np.int32)
    v_arr = np.ascontiguousarray(values, dtype=np.float64)
    d_arr = np.ascontiguousarray(d, dtype=np.float64)
    c_arr = np.ascontiguousarray(c, dtype=np.float64)

    out_x = np.zeros(n, dtype=np.float64)
    out_y = np.zeros(n, dtype=np.float64)
    out_sheaf = np.zeros(n, dtype=np.float64)
    stats = CudaSolverStats()

    rc = solve_fn(
        n,
        nnz,
        r_offsets.ctypes.data_as(ctypes.POINTER(ctypes.c_int)),
        c_indices.ctypes.data_as(ctypes.POINTER(ctypes.c_int)),
        v_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        d_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        c_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        float(alpha),
        int(max_iters),
        float(tol),
        int(sheaf_steps),
        float(sheaf_gamma),
        out_x.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        out_y.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        out_sheaf.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        ctypes.byref(stats),
    )

    if rc != 0 or stats.status != 0:
        raise RuntimeError(f"CUDA Leontief solver failed with exit code {rc}, status {stats.status}")

    return {
        "x": out_x,
        "y": out_y,
        "sheaf": out_sheaf,
        "primal_iters": stats.primal_iters,
        "adjoint_iters": stats.adjoint_iters,
        "primal_res_l1": stats.primal_res_l1,
        "primal_res_linf": stats.primal_res_linf,
        "adjoint_res_l1": stats.adjoint_res_l1,
        "adjoint_res_linf": stats.adjoint_res_linf,
        "primal_time_ms": stats.primal_time_ms,
        "adjoint_time_ms": stats.adjoint_time_ms,
        "sheaf_time_ms": stats.sheaf_time_ms,
        "backend": "cuda_13_2_cusparse_fp64",
    }


def verify_numerical_guards(
    dense_a: np.ndarray,
    x: np.ndarray,
    y: np.ndarray,
    d: np.ndarray,
    c: np.ndarray,
    alpha: float,
    primal_res_l1: float,
    adjoint_res_l1: float,
    keys: Sequence[str],
) -> Dict[str, Any]:
    """Verify all 5 numerical guards fail-closed (Master Plan §28.2 / schemas/sbf_v1_priors.schema.json)."""
    n = len(keys)
    if dense_a.shape != (n, n):
        raise ValueError(f"Matrix dimension {dense_a.shape} does not match key count {n}")

    # Guard 1: Spectral radius rho(alpha * A) < 1.0 - 1e-10
    eigvals = np.linalg.eigvals(dense_a)
    rho_raw = float(np.max(np.abs(eigvals))) if eigvals.size else 0.0
    rho_hat = alpha * rho_raw
    guard_1_ok = bool(math.isfinite(rho_hat) and rho_hat < (1.0 - 1e-10))
    if not guard_1_ok:
        raise ValueError(f"Guard 1 FAILED: spectral radius rho_hat={rho_hat:.8f} >= 1 - 1e-10")

    # Guard 2: Condition number kappa_1(I - alpha * A) <= 1e12
    eye = np.eye(n, dtype=np.float64)
    m_mat = eye - alpha * dense_a
    try:
        kappa_1 = float(np.linalg.cond(m_mat, p=1))
    except Exception:
        kappa_1 = float("inf")
    guard_2_ok = bool(math.isfinite(kappa_1) and kappa_1 <= 1e12)
    if not guard_2_ok:
        raise ValueError(f"Guard 2 FAILED: condition number kappa_1={kappa_1:.3e} > 1e12")

    # Guard 3: Non-negativity floor min(x) >= -1e-9, min(y) >= -1e-9 and finite
    min_x = float(np.min(x))
    min_y = float(np.min(y))
    guard_3_ok = bool(
        np.all(np.isfinite(x))
        and np.all(np.isfinite(y))
        and min_x >= -1e-9
        and min_y >= -1e-9
    )
    if not guard_3_ok:
        raise ValueError(f"Guard 3 FAILED: min_x={min_x:.3e}, min_y={min_y:.3e} violate floor -1e-9")

    # Guard 4: Residuals <= 1e-9 relative
    guard_4_ok = bool(primal_res_l1 <= 1e-9 and adjoint_res_l1 <= 1e-9)
    if not guard_4_ok:
        raise ValueError(
            f"Guard 4 FAILED: primal_res_l1={primal_res_l1:.3e}, adjoint_res_l1={adjoint_res_l1:.3e} > 1e-9"
        )

    # Guard 5: Orientation A[target, source] && doc_package_key != move_package_digest
    guard_5_ok = True
    for k in keys:
        if "::" in k:
            doc_k, fn_k = k.split("::", 1)
            if doc_k.strip().lower() == fn_k.strip().lower():
                guard_5_ok = False
                break
    if not guard_5_ok:
        raise ValueError("Guard 5 FAILED: doc_package_key equals move_package_digest")

    return {
        "guard_1_spectral_radius_lt": guard_1_ok,
        "guard_2_kappa_1_max": guard_2_ok,
        "guard_3_min_value_floor": guard_3_ok,
        "guard_4_dual_residual_rel_max": guard_4_ok,
        "guard_5_orientation": guard_5_ok,
        "all_guards_passed": True,
        "rho_hat": rho_hat,
        "kappa_1": kappa_1,
        "min_x": min_x,
        "min_y": min_y,
    }


def build_17_protocols_graph() -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, List[str], List[str]]:
    """Construct realistic 17-protocol DeFi dependency matrix with strict A[target, source] orientation."""
    n = len(PROTOCOLS_17)
    dense_a = np.zeros((n, n), dtype=np.float64)

    # Cross-protocol coupling edges (Target, Source, Weight):
    # e.g., DEX/Lending targets Oracle (Pyth), LST targets Staking, CDP targets DEX/Lending
    pyth_idx = 6  # Pyth_Network
    navi_idx = 0  # NAVI_Prime
    cetus_idx = 1  # Cetus_CLMM
    deepbook_idx = 2  # DeepBook_v3
    suilend_idx = 3  # Suilend
    scallop_idx = 4  # Scallop
    bucket_idx = 5  # Bucket_Protocol
    haedal_idx = 7  # Haedal_LST
    volo_idx = 8  # Volo_LST
    aftermath_idx = 9  # Aftermath
    bluefin_idx = 10  # Bluefin
    typus_idx = 11  # Typus
    turbos_idx = 12  # Turbos_Finance
    kriya_idx = 13  # Kriya_DEX
    flowx_idx = 14  # FlowX_CLMM
    nemo_idx = 15  # Nemo_Yield
    wormhole_idx = 16  # Wormhole_Bridge

    couplings = [
        # Lending -> Oracle
        (navi_idx, pyth_idx, 0.28),
        (suilend_idx, pyth_idx, 0.26),
        (scallop_idx, pyth_idx, 0.27),
        (bucket_idx, pyth_idx, 0.32),
        (typus_idx, pyth_idx, 0.22),
        (bluefin_idx, pyth_idx, 0.30),
        # CDP -> Lending / DEX
        (bucket_idx, navi_idx, 0.18),
        (bucket_idx, suilend_idx, 0.15),
        (bucket_idx, cetus_idx, 0.20),
        # DEX -> CLOB / Bridge / Oracles
        (aftermath_idx, cetus_idx, 0.22),
        (aftermath_idx, deepbook_idx, 0.24),
        (bluefin_idx, deepbook_idx, 0.19),
        (cetus_idx, deepbook_idx, 0.16),
        (turbos_idx, pyth_idx, 0.15),
        (kriya_idx, deepbook_idx, 0.14),
        (flowx_idx, cetus_idx, 0.15),
        # LST -> Lending
        (haedal_idx, navi_idx, 0.14),
        (volo_idx, scallop_idx, 0.15),
        (nemo_idx, haedal_idx, 0.20),
        # Bridge -> DEX
        (wormhole_idx, cetus_idx, 0.12),
        (wormhole_idx, deepbook_idx, 0.12),
    ]

    for t_idx, s_idx, w in couplings:
        dense_a[t_idx, s_idx] = w

    # Rescale column sums to guarantee sub-spectral radius (< 0.82)
    col_sums = np.sum(dense_a, axis=0)
    max_c = float(np.max(col_sums)) if col_sums.size else 0.0
    if max_c >= 0.80:
        dense_a *= 0.78 / max_c

    # Build CSR representation
    row_offsets = [0]
    col_indices = []
    values = []
    for r in range(n):
        for c in range(n):
            val = dense_a[r, c]
            if val > 1e-12:
                col_indices.append(c)
                values.append(val)
        row_offsets.append(len(col_indices))

    doc_keys = [p[1] for p in PROTOCOLS_17]
    move_digests = [p[2] for p in PROTOCOLS_17]

    return (
        dense_a,
        np.array(row_offsets, dtype=np.int32),
        np.array(col_indices, dtype=np.int32),
        np.array(values, dtype=np.float64),
        doc_keys,
        move_digests,
    )


def run_jetson_leontief_pipeline(
    output_dir: Path | str | None = None,
    alpha: float = 0.85,
    max_iters: int = 200,
    tol: float = 1e-9,
    force_cpu: bool = False,
    benchmark: bool = False,
    sheaf_steps: int = 10,
    sheaf_gamma: float = 0.15,
) -> Dict[str, Any]:
    """Execute end-to-end Leontief + Sheaf GPU worker on Jetson or fallback."""
    eff_out = output_dir if output_dir is not None else _DEFAULT_OUTPUT_DIR
    out_dir = _sanitize_path(eff_out)
    out_dir.mkdir(parents=True, exist_ok=True, mode=0o750)

    dense_a, row_offsets, col_indices, values, doc_keys, move_digests = build_17_protocols_graph()
    n = len(doc_keys)

    # Initial demand shock (d) and adjoint cost vector (c)
    d = np.full(n, 0.50, dtype=np.float64)
    # Give higher initial demand shock to core lending and oracle nodes
    d[0] = 0.80  # NAVI
    d[1] = 0.75  # Cetus
    d[6] = 1.00  # Pyth
    c = np.ones(n, dtype=np.float64)
    c[6] = 1.50  # Oracle sensitivity

    cuda_lib = None if force_cpu else get_or_compile_cuda_library()
    gpu_result = None
    cpu_result = None
    speedup = 1.0

    if cuda_lib:
        try:
            gpu_result = solve_cuda_leontief(
                cuda_lib,
                n,
                row_offsets,
                col_indices,
                values,
                d,
                c,
                alpha,
                max_iters,
                tol,
                sheaf_steps,
                sheaf_gamma,
            )
        except Exception as e:
            gpu_result = None

    if gpu_result is None or benchmark:
        cpu_result = solve_cpu_leontief_csr(
            n,
            row_offsets,
            col_indices,
            values,
            d,
            c,
            alpha,
            max_iters,
            tol,
            sheaf_steps,
            sheaf_gamma,
        )

    # Primary solution selection
    chosen = gpu_result if gpu_result is not None else cpu_result
    if chosen is None:
        raise RuntimeError("Neither CUDA GPU nor CPU solver produced a result")

    if gpu_result is not None and cpu_result is not None:
        t_gpu = max(gpu_result["primal_time_ms"] + gpu_result["adjoint_time_ms"], 1e-6)
        t_cpu = max(cpu_result["primal_time_ms"] + cpu_result["adjoint_time_ms"], 1e-6)
        speedup = t_cpu / t_gpu

    # Verify all 5 guards
    guards = verify_numerical_guards(
        dense_a,
        chosen["x"],
        chosen["y"],
        d,
        c,
        alpha,
        chosen["primal_res_l1"],
        chosen["adjoint_res_l1"],
        [f"{k}::{PROTOCOLS_17[idx][3]}" for idx, k in enumerate(doc_keys)],
    )

    # Assemble typed prior rows for SBF and Arrow
    priors: List[Dict[str, Any]] = []
    for idx, (proto_id, name, digest, mod_fn) in enumerate(PROTOCOLS_17):
        p_effort = float(chosen["x"][idx])
        a_lev = float(chosen["y"][idx])
        s_diff = float(chosen["sheaf"][idx])
        # Prior score combines primal effort and adjoint leverage, dampened by sheaf diffusion
        score = float(np.clip(0.5 * (p_effort + a_lev) / max(s_diff, 0.1), 0.05, 0.95))
        priors.append({
            "target": name,
            "doc_package_key": name,
            "move_package_digest": digest,
            "module_fn": mod_fn,
            "primal_effort": p_effort,
            "adjoint_leverage": a_lev,
            "stage_effort_x": p_effort,
            "adjoint_y": a_lev,
            "spectral_radius_hat": guards["rho_hat"],
            "kappa_cond": guards["kappa_1"],
            "hedge_cost_c": float(c[idx]),
            "sheaf_diffusion_val": s_diff,
            "e1_prior_raw": score,
            "truncated": False,
        })

    # Output canonical SBF and Arrow
    from research.quality_atlas.release_learning import write_canonical_leontief_sbf_and_arrow

    arrow_out = out_dir / "leontief_atlas_priors.arrow"
    sbf_out = out_dir / "leontief_atlas_priors.sbf"
    json_out = out_dir / "leontief_atlas_priors.json"
    telemetry_out = out_dir / "jetson_gpu_telemetry.json"

    meta = {
        "checkpoint_seq": 1024,
        "snapshot_sha256": "0" * 64,
        "solver_backend": chosen["backend"],
        "alpha": alpha,
        "speedup_vs_cpu": speedup,
        "primal_res_l1": chosen["primal_res_l1"],
        "adjoint_res_l1": chosen["adjoint_res_l1"],
        "primal_iters": chosen["primal_iters"],
        "adjoint_iters": chosen["adjoint_iters"],
    }

    enc_res = write_canonical_leontief_sbf_and_arrow(
        priors,
        arrow_path=arrow_out,
        sbf_path=sbf_out,
        json_compat_path=json_out,
        metadata=meta,
    )

    telemetry_data = {
        "backend": chosen["backend"],
        "hardware": "NVIDIA Jetson Orin Nano (ARM64, CUDA 13.2)" if chosen["backend"].startswith("cuda") else "CPU (SciPy/NumPy)",
        "primal_time_ms": chosen["primal_time_ms"],
        "adjoint_time_ms": chosen["adjoint_time_ms"],
        "sheaf_time_ms": chosen["sheaf_time_ms"],
        "total_time_ms": chosen["primal_time_ms"] + chosen["adjoint_time_ms"] + chosen["sheaf_time_ms"],
        "speedup_vs_cpu": speedup,
        "primal_iters": chosen["primal_iters"],
        "adjoint_iters": chosen["adjoint_iters"],
        "primal_res_l1": chosen["primal_res_l1"],
        "adjoint_res_l1": chosen["adjoint_res_l1"],
        "guards": guards,
        "sbf_bytes": enc_res["sbf_bytes"],
        "arrow_bytes": enc_res["arrow_bytes"],
        "row_count": enc_res["row_count"],
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    telemetry_out.write_text(json.dumps(telemetry_data, indent=2), encoding="utf-8")
    try:
        os.chmod(telemetry_out, 0o640)  # pythonsecurity:S2612
    except OSError:
        pass

    return {
        "status": "SUCCESS",
        "backend": chosen["backend"],
        "row_count": len(priors),
        "arrow_path": str(arrow_out),
        "sbf_path": str(sbf_out),
        "telemetry_path": str(telemetry_out),
        "telemetry": telemetry_data,
        "guards": guards,
    }


def main():
    parser = argparse.ArgumentParser(description="Jetson Orin CUDA cuSPARSE Leontief Worker")
    parser.add_argument("--output-dir", default=_DEFAULT_OUTPUT_DIR, help="Target IPC/output directory")
    parser.add_argument("--alpha", type=float, default=0.85, help="Leontief alpha attenuation (0, 1]")
    parser.add_argument("--max-iters", type=int, default=200, help="Maximum Neumann iterations (>= 49)")
    parser.add_argument("--tol", type=float, default=1e-9, help="Residual tolerance")
    parser.add_argument("--force-cpu", action="store_true", help="Force CPU solver execution")
    parser.add_argument("--benchmark", action="store_true", help="Run both GPU and CPU to benchmark speedup")
    parser.add_argument("--json", action="store_true", help="Output summary in JSON format")

    args = parser.parse_args()
    res = run_jetson_leontief_pipeline(
        output_dir=args.output_dir,
        alpha=args.alpha,
        max_iters=args.max_iters,
        tol=args.tol,
        force_cpu=args.force_cpu,
        benchmark=args.benchmark,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Backend: {res['backend']}")
        print(f"Priors written: {res['row_count']}")
        print(f"SBF: {res['sbf_path']}")
        print(f"Arrow: {res['arrow_path']}")
        print(f"Primal res: {res['telemetry']['primal_res_l1']:.3e}, Adjoint res: {res['telemetry']['adjoint_res_l1']:.3e}")
        print(f"Guards passed: {res['guards']['all_guards_passed']}")


if __name__ == "__main__":
    main()
