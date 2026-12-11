# -*- coding: utf-8 -*-
"""Verification suite for Track D: Anti-FP Gate E2/E3 Decoupling,

Non-Monetary Cascades, Quality Atlas Hedge Feedback, and ADK Wiring.
"""

import math
from pathlib import Path
from typing import Any, Dict
import numpy as np
import pytest

from research.quality_atlas.atlas import ingest_controller_feedback as ingest_atlas_feedback, validate as validate_atlas
from research.quality_atlas.release_learning import (
    CHANNELS,
    CANONICAL_FRAMEWORK_PAIRINGS,
    CYBER_DOMAIN_SOURCE_FILENAMES,
    FixedShareDiscountedHedgeCalibrator,
    InputError,
    ingest_controller_feedback,
    load_canonical_defect_taxonomy_and_cyber_sources,
    project_quality_atlas_and_evidence_cube,
    synthesize_30_class_leontief_ucb1_priors,
    write_canonical_leontief_sbf_and_arrow,
)
from scripts.ops.shadow_overwatch_status import collect_offline_ci_report, render_markdown_summary
from src.sui_audit_workflow.adk_canonical_pipeline import CanonicalAdkPipeline
from src.sui_audit_workflow.anti_fp_gate import AntiFpEvaluationResult, AntiFpGate
from src.sui_audit_workflow.defensive_math_and_antifp_guard import NonVacuityStatus
from src.sui_audit_workflow.nonlinear_graph_engine import (
    CausalEdge,
    NonlinearGraphEngine,
    apply_red_herring_sink_distance_barrier,
    load_canonical_defect_taxonomy_and_cyber_sources as nlg_load_tax,
    project_quality_atlas_and_evidence_cube as nlg_project_atlas,
    synthesize_30_class_leontief_ucb1_priors as nlg_synth_priors,
)


def _make_candidate(
    *,
    finding_id: str = "FINDING-TECH-001",
    delta_accum_net: float = 0.0,
    primary_solver: str = "Z3",
    secondary_solver: str = "CVC5",
    entry_abort_rate: float = 0.0,
    fork_reproducibility: float = 1.0,
    concrete_witness: bool = True,
    targeted_defect_abort: bool = False,
    is_timeout: bool = False,
    is_error: bool = False,
    has_admin_cap: bool = False,
    status: str = "OK",
) -> Dict[str, Any]:
    return {
        "finding_id": finding_id,
        "package_norm": "0x2::navi",
        "target_module": "lending",
        "target_function": "deposit_collateral",
        "defect_class": "OracleDesync",
        "root_cause_ast_sink": "flash_loan_unbalanced",
        "oracle_triggered": "OracleDesyncOracle",
        "pc": 42,
        "delta_accum_net": delta_accum_net,
        "entry_abort_rate": entry_abort_rate,
        "vacuous_requires": False,
        "non_vacuous_state": NonVacuityStatus.CONFIRMED_NON_VACUOUS.value,
        "has_admin_cap_guard": has_admin_cap,
        "primary_solver_family": primary_solver,
        "secondary_solver_family": secondary_solver,
        "formula_sha256": "aabbccddeeff00112233445566778899aabbccddeeff00112233445566778899",
        "primary_formula_sha256": "aabbccddeeff00112233445566778899aabbccddeeff00112233445566778899",
        "secondary_formula_sha256": "aabbccddeeff00112233445566778899aabbccddeeff00112233445566778899",
        "compiler_supported": True,
        "fork_reproducibility": fork_reproducibility,
        "concrete_witness": concrete_witness,
        "targeted_defect_abort": targeted_defect_abort,
        "is_timeout": is_timeout,
        "is_error": is_error,
        "status": status,
        "patched_control_passed": True,
        "patched_control": "ZERO_LOSS_PASS",
        "require_patched_control": True,
    }


class TestAntiFpGateE2TechDecoupling:
    """Tests decoupling of E2 technical verification from E3 bounty eligibility."""

    def test_e2_technical_zero_day_sub_threshold_passes_with_high_bounty_score(self):
        gate = AntiFpGate()
        cand = _make_candidate(
            finding_id="E2-ZERO-DAY-01",
            delta_accum_net=0.0,  # Purely technical zero-day ($0 cash delta)
            entry_abort_rate=0.0,
            fork_reproducibility=1.0,
            concrete_witness=True,
        )
        res = gate.evaluate_candidate(cand)

        # Must pass E2 technical verification
        assert res.passed is True
        assert res.is_true_positive is True
        assert res.gate_stage_failed is None
        assert res.details["e2_technical_verified"] is True
        assert res.details["e3_bounty_eligible"] is False
        assert res.details["economic_tier"] == "E2_TECHNICAL_WITNESS_SUB_THRESHOLD"

        # Bounty score must NOT be capped at 0.80 (< 0.85); technical impact grants >= 0.85
        assert res.bounty_score >= 0.85

        # Verified E2 technical finding receives full positive UCB1 reward >= 0.85
        assert res.reward >= 0.85
        assert "net_extraction_usd" in res.details
        assert res.details["net_extraction_usd"] == 0.0
        assert res.should_record_pull is True

        # Dedup hash must be registered in seen_dedup_hashes for ALL verified E2 findings
        assert res.dedup_hash in gate.base_gate.seen_dedup_hashes

        # Re-evaluating the same candidate must now fail as duplicate (Gate D)
        res_dup = gate.evaluate_candidate(cand)
        assert res_dup.passed is False
        assert res_dup.is_true_positive is False
        assert res_dup.gate_stage_failed == "Gate_D"
        assert any("Duplicate finding detected" in r for r in res_dup.rejection_reasons)

    def test_e3_bounty_eligible_candidate_receives_high_reward(self):
        gate = AntiFpGate()
        cand = _make_candidate(
            finding_id="E3-BOUNTY-01",
            delta_accum_net=500_000.0,  # Large economic profit
        )
        res = gate.evaluate_candidate(cand)

        assert res.passed is True
        assert res.is_true_positive is True
        assert res.gate_stage_failed is None
        assert res.details["e2_technical_verified"] is True
        assert res.details["e3_bounty_eligible"] is True
        assert res.details["economic_tier"] == "E3_BOUNTY_ELIGIBLE"
        assert res.reward >= 0.85
        assert "net_extraction_usd" in res.details
        assert res.details["net_extraction_usd"] == 500_000.0
        assert res.should_record_pull is True
        assert res.dedup_hash in gate.base_gate.seen_dedup_hashes

    def test_targeted_defect_abort_bypasses_high_entry_abort_rate_gate_c(self):
        gate = AntiFpGate()

        # Without targeted defect abort, abort_rate >= 0.50 fails Gate C
        cand_unreachable = _make_candidate(
            finding_id="UNREACHABLE-SETUP",
            entry_abort_rate=0.80,
            targeted_defect_abort=False,
        )
        res_unr = gate.evaluate_candidate(cand_unreachable)
        assert res_unr.passed is False
        assert res_unr.gate_stage_failed == "Gate_C"
        assert any("Unreachable on-chain state" in r for r in res_unr.rejection_reasons)

        # With targeted_defect_abort=True, Gate C abort check is bypassed
        cand_targeted = _make_candidate(
            finding_id="TARGETED-ABORT-DEFECT",
            entry_abort_rate=0.80,
            targeted_defect_abort=True,
            fork_reproducibility=1.0,
            concrete_witness=True,
        )
        res_tgt = gate.evaluate_candidate(cand_targeted)
        assert res_tgt.passed is True
        assert res_tgt.is_true_positive is True
        assert res_tgt.gate_stage_failed is None
        assert res_tgt.bounty_score >= 0.85
        assert res_tgt.reward >= 0.85
        assert "net_extraction_usd" in res_tgt.details

    def test_e2_technical_verification_has_no_100_usd_blocker(self):
        gate = AntiFpGate()
        cand = _make_candidate(
            finding_id="E2-NO-100-GATE",
            delta_accum_net=15.0,  # Below historical $100 gate
            entry_abort_rate=0.0,
            fork_reproducibility=1.0,
            concrete_witness=True,
        )
        res = gate.evaluate_candidate(cand)
        assert res.passed is True
        assert res.details["e2_technical_verified"] is True
        assert res.details["net_extraction_usd"] == 15.0
        assert res.reward >= 0.85

    def test_solver_timeout_is_fail_closed_zero_reward_no_pull_no_poison(self):
        gate = AntiFpGate()
        cand_to = _make_candidate(
            finding_id="TIMEOUT-01",
            is_timeout=True,
        )
        res = gate.evaluate_candidate(cand_to)

        assert res.passed is False
        assert res.is_true_positive is False
        assert res.gate_stage_failed == "Gate_B"
        assert res.bounty_score == 0.0
        assert res.reward == 0.0
        assert res.should_record_pull is False
        assert res.details["is_timeout"] is True
        assert res.details["poison_negative_cache"] is False
        assert any("timeout" in r.lower() for r in res.rejection_reasons)

    def test_nan_and_inf_delta_fails_closed_zero_reward(self):
        gate = AntiFpGate()
        for bad_delta in [float("nan"), float("inf"), float("-inf")]:
            cand = _make_candidate(
                finding_id="BAD-DELTA-01",
                delta_accum_net=bad_delta,
            )
            res = gate.evaluate_candidate(cand)
            assert res.passed is False
            assert res.is_true_positive is False
            assert res.gate_stage_failed == "Gate_C"
            assert res.bounty_score == 0.0
            assert res.reward == 0.0
            assert res.should_record_pull is True
            assert res.details["is_finite_delta"] is False
            assert any("non-finite" in r.lower() for r in res.rejection_reasons)

    def test_error_outcome_fails_closed_zero_reward_no_pull_no_poison(self):
        gate = AntiFpGate()
        for err_kw in [{"is_error": True}, {"status": "UNAVAILABLE"}, {"status": "MOCK"}]:
            cand = _make_candidate(
                finding_id="ERR-01",
                **err_kw,
            )
            res = gate.evaluate_candidate(cand)
            assert res.passed is False
            assert res.is_true_positive is False
            assert res.gate_stage_failed == "Gate_B"
            assert res.bounty_score == 0.0
            assert res.reward == 0.0
            assert res.should_record_pull is False
            assert res.details["is_error"] is True
            assert res.details["poison_negative_cache"] is False
            assert any("error" in r.lower() or "ungrounded" in r.lower() for r in res.rejection_reasons)


class TestNonlinearGraphEngineCascades:
    """Tests non-monetary and structural insolvency cascades and sink barrier."""

    def test_simulate_insolvency_propagation_allows_non_monetary_cascade(self):
        engine = NonlinearGraphEngine()
        # Setup small network with 2 protocols connected by low-weight edge
        engine.edges = [
            CausalEdge("ProtoA", "ProtoB", "COLLATERAL_DEBT", 1.0, 1.0)
        ]
        reserves = {"ProtoA": 10_000.0, "ProtoB": 10_000.0}

        # Loss of 25,000 USD on ProtoA: deficit = 15,000 USD (< 50,000 USD old cutoff)
        rep = engine.simulate_insolvency_propagation(
            shock_protocol="ProtoA",
            shock_magnitude_usd=25_000.0,
            solvency_reserves=reserves,
            min_propagation_usd=0.0,
            allow_structural_cascade=True,
        )

        # ProtoB should become insolvent because 15,000 > 0.0 propagates!
        assert "ProtoA" in rep.protocols_insolvent
        assert "ProtoB" in rep.protocols_insolvent
        assert rep.systemic_bad_debt_accumulated == pytest.approx(20_000.0)

    def test_apply_red_herring_sink_distance_barrier_preserves_structural_targets(self):
        # 4 targets: 0=CoinSwap, 1=AdminCap, 2=SharedClock, 3=HelperView
        priors = np.array([0.80, 0.70, 0.60, 0.50])
        # Target 0 has finite sink distance (1.0), targets 1 & 2 have inf sink distance, target 3 has inf
        sink_distances = np.array([1.0, np.inf, np.inf, np.inf])

        # Without structural mask: all inf distances are zeroed out
        damped_normal = apply_red_herring_sink_distance_barrier(priors, sink_distances, beta_sink=0.35)
        assert damped_normal[0] == pytest.approx(0.80 * math.exp(-0.35 * 1.0))
        assert damped_normal[1] == 0.0
        assert damped_normal[2] == 0.0
        assert damped_normal[3] == 0.0

        # With structural mask for AdminCap (idx 1) and SharedClock (idx 2):
        structural_mask = np.array([False, True, True, False])
        damped_struct = apply_red_herring_sink_distance_barrier(
            priors,
            sink_distances,
            beta_sink=0.35,
            structural_targets_mask=structural_mask,
            structural_retention_factor=0.90,
        )
        assert damped_struct[0] == pytest.approx(0.80 * math.exp(-0.35 * 1.0))
        # Structural targets retain their prior * retention factor even with inf distance
        assert damped_struct[1] == pytest.approx(0.70 * 0.90)
        assert damped_struct[2] == pytest.approx(0.60 * 0.90)
        # Non-structural target 3 remains zeroed
        assert damped_struct[3] == 0.0


class TestQualityAtlasLiveFeedbackIngestion:
    """Tests online hedge calibrator feedback and atlas graph updates."""

    def test_hedge_calibrator_ingest_controller_feedback(self):
        calibrator = FixedShareDiscountedHedgeCalibrator(channels=CHANNELS)
        initial_weights = list(calibrator.weights)

        outcomes = [
            # Technical verified zero-day -> y=1
            {
                "finding_id": "FINDING-01",
                "signals": [0.8, 0.6, 0.7],
                "e2_technical_verified": True,
                "passed": True,
                "is_true_positive": True,
                "label_time": 100,
                "t": 110,
            },
            # Timeout -> y=0
            {
                "finding_id": "FINDING-02",
                "signals": [0.9, 0.2, 0.1],
                "is_timeout": True,
                "status": "TIMEOUT",
                "label_time": 120,
                "t": 130,
            },
        ]

        res = ingest_controller_feedback(calibrator, outcomes)
        assert res["updates_applied"] == 2
        assert res["processed_count"] == 2
        assert res["final_weights"] != initial_weights
        assert math.fsum(res["final_weights"]) == pytest.approx(1.0)

    def test_anti_lookahead_violation_raises_input_error(self):
        calibrator = FixedShareDiscountedHedgeCalibrator(channels=CHANNELS)
        outcomes = [
            {
                "finding_id": "LOOKAHEAD-01",
                "signals": [0.8, 0.6, 0.7],
                "e2_technical_verified": True,
                "label_time": 120,
                "tick": 100,  # label_time >= tick violation
            }
        ]
        with pytest.raises(InputError, match="anti-lookahead violation"):
            ingest_controller_feedback(calibrator, outcomes)

    def test_timeout_and_error_cannot_bypass_with_y_one(self):
        # Initial weights are uniform [1/3, 1/3, 1/3]
        # Signals: [1.0, 0.0, 0.0]. If y=1, expert 0 has 0 loss and experts 1,2 have 1 loss (weight 0 rises).
        # If fail-closed forces y=0, expert 0 has 1 loss and experts 1,2 have 0 loss (weight 0 drops).
        calibrator_to = FixedShareDiscountedHedgeCalibrator(channels=CHANNELS)
        outcomes_to = [
            {
                "finding_id": "TO-BYPASS",
                "signals": [1.0, 0.0, 0.0],
                "y": 1,
                "passed": True,
                "is_timeout": True,
                "label_time": 10,
                "tick": 20,
            }
        ]
        res_to = ingest_controller_feedback(calibrator_to, outcomes_to)
        assert res_to["updates_applied"] == 1
        # expert 0 weight must be lower than expert 1 because y was forced to 0
        assert res_to["final_weights"][0] < res_to["final_weights"][1]

        calibrator_err = FixedShareDiscountedHedgeCalibrator(channels=CHANNELS)
        outcomes_err = [
            {
                "finding_id": "ERR-BYPASS",
                "signals": [1.0, 0.0, 0.0],
                "y": 1,
                "passed": True,
                "is_error": True,
                "label_time": 10,
                "tick": 20,
            }
        ]
        res_err = ingest_controller_feedback(calibrator_err, outcomes_err)
        assert res_err["updates_applied"] == 1
        assert res_err["final_weights"][0] < res_err["final_weights"][1]

    def test_atlas_graph_ingest_controller_feedback(self):
        initial_data = {
            "nodes": [
                {"id": "issue:BASE-01", "kind": "issue", "label": "Base issue"},
                {"id": "change:BASE-01", "kind": "change", "label": "Base change"},
            ],
            "edges": [
                {
                    "src": "change:BASE-01",
                    "rel": "addresses",
                    "dst": "issue:BASE-01",
                    "source": "https://github.com/shadow1/repo",
                    "known_at": "2026-11-20",
                }
            ],
        }

        feedback = [
            {
                "finding_id": "FINDING-E2-01",
                "target_module": "clmm_pool",
                "protocol": "Cetus",
            }
        ]

        updated = ingest_atlas_feedback(initial_data, feedback, default_date="2026-12-09")
        # Validate that atlas structure remains valid
        validate_atlas(updated)

        node_ids = {n["id"] for n in updated["nodes"]}
        assert "issue:FINDING-E2-01" in node_ids
        assert "change:FINDING-E2-01" in node_ids
        assert "comp:Cetus::clmm_pool" in node_ids

        # Check edges
        edge_pairs = [(e["src"], e["rel"], e["dst"]) for e in updated["edges"]]
        assert ("change:FINDING-E2-01", "addresses", "issue:FINDING-E2-01") in edge_pairs
        assert ("change:FINDING-E2-01", "touches", "comp:Cetus::clmm_pool") in edge_pairs

    def test_ingest_controller_feedback_from_verified_findings_ledger(self):
        import json
        ledger_path = Path("data/memory/verified_findings_ledger.jsonl")
        assert ledger_path.is_file()
        records = []
        with open(ledger_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    rec = json.loads(line)
                    rec["signals"] = [0.85, 0.75, 0.90]
                    rec["label_time"] = 100
                    rec["t"] = 110
                    records.append(rec)
        assert len(records) > 0
        calibrator = FixedShareDiscountedHedgeCalibrator(channels=CHANNELS)
        res = ingest_controller_feedback(calibrator, records)
        assert res["processed_count"] == len(records)
        assert res["updates_applied"] == len(records)
        assert math.fsum(res["final_weights"]) == pytest.approx(1.0)


class TestAdkPipelineRustControllerWiring:
    """Tests dynamic coupling of rust controller execution in CanonicalAdkPipeline."""

    def test_pipeline_couples_rust_controller_to_live_flag(self):
        pipeline_default = CanonicalAdkPipeline(execute_live_commands=False)
        assert pipeline_default.execute_rust_controller is None

        pipeline_explicit = CanonicalAdkPipeline(execute_live_commands=False, execute_rust_controller=True)
        assert pipeline_explicit.execute_rust_controller is True


class TestTrackT4QualityAtlasAndTaxonomyFullWiring:
    """Full closed-loop telemetry and domain taxonomy tests for Track T4."""

    def test_project_quality_atlas_and_evidence_cube_projection(self):
        findings = [
            {
                "finding_id": "FINDING-T4-001",
                "defect_class": "A1",
                "target_module": "clmm",
                "protocol": "Cetus",
                "release": "checkpoint:341905794",
                "checkpoint_seq": 341905794,
            },
            {
                "finding_id": "FINDING-T4-002",
                "defect_class": "E1",
                "target_module": "oracle",
                "protocol": "Navi",
                "release": "checkpoint:341905794",
            },
        ]
        res = project_quality_atlas_and_evidence_cube(findings)
        assert res["status"] == "SUCCESS"
        assert res["atlas_nodes_count"] >= 6
        assert res["atlas_edges_count"] >= 4
        assert res["changes_count"] == 2
        assert res["problem_count"] == 2
        assert res["component_count"] == 2
        assert res["release_count"] == 2
        assert res["source_url_count"] == 2

        # Verify through nonlinear_graph_engine delegation
        nlg_res = nlg_project_atlas(findings)
        assert nlg_res["status"] == "SUCCESS"
        assert nlg_res["atlas_nodes_count"] == res["atlas_nodes_count"]

        # Validate atlas structure
        validate_atlas(res["updated_atlas"])

    def test_canonical_defect_taxonomy_and_cyber_sources_full_coverage(self):
        res = load_canonical_defect_taxonomy_and_cyber_sources()
        assert res["status"] == "SUCCESS"
        assert res["total_defect_classes"] == 30
        assert res["total_cyber_sources"] == 8
        assert len(res["classes"]) == 30

        # Verify all 6 channels represented
        channels = set(c["channel"] for c in res["classes"].values())
        expected_channels = {"Betrag", "Position", "Berechtigung", "Objekt", "Zeit", "Nachricht"}
        assert channels == expected_channels

        # Verify every class has a mapped framework pair
        for code, cdata in res["classes"].items():
            assert code in CANONICAL_FRAMEWORK_PAIRINGS
            assert cdata["framework_pair"] == CANONICAL_FRAMEWORK_PAIRINGS[code]
            assert cdata["primary_framework"] is not None
            assert cdata["secondary_framework"] is not None
            assert len(cdata["covering_cyber_sources"]) >= 2

        # Verify delegation in nonlinear_graph_engine
        nlg_tax = nlg_load_tax()
        assert nlg_tax["total_defect_classes"] == 30
        assert nlg_tax["total_cyber_sources"] == 8

    def test_synthesize_30_class_leontief_ucb1_priors_encodes_sbf_arrow(self, tmp_path):
        rows = synthesize_30_class_leontief_ucb1_priors(checkpoint_seq=341905794)
        assert len(rows) == 30
        # Check first row has complete canonical schema
        r0 = rows[0]
        assert r0["doc_package_key"].startswith("doc-")
        assert r0["target_key"] != ""
        assert r0["move_package_digest"].startswith("0x")
        assert r0["checkpoint_seq"] == 341905794
        assert r0["imported_at"] != ""
        assert r0["describes_code_at"] != ""
        assert r0["modeled_effect_lag"] in ("P1D", "1_tick")
        assert r0["kappa_cond"] >= 1.0
        assert 0.0 <= r0["e1_prior_raw"] <= 1.0

        # Test writing SBF and Arrow
        sbf_file = tmp_path / "leontief_atlas_priors.sbf"
        arrow_file = tmp_path / "leontief_atlas_priors.arrow"
        json_file = tmp_path / "leontief_atlas_priors.json"

        write_res = write_canonical_leontief_sbf_and_arrow(
            rows,
            target_dirs=[str(tmp_path)],
            json_compat_path=str(json_file),
        )
        assert write_res["row_count"] == 30
        assert write_res["sbf_bytes"] > 0
        assert write_res["arrow_bytes"] > 0
        assert sbf_file.is_file()
        assert arrow_file.is_file()
        assert json_file.is_file()

        # Check SBF header magic
        sbf_content = sbf_file.read_bytes()
        assert sbf_content.startswith(b"SHADOW_SBF_V1")
        assert b"SBF_END1" in sbf_content

        # Verify delegation in nonlinear_graph_engine
        nlg_rows = nlg_synth_priors(checkpoint_seq=341905794)
        assert len(nlg_rows) == 30

    def test_overwatch_closed_loop_reports_atlas_and_taxonomy(self):
        rep = collect_offline_ci_report()
        assert rep["overall_ok"] is True
        cl = rep["checks"]["closed_loop_and_evidence_ledger"]
        assert cl["ok"] is True

        # Check Quality Atlas telemetry
        atlas_info = cl.get("quality_atlas_telemetry") or {}
        assert atlas_info.get("status") == "SUCCESS"
        assert atlas_info.get("atlas_nodes_count", 0) > 0
        assert atlas_info.get("changes_count", 0) > 0

        # Check Canonical Defect Taxonomy
        tax_info = cl.get("canonical_defect_taxonomy") or {}
        assert tax_info.get("status") == "SUCCESS"
        assert tax_info.get("total_defect_classes") == 30
        assert tax_info.get("total_cyber_sources") == 8

        # Check Markdown rendering
        md = render_markdown_summary(rep)
        assert "## Closed-Loop & Evidence Ledger Telemetry" in md
        assert "Quality Atlas & Evidence Cube:" in md
        assert "**Canonical Defect Taxonomy:** `30` classes across 6 touch channels, `8` cyber domain sources" in md
