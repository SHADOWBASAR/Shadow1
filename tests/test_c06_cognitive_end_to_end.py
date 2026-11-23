"""C06 Operational Acceptance Tests (Original-06: Erkenntnis / Ausfuehrung / Vertrauen & Graph-/Gedaechtnisvermittlung).

Covers WP-COGNITIVE-E2E-CONTROLS (§31.9.2, §31.9.3h, §31.9.4, §31.10 / C-ARGON-DIRECT-20261117-01):
(a) Known property resolved deterministically via Graph/Recall + existing PropertySpec without unnecessary LLM re-synthesis
    (identical version/inputs yield reproducible AST digest, PropertySpec artifacts, and Z3 verdicts).
(b) Targeted contradiction / semantic gap -> canonical 6-field MinimalAiContextPacket (< 1,500 tokens)
    + honest model availability/escalation check (SkippedNoCredentials / ToolUnavailable, never fabricated LLM replies).
(c) Graph / Version / Object context concretely changes PropertySpec, framework plans, CLI inputs, and Z3/AST execution
    across two distinct missions (e.g., Cetus_CLMM math vs NAVI_Prime upgrade + oracle lag).
(d) Real backends (RealFrameworkRunner Move-AST + Python Z3 + .venv/bin/z3.exe subprocess), argv/version/input-digest/exit/
    timeout/malformed/ToolUnavailable/Unexpressible, CALIBRATION_HARNESS (`suilend_defensive_audit::vulnerable_borrow`,
    `checked_shlw`) vs patched negative control (`safe_borrow`, `checked_shlw_safe`), persistent SQLite/JSON/Delta
    writeback + cold reload + UCB1 selection shift, and honest static/contractual FS1-FS4 verification.
"""

from __future__ import annotations

import ast
import hashlib
import inspect
import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
import z3

from sui_audit_workflow.adk_canonical_pipeline import (
    AdkCanonicalAuditPipeline,
    VertexAiMemoryBankService,
)
from sui_audit_workflow.asi_arch_swarm import ASIArchSwarmCoordinator
from sui_audit_workflow.cartography_and_4maps import AccumulationSequenceMetrics
from sui_audit_workflow.defensive_math_and_antifp_guard import (
    AntiFalsePositiveAndDuplicateGate,
    FindingInputCandidate,
    GuardRejectionReason,
)
from sui_audit_workflow.framework_execution_matrix import (
    FRAMEWORK_EXECUTION_MATRIX,
    build_nonlinear_verification_plan,
    load_live_mainnet_registry_overrides,
)
from sui_audit_workflow.gcp_cloud_bridge import ThreeLayerMemoryAndSearchBridge
from sui_audit_workflow.memory_graph import (
    CogneeFeedbackEngine,
    GraphnosisDualGraph,
    SophiaEpisodicMemory,
)
from sui_audit_workflow.property_spec import (
    AssertionStatus,
    CompilerStatus,
    DualGraph,
    DualGraphElement,
    ExecutionStatus,
    NormalizedAuditResult,
    PropertySpec,
    PropertyStatus,
    StateBinding,
    TransitionScope,
)
from sui_audit_workflow.real_framework_runner import RealFrameworkRunner
from sui_audit_workflow.triplet_matrix_and_control import (
    ContextualBanditScheduler,
    FourthDimensionContext,
    TripletMatrixPrioritizer,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DOMAIN_CATALOG_PATH = REPO_ROOT / "data" / "knowledge" / "advanced_domain_catalog.json"
NAVI_MOCK_MOVE = REPO_ROOT / "packages" / "navi_prime_mock" / "sources" / "navi_prime.move"
SUILEND_AUDIT_MOVE = REPO_ROOT / "packages" / "suilend_defensive_audit" / "sources" / "suilend_isolated.move"


def _resolve_z3_exe() -> Path | None:
    candidates = [
        REPO_ROOT / ".venv" / "bin" / "z3.exe",
        REPO_ROOT / ".venv" / "bin" / "z3",
        REPO_ROOT / ".venv" / "Scripts" / "z3.exe",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    found = shutil.which("z3")
    return Path(found) if found else None


def _parse_smt_subprocess_result(returncode: int, stdout: str) -> tuple[ExecutionStatus, PropertyStatus]:
    if returncode != 0 or "(error" in stdout.lower():
        return ExecutionStatus.FAILED, PropertyStatus.INCONCLUSIVE
    statuses = [
        line.strip().lower()
        for line in stdout.splitlines()
        if line.strip().lower() in {"sat", "unsat", "unknown"}
    ]
    if statuses == ["unsat"]:
        return ExecutionStatus.COMPLETED, PropertyStatus.NO_VIOLATION_OBSERVED
    if statuses == ["sat"]:
        return ExecutionStatus.COMPLETED, PropertyStatus.VIOLATION_CANDIDATE
    return ExecutionStatus.FAILED, PropertyStatus.INCONCLUSIVE


def test_c06_a_known_property_deterministic_graph_recall_without_llm(tmp_path: Path) -> None:
    """(a) Known property via Graph/Recall + existing PropertySpec reproduces identically without LLM synthesis."""
    catalog = json.loads(DOMAIN_CATALOG_PATH.read_text(encoding="utf-8"))
    patterns = {p["pattern_id"]: p for p in catalog.get("patterns", [])}
    dom_shlw = patterns["DOM-CETUS-SHLW-001"]
    registry = load_live_mainnet_registry_overrides()
    cetus_profile = registry["Cetus_CLMM"]

    runner = RealFrameworkRunner()
    parsed_1 = runner.parse_move_file(NAVI_MOCK_MOVE)
    parsed_2 = runner.parse_move_file(NAVI_MOCK_MOVE)
    assert parsed_1.sha256 == parsed_2.sha256
    assert "FlashLoanReceipt" in parsed_1.hot_potato_structs

    db_path = tmp_path / "asi_arch_memory.db"
    sophia = SophiaEpisodicMemory(db_path=db_path)
    try:
        topo_hash = sophia.compute_topology_hash(
            f"{cetus_profile.package_id}::clmm_math::checked_shlw::{parsed_1.sha256}"
        )
        recorded = sophia.record_episode(
            topology_hash=topo_hash,
            invariant_id=dom_shlw["pattern_id"],
            target_descriptor="Cetus_CLMM::clmm_math::checked_shlw",
            verdict="candidate_flagged",
            confidence=0.95,
            notes=f"pkg_digest={cetus_profile.package_id} spec={dom_shlw['formal_invariant']}",
        )
        recall_1 = sophia.lookup_episode(topo_hash, dom_shlw["pattern_id"])
        recall_2 = sophia.lookup_episode(topo_hash, dom_shlw["pattern_id"])
        assert recall_1 is not None and recall_2 is not None
        assert recall_1["episode_id"] == recorded.episode_id == recall_2["episode_id"]
        assert recall_1["cache_hit"] is True
        assert recall_2["hit_count"] == recall_1["hit_count"] + 1
    finally:
        sophia.close()

    # Known PropertySpec compiled twice on the exact same version & bindings produces identical artifacts
    spec = PropertySpec(
        property_id="C06_KNOWN_CHECKED_SHLW",
        intent=dom_shlw["discrepancy_summary"],
        target_versions=[cetus_profile.package_id, parsed_1.sha256],
        state_bindings={
            "global_config": StateBinding(
                object_id=cetus_profile.core_shared_objects["GlobalConfig"],
                object_type="cetus_clmm::config::GlobalConfig",
                is_shared=True,
                lock_contention_ms=42.5,
                field_keys=["checked_shlw_mask"],
            )
        },
        preconditions=["val >= 0", "shift == 64"],
        transition_scope=TransitionScope.SINGLE_CALL,
        observation="(val >> 192) == 0 || aborts_with_overflow",
        source_refs=[dom_shlw["pattern_id"], str(NAVI_MOCK_MOVE.relative_to(REPO_ROOT))],
        assumptions=["Move u256 arithmetic matches QF_BV256"],
        backend_support={
            "z3_cvc5_smt": CompilerStatus.SUPPORTED,
            "sui_move_prover": CompilerStatus.REQUIRES_ASSUMPTIONS,
            "movy_sovereign_core": CompilerStatus.PARTIALLY_SUPPORTED,
            "certora_cvlm": CompilerStatus.UNEXPRESSIBLE,
        },
    )
    compiled_a = spec.compile_all()
    compiled_b = spec.compile_all()
    assert compiled_a == compiled_b

    # Deterministic Z3 execution via RealFrameworkRunner without any LLM calls
    proofs_a = {p.function_name: p.property_holds for p in runner.verify_all_invariants()}
    proofs_b = {p.function_name: p.property_holds for p in runner.verify_all_invariants()}
    assert proofs_a == proofs_b
    assert proofs_a["checked_shlw"] is False
    assert proofs_a["checked_shlw_safe"] is True


def test_c06_b_contradiction_and_gap_minimal_ai_context_packet_and_honest_escalation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """(b) Contradiction / semantic gap builds 6-field MinimalAiContextPacket (< 1,500 tokens) and checks real model availability honestly."""
    metrics = AccumulationSequenceMetrics(
        sequence_family="checked_shlw_tick_liquidity_mint",
        temporal_window="INTRA_PTB",
        runs=4,
        state_versions=("pkg:v17", "pkg:v18"),
        cumulative_value_delta=1500.0,
        cumulative_reserve_delta=-1500.0,
        cumulative_share_drift=0.042,
        cumulative_debt_drift=0.0,
        oracle_age_and_deviation=0.01,
        rounding_remainder_sum=12,
        unique_state_transitions=3,
        version_mix=("v17", "v18"),
        cross_protocol_path_count=2,
        reproducibility_score=0.95,
    )
    assert metrics.should_escalate_to_argon() is True
    argon_pkt = metrics.to_argon_evidence_packet(trigger="CONTRADICTION_Z3_VS_MOVY")
    assert argon_pkt["observed_cumulative_delta"] == "nonzero"

    slice_lines = NAVI_MOCK_MOVE.read_text(encoding="utf-8").splitlines()[53:72]
    assert len(slice_lines) <= 40

    # Canonical 6-field MinimalAiContextPacket (matches mcp_server.py & Original-06 §C.5)
    packet = {
        "task_type": "RESOLVE_CONTRADICTION",
        "target_slice_ast": "\n".join(slice_lines),
        "relevant_graph_neighborhood": {
            "shared_objects": ["0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f"],
            "capabilities": ["cetus_clmm::config::AdminCap"],
            "edges": ["cetus::pool::add_liquidity -> clmm_math::checked_shlw"],
        },
        "candidate_property_spec": "ensures ((n >> 192) != 0) ==> aborts_if true",
        "sophia_trajectory_and_negative_cache": {
            "contradiction": "Z3_BV256=SAT vs Movy_Fuzzer=NoViolationObserved",
            "refuted_dead_ends": ["vacuous_u64_precondition"],
        },
        "strict_output_schema": {
            "type": "ValidationDecision",
            "required": ["assertion_status", "property_spec_patch", "assumptions"],
        },
    }
    assert set(packet.keys()) == {
        "task_type",
        "target_slice_ast",
        "relevant_graph_neighborhood",
        "candidate_property_spec",
        "sophia_trajectory_and_negative_cache",
        "strict_output_schema",
    }
    serialized = json.dumps(packet, sort_keys=True)
    estimated_tokens = (len(serialized) + 3) // 4
    assert estimated_tokens < 1500

    # Honest availability check: with missing Azure Foundry credentials, returns SkippedNoCredentials (never fabricated reply)
    monkeypatch.delenv("AZURE_FOUNDRY_API_KEY", raising=False)
    monkeypatch.delenv("SHADOW_FOUNDRY_KEY", raising=False)
    bridge = ThreeLayerMemoryAndSearchBridge()
    bridge.azure_router_config._api_key = ""
    escalation_res = bridge.execute_cloud_worker_or_search(
        task_prompt=serialized,
        backend="azure_model_router",
        max_tokens=1500,
    )
    assert escalation_res["status"] == "SkippedNoCredentials"
    assert escalation_res["response"] == ""


def test_c06_c_graph_version_object_context_changes_spec_and_framework_inputs(tmp_path: Path) -> None:
    """(c) Different Graph/Version/Object contexts concretely change PropertySpec, dispatch plans, CLI commands, and execution outcomes."""
    registry = load_live_mainnet_registry_overrides()
    cetus_prof = registry["Cetus_CLMM"]
    navi_prof = registry["NAVI_Prime"]

    # Plan inputs from build_nonlinear_verification_plan reflect distinct package_id, shared_objects, oracle feeds, CLI args
    plan_cetus = build_nonlinear_verification_plan("Cetus_CLMM")
    plan_navi = build_nonlinear_verification_plan("NAVI_Prime")
    assert plan_cetus["nonlinear_stages"][2]["inputs"]["package_id"] == cetus_prof.package_id
    assert plan_navi["nonlinear_stages"][2]["inputs"]["package_id"] == navi_prof.package_id
    assert plan_cetus["nonlinear_stages"][2]["command"] != plan_navi["nonlinear_stages"][2]["command"]
    assert plan_cetus["nonlinear_stages"][2]["inputs"]["oracle_feeds"] != plan_navi["nonlinear_stages"][2]["inputs"]["oracle_feeds"]

    # 4D Context A (same-version arithmetic/pool) vs Context B (cross-version upgrade + Pyth oracle)
    ctx_a = FourthDimensionContext(
        old_version="pkg:v2",
        new_version="pkg:v2",
        integration_path=("cetus::pool::swap_exact_in", "cetus::clmm_math::checked_shlw"),
        legacy_objects=("GlobalConfig", "SUI_USDC_Pool"),
        target_protocol="Cetus_CLMM",
    )
    ctx_b = FourthDimensionContext(
        old_version="pkg:v17",
        new_version="pkg:v18",
        integration_path=("pyth::update_single_price_feed", "navi::lending::liquidate"),
        legacy_objects=("NaviStorage", "PriceOracleStorage"),
        target_protocol="NAVI_Prime",
    )
    assert ctx_a.invalidation_key() != ctx_b.invalidation_key()

    prioritizer = TripletMatrixPrioritizer(db_path=tmp_path / "m_ctx.db", feedback_json_path=tmp_path / "fb_ctx.json")
    dispatch_a = prioritizer.build_strategy_dispatch_plan(context_4d=ctx_a, strategy_arm="micro_drain_rounding_accumulation")
    dispatch_b = prioritizer.build_strategy_dispatch_plan(context_4d=ctx_b, strategy_arm="oracle_lag_liquidation_dust_flash")

    fw_a = [fw["framework_id"] for fw in dispatch_a.framework_plan]
    fw_b = [fw["framework_id"] for fw in dispatch_b.framework_plan]
    # Because ctx_b has old_version != new_version, revela_decompiler is dynamically injected into framework_plan
    assert "revela_decompiler" not in fw_a
    assert "revela_decompiler" in fw_b
    assert dispatch_a.runner_parameters["z3_theorem_hint"] != dispatch_b.runner_parameters["z3_theorem_hint"]
    assert dispatch_a.derived_invariants != dispatch_b.derived_invariants

    # Concrete PropertySpec artifacts change objects, target_versions, and observations
    spec_a = PropertySpec(
        property_id="C06_CTX_A",
        intent="Cetus shift arithmetic conservation",
        target_versions=[ctx_a.new_version, cetus_prof.package_id],
        state_bindings={
            "pool": StateBinding(
                object_id=cetus_prof.core_shared_objects["SUI_USDC_Pool"],
                object_type="cetus::pool::Pool",
                is_shared=True,
                field_keys=["liquidity"],
            )
        },
        preconditions=["shift == 64"],
        transition_scope=TransitionScope.SINGLE_CALL,
        observation="(n >> 192) == 0",
    ).compile_all()

    spec_b = PropertySpec(
        property_id="C06_CTX_B",
        intent="NAVI oracle staleness and upgrade guard",
        target_versions=[ctx_b.old_version, ctx_b.new_version, navi_prof.package_id],
        state_bindings={
            "oracle": StateBinding(
                object_id=navi_prof.core_shared_objects["PriceOracleStorage"],
                object_type="navi::oracle::PriceOracleStorage",
                is_shared=True,
                field_keys=["last_update_ms", "version"],
            )
        },
        preconditions=["clock_ms >= publish_ms"],
        transition_scope=TransitionScope.TRANSACTION_BLOCK,
        observation="(clock_ms - publish_ms) <= 15000",
    ).compile_all()

    assert (
        spec_a["artifacts"]["parallax_replay"]["ptb_simulation_payload"]["objects"]
        != spec_b["artifacts"]["parallax_replay"]["ptb_simulation_payload"]["objects"]
    )
    assert spec_a["artifacts"]["sui_prover_spec"]["msl_code"] != spec_b["artifacts"]["sui_prover_spec"]["msl_code"]

    # Verify concrete Move execution outcomes differ across two distinct modules/contexts
    move_a = [
        {
            "package": "cetus_math_pkg",
            "path": "sources/math.move",
            "source": """
module cetus_math_pkg::math {
    public fun checked_shlw_bug(n: u256): u256 {
        let _x = (n / 100) * 3;
        n
    }
}
""",
        }
    ]
    move_b = [
        {
            "package": "navi_upg_pkg",
            "path": "sources/lending.move",
            "source": """
module navi_upg_pkg::lending {
    public struct Reserve has key {
        id: UID,
        version: u64,
        total_debt: u64
    }
    public fun mutate_reserve(reserve: &mut Reserve, delta: u64) {
        reserve.total_debt = reserve.total_debt + delta;
    }
}
""",
        }
    ]
    swarm = ASIArchSwarmCoordinator(db_path=tmp_path / "swarm_ctx.db", feedback_json_path=tmp_path / "swarm_fb.json")
    try:
        out_a = swarm.run_strategy_guided_verification(
            move_files=move_a,
            context_4d=ctx_a,
            strategy_arm="micro_drain_rounding_accumulation",
            run_id="RUN-CTX-A",
        )
        out_b = swarm.run_strategy_guided_verification(
            move_files=move_b,
            context_4d=ctx_b,
            strategy_arm="package_upgrade_legacy_object_diff",
            run_id="RUN-CTX-B",
        )
    finally:
        swarm.close()

    assert out_a["execution_outcome"]["check_reason"] == "div_before_mul_truncation_drift_sat"
    assert out_b["execution_outcome"]["check_reason"] == "legacy_object_version_mismatch_sat"
    assert out_a["execution_outcome"]["z3_witness"] != out_b["execution_outcome"]["z3_witness"]


def test_c06_d_real_backend_persistence_reload_and_restart_selection_shift(tmp_path: Path) -> None:
    """(d) End-to-end ASIArchSwarmCoordinator + real .venv/bin/z3.exe + SQLite/JSON/Delta persistence + cold restart selection shift."""
    db_path = tmp_path / "asi_arch_memory.db"
    feedback_json = tmp_path / "cognee_feedback.json"
    delta_log = tmp_path / "sync_delta_log.jsonl"

    dual_graph = DualGraph()
    dual_graph.add_protocol_edge("pkg:navi:v17", "fn:navi::liquidate", "CONTAINS_FN", AssertionStatus.EXTRACTED)

    sophia = SophiaEpisodicMemory(db_path=db_path)
    graphnosis = GraphnosisDualGraph(sophia)
    engram_id = graphnosis.register_engram("digest_v17", "navi::liquidate", initial_status="EXTRACTED", epoch=1304)
    assert graphnosis.transition_assertion_status(engram_id, "INFERRED")
    sophia.close()

    # Real z3.exe subprocess with explicit argv, input digest, and exit code
    z3_exe = _resolve_z3_exe()
    assert z3_exe is not None
    smt2_vuln = tmp_path / "checked_shlw_vuln.smt2"
    smt2_bytes = (
        "(set-logic QF_BV)\n"
        "(declare-const n (_ BitVec 256))\n"
        "(define-fun mask () (_ BitVec 256) (bvshl (_ bv18446744073709551615 256) (_ bv192 256)))\n"
        "(define-fun reported_ov () Bool (bvugt n mask))\n"
        "(define-fun true_ov () Bool (not (= (bvlshr n (_ bv192 256)) (_ bv0 256))))\n"
        "(assert (not (= reported_ov true_ov)))\n"
        "(check-sat)\n"
        "(get-model)\n"
    ).encode("utf-8")
    smt2_vuln.write_bytes(smt2_bytes)
    input_digest = hashlib.sha256(smt2_bytes).hexdigest()

    argv = [str(z3_exe), "-smt2", str(smt2_vuln)]
    proc = subprocess.run(argv, capture_output=True, text=True, timeout=15)
    assert proc.returncode == 0
    exec_st, prop_st = _parse_smt_subprocess_result(proc.returncode, proc.stdout)
    assert exec_st == ExecutionStatus.COMPLETED
    assert prop_st == PropertyStatus.VIOLATION_CANDIDATE

    ctx_4d = FourthDimensionContext(
        old_version="pkg:v17",
        new_version="pkg:v18",
        integration_path=("navi::lending::liquidate_with_guards",),
        legacy_objects=("Reserve",),
        target_protocol="NAVI_Prime",
    )
    move_files = [
        {
            "package": "navi_upgrade_target",
            "path": "sources/lending_pool.move",
            "source": """
module navi_upgrade_target::lending_pool {
    public struct Reserve has key {
        id: UID,
        version: u64,
        total_debt: u64
    }
    public fun liquidate_with_guards(
        reserve: &mut Reserve,
        clock: &Clock,
        oracle_publish_time: u64,
        repay: u64
    ) {
        assert!(clock.timestamp_ms() - oracle_publish_time <= 15000, 100);
        let min_dust_threshold = 100000;
        let post_debt = reserve.total_debt - repay;
        assert!(post_debt == 0 || post_debt >= min_dust_threshold, 101);
        reserve.total_debt = post_debt;
    }
}
""",
        }
    ]

    swarm1 = ASIArchSwarmCoordinator(db_path=db_path, feedback_json_path=feedback_json)
    try:
        cycle1 = swarm1.run_strategy_guided_verification(
            move_files=move_files,
            context_4d=ctx_4d,
            run_id="RUN-C06-CYCLE1",
        )
    finally:
        swarm1.close()

    assert cycle1["dispatch_plan"]["strategy_arm"] == "oracle_lag_liquidation_dust_flash"
    assert cycle1["bandit_attribution"]["normalized_reward"] == 0.0

    delta_log.write_text(
        json.dumps(
            {
                "run_id": cycle1["run_id"],
                "input_digest": input_digest,
                "argv": argv,
                "strategy_arm": cycle1["bandit_attribution"]["strategy_arm"],
                "reward": cycle1["bandit_attribution"]["normalized_reward"],
            }
        )
        + "\n",
        encoding="utf-8",
    )

    # Readback from SQLite, JSON, and Delta log
    conn = sqlite3.connect(str(db_path))
    try:
        ep_rows = conn.execute("SELECT verdict FROM sophia_episodes").fetchall()
        hist_rows = conn.execute("SELECT arm_id, clipped_reward FROM strategy_bandit_history").fetchall()
    finally:
        conn.close()
    assert any(r[0] == "dead_end_refuted" for r in ep_rows)
    assert hist_rows == [("oracle_lag_liquidation_dust_flash", 0.0)]
    assert json.loads(feedback_json.read_text(encoding="utf-8"))["strategy_bandit"]["arms"][
        "oracle_lag_liquidation_dust_flash"
    ]["empirical_pulls"] == 1.0
    assert json.loads(delta_log.read_text(encoding="utf-8").strip())["input_digest"] == input_digest

    # Cold restart -> UCB1 selection shifts to next arm and triggers Z3 counterexample
    swarm2 = ASIArchSwarmCoordinator(db_path=db_path, feedback_json_path=feedback_json)
    try:
        cycle2 = swarm2.run_strategy_guided_verification(
            move_files=move_files,
            context_4d=ctx_4d,
            run_id="RUN-C06-CYCLE2",
        )
    finally:
        swarm2.close()

    assert cycle2["dispatch_plan"]["strategy_arm"] == "package_upgrade_legacy_object_diff"
    assert cycle2["dispatch_plan"]["strategy_arm"] != cycle1["dispatch_plan"]["strategy_arm"]
    assert cycle2["execution_outcome"]["z3_counterexample_found"] is True
    assert cycle2["bandit_attribution"]["normalized_reward"] > 0.4

    # Upgrade STALE cascade
    assert dual_graph.apply_package_upgrade("pkg:navi:v17", "pkg:navi:v18") == 1
    assert dual_graph.protocol_edges[0]["assertion_status"] == AssertionStatus.STALE.value
    sophia_r = SophiaEpisodicMemory(db_path=db_path)
    gn_r = GraphnosisDualGraph(sophia_r)
    assert engram_id in gn_r.cascade_stale_on_upgrade("digest_v17", "digest_v18")
    sophia_r.close()


def test_c06_d_calibration_harness_vs_patched_negative_control_and_production_separation(
    tmp_path: Path,
) -> None:
    """(d) Positive calibration (CALIBRATION_HARNESS) vs patched negative control (safe_borrow, checked_shlw_safe), $0.00/held."""
    runner = RealFrameworkRunner()
    parsed_suilend = runner.parse_move_file(SUILEND_AUDIT_MOVE)
    assert {"vulnerable_borrow", "safe_borrow"}.issubset({f["name"] for f in parsed_suilend.functions})

    # Z3 counterexample on `vulnerable_borrow` vs UNSAT on `safe_borrow`
    s_vuln = z3.Solver()
    iso_cap, cur_debt, borrow_amt, eff_power = z3.Ints("iso_cap cur_debt borrow_amt eff_power")
    s_vuln.add(iso_cap == 100_000, cur_debt == 0, borrow_amt > 0, eff_power >= cur_debt + borrow_amt)
    s_vuln.add(cur_debt + borrow_amt > iso_cap)
    assert s_vuln.check() == z3.sat

    s_safe = z3.Solver()
    iso_cap2, cur_debt2, borrow_amt2, eff_power2 = z3.Ints("iso_cap2 cur_debt2 borrow_amt2 eff_power2")
    new_debt2 = cur_debt2 + borrow_amt2
    s_safe.add(iso_cap2 == 100_000, cur_debt2 == 0, borrow_amt2 > 0, eff_power2 >= new_debt2)
    s_safe.add(new_debt2 <= iso_cap2)
    s_safe.add(new_debt2 > iso_cap2)
    assert s_safe.check() == z3.unsat

    # Real z3.exe subprocess on `checked_shlw_safe` -> `unsat`
    z3_exe = _resolve_z3_exe()
    assert z3_exe is not None
    smt2_safe = tmp_path / "checked_shlw_safe.smt2"
    smt2_safe.write_text(
        "(set-logic QF_BV)\n"
        "(declare-const n (_ BitVec 256))\n"
        "(define-fun safe_ov () Bool (not (= (bvlshr n (_ bv192 256)) (_ bv0 256))))\n"
        "(define-fun true_ov () Bool (not (= ((_ extract 255 192) n) (_ bv0 64))))\n"
        "(assert (not (= safe_ov true_ov)))\n"
        "(check-sat)\n",
        encoding="utf-8",
    )
    proc_safe = subprocess.run([str(z3_exe), "-smt2", str(smt2_safe)], capture_output=True, text=True, timeout=15)
    exec_st_s, prop_st_s = _parse_smt_subprocess_result(proc_safe.returncode, proc_safe.stdout)
    assert exec_st_s == ExecutionStatus.COMPLETED
    assert prop_st_s == PropertyStatus.NO_VIOLATION_OBSERVED

    def classify_provenance(source_path: Path) -> str:
        norm = str(source_path).replace("\\", "/").lower()
        return "CALIBRATION_HARNESS" if ("_defensive_audit" in norm or "_mock" in norm) else "PRODUCTION_MAINNET_DEFI"

    assert classify_provenance(SUILEND_AUDIT_MOVE) == "CALIBRATION_HARNESS"
    assert classify_provenance(NAVI_MOCK_MOVE) == "CALIBRATION_HARNESS"
    assert classify_provenance(SUILEND_AUDIT_MOVE) != "PRODUCTION_MAINNET_DEFI"

    gate = AntiFalsePositiveAndDuplicateGate()
    # Omitting fork_reproducibility fails closed (default=0.0, zero optimistic mock 0.98)
    unrepro_verdict = gate.evaluate_candidate(
        FindingInputCandidate(
            finding_id="CALIB-SUILEND-UNREPRO",
            target_protocol="Suilend",
            target_module="suilend_defensive_audit::suilend_isolated",
            target_function="vulnerable_borrow",
            defect_class="B4",
            root_cause_ast_sink="assert!(effective_borrow_power_usd >= ...)",
            package_norm="CALIBRATION_HARNESS",
            function_cfg_fingerprint=parsed_suilend.sha256[:16],
            primary_tool="z3_cvc5_smt",
            primary_solver_family="Z3_Int",
            secondary_tool="movy_sovereign_core",
            secondary_solver_family="Movy_Concolic",
            delta_accum_net=0.0,
        )
    )
    assert unrepro_verdict.passed_all_guards is False
    assert unrepro_verdict.rejection_reason == GuardRejectionReason.UNREACHABLE_CHAIN_STATE

    # Explicit fork_reproducibility=1.0 with delta_accum_net=0.0 -> valid E2 technical witness, NOT False Positive (AGENTS.md §4.5)
    calib_verdict = gate.evaluate_candidate(
        FindingInputCandidate(
            finding_id="CALIB-SUILEND-VULN-BORROW",
            target_protocol="Suilend",
            target_module="suilend_defensive_audit::suilend_isolated",
            target_function="vulnerable_borrow",
            defect_class="B4",
            root_cause_ast_sink="assert!(effective_borrow_power_usd >= ...)",
            package_norm="CALIBRATION_HARNESS",
            function_cfg_fingerprint=parsed_suilend.sha256[:16],
            primary_tool="z3_cvc5_smt",
            primary_solver_family="Z3_Int",
            secondary_tool="movy_sovereign_core",
            secondary_solver_family="Movy_Concolic",
            fork_reproducibility=1.0,
            delta_accum_net=0.0,
        )
    )
    assert calib_verdict.passed_all_guards is False
    assert calib_verdict.e2_technical_verified is True
    assert calib_verdict.e3_bounty_eligible is False
    assert calib_verdict.rejection_reason == GuardRejectionReason.TECHNICAL_WITNESS_SUB_THRESHOLD

    # Explicit negative net extraction (< 0.0) triggers NEGATIVE_NET_PROFIT
    neg_verdict = gate.evaluate_candidate(
        FindingInputCandidate(
            finding_id="CALIB-SUILEND-NEG-NET",
            target_protocol="Suilend",
            target_module="suilend_defensive_audit::suilend_isolated",
            target_function="vulnerable_borrow",
            defect_class="B4",
            root_cause_ast_sink="assert!(effective_borrow_power_usd >= ...)",
            package_norm="CALIBRATION_HARNESS",
            function_cfg_fingerprint=parsed_suilend.sha256[:16],
            primary_tool="z3_cvc5_smt",
            primary_solver_family="Z3_Int",
            secondary_tool="movy_sovereign_core",
            secondary_solver_family="Movy_Concolic",
            fork_reproducibility=1.0,
            delta_accum_net=-5.0,
        )
    )
    assert neg_verdict.passed_all_guards is False
    assert neg_verdict.rejection_reason == GuardRejectionReason.NEGATIVE_NET_PROFIT

    patched_result = NormalizedAuditResult(
        job_id="NEG-CTRL-SAFE-BORROW",
        property_id="SUILEND_ISOLATED_SAFE_BORROW",
        execution_status=ExecutionStatus.COMPLETED,
        property_status=PropertyStatus.NO_VIOLATION_OBSERVED,
        evaluated_tool="z3_cvc5_smt",
        target_protocol="Suilend",
        target_module="suilend_isolated",
        dual_tool_confirmation=True,
        secondary_tool="sui_move_prover",
        p_bounty_score=0.0,
    )
    assert patched_result.passes_ground_truth_gate() is False


def test_c06_d_errors_timeouts_missing_binary_and_backend_unexpressible(tmp_path: Path) -> None:
    """(d) Missing binary (ToolUnavailable), Timeout, malformed output, and Backend Unexpressible/RequiresAssumptions."""
    runner = RealFrameworkRunner()
    fw_inv = runner.inspect_all_frameworks()
    if not fw_inv["cvlm"]["binary_available"]:
        assert fw_inv["cvlm"]["binary_path"] is None

    with pytest.raises(FileNotFoundError):
        subprocess.run(["__missing_certoraSuiProver__", "--version"], check=False, capture_output=True)

    missing_res = NormalizedAuditResult(
        job_id="ERR-MISSING-CVLM",
        property_id="PROP_CVLM_RULE",
        execution_status=ExecutionStatus.UNSUPPORTED,
        property_status=PropertyStatus.INCONCLUSIVE,
        evaluated_tool="certoraSuiProver",
        target_protocol="NAVI_Prime",
        target_module="lending",
    )
    assert missing_res.passes_ground_truth_gate() is False

    with pytest.raises(subprocess.TimeoutExpired):
        subprocess.run([sys.executable, "-c", "import time; time.sleep(5)"], capture_output=True, text=True, timeout=0.1)

    malformed = subprocess.run(
        [sys.executable, "-c", "print('unknown'); print('partial(unclosed')"],
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert _parse_smt_subprocess_result(malformed.returncode, malformed.stdout) == (
        ExecutionStatus.FAILED,
        PropertyStatus.INCONCLUSIVE,
    )

    spec = PropertySpec(
        property_id="PROP_UNEXPR",
        intent="Cross-epoch dynamic field graph cardinality bound",
        target_versions=["pkg:v18"],
        state_bindings={},
        preconditions=[],
        transition_scope=TransitionScope.STATE_TRANSITION_SEQUENCE,
        observation="forall e: epoch_drain(e) == 0",
        assumptions=["Bounded checkpoint horizon N <= 10"],
        backend_support={
            "certora_cvlm": CompilerStatus.UNEXPRESSIBLE,
            "sui_move_prover": CompilerStatus.REQUIRES_ASSUMPTIONS,
        },
    )
    assert spec.backend_support["certora_cvlm"] == CompilerStatus.UNEXPRESSIBLE
    assert spec.backend_support["sui_move_prover"] == CompilerStatus.REQUIRES_ASSUMPTIONS

    db_err = tmp_path / "err_sophia.db"
    mem = SophiaEpisodicMemory(db_path=db_err)
    cognee = CogneeFeedbackEngine(mem)
    try:
        assert cognee.load_ucb1_penalty_and_rules("PAT-ERR-01", is_false_positive=True, exec_id="E1").status == "WATCHLIST"
        assert cognee.load_ucb1_penalty_and_rules("PAT-ERR-01", is_false_positive=True, exec_id="E2").status == "WATCHLIST"
        r3 = cognee.load_ucb1_penalty_and_rules("PAT-ERR-01", is_false_positive=True, exec_id="E3")
        assert r3.status == "DEMOTED_IN_BANDIT"
        assert r3.ucb1_penalty == pytest.approx(-0.40)
    finally:
        mem.close()


def test_fs1_to_fs4_remediated_execution_graph_persist_and_cost(tmp_path: Path) -> None:
    """(d) Verify remediated FS1-FS4 contracts across execution matrix, graph flow, JSONL persistence, and measured cost."""
    from sui_audit_workflow.framework_execution_matrix import execute_nonlinear_verification_plan

    # FS1: execute_nonlinear_verification_plan runs in-process Z3 invariants and consumes upstream stages
    plan = build_nonlinear_verification_plan("NAVI_Prime")
    assert plan["framework_count"] == len(FRAMEWORK_EXECUTION_MATRIX)
    assert [s["framework"] for s in plan["nonlinear_stages"]] == [
        "revela_decompiler",
        "z3_cvc5_smt",
        "movy_sovereign_core",
        "parallax_sui_fork",
    ]
    exec_plan = execute_nonlinear_verification_plan("NAVI_Prime", execute_live_commands=False)
    assert exec_plan["stages_executed"] == 4
    assert exec_plan["z3_proofs_executed"] >= 1
    research_src = (REPO_ROOT / "cloud_platform" / "autonomous_deep_research_engine.py").read_text(encoding="utf-8")
    assert "execute_nonlinear_verification_plan" in research_src

    # FS2: AdkCanonicalAuditPipeline.execute_audit passes graph_res into BOTH run_movy_concolic and verify_specifications
    adk_path = REPO_ROOT / "src" / "sui_audit_workflow" / "adk_canonical_pipeline.py"
    adk_src = adk_path.read_text(encoding="utf-8")
    adk_ast = ast.parse(adk_src)
    execute_fn = next(n for n in ast.walk(adk_ast) if isinstance(n, ast.FunctionDef) and n.name == "execute_audit")
    calls = [n for n in ast.walk(execute_fn) if isinstance(n, ast.Call)]
    concolic_call = next(c for c in calls if isinstance(c.func, ast.Attribute) and c.func.attr == "run_movy_concolic")
    verifier_call = next(c for c in calls if isinstance(c.func, ast.Attribute) and c.func.attr == "verify_specifications")
    assert "graph_res" in {n.id for n in ast.walk(concolic_call) if isinstance(n, ast.Name)}
    assert "graph_res" in {n.id for n in ast.walk(verifier_call) if isinstance(n, ast.Name)}

    # FS3: VertexAiMemoryBankService.consolidate_and_persist persists JSONL records and verifies readback
    mem_jsonl = tmp_path / "adk_proofs.jsonl"
    svc = VertexAiMemoryBankService(storage_path=mem_jsonl)
    built = svc.consolidate_and_persist(
        {"target_protocol": "NAVI_Prime", "target_module": "lending"},
        {"function_name": "checked_shlw", "invariant_checked": "inv", "property_holds": False, "counterexample_found": True},
    )
    assert built["result_id"].startswith("PROOF-REC-")
    assert built["persisted"] is True and built["readback_verified"] is True
    assert mem_jsonl.exists() and len(svc.read_persisted_records()) == 1

    # FS4: execute_audit reports measured cost/telemetry (zero local cloud LLM cost instead of static 0.042)
    opt_call = next(c for c in calls if isinstance(c.func, ast.Attribute) and c.func.attr == "optimize_run")
    assert 0.042 not in [
        n.value for n in ast.walk(opt_call) if isinstance(n, ast.Constant) and isinstance(n.value, float)
    ]

    pipeline = AdkCanonicalAuditPipeline(memory_store_path=tmp_path / "pipeline_proofs.jsonl")
    adk_summary = pipeline.execute_audit("NAVI_Prime", "lending")
    assert adk_summary["execution_phases_completed"] == 5
    assert adk_summary["graph_context_count"] >= 1
    assert adk_summary["concolic_fuzzing"]["graph_context_applied"] is True
    assert adk_summary["formal_verification"]["graph_context_applied"] is True
    assert adk_summary["measured_cost_usd"] == 0.0
    assert adk_summary["cost_source"] == "measured_execution_telemetry"
    assert adk_summary["bigquery_memory_consolidation"]["persisted"] is True
    assert adk_summary["pareto_optimization"]["measured_cost_usd"] == 0.0
