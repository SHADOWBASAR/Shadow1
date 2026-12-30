"""PKG162 JETSON-CUDA-PERFORMANCE regression tests (Astra ADR).

Covers scripts/ops/run_jetson_cuda_leontief_worker.py:
- CUDA kernel source audit: per-iteration D2H reduced from the full N-vector
  to block-reduction scalars, single reused stream, reused CSR/workspace/
  descriptors/events, and fail-closed checks of every cudaMalloc/cudaMemcpy/
  kernel-launch/cuSPARSE return code,
- CPU parity of the CSR fixed-point solver against a dense reference and
  the explicit nullspace/gauge statement (zero RHS => zero solution),
- p50/p95/p99 percentile helper on known samples,
- the honest Jetson environment manifest (unavailable probes are reported
  as "unavailable", never guessed),
- an end-to-end CPU pipeline run with benchmark percentiles, explicit
  nullspace/gauge reporting and the blocked performance release.

No project database is opened; nothing activates a productive service and
no absolute latency claim is made (no real Jetson readback on this host).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from scripts.ops import run_jetson_cuda_leontief_worker as worker


# ---------------------------------------------------------------------------
# (1) CUDA kernel source audit (host has no nvcc; Jetson compiles there)
# ---------------------------------------------------------------------------


def test_cuda_kernel_has_no_per_iteration_full_vector_d2h() -> None:
    src = worker.CUDA_KERNEL_SOURCE
    # legacy anti-pattern: copying the full n-vector diff every iteration
    assert "cudaMemcpy(h_diff, d_diff, n * sizeof(double)" not in src
    assert "h_diff" not in src
    # the residual L1/Linf norms are now computed by a GPU block reduction
    assert "vec_add_diff_reduce" in src
    assert "block_l1" in src and "block_linf" in src
    assert "__shfl_down_sync" in src
    # per-iteration host transfer is grid * 2 scalars only
    assert "cudaMemcpyAsync(h_block_l1, d_block_l1, block_bytes" in src
    assert "cudaMemcpyAsync(h_block_linf, d_block_linf, block_bytes" in src


def test_cuda_kernel_reuses_stream_workspace_and_events() -> None:
    src = worker.CUDA_KERNEL_SOURCE
    assert "cudaStreamCreate" in src
    assert "cusparseSetStream" in src
    # all kernel launches carry the reused stream
    assert "<<<grid, block, 0, stream>>>" in src
    assert src.count("<<<") == src.count("0, stream>>>")
    # a single max workspace buffer is allocated once and shared
    assert src.count("SpMV_bufferSize") == 2
    assert "max_buf = buf_size_non_trans > buf_size_trans" in src
    assert src.count("cudaMalloc(&d_buffer") == 1
    # events are created once and reused across phases
    assert src.count("cudaEventCreate") == 2
    assert src.count("cudaEventRecord(ev0, stream)") >= 3


def test_cuda_kernel_checks_every_error_path() -> None:
    src = worker.CUDA_KERNEL_SOURCE
    assert "#define CUDA_CHECK" in src
    assert "#define CUSPARSE_CHECK" in src
    assert "#define KERNEL_CHECK" in src
    assert "cudaGetLastError" in src
    # every cudaMalloc is guarded
    malloc_count = src.count("CUDA_CHECK(cudaMalloc")
    assert malloc_count >= 10  # row offsets, cols, values, d, c, x0, x1, ax, blocks x2 (+workspace)
    # every cuSPARSE call is guarded
    for call in (
        "cusparseCreate(&handle)",
        "cusparseSetStream(handle, stream)",
        "cusparseCreateCsr(&matA",
        "cusparseCreateDnVec",
        "cusparseSpMV_bufferSize",
        "cusparseSpMV(handle",
        "cusparseDnVecSetValues",
    ):
        assert "CUSPARSE_CHECK(" + call in src, call
    # cleanup is total and null-guarded; failure returns the honest status
    assert "cleanup:" in src
    assert "return stats->status == 0 ? 0 : stats->status;" in src
    for pointer in ("d_row_offsets", "d_block_l1", "h_block_l1", "d_buffer", "vecOut", "matA", "handle"):
        assert "if (" + pointer + ") " in src, pointer
    assert "if (have_stream) cudaStreamDestroy(stream);" in src


def test_cuda_scalars_are_declared_once_before_first_goto_path() -> None:
    # ASTRA-JETSON-NVCC-P0: nvcc compiles the unit as C++; a goto to the
    # cleanup label must not cross the initialization of any variable that
    # is live at the label. Every function-scope scalar is therefore
    # declared exactly once, BEFORE the first error-checked call.
    src = worker.CUDA_KERNEL_SOURCE
    first_check = src.index("CUSPARSE_CHECK(cusparseCreate(&handle)")
    for declaration in (
        "int block = 256;",
        "int grid = (n + block - 1) / block;",
        "size_t block_bytes = (size_t)grid * sizeof(double);",
        "double beta_zero = 0.0;",
        "size_t buf_size_non_trans = 0, buf_size_trans = 0;",
        "size_t max_buf = 0;",
        "double d_norm_l1 = 0.0, d_norm_linf = 0.0;",
        "double d_scale_l1 = 1.0, d_scale_linf = 1.0;",
        "double c_norm_l1 = 0.0, c_norm_linf = 0.0;",
        "double c_scale_l1 = 1.0, c_scale_linf = 1.0;",
        "int it = 0;",
        "double res_l1 = 1.0, res_linf = 1.0;",
        "float ms_primal = 0.0f, ms_adjoint = 0.0f, ms_sheaf = 0.0f;",
    ):
        assert src.count(declaration) == 1, declaration
        assert src.index(declaration) < first_check, declaration
    # loop-local temporaries stay loop-local (never live at the label)
    assert src.count("double* tmp = d_x0;") == 3
    # later uses are plain assignments, not re-declarations
    assert "d_scale_l1 = d_norm_l1" in src and "double d_scale_l1 = d_norm_l1" not in src
    assert "c_scale_l1 = c_norm_l1" in src and "double c_scale_l1 = c_norm_l1" not in src
    assert "max_buf = buf_size_non_trans" in src and "size_t max_buf = buf_size" not in src


def test_cuda_stats_struct_layout_unchanged() -> None:
    fields = [name for name, _ctype in worker.CudaSolverStats._fields_]
    assert fields == [
        "primal_iters",
        "adjoint_iters",
        "primal_res_l1",
        "primal_res_linf",
        "adjoint_res_l1",
        "adjoint_res_linf",
        "primal_time_ms",
        "adjoint_time_ms",
        "sheaf_time_ms",
        "status",
    ]


# ---------------------------------------------------------------------------
# (2) CPU parity and explicit nullspace/gauge
# ---------------------------------------------------------------------------


def test_cpu_solver_matches_dense_reference() -> None:
    dense_a, row_offsets, col_indices, values, doc_keys, digests = (
        worker.build_17_protocols_graph()
    )
    n = len(doc_keys)
    d = np.full(n, 0.50)
    d[0], d[1], d[6] = 0.80, 0.75, 1.00
    c = np.ones(n)
    c[6] = 1.50
    alpha = 0.85
    result = worker.solve_cpu_leontief_csr(
        n, row_offsets, col_indices, values, d, c, alpha, 200, 1e-9, 10, 0.15
    )
    eye = np.eye(n)
    x_ref = np.linalg.solve(eye - alpha * dense_a, d)
    y_ref = np.linalg.solve(eye - alpha * dense_a.T, c)
    np.testing.assert_allclose(result["x"], x_ref, atol=1e-8)
    np.testing.assert_allclose(result["y"], y_ref, atol=1e-8)
    assert result["primal_res_l1"] <= 1e-9
    assert result["adjoint_res_l1"] <= 1e-9
    # sheaf diffusion parity against a manual loop (vector-only, never dense)
    s = x_ref.copy()
    for _ in range(10):
        s = (1.0 - 0.15) * s + 0.15 * (alpha * dense_a @ s)
    np.testing.assert_allclose(result["sheaf"], s, atol=1e-10)


def test_nullspace_gauge_is_explicit_and_zero_rhs_gives_zero() -> None:
    dense_a, row_offsets, col_indices, values, doc_keys, _digests = (
        worker.build_17_protocols_graph()
    )
    n = len(doc_keys)
    zeros = np.zeros(n)
    result = worker.solve_cpu_leontief_csr(
        n, row_offsets, col_indices, values, zeros, zeros, 0.85, 200, 1e-9, 5, 0.15
    )
    # Guard 1 keeps (I - alpha*A) invertible: the homogeneous system has
    # only the trivial solution -> zero RHS measures zero, no gauge freedom.
    np.testing.assert_allclose(result["x"], zeros, atol=1e-15)
    np.testing.assert_allclose(result["y"], zeros, atol=1e-15)
    np.testing.assert_allclose(result["sheaf"], zeros, atol=1e-15)
    # determinism: identical inputs give identical outputs
    again = worker.solve_cpu_leontief_csr(
        n, row_offsets, col_indices, values, zeros, zeros, 0.85, 200, 1e-9, 5, 0.15
    )
    np.testing.assert_array_equal(result["x"], again["x"])


# ---------------------------------------------------------------------------
# (3) percentiles, manifest, RAM
# ---------------------------------------------------------------------------


def test_timing_percentiles_known_values() -> None:
    stats = worker.compute_timing_percentiles([3.0, 1.0, 2.0, 5.0, 4.0])
    assert stats["n"] == 5
    assert stats["min"] == 1.0 and stats["max"] == 5.0
    assert stats["p50"] == pytest.approx(3.0)
    assert stats["p95"] == pytest.approx(4.8)
    assert stats["p99"] == pytest.approx(4.96)
    single = worker.compute_timing_percentiles([7.0])
    assert single["p50"] == single["p95"] == single["p99"] == 7.0
    assert worker.compute_timing_percentiles([]) is None
    assert worker.compute_timing_percentiles([float("nan"), None]) is None


def test_jetson_environment_manifest_is_honest() -> None:
    manifest = worker.collect_jetson_environment_manifest()
    for key in (
        "l4t_release",
        "jetpack",
        "cuda_driver",
        "cuda_toolkit",
        "sm_compute_capability",
        "gpu_name",
        "cusparse_library",
    ):
        assert key in manifest
        value = manifest[key]
        assert value is None or isinstance(value, str)
        # every value is either a real probe or the honest "unavailable"
        assert value == "unavailable" or len(value) > 0
    assert manifest["unavailable_probes_reported_honestly"] is True
    assert "probed_at_utc" in manifest


def test_host_ram_measurement_is_honest() -> None:
    ram = worker.measure_host_peak_ram_mb()
    assert ram is None or (isinstance(ram, float) and math.isfinite(ram) and ram > 0.0)


# ---------------------------------------------------------------------------
# (4) end-to-end CPU pipeline with percentiles and blocked release
# ---------------------------------------------------------------------------


def _write_canonical_export(tmp_path: Path) -> Path:
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    from research.quality_atlas.release_learning import compute_leontief_generation_id

    snapshot = "ab" * 32
    checkpoint = 4242
    generation = compute_leontief_generation_id(snapshot, checkpoint)
    table = pa.table(
        {
            "snapshot_sha256": [snapshot, snapshot],
            "checkpoint_seq": [checkpoint, checkpoint],
            "value": [1.0, 2.0],
        }
    )
    schema = table.schema.with_metadata(
        {
            b"snapshot_sha256": snapshot.encode("ascii"),
            b"checkpoint_seq": str(checkpoint).encode("ascii"),
            b"generation_id": generation.encode("ascii"),
        }
    )
    path = tmp_path / "canonical_leontief.arrow"
    with pa.OSFile(str(path), "wb") as handle:
        writer = pa_ipc.new_file(handle, schema)
        writer.write_table(table)
        writer.close()
    return path


def test_pipeline_benchmark_reports_percentiles_and_blocked_release(tmp_path) -> None:
    canonical = _write_canonical_export(tmp_path)
    result = worker.run_jetson_leontief_pipeline(
        output_dir=tmp_path / "out",
        force_cpu=True,
        benchmark=True,
        benchmark_repeats=3,
        canonical_export=canonical,
    )
    assert result["status"] == "SUCCESS"
    assert result["backend"] == "scipy_numpy_cpu"
    assert result["guards"]["all_guards_passed"] is True

    telemetry = result["telemetry"]
    assert telemetry["snapshot_sha256"] == "ab" * 32
    assert telemetry["generation_identity_source"] == "canonical_vm_export_arrow"
    assert telemetry["canonical_generation_bound"] is True

    percentiles = telemetry["performance_percentiles"]
    assert percentiles["same_snapshot"] is True
    assert percentiles["cpu"]["n_runs"] == 3
    for phase in ("primal_ms", "adjoint_ms", "sheaf_ms"):
        stats = percentiles["cpu"][phase]
        assert stats["n"] == 3
        assert stats["min"] <= stats["p50"] <= stats["p95"] <= stats["p99"] <= stats["max"]
    # per-iteration D2H accounting: block scalars instead of the full vector
    assert percentiles["per_iteration_d2h_bytes"]["legacy_full_vector"] == 17 * 8
    assert (
        percentiles["per_iteration_d2h_bytes"]["optimized_block_reduction"]
        == 1 * 16  # 17 nodes -> 1 block of 256
    )
    assert percentiles["absolute_latency_claim"] == "none_no_jetson_readback"
    assert percentiles["performance_release"] == "blocked_no_jetson_readback"
    assert percentiles["cuda"]["n_runs"] == 0  # honest: no CUDA on this host

    gauge = telemetry["nullspace_gauge"]
    assert gauge["guard_1_rho_hat"] == pytest.approx(telemetry["guards"]["rho_hat"])
    assert "trivial {0}" in gauge["nullspace"]
    assert "never a dense N x N matrix" in gauge["sheaf_memory"]

    assert telemetry["performance_release"] == "blocked_no_jetson_readback"
    assert telemetry["linucb_16d_device"] == "cpu_no_gpu_activation"
    assert telemetry["u256_smt_mode"] == "exact_unoffloaded"
    assert telemetry["fp64_lane"] == "e1_leontief_only"
    assert telemetry["cuda_resource_reuse"]["per_iteration_host_transfer"] == (
        "block_reduction_scalars_only"
    )
    manifest = telemetry["jetson_environment_manifest"]
    assert manifest["unavailable_probes_reported_honestly"] is True

    # written telemetry file round-trips as JSON
    telemetry_file = Path(result["telemetry_path"])
    assert telemetry_file.is_file()
    payload = json.loads(telemetry_file.read_text(encoding="utf-8"))
    assert payload["performance_percentiles"]["same_snapshot"] is True


def test_pipeline_without_benchmark_has_no_percentile_claim() -> None:
    canonical = _write_canonical_export(Path(tempfile_dir()))
    result = worker.run_jetson_leontief_pipeline(
        output_dir=Path(tempfile_dir()) / "out_nobench",
        force_cpu=True,
        benchmark=False,
        canonical_export=canonical,
    )
    assert result["status"] == "SUCCESS"
    assert result["telemetry"]["performance_percentiles"] is None
    assert result["telemetry"]["performance_release"] == "blocked_no_jetson_readback"


def tempfile_dir() -> str:
    import tempfile

    return tempfile.mkdtemp()


def test_solver_tier_contract_unchanged() -> None:
    tier = worker.select_solver_tier(17, 21, cuda_available=False)
    assert tier["tier"] == "tier1_numpy_blas_cpu"
    tier_cuda = worker.select_solver_tier(1000, 150_000, cuda_available=True)
    assert tier_cuda["tier"] == "tier3_cuda_cusparse_fp64"
    tier_force = worker.select_solver_tier(1000, 150_000, cuda_available=True, force_cpu=True)
    assert tier_force["backend"] == "cpu"
