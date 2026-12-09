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


def test_kuzu_l1_idempotent_merge_zero_edge_duplication_and_schema_tag(tmp_path):
    """Paket B: Repeated ingest_movy_repo_graph produces 0 edge duplication across all 9 edge types; detect_kuzu_schema_tag."""
    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine, detect_kuzu_schema_tag
    from scripts.shadow_movy_l0_l9_engine import KuzuL2Graph

    l1_path = tmp_path / "l1_kuzu_db"
    sample_functions = [
        {"function_id": "pool::guard_swap", "name": "guard_swap", "args": "pool: &mut Pool, clock: &Clock, cap: &AdminCap, ctx: &TxContext", "path": "cetus/pool.move"},
    ]
    sample_calls = [("pool::entry", "pool::guard_swap", "swap_site")]
    sample_structs = [{"id": "1", "contract_name": "pool", "name": "Pool", "fields": "id: UID"}]
    sample_skry = [
        ("PROTO-V2", "UPGRADED_FROM", "PROTO-V1"),
        ("EXEC-1", "PINNED_TO", "PROTO-V2"),
    ]

    with KuzuCpgEngine(db_path=str(l1_path), max_db_size_mb=64) as eng:
        assert detect_kuzu_schema_tag(eng.conn) == "l1_cpg"
        eng.populate_seed_data()
        # Verify zero synthetic padding nodes/edges exist
        for forbidden_q in (
            "MATCH (d:DomainPatternNode) WHERE d.pattern_id STARTS WITH 'DOM-SEED-' RETURN count(d)",
            "MATCH (c:MultiDefectComboNode) WHERE c.combo_id STARTS WITH 'COMBO-00' RETURN count(c)",
            "MATCH (e:ExecutionNode {id: 'EXEC-INIT-001'}) RETURN count(e)",
            "MATCH (p1:ProtocolNode {id: 'PROTO-NAVI'})-[r:UPGRADED_FROM]->(p2:ProtocolNode {id: 'PROTO-CETUS'}) RETURN count(r)",
        ):
            rows, _ = eng.query(forbidden_q)
            assert int(rows[0][0]) == 0, f"Forbidden synthetic artifact found via: {forbidden_q}"

        # Ingest twice -> edge counts MUST remain strictly identical (0 duplication!)
        eng.ingest_movy_repo_graph(functions=sample_functions, calls=sample_calls, structs=sample_structs, skry_edges=sample_skry)
        edge_tables = (
            "WRITES_SHARED", "READS_FEED", "TAKES_CAP", "CHECKS_SENDER",
            "GUARDS", "CALLS", "WRAPS_OBJECT", "UPGRADED_FROM", "PINNED_TO",
        )
        counts_1 = {}
        for et in edge_tables:
            r, _ = eng.query(f"MATCH ()-[e:{et}]->() RETURN count(e)")
            counts_1[et] = int(r[0][0])
            assert counts_1[et] >= 1, f"Expected >= 1 edge in {et}"

        eng.ingest_movy_repo_graph(functions=sample_functions, calls=sample_calls, structs=sample_structs, skry_edges=sample_skry)
        counts_2 = {}
        for et in edge_tables:
            r, _ = eng.query(f"MATCH ()-[e:{et}]->() RETURN count(e)")
            counts_2[et] = int(r[0][0])
        assert counts_2 == counts_1, f"Edge duplication detected: {counts_1} -> {counts_2}"

    # Verify detect_kuzu_schema_tag identifies L2 Movy DB accurately
    l2_path = tmp_path / "l2_movy_db"
    with KuzuL2Graph(db_path=str(l2_path)) as g2:
        assert g2.ensure_open(read_only=False) is True
        assert detect_kuzu_schema_tag(g2.conn) == "l2_movy"
    assert detect_kuzu_schema_tag(None) == "unknown"
