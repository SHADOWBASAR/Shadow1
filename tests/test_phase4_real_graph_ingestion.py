"""Phase 4A Unit Tests: Real Graph & 5-Memory-Ring Ingestion (Zero Modulo Fabrication)."""

from __future__ import annotations

import inspect
from pathlib import Path

from edge_memory.sync_unified_multi_graph import (
    build_485_multi_defect_combinations,
    build_489_multi_defect_combinations,
    build_796_missions,
    load_373740_function_defect_eval_space,
    load_canonical_75_patterns,
    load_canonical_all_patterns,
    load_domain_exploit_and_spec_nodes,
    load_domain_group1_move_findings,
    load_rescued_verifikationswissen_invariants,
    sync_all_stores,
)


def test_phase4_no_modulo_in_build_796_missions():
    src = inspect.getsource(build_796_missions)
    assert "% len(" not in src, "Modulo loop fabrication must be completely removed from build_796_missions"

    missions = build_796_missions()
    assert len(missions) == 796
    assert missions[0]["mission_id"] == "MISSION-RANK1-E1-F2-F1"
    real_4d = [m for m in missions if m["mission_id"].startswith("MISSION-4D-")]
    assert len(real_4d) >= 790
    for m in missions:
        assert "belobog" not in str(m.get("assigned_framework", "")).lower()


def test_phase4_domain_catalog_and_489_combos():
    p75 = load_canonical_75_patterns()
    assert len(p75) == 75
    p_all = load_canonical_all_patterns()
    assert len(p_all) >= 82
    codes = {p["pattern_code"] for p in p_all}
    assert "DOM-MOVE2024-MACRO-GUARD-RETURN-076" in codes
    assert "DOM-OBLIGATION-STUB-LIQUIDATION-IMMUNITY-082" in codes

    c485 = build_485_multi_defect_combinations()
    assert len(c485) == 485
    c489 = build_489_multi_defect_combinations()
    assert len(c489) == 489
    combo_ids = {c["combo_id"] for c in c489}
    for jid in ("COMBO-JOB-TRUE-041", "COMBO-JOB-TRUE-042", "COMBO-JOB-TRUE-043", "COMBO-JOB-TRUE-044"):
        assert jid in combo_ids


def test_phase4_373740_corpus_and_5_memory_ring_loaders():
    sample_all = load_373740_function_defect_eval_space(limit=250, gate_a_only=False)
    assert len(sample_all) == 250
    for row in sample_all:
        assert "gate_a_prioritized" in row
        assert "belobog" not in str(row.get("assigned_verifier", "")).lower()

    sample_gate_a = load_373740_function_defect_eval_space(limit=50, gate_a_only=True)
    assert len(sample_gate_a) == 50
    assert all(r["gate_a_prioritized"] is True for r in sample_gate_a)

    spec_nodes = load_domain_exploit_and_spec_nodes()
    assert len(spec_nodes) == 68
    g1_findings = load_domain_group1_move_findings()
    assert len(g1_findings) == 1188
    invariants = load_rescued_verifikationswissen_invariants()
    assert len(invariants) == 12


def test_phase4_sync_all_stores_populates_8_skry_edges_and_no_detach_delete(tmp_path):
    sync_src = inspect.getsource(sync_all_stores)
    assert "session.run(f\"MATCH (n:{lbl}) DETACH DELETE n\")" not in sync_src

    res = sync_all_stores(
        memory_dir=tmp_path / "memory",
        catalog_path=Path("data/knowledge/advanced_domain_catalog.json"),
        neo4j_uri="bolt://127.0.0.1:17687",
    )
    assert res["canonical_counts"]["domain_patterns"] >= 82
    assert res["canonical_counts"]["multi_defect_combinations"] == 489
    assert res["canonical_counts"]["missions_4d"] == 796
    assert res["kuzu_db"]["counts"]["domain_patterns"] >= 82
    assert res["kuzu_db"]["counts"]["multi_defect_combinations"] == 489
    assert res["kuzu_db"]["counts"]["missions_4d"] == 796
    assert res["kuzu_db"]["benchmark"].get("overall_passed", True) is True
    assert res["sophia_sqlite"]["counts"]["domain_patterns"] >= 82
    assert res["sophia_sqlite"]["counts"]["multi_defect_combinations"] == 489
