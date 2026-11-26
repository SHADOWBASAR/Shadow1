"""Regression tests for PKG-22E missing edge_memory functions:
1. Sophia III: STALE provenance enforcement on lookup/should_skip_mission, invalidate_upgrade, and provenance stats.
2. EdgeRecoveryLoop: full provenance propagation on record() + Sophia STALE cascade on invalidate_upgrade().
3. GraphnosisEngine: atomic locked save_engram(), BFS reconcile_verdict(), and export_feedback_priorities().
4. CogneeEclFeedbackEngine: synthetic/test arm hygiene filter and SQLite cognee_fp_penalties sync.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from edge_memory.cognee_ecl_feedback import CogneeEclFeedbackEngine
from edge_memory.graphnosis_engine import AssertionStatus, GraphnosisEngine
from edge_memory.recovery_loop import EdgeRecoveryLoop, RecoveryMission, RoleBinding
from edge_memory.sophia_episodic_memory import SophiaEpisodicMemory


def test_sophia_lookup_respects_stale_provenance_and_invalidate_upgrade(tmp_path: Path) -> None:
    db_path = tmp_path / "sophia_stale.db"
    with SophiaEpisodicMemory(str(db_path)) as mem:
        ep = mem.record_episode(
            topology_hash="topo_v1",
            invariant_id="HP-02",
            target_descriptor="suilend::flash::borrow",
            verdict="dead_end_refuted",
            confidence=0.9,
            notes="Refuted on v1",
            package_digest="0xpkg_v1",
            object_id="0xpool_v1",
            tool_version="movy-0.0.4",
        )
        skip_before, hit_before, _ = mem.should_skip_mission("topo_v1", "HP-02")
        assert skip_before is True
        assert hit_before is not None and hit_before.episode_id == ep.episode_id

        invalidated = mem.invalidate_upgrade("0xpkg_v1", "0xpkg_v2")
        assert invalidated == [ep.episode_id]

        # Once STALE, lookup/should_skip_mission must NOT return or suppress the mission
        skip_after, hit_after, _ = mem.should_skip_mission("topo_v1", "HP-02")
        assert skip_after is False
        assert hit_after is None

        # Explicit include_stale=True still surfaces the preserved historical episode
        stale_hit, _ = mem.lookup("topo_v1", "HP-02", include_stale=True)
        assert stale_hit is not None and stale_hit.episode_id == ep.episode_id

        stats = mem.get_statistics()
        assert stats["total_episodes"] == 1
        assert stats["provenance_count"] == 1
        assert stats["stale_count"] == 1
        assert stats["historical_unverified_count"] == 0


def test_recovery_loop_propagates_provenance_and_sophia_stale_on_upgrade(tmp_path: Path) -> None:
    m_v1 = RecoveryMission("m1", "cfg", "CAP-01", "0xdig_v1", "movy_fuzz", "pol1", "movy004", 341905794)
    binding = RoleBinding("edge_supervisor", "jetson", "jetson")
    with EdgeRecoveryLoop(tmp_path, binding) as loop:
        rec = loop.record(
            m_v1,
            {
                "execution_status": "SUCCESS",
                "property_status": "CONTRADICTED",
                "run_id": "run-1",
                "evidence_uri": "fixture://run-1",
            },
        )
        assert rec["recorded"] is True
        ep_id = rec["episode_id"]

        inv_res = loop.invalidate_upgrade("0xdig_v1", "0xdig_v2")
        assert ep_id in inv_res["sophia_stale_episodes"]

    with sqlite3.connect(tmp_path / "asi_arch_memory.db") as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT package_digest, tool_version, source_ref, assertion_status, superseded_by "
            "FROM sophia_episode_provenance WHERE episode_id = ?",
            (ep_id,),
        ).fetchone()
        assert row is not None
        assert row["package_digest"] == "0xdig_v1"
        assert row["tool_version"] == "movy004"
        assert row["source_ref"] == "edge_recovery_loop"
        assert row["assertion_status"] == "STALE"
        assert row["superseded_by"] == "0xdig_v2"


def test_graphnosis_atomic_save_reconcile_verdict_and_export_priorities(tmp_path: Path) -> None:
    gai_path = tmp_path / "graphnosis.gai"
    eng = GraphnosisEngine(file_path=str(gai_path))
    eng.add_node("PKG:v1", "Package", "Cetus v1", package_version="0xpkg_v1")
    eng.add_node("FN:swap", "Function", "cetus::pool::swap", properties={"package_id": "PKG:v1"})
    eng.add_node("FN:oracle", "Function", "pyth::get_price", properties={"package_id": "PKG:v2"})

    eng.create_assertion("ASST-1", "FN:swap", "checked_shlw overflow guard", AssertionStatus.EXTRACTED, confidence=0.95)
    eng.create_assertion("ASST-2", "FN:oracle", "clock staleness check", AssertionStatus.EXTRACTED, confidence=0.80)

    # EXTRACTED -> TESTED -> CONFIRMED via multi-hop VALID_TRANSITIONS BFS
    assert eng.reconcile_verdict("ASST-1", AssertionStatus.CONFIRMED, reason="z3_witness", confidence=0.99)
    assert eng.assertions["ASST-1"].status == AssertionStatus.CONFIRMED
    assert eng.reconcile_verdict("ASST-2", AssertionStatus.CONTRADICTED, reason="refuted_fp")
    assert eng.assertions["ASST-2"].status == AssertionStatus.CONTRADICTED

    exported = eng.export_feedback_priorities()
    assert exported["priority_subjects"] == ["FN:swap"]
    assert exported["contradicted_assertion_ids"] == ["ASST-2"]
    assert exported["stale_assertion_ids"] == []
    assert exported["status_breakdown"] == {"CONFIRMED": 1, "CONTRADICTED": 1}

    assert eng.save_engram() is True
    assert gai_path.exists()
    assert not (tmp_path / "graphnosis.writer.lock").exists()
    reloaded = GraphnosisEngine(file_path=str(gai_path))
    assert reloaded.assertions["ASST-1"].status == AssertionStatus.CONFIRMED
    assert json.loads(gai_path.read_text(encoding="utf-8"))["format"] == "Graphnosis-GAI-v1"


def test_cognee_filters_test_arms_and_syncs_with_sqlite(tmp_path: Path) -> None:
    fb_path = tmp_path / "cognee_feedback.json"
    db_path = tmp_path / "asi_arch_memory.db"

    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE cognee_fp_penalties (
                strategy_arm TEXT PRIMARY KEY,
                cumulative_penalty REAL,
                consecutive_contradictions INTEGER,
                updated_at REAL,
                pattern_code TEXT,
                fp_count INTEGER NOT NULL DEFAULT 0,
                ucb1_penalty REAL NOT NULL DEFAULT 0.0,
                status TEXT NOT NULL DEFAULT 'ACTIVE',
                last_updated TEXT NOT NULL DEFAULT '',
                last_harness_hint TEXT NOT NULL DEFAULT ''
            );
            """
        )
        conn.execute(
            "INSERT INTO cognee_fp_penalties (strategy_arm, cumulative_penalty, consecutive_contradictions, updated_at) "
            "VALUES ('test_pause_arm_rust', -0.4, 57, 100.0), "
            "('mock_arm_skip', -0.35, 3, 100.0), "
            "('Movy_Fuzzer', -0.18, 2, 100.0), "
            "('Sui_Move_Prover', -0.75, 4, 100.0);"
        )
        conn.commit()

    eng = CogneeEclFeedbackEngine(storage_path=str(fb_path))
    eng.strategy_penalties["dummy_legacy_arm"] = -0.4
    eng.strategy_penalties["Knowdit_Semantics"] = -0.15

    sync_res = eng.sync_with_sqlite(db_path, write_back_to_sqlite=True)
    assert "Movy_Fuzzer" in sync_res["imported_arms"]
    assert "Sui_Move_Prover" in sync_res["imported_arms"]
    assert sync_res["ignored_test_arms"] == ["mock_arm_skip", "test_pause_arm_rust"]

    prod = eng.get_production_penalties()
    assert prod == {
        "Knowdit_Semantics": -0.15,
        "Movy_Fuzzer": -0.18,
        "Sui_Move_Prover": -0.4,  # Clamped to [-0.40, 0.0]
    }
    assert "test_pause_arm_rust" not in prod
    assert "dummy_legacy_arm" not in prod

    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT cumulative_penalty FROM cognee_fp_penalties WHERE strategy_arm = 'Knowdit_Semantics'"
        ).fetchone()
        assert row is not None and row[0] == -0.15
