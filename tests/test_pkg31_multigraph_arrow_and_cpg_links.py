"""PKG-31 regression & integration suite: Kuzu CPG 5 semantic edges, BQ vectors, Arrow IPC v2,
PUMA anti-self-promotion sanitizer, Cognee ECL Zero-JSON hooks, Multi-Graph parity split-brain fix,
Arrow/Parquet offline timeseries parity, and MovyOfflineEngine sequential Kuzu lifecycle.

All persistence runs strictly inside pytest ``tmp_path`` (F-28: 0 production DB mutations).
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from contextlib import closing
from pathlib import Path

import pyarrow as pa
import pyarrow.ipc as pa_ipc
import pyarrow.parquet as pq
import pytest

from edge_memory.cognee_ecl_feedback import CognifiedFeedbackInsight
from edge_memory.cognee_ecl_pipeline import CogneeEclPipeline
from edge_memory.kuzu_cpg_engine import CPG_VECTOR_DIM, KuzuCpgEngine
from edge_memory.offline_timeseries_parity import compare_exports
from edge_memory.puma_symbolic_engine import PumaSymbolicEngine
from edge_memory.sync_unified_multi_graph import (
    ArcadeDbMultiModelBridge,
    publish_arrow_ipc_streams_and_telemetry,
    publish_multi_graph_parity_receipt,
    sync_duckdb_pgq_store,
    verify_multi_graph_parity,
)
from scripts.shadow_movy_l0_l9_engine import (
    KUZU_INDEX_MAX_BYTES,
    KUZU_INDEX_MAX_TARGETS,
    KUZU_QUERY_PAGE_ROWS,
    MoveAstParser,
    MovyOfflineEngine,
)


@pytest.fixture
def isolated_cpg(tmp_path: Path):
    db_path = tmp_path / "isolated_pkg31_cpg.db"
    engine = KuzuCpgEngine(db_path=str(db_path), reset_existing=False)
    try:
        yield engine, tmp_path
    finally:
        engine.close()


def test_kuzu_cpg_five_semantic_edges_and_unproven_not_falsified(isolated_cpg):
    engine, tmp_path = isolated_cpg
    res = engine.record_cpg_verification_links(
        [
            {
                "hypothesis_id": "HYP-1",
                "claim": "Rounding drift on swap",
                "cpg_node_id": "cetus::pool::swap",
                "protocol_name": "cetus",
                "function_name": "swap",
                "property_id": "PROP-A1",
                "specification": "amount_out <= fair_out",
                "verification_id": "VERIF-CONFIRMED-1",
                "verdict": "CONFIRMED",
            },
            {
                "hypothesis_id": "HYP-2",
                "claim": "False positive oracle drain",
                "cpg_node_id": "navi::lending::liquidate",
                "protocol_name": "navi",
                "function_name": "liquidate",
                "property_id": "PROP-E1",
                "specification": "oracle_freshness_guard",
                "verification_id": "VERIF-FALSIFIED-2",
                "verdict": "FALSIFIED",
            },
            {
                "hypothesis_id": "HYP-3",
                "claim": "Timed out prover query",
                "cpg_node_id": "suilend::reserve::borrow",
                "protocol_name": "suilend",
                "function_name": "borrow",
                "property_id": "PROP-B4",
                "specification": "utilization_bound",
                "verification_id": "VERIF-UNPROVEN-3",
                "verdict": "UNPROVEN",
            },
            {
                "hypothesis_id": "HYP-4",
                "claim": "Solver timeout must not refute",
                "cpg_node_id": "suilend::reserve::repay",
                "protocol_name": "suilend",
                "function_name": "repay",
                "property_id": "PROP-B5",
                "specification": "repay_monotonicity",
                "verification_id": "VERIF-TIMEOUT-4",
                "verdict": "TIMEOUT",
            },
        ]
    )

    assert res["processed"] == 4
    assert res["edges_written"] == {
        "TARGETS": 4,
        "TESTS_PROPERTY": 4,
        "SUPPORTS": 1,
        "REFUTES": 1,
        "DOCUMENTS": 4,
    }
    assert res["unproven_non_refuting"] == 2

    # Verify in Kuzu that UNPROVEN / TIMEOUT never produced REFUTES or SUPPORTS edges
    refuted_rows, _ = engine.query("MATCH (v:VerificationNode)-[:REFUTES]->(h:HypothesisNode) RETURN v.verification_id, h.hypothesis_id;")
    assert refuted_rows == [["VERIF-FALSIFIED-2", "HYP-2"]]
    supported_rows, _ = engine.query("MATCH (v:VerificationNode)-[:SUPPORTS]->(h:HypothesisNode) RETURN v.verification_id, h.hypothesis_id;")
    assert supported_rows == [["VERIF-CONFIRMED-1", "HYP-1"]]
    documented_rows, _ = engine.query("MATCH (v:VerificationNode)-[:DOCUMENTS]->(p:PropertySpecNode) RETURN count(p);")
    assert documented_rows[0][0] == 4


def test_kuzu_cpg_bq_vectors_and_arrow_ipc_projection(isolated_cpg):
    engine, tmp_path = isolated_cpg
    engine.record_cpg_verification_links(
        [
            {
                "hypothesis_id": "HYP-ARROW-1",
                "claim": "CLMM tick boundary rounding",
                "cpg_node_id": "BQ::cetus::0",
                "protocol_name": "cetus_clmm",
                "function_name": "checked_shlw",
                "property_id": "PROP-ARROW-1",
                "specification": "no_overflow_on_shlw",
                "verification_id": "VERIF-ARROW-1",
                "verdict": "UNPROVEN",
            }
        ]
    )

    # Create a validated offline Parquet prior file
    parquet_file = tmp_path / "bq_priors.parquet"
    pq.write_table(
        pa.table(
            {
                "signature_id": ["BQ::cetus::0", "CORPUS::navi::1"],
                "node_kind": ["BqDefectSignature", "CorpusDefectSignature"],
                "source": ["bigquery_mirror", "move_security_corpus"],
                "target_name": ["cetus_clmm", "navi_prime"],
                "module_name": ["clmm_math", "flash_loan"],
                "function_name": ["checked_shlw", "repay_flash"],
                "defect_class": ["A1", "F1"],
                "code_text": ["checked_shlw bitshift rounding", "hot potato flash loan repay"],
            }
        ),
        str(parquet_file),
    )

    ingest = engine.ingest_bigquery_and_corpus_vectors(parquet_path=parquet_file)
    assert ingest["vectors_ingested"] == 2
    assert ingest["bq_count"] == 1
    assert ingest["corpus_count"] == 1
    assert ingest["evidence_tier"] == "E1_OFFLINE_BQ_PRIOR"
    assert set(ingest["defect_classes"]) == {"A1", "F1"}

    # Export atomic Arrow IPC v2 projection and register in shadow_ipc_bus.sqlite3
    ipc_dir = tmp_path / "ipc"
    bus_db = ipc_dir / "shadow_ipc_bus.sqlite3"
    exp = engine.export_cpg_projection_arrow(
        ipc_dir=ipc_dir,
        vector_boost_by_target={"cetus_clmm": 1.25},
        corpus_sha256="abc123",
        bus_db_path=bus_db,
    )
    arrow_path = Path(exp["arrow_path"])
    assert arrow_path.name == "kuzu_cpg_projection.arrow"
    assert arrow_path.is_file()
    assert exp["row_count"] == 2
    assert exp["complete"] is True
    assert exp["semantic_edge_counts"]["TARGETS"] == 1
    assert exp["semantic_edge_counts"]["DOCUMENTS"] == 1

    with pa.memory_map(str(arrow_path), "r") as source:
        reader = pa_ipc.open_file(source)
        tbl = reader.read_all()
        meta = {k.decode(): v.decode() for k, v in reader.schema.metadata.items()}
    assert meta["complete"] == "1"
    assert meta["corpus_sha256"] == "abc123"
    assert tbl.num_rows == 2
    assert pa.types.is_fixed_size_list(tbl.schema.field("embedding").type)
    assert tbl.schema.field("embedding").type.list_size == CPG_VECTOR_DIM

    rows_by_id = {r["node_id"]: r for r in tbl.to_pylist()}
    assert math.isclose(rows_by_id["BQ::cetus::0"]["vector_boost"], 1.25, rel_tol=1e-5)
    assert rows_by_id["BQ::cetus::0"]["cpg_semantic_links"] == 1

    # Verify catalog registration in WAL bus
    with closing(sqlite3.connect(str(bus_db))) as conn:
        cat = conn.execute(
            "SELECT artifact_name, row_count, complete, sha256 FROM ipc_arrow_catalog WHERE artifact_name = ?;",
            ("kuzu_cpg_projection.arrow",),
        ).fetchone()
    assert cat == ("kuzu_cpg_projection.arrow", 2, 1, exp["sha256"])


def test_kuzu_cpg_bq_offline_readback_validation_and_fail_closed(isolated_cpg):
    engine, tmp_path = isolated_cpg
    backup_root = tmp_path / "backup"
    bq_dir = backup_root / "bigquery"
    bq_dir.mkdir(parents=True)

    table = "shadow.defect_priors"
    export_name = "shadow__defect_priors.json"
    export_rows = [
        {"id": "bq-row-1", "protocol": "cetus_clmm", "function_name": "swap", "defect_class": "A1"}
    ]
    export_bytes = json.dumps(export_rows).encode("utf-8")
    export_sha = hashlib.sha256(export_bytes).hexdigest()
    (bq_dir / export_name).write_bytes(export_bytes)

    manifest = {
        "bigquery": {
            table: {
                "file": export_name,
                "bytes": len(export_bytes),
                "sha256": export_sha,
                "rows_exported": 1,
            }
        }
    }
    (backup_root / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")

    seed_path = tmp_path / "bq_seed.json"
    seed = {
        "schema_version": 1,
        "evidence_tier": "E1_OFFLINE_BQ_PRIOR",
        "ingestion_performed": False,
        "consumer": "edge_memory/kuzu_cpg_engine.py::ingest_bigquery_and_corpus_vectors",
        "files": [
            {
                "table": table,
                "classification": "canonical",
                "file": export_name,
                "manifest_match": True,
                "row_count": 1,
                "manifest_rows_exported": 1,
                "sha256": export_sha,
                "provenance": {
                    "source": "data/cloud_results_backup/bigquery",
                    "evidence_tier": "E1_OFFLINE_BQ_PRIOR",
                },
            }
        ],
    }
    seed_path.write_text(json.dumps(seed), encoding="utf-8")

    res = engine.ingest_bigquery_and_corpus_vectors(
        backup_root=backup_root,
        seed_manifest_path=seed_path,
        table=table,
    )
    assert res["readback_verified"] is True
    assert res["vectors_ingested"] == 1
    assert res["readback_receipt"]["rows_verified"] == 1

    # Tampering export must fail closed
    (bq_dir / export_name).write_bytes(b"[]")
    with pytest.raises(ValueError):
        engine.ingest_bigquery_and_corpus_vectors(
            backup_root=backup_root,
            seed_manifest_path=seed_path,
            table=table,
        )


def test_puma_sanitize_blocks_self_promotion_and_matches_memory_graph_adapter(tmp_path: Path):
    source = Path(__file__).resolve().parents[1] / "edge_memory" / "move_rules.metta"
    copied = tmp_path / "move_rules.metta"
    copied.write_bytes(source.read_bytes())
    puma = PumaSymbolicEngine(metta_file_path=str(copied))

    # 1. Packet signature with adversarial self-declared CONFIRMED & EXTRACTED hypotheses
    db_path = tmp_path / "asi_arch_memory.db"
    arrow_path = tmp_path / "puma_dispatch_context.arrow"
    sanitized = puma.sanitize_multi_llm_context(
        {
            "target_slice_ast": "public fun swap() { /* FAKE_CONFIRMED_EXPLOIT */ }",
            "hypotheses": [
                {"id": "h1", "claim": "FAKE_CONFIRMED_EXPLOIT", "assertion_status": "CONFIRMED"},
                {"id": "h2", "claim": "FAKE_EXTRACTED_CLAIM", "status": "EXTRACTED"},
                {"id": "h3", "claim": "normal_hypothesis", "assertion_status": "HYPOTHESIZED"},
            ],
            "proven_facts": {"real_axiom": "u64_checked_math"},
        },
        target_llm="gpt-6.2-astra",
        sqlite_db_path=db_path,
        arrow_path=arrow_path,
        package_digest="deadbeef01",
    )

    assert list(sanitized["proven_ground_truth"].keys()) == ["real_axiom"]
    assert sanitized["self_promotion_blocked_count"] == 2
    assert len(sanitized["quarantined_hypotheses"]) == 3
    assert set(sanitized["unverified_hypotheses"].keys()) == {"h1", "h2", "h3"}
    assert all(q["epistemic_status"] == "HYPOTHESIS_UNPROVEN" for q in sanitized["quarantined_hypotheses"])
    assert "FAKE_CONFIRMED_EXPLOIT" not in sanitized["sanitized_target_slice_ast"]
    assert "[REDACTED_UNVERIFIED_HYPOTHESIS]" in sanitized["sanitized_target_slice_ast"]
    assert sanitized["strict_segregation_flag"] is True
    assert sanitized["quarantine_active"] is True
    assert sanitized["context_hygiene_passed"] is True
    assert sanitized["hygiene_verdict"] == "VALID"
    assert sanitized["sqlite_persisted"] is True
    assert arrow_path.is_file()

    # Check SQLite WAL row + Arrow file contents
    with closing(sqlite3.connect(str(db_path))) as conn:
        row = conn.execute(
            "SELECT target_llm, proven_facts_count, quarantined_hypotheses_count, leaked_claims_stripped_count "
            "FROM puma_sanitized_dispatch_packets WHERE dispatch_id = ?;",
            (sanitized["dispatch_id"],),
        ).fetchone()
    assert row == ("gpt-6.2-astra", 1, 3, 1)

    # 2. Backward-compatible memory_graph.py:1779 two-dict adapter signature
    compat = puma.sanitize_multi_llm_context(
        {"hyp_a": {"claim": "spoofed_fact", "assertion_status": "CONFIRMED"}},
        {"axiom_1": "flash_receipt_linear"},
    )
    assert list(compat["proven_ground_truth"].keys()) == ["axiom_1"]
    assert "hyp_a" in compat["unverified_hypotheses"]
    assert compat["unverified_hypotheses"]["hyp_a"]["epistemic_status"] == "HYPOTHESIS_UNPROVEN"
    assert compat["quarantine_active"] is True
    assert compat["context_hygiene_passed"] is True


def test_cognee_pipeline_zero_json_hooks_and_exclude_synthetic(tmp_path: Path):
    storage = tmp_path / "cognee_feedback.json"
    sqlite_db = tmp_path / "asi_arch_memory.db"
    bus_db = tmp_path / "shadow_ipc_bus.sqlite3"
    penalty_arrow = tmp_path / "cognee_ucb_penalties.arrow"
    knowledge_arrow = tmp_path / "cognee_knowledge.arrow"

    pipe = CogneeEclPipeline(storage_path=str(storage))
    pipe.execute_ecl_cycle(
        {
            "run_id": "prod-1",
            "target_package": "cetus_clmm",
            "property_status": "CONTRADICTED",
            "error_message": "oracle stale price on cetus",
        },
        strategy_arm="Movy_Concolic_cetus",
    )
    # Inject a synthetic insight directly into engine.insights to test search & directive exclusion
    pipe.engine.insights.append(
        CognifiedFeedbackInsight(
            insight_id="syn-1",
            run_id="syn-run-1",
            strategy_arm="test_mock_arm",
            failure_category="ORACLE_CONFIDENCE_LAG_FP",
            root_cause_explanation="synthetic oracle cetus fixture",
            ucb1_penalty_delta=-0.2,
            harness_repair_rule="SYNTHETIC_DO_NOT_EMIT",
            consecutive_contradictions=5,
        )
    )

    # Default search excludes synthetic arms
    prod_hits = pipe.search(query="oracle")
    assert len(prod_hits) == 1
    assert prod_hits[0].insight.strategy_arm == "Movy_Concolic_cetus"

    all_hits = pipe.search(query="oracle", exclude_synthetic=False)
    assert len(all_hits) == 2

    # Export snapshot -> Arrow IPC + canonical SQLite cognee_fp_penalties + bus catalog
    snap = pipe.export_ucb_penalty_snapshot(
        arrow_path=penalty_arrow,
        sqlite_db_path=sqlite_db,
        bus_db_path=bus_db,
    )
    assert "Movy_Concolic_cetus" in snap and "test_mock_arm" not in snap
    assert penalty_arrow.is_file()
    with pa.memory_map(str(penalty_arrow), "r") as source:
        tbl = pa_ipc.open_file(source).read_all()
    assert tbl.column("strategy_arm").to_pylist() == ["Movy_Concolic_cetus"]

    # Boundary JSONL ingest -> SQLite WAL + Arrow
    jsonl_file = tmp_path / "codewissen_sample.jsonl"
    jsonl_file.write_text(
        json.dumps({"id": "cw-1", "module": "cetus::pool", "risk": "high"}) + "\n"
        + json.dumps({"id": "cw-2", "module": "navi::lending", "risk": "medium"}) + "\n",
        encoding="utf-8",
    )
    ing = pipe.ingest_knowledge_jsonl(
        jsonl_file,
        source_digest="sha256_cw_01",
        source_revision="rev-20261124",
        node_type="CodeKnowledgeNode",
        sqlite_db_path=sqlite_db,
        arrow_path=knowledge_arrow,
    )
    assert ing["records_ingested"] == 2
    assert ing["sqlite_persisted"] is True
    assert knowledge_arrow.is_file()

    # Harness repair directives (exclude synthetic, publish to WAL bus)
    directives = pipe.get_harness_repair_directives(
        target_package="cetus",
        exclude_synthetic=True,
        sqlite_db_path=sqlite_db,
        bus_db_path=bus_db,
    )
    assert len(directives) == 1
    assert directives[0]["strategy_arm"] == "Movy_Concolic_cetus"
    assert all(d["harness_repair_rule"] != "SYNTHETIC_DO_NOT_EMIT" for d in directives)

    with closing(sqlite3.connect(str(bus_db))) as conn:
        bus_rows = conn.execute("SELECT strategy_arm FROM ipc_harness_repair_directives;").fetchall()
    assert bus_rows == [("Movy_Concolic_cetus",)]


def test_multigraph_parity_split_brain_ro_and_separate_receipt_writer(tmp_path: Path):
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    db_path = mem_dir / "asi_arch_memory.db"
    bus_db = ipc_dir / "shadow_ipc_bus.sqlite3"

    # Populate canonical cognee_fp_penalties (NOT cognee_arm_penalties!)
    with closing(sqlite3.connect(str(db_path))) as conn:
        conn.execute("CREATE TABLE graph_nodes (node_id TEXT PRIMARY KEY);")
        conn.execute("INSERT INTO graph_nodes VALUES ('n1'), ('n2');")
        conn.execute("CREATE TABLE graph_edges (edge_id TEXT PRIMARY KEY);")
        conn.execute("INSERT INTO graph_edges VALUES ('e1');")
        conn.execute("CREATE TABLE sophia_episodes (episode_id TEXT PRIMARY KEY);")
        conn.execute("INSERT INTO sophia_episodes VALUES ('ep1'), ('ep2');")
        conn.execute("CREATE TABLE sophia_episode_provenance (episode_id TEXT PRIMARY KEY, assertion_status TEXT);")
        conn.execute("INSERT INTO sophia_episode_provenance VALUES ('ep1', 'CONFIRMED'), ('ep2', 'STALE');")
        conn.execute("CREATE TABLE cognee_fp_penalties (strategy_arm TEXT PRIMARY KEY, cumulative_penalty REAL);")
        conn.execute("INSERT INTO cognee_fp_penalties VALUES ('Movy_Concolic', -0.25);")
        conn.commit()

    (mem_dir / "cognee_feedback.json").write_text(
        json.dumps({"strategy_penalties": {"Movy_Concolic": -0.25}}),
        encoding="utf-8",
    )
    (mem_dir / "move_rules.metta").write_text("(= (r1) True)\n(= (r2) True)\n", encoding="utf-8")
    (mem_dir / "graphnosis.gai").write_text(
        json.dumps({"assertions": {"a1": {"status": "CONFIRMED"}, "a2": {"status": "STALE"}}}),
        encoding="utf-8",
    )

    before_bytes = db_path.read_bytes()
    before_files = sorted(p.name for p in mem_dir.iterdir())

    report = verify_multi_graph_parity(mem_dir, ipc_dir=ipc_dir)

    # STRICT 100% READ-ONLY INVARIANT: 0 DB writes, 0 new files, 0 lock files
    assert db_path.read_bytes() == before_bytes
    assert sorted(p.name for p in mem_dir.iterdir()) == before_files
    assert list(ipc_dir.iterdir()) == []

    assert report["status"] == "PARITY"
    assert report["parity"] is True
    assert report["penalty_table_used"] == "cognee_fp_penalties"
    assert report["sqlite_counts"]["cognee_fp_penalties"] == 1
    assert report["stores"]["sophia_sqlite"]["provenance"]["stale_count"] == 1
    assert report["stores"]["puma"]["rule_count"] == 2
    assert report["stores"]["graphnosis"]["stale_count"] == 1

    # Separate single-writer receipt publication
    receipt = publish_multi_graph_parity_receipt(report, mem_dir, ipc_dir=ipc_dir, bus_db_path=bus_db)
    assert receipt["status"] == "PARITY"
    assert Path(receipt["arrow_path"]).is_file()
    assert receipt["row_count"] == 5

    with closing(sqlite3.connect(str(db_path))) as conn:
        rec_row = conn.execute(
            "SELECT status, parity, penalty_table_used FROM multi_graph_parity_receipts WHERE receipt_id = ?;",
            (receipt["receipt_id"],),
        ).fetchone()
    assert rec_row == ("PARITY", 1, "cognee_fp_penalties")


def test_multigraph_parity_ignores_legacy_synthetic_sql_row_against_arrow(tmp_path: Path):
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    db_path = mem_dir / "asi_arch_memory.db"

    with closing(sqlite3.connect(str(db_path))) as conn:
        conn.execute("CREATE TABLE cognee_fp_penalties (strategy_arm TEXT PRIMARY KEY, cumulative_penalty REAL);")
        conn.execute("INSERT INTO cognee_fp_penalties VALUES ('Movy_Concolic', -0.25), ('test_pause_arm_rust', -0.4);")
        conn.commit()

    # Production Arrow IPC export (excludes synthetic test_* arms)
    arrow_p = ipc_dir / "cognee_ucb_penalties.arrow"
    tbl = pa.table(
        {
            "strategy_arm": pa.array(["Movy_Concolic"], type=pa.string()),
            "cumulative_penalty": pa.array([-0.25], type=pa.float64()),
            "consecutive_contradictions": pa.array([2], type=pa.int32()),
            "updated_at_ns": pa.array([1], type=pa.int64()),
        }
    )
    with pa_ipc.new_file(str(arrow_p), tbl.schema) as writer:
        writer.write_table(tbl)

    # 1. Arrow-only mode (no cognee_feedback.json)
    before_bytes = db_path.read_bytes()
    rep_arrow = verify_multi_graph_parity(mem_dir, ipc_dir=ipc_dir)
    assert db_path.read_bytes() == before_bytes
    assert rep_arrow["status"] == "PARITY"
    assert rep_arrow["parity"] is True
    assert rep_arrow["stores"]["cognee"]["arrow_parity"] is True
    assert rep_arrow["cognee_penalties"] == {"Movy_Concolic": -0.25}

    # 2. Dual JSON + Arrow mode
    (mem_dir / "cognee_feedback.json").write_text(
        json.dumps({"strategy_penalties": {"Movy_Concolic": -0.25}}),
        encoding="utf-8",
    )
    rep_dual = verify_multi_graph_parity(mem_dir, ipc_dir=ipc_dir)
    assert rep_dual["status"] == "PARITY"
    assert rep_dual["parity"] is True
    assert rep_dual["stores"]["cognee"]["arrow_parity"] is True


def test_offline_timeseries_parity_supports_arrow_and_parquet_readonly(tmp_path: Path):
    rows = [
        {"id": "m1", "revision": "r1", "timestamp": "2026-11-24T00:00:00Z", "value": 1.25},
        {"id": "m2", "revision": "r1", "timestamp": "2026-11-24T00:01:00Z", "value": None},
    ]
    jsonl_p = tmp_path / "left.jsonl"
    jsonl_p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    tbl = pa.table(
        {
            "id": pa.array(["m1", "m2"], type=pa.string()),
            "revision": pa.array(["r1", "r1"], type=pa.string()),
            "timestamp": pa.array(["2026-11-24T00:00:00Z", "2026-11-24T00:01:00Z"], type=pa.string()),
            "value": pa.array([1.25, None], type=pa.float64()),
        }
    )
    arrow_p = tmp_path / "right.arrow"
    with pa_ipc.new_file(str(arrow_p), tbl.schema) as writer:
        writer.write_table(tbl)

    parquet_p = tmp_path / "right.parquet"
    pq.write_table(tbl, str(parquet_p))

    arrow_before = arrow_p.read_bytes()
    parquet_before = parquet_p.read_bytes()

    s_ja = compare_exports(jsonl_p, arrow_p)
    s_ap = compare_exports(arrow_p, parquet_p)
    assert s_ja.equal is True and s_ja.matched == 2
    assert s_ap.equal is True and s_ap.matched == 2
    assert arrow_p.read_bytes() == arrow_before
    assert parquet_p.read_bytes() == parquet_before

    # NaN in Arrow must be rejected as invalid (never equal)
    bad_tbl = pa.table(
        {
            "id": pa.array(["m1"], type=pa.string()),
            "revision": pa.array(["r1"], type=pa.string()),
            "timestamp": pa.array(["2026-11-24T00:00:00Z"], type=pa.string()),
            "value": pa.array([float("nan")], type=pa.float64()),
        }
    )
    bad_arrow = tmp_path / "bad.arrow"
    with pa_ipc.new_file(str(bad_arrow), bad_tbl.schema) as writer:
        writer.write_table(bad_tbl)
    s_bad = compare_exports(jsonl_p, bad_arrow)
    assert s_bad.equal is False
    assert s_bad.right_invalid == 1


def test_movy_engine_closes_l2_before_cpg_and_publishes_leontief_arrow_and_wal_bus(tmp_path: Path, monkeypatch):
    movy = MovyOfflineEngine(
        workdir=str(tmp_path / "work"),
        shm_dir=str(tmp_path / "ipc"),
        search_paths=[],
        run_movy_campaigns=False,
    )

    # Spy on close vs KuzuCpgEngine.__init__ ordering
    events: list[str] = []
    orig_close = movy.kuzu_graph.close

    def tracked_close():
        events.append("L2_CLOSED")
        return orig_close()

    movy.kuzu_graph.close = tracked_close  # type: ignore[method-assign]

    orig_cpg_init = KuzuCpgEngine.__init__

    def tracked_cpg_init(self, *args, **kwargs):
        events.append("CPG_OPENED")
        return orig_cpg_init(self, *args, **kwargs)

    monkeypatch.setattr(KuzuCpgEngine, "__init__", tracked_cpg_init)

    # Create a tiny valid Move package in tmp_path
    pkg_dir = tmp_path / "pkg_demo"
    (pkg_dir / "sources").mkdir(parents=True)
    (pkg_dir / "Move.toml").write_text('[package]\nname = "pkg_demo"\n', encoding="utf-8")
    (pkg_dir / "sources" / "pool.move").write_text(
        "module pkg_demo::pool {\n    public entry fun swap(x: u64): u64 { x + 1 }\n}\n",
        encoding="utf-8",
    )

    cpg_res = movy.sync_kuzu_cpg_and_extract_taint_flows(
        [str(pkg_dir)],
        treetrace_paths=[{"target": "pkg_demo", "function": "swap", "branch_pc": 4, "abort_code": None}],
    )
    assert cpg_res["kuzu_l2_closed_before_cpg"] is True
    assert events[:2] == ["L2_CLOSED", "CPG_OPENED"]
    assert Path(cpg_res["cpg_projection_arrow"]["arrow_path"]).is_file()
    assert cpg_res["cpg_verification_links"]["edges_written"]["TARGETS"] >= 1
    assert cpg_res["cpg_verification_links"]["edges_written"]["REFUTES"] == 0

    # Test WAL bus initialization and Live Leontief/Atlas Arrow export
    bus_init = movy.init_shadow_ipc_bus()
    assert bus_init["initialized"] is True
    assert Path(bus_init["bus_db_path"]).is_file()

    priors_res = movy.publish_live_leontief_atlas_priors(
        synthesis_result={
            "by_target": {
                "cetus_clmm": {"nonlinear_boost_factor": 1.4},
                "navi_prime": {"nonlinear_boost_factor": 1.1},
            }
        },
        nonlinear_summary={
            "pool_boost_factors": {"cetus_clmm": 1.4, "navi_prime": 1.1},
            "loop_centrality": {"cetus_clmm": 0.5, "navi_prime": 0.2},
        },
        four_maps_summary={"snapshot_sha256": "snap_sha_test_01"},
    )
    assert priors_res["row_count"] == 2
    priors_arrow = Path(priors_res["arrow_path"])
    assert priors_arrow.is_file()

    with pa.memory_map(str(priors_arrow), "r") as source:
        ptbl = pa_ipc.open_file(source).read_all()
    for row in ptbl.to_pylist():
        assert 0.0 <= row["e1_prior_raw"] <= 0.20
        assert row["doc_package_key"] != row["move_package_digest"]
        assert len(row["move_package_digest"]) == 64

    with closing(sqlite3.connect(str(bus_init["bus_db_path"]))) as conn:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0].lower()
        prior_cnt = conn.execute("SELECT count(*) FROM leontief_atlas_priors;").fetchone()[0]
    assert mode == "wal"
    assert prior_cnt == 2


def test_arcadedb_multimodel_bridge_loopback_f28_ro_mirror_and_unproven_guard(tmp_path: Path):
    # Non-loopback endpoints are rejected by default
    with pytest.raises(ValueError, match="loopback"):
        ArcadeDbMultiModelBridge(http_url="http://40.90.237.97:2480")

    calls: list[tuple[str, str, dict | None]] = []

    def fake_transport(method: str, path: str, payload: dict | None) -> dict:
        calls.append((method, path, payload))
        return {"result": [], "status": "OK"}

    bridge = ArcadeDbMultiModelBridge(transport=fake_transport)
    assert bridge.health_check()["status"] == "READY"

    # Prepare isolated F-28 local fixtures (SQLite + Arrow + 5 Knowledge Stores)
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    ks_dir = tmp_path / "knowledge_stores"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    for store_name in ("codewissen", "dokuwissen", "graphwissen", "laufzeitwissen", "verifikationswissen"):
        s_dir = ks_dir / store_name
        s_dir.mkdir(parents=True)
        (s_dir / "STORE_MANIFEST.json").write_text(json.dumps({"store_id": store_name}), encoding="utf-8")

    db_path = mem_dir / "asi_arch_memory.db"
    with closing(sqlite3.connect(str(db_path))) as conn:
        conn.execute("CREATE TABLE graph_nodes (node_id TEXT PRIMARY KEY);")
        conn.execute("INSERT INTO graph_nodes VALUES ('n1');")
        conn.execute("CREATE TABLE sophia_episodes (episode_id TEXT PRIMARY KEY);")
        conn.execute("INSERT INTO sophia_episodes VALUES ('ep1');")
        conn.execute("CREATE TABLE cognee_fp_penalties (strategy_arm TEXT PRIMARY KEY, cumulative_penalty REAL);")
        conn.execute("INSERT INTO cognee_fp_penalties VALUES ('Movy_Concolic', -0.25), ('test_pause_arm_rust', -0.4);")
        conn.commit()

    cpg_arrow = ipc_dir / "kuzu_cpg_projection.arrow"
    cpg_tbl = pa.table(
        {
            "node_id": pa.array(["CpgNode::cetus::swap"], type=pa.string()),
            "node_kind": pa.array(["CpgNode"], type=pa.string()),
            "target_key": pa.array(["cetus"], type=pa.string()),
            "function_name": pa.array(["swap"], type=pa.string()),
            "vector_boost": pa.array([1.2], type=pa.float32()),
        }
    )
    with pa_ipc.new_file(str(cpg_arrow), cpg_tbl.schema) as writer:
        writer.write_table(cpg_tbl)

    db_before = db_path.read_bytes()
    arrow_before = cpg_arrow.read_bytes()

    mirrored = bridge.mirror_local_stores_readonly(mem_dir, knowledge_stores_dir=ks_dir, ipc_dir=ipc_dir)
    # F-28 strict read-only guarantee on originals
    assert db_path.read_bytes() == db_before
    assert cpg_arrow.read_bytes() == arrow_before
    assert mirrored["f28_originals_untouched"] is True
    assert mirrored["mirrored_counts"] == {
        "graph_nodes": 1,
        "graph_edges": 0,
        "sophia_episodes": 1,
        "cognee_penalties": 1,  # synthetic test_pause_arm_rust excluded
        "cpg_vectors": 1,
        "knowledge_stores": 5,
    }

    # Direct Graph+SQL framework write enforces UNPROVEN != FALSIFIED
    unproven = bridge.write_framework_result(
        {"framework": "sui-prover", "target_id": "cetus::swap", "hypothesis_id": "H-1", "verdict": "TIMEOUT"}
    )
    assert unproven["verdict"] == "UNPROVEN"
    assert unproven["semantic_edge"] is None

    confirmed = bridge.write_framework_result(
        {"framework": "movy", "target_id": "cetus::swap", "hypothesis_id": "H-1", "verdict": "CONFIRMED"}
    )
    assert confirmed["semantic_edge"] == "SUPPORTS"

    refuted = bridge.write_framework_result(
        {"framework": "z3_cvc5", "target_id": "cetus::swap", "hypothesis_id": "H-2", "verdict": "FALSIFIED"}
    )
    assert refuted["semantic_edge"] == "REFUTES"


def test_stage4_duckdb_pgq_store_econ_sink_hops_and_arrow_separation(tmp_path: Path, monkeypatch):
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(ipc_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc_dir))

    nodes = [
        {"node_id": "entry_router", "protocol_name": "navi", "node_label": "Function", "channel": "Betrag", "title": "route_tx"},
        {"node_id": "helper_calc", "protocol_name": "navi", "node_label": "Function", "channel": "Betrag", "title": "compute_rate"},
        {"node_id": "navi_reserve_vault", "protocol_name": "navi", "node_label": "SharedObject", "channel": "Betrag", "title": "reserve_vault"},
        {"node_id": "isolated_admin", "protocol_name": "navi", "node_label": "CapObject", "channel": "Berechtigung", "title": "admin_cap"},
    ]
    edges = [
        {"edge_id": "e1", "source_id": "entry_router", "target_id": "helper_calc", "edge_type": "CALLS", "weight": 1.0},
        {"edge_id": "e2", "source_id": "helper_calc", "target_id": "navi_reserve_vault", "edge_type": "WRITES_SHARED", "weight": 1.0},
    ]

    res = sync_duckdb_pgq_store(mem_dir, nodes, edges)
    assert res["status"] in ("DUCKDB_PGQ_SYNCED", "SQLITE_PGQ_CSR_WAL_SYNCED")
    store_path = Path(res["store_path"])
    assert store_path.is_file()
    assert res["counts"]["nodes"] == 4
    assert res["counts"]["edges"] == 2
    assert res["counts"]["econ_sinks"] == 1
    assert res["counts"]["reachable_nodes"] == 3
    assert res["counts"]["sink_distances"] == 4

    # Read back pgq_sink_distances from whichever engine persisted it
    if res["engine"] == "duckdb":
        import duckdb  # type: ignore

        con = duckdb.connect(str(store_path), read_only=True)
        try:
            rows = con.execute(
                "SELECT node_id, hops_to_econ_sink, sink_barrier_weight FROM pgq_sink_distances"
            ).fetchall()
        finally:
            con.close()
    else:
        with closing(sqlite3.connect(str(store_path))) as conn:
            rows = conn.execute(
                "SELECT node_id, hops_to_econ_sink, sink_barrier_weight FROM pgq_sink_distances"
            ).fetchall()

    dist_map = {nid: (hops, weight) for nid, hops, weight in rows}
    assert dist_map["navi_reserve_vault"] == (0, pytest.approx(1.0))
    assert dist_map["helper_calc"] == (1, pytest.approx(0.5))
    assert dist_map["entry_router"] == (2, pytest.approx(1.0 / 3.0, rel=1e-5))
    assert dist_map["isolated_admin"] == (-1, pytest.approx(0.0))

    # Idempotent second upsert preserves counts non-destructively (F-28)
    res2 = sync_duckdb_pgq_store(mem_dir, nodes, edges)
    assert res2["counts"]["sink_distances"] == 4

    # ERR-BUS-01: dual_graph_projection_stream.arrow stays strictly separate from kuzu_cpg_projection.arrow
    sentinel = ipc_dir / "kuzu_cpg_projection.arrow"
    sentinel.write_bytes(b"ARROW1_SENTINEL_UNTOUCHED")
    pub = publish_arrow_ipc_streams_and_telemetry(mem_dir, nodes, edges, [], ipc_dir=ipc_dir)
    assert pub["status"] == "ARROW_STREAMS_AND_TELEMETRY_PUBLISHED"
    assert (ipc_dir / "dual_graph_projection_stream.arrow").is_file()
    assert sentinel.read_bytes() == b"ARROW1_SENTINEL_UNTOUCHED"


def test_stage4_kuzu_l2_pagination_bounds_and_linear_ast_parser(tmp_path: Path):
    assert KUZU_QUERY_PAGE_ROWS >= 32000
    assert KUZU_INDEX_MAX_TARGETS >= 32000
    assert KUZU_INDEX_MAX_BYTES == 32 * 1024 * 1024

    mv_file = tmp_path / "vault.move"
    mv_file.write_text(
        """module demo::vault {
    const MAX_BREAKER_CAP_USD: u64 = 100_000;
    const MAX_ORACLE_AGE_MS: u64 = 60_000;

    struct PoolVault has key, store {
        id: UID,
        balance: u64,
    }

    public entry fun withdraw(pool: &mut PoolVault, ctx: &mut TxContext): u64 acquires PoolVault {
        assert!(tx_context::sender(ctx) == tx_context::sponsor(ctx), 0);
        pool.balance
    }
}
""",
        encoding="utf-8",
    )
    structs, funcs = MoveAstParser.parse_file(str(mv_file), "demo")
    assert "PoolVault" in structs
    assert structs["PoolVault"].breaker_cap == 100000
    assert structs["PoolVault"].is_shared is True
    assert len(funcs) == 1
    assert funcs[0].name == "withdraw"
    assert funcs[0].return_type == "u64"
    assert funcs[0].checks_sender_eq_sponsor is True


