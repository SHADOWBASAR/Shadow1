"""PKG-16 regression tests: Python cognitive system bridges (P-1..P-6) and OpenClaw model-router/gpt-6.2-astra alignment."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from edge_memory.cognee_ecl_pipeline import CogneeEclPipeline
from edge_memory.sophia_episodic_memory import SophiaEpisodicMemory, SophiaMissionKey
from scripts import movy_dual_solver_sync_orchestrator as orchestrator
from scripts.shadow_movy_l0_l9_engine import MovyOfflineEngine, PINNED_CHECKPOINT
from src.sui_audit_workflow.openclaw_sol_client import (
    MODEL_GPT62_ASTRA_ID,
    MODEL_ROUTER_ID,
    OpenClawSolClient,
    PROFILE_SHADOW_FOUNDRY,
    PROFILE_SHADOW_FOUNDRY_ASTRA,
    is_active_openclaw_model,
    resolve_openclaw_profile,
)


def _create_sample_move_pkg(root: Path) -> Path:
    pkg_dir = root / "cetus_clmm"
    src_dir = pkg_dir / "sources"
    src_dir.mkdir(parents=True, exist_ok=True)
    (pkg_dir / "Move.toml").write_text('[package]\nname = "cetus_clmm"\n', encoding="utf-8")
    (src_dir / "pool.move").write_text(
        """
        module cetus_clmm::pool {
            public struct Pool has key {
                id: UID,
                reserve: u64,
            }
            public struct FlashReceipt {
                amount: u64,
            }
            public fun flash_swap(pool: &mut Pool, clock: &Clock, amount: u64): FlashReceipt {
                let _ts = clock::timestamp_ms(clock);
                let fee = (amount / 1000) * 3;
                pool.reserve = pool.reserve + fee;
                FlashReceipt { amount }
            }
            public fun repay_flash_swap(pool: &mut Pool, receipt: FlashReceipt) {
                let FlashReceipt { amount } = receipt;
                pool.reserve = pool.reserve + amount;
            }
        }
        """,
        encoding="utf-8",
    )
    return pkg_dir


def test_pkg16_python_bridges_4maps_nonlinear_asi_sophia_readonly_and_cognee(tmp_path: Path) -> None:
    """Verify P-1..P-5 in run_autonomous_non_triplet_cycle without modifying any disk Kùzu/Sophia DBs."""
    pkg_dir = _create_sample_move_pkg(tmp_path / "targets")
    workdir = tmp_path / "engine_work"
    shm_dir = tmp_path / "shm_ipc"
    sophia_db = tmp_path / "sophia_ro_test.db"
    cognee_json = tmp_path / "cognee_feedback.json"

    # Seed Sophia with one dead_end_refuted 6-tuple MissionKey for cetus_clmm's first invariant
    from src.sui_audit_workflow.combinatorics_engine import synthesize_adaptive_non_triplet_missions

    probe_synth = synthesize_adaptive_non_triplet_missions(targets=["cetus_clmm"], include_canonical_pools=False)
    refuted_inv_id = str(probe_synth["by_target"]["cetus_clmm"]["invariants"][0]["invariant_id"])
    cetus_pkg_id = str(probe_synth["by_target"]["cetus_clmm"]["package_id"])
    cetus_mod = str(probe_synth["by_target"]["cetus_clmm"]["target_module"])

    km_probe = MovyOfflineEngine(
        workdir=str(workdir),
        shm_dir=str(shm_dir),
        search_paths=[],
        run_movy_campaigns=False,
    ).load_five_knowledge_stores_and_domain_patterns()
    corpus_digest = str(km_probe.get("codewissen_projection", {}).get("source_sha256") or "pkg16_non_triplet")

    with SophiaEpisodicMemory(db_path=str(sophia_db)) as mem:
        mk = SophiaMissionKey(
            package_digest=cetus_pkg_id,
            checkpoint_or_state_hash=str(PINNED_CHECKPOINT),
            property_id=refuted_inv_id,
            object_type_binding_hash=cetus_mod,
            seed_corpus_digest=corpus_digest,
            tool_policy_version="movy_v0.0.4",
        )
        mem.record_episode_for_mission_key(
            mission_key=mk,
            target_descriptor="cetus_clmm::refuted",
            verdict="dead_end_refuted",
            confidence=0.95,
            notes="PKG-16 test refuted dead-end",
        )

    # Record file hash before read-only check so we prove ZERO writes to Sophia DB
    with sqlite3.connect(str(sophia_db)) as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
    sophia_bytes_before = hashlib.sha256(sophia_db.read_bytes()).hexdigest()

    # Seed Cognee ECL contradiction penalty in [-0.40, -0.15] for navi_prime
    cognee = CogneeEclPipeline(storage_path=str(cognee_json))
    cognee.execute_ecl_cycle(
        {
            "run_id": "PKG16-CONTRADICTION-1",
            "target_package": "navi_prime",
            "target_module": "lending",
            "target_function": "liquidation_call",
            "tool_name": "movy_fuzz",
            "execution_status": "SUCCESS",
            "property_status": "CONTRADICTED",
            "error_message": "Counterexample found under emergency pause state.",
        },
        strategy_arm="navi_prime",
    )
    pen = cognee.get_strategy_penalty("navi_prime")
    assert -0.40 <= pen <= -0.15

    engine = MovyOfflineEngine(
        workdir=str(workdir),
        shm_dir=str(shm_dir),
        search_paths=[str(pkg_dir.parent)],
        run_movy_campaigns=False,
        sophia_db_path=str(sophia_db),
        cognee_feedback_path=str(cognee_json),
    )

    rep = engine.run_autonomous_non_triplet_cycle([str(pkg_dir)], {})

    # P-1: In-memory 4-Maps snapshot built with causal/economic telemetry
    assert rep["four_maps"]["in_memory_only"] is True
    assert len(rep["four_maps"]["snapshot_sha256"]) == 64
    assert rep["four_maps"]["module_count"] >= 1
    assert rep["four_maps"]["causal_edges_count"] >= 1

    # P-2: NonlinearGraphEngine loop amplification & insolvency cascade
    assert rep["nonlinear_graph"]["pool_boost_factors"]["cetus_clmm"] > 1.0
    assert rep["nonlinear_graph"]["insolvency_cascade"]["participating_cycles_count"] >= 1

    # P-3: ASI-Arch fitness + ADK KnowledgeIsolationManager
    assert rep["adk_isolation_manager"]["active"] is True
    assert set(rep["adk_isolation_manager"]["stores"]) == {
        "dokuwissen",
        "codewissen",
        "laufzeitwissen",
        "verifikationswissen",
        "graphwissen",
    }
    assert rep["asi_arch_fitness"]["targets_scored"] >= 9
    assert rep["asi_arch_fitness"]["mean_composite_score"] > 0.0

    # P-5a: Sophia read-only filter skipped the refuted mission AND left source DB bytes untouched
    assert rep["sophia_readonly_filter"]["read_only"] is True
    assert rep["sophia_readonly_filter"]["skipped_count"] == 1
    assert rep["sophia_readonly_filter"]["skipped_missions"][0]["invariant_id"] == refuted_inv_id
    sophia_bytes_after = hashlib.sha256(sophia_db.read_bytes()).hexdigest()
    assert sophia_bytes_after == sophia_bytes_before

    # P-5b: Cognee penalty applied to navi_prime (and bounded to [-0.40, -0.15])
    assert -0.40 <= rep["cognee_penalties"]["navi_prime"] <= -0.15
    assert rep["cognee_penalties"]["cetus_clmm"] == 0.0

    cetus_ctrl = json.loads((shm_dir / "movy_control_cetus_clmm.json").read_text(encoding="utf-8"))
    navi_ctrl = json.loads((shm_dir / "movy_control_navi_prime.json").read_text(encoding="utf-8"))
    assert all(inv["invariant_id"] != refuted_inv_id for inv in cetus_ctrl["invariants"])
    assert cetus_ctrl["four_maps_snapshot_sha256"] == rep["four_maps"]["snapshot_sha256"]
    assert cetus_ctrl["nonlinear_boost_factor"] > 1.0
    assert -0.40 <= navi_ctrl["cognee_strategy_penalty"] <= -0.15
    assert navi_ctrl["asi_arch_fitness"]["composite_score"] > 0.0


def test_pkg16_movy_control_merge_preserves_pkg14_fields(tmp_path: Path) -> None:
    """Verify P-6: 60s orchestrator generate_target_movy_controls merges and preserves PKG-14/PKG-16 fields."""
    ipc_dir = tmp_path / "ipc"
    runs_dir = tmp_path / "runs"
    oracles_dir = ipc_dir / "oracles"
    oracles_dir.mkdir(parents=True)
    runs_dir.mkdir(parents=True)

    oracle_file = oracles_dir / "shadow_oracle_cetus_clmm.move"
    oracle_file.write_text("module shadow_oracle::shadow_oracle_cetus_clmm {}\n", encoding="utf-8")

    seeded_ctrl = {
        "schema_version": "shadow-movy-ipc-v1",
        "non_triplet_mode": True,
        "triplet_constraint_removed": True,
        "kuzu_hints": ["W3_ROUNDING_FARM:clmm_math::compute_swap_step"],
        "ptb_commands": ["cetus_clmm::pool::flash_swap", "cetus_clmm::pool::repay_flash_swap"],
        "auto_combos": [{"combo_id": "COMBO-K2-FLASH-CETUS_CLMM-SUILEND", "protocols": ["cetus_clmm", "suilend"]}],
        "invariants": [{"invariant_id": "INV-CETUS-001", "category": "rounding_precision_asymmetry"}],
        "extra_oracle_source": str(oracle_file),
        "grounded_smt_files": [str(ipc_dir / "grounded_smt_queue" / "cetus_clmm__INV-CETUS-001.smt2")],
        "asi_arch_fitness": {"composite_score": 0.6125},
        "four_maps_snapshot_sha256": "abcd" * 16,
        "cognee_strategy_penalty": -0.15,
    }
    ctrl_path = ipc_dir / "movy_control_cetus_clmm.json"
    ctrl_path.write_text(json.dumps(seeded_ctrl), encoding="utf-8")

    written = orchestrator.generate_target_movy_controls(
        ipc_dir=str(ipc_dir),
        movy_runs_dir=str(runs_dir),
        solver_witnesses_path=str(ipc_dir / "missing_witnesses.json"),
    )
    assert "cetus_clmm" in written
    assert "navi_prime" in written
    assert "suilend" in written
    assert "scallop_protocol" in written
    assert "x_oracle" in written
    assert "turbos_bucket_aftermath" in written

    merged = json.loads(ctrl_path.read_text(encoding="utf-8"))
    assert merged["non_triplet_mode"] is True
    assert merged["triplet_constraint_removed"] is True
    for inv in seeded_ctrl["invariants"]:
        assert inv in merged["invariants"]
    assert merged["auto_combos"] == seeded_ctrl["auto_combos"]
    assert merged["extra_oracle_source"] == str(oracle_file)
    assert merged["grounded_smt_files"] == seeded_ctrl["grounded_smt_files"]
    for hint in seeded_ctrl["kuzu_hints"]:
        assert hint in merged["kuzu_hints"]
    assert merged["ptb_commands"] == seeded_ctrl["ptb_commands"]
    assert merged["asi_arch_fitness"] == seeded_ctrl["asi_arch_fitness"]
    assert merged["four_maps_snapshot_sha256"] == seeded_ctrl["four_maps_snapshot_sha256"]


def test_pkg16_openclaw_client_supports_model_router_and_gpt62_astra(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify openclaw_sol_client.py supports shadow-foundry/model-router and shadow-foundry/gpt-6.2-astra."""
    client = OpenClawSolClient()
    assert client.default_profile == PROFILE_SHADOW_FOUNDRY
    assert client.default_model == MODEL_ROUTER_ID
    assert OpenClawSolClient.PRIMARY_PROFILES == (PROFILE_SHADOW_FOUNDRY, PROFILE_SHADOW_FOUNDRY_ASTRA)

    assert resolve_openclaw_profile("model-router")["openclaw_model_id"] == MODEL_ROUTER_ID
    assert resolve_openclaw_profile("shadow-foundry/model-router")["profile"] == PROFILE_SHADOW_FOUNDRY
    assert resolve_openclaw_profile("gpt-6.2-astra")["openclaw_model_id"] == MODEL_GPT62_ASTRA_ID
    assert resolve_openclaw_profile("gpt62astra/gpt-6.2-astra")["profile"] == PROFILE_SHADOW_FOUNDRY_ASTRA
    assert resolve_openclaw_profile("gpt-6-astra")["profile"] == PROFILE_SHADOW_FOUNDRY_ASTRA

    assert is_active_openclaw_model("shadow-foundry/model-router") is True
    assert is_active_openclaw_model("shadow-foundry/gpt-6.2-astra") is True
    assert is_active_openclaw_model("gpt62astra/gpt-6.2-astra") is True
    assert is_active_openclaw_model("google/gemini-4-argon") is False

    captured_calls: list[Dict[str, Any]] = []

    def _fake_mcp(tool_name: str, arguments: Dict[str, Any], timeout_seconds: int = 120) -> Dict[str, Any]:
        captured_calls.append({"tool": tool_name, "arguments": arguments})
        return {
            "status": "SUCCESS",
            "error": None,
            "raw_text": json.dumps({"reply": "ok", "thread_id": "t-1", "exit_code": 0}),
            "result": {},
        }

    monkeypatch.setattr(client, "execute_mcp_jsonrpc_call", _fake_mcp)

    res_router = client.query_model_router("Check Cetus CLMM invariants")
    assert res_router["status"] == "SUCCESS"
    assert res_router["profile"] == PROFILE_SHADOW_FOUNDRY
    assert res_router["openclaw_model_id"] == MODEL_ROUTER_ID

    res_astra = client.query_gpt62_astra("Synthesize multi-pool PTB")
    assert res_astra["status"] == "SUCCESS"
    assert res_astra["profile"] == PROFILE_SHADOW_FOUNDRY_ASTRA
    assert res_astra["openclaw_model_id"] == MODEL_GPT62_ASTRA_ID

    assert captured_calls[0]["arguments"]["profile"] == PROFILE_SHADOW_FOUNDRY
    assert captured_calls[1]["arguments"]["profile"] == PROFILE_SHADOW_FOUNDRY_ASTRA
