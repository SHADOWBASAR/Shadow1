"""PKG162 regression tests for the Astra math/probability findings.

Covers three operator contracts in unified_math_prob_core:

1. Hodge-1 flow decomposition: purely sparse CSR/CSC/LinearOperator algebra
   via scipy lsmr/lsqr (no dense lstsq, no densification), duplicate sparse
   entries summed, convergence flags plus norm-scaled residuals, and an
   honest measured_zero status for a measured all-zero flow.
2. Eckhardt-Lee ensemble recall: analytic handling of recall 0/1, mixed and
   all-zero detector sets, the comonotone rho -> 1 limit, and a strict int
   (non-bool) ensemble_size.
3. Bivariate Gaussian-copula Gate-B posterior: exact canonical 243/260
   independence value, fail-closed conservative bound for unknown rho_fpr,
   direct joint upper-tail integration without the
   fpr1+fpr2-1+lower_cdf cancellation, and stable rho = +-1 edges with
   backend parity.

All inputs are synthetic fixtures; no project database or graph store is
opened (contract of this workflow).
"""

from __future__ import annotations

import builtins
import math

import numpy as np
import pytest
import scipy.sparse as sp
from scipy.sparse.linalg import LinearOperator

import src.sui_audit_workflow.unified_math_prob_core as core
from src.sui_audit_workflow.nonlinear_graph_engine import SparseCsrMatrix
from src.sui_audit_workflow.scheduler import CANONICAL_GATE_B_THRESHOLD
from tests.test_pkg163_algebra_ac_live_wiring import _explicit_math_fixture


def _boom(*args, **kwargs):
    raise AssertionError("dense path must not be used")


def _random_incidence(nodes: int, extra_edges: int, seed: int):
    """Random tree incidence plus chord edges (CSR, duplicates summed)."""
    rng = np.random.default_rng(seed)
    rows = []
    cols = []
    data = []
    for edge, child in enumerate(range(1, nodes)):
        parent = int(rng.integers(0, child))
        rows.extend((parent, child))
        cols.extend((edge, edge))
        data.extend((-1.0, 1.0))
    base = nodes - 1
    for offset in range(extra_edges):
        a = int(rng.integers(0, nodes))
        b = int(rng.integers(0, nodes))
        if b == a:
            b = (b + 1) % nodes
        edge = base + offset
        rows.extend((a, b))
        cols.extend((edge, edge))
        data.extend((-1.0, 1.0))
    incidence = sp.csr_matrix(
        (data, (rows, cols)), shape=(nodes, base + extra_edges)
    )
    incidence.sum_duplicates()
    flow = rng.standard_normal(incidence.shape[1])
    return incidence, flow


# ---------------------------------------------------------------------------
# (1) Hodge-1 flow decomposition
# ---------------------------------------------------------------------------


def test_hodge_large_sparse_form_never_densifies(monkeypatch) -> None:
    incidence, flow = _random_incidence(2500, 2500, seed=7)
    assert incidence.nnz >= 9000  # dense copy would be 12.5M entries
    monkeypatch.setattr(np.linalg, "lstsq", _boom)
    monkeypatch.setattr(sp.csr_matrix, "toarray", _boom)

    result = core.compute_hodge_1_flow_decomposition(incidence, flow)

    assert result["status"] == "ok"
    assert result["solver"] == "scipy_lsmr"
    convergence = result["convergence"]
    assert isinstance(convergence, dict)
    assert convergence["iterations"] >= 1
    assert convergence["istop"] in (1, 2)
    assert convergence["converged"] is True

    f_grad = np.asarray(result["f_grad"])
    f_cycle = np.asarray(result["f_cycle"])
    np.testing.assert_allclose(f_grad + f_cycle, flow, atol=1e-9)
    assert abs(float(f_grad @ f_cycle)) <= 1e-9 * max(
        1.0, math.sqrt(result["gradient_energy"] * result["cycle_energy"])
    )
    assert result["reconstruction_residual_rel"] <= 1e-9
    assert result["divergence_residual_rel"] <= 1e-9
    assert result["energy_conservation_residual"] <= 1e-9 * max(
        1.0, result["observed_energy"]
    )
    assert result["cycle_energy"] > 0.0  # chords create real cycle flow
    # sparse reference: the divergence of the cycle part is (near) zero
    assert float(np.linalg.norm(incidence @ f_cycle)) <= 1e-9 * max(
        1.0, float(np.linalg.norm(flow))
    )


def test_hodge_lsqr_backend_matches_lsmr() -> None:
    incidence, flow = _random_incidence(400, 400, seed=11)
    lsmr_result = core.compute_hodge_1_flow_decomposition(incidence, flow)
    lsqr_result = core.compute_hodge_1_flow_decomposition(
        incidence, flow, method="lsqr"
    )
    assert lsqr_result["solver"] == "scipy_lsqr"
    assert lsqr_result["status"] == "ok"
    assert lsqr_result["cycle_energy"] == pytest.approx(
        lsmr_result["cycle_energy"], rel=1e-7, abs=1e-12
    )


def test_hodge_sparse_csr_matrix_container_and_duplicate_summation() -> None:
    # Raw CSR container with duplicate (row, col) entries: 2.0 + 3.0 on the
    # same cell must be summed to 5.0 by the operator, not overwritten.
    duplicated = SparseCsrMatrix(
        (2, 3),
        np.array([0, 3, 5], dtype=np.int64),
        np.array([0, 0, 1, 0, 2], dtype=np.int64),
        np.array([2.0, 3.0, -1.0, 1.0, 1.0], dtype=np.float64),
    )
    summed = sp.csr_matrix(
        (
            np.array([5.0, -1.0, 1.0, 1.0]),
            (
                np.array([0, 0, 1, 1]),
                np.array([0, 1, 0, 2]),
            ),
        ),
        shape=(2, 3),
    )
    flow = np.array([0.5, -0.25, 1.0])
    from_container = core.compute_hodge_1_flow_decomposition(duplicated, flow)
    from_summed = core.compute_hodge_1_flow_decomposition(summed, flow)
    assert from_container["status"] == "ok"
    assert from_summed["status"] == "ok"
    assert from_container["cycle_energy"] == pytest.approx(
        from_summed["cycle_energy"], rel=1e-9, abs=1e-12
    )
    assert from_container["gradient_energy"] == pytest.approx(
        from_summed["gradient_energy"], rel=1e-9, abs=1e-12
    )


def test_hodge_linear_operator_input_matches_sparse() -> None:
    dense = np.array(
        [[-1.0, 0.0, -1.0], [1.0, -1.0, 0.0], [0.0, 1.0, 1.0]]
    )
    flow = np.array([1.0, 0.25, 0.75])
    operator = LinearOperator(
        dense.shape,
        matvec=lambda x: dense @ x,
        rmatvec=lambda x: dense.T @ x,
    )
    via_operator = core.compute_hodge_1_flow_decomposition(operator, flow)
    via_sparse = core.compute_hodge_1_flow_decomposition(
        sp.csr_matrix(dense), flow
    )
    assert via_operator["status"] == "ok"
    assert via_operator["cycle_energy"] == pytest.approx(
        via_sparse["cycle_energy"], rel=1e-9, abs=1e-12
    )


def test_hodge_measured_zero_flow_is_not_missing() -> None:
    result = core.compute_hodge_1_flow_decomposition(
        [[-1.0, 1.0], [1.0, -1.0]], [0.0, 0.0]
    )
    # A supplied all-zero flow is a MEASUREMENT of zero flow, not missing
    # data: it carries zero energies and a full zero decomposition.
    assert result["status"] == "measured_zero"
    assert result["reason"] == "zero_energy_measured"
    assert result["observed_energy"] == 0.0
    assert result["gradient_energy"] == 0.0
    assert result["cycle_energy"] == 0.0
    assert list(np.asarray(result["f_cycle"])) == [0.0, 0.0]
    assert list(np.asarray(result["f_grad"])) == [0.0, 0.0]
    assert result["reconstruction_residual_l2"] == 0.0
    assert result["divergence_residual_l2"] == 0.0
    assert result["energy_conservation_residual"] == 0.0
    assert result["convergence"]["converged"] is True

    missing = core.compute_hodge_1_flow_decomposition(
        [[-1.0, 1.0], [1.0, -1.0]], None
    )
    assert missing["status"] == "missing"
    assert missing["reason"] == "no_observation"
    assert missing["cycle_energy"] is None


def test_hodge_dense_backward_compatibility_and_guards() -> None:
    b1 = np.array([[-1.0, 0.0, -1.0], [1.0, -1.0, 0.0], [0.0, 1.0, 1.0]])
    observed = np.array([1.0, 0.25, 0.75])
    result = core.compute_hodge_1_flow_decomposition(b1, observed)
    assert result["status"] == "ok"
    assert result["solver"] == "scipy_lsmr"
    gradient = np.asarray(result["f_grad"])
    cycle = np.asarray(result["f_cycle"])
    np.testing.assert_allclose(gradient + cycle, observed, atol=1e-12)
    assert float(gradient @ cycle) == pytest.approx(0.0, abs=1e-12)
    assert float(np.linalg.norm(b1 @ cycle)) <= 1e-9
    assert result["reconstruction_residual_l2"] <= 1e-9
    assert result["divergence_residual_l2"] <= 1e-9
    assert result["observed_energy"] == pytest.approx(
        result["gradient_energy"] + result["cycle_energy"], abs=1e-9
    )


def test_hodge_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="tol"):
        core.compute_hodge_1_flow_decomposition(
            sp.csr_matrix(np.eye(2)), [1.0, 1.0], tol=0.0
        )
    with pytest.raises(ValueError, match="method"):
        core.compute_hodge_1_flow_decomposition(
            sp.csr_matrix(np.eye(2)), [1.0, 1.0], method="dense_lstsq"
        )
    with pytest.raises(ValueError, match="f_obs"):
        core.compute_hodge_1_flow_decomposition(sp.csr_matrix(np.eye(2)), [1.0])


# ---------------------------------------------------------------------------
# (2) Eckhardt-Lee ensemble recall
# ---------------------------------------------------------------------------


def test_eckhardt_lee_recall_zero_and_one_are_analytic() -> None:
    zero = core.compute_eckhardt_lee_ensemble_recall(0.0)
    assert zero["ensemble_recall"] == 0.0
    assert zero["mode"] == "analytic_all_zero_detectors"
    assert zero["miss_probability"] == 1.0

    perfect = core.compute_eckhardt_lee_ensemble_recall(
        1.0, ensemble_size=4, rho=0.6
    )
    assert perfect["ensemble_recall"] == 1.0
    assert perfect["mode"] == "analytic_perfect_detector"
    assert perfect["ensemble_size"] == 4

    mixed_perfect = core.compute_eckhardt_lee_ensemble_recall(
        [1.0, 0.2, 0.35], rho=0.5
    )
    assert mixed_perfect["ensemble_recall"] == 1.0
    assert mixed_perfect["mode"] == "analytic_perfect_detector"

    all_zero = core.compute_eckhardt_lee_ensemble_recall(
        [0.0, 0.0, 0.0], rho=0.4
    )
    assert all_zero["ensemble_recall"] == 0.0
    assert all_zero["mode"] == "analytic_all_zero_detectors"
    assert all_zero["effective_detectors"] == 0


def test_eckhardt_lee_mixed_zero_detectors_drop_out_of_miss_product() -> None:
    mixed = core.compute_eckhardt_lee_ensemble_recall(
        [0.0, 0.5, 0.3], rho=0.3
    )
    reference = core.compute_eckhardt_lee_ensemble_recall([0.5, 0.3], rho=0.3)
    assert mixed["mode"] == "gauss_hermite"
    assert mixed["effective_detectors"] == 2
    assert mixed["ensemble_size"] == 3
    assert mixed["ensemble_recall"] == pytest.approx(
        reference["ensemble_recall"], rel=1e-12, abs=1e-15
    )
    # single effective detector: recall is rho-invariant
    single = core.compute_eckhardt_lee_ensemble_recall([0.0, 0.7], rho=0.85)
    assert single["ensemble_recall"] == pytest.approx(0.7, abs=1e-9)


def test_eckhardt_lee_comonotone_limit_rho_to_one() -> None:
    exact = core.compute_eckhardt_lee_ensemble_recall([0.2, 0.4, 0.3], rho=1.0)
    assert exact["ensemble_recall"] == 0.4
    assert exact["mode"] == "analytic_comonotone_limit"

    near = core.compute_eckhardt_lee_ensemble_recall(
        [0.2, 0.4, 0.3], rho=1.0 - 1e-13
    )
    assert near["mode"] == "analytic_comonotone_limit"
    assert near["ensemble_recall"] == pytest.approx(0.4, abs=1e-9)
    assert math.isfinite(near["ensemble_recall"])

    # inside and just outside the analytic switch the value is stable and
    # approaches the comonotone limit; recall decreases monotonically in rho
    # (independence 0.664 -> comonotone 0.4 for this ensemble)
    near = core.compute_eckhardt_lee_ensemble_recall(
        [0.2, 0.4, 0.3], rho=1.0 - 1e-7
    )
    assert near["mode"] == "analytic_comonotone_limit"
    assert near["ensemble_recall"] == pytest.approx(0.4, abs=1e-3)
    assert math.isfinite(near["ensemble_recall"])

    quadrature = core.compute_eckhardt_lee_ensemble_recall(
        [0.2, 0.4, 0.3], rho=0.99
    )
    assert quadrature["mode"] == "gauss_hermite"
    assert math.isfinite(quadrature["ensemble_recall"])
    assert 0.35 <= quadrature["ensemble_recall"] <= 0.5

    mid = core.compute_eckhardt_lee_ensemble_recall([0.2, 0.4, 0.3], rho=0.5)
    independent = core.compute_eckhardt_lee_ensemble_recall(
        [0.2, 0.4, 0.3], rho=0.0
    )
    assert exact["ensemble_recall"] < mid["ensemble_recall"] < independent["ensemble_recall"]


def test_eckhardt_lee_ensemble_size_must_be_strict_int() -> None:
    for invalid in (True, False, 3.0, "3", 2.5):
        with pytest.raises(ValueError, match="ensemble_size"):
            core.compute_eckhardt_lee_ensemble_recall(
                0.2, ensemble_size=invalid
            )
    valid = core.compute_eckhardt_lee_ensemble_recall(0.2, ensemble_size=3)
    assert valid["ensemble_size"] == 3
    valid_np = core.compute_eckhardt_lee_ensemble_recall(
        0.2, ensemble_size=np.int64(3)
    )
    assert valid_np["ensemble_size"] == 3
    with pytest.raises(ValueError, match="ensemble_size"):
        core.compute_eckhardt_lee_ensemble_recall(0.2, ensemble_size=0)
    with pytest.raises(ValueError, match="ensemble_size"):
        core.compute_eckhardt_lee_ensemble_recall(
            [0.2, 0.3], ensemble_size=2
        )


def test_eckhardt_lee_canonical_independent_limit_unchanged() -> None:
    result = core.compute_eckhardt_lee_ensemble_recall(
        0.20, ensemble_size=3, rho=0.0
    )
    assert result["quadrature_order"] == core.ECKHARDT_LEE_GAUSS_HERMITE_POINTS
    assert result["quadrature_weight_sum"] == pytest.approx(1.0, abs=1e-12)
    assert result["ensemble_recall"] == pytest.approx(1.0 - 0.8**3, abs=2e-12)
    assert result["sqrt_two_change_of_variables"] == pytest.approx(
        math.sqrt(2.0)
    )


# ---------------------------------------------------------------------------
# (3) Copula two-witness Gate-B posterior
# ---------------------------------------------------------------------------


def test_copula_independence_is_exact_243_over_260() -> None:
    result = core.compute_bivariate_copula_two_witness_posterior(rho_fpr=0.0)
    assert result["joint_fpr"] == pytest.approx(0.01, rel=1e-12)
    assert result["gate_b_posterior"] == pytest.approx(
        243.0 / 260.0, rel=1e-12
    )
    assert result["gate_b_posterior"] >= CANONICAL_GATE_B_THRESHOLD
    assert result["gate_b_passed"] is True
    assert result["rho_fpr"] == 0.0
    assert result["rho_fpr_known"] is True
    assert result["rho_fpr_provenance"] == "explicit_caller_value"
    assert result["solver"] == "analytic_frechet_edge"


def test_copula_unknown_rho_is_fail_closed_conservative() -> None:
    result = core.compute_bivariate_copula_two_witness_posterior()
    # Unknown rho must NOT silently become independence: the conservative
    # Frechet upper bound min(fpr1, fpr2) is used and marked unprovenanced.
    assert result["rho_fpr"] is None
    assert result["rho_fpr_known"] is False
    assert result["rho_fpr_provenance"] == (
        "unknown_no_provenance_conservative_frechet_upper"
    )
    assert result["solver"] == "conservative_frechet_upper_bound"
    assert result["joint_fpr"] == pytest.approx(0.10)
    expected_posterior = (0.15 * 0.81) / (0.15 * 0.81 + 0.85 * 0.10)
    assert result["gate_b_posterior"] == pytest.approx(expected_posterior)
    assert result["gate_b_posterior"] < CANONICAL_GATE_B_THRESHOLD
    assert result["gate_b_passed"] is False  # fail-closed for Gate-B

    # fail-closed beats every explicit rho posterior from above
    for rho in (0.0, 0.5, 0.9):
        explicit = core.compute_bivariate_copula_two_witness_posterior(
            rho_fpr=rho
        )
        assert result["joint_fpr"] >= explicit["joint_fpr"]
        assert result["gate_b_posterior"] <= explicit["gate_b_posterior"]


def test_copula_direct_upper_tail_survives_tiny_fprs() -> None:
    # With fpr ~ 1e-9 the old fpr1+fpr2-1+lower_cdf form cancelled to
    # garbage; the direct joint upper tail must stay inside the Frechet
    # bounds and dominate the independence product for positive rho.
    for rho in (0.35, 0.6, 0.9):
        scipy_result = core.compute_bivariate_copula_two_witness_posterior(
            prior=0.5, fpr1=1e-9, fpr2=2e-9, rho_fpr=rho, use_scipy=True
        )
        numpy_result = core.compute_bivariate_copula_two_witness_posterior(
            prior=0.5, fpr1=1e-9, fpr2=2e-9, rho_fpr=rho, use_scipy=False
        )
        joint = scipy_result["joint_fpr"]
        assert math.isfinite(joint) and joint > 0.0
        assert joint > 100.0 * (1e-9 * 2e-9)  # dependence, not independence
        assert max(0.0, 1e-9 + 2e-9 - 1.0) <= joint <= min(1e-9, 2e-9)
        assert numpy_result["joint_fpr"] == pytest.approx(
            joint, rel=5e-3, abs=1e-20
        )
        assert scipy_result["gate_b_posterior"] == pytest.approx(
            numpy_result["gate_b_posterior"], rel=5e-3, abs=1e-16
        )


def test_copula_rho_edge_pm_one_is_stable_across_backends() -> None:
    for rho in (1.0, -1.0, 1.0 - 1e-13, -1.0 + 1e-13):
        for use_scipy in (True, False):
            result = core.compute_bivariate_copula_two_witness_posterior(
                rho_fpr=rho, use_scipy=use_scipy
            )
            assert math.isfinite(result["joint_fpr"])
            assert math.isfinite(result["gate_b_posterior"])
            assert result["solver"] == "analytic_frechet_edge"
            if rho > 0.0:
                assert result["joint_fpr"] == pytest.approx(
                    0.10, abs=1e-9
                )  # comonotone Frechet upper edge
            else:
                assert result["joint_fpr"] == pytest.approx(
                    max(0.0, 0.10 + 0.10 - 1.0), abs=1e-9
                )
    # both backends agree exactly on the analytic edges
    scipy_side = core.compute_bivariate_copula_two_witness_posterior(
        rho_fpr=1.0
    )
    numpy_side = core.compute_bivariate_copula_two_witness_posterior(
        rho_fpr=1.0, use_scipy=False
    )
    assert scipy_side["joint_fpr"] == numpy_side["joint_fpr"]
    assert scipy_side["gate_b_posterior"] == numpy_side["gate_b_posterior"]


def test_copula_scipy_numpy_backend_parity_grid() -> None:
    for rho in (-0.5, -0.2, 0.0, 0.35, 0.8):
        for fpr1, fpr2 in ((0.10, 0.10), (0.05, 0.20), (1e-6, 1e-3)):
            scipy_result = core.compute_bivariate_copula_two_witness_posterior(
                fpr1=fpr1, fpr2=fpr2, rho_fpr=rho, use_scipy=True
            )
            numpy_result = core.compute_bivariate_copula_two_witness_posterior(
                fpr1=fpr1, fpr2=fpr2, rho_fpr=rho, use_scipy=False
            )
            joint = scipy_result["joint_fpr"]
            lower = max(0.0, fpr1 + fpr2 - 1.0)
            upper = min(fpr1, fpr2)
            assert lower <= joint <= upper
            assert numpy_result["joint_fpr"] == pytest.approx(
                joint, rel=2e-4, abs=1e-9
            )
            if numpy_result["solver"] == "numpy_gauss_legendre":
                assert numpy_result["quadrature_order"] == (
                    core.COPULA_GAUSS_LEGENDRE_POINTS
                )
            else:
                # analytic Frechet edges carry no quadrature order
                assert numpy_result["quadrature_order"] is None


def test_copula_import_outage_uses_numpy_quadrature(monkeypatch) -> None:
    real_import = builtins.__import__

    def without_scipy(name, *args, **kwargs):
        if name.startswith("scipy"):
            raise ImportError("synthetic SciPy outage")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_scipy)
    fallback = core.compute_bivariate_copula_two_witness_posterior(
        rho_fpr=0.6, use_scipy=True
    )
    assert fallback["solver"] == "numpy_gauss_legendre"
    assert math.isfinite(fallback["gate_b_posterior"])
    assert fallback["joint_fpr"] > 0.01  # positive dependence inflates joint


def test_copula_rejects_invalid_rho_and_fpr() -> None:
    with pytest.raises(ValueError, match="rho_fpr"):
        core.compute_bivariate_copula_two_witness_posterior(rho_fpr=1.01)
    with pytest.raises(ValueError, match="rho_fpr"):
        core.compute_bivariate_copula_two_witness_posterior(rho_fpr=-1.5)
    with pytest.raises(ValueError, match="fpr"):
        core.compute_bivariate_copula_two_witness_posterior(
            fpr1=1.5, rho_fpr=0.2
        )


# ---------------------------------------------------------------------------
# Pipeline integration (synthetic default cycle)
# ---------------------------------------------------------------------------


def test_pipeline_default_cycle_pins_explicit_rho_and_sparse_hodge() -> None:
    result = core.run_unified_math_prob_cycle(_explicit_math_fixture())
    assert result["status"] == "SUCCESS"
    # Explicit measured inputs stay fail-closed when rho has no provenance.
    assert result["input_mode"] == "provided"
    assert result["copula"]["rho_fpr"] is None
    assert result["copula"]["rho_fpr_known"] is False
    assert result["copula"]["gate_b_passed"] is False
    assert result["copula"]["joint_fpr"] == pytest.approx(0.10, rel=1e-9)
    assert result["hodge"]["status"] == "ok"
    assert result["hodge"]["solver"] == "scipy_lsmr"
    assert result["hodge"]["convergence"]["converged"] is True
    assert result["eckhardt_lee"]["mode"] == "gauss_hermite"
    assert result["guards"]["all_numeric_guards_passed"] is True


# ---------------------------------------------------------------------------
# PKG162 NO-GO closure (Astra review round 2)
# ---------------------------------------------------------------------------


def test_hodge_pure_cycle_flow_has_exact_null_potential_solution() -> None:
    # A pure cycle flow is orthogonal to range(B1^T): lsmr/lsqr return the
    # exact null solution (istop=0), which is a VALID exact least-squares
    # solution -- acceptance must be decided by the measured residuals, not
    # by rejecting istop=0.
    b1 = [[-1.0, 0.0, 1.0], [1.0, -1.0, 0.0], [0.0, 1.0, -1.0]]
    flow = [1.0, 1.0, 1.0]
    for method in ("lsmr", "lsqr"):
        result = core.compute_hodge_1_flow_decomposition(b1, flow, method=method)
        assert result["status"] == "ok"
        assert result["solver"] == "scipy_" + method
        assert result["convergence"]["istop"] == 0
        assert result["convergence"]["converged"] is True
        np.testing.assert_allclose(
            np.asarray(result["f_grad"]), [0.0, 0.0, 0.0], atol=1e-12
        )
        np.testing.assert_allclose(
            np.asarray(result["f_cycle"]), [1.0, 1.0, 1.0], atol=1e-12
        )
        assert result["gradient_energy"] == pytest.approx(0.0, abs=1e-24)
        assert result["cycle_energy"] == pytest.approx(3.0, rel=1e-12)
        assert result["observed_energy"] == pytest.approx(3.0, rel=1e-12)
        assert result["divergence_residual_rel"] <= 1e-9
        assert result["reconstruction_residual_rel"] <= 1e-9
        assert result["orthogonality_rel"] <= 1e-9
        assert result["energy_conservation_residual"] <= 1e-9


def test_eckhardt_lee_single_effective_detector_is_exact_for_all_rho() -> None:
    # With exactly one effective detector the latent-factor expectation
    # collapses to Phi(t) for every rho: the recall must stay EXACTLY 0.7,
    # no comonotone shortcut or quadrature drift allowed.
    for rho in (0.5, 0.99, 0.999, 0.9999, 1.0, 1.0 - 1e-9):
        with_zero = core.compute_eckhardt_lee_ensemble_recall(
            [0.0, 0.7], rho=rho
        )
        assert with_zero["mode"] == "analytic_single_detector"
        assert with_zero["ensemble_recall"] == 0.7
        assert with_zero["miss_probability"] == 0.30000000000000004 or (
            with_zero["miss_probability"] == pytest.approx(0.3, abs=1e-15)
        )
        scalar = core.compute_eckhardt_lee_ensemble_recall(0.7, rho=rho)
        assert scalar["mode"] == "analytic_single_detector"
        assert scalar["ensemble_recall"] == 0.7


def test_copula_unknown_rho_gate_b_never_passes_even_with_high_prior() -> None:
    # Unknown rho_fpr must fail-close Gate-B regardless of the prior: the
    # conservative posterior estimate may be returned, but no gate GO
    # without explicit provenance.
    high_prior = core.compute_bivariate_copula_two_witness_posterior(
        prior=0.99, rho_fpr=None
    )
    assert high_prior["rho_fpr_known"] is False
    assert high_prior["solver"] == "conservative_frechet_upper_bound"
    assert high_prior["joint_fpr"] == pytest.approx(0.10)
    assert high_prior["gate_b_posterior"] == pytest.approx(
        (0.99 * 0.81) / (0.99 * 0.81 + 0.01 * 0.10)
    )
    assert high_prior["gate_b_posterior"] > CANONICAL_GATE_B_THRESHOLD
    assert high_prior["gate_b_passed"] is False  # fail-closed despite 0.9987

    # the identical prior WITH explicit provenance may pass the gate
    provenanced = core.compute_bivariate_copula_two_witness_posterior(
        prior=0.99, rho_fpr=0.0
    )
    assert provenanced["rho_fpr_known"] is True
    assert provenanced["gate_b_posterior"] > CANONICAL_GATE_B_THRESHOLD
    assert provenanced["gate_b_passed"] is True
