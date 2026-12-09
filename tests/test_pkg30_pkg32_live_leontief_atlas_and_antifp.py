"""PKG-30 & PKG-32 regression suite: Anti-FP tri-state/SHA-256, Sparse-Leontief, THF, 4-Maps & Fixed-Share Arrow export."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pyarrow.ipc as pa_ipc
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.sui_audit_workflow.anti_fp_gate import AntiFpGate
from src.sui_audit_workflow.cartography_and_4maps import (
    AccumulationSequenceMetrics,
    MathematicalCartographer,
    is_version_in_affected_interval,
    validate_atlas_identity_separation,
)
from src.sui_audit_workflow.defensive_math_and_antifp_guard import (
    AntiFalsePositiveAndDuplicateGate,
    FindingInputCandidate,
    GuardRejectionReason,
    NonVacuityStatus,
)
from src.sui_audit_workflow.memory_graph import (
    CogneePropertyGraph,
    ExtractedModuleGraph,
    MoveStructNode,
    SophiaEpisodicMemory,
)
from src.sui_audit_workflow.nonlinear_graph_engine import (
    CausalEdge,
    NonlinearGraphEngine,
    SparseCsrMatrix,
    compute_thf_hypergraph_projection,
    solve_sparse_leontief_and_adjoint,
)
from research.quality_atlas import five_conditions, release_learning


def test_atlas_batch_bench_import_fallback_matches_baseline():
    bench_path = REPO_ROOT / "research" / "atlas_batch_pilot" / "bench.py"
    spec = importlib.util.spec_from_file_location("atlas_batch_pilot_bench", bench_path)
    assert spec is not None and spec.loader is not None
    bench = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bench)

    public_cases = REPO_ROOT / "research" / "quality_atlas" / "public_cases.json"
    out_base = bench.baseline(public_cases, "sui-pr-27375", "2026-11-23", 2)
    out_opt = bench.optimized(public_cases, "sui-pr-27375", "2026-11-23", 2)
    assert bench.digest(out_base) == bench.digest(out_opt)


def test_tristate_non_vacuous_and_dual_solver_formula_sha256(monkeypatch):
    import src.sui_audit_workflow.defensive_math_and_antifp_guard as guard_mod

    # Missing or empty SMT is UNCHECKED (never True / CONFIRMED_NON_VACUOUS)
    assert AntiFalsePositiveAndDuplicateGate.check_not_vacuous(None) == NonVacuityStatus.UNCHECKED
    assert AntiFalsePositiveAndDuplicateGate.check_not_vacuous("   ") == NonVacuityStatus.UNCHECKED
    assert AntiFpGate.check_not_vacuous(None) == NonVacuityStatus.UNCHECKED

    # SAT -> CONFIRMED_NON_VACUOUS, UNSAT -> VACUOUS
    assert (
        AntiFalsePositiveAndDuplicateGate.check_not_vacuous("(assert (> x 10))")
        == NonVacuityStatus.CONFIRMED_NON_VACUOUS
    )
    assert (
        AntiFalsePositiveAndDuplicateGate.check_not_vacuous("(assert (> x 10))\n(assert (< x 5))")
        == NonVacuityStatus.VACUOUS
    )

    # Missing Z3 must never pass as CONFIRMED_NON_VACUOUS
    monkeypatch.setattr(guard_mod, "HAVE_Z3", False)
    assert (
        AntiFalsePositiveAndDuplicateGate.check_not_vacuous("(assert (> x 10))")
        == NonVacuityStatus.UNCHECKED
    )
    gate_no_z3 = AntiFalsePositiveAndDuplicateGate()
    sha = hashlib.sha256(b"(assert (> x 10))").hexdigest()
    verdict_no_z3 = gate_no_z3.evaluate_candidate(
        FindingInputCandidate(
            finding_id="NO-Z3",
            target_protocol="Cetus",
            target_module="cetus::pool",
            target_function="swap",
            defect_class="B1",
            root_cause_ast_sink="checked_shlw",
            package_norm="cetus",
            function_cfg_fingerprint="cfg1",
            primary_tool="z3",
            primary_solver_family="Z3",
            secondary_tool="cvc5",
            secondary_solver_family="cvc5",
            requires_spec_smt="(assert (> x 10))",
            primary_formula_sha256=sha,
            secondary_formula_sha256=sha,
            fork_reproducibility=1.0,
            delta_accum_net=500.0,
        )
    )
    assert verdict_no_z3.passed_all_guards is False
    assert verdict_no_z3.rejection_reason == GuardRejectionReason.VACUOUS_SPECIFICATION
    assert verdict_no_z3.non_vacuity_status == NonVacuityStatus.UNCHECKED.value

    # Restore Z3 and test dual-solver formula_sha256 mismatch vs match in both gates
    monkeypatch.setattr(guard_mod, "HAVE_Z3", True)
    afp = AntiFpGate()
    mismatch = afp.evaluate_candidate(
        {
            "finding_id": "F-SHA-MISMATCH",
            "target_function": "pool::swap",
            "root_cause_ast_sink": "pool::swap",
            "primary_solver_family": "Z3",
            "secondary_solver_family": "cvc5",
            "requires_spec_smt": "(assert (> x 10))",
            "primary_formula_sha256": sha,
            "secondary_formula_sha256": "0" * 64,
            "delta_accum_net": 500.0,
            "fork_reproducibility": 1.0,
        }
    )
    assert mismatch.passed is False
    assert mismatch.gate_stage_failed == "Gate_B"

    matched = afp.evaluate_candidate(
        {
            "finding_id": "F-SHA-MATCH",
            "target_function": "pool::swap",
            "root_cause_ast_sink": "pool::swap",
            "primary_solver_family": "Z3",
            "secondary_solver_family": "cvc5",
            "requires_spec_smt": "(assert (> x 10))",
            "primary_formula_sha256": sha,
            "secondary_formula_sha256": sha,
            "delta_accum_net": 500.0,
            "fork_reproducibility": 1.0,
            "concrete_witness": True,
        }
    )
    assert matched.passed is True
    assert matched.details["non_vacuity_status"] == NonVacuityStatus.CONFIRMED_NON_VACUOUS.value


def test_insolvency_cascade_key_safety_incremental_delta_and_truncation():
    engine = NonlinearGraphEngine()
    engine.edges = [
        CausalEdge("A", "B", "FLASH_LOAN", 1.0, 1.0),
        CausalEdge("A", "C", "FLASH_LOAN", 1.0, 1.0),
        CausalEdge("B", "C", "COLLATERAL_DEBT", 1.0, 1.0),
    ]
    engine.protocols = {"A", "B", "C"}

    # C is omitted from reserves -> KeyError-safe; C hit twice -> incremental delta-D (no double count!)
    # A: 100 - 200 = -100 (dD=100) -> propagates 100 to B and 100 to C
    # B: 50 - 100 = -50 (dD=50) -> propagates 50 to C (Wait: threshold > 50_000)
    report = engine.simulate_insolvency_propagation(
        shock_protocol="A",
        shock_magnitude_usd=200_000.0,
        solvency_reserves={"A": 100_000.0, "B": 40_000.0},
        max_steps=20,
    )
    # A: +100k; B: 40k - 100k = -60k (+60k); C (default 0): 0 - 100k = -100k (+100k), then -60k = -160k (+60k)
    # Total bad debt = 100k + 60k + 100k + 60k = 320k (vs 100k+60k+100k+160k=420k double-counted!)
    assert report.systemic_bad_debt_accumulated == pytest.approx(320_000.0)
    assert report.truncated is False

    # Truncated flag must trigger when max_steps caps remaining queue
    truncated_report = engine.simulate_insolvency_propagation(
        shock_protocol="A",
        shock_magnitude_usd=200_000.0,
        solvency_reserves={"A": 100_000.0, "B": 40_000.0},
        max_steps=2,
    )
    assert truncated_report.truncated is True

    # Default canonical reserves should not KeyError when Cetus overflows into Kriya
    default_report = NonlinearGraphEngine().simulate_insolvency_propagation(
        shock_protocol="Cetus",
        shock_magnitude_usd=35_000_000.0,
    )
    assert "Cetus" in default_report.protocols_insolvent


def test_sparse_leontief_adjoint_five_guards_and_thf_projection():
    # A[target, source] orientation: edge source=0 -> target=1 (0.4), source=1 -> target=2 (0.25)
    a_csr = SparseCsrMatrix.from_coo((3, 3), [1, 2], [0, 1], [0.4, 0.25])
    d = [10.0, 1.0, 0.0]
    c = [0.0, 0.0, 1.0]
    res = solve_sparse_leontief_and_adjoint(a_csr, d, c, alpha=1.0, max_iters=60)
    assert res["orientation"] == "A[target, source]"
    # x = [10, 1 + 0.4*10 = 5, 0.25*5 = 1.25]; y = [0.1, 0.25, 1.0]
    np.testing.assert_allclose(res["total_effort"], [10.0, 5.0, 1.25], rtol=1e-9, atol=1e-9)
    np.testing.assert_allclose(res["adjoint_sensitivity"], [0.1, 0.25, 1.0], rtol=1e-9, atol=1e-9)
    assert res["primal_rel_l1"] <= 1e-9
    assert res["primal_rel_linf"] <= 1e-9
    assert res["adjoint_rel_l1"] <= 1e-9
    assert res["adjoint_rel_linf"] <= 1e-9

    # K < 49 rejected fail-closed; rho >= 1 - 1e-10 rejected fail-closed
    with pytest.raises(ValueError, match="max_iters"):
        solve_sparse_leontief_and_adjoint(a_csr, d, c, max_iters=40)
    unstable = SparseCsrMatrix.from_coo((2, 2), [0, 1], [1, 0], [1.0, 1.0])
    with pytest.raises(ValueError, match="Guard 1"):
        solve_sparse_leontief_and_adjoint(unstable, [1.0, 1.0])

    # Larger N=100 system with rho=0.65 requires >= 48 Neumann steps (residual 0.65^49 = 6.80e-10 <= 1e-9)
    n = 100
    rows = [i for i in range(n)]
    cols = [(i + 1) % n for i in range(n)]
    a_cycle = SparseCsrMatrix.from_coo((n, n), rows, cols, [0.65] * n)
    solved_large = solve_sparse_leontief_and_adjoint(a_cycle, np.ones(n), np.ones(n), max_iters=100)
    assert solved_large["primal_iters"] == 48
    assert solved_large["primal_rel_l1"] <= 1e-9
    assert solved_large["primal_rel_linf"] <= 1e-9

    # THF 2-pass hypergraph projection: A_hyper >= 0, diag == 0, exact parity with dense formula
    # 4 vertices, 2 hyperedges: e0={0,1,2} (w=1.5), e1={1,2,3} (w=0.5)
    h_csr = SparseCsrMatrix.from_coo(
        (4, 2),
        [0, 1, 2, 1, 2, 3],
        [0, 0, 0, 1, 1, 1],
        [1.0, 1.0, 1.0, 1.0, 1.0, 1.0],
    )
    weights = np.array([1.5, 0.5])
    thf = compute_thf_hypergraph_projection(h_csr, weights, alpha_proj=0.6)
    assert thf["diagonal_max_abs"] == pytest.approx(0.0, abs=1e-15)
    assert thf["min_entry"] >= 0.0
    assert thf["max_row_sum"] <= 0.6 + 1e-12

    h_dense = np.array([[1, 0], [1, 1], [1, 1], [0, 1]], dtype=float)
    d_e = np.diag(h_dense.sum(axis=0))
    d_v = np.diag(h_dense @ weights)
    m = h_dense @ np.diag(weights) @ np.linalg.inv(d_e) @ h_dense.T
    m_off = m - np.diag(np.diag(m))
    expected_a_hyper = 0.6 * np.linalg.inv(d_v) @ m_off
    np.testing.assert_allclose(thf["matrix"], expected_a_hyper, atol=1e-14)

    thf_solved = thf["projector"].solve_thf_leontief([1.0, 2.0, 0.5, 0.0])
    assert thf_solved["primal_rel_l1"] <= 1e-9
    assert thf_solved["primal_rel_linf"] <= 1e-9


def test_cartography_replay_receipt_word_boundary_and_identity_law(tmp_path):
    metrics = AccumulationSequenceMetrics(
        sequence_family="micro_drain",
        temporal_window="intra_ptb",
        runs=4,
        state_versions=("v1",),
        cumulative_value_delta=500.0,
        cumulative_reserve_delta=-500.0,
        cumulative_share_drift=0.1,
        cumulative_debt_drift=0.0,
        oracle_age_and_deviation=0.0,
        rounding_remainder_sum=2,
        unique_state_transitions=3,
        version_mix=("v1",),
        cross_protocol_path_count=1,
        reproducibility_score=0.9,
    )
    # Without verified replay receipt, reproduced_on_fork=True must fail closed to False
    pkt_unverified = metrics.to_argon_evidence_packet("DRIFT", reproduced_on_fork=True)
    assert pkt_unverified["reproduced_on_fork"] is False
    assert pkt_unverified["replay_receipt_verified"] is False

    pkt_verified = metrics.to_argon_evidence_packet(
        "DRIFT",
        reproduced_on_fork=True,
        replay_receipt={
            "receipt_sha256": "a" * 64,
            "checkpoint": 341905794,
            "verified": True,
            "patched_control_passed": True,
        },
    )
    assert pkt_verified["reproduced_on_fork"] is True
    assert pkt_verified["replay_receipt_verified"] is True

    # Word-boundary matching: ScallopSpool must NOT match "pool" -> "Pool"
    mem = SophiaEpisodicMemory(str(tmp_path / "sophia.db"))
    try:
        graph = CogneePropertyGraph(mem)
        carto = MathematicalCartographer(mem, graph)
        mod = ExtractedModuleGraph(
            package_name="scallop_pkg",
            module_id="scallop::spool",
            file_path="sources/spool.move",
            file_sha256="d" * 64,
            structs=[
                MoveStructNode(
                    module_id="scallop::spool",
                    name="ScallopSpool",
                    abilities=("key", "store"),
                    fields=(("id", "UID"), ("version", "u64")),
                    classification="shared_or_owned_object",
                    line_start=1,
                    line_end=10,
                    content_sha256="e" * 64,
                )
            ],
            functions=[],
        )
        digest = "b" * 64
        snap = carto.build_four_maps(
            [mod],
            doc_package_key="scallop-protocol",
            move_package_digest=digest,
            documents_edges=[
                {
                    "edge_type": "DOCUMENTS",
                    "doc_package_key": "scallop-protocol",
                    "move_package_digest": digest,
                }
            ],
            package_version="1.2.0",
            version_records=[{"first_affected": "1.0.0", "first_fixed": "1.5.0"}],
        )
        labels = [e["label"] for e in snap.economic_map["navi_and_defi_entities"]]
        assert labels == ["ScallopSpool"]
        assert snap.program_map["identity_spine"]["documents_edge_verified"] is True
        assert snap.program_map["version_interval_match"]["version_affected"] is True
    finally:
        mem.close()

    # Identity law & half-open interval checks
    with pytest.raises(ValueError, match="DOCUMENTS"):
        validate_atlas_identity_separation("scallop-protocol", "b" * 64, documents_edges=[])
    assert is_version_in_affected_interval("1.0.0", "1.0.0", "1.5.0") is True
    assert is_version_in_affected_interval("1.5.0", "1.0.0", "1.5.0") is False


def test_fixed_share_hedge_calibrator_and_atomic_arrow_export(tmp_path):
    # Strict anti-lookahead in FixedShareDiscountedHedgeCalibrator
    cal = release_learning.FixedShareDiscountedHedgeCalibrator()
    with pytest.raises(release_learning.InputError, match="lookahead"):
        cal.update([0.9, 0.1, 0.5], 1, label_time=5, tick=5)

    # Reproduces triad4 switch_short & switch_long regime-shift recovery
    short_res = release_learning.evaluate_fixed_share(
        five_conditions.cases_for(switch=True, delay=1)
    )
    long_res = release_learning.evaluate_fixed_share(
        five_conditions.cases_for(switch=True, delay=8)
    )
    assert short_res["brier_adaptive"] <= 0.13
    assert long_res["brier_adaptive"] <= 0.27
    assert min(short_res["final_weights"]) >= 0.05

    # Out-of-sample 30-run promotion gate
    ok_bad, _ = release_learning.passes_out_of_sample_promotion_gate(
        {"direct-only": [0.2] * 29, "1-hop": [0.2] * 29, "leontief-stage2": [0.1] * 29},
        candidate_channel="leontief-stage2",
    )
    assert ok_bad is False
    ok_good, _ = release_learning.passes_out_of_sample_promotion_gate(
        {"direct-only": [0.22] * 30, "1-hop": [0.20] * 30, "leontief-stage2": [0.15] * 30},
        candidate_channel="leontief-stage2",
    )
    assert ok_good is True

    # Atomic Arrow IPC v2 + JSON-compat export
    arrow_out = tmp_path / "leontief_atlas_priors.arrow"
    json_out = tmp_path / "leontief_atlas_priors.json"
    digest = "c" * 64
    receipt = release_learning.export_live_leontief_atlas_priors(
        [
            {
                "target_id": "cetus::pool::swap",
                "move_package_digest": digest,
                "doc_package_key": "cetus-clmm",
                "version_affected": True,
                "stage_tier": 2,
                "leontief_total_effort": 4.25,
                "adjoint_sensitivity": 1.75,
                "thf_cycle_score": 0.0,
                "e1_prior_raw": 0.99,  # must clamp to 0.20
                "spectral_radius_hat": 0.42,
                "kappa_cond": 3.5,
                "recommended_arm": "MovyFuzzer",
                "imported_at_unix": 1763980000,
                "describes_code_at_cp": 341905794,
                "modeled_effect_lag_ticks": 1,
                "scenario_only": True,
            }
        ],
        arrow_path=arrow_out,
        json_compat_path=json_out,
        metadata={"snapshot_sha256": "deadbeef", "checkpoint_seq": 341905794},
    )
    assert receipt["row_count"] == 1
    assert arrow_out.is_file() and json_out.is_file()
    with pa_ipc.open_file(arrow_out) as reader:
        tbl = reader.read_all()
        assert tbl.num_rows == 1
        assert tbl.schema.metadata[b"schema_version"] == b"1"
        assert tbl.column("e1_prior_raw").to_pylist() == [pytest.approx(0.20)]
        assert tbl.column("move_package_digest").to_pylist() == [digest]
    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert payload["priors"][0]["e1_prior_raw"] == pytest.approx(0.20)
    # Single encoder also produces wire-exact .sbf + 9 required columns + 3-timestamp metadata
    sbf_out = arrow_out.with_suffix(".sbf")
    assert sbf_out.is_file() and sbf_out.read_bytes()[:16] == b"SHADOW_SBF_V1\x00\x00\x00"
    required_9 = {
        "target_key", "protocol_slug", "module_fn", "primal_effort",
        "adjoint_leverage", "supra_diim_q", "max_plus_gain",
        "spectral_radius_hat", "kappa_cond",
    }
    assert required_9 <= set(tbl.column_names)
    assert {b"imported_at", b"describes_code_at", b"modeled_effect_lag"} <= set(tbl.schema.metadata.keys())

    # Fail-closed Guard 1 & Guard 2: missing spectral_radius_hat or kappa_cond must raise InputError (ValueError)
    base_prior = {
        "target_id": "cetus::pool::swap",
        "move_package_digest": digest,
        "doc_package_key": "cetus-clmm",
        "spectral_radius_hat": 0.42,
        "kappa_cond": 3.5,
    }
    for missing_key in ("spectral_radius_hat", "kappa_cond"):
        bad_row = dict(base_prior)
        bad_row.pop(missing_key)
        with pytest.raises(release_learning.InputError, match=missing_key):
            release_learning.export_live_leontief_atlas_priors(
                [bad_row],
                arrow_path=tmp_path / f"bad_{missing_key}.arrow",
            )


def test_leontief_separate_layer_scaling_and_eisenberg_smw_preservation(tmp_path: Path, monkeypatch):
    import edge_memory.sync_unified_multi_graph as smg
    import src.sui_audit_workflow.nonlinear_graph_engine as nge

    shm_dir = tmp_path / "shm"
    mem_dir = tmp_path / "mem"
    shm_dir.mkdir()
    mem_dir.mkdir()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(shm_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(shm_dir))

    # Persist 4 live findings on cetus_clmm (shock=1.0 -> p_bar=10.0, ext_assets=1.0 -> real EN deficit)
    # so Solver 4 (SMW) triggers alongside Solver 3 (Eisenberg-Noe) with non-zero deficit
    (mem_dir / "verified_findings_ledger.jsonl").write_text(
        "\n".join(
            json.dumps({"canonical_finding_key": f"f-live-{i}", "protocol": "cetus_clmm", "verdict": "E2_TECHNICAL"})
            for i in range(1, 5)
        ) + "\n",
        encoding="utf-8",
    )

    # Strong cyclic edges (max_col >= 0.85, rho_raw >= 0.95) with distinct ORACLE_FEED and OBJ_COLLATERAL edges
    nodes = [
        {"node_id": "cetus_n", "protocol_name": "cetus_clmm"},
        {"node_id": "navi_n", "protocol_name": "navi_prime"},
        {"node_id": "deep_n", "protocol_name": "deepbook_v3"},
    ]
    edges = [
        {"source_id": "cetus_n", "target_id": "navi_n", "edge_type": "ORACLE_FEED", "weight": 1.2},
        {"source_id": "navi_n", "target_id": "deep_n", "edge_type": "OBJ_COLLATERAL", "weight": 1.1},
        {"source_id": "deep_n", "target_id": "cetus_n", "edge_type": "LIQ_FLOW", "weight": 1.3},
    ]

    captured_layers = {}
    orig_supra = nge.solve_three_layer_supra_diim

    def spy_supra(m_liq, m_orc, m_obj, *args, **kwargs):
        captured_layers["m_liq"] = m_liq.copy()
        captured_layers["m_orc"] = m_orc.copy()
        captured_layers["m_obj"] = m_obj.copy()
        return orig_supra(m_liq, m_orc, m_obj, *args, **kwargs)

    monkeypatch.setattr(nge, "solve_three_layer_supra_diim", spy_supra)

    res = smg.recompute_leontief_priors_from_graph(mem_dir, nodes, edges)
    assert res["eisenberg_noe_triggered"] is True
    assert res["smw_applied"] is True
    assert res["eisenberg_deficit_total"] > 0.0

    # Separate scaling: m_orc and m_obj must NOT be overwritten with 0.5*m_liq and 0.25*m_liq
    assert not np.allclose(captured_layers["m_orc"], captured_layers["m_liq"] * 0.5)
    assert not np.allclose(captured_layers["m_obj"], captured_layers["m_liq"] * 0.25)
    assert float(np.max(np.sum(captured_layers["m_liq"], axis=0))) <= 0.85
    assert float(np.max(np.sum(captured_layers["m_orc"], axis=0))) <= 0.85
    assert float(np.max(np.sum(captured_layers["m_obj"], axis=0))) <= 0.85

    # Read eff_with_en BEFORE running the counterfactual (which overwrites the same json_path)
    eff_with_en = [r["stage_effort_x"] for r in json.loads(Path(res["json_path"]).read_text(encoding="utf-8"))["priors"]]

    # Eisenberg-Noe contribution must NOT be discarded by SMW step: compare with zero-deficit counterfactual
    orig_en = nge.solve_eisenberg_noe_clearing
    monkeypatch.setattr(
        nge,
        "solve_eisenberg_noe_clearing",
        lambda pi, ext, pbar: {
            **orig_en(pi, ext, pbar),
            "deficits": np.zeros_like(pbar),
            "total_deficit": 0.0,
        },
    )
    res_no_en = smg.recompute_leontief_priors_from_graph(mem_dir, nodes, edges)
    eff_no_en = [r["stage_effort_x"] for r in json.loads(Path(res_no_en["json_path"]).read_text(encoding="utf-8"))["priors"]]
    assert any(a > b for a, b in zip(eff_with_en, eff_no_en))


def test_cognee_source_scoped_pk_and_puma_deterministic_dispatch_id(tmp_path: Path):
    import sqlite3
    from edge_memory.cognee_ecl_pipeline import CogneeEclPipeline
    from edge_memory.puma_symbolic_engine import PumaSymbolicEngine

    # 1. Cognee: nodes with the same node_id from different sources must NOT overwrite each other
    db_path = tmp_path / "cognee_multi_source.db"
    src_a = tmp_path / "source_a.jsonl"
    src_b = tmp_path / "source_b.jsonl"
    src_a.write_text(json.dumps({"id": "shared-node-1", "origin": "alpha"}) + "\n", encoding="utf-8")
    src_b.write_text(json.dumps({"id": "shared-node-1", "origin": "beta"}) + "\n", encoding="utf-8")

    pipe = CogneeEclPipeline(storage_path=str(tmp_path / "cognee_feedback.json"))
    pipe.ingest_knowledge_jsonl(
        src_a,
        source_digest="digest-a",
        source_revision="rev-1",
        node_type="CodeKnowledgeNode",
        sqlite_db_path=db_path,
    )
    pipe.ingest_knowledge_jsonl(
        src_b,
        source_digest="digest-b",
        source_revision="rev-1",
        node_type="CodeKnowledgeNode",
        sqlite_db_path=db_path,
    )
    with sqlite3.connect(str(db_path)) as conn:
        rows = conn.execute(
            "SELECT source_digest, properties_json FROM cognee_knowledge_nodes WHERE node_id = 'shared-node-1' ORDER BY source_digest"
        ).fetchall()
    assert len(rows) == 2
    assert rows[0][0] == "digest-a" and '"alpha"' in rows[0][1]
    assert rows[1][0] == "digest-b" and '"beta"' in rows[1][1]

    # Legacy single-column PK migration preserves existing rows and supports multi-source inserts
    legacy_db = tmp_path / "legacy_cognee.db"
    with sqlite3.connect(str(legacy_db)) as conn:
        conn.execute(
            """CREATE TABLE cognee_knowledge_nodes (
                node_id TEXT PRIMARY KEY,
                node_type TEXT NOT NULL,
                properties_json TEXT NOT NULL,
                source_path TEXT NOT NULL,
                source_digest TEXT NOT NULL,
                source_revision TEXT NOT NULL,
                ingested_at REAL NOT NULL
            );"""
        )
        conn.execute(
            "INSERT INTO cognee_knowledge_nodes VALUES ('shared-node-1', 'CodeKnowledgeNode', '{\"origin\":\"legacy\"}', 'old.jsonl', 'digest-old', 'rev-0', 1.0);"
        )
        conn.commit()
    pipe.ingest_knowledge_jsonl(
        src_a,
        source_digest="digest-a",
        source_revision="rev-1",
        node_type="CodeKnowledgeNode",
        sqlite_db_path=legacy_db,
    )
    with sqlite3.connect(str(legacy_db)) as conn:
        legacy_rows = conn.execute("SELECT source_digest FROM cognee_knowledge_nodes ORDER BY source_digest").fetchall()
    assert legacy_rows == [("digest-a",), ("digest-old",)]

    # 2. PUMA: dispatches with identical counts but different content must produce distinct dispatch_ids
    metta_copy = tmp_path / "move_rules.metta"
    metta_copy.write_bytes((REPO_ROOT / "edge_memory" / "move_rules.metta").read_bytes())
    puma = PumaSymbolicEngine(metta_file_path=str(metta_copy))
    puma_db = tmp_path / "puma.db"
    r1 = puma.sanitize_multi_llm_context(
        {"target_slice_ast": "public fun swap() {}", "hypotheses": [{"id": "h1", "claim": "claim_one"}], "proven_facts": {"f1": "axiom_one"}},
        target_llm="gpt-6.2-astra",
        sqlite_db_path=puma_db,
        package_digest="pkg-1",
    )
    r2 = puma.sanitize_multi_llm_context(
        {"target_slice_ast": "public fun swap() {}", "hypotheses": [{"id": "h1", "claim": "claim_two"}], "proven_facts": {"f1": "axiom_two"}},
        target_llm="gpt-6.2-astra",
        sqlite_db_path=puma_db,
        package_digest="pkg-1",
    )
    assert r1["dispatch_id"] != r2["dispatch_id"]
    with sqlite3.connect(str(puma_db)) as conn:
        pkt_count = conn.execute("SELECT count(*) FROM puma_sanitized_dispatch_packets").fetchone()[0]
    assert pkt_count == 2


def test_openclaw_pilots_version_map_five_conditions_parity_and_presence(tmp_path, monkeypatch):
    from edge_memory.offline_timeseries_parity import compare_exports
    from edge_memory.sync_unified_multi_graph import recompute_leontief_priors_from_graph
    from research.telemetry_presence_check import presence
    from research.version_map_pilot import pilot as version_pilot

    # 1. version_map_pilot: half-open interval first_affected <= v < first_fixed vs versionsblind
    corpus = json.loads((REPO_ROOT / "research" / "version_map_pilot" / "cases.json").read_text(encoding="utf-8"))
    blind = version_pilot.evaluate(corpus["cases"], corpus["records"], aware=False)
    aware = version_pilot.evaluate(corpus["cases"], corpus["records"], aware=True)
    assert aware["precision"] >= blind["precision"]
    assert aware["counts"]["FP"] <= blind["counts"]["FP"]
    assert version_pilot.parse_version("1.2.0") < version_pilot.parse_version("1.5.0")

    # 2. five_conditions: all 5 factorial conditions pass; FixedShare beats baseline on switch_long
    fc_run = five_conditions.run()
    assert set(fc_run.keys()) == {"stable_short", "stable_long", "switch_short", "switch_long", "identical_signals"}
    base_switch_long = fc_run["switch_long"]["brier_adaptive"]
    fs_switch_long = release_learning.evaluate_fixed_share(
        five_conditions.cases_for(switch=True, delay=8)
    )["brier_adaptive"]
    assert fs_switch_long < base_switch_long

    # 3. offline_timeseries_parity + telemetry_presence_check on recompute_leontief_priors_from_graph output
    shm_dir = tmp_path / "shm"
    shm_dir.mkdir()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(shm_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(shm_dir))
    status = recompute_leontief_priors_from_graph(tmp_path / "mem", [], [])

    pres = presence.report(
        status,
        fields=["priors_count", "persisted_findings_fed_back", "nonexistent_counter"],
        flag_paths=["eisenberg_noe_triggered", "smw_applied"],
    )
    assert pres["fields"]["priors_count"] == {"state": "measured_positive", "count": 17}
    assert pres["fields"]["persisted_findings_fed_back"] == {"state": "measured_zero", "count": 0}
    assert pres["fields"]["nonexistent_counter"] == {"state": "missing"}
    assert pres["flag_paths"]["eisenberg_noe_triggered"] == {"state": "false"}

    ts_rows = [
        {"id": r["doc_package_key"], "revision": str(r["checkpoint_seq"]), "timestamp": r["imported_at"], "value": r["bounded_e1_prior"]}
        for r in json.loads(Path(status["json_path"]).read_text(encoding="utf-8"))["priors"]
    ]
    left = tmp_path / "left.jsonl"
    right = tmp_path / "right.jsonl"
    left.write_text("".join(json.dumps(x) + "\n" for x in ts_rows), encoding="utf-8")
    right.write_text("".join(json.dumps(x) + "\n" for x in reversed(ts_rows)), encoding="utf-8")
    parity = compare_exports(left, right)
    assert parity.equal and parity.matched == 17
