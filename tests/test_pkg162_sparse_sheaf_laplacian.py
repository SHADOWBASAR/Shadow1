"""PKG162 ALGEBRA-C regression tests: cellular sparse sheaf Laplacian.

Covers: (1) small cell complexes with KNOWN kernel (constant sheaves on the
triangle, including 2-dimensional stalks), (2) edge-target inconsistency via
sparse least squares with an independent dense reference, (3) the separated
measured_zero / missing statuses, (4) a large sparse form that must never
densify, and (5) the Jetson cuSPARSE CSR artifact generation, deterministic
digest, readback verification and digest-mismatch detection.

All inputs are synthetic fixtures; no project database or graph store is
opened. Nothing here activates the artifact productively (Gate-B block).
"""

from __future__ import annotations

import math

import numpy as np
import pytest
import scipy.sparse as sp

import src.sui_audit_workflow.unified_math_prob_core as core
import edge_memory.live_graph_analytics_and_sheaf_mutator as sheaf_artifacts


TRIANGLE_EDGES = [(0, 1), (1, 2), (0, 2)]
_ID1 = [[1.0]]
_ID2 = [[1.0, 0.0], [0.0, 1.0]]


def _constant_sheaf_triangle(dims=(1, 1, 1), identity=_ID1):
    return (
        list(dims),
        TRIANGLE_EDGES,
        [(identity, identity)] * 3,
    )


def _boom(*args, **kwargs):
    raise AssertionError("dense path must not be used")


# ---------------------------------------------------------------------------
# (1) small complexes with known kernel
# ---------------------------------------------------------------------------


def test_constant_sheaf_triangle_has_constant_kernel() -> None:
    dims, edges, maps = _constant_sheaf_triangle()
    result = core.compute_cellular_sheaf_laplacian(
        dims, edges, maps, section_values=[1.0, 1.0, 1.0]
    )
    assert result["status"] == "ok"
    assert result["operator"] == "deltaT_delta"
    assert result["laplacian_shape"] == [3, 3]
    laplacian = result["laplacian_operator"]
    delta = result["coboundary_operator"]
    # the constants span the kernel of the 0-Laplacian of a connected complex
    np.testing.assert_allclose(
        np.asarray(laplacian @ np.ones(3)), [0.0, 0.0, 0.0], atol=1e-12
    )
    assert result["section_energy"] == pytest.approx(0.0, abs=1e-12)
    assert result["coboundary_norm"] == pytest.approx(0.0, abs=1e-12)
    assert result["kernel_residual_rel"] <= 1e-12
    assert result["symmetry_residual_rel"] <= 1e-12
    # energy of a non-consistent section: (x0-x1)^2+(x1-x2)^2+(x0-x2)^2 = 6
    energy = core.compute_cellular_sheaf_laplacian(
        dims, edges, maps, section_values=[1.0, 2.0, 3.0]
    )
    assert energy["section_energy"] == pytest.approx(6.0, rel=1e-12)
    assert energy["coboundary_norm"] == pytest.approx(math.sqrt(6.0), rel=1e-12)
    # delta rows: x_u - x_v per edge
    np.testing.assert_allclose(
        np.asarray(delta @ np.array([1.0, 2.0, 3.0])), [-1.0, -1.0, -2.0], atol=1e-12
    )


def test_constant_sheaf_triangle_dim2_kernel_is_constant_vector_fields() -> None:
    dims, edges, maps = _constant_sheaf_triangle((2, 2, 2), identity=_ID2)
    result = core.compute_cellular_sheaf_laplacian(dims, edges, maps)
    assert result["status"] == "missing"  # no observation channel supplied
    assert result["laplacian_shape"] == [6, 6]
    laplacian = result["laplacian_operator"]
    for kernel_vector in (
        [1.0, 0.0, 1.0, 0.0, 1.0, 0.0],
        [0.0, 1.0, 0.0, 1.0, 0.0, 1.0],
    ):
        np.testing.assert_allclose(
            np.asarray(laplacian @ np.asarray(kernel_vector)),
            np.zeros(6),
            atol=1e-12,
        )
    # and an independent third direction is NOT in the kernel
    other = np.asarray([1.0, 0.0, 0.0, 1.0, 0.0, 1.0])
    assert float(np.linalg.norm(laplacian @ other)) > 1e-6


def test_sheaf_coboundary_uses_real_restriction_maps() -> None:
    # non-identity restrictions: edge (0,1) scales by 3, edge (1,2) mixes
    dims = [2, 2, 1]
    maps = [
        ([[3.0, 0.0], [0.0, 3.0]], [[1.0, 0.0], [0.0, 1.0]]),
        ([[0.5, 0.5]], [[1.0]]),
        ([[2.0, 0.0]], [[1.0]]),
    ]
    result = core.compute_cellular_sheaf_laplacian(
        dims, [(0, 1), (1, 2), (0, 2)], maps,
        section_values=[1.0, 0.0, 0.0, 1.0, 2.0],
    )
    assert result["status"] == "ok"
    delta = result["coboundary_operator"]
    x = np.array([1.0, 0.0, 0.0, 1.0, 2.0])
    expected_delta_x = np.concatenate(
        [
            3.0 * x[0:2] - x[2:4],       # 3*I x0 - I x1
            np.array([[0.5, 0.5]]) @ x[2:4] - x[4:5],  # mixed restriction
            np.array([[2.0, 0.0]]) @ x[0:2] - x[4:5],
        ]
    )
    np.testing.assert_allclose(np.asarray(delta @ x), expected_delta_x, atol=1e-12)
    assert result["section_energy"] == pytest.approx(
        float(np.dot(expected_delta_x, expected_delta_x)), rel=1e-12
    )


def test_sheaf_rejects_invalid_complexes() -> None:
    dims, edges, maps = _constant_sheaf_triangle()
    with pytest.raises(ValueError, match="same length"):
        core.build_cellular_sheaf_coboundary(dims, edges, maps[:2])
    with pytest.raises(ValueError, match="self-loop"):
        core.build_cellular_sheaf_coboundary(dims, [(0, 0)], [(_ID1, _ID1)])
    with pytest.raises(ValueError, match="unknown vertex"):
        core.build_cellular_sheaf_coboundary(dims, [(0, 7)], [(_ID1, _ID1)])
    with pytest.raises(ValueError, match="disagree"):
        core.build_cellular_sheaf_coboundary(
            [2, 1], [(0, 1)], [(_ID2, _ID1)]
        )
    with pytest.raises(ValueError, match="finite"):
        core.build_cellular_sheaf_coboundary(
            [1, 1], [(0, 1)], [([[float("nan")]], _ID1)]
        )


# ---------------------------------------------------------------------------
# (2) edge-target inconsistency (sparse least squares)
# ---------------------------------------------------------------------------


def test_sheaf_edge_target_inconsistency_matches_dense_reference() -> None:
    dims, edges, maps = _constant_sheaf_triangle()
    result = core.compute_cellular_sheaf_laplacian(
        dims, edges, maps, edge_targets=[1.0, 0.0, 0.0]
    )
    assert result["status"] == "ok"
    assert result["convergence"]["converged"] is True
    assert result["inconsistency_l2"] > 0.0  # y=[1,0,0] is NOT a global section
    delta = result["coboundary_operator"].toarray()  # dense reference IN THE TEST
    y = np.array([1.0, 0.0, 0.0])
    x_ref = np.linalg.lstsq(delta, y, rcond=None)[0]
    residual_ref = float(np.linalg.norm(delta @ x_ref - y))
    assert result["inconsistency_l2"] == pytest.approx(residual_ref, rel=1e-9)
    np.testing.assert_allclose(
        np.asarray(result["least_squares_section"]), x_ref, atol=1e-7
    )

    consistent = core.compute_cellular_sheaf_laplacian(
        dims, edges, maps, edge_targets=[-1.0, -1.0, -2.0]  # delta @ [1,2,3]
    )
    assert consistent["inconsistency_l2"] == pytest.approx(0.0, abs=1e-7)
    assert consistent["inconsistency_rel"] <= 1e-7

    lsqr = core.compute_cellular_sheaf_laplacian(
        dims, edges, maps, edge_targets=[1.0, 0.0, 0.0], method="lsqr"
    )
    assert lsqr["convergence"]["solver"] == "scipy_lsqr"
    assert lsqr["inconsistency_l2"] == pytest.approx(residual_ref, rel=1e-9)


# ---------------------------------------------------------------------------
# (3) measured_zero / missing are separated
# ---------------------------------------------------------------------------


def test_sheaf_measured_zero_and_missing_statuses() -> None:
    dims, edges, maps = _constant_sheaf_triangle()
    zero_section = core.compute_cellular_sheaf_laplacian(
        dims, edges, maps, section_values=[0.0, 0.0, 0.0]
    )
    assert zero_section["status"] == "measured_zero"
    assert zero_section["reason"] == "zero_observation_measured"
    assert zero_section["section_energy"] == 0.0
    assert zero_section["coboundary_norm"] == 0.0
    assert zero_section["kernel_residual_rel"] == 0.0

    zero_targets = core.compute_cellular_sheaf_laplacian(
        dims, edges, maps, edge_targets=[0.0, 0.0, 0.0]
    )
    assert zero_targets["status"] == "measured_zero"
    assert zero_targets["inconsistency_l2"] == 0.0
    assert list(np.asarray(zero_targets["least_squares_section"])) == [0.0, 0.0, 0.0]
    assert zero_targets["convergence"]["converged"] is True

    missing = core.compute_cellular_sheaf_laplacian(dims, edges, maps)
    assert missing["status"] == "missing"
    assert missing["reason"] == "no_observation"
    assert missing["section_energy"] is None
    assert missing["inconsistency_l2"] is None
    # a measured zero in ONE channel with a nonzero other channel stays "ok"
    mixed = core.compute_cellular_sheaf_laplacian(
        dims, edges, maps,
        section_values=[0.0, 0.0, 0.0], edge_targets=[1.0, 0.0, 0.0],
    )
    assert mixed["status"] == "ok"
    assert mixed["section_energy"] == 0.0
    assert mixed["inconsistency_l2"] > 0.0


# ---------------------------------------------------------------------------
# (4) large sparse form must never densify
# ---------------------------------------------------------------------------


def test_sheaf_large_sparse_form_never_densifies(monkeypatch) -> None:
    rng = np.random.default_rng(21)
    nodes = 2500
    dims = [3] * nodes
    edges = []
    maps = []
    for child in range(1, nodes):
        parent = int(rng.integers(0, child))
        edges.append((parent, child))
        base = np.eye(3) * 0.6 + 0.05 * rng.standard_normal((3, 3))
        maps.append((base, np.eye(3)))
    for _ in range(2000):  # chords create real cycle/sheaf tension
        a = int(rng.integers(0, nodes))
        b = int(rng.integers(0, nodes))
        if a == b:
            b = (b + 1) % nodes
        edges.append((a, b))
        maps.append((np.eye(3), np.eye(3)))
    section = rng.standard_normal(3 * nodes)

    monkeypatch.setattr(sp.csr_matrix, "toarray", _boom)
    monkeypatch.setattr(np.linalg, "lstsq", _boom)

    result = core.compute_cellular_sheaf_laplacian(
        dims, edges, maps, section_values=section
    )
    assert result["status"] == "ok"
    assert result["vertex_dim_total"] == 3 * nodes
    assert result["laplacian_shape"] == [3 * nodes, 3 * nodes]
    # dense would be 7500x7500 = 56M entries; the sparse L stays far below
    assert 0 < result["laplacian_nnz"] < 300000
    assert result["symmetry_residual_rel"] <= 1e-12
    delta = result["coboundary_operator"]
    direct = float(np.linalg.norm(np.asarray(delta @ section)))
    assert result["coboundary_norm"] == pytest.approx(direct, rel=1e-12)
    assert result["section_energy"] == pytest.approx(direct * direct, rel=1e-12)
    assert result["kernel_residual_rel"] >= 0.0
    assert math.isfinite(result["section_energy"])


# ---------------------------------------------------------------------------
# (5) Jetson cuSPARSE artifact: generation, digest, readback, mismatch
# ---------------------------------------------------------------------------


def _triangle_artifact():
    dims, edges, maps = _constant_sheaf_triangle()
    result = core.compute_cellular_sheaf_laplacian(
        dims, edges, maps, section_values=[1.0, 2.0, 3.0]
    )
    artifact = sheaf_artifacts.build_jetson_cusparse_sheaf_artifact(
        result, generation_id="pkg162-algebra-c-triangle", provenance="synthetic-fixture"
    )
    return result, artifact


def test_sheaf_artifact_generation_is_deterministic_and_blocked() -> None:
    _result, artifact = _triangle_artifact()
    _result2, artifact2 = _triangle_artifact()
    assert artifact["digest"] == artifact2["digest"]
    assert artifact["serialized"] == artifact2["serialized"]
    assert sheaf_artifacts.serialize_jetson_sheaf_artifact(artifact) == artifact["serialized"]
    assert artifact["activation_status"] == "blocked_pending_gate_b"
    assert artifact["productive_activation"] is False
    assert artifact["cusparse"]["library"] == "cusparse"
    assert artifact["cusparse"]["cuda_runtime"] == "13.2"
    assert artifact["cusparse"]["layout"] == "csr"
    assert artifact["cusparse"]["row_offsets_dtype"] == "int32"
    assert artifact["cusparse"]["values_dtype"] == "float64"
    assert artifact["shape"] == [3, 3]
    # embedded CPU reference matvec (capped) matches the real operator
    lap = _result_laplacian = None
    result, _ = _triangle_artifact()
    lap = result["laplacian_operator"]
    rhs = np.sin(0.7 * np.arange(3)) * 0.5
    np.testing.assert_allclose(
        artifact["cpu_reference_matvec"]["expected"],
        np.asarray(lap @ rhs),
        atol=1e-12,
    )


def test_sheaf_artifact_verify_and_jetson_readback(tmp_path) -> None:
    result, artifact = _triangle_artifact()
    blob = artifact["serialized"]

    verified = sheaf_artifacts.verify_jetson_cusparse_sheaf_artifact(
        blob, artifact["digest"]
    )
    assert verified["valid"] is True
    assert verified["digest_matches"] is True
    assert verified["schema_matches"] is True
    assert verified["matvec_matches"] is True
    assert verified["activation_status"] == "blocked_pending_gate_b"
    np.testing.assert_allclose(
        np.asarray(verified["reconstructed_laplacian"] @ np.ones(3)),
        np.zeros(3),
        atol=1e-12,
    )

    # atomic file roundtrip keeps the digest stable
    path = tmp_path / "sheaf_laplacian.bin"
    sheaf_artifacts.write_jetson_sheaf_artifact(path, artifact)
    reread = path.read_bytes()
    assert sheaf_artifacts.verify_jetson_cusparse_sheaf_artifact(
        reread, artifact["digest"]
    )["valid"] is True

    # Jetson readback: the exact CPU matvec passes, a tampered one fails
    cpu_result = np.asarray(result["laplacian_operator"] @ np.sin(0.7 * np.arange(3)) * 0.5)
    readback = sheaf_artifacts.compare_jetson_sheaf_readback(blob, cpu_result)
    assert readback["matches"] is True
    assert readback["jetson_readback"] == "pass"
    assert readback["productive_activation"] is False
    tampered = cpu_result.copy()
    tampered[0] += 1.0
    failed = sheaf_artifacts.compare_jetson_sheaf_readback(blob, tampered)
    assert failed["matches"] is False
    assert failed["jetson_readback"] == "fail"


def test_sheaf_artifact_detects_digest_mismatch_and_corruption() -> None:
    _result, artifact = _triangle_artifact()
    blob = bytearray(artifact["serialized"])
    blob[-1] = blob[-1] ^ 0x01  # corrupt the last reference byte
    corrupted = sheaf_artifacts.verify_jetson_cusparse_sheaf_artifact(
        bytes(blob), artifact["digest"]
    )
    assert corrupted["digest_matches"] is False
    assert corrupted["valid"] is False

    truncated = sheaf_artifacts.verify_jetson_cusparse_sheaf_artifact(
        artifact["serialized"][:-8], artifact["digest"]
    )
    assert truncated["valid"] is False
    assert truncated["parse_error"] is not None

    wrong_digest = sheaf_artifacts.verify_jetson_cusparse_sheaf_artifact(
        artifact["serialized"], "0" * 64
    )
    assert wrong_digest["digest_matches"] is False
    assert wrong_digest["valid"] is False


def test_sheaf_artifact_requires_sparse_laplacian_result() -> None:
    with pytest.raises(ValueError, match="laplacian_operator"):
        sheaf_artifacts.build_jetson_cusparse_sheaf_artifact(
            {}, generation_id="x", provenance="synthetic"
        )
    with pytest.raises(ValueError, match="sample_rhs"):
        sheaf_artifacts.build_jetson_cusparse_sheaf_artifact(
            core.compute_cellular_sheaf_laplacian(
                *_constant_sheaf_triangle()
            ),
            generation_id="x",
            provenance="synthetic",
            sample_rhs=[1.0, 2.0],
        )
