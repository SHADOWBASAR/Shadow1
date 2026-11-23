"""Leontief scenario checks: no graph store, cloud service or target execution."""

import math

import numpy as np
import pytest

from src.sui_audit_workflow.nonlinear_graph_engine import (
    NonlinearGraphEngine,
    analyze_synthetic_dependency_amplification,
)


def test_two_node_cycle_matches_exact_geometric_multiplier_and_bounded_walks():
    result = analyze_synthetic_dependency_amplification(
        [[0.0, 0.4], [0.2, 0.0]], ["source", "target"], max_hops=3
    )
    np.testing.assert_allclose(
        result["leontief_matrix"],
        [[1 / 0.92, 0.4 / 0.92], [0.2 / 0.92, 1 / 0.92]],
    )
    assert result["spectral_radius"] == pytest.approx(math.sqrt(0.08))
    assert len(result["paths"]) == 4
    assert all(2 <= len(row["nodes"]) - 1 <= 3 for row in result["paths"])
    assert all(row["weight"] > 0 for row in result["paths"])


@pytest.mark.parametrize("matrix", [
    [[1.0, 0], [0, 0]],
    [[0, -0.1], [0, 0]],
    [[0, float("nan")], [0, 0]],
    [[1e-15, 1], [0.999999999999, 0]],
])
def test_invalid_or_unstable_scenario_never_produces_multiplier(matrix):
    with pytest.raises(ValueError):
        analyze_synthetic_dependency_amplification(matrix, ["source", "target"])


def test_isolated_node_has_no_manufactured_contagion():
    engine = NonlinearGraphEngine()
    engine.edges.clear()
    result = engine.compute_leontief_contagion()
    np.testing.assert_allclose(result["leontief_matrix"], np.eye(len(engine.protocols)))
    exported = engine.export_nonlinear_metrics_for_target("Cetus")
    assert exported["status"] == "scenario_only"
    assert exported["leontief_impact"]["Scallop"] == pytest.approx(0.0)
