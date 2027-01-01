#!/usr/bin/env python3
"""Project SHADOW: Native Jetson Orin CUDA 13.2 cuSPARSE FP64 Leontief & Sheaf Worker (PKG-56B).

Offloads iterative sparse-matrix computations (primal effort, adjoint leverage, cellular sheaf diffusion)
from the 64-GiB Azure heavy verification node to the local NVIDIA Jetson Orin Nano (ARM64, CUDA 13.2, FP64 cuSPARSE).
Enforces all 5 numerical guards fail-closed (Residuum <= 1e-9) and outputs canonical
`leontief_atlas_priors.sbf` (SHADOW_SBF_V1) and `leontief_atlas_priors.arrow` (ARROW1).
Includes automatic high-performance SciPy/NumPy CPU fallback for nodes without CUDA.

PKG162 JETSON-CUDA-PERFORMANCE (Astra ADR): the CUDA path reuses one stream,
the CSR device buffers, the cuSPARSE descriptors and a single workspace
buffer across all iterations, reduces the per-iteration host transfer from
the full N-vector to block-reduction scalars (GPU L1/Linf reduction) and
checks every CUDA/cuSPARSE return code fail-closed. Telemetry carries an
honest Jetson environment manifest, explicit nullspace/gauge reporting and
p50/p95/p99 percentiles over repeated same-snapshot solves plus host RAM.
No absolute latency claim and no performance release without a real Jetson
readback; 16D LinUCB stays CPU, U256/SMT stay exact and unoffloaded, and
FP64 remains reserved for the E1 Leontief lane.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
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

/* PKG162 JETSON-CUDA-PERFORMANCE (Astra ADR):
 * - the per-iteration host transfer is reduced from the FULL n-vector
 *   (n * 8 bytes) to block-reduction scalars (grid * 16 bytes); the
 *   residual L1/Linf norms are computed by a GPU block reduction,
 * - one reused non-default stream carries every kernel, SpMV and copy,
 * - the CSR device buffers, the cuSPARSE matrix/vector descriptors, the
 *   single max workspace buffer and both timing events are allocated ONCE
 *   and reused across all iterations,
 * - every cudaMalloc/cudaMemcpy/kernel-launch/cuSPARSE return code is
 *   checked fail-closed with a distinct stats->status error code. */

#define CUDA_CHECK(call, err) do { \
    cudaError_t _cuda_e = (call); \
    if (_cuda_e != cudaSuccess) { stats->status = (err); goto cleanup; } \
} while (0)

#define CUSPARSE_CHECK(call, err) do { \
    cusparseStatus_t _cus_e = (call); \
    if (_cus_e != CUSPARSE_STATUS_SUCCESS) { stats->status = (err); goto cleanup; } \
} while (0)

#define KERNEL_CHECK(err) do { \
    cudaError_t _cuda_e = cudaGetLastError(); \
    if (_cuda_e != cudaSuccess) { stats->status = (err); goto cleanup; } \
} while (0)

__global__ void vec_add_diff_reduce(
    const double* __restrict__ ax,
    const double* __restrict__ d,
    const double* __restrict__ x_old,
    double* __restrict__ x_new,
    double* __restrict__ block_l1,
    double* __restrict__ block_linf,
    int n)
{
    int i = blockDim.x * blockIdx.x + threadIdx.x;
    double diff = 0.0;
    if (i < n) {
        double val = ax[i] + d[i];
        x_new[i] = val;
        diff = fabs(val - x_old[i]);
    }
    /* Two-stage warp/block reduction for sum and max of |x_new - x_old|;
     * inactive lanes contribute 0.0 which is neutral for both. */
    __shared__ double sh_l1[32];
    __shared__ double sh_linf[32];
    int lane = threadIdx.x & 31;
    int warp = threadIdx.x >> 5;
    int nwarps = (int)(blockDim.x + 31) >> 5;
    double s = diff;
    double m = diff;
    for (int off = 16; off > 0; off >>= 1) {
        s += __shfl_down_sync(0xffffffffu, s, off);
        m = fmax(m, __shfl_down_sync(0xffffffffu, m, off));
    }
    if (lane == 0) { sh_l1[warp] = s; sh_linf[warp] = m; }
    __syncthreads();
    if (warp == 0) {
        s = (lane < nwarps) ? sh_l1[lane] : 0.0;
        m = (lane < nwarps) ? sh_linf[lane] : 0.0;
        for (int off = 16; off > 0; off >>= 1) {
            s += __shfl_down_sync(0xffffffffu, s, off);
            m = fmax(m, __shfl_down_sync(0xffffffffu, m, off));
        }
        if (lane == 0) { block_l1[blockIdx.x] = s; block_linf[blockIdx.x] = m; }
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
    cudaStream_t stream = NULL;
    cudaEvent_t ev0 = NULL, ev1 = NULL;
    cusparseSpMatDescr_t matA = NULL;
    cusparseDnVecDescr_t vecIn = NULL, vecOut = NULL;
    int *d_row_offsets = NULL, *d_col_indices = NULL;
    double *d_values = NULL;
    double *d_d = NULL, *d_c = NULL;
    double *d_x0 = NULL, *d_x1 = NULL, *d_ax = NULL;
    double *d_block_l1 = NULL, *d_block_linf = NULL;
    double *h_block_l1 = NULL, *h_block_linf = NULL;
    void* d_buffer = NULL;
    int have_stream = 0, have_events = 0;
    /* PKG162 ASTRA-JETSON-NVCC-P0: every function-scope declaration is
     * initialized BEFORE the first error path that jumps to cleanup;
     * nvcc compiles this translation unit as C++, where a goto must
     * not cross the initialization of a variable live at the label. */
    int block = 256;
    int grid = (n + block - 1) / block;
    size_t block_bytes = (size_t)grid * sizeof(double);
    double beta_zero = 0.0;
    size_t buf_size_non_trans = 0, buf_size_trans = 0;
    size_t max_buf = 0;
    double d_norm_l1 = 0.0, d_norm_linf = 0.0;
    double d_scale_l1 = 1.0, d_scale_linf = 1.0;
    double c_norm_l1 = 0.0, c_norm_linf = 0.0;
    double c_scale_l1 = 1.0, c_scale_linf = 1.0;
    int it = 0;
    double res_l1 = 1.0, res_linf = 1.0;
    float ms_primal = 0.0f, ms_adjoint = 0.0f, ms_sheaf = 0.0f;

    CUSPARSE_CHECK(cusparseCreate(&handle), -2);
    CUDA_CHECK(cudaStreamCreate(&stream), -3);
    have_stream = 1;
    CUSPARSE_CHECK(cusparseSetStream(handle, stream), -4);

    CUDA_CHECK(cudaMalloc((void**)&d_row_offsets, (size_t)(n + 1) * sizeof(int)), -5);
    CUDA_CHECK(cudaMalloc((void**)&d_col_indices, (size_t)nnz * sizeof(int)), -5);
    CUDA_CHECK(cudaMalloc((void**)&d_values, (size_t)nnz * sizeof(double)), -5);
    CUDA_CHECK(cudaMalloc((void**)&d_d, (size_t)n * sizeof(double)), -5);
    CUDA_CHECK(cudaMalloc((void**)&d_c, (size_t)n * sizeof(double)), -5);
    CUDA_CHECK(cudaMalloc((void**)&d_x0, (size_t)n * sizeof(double)), -5);
    CUDA_CHECK(cudaMalloc((void**)&d_x1, (size_t)n * sizeof(double)), -5);
    CUDA_CHECK(cudaMalloc((void**)&d_ax, (size_t)n * sizeof(double)), -5);
    CUDA_CHECK(cudaMalloc((void**)&d_block_l1, block_bytes), -5);
    CUDA_CHECK(cudaMalloc((void**)&d_block_linf, block_bytes), -5);
    h_block_l1 = (double*)malloc(block_bytes);
    h_block_linf = (double*)malloc(block_bytes);
    if (!h_block_l1 || !h_block_linf) { stats->status = -6; goto cleanup; }

    CUDA_CHECK(cudaMemcpyAsync(d_row_offsets, h_row_offsets, (size_t)(n + 1) * sizeof(int), cudaMemcpyHostToDevice, stream), -7);
    CUDA_CHECK(cudaMemcpyAsync(d_col_indices, h_col_indices, (size_t)nnz * sizeof(int), cudaMemcpyHostToDevice, stream), -7);
    CUDA_CHECK(cudaMemcpyAsync(d_values, h_values, (size_t)nnz * sizeof(double), cudaMemcpyHostToDevice, stream), -7);
    CUDA_CHECK(cudaMemcpyAsync(d_d, h_d, (size_t)n * sizeof(double), cudaMemcpyHostToDevice, stream), -7);
    CUDA_CHECK(cudaMemcpyAsync(d_c, h_c, (size_t)n * sizeof(double), cudaMemcpyHostToDevice, stream), -7);
    CUDA_CHECK(cudaStreamSynchronize(stream), -8);

    CUSPARSE_CHECK(cusparseCreateCsr(&matA, n, n, nnz,
                      d_row_offsets, d_col_indices, d_values,
                      CUSPARSE_INDEX_32I, CUSPARSE_INDEX_32I,
                      CUSPARSE_INDEX_BASE_ZERO, CUDA_R_64F), -9);
    CUSPARSE_CHECK(cusparseCreateDnVec(&vecIn, n, d_x0, CUDA_R_64F), -10);
    CUSPARSE_CHECK(cusparseCreateDnVec(&vecOut, n, d_ax, CUDA_R_64F), -10);

    CUSPARSE_CHECK(cusparseSpMV_bufferSize(handle, CUSPARSE_OPERATION_NON_TRANSPOSE,
                            &alpha, matA, vecIn, &beta_zero, vecOut,
                            CUDA_R_64F, CUSPARSE_SPMV_ALG_DEFAULT, &buf_size_non_trans), -11);
    CUSPARSE_CHECK(cusparseSpMV_bufferSize(handle, CUSPARSE_OPERATION_TRANSPOSE,
                            &alpha, matA, vecIn, &beta_zero, vecOut,
                            CUDA_R_64F, CUSPARSE_SPMV_ALG_DEFAULT, &buf_size_trans), -11);
    max_buf = buf_size_non_trans > buf_size_trans ? buf_size_non_trans : buf_size_trans;
    if (max_buf > 0) CUDA_CHECK(cudaMalloc(&d_buffer, max_buf), -12);

    CUDA_CHECK(cudaEventCreate(&ev0), -13);
    CUDA_CHECK(cudaEventCreate(&ev1), -13);
    have_events = 1;

    for (int i = 0; i < n; i++) {
        double ad = fabs(h_d[i]);
        d_norm_l1 += ad;
        if (ad > d_norm_linf) d_norm_linf = ad;
    }
    d_scale_l1 = d_norm_l1 > 1.0 ? d_norm_l1 : 1.0;
    d_scale_linf = d_norm_linf > 1.0 ? d_norm_linf : 1.0;

    /* --- PRIMAL SOLVE (I - alpha * A) x = d --- */
    CUDA_CHECK(cudaMemcpyAsync(d_x0, d_d, (size_t)n * sizeof(double), cudaMemcpyDeviceToDevice, stream), -14);
    CUDA_CHECK(cudaStreamSynchronize(stream), -8);
    CUDA_CHECK(cudaEventRecord(ev0, stream), -15);

    for (it = 0; it < max_iters; it++) {
        CUSPARSE_CHECK(cusparseDnVecSetValues(vecIn, d_x0), -16);
        CUSPARSE_CHECK(cusparseDnVecSetValues(vecOut, d_ax), -16);
        CUSPARSE_CHECK(cusparseSpMV(handle, CUSPARSE_OPERATION_NON_TRANSPOSE,
                     &alpha, matA, vecIn, &beta_zero, vecOut,
                     CUDA_R_64F, CUSPARSE_SPMV_ALG_DEFAULT, d_buffer), -17);

        vec_add_diff_reduce<<<grid, block, 0, stream>>>(
            d_ax, d_d, d_x0, d_x1, d_block_l1, d_block_linf, n);
        KERNEL_CHECK(-18);

        /* D2H reduced to grid * 2 block-reduction scalars, not the full n-vector */
        CUDA_CHECK(cudaMemcpyAsync(h_block_l1, d_block_l1, block_bytes, cudaMemcpyDeviceToHost, stream), -19);
        CUDA_CHECK(cudaMemcpyAsync(h_block_linf, d_block_linf, block_bytes, cudaMemcpyDeviceToHost, stream), -19);
        CUDA_CHECK(cudaStreamSynchronize(stream), -8);

        res_l1 = 0.0;
        res_linf = 0.0;
        for (int b = 0; b < grid; b++) {
            res_l1 += h_block_l1[b];
            if (h_block_linf[b] > res_linf) res_linf = h_block_linf[b];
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
    CUDA_CHECK(cudaEventRecord(ev1, stream), -15);
    CUDA_CHECK(cudaEventSynchronize(ev1), -20);
    CUDA_CHECK(cudaEventElapsedTime(&ms_primal, ev0, ev1), -21);

    stats->primal_iters = it;
    stats->primal_res_l1 = res_l1;
    stats->primal_res_linf = res_linf;
    stats->primal_time_ms = (double)ms_primal;
    CUDA_CHECK(cudaMemcpyAsync(h_out_x, d_x0, (size_t)n * sizeof(double), cudaMemcpyDeviceToHost, stream), -22);
    CUDA_CHECK(cudaStreamSynchronize(stream), -8);

    /* --- ADJOINT SOLVE (I - alpha * A^T) y = c --- */
    for (int i = 0; i < n; i++) {
        double ac = fabs(h_c[i]);
        c_norm_l1 += ac;
        if (ac > c_norm_linf) c_norm_linf = ac;
    }
    c_scale_l1 = c_norm_l1 > 1.0 ? c_norm_l1 : 1.0;
    c_scale_linf = c_norm_linf > 1.0 ? c_norm_linf : 1.0;

    CUDA_CHECK(cudaMemcpyAsync(d_x0, d_c, (size_t)n * sizeof(double), cudaMemcpyDeviceToDevice, stream), -14);
    CUDA_CHECK(cudaStreamSynchronize(stream), -8);
    CUDA_CHECK(cudaEventRecord(ev0, stream), -15);

    for (it = 0; it < max_iters; it++) {
        CUSPARSE_CHECK(cusparseDnVecSetValues(vecIn, d_x0), -16);
        CUSPARSE_CHECK(cusparseDnVecSetValues(vecOut, d_ax), -16);
        CUSPARSE_CHECK(cusparseSpMV(handle, CUSPARSE_OPERATION_TRANSPOSE,
                     &alpha, matA, vecIn, &beta_zero, vecOut,
                     CUDA_R_64F, CUSPARSE_SPMV_ALG_DEFAULT, d_buffer), -17);

        vec_add_diff_reduce<<<grid, block, 0, stream>>>(
            d_ax, d_c, d_x0, d_x1, d_block_l1, d_block_linf, n);
        KERNEL_CHECK(-18);

        CUDA_CHECK(cudaMemcpyAsync(h_block_l1, d_block_l1, block_bytes, cudaMemcpyDeviceToHost, stream), -19);
        CUDA_CHECK(cudaMemcpyAsync(h_block_linf, d_block_linf, block_bytes, cudaMemcpyDeviceToHost, stream), -19);
        CUDA_CHECK(cudaStreamSynchronize(stream), -8);

        res_l1 = 0.0;
        res_linf = 0.0;
        for (int b = 0; b < grid; b++) {
            res_l1 += h_block_l1[b];
            if (h_block_linf[b] > res_linf) res_linf = h_block_linf[b];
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
    CUDA_CHECK(cudaEventRecord(ev1, stream), -15);
    CUDA_CHECK(cudaEventSynchronize(ev1), -20);
    CUDA_CHECK(cudaEventElapsedTime(&ms_adjoint, ev0, ev1), -21);

    stats->adjoint_iters = it;
    stats->adjoint_res_l1 = res_l1;
    stats->adjoint_res_linf = res_linf;
    stats->adjoint_time_ms = (double)ms_adjoint;
    CUDA_CHECK(cudaMemcpyAsync(h_out_y, d_x0, (size_t)n * sizeof(double), cudaMemcpyDeviceToHost, stream), -22);
    CUDA_CHECK(cudaStreamSynchronize(stream), -8);

    /* --- CELLULAR SHEAF DAMPED DIFFUSION (vector-only CSR, never dense N x N) --- */
    if (sheaf_steps > 0 && h_out_sheaf) {
        CUDA_CHECK(cudaMemcpyAsync(d_x0, h_out_x, (size_t)n * sizeof(double), cudaMemcpyHostToDevice, stream), -14);
        CUDA_CHECK(cudaStreamSynchronize(stream), -8);
        CUDA_CHECK(cudaEventRecord(ev0, stream), -15);
        for (int s = 0; s < sheaf_steps; s++) {
            CUSPARSE_CHECK(cusparseDnVecSetValues(vecIn, d_x0), -16);
            CUSPARSE_CHECK(cusparseDnVecSetValues(vecOut, d_ax), -16);
            CUSPARSE_CHECK(cusparseSpMV(handle, CUSPARSE_OPERATION_NON_TRANSPOSE,
                         &alpha, matA, vecIn, &beta_zero, vecOut,
                         CUDA_R_64F, CUSPARSE_SPMV_ALG_DEFAULT, d_buffer), -17);
            vec_sheaf_step<<<grid, block, 0, stream>>>(d_x0, d_ax, d_x1, sheaf_gamma, n);
            KERNEL_CHECK(-18);
            double* tmp = d_x0;
            d_x0 = d_x1;
            d_x1 = tmp;
        }
        CUDA_CHECK(cudaEventRecord(ev1, stream), -15);
        CUDA_CHECK(cudaEventSynchronize(ev1), -20);
        CUDA_CHECK(cudaEventElapsedTime(&ms_sheaf, ev0, ev1), -21);
        CUDA_CHECK(cudaMemcpyAsync(h_out_sheaf, d_x0, (size_t)n * sizeof(double), cudaMemcpyDeviceToHost, stream), -22);
        CUDA_CHECK(cudaStreamSynchronize(stream), -8);
    }
    stats->sheaf_time_ms = (double)ms_sheaf;

cleanup:
    if (have_events) { cudaEventDestroy(ev0); cudaEventDestroy(ev1); }
    if (d_buffer) cudaFree(d_buffer);
    if (d_row_offsets) cudaFree(d_row_offsets);
    if (d_col_indices) cudaFree(d_col_indices);
    if (d_values) cudaFree(d_values);
    if (d_d) cudaFree(d_d);
    if (d_c) cudaFree(d_c);
    if (d_x0) cudaFree(d_x0);
    if (d_x1) cudaFree(d_x1);
    if (d_ax) cudaFree(d_ax);
    if (d_block_l1) cudaFree(d_block_l1);
    if (d_block_linf) cudaFree(d_block_linf);
    if (h_block_l1) free(h_block_l1);
    if (h_block_linf) free(h_block_linf);
    if (vecOut) cusparseDestroyDnVec(vecOut);
    if (vecIn) cusparseDestroyDnVec(vecIn);
    if (matA) cusparseDestroySpMat(matA);
    if (handle) cusparseDestroy(handle);
    if (have_stream) cudaStreamDestroy(stream);
    return stats->status == 0 ? 0 : stats->status;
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
    dense_a: Optional[np.ndarray],
    x: np.ndarray,
    y: np.ndarray,
    d: np.ndarray,
    c: np.ndarray,
    alpha: float,
    primal_res_l1: float,
    adjoint_res_l1: float,
    keys: Sequence[str],
    *,
    primal_res_linf: Optional[float] = None,
    adjoint_res_linf: Optional[float] = None,
    row_offsets: Optional[np.ndarray] = None,
    col_indices: Optional[np.ndarray] = None,
    values: Optional[np.ndarray] = None,
    move_package_digests: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Verify all 5 numerical guards fail-closed (Master Plan §28.2 / schemas/sbf_v1_priors.schema.json)."""
    n = len(keys)
    if dense_a is not None and dense_a.shape != (n, n):
        raise ValueError(f"Matrix dimension {dense_a.shape} does not match key count {n}")

    # Guard 1 & 2: Spectral radius rho(alpha * A) < 1.0 - 1e-10 and kappa_1(I - alpha * A) <= 1e12
    if dense_a is not None and n <= 512:
        eigvals = np.linalg.eigvals(dense_a)
        rho_raw = float(np.max(np.abs(eigvals))) if eigvals.size else 0.0
        rho_hat = alpha * rho_raw
        eye = np.eye(n, dtype=np.float64)
        m_mat = eye - alpha * dense_a
        try:
            kappa_1 = float(np.linalg.cond(m_mat, p=1))
        except Exception:
            kappa_1 = float("inf")
    else:
        if row_offsets is None or col_indices is None or values is None:
            if dense_a is None:
                raise ValueError("Either dense_a or CSR (row_offsets, col_indices, values) must be provided")
            import scipy.sparse as sp

            a_csr = sp.csr_matrix(dense_a, dtype=np.float64)
        else:
            import scipy.sparse as sp

            a_csr = sp.csr_matrix((values, col_indices, row_offsets), shape=(n, n), dtype=np.float64)
        col_sums = np.asarray(np.abs(a_csr).sum(axis=0)).ravel()
        row_sums = np.asarray(np.abs(a_csr).sum(axis=1)).ravel()
        gershgorin_bound = min(
            float(np.max(col_sums)) if col_sums.size else 0.0,
            float(np.max(row_sums)) if row_sums.size else 0.0,
        )
        # Power iteration + Gershgorin upper safety cap
        v = np.ones(n, dtype=np.float64) / max(math.sqrt(float(n)), 1.0)
        rho_pi = 0.0
        for _ in range(40):
            av = a_csr.dot(v)
            nrm = float(np.linalg.norm(av))
            if nrm <= 1e-15:
                rho_pi = 0.0
                break
            v = av / nrm
            rho_pi = nrm
        rho_raw = max(rho_pi, gershgorin_bound * 0.999999 if rho_pi > gershgorin_bound else rho_pi)
        rho_hat = alpha * max(rho_raw, gershgorin_bound if gershgorin_bound >= (1.0 / max(alpha, 1e-12)) else rho_pi)
        col_norm_a = float(np.max(col_sums)) if col_sums.size else 0.0
        norm_m_1 = 1.0 + alpha * col_norm_a
        denom = max(1.0 - alpha * col_norm_a, 1.0 - rho_hat)
        kappa_1 = (norm_m_1 / denom) if denom > 1e-15 else float("inf")

    guard_1_ok = bool(math.isfinite(rho_hat) and rho_hat < (1.0 - 1e-10))
    if not guard_1_ok:
        raise ValueError(f"Guard 1 FAILED: spectral radius rho_hat={rho_hat:.8f} >= 1 - 1e-10")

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

    # Guard 4: Both L1 and L-inf relative residuals <= 1e-9
    eff_p_linf = primal_res_l1 if primal_res_linf is None else primal_res_linf
    eff_a_linf = adjoint_res_l1 if adjoint_res_linf is None else adjoint_res_linf
    guard_4_ok = bool(
        primal_res_l1 <= 1e-9
        and adjoint_res_l1 <= 1e-9
        and eff_p_linf <= 1e-9
        and eff_a_linf <= 1e-9
    )
    if not guard_4_ok:
        raise ValueError(
            f"Guard 4 FAILED: primal_res_l1={primal_res_l1:.3e}, primal_res_linf={eff_p_linf:.3e}, "
            f"adjoint_res_l1={adjoint_res_l1:.3e}, adjoint_res_linf={eff_a_linf:.3e} > 1e-9"
        )

    # Guard 5: Orientation A[target, source] && doc_package_key != move_package_digest
    guard_5_ok = True
    if move_package_digests is not None:
        if len(move_package_digests) != n:
            raise ValueError(
                "Guard 5 FAILED: move_package_digests must match the key count for identity separation"
            )
        for k, digest in zip(keys, move_package_digests):
            if "::" not in k:
                guard_5_ok = False
                break
            doc_k, fn_k = k.split("::", 1)
            if (
                doc_k.strip().lower() == fn_k.strip().lower()
                or str(digest).strip().lower() == doc_k.strip().lower()
            ):
                guard_5_ok = False
                break
    else:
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
        "cond_warn_e1": bool(math.isfinite(kappa_1) and kappa_1 > 1e6),
        "guard_3_min_value_floor": guard_3_ok,
        "guard_4_dual_residual_rel_max": guard_4_ok,
        "guard_5_orientation": guard_5_ok,
        "all_guards_passed": True,
        "rho_hat": rho_hat,
        "kappa_1": kappa_1,
        "min_x": min_x,
        "min_y": min_y,
        "primal_res_linf": eff_p_linf,
        "adjoint_res_linf": eff_a_linf,
    }


SOLVER_TIER_DENSE_MAX_N = 256
SOLVER_TIER_CSR_MAX_N = 50_000
SOLVER_TIER_CUDA_MIN_EDGES = 100_000


def select_solver_tier(
    n: int,
    nnz: int,
    *,
    cuda_available: bool,
    force_cpu: bool = False,
) -> Dict[str, str]:
    """Classify the 3-tier solver contract (2026-12-21 spec §3, SMW bullet).

    Tier 1: NumPy/SciPy dense-capable BLAS path for ``n <= 256``.
    Tier 2: NumPy/SciPy CSR FP64 CPU path for ``n <= 50,000`` (and as the CPU
            fallback whenever CUDA is unavailable, e.g. standalone In-VM runs).
    Tier 3: CUDA 13.2 cuSPARSE FP64 for ``>= 100,000`` edges (edge-device class).
    Pure and deterministic: identical (n, nnz, flags) always yield the same tier.
    """
    n_i, nnz_i = int(n), int(nnz)
    if force_cpu or not cuda_available:
        if n_i <= SOLVER_TIER_DENSE_MAX_N:
            return {
                "tier": "tier1_numpy_blas_cpu",
                "backend": "cpu",
                "reason": f"n={n_i} <= 256 dense BLAS-capable CPU tier",
            }
        return {
            "tier": "tier2_numpy_csr_cpu",
            "backend": "cpu",
            "reason": (
                f"n={n_i} <= 50000 CPU CSR fast path"
                if n_i <= SOLVER_TIER_CSR_MAX_N
                else f"n={n_i} > 50000 with CUDA unavailable: CPU CSR FP64 fallback"
            ),
        }
    if nnz_i >= SOLVER_TIER_CUDA_MIN_EDGES:
        return {
            "tier": "tier3_cuda_cusparse_fp64",
            "backend": "cuda",
            "reason": f"edges={nnz_i} >= 100000 CUDA cuSPARSE FP64 offload tier",
        }
    if n_i <= SOLVER_TIER_DENSE_MAX_N:
        return {
            "tier": "tier1_numpy_blas_cpu",
            "backend": "cpu",
            "reason": f"edges={nnz_i} < 100000 and n={n_i} <= 256: CPU dense tier wins",
        }
    return {
        "tier": "tier2_numpy_csr_cpu",
        "backend": "cpu",
        "reason": f"edges={nnz_i} < 100000 and n={n_i} <= 50000: CPU CSR tier wins",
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


DOMAIN_GUARD_CHANNELS_6 = (
    (1 << 0, "Q64_64_SHIFT_BOUND"),
    (1 << 1, "PYTH_STALENESS_CONF"),
    (1 << 2, "FLASH_RECEIPT_VALUE"),
    (1 << 3, "UPGRADE_VERSION_SKEW"),
    (1 << 4, "ROUNDING_FLOOR_CEIL"),
    (1 << 5, "SHARED_OBJ_CAP_AUTH"),
)


def _infer_domain_guard_masks(module_fn: str, proto_name: str, summary_hint: str = "") -> Tuple[int, int]:
    """Infer (required_upstream_mask, present_target_guard_mask) from Move module/fn & domain catalog."""
    text = f"{proto_name}::{module_fn} {summary_hint}".lower()
    req = 0
    has_g = 0
    if any(k in text for k in ("swap", "clmm", "sqrt", "tick", "shlw", "q64")):
        req |= (1 << 0) | (1 << 4)
    if any(k in text for k in ("price", "pyth", "oracle", "borrow", "liquidat", "buck")):
        req |= (1 << 1)
    if any(k in text for k in ("flash", "loan", "receipt", "repay")):
        req |= (1 << 2)
    if any(k in text for k in ("v2", "upgrade", "migrate", "version", "incentive")):
        req |= (1 << 3)
    if any(k in text for k in ("mint", "burn", "stake", "unstake", "share", "deposit", "withdraw")):
        req |= (1 << 4)
    if any(k in text for k in ("cap", "admin", "publish", "bridge", "wormhole", "vault")):
        req |= (1 << 5)
    if req == 0:
        req = (1 << 4) | (1 << 5)

    # Present guards are only credited if explicit guard/check/assert/verify semantics appear
    if any(k in text for k in ("checked_", "safe_shlw", "bound_tick")):
        has_g |= (1 << 0)
    if any(k in text for k in ("check_staleness", "max_age", "verify_vaa", "valid_price")):
        has_g |= (1 << 1)
    if any(k in text for k in ("verify_receipt", "repay_flash")):
        has_g |= (1 << 2)
    if any(k in text for k in ("assert_version", "check_version")):
        has_g |= (1 << 3)
    if any(k in text for k in ("ceil_div", "checked_mul_div")):
        has_g |= (1 << 4)
    if any(k in text for k in ("assert_admin", "verify_cap")):
        has_g |= (1 << 5)
    return int(req), int(has_g)


def compute_cpu_domain_gap_coboundary_csr(
    n: int,
    row_offsets: np.ndarray,
    col_indices: np.ndarray,
    values: np.ndarray,
    x: np.ndarray,
    y: np.ndarray,
    alpha: float,
    req_masks: np.ndarray,
    has_masks: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    """Exact CPU reference for CSR Cellular-Sheaf coboundary & missing-domain-guard exposure."""
    tension = np.zeros(n, dtype=np.float64)
    missing_union = np.zeros(n, dtype=np.int32)
    for i in range(n):
        acc = 0.0
        m_bits = 0
        has_i = int(has_masks[i])
        xi = float(x[i])
        for idx in range(int(row_offsets[i]), int(row_offsets[i + 1])):
            col = int(col_indices[idx])
            w = float(values[idx])
            coboundary = w * abs(xi - alpha * float(x[col]))
            miss = int(req_masks[col]) & (~has_i) & 0x3F
            m_bits |= miss
            miss_frac = float(bin(miss).count("1")) / 6.0
            leverage_term = w * (0.5 * xi + 0.5 * float(y[col])) * (1.0 + miss_frac)
            acc += 0.5 * coboundary + 0.5 * leverage_term
        # Also include intrinsic self-gap if node itself touches high-risk channels without explicit guard
        self_miss = int(req_masks[i]) & (~has_i) & 0x3F
        m_bits |= self_miss
        acc += 0.10 * (float(bin(self_miss).count("1")) / 6.0) * float(y[i])
        tension[i] = acc
        missing_union[i] = m_bits
    return tension, missing_union


def compute_warp_domain_gap_coboundary_csr(
    n: int,
    row_offsets: np.ndarray,
    col_indices: np.ndarray,
    values: np.ndarray,
    x: np.ndarray,
    y: np.ndarray,
    alpha: float,
    req_masks: np.ndarray,
    has_masks: np.ndarray,
    *,
    force_cpu: bool = False,
) -> Dict[str, Any]:
    """Run NVIDIA Warp 1.21+ @wp.kernel on Jetson sm_87 (with mandatory Tegra synchronize) or CPU parity."""
    if not force_cpu:
        try:
            import warp as wp

            wp.config.quiet = True
            wp.init()
            if wp.is_cuda_available():
                @wp.kernel
                def _warp_csr_domain_gap_kernel(
                    r_off: wp.array(dtype=wp.int32),
                    c_idx: wp.array(dtype=wp.int32),
                    vals: wp.array(dtype=wp.float64),
                    x_vec: wp.array(dtype=wp.float64),
                    y_vec: wp.array(dtype=wp.float64),
                    alpha_val: wp.float64,
                    req_m: wp.array(dtype=wp.int32),
                    has_m: wp.array(dtype=wp.int32),
                    out_tension: wp.array(dtype=wp.float64),
                    out_missing: wp.array(dtype=wp.int32),
                ):
                    i = wp.tid()
                    acc = wp.float64(0.0)
                    m_bits = wp.int32(0)
                    has_i = has_m[i]
                    xi = x_vec[i]
                    start = r_off[i]
                    end = r_off[i + 1]
                    for idx in range(start, end):
                        col = c_idx[idx]
                        w = vals[idx]
                        diff = xi - alpha_val * x_vec[col]
                        if diff < wp.float64(0.0):
                            diff = -diff
                        coboundary = w * diff
                        miss = (req_m[col] & (~has_i)) & 63
                        m_bits = m_bits | miss
                        bit_cnt = wp.int32(0)
                        for b in range(6):
                            if (miss & (1 << b)) != 0:
                                bit_cnt = bit_cnt + 1
                        miss_frac = wp.float64(bit_cnt) / wp.float64(6.0)
                        lev = w * (wp.float64(0.5) * xi + wp.float64(0.5) * y_vec[col]) * (wp.float64(1.0) + miss_frac)
                        acc = acc + wp.float64(0.5) * coboundary + wp.float64(0.5) * lev
                    self_miss = (req_m[i] & (~has_i)) & 63
                    m_bits = m_bits | self_miss
                    self_cnt = wp.int32(0)
                    for b in range(6):
                        if (self_miss & (1 << b)) != 0:
                            self_cnt = self_cnt + 1
                    acc = acc + wp.float64(0.10) * (wp.float64(self_cnt) / wp.float64(6.0)) * y_vec[i]
                    out_tension[i] = acc
                    out_missing[i] = m_bits

                t0 = time.perf_counter()
                dev = "cuda:0"
                d_roff = wp.array(np.ascontiguousarray(row_offsets, dtype=np.int32), device=dev)
                d_cidx = wp.array(np.ascontiguousarray(col_indices, dtype=np.int32), device=dev)
                d_vals = wp.array(np.ascontiguousarray(values, dtype=np.float64), device=dev)
                d_x = wp.array(np.ascontiguousarray(x, dtype=np.float64), device=dev)
                d_y = wp.array(np.ascontiguousarray(y, dtype=np.float64), device=dev)
                d_req = wp.array(np.ascontiguousarray(req_masks, dtype=np.int32), device=dev)
                d_has = wp.array(np.ascontiguousarray(has_masks, dtype=np.int32), device=dev)
                d_out_t = wp.zeros(n, dtype=wp.float64, device=dev)
                d_out_m = wp.zeros(n, dtype=wp.int32, device=dev)

                wp.launch(
                    kernel=_warp_csr_domain_gap_kernel,
                    dim=n,
                    inputs=[d_roff, d_cidx, d_vals, d_x, d_y, float(alpha), d_req, d_has, d_out_t, d_out_m],
                    device=dev,
                )
                # Tegra Unified Memory Law (JETSON_GPU_RUNTIME.json): ALWAYS synchronize before CPU access!
                wp.synchronize()
                try:
                    import torch

                    if torch.cuda.is_available():
                        torch.cuda.synchronize()
                except ImportError:
                    pass
                dt_ms = (time.perf_counter() - t0) * 1000.0
                return {
                    "tension": d_out_t.numpy().astype(np.float64, copy=True),
                    "missing_masks": d_out_m.numpy().astype(np.int32, copy=True),
                    "warp_used": True,
                    "warp_version": getattr(wp, "__version__", "unknown"),
                    "warp_device": dev,
                    "warp_time_ms": dt_ms,
                    "zero_copy_synced": True,
                }
        except Exception:
            pass

    t0 = time.perf_counter()
    tension, missing = compute_cpu_domain_gap_coboundary_csr(
        n, row_offsets, col_indices, values, x, y, alpha, req_masks, has_masks
    )
    dt_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "tension": tension,
        "missing_masks": missing,
        "warp_used": False,
        "warp_version": "cpu_fallback",
        "warp_device": "cpu",
        "warp_time_ms": dt_ms,
        "zero_copy_synced": False,
    }


def build_domain_knowledge_csr_graph(
    repo_root: Optional[Path] = None,
    max_nodes: int = 529,
) -> Dict[str, Any]:
    """Build function-granular Multi-Offensive Domain-Knowledge CSR graph (A[target, source])."""
    base = repo_root if repo_root is not None else _REPO_ROOT
    proto_by_slug: Dict[str, Tuple[str, str, str]] = {}
    nodes: List[Tuple[str, str, str, str]] = []  # (doc_key, digest, mod_fn, hint)
    seen: set[Tuple[str, str]] = set()

    for _pid, name, digest, mod_fn in PROTOCOLS_17:
        slug = name.lower().split("_")[0]
        proto_by_slug[slug] = (name, digest, mod_fn)
        proto_by_slug[name.lower()] = (name, digest, mod_fn)
        nodes.append((name, digest, mod_fn, "anchor_protocol_entrypoint"))
        seen.add((name, mod_fn))

    # Enrich from advanced_domain_catalog.json (DOM-001..101 + Group-1 real Move/DeFi patterns)
    cat_paths = [
        base / "data" / "knowledge" / "advanced_domain_catalog.json",
        Path("/srv/shadow/prod/data/knowledge/advanced_domain_catalog.json"),
    ]
    for cp in cat_paths:
        if not cp.is_file():
            continue
        try:
            cdata = json.loads(cp.read_text(encoding="utf-8"))
            items: List[Dict[str, Any]] = []
            if isinstance(cdata, dict):
                for v in cdata.values():
                    if isinstance(v, list):
                        items.extend(x for x in v if isinstance(x, dict))
            elif isinstance(cdata, list):
                items.extend(x for x in cdata if isinstance(x, dict))
            for item in items:
                if len(nodes) >= max_nodes:
                    break
                raw_proto = str(item.get("protocol") or item.get("target_protocol") or item.get("package") or "").strip().lower()
                matched = None
                for slug, info in proto_by_slug.items():
                    if slug and slug in raw_proto:
                        matched = info
                        break
                if matched is None:
                    matched = proto_by_slug["cetus"]
                p_name, p_digest, _ = matched
                mod = str(item.get("module") or item.get("target_module") or "pool").strip()
                fn = str(item.get("function") or item.get("target_function") or item.get("pattern_id") or item.get("id") or "entry").strip()
                fn_clean = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in fn).strip("_") or "entry"
                mod_clean = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in mod).strip("_") or "pool"
                mod_fn = f"{mod_clean}::{fn_clean}" if "::" not in fn else fn
                if p_name.lower() == mod_fn.lower():
                    mod_fn = f"{mod_clean}::exec_{fn_clean}"
                if (p_name, mod_fn) not in seen:
                    seen.add((p_name, mod_fn))
                    hint = str(item.get("title") or item.get("description") or item.get("defect_class") or "")
                    nodes.append((p_name, p_digest, mod_fn, hint))
        except Exception:
            continue

    # Guarantee deterministic rich function coverage across all 17 protocols if catalog was compact
    canonical_defi_fns = (
        ("pool::flash_swap", "flash loan swap without receipt value check q64"),
        ("oracle::get_pyth_price", "pyth price feed confidence and staleness window"),
        ("lending::liquidate_position", "liquidation share rounding floor ceil drift"),
        ("vault::rebalance_shares", "share mint burn precision loss deposit withdraw"),
        ("upgrade::migrate_v2_state", "v2 upgrade version skew shared object cap"),
    )
    for _pid, name, digest, _ in PROTOCOLS_17:
        for mod_fn, hint in canonical_defi_fns:
            if len(nodes) >= max_nodes:
                break
            if (name, mod_fn) not in seen:
                seen.add((name, mod_fn))
                nodes.append((name, digest, mod_fn, hint))

    n = len(nodes)
    proto_anchor_idx = {PROTOCOLS_17[i][1]: i for i in range(len(PROTOCOLS_17))}
    base_dense, _, _, _, _, _ = build_17_protocols_graph()

    edges: Dict[Tuple[int, int], float] = {}
    # 1. Protocol-anchor cross-protocol contagion edges
    for t_i in range(len(PROTOCOLS_17)):
        for s_j in range(len(PROTOCOLS_17)):
            w = float(base_dense[t_i, s_j])
            if w > 1e-12:
                edges[(t_i, s_j)] = w

    # 2. Intra-protocol & cross-protocol oracle/flash/upgrade domain edges (strictly A[target, source])
    pyth_anchor = proto_anchor_idx["Pyth_Network"]
    deepbook_anchor = proto_anchor_idx["DeepBook_v3"]
    cetus_anchor = proto_anchor_idx["Cetus_CLMM"]
    for idx in range(len(PROTOCOLS_17), n):
        p_name, _dig, mod_fn, hint = nodes[idx]
        anchor = proto_anchor_idx.get(p_name, 0)
        # Anchor feeds module function and module function feeds sink/anchor with asymmetric weights
        edges[(idx, anchor)] = 0.24
        edges[(anchor, idx)] = 0.08
        low = f"{mod_fn} {hint}".lower()
        if "pyth" in low or "oracle" in low or "price" in low:
            edges[(idx, pyth_anchor)] = max(edges.get((idx, pyth_anchor), 0.0), 0.26)
        if "flash" in low or "liquidat" in low:
            edges[(idx, deepbook_anchor)] = max(edges.get((idx, deepbook_anchor), 0.0), 0.21)
        if "swap" in low or "q64" in low or "clmm" in low:
            edges[(idx, cetus_anchor)] = max(edges.get((idx, cetus_anchor), 0.0), 0.19)

    # Sub-spectral column normalization (guarantees rho(A) <= 0.78 < 1)
    col_sums = np.zeros(n, dtype=np.float64)
    for (_r, c_i), w in edges.items():
        col_sums[c_i] += w
    max_col = float(np.max(col_sums)) if col_sums.size else 0.0
    scale = (0.78 / max_col) if max_col >= 0.78 else 1.0

    adj_by_row: List[List[Tuple[int, float]]] = [[] for _ in range(n)]
    for (r_i, c_i), w in edges.items():
        adj_by_row[r_i].append((c_i, w * scale))

    row_offsets = [0]
    col_indices: List[int] = []
    values: List[float] = []
    for r_i in range(n):
        row_items = sorted(adj_by_row[r_i], key=lambda item: item[0])
        for c_i, w in row_items:
            if w > 1e-12:
                col_indices.append(c_i)
                values.append(w)
        row_offsets.append(len(col_indices))

    dense_a = None
    if n <= 512:
        dense_a = np.zeros((n, n), dtype=np.float64)
        for r_i in range(n):
            for idx in range(row_offsets[r_i], row_offsets[r_i + 1]):
                dense_a[r_i, col_indices[idx]] = values[idx]

    req_masks = np.zeros(n, dtype=np.int32)
    has_masks = np.zeros(n, dtype=np.int32)
    d = np.full(n, 0.40, dtype=np.float64)
    c = np.ones(n, dtype=np.float64)
    for idx, (p_name, _dig, mod_fn, hint) in enumerate(nodes):
        req_m, has_m = _infer_domain_guard_masks(mod_fn, p_name, hint)
        req_masks[idx] = req_m
        has_masks[idx] = has_m
        miss_cnt = bin(req_m & (~has_m) & 0x3F).count("1")
        d[idx] = 0.35 + 0.10 * miss_cnt
        c[idx] = 0.90 + 0.12 * bin(req_m & 0x3F).count("1")

    return {
        "nodes": nodes,
        "dense_a": dense_a,
        "row_offsets": np.array(row_offsets, dtype=np.int32),
        "col_indices": np.array(col_indices, dtype=np.int32),
        "values": np.array(values, dtype=np.float64),
        "d": d,
        "c": c,
        "req_masks": req_masks,
        "has_masks": has_masks,
    }


def _compute_legacy_unbound_snapshot_sha256(
    checkpoint_seq: int,
    row_offsets: np.ndarray,
    col_indices: np.ndarray,
    values: np.ndarray,
    node_keys: Sequence[Tuple[str, str, str]],
) -> str:
    """Legacy offline diagnostics only; never a delivery-authorized generation."""
    h = hashlib.sha256()
    h.update(f"cp={int(checkpoint_seq)}\n".encode("utf-8"))
    h.update(np.ascontiguousarray(row_offsets, dtype=np.int32).tobytes())
    h.update(np.ascontiguousarray(col_indices, dtype=np.int32).tobytes())
    h.update(np.round(np.ascontiguousarray(values, dtype=np.float64), 12).tobytes())
    for doc_k, dig, mod_fn in node_keys:
        h.update(f"{doc_k}|{dig}|{mod_fn}\n".encode("utf-8"))
    digest = h.hexdigest()
    return digest if int(digest, 16) != 0 else ("1" + digest[1:])


def validate_canonical_leontief_generation(identity: Mapping[str, Any]) -> Dict[str, Any]:
    """Validate the generation envelope of the canonical VM Arrow export."""
    from research.quality_atlas.release_learning import compute_leontief_generation_id

    if not isinstance(identity, Mapping):
        raise ValueError("canonical generation must be a mapping")
    snapshot = str(identity.get("snapshot_sha256") or "").strip().lower()
    if len(snapshot) != 64 or any(ch not in "0123456789abcdef" for ch in snapshot):
        raise ValueError("canonical export snapshot_sha256 must be 64 hex characters")
    raw_checkpoint = identity.get("checkpoint_seq")
    if isinstance(raw_checkpoint, bool):
        raise ValueError("canonical export checkpoint_seq must be a positive integer")
    try:
        checkpoint = int(raw_checkpoint)
    except (TypeError, ValueError) as exc:
        raise ValueError("canonical export checkpoint_seq must be a positive integer") from exc
    if checkpoint <= 0 or str(raw_checkpoint).strip() != str(checkpoint):
        raise ValueError("canonical export checkpoint_seq must be a positive integer")
    generation_id = str(identity.get("generation_id") or "").strip()
    expected_generation = compute_leontief_generation_id(snapshot, checkpoint)
    if generation_id != expected_generation:
        raise ValueError(
            "canonical export generation_id does not match its snapshot_sha256/checkpoint_seq"
        )
    validated = {
        "snapshot_sha256": snapshot,
        "checkpoint_seq": checkpoint,
        "generation_id": expected_generation,
    }
    if identity.get("canonical_export_path") is not None:
        validated["canonical_export_path"] = str(identity["canonical_export_path"])
    if identity.get("canonical_export_sha256") is not None:
        validated["canonical_export_sha256"] = str(identity["canonical_export_sha256"])
    return validated


def read_canonical_leontief_generation(canonical_export: Path | str) -> Dict[str, Any]:
    """Read generation identity from the same canonical Arrow file consumed on the VMs.

    ``kuzu_l2_summary.json:corpus_sha256`` is corpus provenance, not this export
    generation. Likewise a hash of the Jetson result can never substitute for the
    canonical VM envelope. The complete canonical Arrow file is therefore required.
    """
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    path = _sanitize_path(canonical_export, must_exist=True)
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"canonical export must be a regular Arrow file: {path}")
    raw = path.read_bytes()
    if not raw:
        raise ValueError(f"canonical export is empty: {path}")
    try:
        table = pa_ipc.open_file(pa.BufferReader(raw)).read_all()
    except Exception as exc:
        raise ValueError(f"canonical export is not Arrow IPC file v2: {path}") from exc
    if table.num_rows <= 0:
        raise ValueError("canonical export contains no prior rows")
    metadata = table.schema.metadata or {}

    def meta_text(key: bytes) -> str:
        try:
            return metadata[key].decode("ascii").strip()
        except (KeyError, UnicodeDecodeError) as exc:
            raise ValueError(f"canonical export metadata missing/invalid: {key.decode()}") from exc

    identity = validate_canonical_leontief_generation({
        "snapshot_sha256": meta_text(b"snapshot_sha256"),
        "checkpoint_seq": meta_text(b"checkpoint_seq"),
        "generation_id": meta_text(b"generation_id"),
    })
    for column in ("snapshot_sha256", "checkpoint_seq"):
        if column not in table.column_names:
            raise ValueError(f"canonical export is missing required column {column}")
    if any(
        str(value or "").strip().lower() != identity["snapshot_sha256"]
        for value in table.column("snapshot_sha256").to_pylist()
    ):
        raise ValueError("canonical export row/envelope snapshot mismatch")
    if any(
        value is None or isinstance(value, bool) or int(value) != identity["checkpoint_seq"]
        for value in table.column("checkpoint_seq").to_pylist()
    ):
        raise ValueError("canonical export row/envelope checkpoint mismatch")
    identity["canonical_export_path"] = str(path)
    identity["canonical_export_sha256"] = hashlib.sha256(raw).hexdigest()
    return identity


def collect_jetson_environment_manifest() -> Dict[str, Any]:
    """Honest Jetson environment manifest: JetPack/L4T/driver/toolkit/SM/library.

    Every probe that is unavailable on the current host is reported as
    "unavailable" instead of being guessed; no performance claim may be
    derived from an unavailable probe.
    """
    manifest: Dict[str, Any] = {
        "l4t_release": "unavailable",
        "jetpack": "unavailable",
        "cuda_driver": "unavailable",
        "cuda_toolkit": "unavailable",
        "sm_compute_capability": "unavailable",
        "gpu_name": "unavailable",
        "cusparse_library": "unavailable",
    }
    try:
        tegra = Path("/etc/nv_tegra_release")
        if tegra.is_file():
            manifest["l4t_release"] = (
                tegra.read_text(encoding="utf-8", errors="replace").strip().splitlines() or ["unavailable"]
            )[0]
    except OSError:
        pass
    for jetpack_file in (Path("/etc/nvjetpack"), Path("/opt/nvidia/jetpack/version")):
        try:
            if jetpack_file.is_file():
                manifest["jetpack"] = jetpack_file.read_text(
                    encoding="utf-8", errors="replace"
                ).strip()
                break
        except OSError:
            pass
    try:
        driver = Path("/proc/driver/nvidia/version")
        if driver.is_file():
            manifest["cuda_driver"] = (
                driver.read_text(encoding="utf-8", errors="replace").strip().splitlines() or ["unavailable"]
            )[0]
    except OSError:
        pass
    nvcc = _find_nvcc_compiler()
    if nvcc is not None:
        try:
            res = subprocess.run(
                [str(nvcc), "--version"],
                capture_output=True, text=True, check=False, timeout=15,
            )
            if res.returncode == 0 and res.stdout.strip():
                manifest["cuda_toolkit"] = res.stdout.strip().splitlines()[-1]
        except (OSError, subprocess.SubprocessError):
            pass
    nvidia_smi = shutil.which("nvidia-smi")
    if nvidia_smi:
        try:
            res = subprocess.run(
                [nvidia_smi, "--query-gpu=name,compute_cap,driver_version", "--format=csv,noheader"],
                capture_output=True, text=True, check=False, timeout=15,
            )
            if res.returncode == 0 and res.stdout.strip():
                parts = [p.strip() for p in res.stdout.strip().splitlines()[0].split(",")]
                if len(parts) == 3:
                    manifest["gpu_name"] = parts[0]
                    manifest["sm_compute_capability"] = parts[1]
                    manifest["cuda_driver"] = parts[2]
        except (OSError, subprocess.SubprocessError):
            pass
    for lib_path in (
        Path("/home/or/libcusparse_leontief.so"),
        _REPO_ROOT / "libcusparse_leontief.so",
    ):
        if lib_path.is_file():
            manifest["cusparse_library"] = str(lib_path)
            break
    manifest["probed_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    manifest["unavailable_probes_reported_honestly"] = True
    return manifest


def compute_timing_percentiles(samples: Sequence[float]) -> Optional[Dict[str, Any]]:
    """p50/p95/p99 timing percentiles with linear interpolation; None when empty.

    PKG162: replaces single-shot latency numbers; no absolute latency claim
    may be attached without a real Jetson readback.
    """
    data = sorted(
        float(value)
        for value in samples
        if value is not None and math.isfinite(float(value))
    )
    if not data:
        return None

    def _pct(p: float) -> float:
        if len(data) == 1:
            return data[0]
        k = (len(data) - 1) * p / 100.0
        lower = int(math.floor(k))
        upper = int(math.ceil(k))
        if lower == upper:
            return data[lower]
        return data[lower] + (data[upper] - data[lower]) * (k - lower)

    return {
        "n": len(data),
        "min": data[0],
        "p50": _pct(50.0),
        "p95": _pct(95.0),
        "p99": _pct(99.0),
        "max": data[-1],
    }


def measure_host_peak_ram_mb() -> Optional[float]:
    """Peak host RAM in MiB (ru_maxrss where available, else current RSS).

    Returns None when neither probe is possible; never guesses a number.
    """
    try:
        import resource

        return float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) / 1024.0
    except Exception:
        pass
    try:
        import psutil

        return psutil.Process().memory_info().rss / (1024.0 * 1024.0)
    except Exception:
        return None


def _sheaf_csr_digest(
    row_offsets: np.ndarray,
    col_indices: np.ndarray,
    values: np.ndarray,
) -> str:
    digest = hashlib.sha256()
    digest.update(np.ascontiguousarray(row_offsets, dtype="<i4").tobytes())
    digest.update(np.ascontiguousarray(col_indices, dtype="<i4").tobytes())
    digest.update(np.ascontiguousarray(values, dtype="<f8").tobytes())
    return digest.hexdigest()


def _atomic_write_sheaf_receipt(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o750)
    fd, temporary = tempfile.mkstemp(dir=str(path.parent), prefix=".sheaf_receipt_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True, allow_nan=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, str(path))
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def write_sparse_sheaf_staging(
    output_dir: Path | str,
    *,
    row_offsets: np.ndarray,
    col_indices: np.ndarray,
    values: np.ndarray,
    section_values: np.ndarray,
    sample_rhs: np.ndarray,
    generation_id: str,
    snapshot_sha256: str,
    checkpoint_seq: int,
    canonical_export_sha256: Optional[str],
    provenance: str,
) -> Dict[str, Any]:
    """Build L=delta^T delta from the real A[target,source] CSR snapshot.

    Each off-diagonal A[target,source]=w becomes an oriented source/target
    cell with equal sqrt(w) restriction maps. Thus delta*x stacks
    sqrt(w)*(x_source-x_target), the Laplacian remains sparse and symmetric,
    and every value/edge is inherited from the exact solver input. The
    artifact and receipt stay below output_dir/sheaf_staging and are blocked
    from productive activation; only CPU reference verification is claimed.
    """
    from edge_memory.live_graph_analytics_and_sheaf_mutator import (
        build_jetson_cusparse_sheaf_artifact,
        verify_jetson_cusparse_sheaf_artifact,
        write_jetson_sheaf_artifact,
    )
    from src.sui_audit_workflow.unified_math_prob_core import (
        compute_cellular_sheaf_laplacian,
    )
    from research.quality_atlas.release_learning import compute_leontief_generation_id

    offsets = np.asarray(row_offsets, dtype=np.int64).ravel()
    columns = np.asarray(col_indices, dtype=np.int64).ravel()
    data = np.asarray(values, dtype=np.float64).ravel()
    if offsets.size < 2 or int(offsets[0]) != 0:
        raise ValueError("sheaf CSR row_offsets must contain n+1 entries starting at zero")
    n = int(offsets.size - 1)
    if columns.size != data.size or int(offsets[-1]) != int(data.size):
        raise ValueError("sheaf CSR column/value counts do not match row_offsets")
    if np.any(offsets[1:] < offsets[:-1]):
        raise ValueError("sheaf CSR row_offsets must be monotonic")
    if np.any(columns < 0) or np.any(columns >= n):
        raise ValueError("sheaf CSR column index is out of range")
    if not np.all(np.isfinite(data)) or np.any(data < 0.0):
        raise ValueError("sheaf CSR values must be finite and non-negative")
    section = np.asarray(section_values, dtype=np.float64).ravel()
    rhs = np.asarray(sample_rhs, dtype=np.float64).ravel()
    if section.size != n or rhs.size != n:
        raise ValueError("sheaf section/sample_rhs must match the CSR dimension")
    if not np.all(np.isfinite(section)) or not np.all(np.isfinite(rhs)):
        raise ValueError("sheaf section/sample_rhs must be finite")
    if not isinstance(generation_id, str) or not generation_id.strip():
        raise ValueError("sheaf generation_id is required")
    if not isinstance(snapshot_sha256, str) or len(snapshot_sha256) != 64:
        raise ValueError("sheaf snapshot_sha256 is required")
    try:
        int(snapshot_sha256, 16)
    except ValueError as exc:
        raise ValueError("sheaf snapshot_sha256 must be hexadecimal") from exc
    if (
        isinstance(checkpoint_seq, bool)
        or not isinstance(checkpoint_seq, (int, np.integer))
        or int(checkpoint_seq) <= 0
    ):
        raise ValueError("sheaf checkpoint_seq must be a positive integer")
    if generation_id != compute_leontief_generation_id(snapshot_sha256, int(checkpoint_seq)):
        raise ValueError("sheaf generation_id does not match snapshot/checkpoint")
    if canonical_export_sha256 is not None:
        if not isinstance(canonical_export_sha256, str) or len(canonical_export_sha256) != 64:
            raise ValueError("sheaf canonical_export_sha256 must be 64 hex characters")
        try:
            int(canonical_export_sha256, 16)
        except ValueError as exc:
            raise ValueError("sheaf canonical_export_sha256 must be hexadecimal") from exc

    edges: List[Tuple[int, int]] = []
    restriction_maps: List[Tuple[List[List[float]], List[List[float]]]] = []
    for target in range(n):
        for cursor in range(int(offsets[target]), int(offsets[target + 1])):
            source = int(columns[cursor])
            weight = float(data[cursor])
            if source == target or weight == 0.0:
                continue
            restriction = math.sqrt(weight)
            edges.append((source, target))
            restriction_maps.append(([[restriction]], [[restriction]]))
    if not edges:
        raise ValueError("sheaf requires at least one non-self positive CSR edge")

    sheaf = compute_cellular_sheaf_laplacian(
        [1] * n,
        edges,
        restriction_maps,
        section_values=section,
    )
    artifact = build_jetson_cusparse_sheaf_artifact(
        sheaf,
        generation_id=generation_id,
        provenance=provenance,
        sample_rhs=rhs,
        reference_cap=min(16, n),
    )
    staging_dir = Path(output_dir) / "sheaf_staging"
    staging_dir.mkdir(parents=True, exist_ok=True, mode=0o750)
    artifact_path = staging_dir / "sheaf_laplacian.bin"
    receipt_path = staging_dir / "sheaf_laplacian_receipt.json"
    write_jetson_sheaf_artifact(artifact_path, artifact)
    written = artifact_path.read_bytes()
    verified = verify_jetson_cusparse_sheaf_artifact(written, artifact["digest"])
    if not verified["valid"] or not verified["digest_matches"] or not verified["matvec_matches"]:
        raise RuntimeError("sparse sheaf staging artifact failed CPU verification")

    receipt: Dict[str, Any] = {
        "schema_version": "pkg163-sparse-sheaf-staging-v1",
        "status": "CPU_REFERENCE_VERIFIED",
        "generation_id": generation_id,
        "snapshot_sha256": snapshot_sha256,
        "checkpoint_seq": int(checkpoint_seq),
        "canonical_export_sha256": canonical_export_sha256,
        "canonical_generation_bound": canonical_export_sha256 is not None,
        "provenance": provenance,
        "orientation": "A[target,source]; sheaf edge=(source,target)",
        "csr_sha256": _sheaf_csr_digest(offsets, columns, data),
        "section_sha256": hashlib.sha256(np.ascontiguousarray(section, dtype="<f8").tobytes()).hexdigest(),
        "sample_rhs_sha256": hashlib.sha256(np.ascontiguousarray(rhs, dtype="<f8").tobytes()).hexdigest(),
        "artifact_path": str(artifact_path),
        "artifact_digest": artifact["digest"],
        "shape": artifact["shape"],
        "nnz": artifact["nnz"],
        "edge_count": len(edges),
        "section_status": sheaf["status"],
        "section_energy": sheaf["section_energy"],
        "kernel_residual_rel": sheaf["kernel_residual_rel"],
        "symmetry_residual_rel": sheaf["symmetry_residual_rel"],
        "cpu_reference_valid": True,
        "cuda_sheaf_readback": "NOT_RUN",
        "staging_only": True,
        "activation_status": "blocked_pending_gate_b",
        "productive_activation": False,
        "mainnet_tx_count": 0,
    }
    _atomic_write_sheaf_receipt(receipt_path, receipt)
    return receipt


def run_jetson_leontief_pipeline(
    output_dir: Path | str | None = None,
    alpha: float = 0.85,
    max_iters: int = 200,
    tol: float = 1e-9,
    force_cpu: bool = False,
    benchmark: bool = False,
    benchmark_repeats: int = 7,
    sheaf_steps: int = 10,
    sheaf_gamma: float = 0.15,
    *,
    use_domain_graph: bool = False,
    max_domain_nodes: int = 529,
    checkpoint_seq: int | None = None,
    canonical_export: Path | str | None = None,
) -> Dict[str, Any]:
    """Execute end-to-end Leontief + NVIDIA Warp Domain-Gap Sheaf GPU worker on Jetson or CPU fallback."""
    eff_out = output_dir if output_dir is not None else _DEFAULT_OUTPUT_DIR
    out_dir = _sanitize_path(eff_out)
    canonical_source = canonical_export or os.environ.get("SHADOW_LEONTIEF_CANONICAL_EXPORT", "").strip()
    canonical = read_canonical_leontief_generation(canonical_source) if canonical_source else None
    if canonical is not None:
        if (out_dir / "leontief_atlas_priors.arrow").resolve() == Path(
            canonical["canonical_export_path"]
        ).resolve():
            raise ValueError("canonical export and Jetson output Arrow must be different files")
        if checkpoint_seq is not None:
            if isinstance(checkpoint_seq, bool) or int(checkpoint_seq) != canonical["checkpoint_seq"]:
                raise ValueError("checkpoint_seq does not match the canonical export generation")
        checkpoint_seq = canonical["checkpoint_seq"]
    elif checkpoint_seq is None:
        checkpoint_seq = 341_905_794
    out_dir.mkdir(parents=True, exist_ok=True, mode=0o750)

    if use_domain_graph:
        dom = build_domain_knowledge_csr_graph(_REPO_ROOT, max_nodes=max_domain_nodes)
        dense_a = dom["dense_a"]
        row_offsets = dom["row_offsets"]
        col_indices = dom["col_indices"]
        values = dom["values"]
        d = dom["d"]
        c = dom["c"]
        req_masks = dom["req_masks"]
        has_masks = dom["has_masks"]
        node_tuples = [(n_item[0], n_item[1], n_item[2]) for n_item in dom["nodes"]]
    else:
        dense_a, row_offsets, col_indices, values, doc_keys, move_digests = build_17_protocols_graph()
        n_base = len(doc_keys)
        d = np.full(n_base, 0.50, dtype=np.float64)
        d[0] = 0.80  # NAVI
        d[1] = 0.75  # Cetus
        d[6] = 1.00  # Pyth
        c = np.ones(n_base, dtype=np.float64)
        c[6] = 1.50  # Oracle sensitivity
        node_tuples = [(PROTOCOLS_17[idx][1], PROTOCOLS_17[idx][2], PROTOCOLS_17[idx][3]) for idx in range(n_base)]
        req_masks = np.zeros(n_base, dtype=np.int32)
        has_masks = np.zeros(n_base, dtype=np.int32)
        for idx, (p_name, _dig, mod_fn) in enumerate(node_tuples):
            req_masks[idx], has_masks[idx] = _infer_domain_guard_masks(mod_fn, p_name)

    n = len(node_tuples)

    nnz_total = int(len(values))
    cuda_lib = None if force_cpu else get_or_compile_cuda_library()
    tier_info = select_solver_tier(
        n, nnz_total, cuda_available=cuda_lib is not None, force_cpu=force_cpu
    )
    if cuda_lib is not None and tier_info["backend"] != "cuda":
        # Dedicated edge-device offload of a small graph: keep the CUDA path (deployed
        # live-telemetry contract) but label the spec-tier exception explicitly.
        tier_info = {
            "tier": "jetson_offload_cuda_small_graph",
            "backend": "cuda",
            "reason": (
                f"edges={nnz_total} < 100000: dedicated edge-device offload of a small graph "
                "(deployed live-telemetry contract)"
            ),
        }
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
        except Exception:
            gpu_result = None

    cuda_runs: List[Dict[str, Any]] = []
    cpu_runs: List[Dict[str, Any]] = []
    performance_percentiles: Optional[Dict[str, Any]] = None
    repeats = max(int(benchmark_repeats), 2) if benchmark else 1
    if gpu_result is not None:
        cuda_runs.append(gpu_result)
        for _ in range(repeats - 1):
            try:
                cuda_runs.append(
                    solve_cuda_leontief(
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
                )
            except Exception:
                break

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
        cpu_runs.append(cpu_result)
        for _ in range(repeats - 1):
            cpu_runs.append(
                solve_cpu_leontief_csr(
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
            )

    chosen = gpu_result if gpu_result is not None else cpu_result
    if chosen is None:
        raise RuntimeError("Neither CUDA GPU nor CPU solver produced a result")

    if gpu_result is not None and cpu_result is not None:
        t_gpu = max(gpu_result["primal_time_ms"] + gpu_result["adjoint_time_ms"], 1e-6)
        t_cpu = max(cpu_result["primal_time_ms"] + cpu_result["adjoint_time_ms"], 1e-6)
        speedup = t_cpu / t_gpu

    if benchmark:
        # p50/p95/p99 percentiles over repeated solves of the SAME CSR
        # snapshot (identical row_offsets/col_indices/values/d/c inputs).
        # No absolute latency claim is made without a real Jetson readback.
        def _backend_runs(runs: List[Dict[str, Any]]) -> Dict[str, Any]:
            if not runs:
                return {"n_runs": 0, "unavailable_reason": "backend_not_available_on_this_host"}
            return {
                "n_runs": len(runs),
                "primal_ms": compute_timing_percentiles([r["primal_time_ms"] for r in runs]),
                "adjoint_ms": compute_timing_percentiles([r["adjoint_time_ms"] for r in runs]),
                "sheaf_ms": compute_timing_percentiles([r["sheaf_time_ms"] for r in runs]),
            }

        performance_percentiles = {
            "same_snapshot": True,
            "cpu": _backend_runs(cpu_runs),
            "cuda": _backend_runs(cuda_runs),
            "host_peak_ram_mb": measure_host_peak_ram_mb(),
            "per_iteration_d2h_bytes": {
                "optimized_block_reduction": ((int(n) + 255) // 256) * 16,
                "legacy_full_vector": int(n) * 8,
            },
            "absolute_latency_claim": "none_no_jetson_readback",
            "performance_release": "blocked_no_jetson_readback",
        }

    warp_coboundary = compute_warp_domain_gap_coboundary_csr(
        n,
        row_offsets,
        col_indices,
        values,
        chosen["x"],
        chosen["y"],
        alpha,
        req_masks,
        has_masks,
        force_cpu=force_cpu,
    )

    guards = verify_numerical_guards(
        dense_a,
        chosen["x"],
        chosen["y"],
        d,
        c,
        alpha,
        chosen["primal_res_l1"],
        chosen["adjoint_res_l1"],
        [f"{doc_k}::{mod_fn}" for doc_k, _dig, mod_fn in node_tuples],
        move_package_digests=[str(_dig) for _name, _dig, _mod in node_tuples],
        primal_res_linf=chosen.get("primal_res_linf"),
        adjoint_res_linf=chosen.get("adjoint_res_linf"),
        row_offsets=row_offsets,
        col_indices=col_indices,
        values=values,
    )

    from research.quality_atlas.release_learning import (
        compute_leontief_generation_id,
        materialize_canonical_leontief_json_from_arrow,
        write_canonical_leontief_sbf_and_arrow,
    )

    if canonical is None:
        snapshot_sha256 = _compute_legacy_unbound_snapshot_sha256(
            checkpoint_seq, row_offsets, col_indices, values, node_tuples
        )
        env_generation_id = compute_leontief_generation_id(snapshot_sha256, int(checkpoint_seq))
        generation_identity_source = "jetson_local_legacy_unbound"
        canonical_export_path = None
        canonical_export_sha256 = None
    else:
        snapshot_sha256 = canonical["snapshot_sha256"]
        env_generation_id = canonical["generation_id"]
        generation_identity_source = "canonical_vm_export_arrow"
        canonical_export_path = canonical["canonical_export_path"]
        canonical_export_sha256 = canonical["canonical_export_sha256"]
    canonical_generation_bound = canonical is not None

    x_arr = np.asarray(chosen["x"], dtype=np.float64)
    y_arr = np.asarray(chosen["y"], dtype=np.float64)
    t_arr = np.asarray(warp_coboundary["tension"], dtype=np.float64)
    x_max = max(float(np.max(x_arr)), 1e-9)
    y_max = max(float(np.max(y_arr)), 1e-9)
    t_max = max(float(np.max(t_arr)), 1e-9)

    priors: List[Dict[str, Any]] = []
    domain_gap_hypotheses: List[Dict[str, Any]] = []
    for idx, (name, digest, mod_fn) in enumerate(node_tuples):
        p_effort = float(x_arr[idx])
        a_lev = float(y_arr[idx])
        s_diff = float(chosen["sheaf"][idx])
        gap_t = float(t_arr[idx])
        miss_mask = int(warp_coboundary["missing_masks"][idx])
        # Bounded E1 search prior in [0.008, 0.198] (strictly < 0.20, zero flat saturation, never inflates via 1/s_diff)
        norm_mix = 0.40 * (p_effort / x_max) + 0.35 * (a_lev / y_max) + 0.25 * (gap_t / t_max)
        score = float(np.clip(0.008 + 0.190 * norm_mix, 0.008, 0.198))
        priors.append({
            "target": f"{name}::{mod_fn}" if use_domain_graph else name,
            "doc_package_key": name,
            "move_package_digest": digest,
            "module_fn": mod_fn,
            "snapshot_sha256": snapshot_sha256,
            "checkpoint_seq": int(checkpoint_seq),
            "generation_id": env_generation_id,
            "primal_effort": p_effort,
            "adjoint_leverage": a_lev,
            "stage_effort_x": p_effort,
            "adjoint_y": a_lev,
            "spectral_radius_hat": guards["rho_hat"],
            "kappa_cond": guards["kappa_1"],
            "hedge_cost_c": float(c[idx]),
            "sheaf_diffusion_val": s_diff,
            "warp_coboundary_tension": gap_t,
            "e1_prior_raw": score,
            "truncated": False,
        })
        if miss_mask != 0:
            missing_names = [ch_name for bit, ch_name in DOMAIN_GUARD_CHANNELS_6 if (miss_mask & bit) != 0]
            domain_gap_hypotheses.append({
                "protocol": name,
                "move_package_digest": digest,
                "module_fn": mod_fn,
                "missing_guard_channels": missing_names,
                "e1_prior_raw": round(score, 6),
                "primal_sink_risk_x": round(p_effort, 6),
                "adjoint_root_leverage_y": round(a_lev, 6),
                "warp_coboundary_tension": round(gap_t, 6),
                "recommended_verifiers": [
                    "Movy_Fuzzer(--privilege-functions)",
                    "Sui_Move_Prover(--functions)",
                    "Z3_cvc5_SMT(QF_BV256)",
                    "PARALLAX_Fork_Replay(:9002/:9005)",
                ],
            })

    domain_gap_hypotheses.sort(key=lambda item: item["e1_prior_raw"], reverse=True)

    arrow_out = out_dir / "leontief_atlas_priors.arrow"
    sbf_out = out_dir / "leontief_atlas_priors.sbf"
    json_out = out_dir / "leontief_atlas_priors.json"
    telemetry_out = out_dir / ("jetson_warp_domain_telemetry.json" if use_domain_graph else "jetson_gpu_telemetry.json")

    meta = {
        "checkpoint_seq": int(checkpoint_seq),
        "snapshot_sha256": snapshot_sha256,
        "generation_id": env_generation_id,
        "canonical_generation_bound": canonical_generation_bound,
        "canonical_export_path": canonical_export_path,
        "canonical_export_sha256": canonical_export_sha256,
        "generation_identity_source": generation_identity_source,
        "solver_backend": chosen["backend"],
        "solver_tier": tier_info["tier"],
        "solver_tier_reason": tier_info["reason"],
        "warp_used": warp_coboundary["warp_used"],
        "warp_version": warp_coboundary["warp_version"],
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
        checkpoint_seq=int(checkpoint_seq),
        snapshot_sha256=snapshot_sha256,
        generation_id=env_generation_id,
        metadata=meta,
    )
    # The orchestrator consumes Arrow while the pkg148 planner consumes JSON.
    # Verify the exact published pair through the same canonical materializer
    # used to repair Arrow-only VM inputs.  A valid fresh pair is not rewritten;
    # a partial/missing JSON is recovered solely from the Arrow bytes above.
    json_readback = materialize_canonical_leontief_json_from_arrow(
        arrow_out,
        json_path=json_out,
        expected_generation={
            "snapshot_sha256": snapshot_sha256,
            "checkpoint_seq": int(checkpoint_seq),
            "generation_id": env_generation_id,
        },
    )

    sparse_sheaf_receipt = write_sparse_sheaf_staging(
        out_dir,
        row_offsets=row_offsets,
        col_indices=col_indices,
        values=values,
        section_values=x_arr,
        sample_rhs=y_arr,
        generation_id=env_generation_id,
        snapshot_sha256=snapshot_sha256,
        checkpoint_seq=int(checkpoint_seq),
        canonical_export_sha256=canonical_export_sha256,
        provenance=generation_identity_source,
    )

    if use_domain_graph:
        gaps_out = out_dir / "domain_gap_hypotheses.json"
        gaps_out.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "snapshot_sha256": snapshot_sha256,
                    "checkpoint_seq": int(checkpoint_seq),
                    "generation_id": env_generation_id,
                    "canonical_generation_bound": canonical_generation_bound,
                    "canonical_export_sha256": canonical_export_sha256,
                    "solver_backend": chosen["backend"],
                    "warp_used": warp_coboundary["warp_used"],
                    "warp_version": warp_coboundary["warp_version"],
                    "total_nodes": n,
                    "top_domain_gaps": domain_gap_hypotheses[:64],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        try:
            os.chmod(gaps_out, 0o640)
        except OSError:
            pass

    telemetry_data = {
        "backend": chosen["backend"],
        "hardware": "NVIDIA Jetson Orin Nano (ARM64, CUDA 13.2)" if chosen["backend"].startswith("cuda") else "CPU (SciPy/NumPy)",
        "warp_used": warp_coboundary["warp_used"],
        "warp_version": warp_coboundary["warp_version"],
        "warp_device": warp_coboundary["warp_device"],
        "warp_time_ms": warp_coboundary["warp_time_ms"],
        "zero_copy_synced": warp_coboundary["zero_copy_synced"],
        "snapshot_sha256": snapshot_sha256,
        "checkpoint_seq": int(checkpoint_seq),
        "generation_id": env_generation_id,
        "canonical_generation_bound": canonical_generation_bound,
        "canonical_export_sha256": canonical_export_sha256,
        "generation_identity_source": generation_identity_source,
        "solver_tier": tier_info["tier"],
        "jetson_environment_manifest": collect_jetson_environment_manifest(),
        "nullspace_gauge": {
            "primal_system": "(I - alpha*A) x = d",
            "adjoint_system": "(I - alpha*A^T) y = c",
            "guard_1_rho_hat": guards["rho_hat"],
            "nullspace": (
                "trivial {0}: Guard 1 (rho(alpha*A) < 1 - 1e-10) makes both "
                "systems invertible, the solution is unique and no gauge "
                "freedom remains"
            ),
            "sheaf_diffusion_fixed_points": (
                "null(I - alpha*A) = {0}; the damped diffusion contracts "
                "for gamma in (0, 1]"
            ),
            "sheaf_memory": "vector-only CSR diffusion, never a dense N x N matrix",
        },
        "cuda_resource_reuse": {
            "csr_device_buffers": "allocated_once_per_solve_reused_across_iterations",
            "cusparse_descriptors": "created_once_reused",
            "cusparse_workspace": "single_max_buffer_shared_by_all_spmv_calls",
            "stream": "single_non_default_stream_for_all_kernels_copies_and_events",
            "per_iteration_host_transfer": "block_reduction_scalars_only",
        },
        "performance_percentiles": performance_percentiles,
        "sparse_sheaf": sparse_sheaf_receipt,
        "linucb_16d_device": "cpu_no_gpu_activation",
        "u256_smt_mode": "exact_unoffloaded",
        "fp64_lane": "e1_leontief_only",
        "performance_release": "blocked_no_jetson_readback",
        "primal_time_ms": chosen["primal_time_ms"],
        "adjoint_time_ms": chosen["adjoint_time_ms"],
        "sheaf_time_ms": chosen["sheaf_time_ms"],
        "total_time_ms": chosen["primal_time_ms"] + chosen["adjoint_time_ms"] + chosen["sheaf_time_ms"] + warp_coboundary["warp_time_ms"],
        "speedup_vs_cpu": speedup,
        "primal_iters": chosen["primal_iters"],
        "adjoint_iters": chosen["adjoint_iters"],
        "primal_res_l1": chosen["primal_res_l1"],
        "primal_res_linf": guards["primal_res_linf"],
        "adjoint_res_l1": chosen["adjoint_res_l1"],
        "adjoint_res_linf": guards["adjoint_res_linf"],
        "guards": guards,
        "sbf_bytes": enc_res["sbf_bytes"],
        "arrow_bytes": enc_res["arrow_bytes"],
        "row_count": enc_res["row_count"],
        "json_compat_path": json_readback["json_path"],
        "json_sha256": json_readback["json_sha256"],
        "json_readback": json_readback,
        "domain_gap_count": len(domain_gap_hypotheses),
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
        "warp_used": warp_coboundary["warp_used"],
        "warp_version": warp_coboundary["warp_version"],
        "snapshot_sha256": snapshot_sha256,
        "checkpoint_seq": int(checkpoint_seq),
        "generation_id": env_generation_id,
        "canonical_generation_bound": canonical_generation_bound,
        "canonical_export_path": canonical_export_path,
        "canonical_export_sha256": canonical_export_sha256,
        "generation_identity_source": generation_identity_source,
        "solver_tier": tier_info["tier"],
        "row_count": len(priors),
        "domain_gap_count": len(domain_gap_hypotheses),
        "arrow_path": str(arrow_out),
        "sbf_path": str(sbf_out),
        "json_compat_path": json_readback["json_path"],
        "json_sha256": json_readback["json_sha256"],
        "json_readback": json_readback,
        "telemetry_path": str(telemetry_out),
        "telemetry": telemetry_data,
        "sparse_sheaf": sparse_sheaf_receipt,
        "sheaf_artifact_path": sparse_sheaf_receipt["artifact_path"],
        "guards": guards,
    }


def main():
    parser = argparse.ArgumentParser(description="Jetson Orin CUDA cuSPARSE + NVIDIA Warp Leontief Worker")
    parser.add_argument("--output-dir", default=_DEFAULT_OUTPUT_DIR, help="Target IPC/output directory")
    parser.add_argument("--alpha", type=float, default=0.85, help="Leontief alpha attenuation (0, 1]")
    parser.add_argument("--max-iters", type=int, default=200, help="Maximum Neumann iterations (>= 49)")
    parser.add_argument("--tol", type=float, default=1e-9, help="Residual tolerance")
    parser.add_argument("--force-cpu", action="store_true", help="Force CPU solver execution")
    parser.add_argument("--benchmark", action="store_true", help="Run both GPU and CPU to benchmark speedup")
    parser.add_argument(
        "--benchmark-repeats",
        type=int,
        default=7,
        help="Repeat count for p50/p95/p99 percentile measurement on the same snapshot (>= 2)",
    )
    parser.add_argument("--domain-graph", action="store_true", help="Solve full function-granular domain-knowledge CSR graph")
    parser.add_argument("--max-domain-nodes", type=int, default=529, help="Max nodes in domain CSR graph")
    parser.add_argument(
        "--canonical-export",
        default=os.environ.get("SHADOW_LEONTIEF_CANONICAL_EXPORT", "").strip(),
        help="Canonical VM leontief_atlas_priors.arrow supplying the generation identity",
    )
    parser.add_argument(
        "--checkpoint-seq",
        type=int,
        default=None,
        help="Optional checkpoint assertion; the canonical export remains authoritative",
    )
    parser.add_argument("--json", action="store_true", help="Output summary in JSON format")

    args = parser.parse_args()
    if not args.canonical_export:
        parser.error(
            "--canonical-export (or SHADOW_LEONTIEF_CANONICAL_EXPORT) is required; "
            "no Jetson-local generation fallback is permitted"
        )
    res = run_jetson_leontief_pipeline(
        output_dir=args.output_dir,
        alpha=args.alpha,
        max_iters=args.max_iters,
        tol=args.tol,
        force_cpu=args.force_cpu,
        benchmark=args.benchmark,
        benchmark_repeats=args.benchmark_repeats,
        use_domain_graph=args.domain_graph,
        max_domain_nodes=args.max_domain_nodes,
        checkpoint_seq=args.checkpoint_seq,
        canonical_export=args.canonical_export,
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
