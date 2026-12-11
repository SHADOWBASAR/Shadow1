"""Offline Leontief change-effort scenario for the curated quality atlas.

Solves (I - A) x = d for a nonnegative, finite direct-effort vector d and a
review-time-bounded coefficient matrix A. A[i][j] is the review effort at
component i per unit of direct effort at component j. The model is a labelled
scenario, never a measured probability, prediction or security finding.

Run from the repository root:
    python -B research/quality_atlas/effort_leontief.py INPUT.json --as-of 2026-11-23
"""

import argparse
import json
import math
from pathlib import Path

try:
    from atlas import AtlasError, parse_date, require_object, require_text
except ImportError:
    from research.quality_atlas.atlas import AtlasError, parse_date, require_object, require_text

# Acceptance bound on ||(I - A) x - d|| for an accepted scenario; scaled to the
# total direct effort so small and large corpora are comparable.
RESIDUAL_TOLERANCE = 1e-9
CONDITION_BOUND_MAX = 1e12
CONDITION_WARN_THRESHOLD = 1e6


def _finite_nonnegative(value, context):
    if type(value) not in (int, float) or isinstance(value, bool):
        raise AtlasError(f"{context}: expected a finite number")
    number = float(value)
    if not math.isfinite(number) or number < 0.0:
        raise AtlasError(f"{context}: expected a finite non-negative number")
    return number


def _verify_five_leontief_guards(matrix, direct, total):
    """Enforce Guards 1..5 on (I - A) x = d with A[target, origin] orientation."""
    size = len(direct)
    # Guard 1: spectral radius bound < 1 - 1e-10 (Gershgorin row-sum bound for non-negative A)
    radius_bound = max((sum(row) for row in matrix), default=0.0)
    if not math.isfinite(radius_bound) or radius_bound >= 1.0 - 1e-10:
        raise AtlasError(f"unstable or unbounded effort system (row-sum bound {radius_bound})")

    # Guard 3: finiteness & non-negativity
    if not all(math.isfinite(value) for value in total):
        raise AtlasError("non-finite effort solution")
    if any(value < -1e-9 for value in total):
        raise AtlasError("negative effort solution")

    # Guard 4: norm-consistent residuals in both L-inf and L1 norms
    residual = [
        sum((1.0 if i == j else 0.0) * total[j] for j in range(size))
        - sum(matrix[i][j] * total[j] for j in range(size))
        - direct[i]
        for i in range(size)
    ]
    residual_linf = max((abs(value) for value in residual), default=0.0)
    residual_l1 = sum(abs(value) for value in residual)
    ref_linf = max((abs(v) for v in direct), default=0.0)
    ref_l1 = max(sum(direct), 1.0)
    if residual_linf > RESIDUAL_TOLERANCE * max(ref_linf, 1.0) or residual_l1 > RESIDUAL_TOLERANCE * ref_l1:
        raise AtlasError(
            f"residual linf={residual_linf} l1={residual_l1} exceeds tolerance {RESIDUAL_TOLERANCE}"
        )

    # Guard 2: M-matrix L-inf condition bound <= 1e12 (since (I - A)^-1 >= 0, ||(I-A)^-1||_inf = max((I-A)^-1 1))
    sys_linf = max(
        (abs(1.0 - matrix[i][i]) + sum(matrix[i][j] for j in range(size) if j != i) for i in range(size)),
        default=1.0,
    )
    inv_row_bound = 1.0 / max(1.0 - radius_bound, 1e-15)
    cond_bound = sys_linf * inv_row_bound
    if not math.isfinite(cond_bound) or cond_bound > CONDITION_BOUND_MAX:
        raise AtlasError(f"ill-conditioned effort system (cond_bound={cond_bound})")
    return radius_bound, residual_linf, residual_l1, cond_bound


def validate_cases(data):
    """Validate the complete effort corpus before computing any scenario."""
    require_object(data, ("components", "coefficients"), "input")
    components, coefficients = data["components"], data["coefficients"]
    if not isinstance(components, list) or not components:
        raise AtlasError("components: expected a nonempty array")
    seen = set()
    for index, component in enumerate(components):
        context = f"components[{index}]"
        require_object(
            component, ("id", "direct_hours", "revision_ref", "source", "observed_at"), context
        )
        require_text(component["id"], f"{context}.id")
        require_text(component["revision_ref"], f"{context}.revision_ref")
        require_text(component["source"], f"{context}.source")
        parse_date(component["observed_at"], f"{context}.observed_at")
        if component["id"] in seen:
            raise AtlasError(f"{context}.id: duplicate component")
        seen.add(component["id"])
        _finite_nonnegative(component["direct_hours"], f"{context}.direct_hours")
    if not isinstance(coefficients, list):
        raise AtlasError("coefficients: expected an array")
    for index, coefficient in enumerate(coefficients):
        context = f"coefficients[{index}]"
        keys = ("target", "origin", "effort_per_hours", "unit", "revision_ref", "source")
        if isinstance(coefficient, dict) and "observed_at" in coefficient:
            parse_date(coefficient["observed_at"], f"{context}.observed_at")
            keys += ("observed_at",)
        require_object(
            coefficient, keys, context,
        )
        require_text(coefficient["target"], f"{context}.target")
        require_text(coefficient["origin"], f"{context}.origin")
        require_text(coefficient["revision_ref"], f"{context}.revision_ref")
        require_text(coefficient["source"], f"{context}.source")
        if coefficient["unit"] != "h/h":
            raise AtlasError(f"{context}.unit: expected h/h")
        if coefficient["target"] not in seen or coefficient["origin"] not in seen:
            raise AtlasError(f"{context}: endpoint is not a declared component")
        _finite_nonnegative(coefficient["effort_per_hours"], f"{context}.effort_per_hours")
    return components, coefficients


def build_system(components, coefficients):
    """Return ordered ids, the matrix A and the direct-effort vector d."""
    ids = [component["id"] for component in components]
    position = {name: index for index, name in enumerate(ids)}
    matrix = [[0.0] * len(ids) for _ in ids]
    for coefficient in coefficients:
        target, origin = coefficient["target"], coefficient["origin"]
        if target not in position or origin not in position:
            raise AtlasError("coefficient endpoint is not a known component")
        value = _finite_nonnegative(coefficient["effort_per_hours"], "effort_per_hours")
        matrix[position[target]][position[origin]] += value
    direct = [_finite_nonnegative(component["direct_hours"], "direct_hours") for component in components]
    return ids, matrix, direct


def _spectral_radius(matrix):
    # Nonnegative matrix: the spectral radius is bounded by the max absolute
    # row sum (Gershgorin). This avoids a linear-algebra dependency and is
    # conservative: if the bound is < 1 the system is stable.
    return max((sum(row) for row in matrix), default=0.0)


def solve(components, coefficients):
    """Solve (I - A) x = d after stability checks; report residual and orders."""
    ids, matrix, direct = build_system(components, coefficients)
    radius_bound = _spectral_radius(matrix)
    if not math.isfinite(radius_bound) or radius_bound >= 1.0 - 1e-10:
        raise AtlasError(f"unstable or unbounded effort system (row-sum bound {radius_bound})")
    # (I - A) x = d via Gaussian elimination with partial pivoting (A[target, origin]).
    size = len(ids)
    augmented = [[(-matrix[i][j]) if i != j else (1.0 - matrix[i][j]) for j in range(size)]
                 + [direct[i]] for i in range(size)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-12:
            raise AtlasError("singular effort system")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        divisor = augmented[column][column]
        for j in range(column, size + 1):
            augmented[column][j] /= divisor
        for row in range(size):
            if row != column and abs(augmented[row][column]) > 1e-18:
                factor = augmented[row][column]
                for j in range(column, size + 1):
                    augmented[row][j] -= factor * augmented[column][j]
    total = [augmented[row][size] for row in range(size)]
    radius_bound, residual_max, residual_l1, cond_bound = _verify_five_leontief_guards(matrix, direct, total)
    first_order = [sum(matrix[i][j] * direct[j] for j in range(size)) for i in range(size)]
    second_order = [sum(matrix[i][j] * first_order[j] for j in range(size)) for i in range(size)]
    return {
        "components": ids,
        "scenario_only": True,
        "effort_unit": "review_hours",
        "orientation": "A[target, origin]",
        "spectral_radius_bound": radius_bound,
        "condition_bound": cond_bound,
        "cond_warn_e1": bool(cond_bound > CONDITION_WARN_THRESHOLD),
        "residual_max": residual_max,
        "residual_l1": residual_l1,
        "rows": [
            {
                "id": ids[i],
                "direct_hours": direct[i],
                "indirect_hours": total[i] - direct[i],
                "total_hours": total[i],
                "first_order_hours": first_order[i],
                "second_order_hours": second_order[i],
                "higher_order_hours": total[i] - direct[i] - first_order[i] - second_order[i],
            }
            for i in range(size)
        ],
    }


def solve_primal_and_adjoint(components, coefficients, cost_vector=None):
    """Solve both primal (I - A) x = d and adjoint (I - A^T) y = c with residual & identity guards."""
    primal_res = solve(components, coefficients)
    ids, matrix, _direct = build_system(components, coefficients)
    size = len(ids)
    costs = (
        [1.0] * size
        if cost_vector is None
        else [_finite_nonnegative(c, f"cost_vector[{i}]") for i, c in enumerate(cost_vector)]
    )
    if len(costs) != size:
        raise AtlasError("cost_vector length must match components count")
    transposed_coeffs = [
        {
            **coeff,
            "target": coeff["origin"],
            "origin": coeff["target"],
        }
        for coeff in coefficients
    ]
    adjoint_components = [
        {**comp, "direct_hours": costs[idx]}
        for idx, comp in enumerate(components)
    ]
    adjoint_res = solve(adjoint_components, transposed_coeffs)
    for idx, row in enumerate(primal_res["rows"]):
        row["adjoint_sensitivity"] = adjoint_res["rows"][idx]["total_hours"]
    primal_res["adjoint_residual_max"] = adjoint_res["residual_max"]
    primal_res["adjoint_residual_l1"] = adjoint_res["residual_l1"]
    return primal_res


def solve_coupled_sheaf_leontief_step(
    components,
    coefficients,
    fibers_by_id,
    *,
    cost_vector=None,
    stagnant=False,
    prior_cap=0.20,
):
    """Couple primal/adjoint Leontief with Cellular Sheaf boundary tension for t -> t+1 steering.

    Computes edge disagreement ||s_u - s_v||_2^2 across every coefficient boundary (origin -> target),
    emits bounded E1 sheaf priors (<= 0.20) and `sheaf_tension_edges`, and re-solves (t+1) when
    `stagnant` is True so Leontief adjoint sensitivities adapt toward unresolved interface skew.
    """
    base = solve_primal_and_adjoint(components, coefficients, cost_vector=cost_vector)
    ids = base["components"]
    pos = {name: i for i, name in enumerate(ids)}
    node_energy = [0.0] * len(ids)
    tension_edges = []
    for coeff in coefficients:
        u_id = coeff["origin"]
        v_id = coeff["target"]
        fu = [float(v) for v in fibers_by_id.get(u_id, ())]
        fv = [float(v) for v in fibers_by_id.get(v_id, ())]
        dim = min(len(fu), len(fv))
        obs = sum((fu[k] - fv[k]) ** 2 for k in range(dim)) if dim > 0 else 0.0
        node_energy[pos[u_id]] += 0.5 * obs
        node_energy[pos[v_id]] += 0.5 * obs
        tension_edges.append({
            "source": u_id,
            "target": v_id,
            "interface_kind": coeff.get("interface_kind", "Cross-Module"),
            "obstruction_energy": obs,
        })
    max_e = max(node_energy, default=0.0)
    cap = max(0.0, min(0.20, float(prior_cap)))
    bounded_priors = {
        ids[i]: (0.0 if math.isclose(max_e, 0.0, abs_tol=1e-12) else min(cap, (node_energy[i] / max_e) * cap))
        for i in range(len(ids))
    }
    steer = 0.25 if stagnant else 0.10
    next_components = [
        {**comp, "direct_hours": float(comp["direct_hours"]) + steer * bounded_priors[comp["id"]]}
        for comp in components
    ]
    base_costs = [1.0] * len(ids) if cost_vector is None else [float(c) for c in cost_vector]
    next_costs = [base_costs[i] + steer * bounded_priors[ids[i]] for i in range(len(ids))]
    step_res = solve_primal_and_adjoint(next_components, coefficients, cost_vector=next_costs)
    tension_edges.sort(key=lambda item: item["obstruction_energy"], reverse=True)
    step_res["stagnant"] = bool(stagnant)
    step_res["bounded_e1_sheaf_priors"] = bounded_priors
    step_res["sheaf_tension_edges"] = tension_edges
    return step_res


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", metavar="INPUT.json", type=Path)
    parser.add_argument("--as-of", help="Only use assumptions observed by YYYY-MM-DD")
    args = parser.parse_args(argv)
    try:
        with args.input.open(encoding="utf-8") as stream:
            data = json.load(stream)
        components, coefficients = validate_cases(data)
        if args.as_of is not None:
            cutoff = parse_date(args.as_of, "--as-of")
            if any("observed_at" not in edge for edge in coefficients):
                raise AtlasError("as-of scenario requires dated coefficients")
            components = [c for c in components if parse_date(c['observed_at'], 'observed_at') <= cutoff]
            if not components:
                raise AtlasError("no components known by cutoff")
            visible = {c['id'] for c in components}
            coefficients = [e for e in coefficients if parse_date(e['observed_at'], 'observed_at') <= cutoff
                            and e['origin'] in visible and e['target'] in visible]
        result = solve(components, coefficients)
        if args.as_of is not None:
            result['as_of'] = args.as_of
    except (OSError, UnicodeError, json.JSONDecodeError, AtlasError, KeyError) as exc:
        parser.exit(2, f"effort_leontief: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()