"""PKG-150 Track 2B synthetic contract tests; no project database is opened."""

from __future__ import annotations

import builtins
import json
import math
import re
import sqlite3
from pathlib import Path

import numpy as np
import pytest

import research.quality_atlas.release_learning as release_learning
import scripts.monitoring.shadow_prometheus_exporter as exporter
import scripts.ops.shadow_multi_graph_feedback_daemon as daemon
import src.sui_audit_workflow.unified_math_prob_core as core
from src.sui_audit_workflow.math_models import MarkovChainModel
from src.sui_audit_workflow.scheduler import compute_two_witness_posterior
from tests.test_pkg163_algebra_ac_live_wiring import _explicit_math_fixture


def _run_cycle(config=None):
    measured = _explicit_math_fixture()

    def merge_section(base, override):
        for key, value in override.items():
            if isinstance(value, dict) and isinstance(base.get(key), dict):
                merge_section(base[key], value)
            else:
                base[key] = value

    if config is not None:
        merge_section(measured, config)
    return core.run_unified_math_prob_cycle(measured)


def _sample(text: str, metric_name: str) -> str | None:
    match = re.search(rf"^{re.escape(metric_name)} ([^\s]+)$", text, re.MULTILINE)
    return match.group(1) if match else None


def test_hodge_reconstruction_orthogonality_divergence_and_energy() -> None:
    b1 = np.array([[-1.0, 0.0, -1.0], [1.0, -1.0, 0.0], [0.0, 1.0, 1.0]])
    observed = np.array([1.0, 0.25, 0.75])
    result = core.compute_hodge_1_flow_decomposition(b1, observed)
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
    assert result["energy_conservation_residual"] <= 1e-9
    assert result["cycle_energy"] > 0.0


def test_hodge_zero_energy_is_measured_zero_not_missing() -> None:
    result = core.compute_hodge_1_flow_decomposition(
        [[-1.0, 1.0], [1.0, -1.0]], [0.0, 0.0]
    )
    assert result["status"] == "measured_zero"
    assert result["reason"] == "zero_energy_measured"
    assert result["observed_energy"] == 0.0
    assert result["gradient_energy"] == 0.0
    assert result["cycle_energy"] == 0.0
    assert list(result["f_cycle"]) == [0.0, 0.0]


def test_copula_independence_matches_canonical_two_witness_posterior() -> None:
    result = core.compute_bivariate_copula_two_witness_posterior(rho_fpr=0.0)
    assert result["gate_b_posterior"] == pytest.approx(
        compute_two_witness_posterior(), rel=0.0, abs=1e-12
    )
    assert result["joint_fpr"] == pytest.approx(0.01)
    assert result["rho_fpr"] == 0.0


def test_copula_rho_fpr_discount_and_scipy_numpy_parity() -> None:
    independent = core.compute_bivariate_copula_two_witness_posterior(
        rho_fpr=0.0, use_scipy=False
    )
    numpy_result = core.compute_bivariate_copula_two_witness_posterior(
        rho_fpr=0.35, use_scipy=False
    )
    scipy_result = core.compute_bivariate_copula_two_witness_posterior(
        rho_fpr=0.35, use_scipy=True
    )
    assert numpy_result["solver"] == "numpy_gauss_legendre"
    assert numpy_result["quadrature_order"] == core.COPULA_GAUSS_LEGENDRE_POINTS
    assert numpy_result["joint_fpr"] > independent["joint_fpr"]
    assert numpy_result["gate_b_posterior"] < independent["gate_b_posterior"]
    assert numpy_result["rho_fpr"] == 0.35
    # The fixed 128-node fallback converges to SciPy; observed parity is ~5.4e-7.
    assert numpy_result["gate_b_posterior"] == pytest.approx(
        scipy_result["gate_b_posterior"], rel=0.0, abs=1e-6
    )
    assert "rho_supra" not in numpy_result and "rho_en" not in numpy_result


def test_copula_import_failure_uses_pure_numpy_fallback(monkeypatch) -> None:
    real_import = builtins.__import__

    def without_scipy(name, *args, **kwargs):
        if name.startswith("scipy"):
            raise ImportError("synthetic SciPy outage")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_scipy)
    fallback = core.compute_bivariate_copula_two_witness_posterior(
        rho_fpr=-0.2, use_scipy=True
    )
    assert fallback["solver"] == "numpy_gauss_legendre"
    assert 0.0 <= fallback["joint_fpr"] <= 0.1
    assert math.isfinite(fallback["gate_b_posterior"])


def test_copula_rejects_invalid_rho_fpr() -> None:
    with pytest.raises(ValueError, match="rho_fpr"):
        core.compute_bivariate_copula_two_witness_posterior(rho_fpr=1.01)


def test_eckhardt_lee_80_point_normalized_sqrt2_and_independent_limit() -> None:
    result = core.compute_eckhardt_lee_ensemble_recall(
        0.20, ensemble_size=3, rho=0.0
    )
    assert result["quadrature_order"] == 80
    assert result["quadrature_weight_sum"] == pytest.approx(1.0, abs=1e-12)
    assert result["sqrt_two_change_of_variables"] == pytest.approx(math.sqrt(2.0))
    assert result["ensemble_recall"] == pytest.approx(1.0 - 0.8**3, abs=2e-12)
    assert result["miss_probability"] == pytest.approx(0.8**3, abs=2e-12)


def test_eckhardt_lee_shared_latent_limit_and_input_validation() -> None:
    result = core.compute_eckhardt_lee_ensemble_recall([0.2, 0.4, 0.3], rho=1.0)
    assert result["ensemble_recall"] == pytest.approx(0.4)
    with pytest.raises(ValueError, match="recalls"):
        core.compute_eckhardt_lee_ensemble_recall([])


def test_inhomogeneous_poisson_integral_and_expm1_probability() -> None:
    constant = core.compute_inhomogeneous_poisson_rate(2.0, 3.0)
    assert constant["integrated_intensity"] == pytest.approx(6.0)
    assert constant["discovery_probability"] == pytest.approx(-math.expm1(-6.0))

    varying = core.compute_inhomogeneous_poisson_rate(lambda t: t, 0.0, 2.0)
    assert varying["integrated_intensity"] == pytest.approx(2.0)
    assert varying["discovery_probability"] == pytest.approx(-math.expm1(-2.0))

    tiny = core.compute_inhomogeneous_poisson_rate(1e-12, 1.0)
    assert tiny["discovery_probability"] > 0.0
    assert tiny["discovery_probability"] == pytest.approx(1e-12, rel=1e-12)


def test_inhomogeneous_poisson_rejects_negative_intensity() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        core.compute_inhomogeneous_poisson_rate(-0.1, 1.0)


def test_full_cycle_all_cross_operator_guards_and_json_finiteness() -> None:
    result = _run_cycle()
    assert result["status"] == "SUCCESS"
    assert result["input_mode"] == "provided"
    assert result["guards"]["all_numeric_guards_passed"] is True

    supra = result["supra_diim"]
    assert supra["rho_supra"] == supra["rho_supra_effective"]
    assert math.isfinite(supra["rho_supra_raw"])
    assert supra["rescaled"] is False
    assert result["eisenberg_noe"]["converged"] is True
    assert math.isfinite(result["eisenberg_noe"]["rho_en"])
    assert result["copula"]["rho_fpr"] is None
    assert result["copula"]["rho_fpr_known"] is False
    assert len({
        supra["rho_supra"],
        result["eisenberg_noe"]["rho_en"],
        result["copula"]["rho_fpr"],
    }) == 3

    assert result["spa"]["guards"]["all_guards_passed"] is True
    assert result["bilevel_lp"]["certified_optimal"] is True
    assert abs(result["woodbury"]["woodbury_denom"]) >= 1e-6
    assert result["woodbury"]["guard_4_passed"] is True
    assert result["woodbury"]["residual_rel_linf"] <= 1e-9
    assert result["max_plus"]["all_edges_non_positive"] is True
    assert result["hdc"]["bind_roundtrip_exact"] is True
    assert result["hdc"]["conformal_decision"] == "IN_DOMAIN"

    markov = result["markov"]
    assert markov["states"] == [f"S{index}" for index in range(9)]
    assert markov["row_stochastic"] is True
    assert all(value == pytest.approx(1.0, abs=1e-9) for value in markov["row_sums"])
    assert all(
        value == pytest.approx(1.0, abs=1e-8)
        for value in markov["absorption_row_sums"]
    )
    assert markov["absorption_probabilities_sum"] == pytest.approx(1.0)

    assert result["hawkes"]["branching_ratio"] < 1.0
    assert result["ou"]["theta"] > 0.0
    assert 0.0 <= result["kelly"]["fraction"] <= 1.0
    assert result["bellman"]["gamma"] < 1.0
    assert result["bellman"]["converged"] is True
    assert result["bellman"]["iterations"] <= result["bellman"]["max_iters"]
    assert sum(result["fixed_share_hedge"]["weights"]) == pytest.approx(1.0)
    assert all(
        arm["raw_pulls"] == 0 and arm["e1_leontief_prior"] <= arm["e1_cap"]
        for arm in result["event_reset_ucb"]["arms"]
    )
    json.dumps(result, allow_nan=False)


def test_supra_diim_exposes_raw_effective_radius_and_rescale_flag() -> None:
    high = np.full((3, 3), 0.5)
    result = _run_cycle({
        "supra_diim": {"a_liq": high, "a_orc": high, "a_obj": high}
    })
    supra = result["supra_diim"]
    assert supra["rescaled"] is True
    assert supra["rescale_factor"] < 1.0
    assert supra["rho_supra_raw"] > supra["rho_supra_effective"]
    assert supra["rho_supra"] == supra["rho_supra_effective"]


def test_eisenberg_noe_must_converge() -> None:
    with pytest.raises(ValueError, match="Eisenberg-Noe did not converge"):
        _run_cycle({
            "eisenberg_noe": {"max_iters": 1, "tol": 1e-15}
        })


def test_markov_rejects_non_row_stochastic_input() -> None:
    model = MarkovChainModel()
    transition = np.zeros((9, 9))
    transition[:7, :7] = model.Q
    transition[:7, 7:] = model.R
    transition[7, 7] = transition[8, 8] = 1.0
    transition[0, 1] = 0.9
    with pytest.raises(ValueError, match="row-stochastic"):
        _run_cycle({"markov": {"transition_matrix": transition}})


@pytest.mark.parametrize("section", ["hawkes", "ou", "bellman"])
def test_stochastic_and_dynamic_guards_fail_closed(section) -> None:
    if section == "hawkes":
        config = {"hawkes": {"alpha": 1.0, "beta": 1.0}}
        match = "branching ratio"
    elif section == "ou":
        config = {"ou": {"theta": 0.0}}
        match = "theta"
    else:
        config = {"bellman": {"gamma": 1.0}}
        match = "gamma"
    with pytest.raises(ValueError, match=match):
        _run_cycle(config)


def test_bellman_iteration_budget_is_enforced() -> None:
    with pytest.raises(ValueError, match="did not converge"):
        _run_cycle({
            "bellman": {"max_iters": 1, "theta_conv": 1e-15}
        })


@pytest.mark.parametrize("bad_reward", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_reward_is_rejected_before_bandit_construction(
    bad_reward, monkeypatch
) -> None:
    class ForbiddenBandit:
        def __init__(self):
            raise AssertionError("bandit must not be constructed for non-finite rewards")

    monkeypatch.setattr(core, "EventResetUcbBandit", ForbiddenBandit)
    with pytest.raises(ValueError, match="finite"):
        _run_cycle({"rewards": [0.1, bad_reward, 0.2]})


def test_grounded_rewards_preserve_event_reset_e1_cap() -> None:
    result = _run_cycle({"rewards": [0.5, 0.25, 0.0]})
    arms = result["event_reset_ucb"]["arms"]
    assert [arm["raw_pulls"] for arm in arms] == [1, 1, 1]
    assert [arm["total_reward"] for arm in arms] == [0.5, 0.25, 0.0]
    assert all(arm["e1_cap"] == pytest.approx(0.10) for arm in arms)
    assert all(arm["e1_leontief_prior"] <= arm["e1_cap"] for arm in arms)


def _write_previous_success(bus_path: Path) -> dict:
    return release_learning.write_leontief_ucb1_generation_bus(
        bus_path,
        status="SUCCESS",
        generation_id="a" * 64,
        reward_policy="zero",
        gamma=0.95,
        exploration_reserve_ratio=0.15,
        checkpoint_seq=150,
        primal_rel_l1=1e-12,
        primal_rel_linf=1e-12,
        adjoint_rel_l1=1e-12,
        adjoint_rel_linf=1e-12,
        receipts_verified=1,
        effect_sequences_differ=1,
        effect_improved_boosted_targets=1,
        effect_boosted_target_count=1,
        effect_mean_boosted_rank_delta=1.0,
        effect_exploitation_selections=1,
        effect_distinct_exploitation_targets=1,
        source_priors_sha256="b" * 64,
        source_edges_sha256="c" * 64,
        assignments=[{
            "rank": 1,
            "step": 1,
            "target_key": "synthetic::module::function",
            "is_exploration": 0,
            "channel": "exploitation",
        }],
        receipts=[{
            "reader_id": "pkg150-synthetic-reader",
            "total_steps": 1,
            "exploration_pulls": 0,
            "verified": 1,
        }],
    )


def test_numeric_prewriter_failure_publishes_newest_cr4_cr5_error(
    tmp_path: Path, monkeypatch
) -> None:
    memory_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    memory_dir.mkdir()
    ipc_dir.mkdir()
    monkeypatch.setenv("SHADOW_ALLOWED_LOCAL_ROOTS", str(tmp_path))
    monkeypatch.setenv("SHADOW_MEMORY_DIR", str(memory_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc_dir))
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(ipc_dir))
    bus_path = ipc_dir / "shadow_ipc_bus.sqlite3"
    success = _write_previous_success(bus_path)

    def fail_numeric_cycle(*args, **kwargs):
        raise ValueError("synthetic unified numeric failure")

    monkeypatch.setattr(daemon, "run_unified_math_prob_cycle", fail_numeric_cycle)
    result = daemon.run_feedback_cycle(memory_dir, ipc_dir)
    assert result["status"] == "ERROR"
    assert result["pre_writer_error"]["error_type"] == "ValueError"
    assert result["leontief_ucb1_writer"]["status"] == "ERROR"
    assert result["leontief_ucb1_writer"]["receipts"]["verified"] is False

    con = sqlite3.connect(str(bus_path))
    try:
        row = con.execute(
            "SELECT generation_id, write_seq, status, reward_policy, receipts_verified"
            " FROM leontief_ucb1_generation ORDER BY write_seq DESC LIMIT 1"
        ).fetchone()
        generation_id, write_seq, status, reward_policy, receipts_verified = row
        assert status == "ERROR"
        assert status != "NUMERIC_ERROR"
        assert write_seq > success["write_seq"]
        assert reward_policy == "zero"
        assert receipts_verified == 0
        assert con.execute(
            "SELECT COUNT(*) FROM leontief_ucb1_assignment WHERE generation_id = ?",
            (generation_id,),
        ).fetchone()[0] == 0
        assert con.execute(
            "SELECT COUNT(*) FROM leontief_ucb1_receipt WHERE generation_id = ?",
            (generation_id,),
        ).fetchone()[0] == 0
        generation_ddl = con.execute(
            "SELECT sql FROM sqlite_master WHERE name = 'leontief_ucb1_generation'"
        ).fetchone()[0]
        assert "CHECK(status IN ('SUCCESS','ERROR','SKIPPED_LIVE_INPUTS_MISSING'))" in generation_ddl
        assert "NUMERIC_ERROR" not in generation_ddl
        assert con.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    finally:
        con.close()

    assert result["generation_id"] == generation_id
    assert len({result["generation_id"], result["run_id"], result["content_digest"]}) == 3
    assert re.fullmatch(r"[0-9a-f]{64}", result["content_digest"])
    telemetry = json.loads((ipc_dir / "multi_graph_feedback_status.json").read_text("utf-8"))
    assert telemetry["status"] == "ERROR"
    assert telemetry["pre_writer_error"]["error_type"] == "ValueError"
    assert tuple(daemon._PKG148_BUS_DDL_MIRROR) == tuple(release_learning.LEONTIEF_UCB1_BUS_DDL)


def test_fmt_val_and_ladybug_emit_zero_nan_without_fabricated_zero() -> None:
    assert exporter.fmt_val(None) == ""
    assert exporter.fmt_val(float("nan")) == ""
    assert exporter.fmt_val(float("inf")) == ""
    assert exporter.fmt_val(0.0) == "0.0"

    values = {
        key: math.nan
        for key in (
            "edges", "cpg_ast_facts", "dual_graph_edges", "dual_graph_nodes",
            "stale_count", "l2_arrow_rows", "cpg_projection_rows", "dual_graph_stream_rows",
        )
    }
    values["nodes"] = 0.0
    lines = []
    exporter._append_lbug_metrics(lines, values)
    text = exporter._join_prometheus_lines(lines)
    assert _sample(text, "shadow_lbug_nodes") == "0.0"
    assert _sample(text, "shadow_lbug_nodes_present") == "1"
    assert _sample(text, "shadow_lbug_edges") is None
    assert _sample(text, "shadow_lbug_edges_present") == "0"
    assert _sample(text, "shadow_lbug_edges_status") == "0"
    assert not re.search(r"\s(?:NaN|[+-]?(?:Inf|Infinity))$", text, re.MULTILINE)


def test_feedback_status_reader_exposes_all_pkg150_metrics(tmp_path: Path) -> None:
    status_path = tmp_path / "multi_graph_feedback_status.json"
    payload = {
        "status": "OK",
        "generation_id": "generation-secret-not-a-label",
        "run_id": "run-secret-not-a-label",
        "unified_math_prob": {
            "hodge": {"cycle_energy": 0.125},
            "supra_diim": {"rho_supra": 0.5},
            "copula": {"gate_b_posterior": 0.94},
            "eckhardt_lee": {"ensemble_recall": 0.6},
            "poisson": {"discovery_probability": 0.4},
            "markov": {"absorption_p_s8": 0.07},
        },
        "ladybug_cpg_probe": {
            "counts": {"ast_nodes_total": 17, "cpg_edges_total": 23},
            "extensions": {
                "vector": "loaded", "fts": "loaded", "algo": "unavailable:test", "json": True,
            },
        },
    }
    status_path.write_text(json.dumps(payload), encoding="utf-8")
    snapshot = exporter.probe_multi_graph_feedback_metrics(status_path)
    assert snapshot["status"] == "ok"
    expected = {
        "shadow_math_hodge_cycle_energy": 0.125,
        "shadow_math_supra_diim_rho": 0.5,
        "shadow_math_copula_gate_b_posterior": 0.94,
        "shadow_math_eckhardt_lee_recall": 0.6,
        "shadow_math_poisson_discovery_prob": 0.4,
        "shadow_math_markov_absorption_p_s8": 0.07,
        "shadow_lbug_ast_nodes_total": 17.0,
        "shadow_lbug_cpg_edges_total": 23.0,
        "shadow_lbug_extensions_loaded": 3.0,
    }
    for metric_name, value in expected.items():
        assert snapshot["metrics"][metric_name]["value"] == value
        assert snapshot["metrics"][metric_name]["present"] == 1

    lines = []
    exporter._append_multi_graph_feedback_metrics(lines, status_path)
    text = exporter._join_prometheus_lines(lines)
    for metric_name, value in expected.items():
        assert _sample(text, metric_name) == str(value)
        assert _sample(text, f"{metric_name}_present") == "1"
        assert _sample(text, f"{metric_name}_status") == "1"
    assert "generation-secret-not-a-label" not in text
    assert "run-secret-not-a-label" not in text
    assert "generation_id=" not in text and "run_id=" not in text


def test_feedback_status_missing_invalid_and_measured_zero_semantics(tmp_path: Path) -> None:
    status_path = tmp_path / "multi_graph_feedback_status.json"
    status_path.write_text(json.dumps({
        "unified_math_prob": {
            "hodge": {"cycle_energy": None},
            "supra_diim": {"rho_supra": math.nan},
            "copula": {"gate_b_posterior": 0.0},
        }
    }), encoding="utf-8")
    lines = []
    exporter._append_multi_graph_feedback_metrics(lines, status_path)
    text = exporter._join_prometheus_lines(lines)

    assert _sample(text, "shadow_math_hodge_cycle_energy") is None
    assert _sample(text, "shadow_math_hodge_cycle_energy_present") == "0"
    assert _sample(text, "shadow_math_hodge_cycle_energy_status") == "0"
    assert _sample(text, "shadow_math_supra_diim_rho") is None
    assert _sample(text, "shadow_math_supra_diim_rho_present") == "0"
    assert _sample(text, "shadow_math_supra_diim_rho_status") == "2"
    assert _sample(text, "shadow_math_copula_gate_b_posterior") == "0.0"
    assert _sample(text, "shadow_math_copula_gate_b_posterior_present") == "1"
    assert _sample(text, "shadow_lbug_extensions_loaded") is None
    assert not re.search(r"\s(?:NaN|[+-]?(?:Inf|Infinity))$", text, re.MULTILINE)


def test_join_prometheus_lines_omits_imported_non_finite_samples() -> None:
    text = exporter._join_prometheus_lines([
        "shadow_measured_zero 0.0",
        "shadow_missing ",
        "shadow_nan NaN",
        "shadow_inf +Inf",
    ])
    assert text == "shadow_measured_zero 0.0"
