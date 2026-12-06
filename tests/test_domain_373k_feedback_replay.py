"""Read-only real-corpus regression and isolated, persistent Sophia feedback replay."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from edge_memory.sync_unified_multi_graph import (
    DEFECT_CLASSES_30,
    MONETIZER_IDS,
    _classify_feedback_outcome,
    _collect_adaptive_30class_protocol_coupling,
    inventory_373740_function_defect_eval_space,
    is_calibration_finding_record,
    load_373740_function_defect_eval_space,
)
from src.sui_audit_workflow.knowledge_store import load_unified_vulnerability_knowledge

ROOT = Path(__file__).resolve().parents[1]


def test_full_real_source_inventory_and_bounded_runtime_are_distinct():
    inv = inventory_373740_function_defect_eval_space()
    assert inv["status"] == "SOURCE_READ_ONLY"
    assert inv["source_rows"] == 373740
    assert inv["unique_eval_vector_ids"] + inv["duplicate_eval_vector_ids"] == inv["source_rows"]
    assert inv["source_defect_class_count"] > 0
    loaded = load_373740_function_defect_eval_space(limit=25, gate_a_only=True)
    assert len(loaded) == 25
    assert all(r["gate_a_prioritized"] and r["is_production_non_test"] for r in loaded)
    assert len(DEFECT_CLASSES_30) == 30
    assert "F5" in MONETIZER_IDS and "E1" not in MONETIZER_IDS
    assert set(MONETIZER_IDS) == {c.class_id for c in DEFECT_CLASSES_30 if c.causal_role == "monetizer"}
    assert inv["source_defect_class_count"] == 30
    assert set(inv["source_defect_class_counts"]).isdisjoint({c.class_id for c in DEFECT_CLASSES_30})  # distinct taxonomies


def test_unified_knowledge_does_not_claim_373k_runtime_hydration():
    bundle = load_unified_vulnerability_knowledge(ROOT, use_cache=False)
    source = bundle["function_defect_source"]
    assert source["present"] is True
    assert source["source_rows"] is None
    assert source["runtime_rows_loaded"] == source["runtime_rows_used_by_target_match"] == 0
    assert bundle["counts"]["knowledge_stores_present"] == 5
    assert all(store["sha256_verified"] for store in bundle["knowledge_stores_5"].values())


def test_sophia_negative_and_calibration_feedback_replay_without_mock_stores(tmp_path):
    mem = tmp_path / "memory"
    mem.mkdir()
    # Actual SQLite engine and persisted rows; never open the live production DB for writing.
    with sqlite3.connect(mem / "asi_arch_memory.db") as conn:
        conn.execute("CREATE TABLE sophia_episodes (invariant_id TEXT, target_descriptor TEXT, verdict TEXT, confidence REAL, negative_cache INTEGER, notes TEXT)")
        conn.executemany("INSERT INTO sophia_episodes VALUES (?,?,?,?,?,?)", [
            ("A1", "Cetus::pool::swap", "dead_end_refuted", 0.9, 1, "A1"),
            ("B1", "Cetus::pool::swap", "CALIBRATION_ONLY", 0.9, 0, "B1"),
            ("F1", "Cetus::pool::swap", "VERIFIED_E2", 0.9, 0, "F1"),
        ])
    (mem / "verified_findings_ledger.jsonl").write_text("\n".join(json.dumps(row) for row in [
        {"protocol": "Cetus", "defect_class": "A1", "verdict": "dead_end_refuted"},
        {"protocol": "Cetus", "defect_class": "B1", "evidence_tier": "CALIBRATION_ONLY"},
        {"protocol": "Cetus", "defect_class": "F1", "verdict": "VERIFIED_E2"},
    ]) + "\n", encoding="utf-8")
    from edge_memory.sync_unified_multi_graph import PROTOCOLS_17
    idx = {p[1].lower(): i for i, p in enumerate(PROTOCOLS_17)}
    out = _collect_adaptive_30class_protocol_coupling(mem, mem, idx, [], [])
    assert out["source_counts"]["sophia_refutes"] == 1
    assert out["source_counts"]["sophia_supports"] == 1
    assert out["source_counts"]["ledger_refutes"] == 1
    assert out["source_counts"]["ledger_supports"] == 1
    assert out["class_refutes"]["A1"] > 0
    assert "B1" not in out["class_supports"]
    assert out["class_supports"]["F1"] > 0
    assert not is_calibration_finding_record({"verdict": "dead_end_refuted"})
    assert is_calibration_finding_record({"evidence_tier": "CALIBRATION_ONLY"})
    assert _classify_feedback_outcome("dead_end_refuted") is False
    assert _classify_feedback_outcome("VERIFIED_E2 CALIBRATION_ONLY") is None
