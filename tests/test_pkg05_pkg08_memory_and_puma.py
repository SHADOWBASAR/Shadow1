"""Regression tests for PKG-05 Part B (Kuzu writer lock + 796/101 sync) and PKG-08 (Sophia provenance + PUMA pre-validator)."""

from __future__ import annotations

import shutil
import sqlite3
import threading
import time
from pathlib import Path

import pytest

from edge_memory.kuzu_cpg_engine import KuzuCpgEngine, acquire_edge_writer_lock
from edge_memory.puma_symbolic_engine import PtbCommand, PumaSymbolicEngine, StructDef
from edge_memory.sophia_episodic_memory import (
    SophiaEpisodicMemory,
    SophiaMissionKey,
    backfill_episode_provenance,
)
from edge_memory.sync_unified_multi_graph import (
    build_796_missions,
    load_canonical_101_patterns,
    sync_all_stores,
    sync_kuzu_canonical_missions_and_patterns,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_SOPHIA_DB = REPO_ROOT / "data" / "memory" / "asi_arch_memory.db"
CATALOG_PATH = REPO_ROOT / "data" / "knowledge" / "advanced_domain_catalog.json"


# ---------------------------------------------------------------------------
# PKG-08 (F-15): Sophia Episode Provenance Write & Historical Backfill
# ---------------------------------------------------------------------------


def test_sophia_record_episode_always_writes_provenance(tmp_path: Path) -> None:
    db_path = tmp_path / "sophia_test.db"
    with SophiaEpisodicMemory(str(db_path)) as mem:
        ep = mem.record_episode(
            topology_hash="topo_abc_123",
            invariant_id="ARITH-03",
            target_descriptor="cetus::clmm_math::checked_shlw",
            verdict="verified_pattern",
            confidence=1.0,
            notes="Verified overflow witness",
            package_digest="0x1eabed72",
            package_version="v1",
            object_id="0xpool_1",
            source_ref="unit_test",
            tool_version="movy-0.0.4",
        )
        mkey = SophiaMissionKey(
            package_digest="0xnavi_v17",
            checkpoint_or_state_hash="cp_100",
            property_id="ECON-11",
            object_type_binding_hash="0xobj_navi",
            seed_corpus_digest="seed_01",
            tool_policy_version="v13-movy-0.0.4",
        )
        ep_mk = mem.record_episode_for_mission_key(
            mkey,
            target_descriptor="navi::logic::execute_liquidation",
            verdict="dead_end_refuted",
            confidence=0.95,
            notes="Refuted candidate",
        )

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        row1 = conn.execute(
            "SELECT * FROM sophia_episode_provenance WHERE episode_id = ?",
            (ep.episode_id,),
        ).fetchone()
        assert row1 is not None
        assert row1["package_digest"] == "0x1eabed72"
        assert row1["package_version"] == "v1"
        assert row1["object_id"] == "0xpool_1"
        assert row1["source_ref"] == "unit_test"
        assert row1["tool_version"] == "movy-0.0.4"
        assert row1["assertion_status"] == "CONFIRMED"

        row2 = conn.execute(
            "SELECT * FROM sophia_episode_provenance WHERE episode_id = ?",
            (ep_mk.episode_id,),
        ).fetchone()
        assert row2 is not None
        assert row2["package_digest"] == "0xnavi_v17"
        assert row2["object_id"] == "0xobj_navi"
        assert row2["tool_version"] == "v13-movy-0.0.4"
        assert row2["assertion_status"] == "CONTRADICTED"


def test_sophia_backfill_episode_provenance_idempotent_on_snapshot_copy(tmp_path: Path) -> None:
    if not SOURCE_SOPHIA_DB.exists():
        pytest.skip("data/memory/asi_arch_memory.db not present")

    scratch_db = tmp_path / "asi_arch_memory_copy.db"
    shutil.copy2(SOURCE_SOPHIA_DB, scratch_db)

    with sqlite3.connect(scratch_db) as conn:
        ep_count = conn.execute("SELECT COUNT(*) FROM sophia_episodes").fetchone()[0]
        prov_before = conn.execute("SELECT COUNT(*) FROM sophia_episode_provenance").fetchone()[0]
        assert ep_count >= 5418
        if prov_before > 0:
            conn.execute("DELETE FROM sophia_episode_provenance")
            conn.commit()
            prov_before = conn.execute("SELECT COUNT(*) FROM sophia_episode_provenance").fetchone()[0]
        assert prov_before == 0

    first = backfill_episode_provenance(db_path=str(scratch_db))
    assert first["episodes_total"] == ep_count
    assert first["provenance_before"] == 0
    assert first["inserted_count"] == ep_count
    assert first["provenance_after"] >= 5418
    assert first["provenance_after"] == ep_count

    with sqlite3.connect(scratch_db) as conn:
        conn.row_factory = sqlite3.Row
        prov_count = conn.execute("SELECT COUNT(*) FROM sophia_episode_provenance").fetchone()[0]
        assert prov_count >= 5418
        assert prov_count == ep_count
        sample = conn.execute(
            "SELECT package_digest, source_ref, assertion_status FROM sophia_episode_provenance LIMIT 5"
        ).fetchall()
        assert len(sample) == 5
        for row in sample:
            assert row["package_digest"] == "historical_unverified_digest"
            assert row["source_ref"] == "historical_unverified_digest"
            assert row["assertion_status"] == "HYPOTHESIZED"

    # Re-running backfill must be strictly idempotent and non-destructive
    second = backfill_episode_provenance(db_path=str(scratch_db))
    assert second["inserted_count"] == 0
    assert second["provenance_after"] == ep_count


def test_sophia_backfill_preserves_existing_provenance_rows(tmp_path: Path) -> None:
    db_path = tmp_path / "mixed_prov.db"
    with SophiaEpisodicMemory(str(db_path)) as mem:
        ep_with_prov = mem.record_episode(
            topology_hash="topo_keep",
            invariant_id="CAP-01",
            target_descriptor="typus::oracle::update_v2",
            verdict="verified_pattern",
            confidence=1.0,
            notes="Keep existing provenance",
            package_digest="0xreal_digest",
            source_ref="live_verifier",
        )
        # Simulate a legacy episode inserted without provenance
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                """
                INSERT INTO sophia_episodes (
                    episode_id, topology_hash, invariant_id, target_descriptor,
                    verdict, confidence, tokens_saved_estimate, hit_count,
                    created_at, notes, cot_trajectory, negative_cache
                ) VALUES ('EP-LEGACY-001', 'topo_legacy', 'HP-02', 'suilend::flash', 'verified_pattern', 0.9, 0, 1, '2026-10-01T00:00:00Z', 'legacy', NULL, 0)
                """
            )
            conn.commit()
        res = mem.backfill_episode_provenance()
        assert res["inserted_count"] == 1
        assert res["provenance_after"] == 2

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        kept = conn.execute(
            "SELECT * FROM sophia_episode_provenance WHERE episode_id = ?",
            (ep_with_prov.episode_id,),
        ).fetchone()
        assert kept["package_digest"] == "0xreal_digest"
        assert kept["source_ref"] == "live_verifier"
        assert kept["assertion_status"] == "CONFIRMED"

        backfilled = conn.execute(
            "SELECT * FROM sophia_episode_provenance WHERE episode_id = 'EP-LEGACY-001'"
        ).fetchone()
        assert backfilled is not None
        assert backfilled["package_digest"] == "historical_unverified_digest"
        assert backfilled["source_ref"] == "historical_unverified_digest"


# ---------------------------------------------------------------------------
# PKG-08 (F-08): PUMA Deterministic Candidate Pre-Validator
# ---------------------------------------------------------------------------


def test_puma_validate_candidate_invariants_metta_rules() -> None:
    engine = PumaSymbolicEngine()
    assert "is-hot-potato" in engine.parsed_metta_rules
    assert "can-public-transfer" in engine.parsed_metta_rules

    candidates = [
        # 0. Valid Hot-Potato produced and consumed in same PTB
        {
            "candidate_id": "CAND-HP-VALID",
            "struct_def": StructDef(name="FlashReceipt", abilities=set()),
            "ptb_commands": [
                PtbCommand(0, "MoveCall", "navi_prime", "borrow_flash", ["1000"], ["FlashReceipt"]),
                PtbCommand(1, "MoveCall", "navi_prime", "repay_flash", ["FlashReceipt", "1005"], []),
            ],
        },
        # 1. Invalid Hot-Potato leaked without consumption
        {
            "candidate_id": "CAND-HP-LEAK",
            "struct_name": "FlashReceipt",
            "abilities": [],
            "ptb_commands": [
                {
                    "command_index": 0,
                    "command_type": "MoveCall",
                    "target_module": "suilend",
                    "target_function": "flash_borrow",
                    "arguments": ["500"],
                    "produces_output": ["FlashReceipt"],
                }
            ],
        },
        # 2. Invalid Hot-Potato carrying `drop` ability
        {
            "candidate_id": "CAND-HP-DROP",
            "kind": "hot_potato",
            "struct_name": "BuggyReceipt",
            "abilities": ["drop"],
        },
        # 3. Invalid public_transfer on `key`-only struct lacking `store`
        {
            "candidate_id": "CAND-PUB-TRANSFER-FAIL",
            "struct_name": "AdminCap",
            "abilities": ["key"],
            "transfer_function": "sui::transfer::public_transfer",
        },
        # 4. Valid public_transfer on `key + store` struct
        {
            "candidate_id": "CAND-PUB-TRANSFER-OK",
            "struct_name": "VaultTicket",
            "abilities": ["key", "store"],
            "transfer_function": "sui::transfer::public_transfer",
        },
        # 5. Invalid capability with `copy` ability
        {
            "candidate_id": "CAND-CAP-COPY",
            "kind": "capability",
            "struct_name": "DupAdminCap",
            "abilities": ["key", "copy"],
        },
        # 6. Invalid mixed unverified hypothesis context
        {
            "candidate_id": "CAND-HYGIENE-FAIL",
            "target_slice_ast": "public fun borrow() { /* unproven oracle bug */ }",
            "hypotheses": [{"claim": "unproven oracle bug", "status": "HYPOTHESIZED"}],
            "strict_segregation_flag": False,
        },
    ]

    results = engine.validate_candidate_invariants(candidates)
    assert len(results) == len(candidates)

    # Tuple unpacking + dict/attribute access parity
    ok0, rules0, reason0 = results[0]
    assert ok0 is True
    assert results[0]["is_valid"] is True
    assert "is-hot-potato" in rules0
    assert "validate-hot-potato-consumption" in rules0
    assert reason0 is None

    ok1, rules1, reason1 = results[1]
    assert ok1 is False
    assert "validate-hot-potato-consumption" in rules1
    assert reason1 is not None and "Hot potato dropped or leaked" in reason1

    ok2, rules2, reason2 = results[2]
    assert ok2 is False
    assert "is-hot-potato" in rules2
    assert reason2 is not None and "drop/store" in reason2

    ok3, rules3, reason3 = results[3]
    assert ok3 is False
    assert "can-public-transfer" in rules3
    assert "validate-transfer-safety" in rules3
    assert reason3 is not None and "validate-transfer-safety" in reason3

    ok4, rules4, reason4 = results[4]
    assert ok4 is True
    assert "can-public-transfer" in rules4
    assert "validate-transfer-safety" in rules4
    assert reason4 is None

    ok5, _, reason5 = results[5]
    assert ok5 is False
    assert reason5 is not None and "copy" in reason5

    ok6, rules6, reason6 = results[6]
    assert ok6 is False
    assert "validate-context-hygiene" in rules6
    assert reason6 is not None


# ---------------------------------------------------------------------------
# PKG-05 Part B.1 (F-04): Kùzu Writer Lock Thread + Process Hardening
# ---------------------------------------------------------------------------


def test_acquire_edge_writer_lock_serializes_threads_and_supports_same_thread_reentrancy(
    tmp_path: Path,
) -> None:
    lock_path = tmp_path / "edge_recovery.writer.lock"

    # 1. Same-thread reentrancy preserves lock until outermost exit
    with acquire_edge_writer_lock(lock_path, timeout_seconds=2.0):
        assert lock_path.exists()
        with acquire_edge_writer_lock(lock_path, timeout_seconds=2.0):
            assert lock_path.exists()
        assert lock_path.exists()
    assert not lock_path.exists()

    # 2. Multi-thread contention MUST serialize (no overlapping critical sections)
    active_count = 0
    max_active = 0
    errors: list[BaseException] = []
    guard = threading.Lock()

    def worker(idx: int) -> None:
        nonlocal active_count, max_active
        try:
            with acquire_edge_writer_lock(lock_path, timeout_seconds=5.0, retry_interval=0.01):
                with guard:
                    active_count += 1
                    max_active = max(max_active, active_count)
                time.sleep(0.03)
                with guard:
                    active_count -= 1
        except BaseException as exc:  # pragma: no cover - asserted empty below
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10.0)

    assert not errors
    assert max_active == 1
    assert not lock_path.exists()

    # 3. Timeout raises cleanly without leaking RLock when another thread holds lock
    entered = threading.Event()
    release = threading.Event()
    timeout_caught = False

    def holder() -> None:
        with acquire_edge_writer_lock(lock_path, timeout_seconds=2.0):
            entered.set()
            release.wait(timeout=2.0)

    t_holder = threading.Thread(target=holder)
    t_holder.start()
    assert entered.wait(timeout=2.0)
    try:
        with pytest.raises(TimeoutError):
            with acquire_edge_writer_lock(lock_path, timeout_seconds=0.15, retry_interval=0.02):
                pass
        timeout_caught = True
    finally:
        release.set()
        t_holder.join(timeout=2.0)

    assert timeout_caught
    assert not lock_path.exists()

    # 4. Stale dead-PID lock file is automatically cleaned up
    lock_path.write_text("99999999:1:1000.0", encoding="utf-8")
    with acquire_edge_writer_lock(lock_path, timeout_seconds=1.0):
        assert lock_path.exists()
    assert not lock_path.exists()


# ---------------------------------------------------------------------------
# PKG-05 Part B.2 (F-14): 796 Missions & 101 Domain Patterns Idempotent Sync
# ---------------------------------------------------------------------------


def test_sync_kuzu_prunes_stale_missions_to_796_and_syncs_101_patterns(tmp_path: Path) -> None:
    patterns_101 = load_canonical_101_patterns(CATALOG_PATH)
    assert len(patterns_101) == 101
    missions_796 = build_796_missions()
    assert len(missions_796) == 796

    db_path = tmp_path / "kuzu_db"
    # Seed a sentinel FunctionNode + 2 stale non-canonical MissionTripletNodes
    with KuzuCpgEngine(str(db_path), max_db_size_mb=128, reset_existing=False) as eng:
        eng.conn.execute(
            "MERGE (f:FunctionNode {id: 'FN-SENTINEL-KEEP'}) "
            "SET f.package_id = 'pkg', f.module_name = 'mod', f.function_name = 'keep_me', f.is_entry = true, f.visibility = 'public'"
        )
        for stale_id in ("MISSION-STALE-OLD-001", "MISSION-T1-002-A3-D4-B4"):
            eng.conn.execute(
                "MERGE (m:MissionTripletNode {id: $id}) "
                "SET m.tier = 'Old', m.channel = 'Betrag', m.producer = 'A1', "
                "m.propagator = 'B1', m.monetizer = 'F1', m.bounty_score = 0.5, m.oracle_rule = 'old'",
                {"id": stale_id},
            )
        res = sync_kuzu_canonical_missions_and_patterns(
            eng,
            patterns_101=patterns_101,
            missions_796=missions_796,
        )
        assert res["domain_patterns_merged"] == 101
        assert res["missions_merged"] == 796
        assert res["stale_missions_pruned"] == 2

    with KuzuCpgEngine(str(db_path), read_only=True) as ro:
        m_count = ro.query("MATCH (m:MissionTripletNode) RETURN count(m)")[0][0][0]
        p_count = ro.query("MATCH (p:DomainPatternNode) RETURN count(p)")[0][0][0]
        sentinel = ro.query("MATCH (f:FunctionNode {id: 'FN-SENTINEL-KEEP'}) RETURN count(f)")[0][0][0]
        assert m_count == 796
        assert p_count == 101
        assert sentinel == 1  # Non-destructive: unrelated nodes preserved


def test_sync_all_stores_idempotent_796_missions_and_101_patterns(tmp_path: Path) -> None:
    mem_dir = tmp_path / "memory"
    res1 = sync_all_stores(memory_dir=mem_dir, catalog_path=CATALOG_PATH)
    assert res1["canonical_counts"]["missions_4d"] == 796
    assert res1["canonical_counts"]["domain_patterns"] == 101
    assert res1["kuzu_db"]["counts"]["missions_4d"] == 796
    assert res1["kuzu_db"]["counts"]["domain_patterns"] == 101
    assert res1["sophia_sqlite"]["counts"]["domain_patterns"] == 101

    # Second run must remain strictly idempotent
    res2 = sync_all_stores(memory_dir=mem_dir, catalog_path=CATALOG_PATH)
    assert res2["kuzu_db"]["counts"]["missions_4d"] == 796
    assert res2["kuzu_db"]["counts"]["domain_patterns"] == 101
    assert res2["sophia_sqlite"]["counts"]["domain_patterns"] == 101
