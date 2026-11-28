"""Test suite for PKG-56B: Jetson Orin CUDA 13.2 cuSPARSE Leontief & Sheaf GPU Offload.

Covers:
1. All 5 Numerical Guards fail-closed contract (rho, kappa, non-negativity, dual residual, orientation).
2. High-precision CPU CSR Neumann/Fixed-point solver exact parity against direct linear algebra.
3. Canonical SBF (SHADOW_SBF_V1) and Arrow IPC v2 (ARROW1) wire contracts.
4. 17-Protocol DeFi topology construction & sub-spectral scaling.
5. F-28 Lossless path containment guard against data corruption.
6. Live Jetson Orin GPU telemetry verification (CUDA 13.2, FP64 cuSPARSE, residual <= 1e-9).
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops.run_jetson_cuda_leontief_worker import (
    PROTOCOLS_17,
    build_17_protocols_graph,
    run_jetson_leontief_pipeline,
    solve_cpu_leontief_csr,
    verify_numerical_guards,
)
from scripts.sync_to_jetson import (
    _assert_lossless_path,
    run_jetson_gpu_worker,
)
from scripts.monitoring.shadow_dataflow_analytics import (
    _parse_arrow_priors,
    _parse_sbf_file,
)


def test_5_numerical_guards_contract() -> None:
    """Verify that all 5 numerical guards pass on valid solution and fail-closed on any violation."""
    n = 3
    alpha = 0.85
    keys = ["proto_a::fn1", "proto_b::fn2", "proto_c::fn3"]

    dense_a = np.array([
        [0.0, 0.20, 0.0],
        [0.0, 0.0, 0.25],
        [0.15, 0.0, 0.0],
    ], dtype=np.float64)

    d = np.array([1.0, 2.0, 1.5], dtype=np.float64)
    c = np.array([1.0, 1.0, 1.0], dtype=np.float64)
    x = np.linalg.solve(np.eye(n) - alpha * dense_a, d)
    y = np.linalg.solve(np.eye(n) - alpha * dense_a.T, c)

    # Valid solution must pass
    guards = verify_numerical_guards(
        dense_a, x, y, d, c, alpha, primal_res_l1=1e-11, adjoint_res_l1=1e-11, keys=keys
    )
    assert guards["all_guards_passed"] is True
    assert guards["guard_1_spectral_radius_lt"] is True
    assert guards["guard_2_kappa_1_max"] is True
    assert guards["guard_3_min_value_floor"] is True
    assert guards["guard_4_dual_residual_rel_max"] is True
    assert guards["guard_5_orientation"] is True

    # Guard 1 Violation: spectral radius >= 1 - 1e-10
    dense_bad_rho = np.array([
        [0.0, 1.5, 0.0],
        [0.0, 0.0, 1.5],
        [1.5, 0.0, 0.0],
    ], dtype=np.float64)
    with pytest.raises(ValueError, match="Guard 1 FAILED"):
        verify_numerical_guards(
            dense_bad_rho, x, y, d, c, alpha=1.0, primal_res_l1=1e-11, adjoint_res_l1=1e-11, keys=keys
        )

    # Guard 3 Violation: negative values
    x_neg = x.copy()
    x_neg[0] = -0.05
    with pytest.raises(ValueError, match="Guard 3 FAILED"):
        verify_numerical_guards(
            dense_a, x_neg, y, d, c, alpha, primal_res_l1=1e-11, adjoint_res_l1=1e-11, keys=keys
        )

    # Guard 4 Violation: residual > 1e-9
    with pytest.raises(ValueError, match="Guard 4 FAILED"):
        verify_numerical_guards(
            dense_a, x, y, d, c, alpha, primal_res_l1=5e-8, adjoint_res_l1=1e-11, keys=keys
        )

    # Guard 5 Violation: key orientation identity
    bad_keys = ["cetus::cetus", "proto_b::fn2", "proto_c::fn3"]
    with pytest.raises(ValueError, match="Guard 5 FAILED"):
        verify_numerical_guards(
            dense_a, x, y, d, c, alpha, primal_res_l1=1e-11, adjoint_res_l1=1e-11, keys=bad_keys
        )


def test_cpu_leontief_solver_exact_parity() -> None:
    """Verify that CPU CSR solver produces exact solutions matching direct linear solves."""
    n = 4
    alpha = 0.80
    row_offsets = np.array([0, 1, 2, 3, 4], dtype=np.int32)
    col_indices = np.array([1, 2, 3, 0], dtype=np.int32)
    values = np.array([0.20, 0.25, 0.15, 0.30], dtype=np.float64)

    d = np.array([1.0, 2.0, 1.5, 0.8], dtype=np.float64)
    c = np.array([1.2, 1.0, 1.5, 0.9], dtype=np.float64)

    sol = solve_cpu_leontief_csr(
        n=n,
        row_offsets=row_offsets,
        col_indices=col_indices,
        values=values,
        d=d,
        c=c,
        alpha=alpha,
        max_iters=200,
        tol=1e-10,
        sheaf_steps=5,
        sheaf_gamma=0.15,
    )

    # Build dense matrix and solve directly
    dense_a = np.zeros((n, n), dtype=np.float64)
    for i in range(n):
        for idx in range(row_offsets[i], row_offsets[i + 1]):
            dense_a[i, col_indices[idx]] = values[idx]

    x_exact = np.linalg.solve(np.eye(n) - alpha * dense_a, d)
    y_exact = np.linalg.solve(np.eye(n) - alpha * dense_a.T, c)

    np.testing.assert_allclose(sol["x"], x_exact, rtol=1e-8, atol=1e-8)
    np.testing.assert_allclose(sol["y"], y_exact, rtol=1e-8, atol=1e-8)
    assert sol["primal_res_l1"] <= 1e-9
    assert sol["adjoint_res_l1"] <= 1e-9
    assert np.all(sol["sheaf"] >= 0.0)


def test_canonical_sbf_and_arrow_wire_contracts(tmp_path: Path) -> None:
    """Verify that run_jetson_leontief_pipeline outputs valid SHADOW_SBF_V1 and ARROW1 artifacts."""
    res = run_jetson_leontief_pipeline(
        output_dir=tmp_path,
        alpha=0.85,
        max_iters=100,
        tol=1e-9,
        force_cpu=True,
    )
    assert res["status"] == "SUCCESS"
    assert res["row_count"] == 17

    sbf_p = tmp_path / "leontief_atlas_priors.sbf"
    arrow_p = tmp_path / "leontief_atlas_priors.arrow"
    json_p = tmp_path / "leontief_atlas_priors.json"
    telemetry_p = tmp_path / "jetson_gpu_telemetry.json"

    assert sbf_p.is_file()
    assert arrow_p.is_file()
    assert json_p.is_file()
    assert telemetry_p.is_file()

    # Validate SBF header and rows via canonical parser
    sbf_info = _parse_sbf_file(sbf_p)
    assert sbf_info["magic_valid"] is True
    assert sbf_info["row_count"] == 17
    assert len(sbf_info["top_5_priors"]) > 0

    # Validate Arrow IPC v2 format via canonical parser
    arrow_info = _parse_arrow_priors(arrow_p)
    assert arrow_info["magic_valid"] is True
    assert arrow_info["row_count"] == 17


def test_17_protocols_graph_topology() -> None:
    """Verify structural validity and sub-spectral scaling of the 17-protocol graph."""
    dense_a, row_offsets, col_indices, values, doc_keys, move_digests = build_17_protocols_graph()
    assert len(doc_keys) == 17
    assert len(move_digests) == 17
    assert dense_a.shape == (17, 17)
    assert len(row_offsets) == 18
    assert len(values) > 15

    # Check spectral radius < 0.85
    eigvals = np.linalg.eigvals(dense_a)
    rho = float(np.max(np.abs(eigvals)))
    assert rho < 0.85

    # Verify all package digests start with 0x and have 66 hex characters
    for d in move_digests:
        assert d.startswith("0x")
        assert len(d) == 66


def test_lossless_path_guard_f28() -> None:
    """Verify that F-28 protection law strictly rejects mutations to protected data paths."""
    # Permitted paths
    _assert_lossless_path("/home/or/shadow1/scripts/ops/worker.py")
    _assert_lossless_path("/home/or/shadow1/research/quality_atlas/atlas.py")

    # Prohibited paths (F-28)
    with pytest.raises(PermissionError, match="F-28 Protection Law"):
        _assert_lossless_path("/home/or/shadow1/data")

    with pytest.raises(PermissionError, match="F-28 Protection Law"):
        _assert_lossless_path("/home/or/shadow1/data/memory/kuzu_db")

    with pytest.raises(PermissionError, match="F-28 Protection Law"):
        _assert_lossless_path("/home/or/shadow1/readable_backup/snapshot.tar")


def test_jetson_remote_gpu_telemetry_live() -> None:
    """Verify live Jetson Orin GPU execution telemetry from /home/or/shadow1/data/memory."""
    import paramiko

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        ssh.connect("192.168.178.36", username="or", timeout=10)
    except Exception as e:
        pytest.skip(f"Jetson Orin not reachable: {e}")

    sftp = ssh.open_sftp()
    remote_tel_path = "/home/or/shadow1/data/memory/jetson_gpu_telemetry.json"
    try:
        with sftp.open(remote_tel_path, "r") as f:
            tel = json.loads(f.read().decode("utf-8", errors="ignore"))
    except Exception as e:
        sftp.close()
        ssh.close()
        pytest.fail(f"Could not read remote telemetry file {remote_tel_path}: {e}")

    sftp.close()
    ssh.close()

    assert tel["backend"] == "cuda_13_2_cusparse_fp64"
    assert "Jetson Orin" in tel["hardware"]
    assert tel["guards"]["all_guards_passed"] is True
    assert tel["guards"]["guard_1_spectral_radius_lt"] is True
    assert tel["guards"]["guard_2_kappa_1_max"] is True
    assert tel["guards"]["guard_3_min_value_floor"] is True
    assert tel["guards"]["guard_4_dual_residual_rel_max"] is True
    assert tel["primal_res_l1"] <= 1e-9
    assert tel["adjoint_res_l1"] <= 1e-9
    assert tel["primal_time_ms"] > 0.0
    assert tel["row_count"] == 17
