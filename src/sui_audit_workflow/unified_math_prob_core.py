"""PKG-150 unified mathematical, algebraic and probability decision core.

All operators are deterministic on the supplied inputs. Existing project solvers
are reused; this module adds missing probability operators and explicit guards.
No project database or graph store is opened.
"""

from __future__ import annotations

import math
import random
from statistics import NormalDist
from typing import Any, Callable, Dict, Mapping, Optional, Sequence, Tuple

import numpy as np

from research.quality_atlas.release_learning import FixedShareDiscountedHedgeCalibrator

from . import math_models
from .nonlinear_graph_engine import (
    SparseCsrMatrix,
    apply_red_herring_sink_distance_barrier,
    bilevel_stress_test_lp,
    bind_qfHRR,
    calibrate_conformal_threshold,
    classify_with_conformal_abstention,
    encode_qfHRR_phase,
    sherman_morrison_woodbury_update,
    solve_eisenberg_noe_clearing,
    solve_sparse_leontief_and_adjoint,
    solve_sparse_max_plus_tropical,
    solve_three_layer_supra_diim,
    structural_path_analysis,
    unbind_qfHRR,
)
from .scheduler import (
    CANONICAL_GATE_B_THRESHOLD,
    EventResetUcbBandit,
    compute_defensive_leontief_prior,
)

ECKHARDT_LEE_GAUSS_HERMITE_POINTS = 80
POISSON_GAUSS_LEGENDRE_POINTS = 80
COPULA_GAUSS_LEGENDRE_POINTS = 128
_NORMAL = NormalDist()


def _finite_float(value: Any, name: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite float") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be a finite float")
    return result


def _probability(value: Any, name: str) -> float:
    result = _finite_float(value, name)
    if not 0.0 <= result <= 1.0:
        raise ValueError(f"{name} must be in [0, 1]")
    return result


def _dense_matrix(value: Any, name: str, *, square: bool = True) -> np.ndarray:
    if isinstance(value, SparseCsrMatrix):
        rows, cols = value.shape
        dense = np.zeros((rows, cols), dtype=np.float64)
        for row in range(rows):
            for ptr in range(int(value.indptr[row]), int(value.indptr[row + 1])):
                dense[row, int(value.indices[ptr])] = float(value.data[ptr])
    else:
        dense = np.asarray(value, dtype=np.float64)
    if dense.ndim != 2 or dense.shape[0] == 0 or dense.shape[1] == 0:
        raise ValueError(f"{name} must be a non-empty 2-D matrix")
    if square and dense.shape[0] != dense.shape[1]:
        raise ValueError(f"{name} must be square")
    if not np.all(np.isfinite(dense)):
        raise ValueError(f"{name} must contain only finite values")
    return dense


def _finite_vector(value: Any, name: str, *, size: Optional[int] = None) -> np.ndarray:
    vector = np.asarray(value, dtype=np.float64).ravel()
    if vector.size == 0 or (size is not None and vector.size != size):
        raise ValueError(f"{name} has an invalid dimension")
    if not np.all(np.isfinite(vector)):
        raise ValueError(f"{name} must contain only finite values")
    return vector


def compute_hodge_1_flow_decomposition(
    B1: Any,
    f_obs: Any,
    *,
    tol: float = 1e-9,
) -> Dict[str, Any]:
    """Split edge flow into orthogonal gradient and cycle components."""
    incidence = _dense_matrix(B1, "B1", square=False)
    flow = _finite_vector(f_obs, "f_obs", size=incidence.shape[1])
    tolerance = _finite_float(tol, "tol")
    if tolerance <= 0.0:
        raise ValueError("tol must be positive")

    observed_energy = float(np.dot(flow, flow))
    if observed_energy <= 0.0:
        return {
            "status": "missing",
            "reason": "zero_energy_input",
            "observed_energy": None,
            "gradient_energy": None,
            "cycle_energy": None,
            "f_grad": None,
            "f_cycle": None,
            "reconstruction_residual_l2": None,
            "orthogonality_dot": None,
            "divergence_residual_l2": None,
            "energy_conservation_residual": None,
        }

    potentials = np.linalg.lstsq(incidence.T, flow, rcond=None)[0]
    f_grad = incidence.T @ potentials
    f_cycle = flow - f_grad
    reconstructed = f_grad + f_cycle
    gradient_energy = float(np.dot(f_grad, f_grad))
    cycle_energy = float(np.dot(f_cycle, f_cycle))
    reconstruction_residual = float(np.linalg.norm(reconstructed - flow))
    orthogonality_dot = float(np.dot(f_grad, f_cycle))
    divergence_residual = float(np.linalg.norm(incidence @ f_cycle))
    energy_residual = abs(observed_energy - gradient_energy - cycle_energy)
    scale = max(1.0, math.sqrt(observed_energy))

    if reconstruction_residual > tolerance * scale:
        raise ValueError("Hodge reconstruction residual exceeds tolerance")
    if abs(orthogonality_dot) > tolerance * max(
        1.0, math.sqrt(gradient_energy * cycle_energy)
    ):
        raise ValueError("Hodge gradient/cycle orthogonality guard failed")
    if divergence_residual > tolerance * scale:
        raise ValueError("Hodge cycle divergence residual exceeds tolerance")
    if energy_residual > tolerance * max(1.0, observed_energy):
        raise ValueError("Hodge energy conservation guard failed")

    numeric = [
        observed_energy,
        gradient_energy,
        cycle_energy,
        reconstruction_residual,
        orthogonality_dot,
        divergence_residual,
        energy_residual,
    ]
    if not all(math.isfinite(value) for value in numeric):
        raise ValueError("Hodge decomposition produced a non-finite value")
    return {
        "status": "ok",
        "reason": None,
        "observed_energy": observed_energy,
        "gradient_energy": gradient_energy,
        "cycle_energy": cycle_energy,
        "f_grad": f_grad,
        "f_cycle": f_cycle,
        "reconstruction_residual_l2": reconstruction_residual,
        "orthogonality_dot": orthogonality_dot,
        "divergence_residual_l2": divergence_residual,
        "energy_conservation_residual": energy_residual,
    }


def _normal_cdf(value: float) -> float:
    return 0.5 * (1.0 + math.erf(value / math.sqrt(2.0)))


def _copula_joint_upper_frechet(rho: float, fpr1: float, fpr2: float) -> float:
    if fpr1 <= 0.0 or fpr2 <= 0.0:
        return 0.0
    if fpr1 >= 1.0:
        return fpr2
    if fpr2 >= 1.0:
        return fpr1
    if math.isclose(rho, 1.0, abs_tol=1e-15):
        return min(fpr1, fpr2)
    if math.isclose(rho, -1.0, abs_tol=1e-15):
        return max(0.0, fpr1 + fpr2 - 1.0)
    if math.isclose(rho, 0.0, abs_tol=1e-15):
        return fpr1 * fpr2
    return math.nan


def _copula_joint_upper_scipy(rho: float, fpr1: float, fpr2: float) -> float:
    from scipy.stats import multivariate_normal

    threshold1 = _NORMAL.inv_cdf(1.0 - fpr1)
    threshold2 = _NORMAL.inv_cdf(1.0 - fpr2)
    lower_cdf = float(
        multivariate_normal.cdf(
            [threshold1, threshold2],
            mean=[0.0, 0.0],
            cov=[[1.0, rho], [rho, 1.0]],
        )
    )
    return fpr1 + fpr2 - 1.0 + lower_cdf


def _copula_joint_upper_numpy(rho: float, fpr1: float, fpr2: float) -> float:
    """Pure NumPy Gauss-Legendre integration in probability coordinates."""
    threshold2 = _NORMAL.inv_cdf(1.0 - fpr2)
    conditional_scale = math.sqrt(1.0 - rho * rho)
    nodes, weights = np.polynomial.legendre.leggauss(COPULA_GAUSS_LEGENDRE_POINTS)
    lower, upper = 1.0 - fpr1, 1.0
    midpoint = 0.5 * (lower + upper)
    half_width = 0.5 * (upper - lower)
    total = 0.0
    for node, weight in zip(nodes, weights):
        u = midpoint + half_width * float(node)
        latent1 = _NORMAL.inv_cdf(min(1.0 - 1e-16, max(1e-16, u)))
        conditional = _normal_cdf((rho * latent1 - threshold2) / conditional_scale)
        total += float(weight) * conditional
    return half_width * total


def compute_bivariate_copula_two_witness_posterior(
    prior: float = 0.15,
    sens1: float = 0.90,
    fpr1: float = 0.10,
    sens2: float = 0.90,
    fpr2: float = 0.10,
    rho_fpr: float = 0.0,
    *,
    use_scipy: bool = True,
) -> Dict[str, Any]:
    """Two-witness Gate-B posterior with a Gaussian copula under the null."""
    p_v = _probability(prior, "prior")
    sensitivity1 = _probability(sens1, "sens1")
    sensitivity2 = _probability(sens2, "sens2")
    false_positive1 = _probability(fpr1, "fpr1")
    false_positive2 = _probability(fpr2, "fpr2")
    correlation = _finite_float(rho_fpr, "rho_fpr")
    if not -1.0 <= correlation <= 1.0:
        raise ValueError("rho_fpr must be in [-1, 1]")

    joint_fpr = _copula_joint_upper_frechet(
        correlation, false_positive1, false_positive2
    )
    if math.isnan(joint_fpr):
        solver = "scipy_multivariate_normal" if use_scipy else "numpy_gauss_legendre"
        if use_scipy:
            try:
                joint_fpr = _copula_joint_upper_scipy(
                    correlation, false_positive1, false_positive2
                )
            except ImportError:
                solver = "numpy_gauss_legendre"
                joint_fpr = _copula_joint_upper_numpy(
                    correlation, false_positive1, false_positive2
                )
        else:
            joint_fpr = _copula_joint_upper_numpy(
                correlation, false_positive1, false_positive2
            )
    else:
        solver = "analytic_frechet_edge"

    lower_bound = max(0.0, false_positive1 + false_positive2 - 1.0)
    upper_bound = min(false_positive1, false_positive2)
    if not math.isfinite(joint_fpr):
        raise ValueError("copula integration produced a non-finite joint FPR")
    if joint_fpr < lower_bound - 1e-10 or joint_fpr > upper_bound + 1e-10:
        raise ValueError("copula joint FPR violates Frechet bounds")
    joint_fpr = min(upper_bound, max(lower_bound, joint_fpr))

    joint_sensitivity = sensitivity1 * sensitivity2
    numerator = p_v * joint_sensitivity
    denominator = numerator + (1.0 - p_v) * joint_fpr
    if not math.isfinite(denominator) or denominator <= 0.0:
        raise ValueError("two-witness posterior is undefined for a zero denominator")
    posterior = numerator / denominator
    if not math.isfinite(posterior):
        raise ValueError("two-witness posterior is non-finite")
    return {
        "gate_b_posterior": posterior,
        "posterior": posterior,
        "gate_b_passed": bool(posterior >= CANONICAL_GATE_B_THRESHOLD),
        "rho_fpr": correlation,
        "joint_fpr": joint_fpr,
        "joint_sensitivity": joint_sensitivity,
        "solver": solver,
        "quadrature_order": (
            COPULA_GAUSS_LEGENDRE_POINTS if solver == "numpy_gauss_legendre" else None
        ),
    }


def compute_eckhardt_lee_ensemble_recall(
    recalls: Any,
    ensemble_size: Optional[int] = None,
    rho: float = 0.0,
) -> Dict[str, Any]:
    """Single-latent-factor Eckhardt-Lee recall using 80-point Gauss-Hermite."""
    if np.isscalar(recalls):
        count = 1 if ensemble_size is None else int(ensemble_size)
        if count < 1:
            raise ValueError("ensemble_size must be >= 1")
        recall_values = [_probability(recalls, "recall")] * count
    else:
        if ensemble_size is not None:
            raise ValueError("ensemble_size is only valid with a scalar recall")
        recall_values = [
            _probability(value, f"recalls[{index}]")
            for index, value in enumerate(recalls)
        ]
        if not recall_values:
            raise ValueError("recalls must be non-empty")
    correlation = _probability(rho, "rho")

    if correlation >= 1.0:
        ensemble_recall = max(recall_values)
        weight_sum = 1.0
        miss_probability = 1.0 - ensemble_recall
    else:
        miss_thresholds = [_NORMAL.inv_cdf(1.0 - value) for value in recall_values]
        nodes, weights = np.polynomial.hermite.hermgauss(
            ECKHARDT_LEE_GAUSS_HERMITE_POINTS
        )
        standard_normal_nodes = math.sqrt(2.0) * nodes
        normalized_weights = weights / math.sqrt(math.pi)
        weight_sum = float(np.sum(normalized_weights))
        if not math.isclose(weight_sum, 1.0, rel_tol=0.0, abs_tol=1e-12):
            raise ValueError("Gauss-Hermite weights are not normalized")
        shared_scale = math.sqrt(correlation)
        idiosyncratic_scale = math.sqrt(1.0 - correlation)
        miss_probability = 0.0
        for node, weight in zip(standard_normal_nodes, normalized_weights):
            conditional_misses = [
                _normal_cdf(
                    (threshold - shared_scale * float(node)) / idiosyncratic_scale
                )
                for threshold in miss_thresholds
            ]
            miss_probability += float(weight) * math.prod(conditional_misses)
        ensemble_recall = 1.0 - miss_probability

    if not (math.isfinite(ensemble_recall) and math.isfinite(miss_probability)):
        raise ValueError("Eckhardt-Lee quadrature produced a non-finite value")
    ensemble_recall = min(1.0, max(0.0, ensemble_recall))
    return {
        "ensemble_recall": ensemble_recall,
        "recall": ensemble_recall,
        "miss_probability": 1.0 - ensemble_recall,
        "rho": correlation,
        "ensemble_size": len(recall_values),
        "quadrature_order": ECKHARDT_LEE_GAUSS_HERMITE_POINTS,
        "quadrature_weight_sum": weight_sum,
        "sqrt_two_change_of_variables": math.sqrt(2.0),
    }


def compute_inhomogeneous_poisson_rate(
    intensity: Any,
    t_start: float,
    t_end: Optional[float] = None,
    *,
    quadrature_order: int = POISSON_GAUSS_LEGENDRE_POINTS,
) -> Dict[str, Any]:
    """Integrate non-negative intensity and compute -expm1(-lambda)."""
    start = _finite_float(t_start, "t_start")
    if t_end is None:
        end = start
        start = 0.0
    else:
        end = _finite_float(t_end, "t_end")
    if end < start:
        raise ValueError("t_end must be >= t_start")
    order = int(quadrature_order)
    if order < 1:
        raise ValueError("quadrature_order must be >= 1")
    intensity_fn: Callable[[float], Any]
    if callable(intensity):
        intensity_fn = intensity
    else:
        constant = _finite_float(intensity, "intensity")
        intensity_fn = lambda _t: constant

    nodes, weights = np.polynomial.legendre.leggauss(order)
    midpoint = 0.5 * (start + end)
    half_width = 0.5 * (end - start)
    integrated = 0.0
    for node, weight in zip(nodes, weights):
        t = midpoint + half_width * float(node)
        value = _finite_float(intensity_fn(float(t)), "intensity(t)")
        if value < 0.0:
            raise ValueError("Poisson intensity must be non-negative")
        integrated += float(weight) * value
    integrated *= half_width
    if not math.isfinite(integrated) or integrated < 0.0:
        raise ValueError("integrated Poisson intensity must be finite and non-negative")
    discovery = -math.expm1(-integrated)
    if math.isclose(discovery, 0.0, rel_tol=0.0, abs_tol=0.0):
        discovery = 0.0
    return {
        "integrated_intensity": integrated,
        "discovery_probability": discovery,
        "t_start": start,
        "t_end": end,
        "quadrature_order": order,
    }


def _supra_operator(
    layers: Sequence[np.ndarray], inter_layer_omega: float
) -> np.ndarray:
    n = layers[0].shape[0]
    omega = float(inter_layer_omega) * np.eye(n, dtype=np.float64)
    return np.block(
        [
            [layers[0], omega, omega],
            [omega, layers[1], omega],
            [omega, omega, layers[2]],
        ]
    )


def _spectral_radius(matrix: np.ndarray) -> float:
    radius = float(np.max(np.abs(np.linalg.eigvals(matrix))))
    if not math.isfinite(radius) or radius < 0.0:
        raise ValueError("spectral-radius computation failed")
    return radius


def _markov_cycle(config: Mapping[str, Any]) -> Dict[str, Any]:
    model = math_models.MarkovChainModel()
    supplied = config.get("transition_matrix", config.get("P"))
    if supplied is None:
        transition = np.zeros((9, 9), dtype=np.float64)
        transition[:7, :7] = model.Q
        transition[:7, 7:] = model.R
        transition[7, 7] = 1.0
        transition[8, 8] = 1.0
    else:
        transition = _dense_matrix(supplied, "markov_transition")
        if transition.shape != (9, 9):
            raise ValueError("markov_transition must have shape (9, 9)")
        model.Q = transition[:7, :7].copy()
        model.R = transition[:7, 7:].copy()
    if np.any(transition < 0.0) or np.any(transition > 1.0):
        raise ValueError("Markov probabilities must be in [0, 1]")
    row_sums = np.sum(transition, axis=1)
    if not np.allclose(row_sums, 1.0, rtol=0.0, atol=1e-9):
        raise ValueError("Markov S0..S8 matrix must be row-stochastic")
    absorbing_rows = np.concatenate(
        [np.zeros((2, 7), dtype=np.float64), np.eye(2, dtype=np.float64)], axis=1
    )
    if not np.allclose(transition[7:, :], absorbing_rows, rtol=0.0, atol=1e-12):
        raise ValueError("S7 and S8 must be absorbing")
    absorption = np.asarray(model.compute_absorption_probabilities(), dtype=np.float64)
    absorption_row_sums = np.sum(absorption, axis=1)
    if not np.all(np.isfinite(absorption)) or not np.allclose(
        absorption_row_sums, 1.0, rtol=0.0, atol=1e-8
    ):
        raise ValueError("Markov absorption probabilities must sum to 1")
    return {
        "states": [f"S{index}" for index in range(9)],
        "state_labels": model.STATES + model.ABSORBING_STATES,
        "row_stochastic": True,
        "row_sums": row_sums,
        "absorption_p_s7": float(absorption[0, 0]),
        "absorption_p_s8": float(absorption[0, 1]),
        "absorption_probabilities_sum": float(absorption_row_sums[0]),
        "absorption_row_sums": absorption_row_sums,
    }


def _bounded_bellman(config: Mapping[str, Any]) -> Dict[str, Any]:
    """Bounded form of math_models.BellmanDynamicSolver's value recurrence."""
    states = [str(value) for value in config.get("states", ["S0", "S1"])]
    actions = [str(value) for value in config.get("actions", ["audit", "wait"])]
    if not states or not actions or len(set(states)) != len(states):
        raise ValueError("Bellman states/actions must be non-empty and states unique")
    gamma = _finite_float(config.get("gamma", 0.95), "bellman gamma")
    if not 0.0 <= gamma < 1.0:
        raise ValueError("Bellman gamma must satisfy 0 <= gamma < 1")
    theta = _finite_float(config.get("theta_conv", 1e-9), "theta_conv")
    if theta <= 0.0:
        raise ValueError("theta_conv must be positive")
    max_iters = int(config.get("max_iters", 1000))
    if max_iters < 1:
        raise ValueError("Bellman max_iters must be >= 1")

    raw_transitions = config.get("transition_probs")
    raw_rewards = config.get("rewards")
    transitions = dict(raw_transitions) if raw_transitions is not None else {
        ("S0", "audit", "S1"): 1.0,
        ("S0", "wait", "S0"): 1.0,
        ("S1", "audit", "S1"): 1.0,
        ("S1", "wait", "S0"): 1.0,
    }
    rewards = dict(raw_rewards) if raw_rewards is not None else {("S0", "audit"): 1.0}

    normalized_transitions: Dict[Tuple[str, str, str], float] = {}
    for key, value in transitions.items():
        if len(key) != 3:
            raise ValueError("Bellman transition keys must be (state, action, next_state)")
        state, action, next_state = (str(part) for part in key)
        if state not in states or action not in actions or next_state not in states:
            raise ValueError("Bellman transition references an unknown state/action")
        normalized_transitions[(state, action, next_state)] = _probability(
            value, "Bellman transition probability"
        )
    normalized_rewards: Dict[Tuple[str, str], float] = {}
    for key, value in rewards.items():
        if len(key) != 2:
            raise ValueError("Bellman reward keys must be (state, action)")
        state, action = (str(part) for part in key)
        normalized_rewards[(state, action)] = _finite_float(value, "Bellman reward")
    for state in states:
        for action in actions:
            total = sum(
                probability
                for (s, a, _next), probability in normalized_transitions.items()
                if s == state and a == action
            )
            if not math.isclose(total, 1.0, rel_tol=0.0, abs_tol=1e-9):
                raise ValueError(
                    f"Bellman transitions for ({state}, {action}) must sum to 1"
                )

    values = {state: 0.0 for state in states}
    converged = False
    iterations = 0
    for iterations in range(1, max_iters + 1):
        updated: Dict[str, float] = {}
        delta = 0.0
        for state in states:
            action_values = []
            for action in actions:
                reward = normalized_rewards.get((state, action), 0.0)
                expected = sum(
                    normalized_transitions.get((state, action, next_state), 0.0)
                    * values[next_state]
                    for next_state in states
                )
                action_values.append(reward + gamma * expected)
            updated[state] = max(action_values)
            delta = max(delta, abs(updated[state] - values[state]))
        values = updated
        if not all(math.isfinite(value) for value in values.values()):
            raise ValueError("Bellman value iteration produced a non-finite value")
        if delta < theta:
            converged = True
            break
    if not converged:
        raise ValueError(f"Bellman value iteration did not converge in {max_iters} iterations")
    return {
        "values": values,
        "gamma": gamma,
        "iterations": iterations,
        "max_iters": max_iters,
        "converged": True,
        "solver": "bounded_math_models_bellman_recurrence",
    }


def _validate_bandit_rewards(raw_rewards: Any) -> None:
    if raw_rewards is None:
        return
    if isinstance(raw_rewards, Mapping):
        values = list(raw_rewards.values())
    elif isinstance(raw_rewards, Sequence) and not isinstance(raw_rewards, (str, bytes)):
        values = list(raw_rewards)
    else:
        values = [raw_rewards]
    for value in values:
        reward = _finite_float(value, "bandit reward")
        if not 0.0 <= reward <= 1.0:
            raise ValueError("bandit rewards must be in [0, 1]")


def _json_safe(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return _json_safe(value.tolist())
    if isinstance(value, np.generic):
        return _json_safe(value.item())
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("unified math telemetry contains a non-finite value")
        return value
    if value is None or isinstance(value, (str, int, bool)):
        return value
    raise ValueError(f"unified math telemetry is not JSON serializable: {type(value).__name__}")


def run_unified_math_prob_cycle(
    inputs: Optional[Mapping[str, Any]] = None,
    **overrides: Any,
) -> Dict[str, Any]:
    """Execute all Track-2B operators with fail-closed numerical guards."""
    if inputs is not None and not isinstance(inputs, Mapping):
        raise ValueError("inputs must be a mapping")
    config: Dict[str, Any] = dict(inputs or {})
    config.update(overrides)
    raw_rewards = config.get("rewards", config.get("reward"))
    # The legacy bandit clamps non-finite rewards, so reject them before construction.
    _validate_bandit_rewards(raw_rewards)

    default_a = np.array(
        [[0.0, 0.20, 0.10], [0.10, 0.0, 0.15], [0.05, 0.10, 0.0]],
        dtype=np.float64,
    )
    a_matrix = _dense_matrix(config.get("a_matrix", default_a), "a_matrix")
    if np.any(a_matrix < 0.0):
        raise ValueError("a_matrix must be non-negative")
    n = a_matrix.shape[0]
    direct = _finite_vector(config.get("direct_weights", np.ones(n)), "direct_weights", size=n)
    costs = _finite_vector(config.get("cost_vector", np.linspace(1.0, 1.2, n)), "cost_vector", size=n)
    if np.any(direct < 0.0) or np.any(costs < 0.0):
        raise ValueError("direct_weights and cost_vector must be non-negative")
    node_ids = [str(value) for value in config.get("node_ids", [f"node_{i}" for i in range(n)])]
    if len(node_ids) != n or len(set(node_ids)) != n:
        raise ValueError("node_ids must be unique and match a_matrix")
    alpha = _finite_float(config.get("alpha", 0.85), "alpha")
    if not 0.0 < alpha <= 1.0:
        raise ValueError("alpha must be in (0, 1]")

    hodge_config = dict(config.get("hodge") or {})
    default_b1 = np.array([[-1.0, 0.0, -1.0], [1.0, -1.0, 0.0], [0.0, 1.0, 1.0]])
    hodge = compute_hodge_1_flow_decomposition(
        hodge_config.get("B1", config.get("B1", default_b1)),
        hodge_config.get("f_obs", config.get("f_obs", [1.0, 0.25, 0.75])),
        tol=hodge_config.get("tol", 1e-9),
    )

    supra_config = dict(config.get("supra_diim") or {})
    layers = [
        _dense_matrix(supra_config.get("a_liq", a_matrix), "a_liq"),
        _dense_matrix(supra_config.get("a_orc", 0.8 * a_matrix), "a_orc"),
        _dense_matrix(supra_config.get("a_obj", 0.6 * a_matrix), "a_obj"),
    ]
    if any(layer.shape != (n, n) for layer in layers):
        raise ValueError("Supra-DIIM layers must match a_matrix")
    omega = _finite_float(supra_config.get("inter_layer_omega", 0.18), "inter_layer_omega")
    raw_operator = _supra_operator(layers, omega)
    max_column = float(np.max(np.sum(np.abs(raw_operator), axis=0)))
    rescaled = bool(max_column >= 0.92)
    scale = 0.88 / max_column if rescaled else 1.0
    effective_operator = raw_operator * scale
    rho_raw = _spectral_radius(raw_operator)
    rho_effective = _spectral_radius(effective_operator)
    shock = _finite_vector(
        supra_config.get("shock_u", np.concatenate([direct, 0.5 * direct, 0.25 * direct])),
        "shock_u",
        size=3 * n,
    )
    supra_result = solve_three_layer_supra_diim(
        layers[0], layers[1], layers[2], shock,
        inter_layer_omega=omega,
        resilience_k=supra_config.get("resilience_k", 0.45),
        lag_b_scale=supra_config.get("lag_b_scale", 0.12),
        c_max=supra_config.get("c_max", 1.0),
        steps=supra_config.get("steps", 24),
    )
    # PKG161-CODERABBIT-TRIAGE (spectral > 64): the shared solver contract
    # (nonlinear_graph_engine.solve_three_layer_supra_diim) reports the EXACT
    # spectral radius only for n <= 64; for n > 64 it reports the max
    # column-sum BOUND of the raw supra operator. Compare like with like
    # instead of matching a bound against the exact eigenvalue (which
    # falsely rejected valid systems such as 0.1 * eye(65)).
    expected_supra_rho = rho_effective if n <= 64 else max_column
    if not math.isclose(
        float(supra_result["spectral_radius_supra"]), expected_supra_rho,
        rel_tol=1e-10, abs_tol=1e-10,
    ):
        raise ValueError("Supra-DIIM effective spectral radius mismatch")
    supra = {
        "rho_supra": rho_effective,
        "rho_supra_raw": rho_raw,
        "rho_supra_effective": rho_effective,
        "rescaled": rescaled,
        "rescale_factor": scale,
        "lag_tau": 1,
        "lag_b_scale": _finite_float(supra_config.get("lag_b_scale", 0.12), "lag_b_scale"),
        "protocol_inoperability": supra_result["protocol_inoperability"],
        "supercritical_cascade": supra_result["supercritical_cascade"],
    }

    spa = structural_path_analysis(
        a_matrix,
        alpha=alpha,
        max_hops=int(config.get("spa_max_hops", 8)),
        max_paths=int(config.get("spa_max_paths", 200000)),
    )
    if not spa["guards"]["all_guards_passed"]:
        raise ValueError("SPA guards failed or path enumeration was truncated")
    bilevel = bilevel_stress_test_lp(
        a_matrix, costs, alpha=alpha, shock_budget=config.get("shock_budget", 1.0)
    )
    if not bilevel["certified_optimal"] or not bilevel["guards"]["all_guards_passed"]:
        raise ValueError("Bilevel-LP certificate failed")

    a_csr = SparseCsrMatrix.from_coo(
        (n, n),
        np.repeat(np.arange(n), n).tolist(),
        np.tile(np.arange(n), n).tolist(),
        a_matrix.ravel().tolist(),
    )
    leontief = solve_sparse_leontief_and_adjoint(
        a_csr, direct, costs, alpha=alpha, max_iters=400, tol=1e-9
    )

    en_config = dict(config.get("eisenberg_noe") or {})
    default_pi = np.array([[0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [0.5, 0.0, 0.0]])
    pi = _dense_matrix(en_config.get("relative_liabilities_pi", default_pi), "relative_liabilities_pi")
    en_n = pi.shape[0]
    external = _finite_vector(en_config.get("external_assets_e", [10.0, 20.0, 30.0]), "external_assets_e", size=en_n)
    obligations = _finite_vector(en_config.get("total_obligations_p_bar", [120.0] * en_n), "total_obligations_p_bar", size=en_n)
    if np.any(pi < 0.0) or np.any(external < 0.0) or np.any(obligations < 0.0):
        raise ValueError("Eisenberg-Noe inputs must be non-negative")
    if np.any(np.sum(pi, axis=1) > 1.0 + 1e-9):
        raise ValueError("Eisenberg-Noe relative liability rows must not exceed 1")
    rho_en = _spectral_radius(pi)
    en_result = solve_eisenberg_noe_clearing(
        pi, external, obligations,
        max_iters=int(en_config.get("max_iters", 200)),
        tol=float(en_config.get("tol", 1e-10)),
    )
    if not en_result["converged"]:
        raise ValueError("Eisenberg-Noe did not converge")
    clearing = np.asarray(en_result["clearing_vector_p"], dtype=np.float64)
    en_fixed_point = np.minimum(obligations, np.maximum(0.0, external + pi.T @ clearing))
    en_residual = float(np.max(np.abs(clearing - en_fixed_point)))
    if en_residual > 1e-8 * max(1.0, float(np.max(obligations))):
        raise ValueError("Eisenberg-Noe fixed-point residual exceeds tolerance")
    eisenberg_noe = {
        "rho_en": rho_en,
        "converged": True,
        "iterations": en_result["iterations"],
        "clearing_vector_p": clearing,
        "total_deficit": en_result["total_deficit"],
        "fixed_point_residual_linf": en_residual,
    }

    woodbury_config = dict(config.get("woodbury") or {})
    woodbury_rhs = _finite_vector(woodbury_config.get("rhs_d", direct), "woodbury rhs_d", size=n)
    if np.any(woodbury_rhs < 0.0):
        raise ValueError("woodbury rhs_d must be non-negative")
    if not np.array_equal(woodbury_rhs, direct):
        x_previous = solve_sparse_leontief_and_adjoint(
            a_csr, woodbury_rhs, costs, alpha=alpha, max_iters=400, tol=1e-9
        )["total_effort"]
    else:
        x_previous = leontief["total_effort"]
    u_col = _finite_vector(woodbury_config.get("u_col", np.full(n, 0.01)), "u_col", size=n)
    v_row = _finite_vector(woodbury_config.get("v_row", np.full(n, 0.02)), "v_row", size=n)
    woodbury_result = sherman_morrison_woodbury_update(
        a_csr, x_previous, u_col, v_row,
        alpha=alpha,
        rhs_d=woodbury_rhs,
        update_count=int(woodbury_config.get("update_count", 1)),
        max_rank1_updates=int(woodbury_config.get("max_rank1_updates", 16)),
        auto_fallback=bool(woodbury_config.get("auto_fallback", False)),
    )
    woodbury_denominator = _finite_float(woodbury_result["woodbury_denom"], "woodbury_denom")
    woodbury_residual = _finite_float(woodbury_result["residual_rel_linf"], "woodbury residual_rel_linf")
    if abs(woodbury_denominator) < 1e-6:
        raise ValueError("Woodbury rank-1 denominator is numerically zero")
    if not woodbury_result["guard_4_passed"] or woodbury_residual > 1e-9:
        raise ValueError("Woodbury residual guard failed")
    woodbury = {
        "woodbury_denom": woodbury_denominator,
        "residual_rel_linf": woodbury_residual,
        "guard_4_passed": True,
        "x_updated": woodbury_result["x_updated"],
    }

    max_plus_config = dict(config.get("max_plus") or {})
    max_plus_result = solve_sparse_max_plus_tropical(
        max_plus_config.get("weights_matrix", a_matrix),
        source_indices=max_plus_config.get("source_indices", [0]),
        max_hops=int(max_plus_config.get("max_hops", 4)),
        inputs_are_gains=bool(max_plus_config.get("inputs_are_gains", True)),
    )
    if not max_plus_result["all_edges_non_positive"]:
        raise ValueError("Max-Plus positive-edge guard failed")
    max_edge = float(max_plus_result["max_edge_log_weight"])
    max_plus = {
        "attenuated_gains": max_plus_result["attenuated_gains"],
        "max_edge_log_weight": max_edge if math.isfinite(max_edge) else None,
        "all_edges_non_positive": True,
        "hops_evaluated": max_plus_result["hops_evaluated"],
    }
    sink_config = dict(config.get("sink_barrier") or {})
    default_distances = np.arange(n, dtype=np.float64)
    default_mask = np.zeros(n, dtype=bool)
    if n > 1:
        default_distances[-1] = np.inf
        default_mask[-1] = True
    sink_distances = np.asarray(sink_config.get("sink_distances", default_distances), dtype=np.float64).ravel()
    structural_mask = np.asarray(sink_config.get("structural_targets_mask", default_mask), dtype=bool).ravel()
    adjoint = np.asarray(leontief["adjoint_sensitivity"], dtype=np.float64)
    sink_priors = apply_red_herring_sink_distance_barrier(
        sink_config.get("priors", adjoint),
        sink_distances,
        beta_sink=float(sink_config.get("beta_sink", 0.35)),
        structural_targets_mask=structural_mask,
        structural_retention_factor=float(sink_config.get("structural_retention_factor", 1.0)),
    )
    if not np.all(np.isfinite(sink_priors)) or np.any(sink_priors < 0.0):
        raise ValueError("Sink Barrier produced invalid priors")
    sink_barrier = {
        "priors": sink_priors,
        "structural_targets_retained": int(np.sum(structural_mask)),
    }

    hdc_config = dict(config.get("hdc") or {})
    query = encode_qfHRR_phase(
        hdc_config.get("query_features", direct), dim=64, seed=int(hdc_config.get("seed", 150))
    )
    secondary = encode_qfHRR_phase(
        hdc_config.get("secondary_features", costs), dim=64, seed=int(hdc_config.get("seed", 150))
    )
    bound = bind_qfHRR(query, secondary)
    recovered = unbind_qfHRR(bound, secondary)
    if not np.array_equal(recovered, query):
        raise ValueError("qFHRR bind/unbind round trip failed")
    threshold = calibrate_conformal_threshold(
        hdc_config.get("calibration_scores", [0.0, 0.05, 0.10, 0.15]),
        alpha=float(hdc_config.get("alpha", 0.25)),
    )
    classification = classify_with_conformal_abstention(
        query, np.stack([query, secondary]), ["primary", "secondary"], threshold
    )
    if classification["decision"] != "IN_DOMAIN":
        raise ValueError("ConformalHDC synthetic query unexpectedly abstained")
    hdc = {
        "bind_roundtrip_exact": True,
        "conformal_decision": classification["decision"],
        "conformal_label": classification["label"],
        "conformal_score": classification["score"],
        "conformal_threshold": threshold,
    }

    copula = compute_bivariate_copula_two_witness_posterior(**dict(config.get("copula") or {}))
    eckhardt_lee = compute_eckhardt_lee_ensemble_recall(
        **dict(config.get("eckhardt_lee") or {"recalls": [0.20, 0.25, 0.30], "rho": 0.10})
    )
    poisson_config = dict(config.get("poisson") or {})
    if not poisson_config:
        poisson_result = compute_inhomogeneous_poisson_rate(lambda t: 0.05 + 0.01 * t, 0.0, 10.0)
    else:
        intensity = poisson_config.get("intensity", poisson_config.get("rate", 0.05))
        start = poisson_config.get("t_start", 0.0)
        if "t_end" in poisson_config:
            poisson_result = compute_inhomogeneous_poisson_rate(
                intensity, start, poisson_config["t_end"],
                quadrature_order=poisson_config.get("quadrature_order", POISSON_GAUSS_LEGENDRE_POINTS),
            )
        else:
            poisson_result = compute_inhomogeneous_poisson_rate(
                intensity, poisson_config.get("duration", 10.0),
                quadrature_order=poisson_config.get("quadrature_order", POISSON_GAUSS_LEGENDRE_POINTS),
            )
    poisson = {
        "integrated_intensity": poisson_result["integrated_intensity"],
        "discovery_probability": poisson_result["discovery_probability"],
        "t_start": poisson_result["t_start"],
        "t_end": poisson_result["t_end"],
    }

    markov = _markov_cycle(dict(config.get("markov") or {}))

    hawkes_config = dict(config.get("hawkes") or {})
    hawkes_model = math_models.HawkesSelfExcitingProcess(
        mu=_finite_float(hawkes_config.get("mu", 0.1), "Hawkes mu"),
        alpha=_finite_float(hawkes_config.get("alpha", 0.8), "Hawkes alpha"),
        beta=_finite_float(hawkes_config.get("beta", 1.2), "Hawkes beta"),
    )
    if hawkes_model.mu < 0.0 or hawkes_model.alpha < 0.0 or hawkes_model.beta <= 0.0:
        raise ValueError("Hawkes requires mu, alpha >= 0 and beta > 0")
    branching_ratio = hawkes_model.alpha / hawkes_model.beta
    if not branching_ratio < 1.0:
        raise ValueError("Hawkes branching ratio must be < 1")
    event_times = [
        _finite_float(value, "Hawkes event time")
        for value in hawkes_config.get("event_times", [0.0, 0.5])
    ]
    hawkes_t = _finite_float(hawkes_config.get("t", 1.0), "Hawkes t")
    hawkes_intensity = _finite_float(hawkes_model.intensity(hawkes_t, event_times), "Hawkes intensity")
    if hawkes_intensity < 0.0:
        raise ValueError("Hawkes intensity must be non-negative")
    hawkes = {"branching_ratio": branching_ratio, "intensity": hawkes_intensity, "stable": True}

    ou_config = dict(config.get("ou") or {})
    ou_model = math_models.OrnsteinUhlenbeckDrift(
        theta=_finite_float(ou_config.get("theta", 0.15), "OU theta"),
        mu=_finite_float(ou_config.get("mu", 1.0), "OU mu"),
        sigma=_finite_float(ou_config.get("sigma", 0.05), "OU sigma"),
    )
    if ou_model.theta <= 0.0 or ou_model.sigma < 0.0:
        raise ValueError("OU requires theta > 0 and sigma >= 0")
    ou_lag = _finite_float(ou_config.get("time_lag_sec", 2.0), "OU time_lag_sec")
    if ou_lag < 0.0:
        raise ValueError("OU time_lag_sec must be non-negative")
    ou = {
        "theta": ou_model.theta,
        "max_stale_deviation": _finite_float(
            ou_model.max_stale_deviation(
                _finite_float(ou_config.get("x0", 1.0), "OU x0"), ou_lag
            ),
            "OU max_stale_deviation",
        ),
    }

    kelly_config = dict(config.get("kelly") or {})
    kelly_p = _probability(kelly_config.get("p", 0.60), "Kelly p")
    kelly_b = _finite_float(kelly_config.get("b", 2.0), "Kelly b")
    kelly_cap = _finite_float(kelly_config.get("fractional_cap", 0.5), "Kelly fractional_cap")
    if kelly_b <= 0.0 or not 0.0 < kelly_cap <= 1.0:
        raise ValueError("Kelly requires b > 0 and fractional_cap in (0, 1]")
    kelly = {
        "fraction": _finite_float(
            math_models.KellyCriterionAllocation.compute_optimal_fraction(kelly_p, kelly_b, kelly_cap),
            "Kelly fraction",
        ),
        "p": kelly_p,
        "b": kelly_b,
        "fractional_cap": kelly_cap,
    }

    bellman = _bounded_bellman(dict(config.get("bellman") or {}))

    hedge = FixedShareDiscountedHedgeCalibrator(channels=("copula", "ensemble", "poisson"))
    hedge_signals = [
        copula["gate_b_posterior"],
        eckhardt_lee["ensemble_recall"],
        poisson["discovery_probability"],
    ]
    hedge_updates = sorted(
        list(config.get("hedge_updates") or []),
        key=lambda case: (int(case["tick"]), int(case["label_time"])),
    )
    for case in hedge_updates:
        hedge.update(
            case["signals"], case["y"],
            label_time=case["label_time"], tick=case["tick"],
        )
    equal_forecast, adaptive_forecast, hedge_weights = hedge.predict(hedge_signals)
    hedge_result = {
        "signals": hedge_signals,
        "equal_forecast": equal_forecast,
        "adaptive_forecast": adaptive_forecast,
        "weights": hedge_weights,
        "updates_applied": hedge.updates_applied,
        "weight_floor": hedge.w_min,
    }

    # Construct and update the bandit only after every reward was proven finite.
    bandit = EventResetUcbBandit()
    package_digest = str(config.get("package_digest", ""))
    for index, node_id in enumerate(node_ids):
        bandit.register_arm(
            node_id, package_digest=package_digest, adjoint_leverage=float(adjoint[index])
        )
    reward_map: Dict[str, float] = {}
    if raw_rewards is not None:
        if isinstance(raw_rewards, Mapping):
            unknown = set(raw_rewards) - set(node_ids)
            if unknown:
                raise ValueError(f"bandit rewards reference unknown arms: {sorted(unknown)}")
            reward_map = {
                str(node_id): float(raw_rewards[node_id])
                for node_id in node_ids if node_id in raw_rewards
            }
        elif isinstance(raw_rewards, Sequence) and not isinstance(raw_rewards, (str, bytes)):
            if len(raw_rewards) != n:
                raise ValueError("bandit reward sequence must match node_ids")
            reward_map = {
                node_id: float(raw_rewards[index]) for index, node_id in enumerate(node_ids)
            }
        else:
            reward_map = {node_ids[0]: float(raw_rewards)}
    for node_id, reward in reward_map.items():
        bandit.record_grounded_step(node_id, reward)
    bandit_rows = []
    for node_id in node_ids:
        state = bandit.arms[node_id]
        cap = 0.20 / (1.0 + state.raw_pulls)
        expected_prior = compute_defensive_leontief_prior(state.e1_leontief_prior, state.raw_pulls)
        if state.e1_leontief_prior > cap + 1e-12 or not math.isclose(
            state.e1_leontief_prior, expected_prior, rel_tol=0.0, abs_tol=1e-12
        ):
            raise ValueError("EventResetUcbBandit E1 cap violated")
        bandit_rows.append({
            "arm_id": node_id,
            "raw_pulls": state.raw_pulls,
            "total_reward": state.total_reward,
            "e1_leontief_prior": state.e1_leontief_prior,
            "e1_cap": cap,
            "ucb_score": bandit.score_arm(node_id),
        })
    bandit_result = {
        "selected_arm": bandit.select_arm(),
        "arms": bandit_rows,
        "rewards_validated_before_bandit": True,
    }

    result = {
        "schema_version": "pkg150_unified_math_prob_v1",
        "status": "SUCCESS",
        "input_mode": config.get(
            "input_mode", "synthetic" if inputs is None and not overrides else "provided"
        ),
        "orientation": "A[target, source]",
        "hodge": hodge,
        "supra_diim": supra,
        "spa": spa,
        "bilevel_lp": bilevel,
        "leontief": leontief,
        "eisenberg_noe": eisenberg_noe,
        "woodbury": woodbury,
        "max_plus": max_plus,
        "sink_barrier": sink_barrier,
        "hdc": hdc,
        "copula": copula,
        "eckhardt_lee": eckhardt_lee,
        "poisson": poisson,
        "markov": markov,
        "hawkes": hawkes,
        "ou": ou,
        "kelly": kelly,
        "bellman": bellman,
        "fixed_share_hedge": hedge_result,
        "event_reset_ucb": bandit_result,
        "guards": {
            "hodge_missing_is_not_zero": hodge["status"] != "missing" or hodge["cycle_energy"] is None,
            "rho_names_separated": True,
            "all_numeric_guards_passed": True,
        },
    }
    return _json_safe(result)


_DEFECT_CLUSTER_FLAG_MATRIX: dict[str, dict[str, tuple[str, ...]]] = {
    "A": {"movy": ("--include-functions", "--privilege-functions"), "movy_test": ("--machine-output",), "parallax_ptb_synthesizer": (), "sui_prover": ("--functions", "--split-paths")},
    "B": {"movy": ("--include-functions", "--include-modules"), "movy_test": ("--only-init", "--object-mapping", "--machine-output"), "parallax_ptb_synthesizer": (), "sui_prover": ("--functions", "--explain")},
    "C": {"movy": ("--include-functions", "--typed-bug-abort"), "movy_test": ("--machine-output",), "parallax_ptb_synthesizer": ("flash_loan_sandwich",), "sui_prover": ("--functions", "--use_array_theory")},
    "D": {"movy": ("--privilege-functions", "--onchains", "--objects", "--histories"), "movy_test": ("--machine-output",), "parallax_ptb_synthesizer": ("pyth_hermes_4step_prefix",), "sui_prover": ("--functions", "--no-bv-int-encoding")},
    "E": {"movy": ("--include-functions", "--objects", "--typed-bug-abort"), "movy_test": ("--only-init", "--object-mapping", "--machine-output"), "parallax_ptb_synthesizer": ("flash_loan_sandwich",), "sui_prover": ("--functions", "--split-paths", "--explain")},
    "F": {"movy": ("--include-functions", "--onchains", "--objects", "--histories"), "movy_test": ("--machine-output",), "parallax_ptb_synthesizer": ("pyth_hermes_4step_prefix",), "sui_prover": ("--functions", "--use_array_theory", "--explain")},
    "W1": {"movy": ("--include-functions",), "movy_test": ("--machine-output",), "parallax_ptb_synthesizer": (), "sui_prover": ("--functions",)},
    "W2": {"movy": ("--privilege-functions",), "movy_test": ("--machine-output",), "parallax_ptb_synthesizer": (), "sui_prover": ("--split-paths",)},
    "W3": {"movy": ("--include-functions", "--typed-bug-abort"), "movy_test": ("--machine-output",), "parallax_ptb_synthesizer": ("flash_loan_sandwich",), "sui_prover": ("--explain",)},
    "W4": {"movy": ("--onchains", "--objects", "--histories"), "movy_test": ("--machine-output",), "parallax_ptb_synthesizer": ("pyth_hermes_4step_prefix",), "sui_prover": ("--use_array_theory",)},
    "W5": {"movy": ("--objects", "--include-modules"), "movy_test": ("--only-init", "--object-mapping", "--machine-output"), "parallax_ptb_synthesizer": (), "sui_prover": ("--no-bv-int-encoding",)},
    "W6": {"movy": ("--include-functions", "--include-modules"), "movy_test": ("--only-init", "--object-mapping", "--machine-output"), "parallax_ptb_synthesizer": (), "sui_prover": ("--functions", "--split-paths")},
    "W7": {"movy": ("--privilege-functions", "--typed-bug-abort"), "movy_test": ("--machine-output",), "parallax_ptb_synthesizer": ("flash_loan_sandwich",), "sui_prover": ("--functions", "--explain")},
    "W8": {"movy": ("--include-functions", "--onchains", "--objects"), "movy_test": ("--machine-output",), "parallax_ptb_synthesizer": ("pyth_hermes_4step_prefix",), "sui_prover": ("--functions", "--use_array_theory")},
    "W9": {"movy": ("--privilege-functions", "--objects"), "movy_test": ("--only-init", "--object-mapping", "--machine-output"), "parallax_ptb_synthesizer": (), "sui_prover": ("--functions", "--no-bv-int-encoding")},
    "W10": {"movy": ("--include-functions", "--onchains", "--objects", "--histories", "--typed-bug-abort"), "movy_test": ("--machine-output",), "parallax_ptb_synthesizer": ("pyth_hermes_4step_prefix", "flash_loan_sandwich"), "sui_prover": ("--functions", "--split-paths", "--explain")},
    "W11": {"movy": ("--include-functions", "--privilege-functions", "--include-packages"), "movy_test": ("--only-init", "--object-mapping", "--machine-output"), "parallax_ptb_synthesizer": (), "sui_prover": ("--functions", "--use_array_theory", "--no-bv-int-encoding")},
}


def defect_cluster_flag_profile(cluster_or_path: str) -> dict[str, Any]:
    """Return CLI-valid Movy flags plus separate test/PTB strategies for A..F or W1..W11.

    ``movy_flags`` is restricted to the fuzz/env CLI surface.  In particular,
    ``--object-mapping`` belongs only to ``movy test`` and the two Parallax PTB
    strategies are synthesizer inputs, not Movy CLI flags.  No executable
    PTB strategy contract currently exists for these tokens; they remain
    declarative hints rather than an implied replay/PTB execution.
    """
    raw = str(cluster_or_path).strip().upper().replace("\\", "/")
    token = raw.rsplit("/", 1)[-1]
    if token.startswith("W") and token[1:].isdigit() and 1 <= int(token[1:]) <= 11:
        key = f"W{int(token[1:])}"
    elif token and token[0] in "ABCDEF":
        key = token[0]
    else:
        raise ValueError(f"unsupported defect cluster: {cluster_or_path!r}")
    profile = _DEFECT_CLUSTER_FLAG_MATRIX[key]
    movy_flags = list(profile["movy"])
    movy_test_flags = list(profile["movy_test"])
    parallax_flags = list(profile["parallax_ptb_synthesizer"])
    sui_prover_flags = list(profile["sui_prover"])
    return {
        "cluster": key,
        "movy_flags": movy_flags,
        "movy_test_flags": movy_test_flags,
        "parallax_ptb_synthesizer_flags": parallax_flags,
        "parallax_ptb_synthesizer_status": "DECLARATIVE_ONLY_NO_EXECUTION_CONTRACT",
        "sui_prover_flags": sui_prover_flags,
        "flag_matrix": {
            "movy": list(movy_flags),
            "movy_test": list(movy_test_flags),
            "parallax_ptb_synthesizer": list(parallax_flags),
            "sui_prover": list(sui_prover_flags),
        },
        "source": "deterministic_defect_cluster_matrix_v2",
    }


def select_parallel_worker_arms_thompson(
    candidates: Sequence[Mapping[str, Any]], worker_count: int, rng_seed: int | None = None
) -> list[dict[str, Any]]:
    """Select unique arms: worker 0 UCB leader, other workers posterior samples."""
    if worker_count <= 0 or not candidates:
        return []
    rng = random.Random(rng_seed)
    normalized: list[dict[str, Any]] = []
    for index, raw in enumerate(candidates):
        arm_id = str(raw.get("arm_id") or raw.get("id") or raw.get("name") or raw.get("target") or f"arm_{index}")
        pulls = max(0, int(raw.get("pulls", raw.get("visits", 0)) or 0))
        mean = float(raw.get("mean", raw.get("score", 0.0)) or 0.0)
        alpha = max(1e-9, float(raw.get("alpha", 1.0 + max(0.0, mean))))
        beta = max(1e-9, float(raw.get("beta", 1.0)))
        std = max(0.0, float(raw.get("std", raw.get("sigma", 0.0)) or 0.0))
        normalized.append({"arm_id": arm_id, "pulls": pulls, "mean": mean, "alpha": alpha, "beta": beta, "std": std, "raw": raw})
    total_pulls = sum(item["pulls"] for item in normalized)
    for item in normalized:
        item["ucb_score"] = item["mean"] + 0.20 * math.sqrt(math.log(total_pulls + 1.0) / (item["pulls"] + 1.0))
    leader = max(normalized, key=lambda item: (item["ucb_score"], item["arm_id"]))
    selected: list[dict[str, Any]] = [{
        "worker_id": 0, "arm_id": leader["arm_id"], "mode": "event_reset_ucb",
        "score": leader["ucb_score"], "ucb_score": leader["ucb_score"], "sampled_score": None,
    }]
    used = {leader["arm_id"]}
    for worker_id in range(1, min(int(worker_count), len(normalized))):
        sampled = []
        for item in normalized:
            if item["arm_id"] in used:
                continue
            value = (
                rng.betavariate(item["alpha"], item["beta"])
                if item["std"] <= 0.0
                else rng.gauss(item["mean"], item["std"])
            )
            sampled.append((value, item))
        if not sampled:
            break
        value, chosen = max(sampled, key=lambda pair: (pair[0], pair[1]["ucb_score"], pair[1]["arm_id"]))
        used.add(chosen["arm_id"])
        selected.append({
            "worker_id": worker_id, "arm_id": chosen["arm_id"], "mode": "thompson_posterior_sample",
            "score": value, "ucb_score": chosen["ucb_score"], "sampled_score": value,
        })
    return selected


def resolve_thompson_worker_mode(
    state_path: Optional[Any] = None,
    *,
    env: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """PKG-161 Stage C: honest Thompson worker gate.

    `SHADOW_ENABLE_THOMPSON_WORKERS=1` activates posterior sampling ONLY
    when a valid persistent bandit state with at least one verified execution
    outcome (alpha + beta > 0 from real rewards) exists. In every other case
    the gate returns an explicit fail-closed/UCB-prior mode with the honest
    reason; no synthetic alpha/beta priors are ever fabricated here.
    """
    import os
    from pathlib import Path

    from .scheduler import (
        THOMPSON_WORKERS_ENV_FLAG,
        load_persistent_bandit_state,
        persistent_bandit_state_summary,
    )

    environ = os.environ if env is None else dict(env)
    flag = str(environ.get(THOMPSON_WORKERS_ENV_FLAG, "") or "").strip()
    if flag != "1":
        return {
            "mode": "ucb_prior_default",
            "thompson_workers_enabled": False,
            "reason": THOMPSON_WORKERS_ENV_FLAG + " not set to 1",
            "state_path": str(state_path) if state_path is not None else None,
        }
    if state_path is None:
        return {
            "mode": "fail_closed_ucb_prior",
            "thompson_workers_enabled": False,
            "reason": "no persistent bandit state path provided",
            "state_path": None,
        }
    try:
        payload = load_persistent_bandit_state(Path(state_path))
    except (OSError, ValueError) as exc:
        return {
            "mode": "fail_closed_ucb_prior",
            "thompson_workers_enabled": False,
            "reason": "invalid_persistent_bandit_state: " + str(exc),
            "state_path": str(state_path),
        }
    summary = persistent_bandit_state_summary(payload)
    if not summary["valid"]:
        return {
            "mode": "fail_closed_ucb_prior",
            "thompson_workers_enabled": False,
            "reason": summary["reason"],
            "state_path": str(state_path),
            "state_summary": summary,
        }
    return {
        "mode": "thompson_workers_enabled",
        "thompson_workers_enabled": True,
        "reason": "valid persistent state with verified-outcome posteriors",
        "state_path": str(state_path),
        "state_summary": summary,
    }


def select_persistent_worker_arms(
    bandit: Any,
    worker_count: int,
    *,
    rng_seed: Optional[int] = None,
    env: Optional[Mapping[str, str]] = None,
    state_path: Optional[Any] = None,
) -> Dict[str, Any]:
    """PKG-161 Stage C: gate-resolved parallel worker selection.

    Worker 0 always takes the deterministic Event-Reset UCB leader. The
    remaining workers sample Beta(alpha, beta) posteriors ONLY when the
    Thompson gate is enabled AND the arm's alpha/beta come from verified
    execution outcomes. When the gate is closed the remaining workers fall
    back honestly to the deterministic UCB ranking (no synthetic priors, no
    fabricated sampling); the returned reason states why.
    """
    from .scheduler import EventResetUcbBandit

    if bandit is not None and not isinstance(bandit, EventResetUcbBandit):
        raise ValueError("bandit must be an EventResetUcbBandit")
    resolved_state = state_path
    if resolved_state is None and getattr(bandit, "state_path", None) is not None:
        resolved_state = bandit.state_path
    gate = resolve_thompson_worker_mode(resolved_state, env=env)
    selection: List[Dict[str, Any]] = []
    if int(worker_count) <= 0 or not bandit.arms:
        return {"gate": gate, "selection": selection}

    if not gate["thompson_workers_enabled"]:
        fallback_mode = (
            "ucb_prior_fail_closed"
            if gate["mode"] == "fail_closed_ucb_prior"
            else "event_reset_ucb"
        )
        ranked = sorted(bandit.arms, key=lambda aid: (-bandit.score_arm(aid), aid))
        for worker_id, arm_id in enumerate(ranked[: int(worker_count)]):
            selection.append(
                {
                    "worker_id": worker_id,
                    "arm_id": arm_id,
                    "mode": fallback_mode,
                    "ucb_score": round(bandit.score_arm(arm_id), 6),
                    "sampled_score": None,
                }
            )
        return {"gate": gate, "selection": selection}

    # PKG161-CODERABBIT-TRIAGE (worker0 score_arm): worker 0 uses the REAL
    # Event-Reset UCB evaluation (bandit.score_arm) with the same tie rule as
    # the UCB path - preserving zero-pull priority, the configured exploration
    # factor and the bounded E1 prior - instead of a diverging substitute
    # formula that starved unvisited arms at worker_count == 1.
    candidates = bandit.export_thompson_candidates()
    arm_scores = {aid: bandit.score_arm(aid) for aid in bandit.arms}
    ranked_arms = sorted(bandit.arms, key=lambda aid: (-arm_scores[aid], aid))
    leader = ranked_arms[0]
    selection.append(
        {
            "worker_id": 0,
            "arm_id": leader,
            "mode": "event_reset_ucb",
            "ucb_score": round(arm_scores[leader], 6),
            "sampled_score": None,
        }
    )
    used = {leader}
    rng = random.Random(rng_seed)
    candidate_by_arm = {item["arm_id"]: item for item in candidates}
    # Only arms with STRICTLY POSITIVE alpha AND beta (verified real outcomes)
    # may be sampled; degenerate posteriors like (0, 1) / (1, 0) from a first
    # verified reward of exactly 0 or 1 would crash random.betavariate and
    # fall back deterministically instead (no synthetic execution counters).
    sampleable = [
        candidate_by_arm[aid]
        for aid in ranked_arms
        if aid not in used
        and candidate_by_arm[aid]["alpha"] > 0.0
        and candidate_by_arm[aid]["beta"] > 0.0
    ]
    for worker_id in range(1, min(int(worker_count), len(ranked_arms))):
        sampled = [(rng.betavariate(item["alpha"], item["beta"]), item) for item in sampleable]
        if sampled:
            value, chosen = max(
                sampled,
                key=lambda pair: (pair[0], arm_scores[pair[1]["arm_id"]], pair[1]["arm_id"]),
            )
            selection.append(
                {
                    "worker_id": worker_id,
                    "arm_id": chosen["arm_id"],
                    "mode": "thompson_posterior_sample",
                    "ucb_score": round(arm_scores[chosen["arm_id"]], 6),
                    "sampled_score": value,
                }
            )
            used.add(chosen["arm_id"])
            sampleable = [item for item in sampleable if item["arm_id"] != chosen["arm_id"]]
        else:
            # Deterministic UCB fallback for the remaining arms; a degenerate
            # posterior is labelled explicitly, never sampled.
            fallback_arm = next((aid for aid in ranked_arms if aid not in used), None)
            if fallback_arm is None:
                break
            fallback_item = candidate_by_arm[fallback_arm]
            selection.append(
                {
                    "worker_id": worker_id,
                    "arm_id": fallback_arm,
                    "mode": (
                        "ucb_prior_degenerate_posterior"
                        if fallback_item["alpha"] + fallback_item["beta"] > 0.0
                        else "ucb_prior_no_verified_posterior"
                    ),
                    "ucb_score": round(arm_scores[fallback_arm], 6),
                    "sampled_score": None,
                }
            )
            used.add(fallback_arm)
    return {"gate": gate, "selection": selection}


__all__ = [
    "COPULA_GAUSS_LEGENDRE_POINTS",
    "ECKHARDT_LEE_GAUSS_HERMITE_POINTS",
    "compute_bivariate_copula_two_witness_posterior",
    "compute_eckhardt_lee_ensemble_recall",
    "compute_hodge_1_flow_decomposition",
    "compute_inhomogeneous_poisson_rate",
    "run_unified_math_prob_cycle",
    "defect_cluster_flag_profile",
    "select_parallel_worker_arms_thompson",
    "resolve_thompson_worker_mode",
    "select_persistent_worker_arms",
]
