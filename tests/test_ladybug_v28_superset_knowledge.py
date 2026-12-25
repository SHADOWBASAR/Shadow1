"""PKG-148D Track 01: real LadybugDB superset and knowledge wiring tests."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import time

import pyarrow.ipc as pa_ipc

from edge_memory.ladybug_graph_engine import (
    CROSS_LAYER_REL_TABLES,
    KUZU_SUPERSET_REL_TABLES,
    LADYBUG_VECTOR_DIM_CPG,
    LadybugGraphEngine,
)


ROOT = pathlib.Path(__file__).resolve().parents[1]


def _tables(engine: LadybugGraphEngine) -> tuple[set[str], set[str]]:
    rows = engine._exec("CALL SHOW_TABLES() RETURN *")
    return (
        {str(row[1]) for row in rows if len(row) >= 3 and str(row[2]).upper() == "NODE"},
        {str(row[1]) for row in rows if len(row) >= 3 and str(row[2]).upper() == "REL"},
    )


def _write_store(root: pathlib.Path, name: str, files: dict[str, bytes]) -> None:
    store = root / name
    store.mkdir(parents=True)
    entries = []
    for filename, data in files.items():
        (store / filename).write_bytes(data)
        entries.append(
            {"filename": filename, "size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        )
    manifest = {
        "store_name": name,
        "created_at": 1798200000 + len(entries),
        "tier": "edge_knowledge_layer",
        "file_count": len(entries),
        "files": entries,
    }
    (store / "STORE_MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_v28_schema_is_full_additive_kuzu_superset(tmp_path: pathlib.Path) -> None:
    required_nodes = {
        "CpgIngestionStateNode", "ProtocolNode", "ExecutionNode", "FunctionNode",
        "SharedObjectNode", "MoveModuleNode", "ContractNode", "StructNode",
        "MovyModuleNode", "MovyFunctionNode", "MovyStructNode", "MissionTripletNode",
        "DualGraphNode", "DomainPatternNode", "PropertySpecTemplateNode",
        "CalibrationPairNode", "MultiDefectComboNode", "CogneeFeedbackNode",
        "CpgVectorNode", "VerificationNode", "HypothesisNode", "VerifiedBounty",
        "SophiaEpisode", "DefectClassNode", "StoreProvenanceNode", "PropertySpecNode",
        "KnowledgeDecisionNode",
    }
    db_path = tmp_path / "ladybug_cpg_v27.lbug"
    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=1) as engine:
        nodes, rels = _tables(engine)
        assert required_nodes <= nodes
        assert set(KUZU_SUPERSET_REL_TABLES) <= rels
        assert set(CROSS_LAYER_REL_TABLES) <= rels
        # Dedicated CPG store: 10 -> 37 node tables and 20 -> 34 rel tables.
        assert len(nodes) == 37
        assert len(rels) == 34
        assert "L2WTargetNode" not in nodes
        assert "MigrationReceiptNode" not in nodes
    # Reopening runs all CREATE IF NOT EXISTS / ALTER migrations again.
    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=1) as engine:
        assert _tables(engine) == (nodes, rels)


def test_cross_layer_bridges_and_projection_arrow_roundtrip(tmp_path: pathlib.Path) -> None:
    with LadybugGraphEngine(tmp_path / "projection.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        engine.upsert_program_node(
            {
                "node_id": "FN-alpha::vault::withdraw",
                "kind": "CPG_FUNCTION",
                "package_key": "alpha",
                "move_package_digest": "digest-v1",
                "module_id": "alpha::vault",
                "function_name": "withdraw",
                "content_digest": "digest-v1",
            }
        )
        vector = [0.0] * LADYBUG_VECTOR_DIM_CPG
        vector[3] = 0.75
        engine.upsert_cpg_node(
            {
                "cpg_id": "CPG-alpha::vault::withdraw",
                "protocol": "alpha",
                "module_id": "alpha::vault",
                "function_name": "withdraw",
                "content_digest": "digest-v1",
                "cpg_vec_64": vector,
            }
        )
        engine.upsert_ast_node(
            {"node_id": "AST-1", "cpg_node_id": "CPG-alpha::vault::withdraw", "content_digest": "digest-v1"}
        )
        engine.upsert_cfg_block(
            {"block_id": "CFG-1", "cpg_node_id": "CPG-alpha::vault::withdraw", "content_digest": "digest-v1"}
        )
        engine.upsert_security_property(
            {
                "prop_id": "SP-1",
                "class_id": "W3",
                "content_digest": "digest-v1",
                "target_cpg_id": "CPG-alpha::vault::withdraw",
            }
        )
        engine._upsert_knowledge_node(
            "DomainPatternNode",
            {
                "pattern_id": "DOM-1",
                "title": "oracle boundary",
                "target_cpg_id": "CPG-alpha::vault::withdraw",
            },
            source_path="fixture",
            source_revision="rev-1",
        )
        bridges = engine.ensure_cross_layer_bridges()
        assert bridges == {name: 1 for name in CROSS_LAYER_REL_TABLES}
        target = tmp_path / "ipc"
        first = engine.export_cpg_projection_arrow_ipc(target)
        second = engine.export_cpg_projection_arrow_ipc(target)
        assert first["sha256"] == second["sha256"]
        assert first["content_digest"] != "digest-v1" or first["rows"] > 1
        arrow_path = target / "lbug_cpg_projection.arrow"
        with pa_ipc.open_stream(str(arrow_path)) as reader:
            table = reader.read_all()
            metadata = reader.schema.metadata
        assert table.num_rows == 1
        row = table.to_pylist()[0]
        assert row["ast_count"] == 1
        assert row["cfg_count"] == 1
        assert row["implements_program_count"] == 1
        assert row["l2_evidence_count"] == 1
        assert row["pattern_match_count"] == 1
        assert len(row["cpg_vec_64"]) == 64
        assert row["cpg_vec_64"][3] == 0.75
        assert metadata[b"format"] == b"lbug-cpg-projection-arrow-ipc-v2"
        assert metadata[b"content_digest"] == first["content_digest"].encode("ascii")


def test_invalidate_stale_on_upgrade_marks_property_and_proof(tmp_path: pathlib.Path) -> None:
    with LadybugGraphEngine(tmp_path / "stale.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        for version in ("v1", "v2"):
            engine.upsert_program_node(
                {
                    "node_id": "FN-alpha::vault::withdraw::" + version,
                    "kind": "CPG_FUNCTION",
                    "package_key": "alpha",
                    "move_package_digest": "digest-" + version,
                    "module_id": "alpha::vault",
                    "function_name": "withdraw",
                    "content_digest": "digest-" + version,
                }
            )
        engine.upsert_cpg_node(
            {"cpg_id": "CPG-old", "module_id": "alpha::vault", "function_name": "withdraw", "content_digest": "digest-v1"}
        )
        engine.upsert_security_property(
            {"prop_id": "SP-old", "content_digest": "digest-v1", "target_cpg_id": "CPG-old"}
        )
        engine._exec("CREATE (:ExecutionRunNode {run_id: 'RUN-old', target_digest: 'digest-v1'})")
        engine._exec(
            "MATCH (r:ExecutionRunNode {run_id: 'RUN-old'}), (s:SecurityProperty {prop_id: 'SP-old'}) "
            "CREATE (r)-[:TESTS_PROPERTY {outcome: 'VERIFIED', is_stale: false}]->(s)"
        )
        assert engine.invalidate_stale_on_upgrade("digest-v1", "digest-v2") == 1
        assert engine._exec("MATCH (s:SecurityProperty {prop_id: 'SP-old'}) RETURN s.is_stale") == [[True]]
        assert engine._exec(
            "MATCH (:ExecutionRunNode {run_id: 'RUN-old'})-[r:TESTS_PROPERTY]->() RETURN r.is_stale"
        ) == [[True]]
        assert engine._exec("MATCH (c:CpgNode {cpg_id: 'CPG-old'}) RETURN c.is_stale") == [[True]]
        assert engine._exec(
            "MATCH (p:ProgramNode {node_id: 'FN-alpha::vault::withdraw::v2'}) RETURN p.is_stale"
        ) == [[False]]
        assert engine.count_summary()["rel:UPGRADED_FROM"] == 1


def test_native_multi_hop_exploit_chain_returns_intermediate_nodes(tmp_path: pathlib.Path) -> None:
    with LadybugGraphEngine(tmp_path / "chains.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        for idx in range(6):
            engine.upsert_cpg_node({"cpg_id": f"C{idx}", "content_digest": "chain-fixture"})
        for idx in range(5):
            engine._exec(
                "MATCH (a:CpgNode {cpg_id: $src}), (b:CpgNode {cpg_id: $dst}) "
                "MERGE (a)-[:CALLS_CPG]->(b)",
                {"src": f"C{idx}", "dst": f"C{idx + 1}"},
            )
        chains = engine.query_multi_hop_exploit_chains(max_hops=5, limit=50)
        five_hop = [chain for chain in chains if chain["hops"] == 5]
        assert five_hop
        assert five_hop[0]["node_ids"] == ["C0", "C1", "C2", "C3", "C4", "C5"]
        assert five_hop[0]["query_backend"] == "ladybug_native_multi_join"


def test_hnsw_indexes_and_fts_fail_safe_status(tmp_path: pathlib.Path) -> None:
    with LadybugGraphEngine(tmp_path / "indexes.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        hnsw = engine.ensure_hnsw_vector_indexes()
        if hnsw["status"] == "VECTOR_EXTENSION_LOADED":
            for name in ("idx_cpg_vec64", "idx_secprop_vec1536", "idx_domain_pattern_vec1536"):
                assert hnsw[name] in {"CREATED", "ALREADY_EXISTS"}
        else:
            assert hnsw["status"].startswith("VECTOR_EXTENSION_UNAVAILABLE")
        engine._upsert_knowledge_node(
            "DomainPatternNode",
            {"pattern_id": "DOM-FTS", "title": "Oracle freshness", "formal_invariant": "staleness guard"},
            source_path="fixture",
            source_revision="rev-1",
        )
        started = time.monotonic()
        fts = engine.query_fts_bm25("oracle staleness")
        assert time.monotonic() - started < 10
        if os.name == "nt" and engine.backend_version.startswith("0.24"):
            assert fts["status"] == "UNCHECKED"
            assert fts["index_status"]["reason"] == "FTS_CREATE_INDEX_UNSAFE_WINDOWS_LADYBUG_0_24"
        else:
            assert fts["status"] in {"OK", "UNCHECKED"}


def test_kb1_kb5_sophia_puma_cognee_import_is_idempotent(tmp_path: pathlib.Path) -> None:
    knowledge = tmp_path / "knowledge"
    _write_store(
        knowledge, "dokuwissen",
        {"catalog.json": json.dumps({"patterns": [{"pattern_id": "DOM-1", "title": "oracle"}]}).encode()},
    )
    _write_store(
        knowledge, "codewissen",
        {"modules.jsonl": b'{"node_id":"MOD-1","module_name":"vault","package_id":"alpha"}\n'},
    )
    _write_store(
        knowledge, "laufzeitwissen",
        {"runtime.json": json.dumps({"telemetry_id": "TEL-1", "epoch": 7}).encode()},
    )
    _write_store(
        knowledge, "verifikationswissen",
        {"invariant.json": json.dumps({"record_id": "KNOW-1", "kind": "invariant", "title": "conserve"}).encode()},
    )
    _write_store(knowledge, "graphwissen", {"graph.sql": b"CREATE PROPERTY GRAPH shadow;"})

    bq = tmp_path / "bq_exports"
    bq.mkdir()
    with gzip.open(bq / "batch.json.gz", "wt", encoding="utf-8") as handle:
        handle.write(json.dumps({"calibration_id": "CAL-1", "vuln_package_digest": "v", "patched_package_digest": "p"}) + "\n")
        handle.write(json.dumps({"combo_id": "COMBO-1", "triplet_signature": "A>B>C"}) + "\n")
    ddl = tmp_path / "ddl"
    ddl.mkdir()
    (ddl / "view.json").write_text(json.dumps({"property_id": "VIEW-1", "title": "graph view"}), encoding="utf-8")

    sophia = tmp_path / "sophia.db"
    conn = sqlite3.connect(sophia)
    conn.execute(
        "CREATE TABLE sophia_episodes (episode_id TEXT PRIMARY KEY, topology_hash TEXT, invariant_id TEXT, "
        "target_descriptor TEXT, verdict TEXT, confidence REAL, tokens_saved_estimate INTEGER, "
        "hit_count INTEGER, created_at TEXT, notes TEXT, cot_trajectory TEXT, negative_cache INTEGER)"
    )
    conn.execute(
        "INSERT INTO sophia_episodes VALUES ('EP-1','topo','inv','target','verified_pattern',0.9,10,1,'now','note',NULL,0)"
    )
    conn.commit()
    conn.close()
    puma = tmp_path / "move_rules.metta"
    puma.write_text("(= (is-hot-potato $struct) (not (has-ability $struct drop)))", encoding="utf-8")
    cognee = tmp_path / "cognee.json"
    cognee.write_text(
        json.dumps(
            {
                "format": "Cognee-ECL-v1",
                "insights": [
                    {
                        "insight_id": "COG-1", "run_id": "RUN-1", "strategy_arm": "arm",
                        "failure_category": "ORACLE", "ucb1_penalty_delta": -0.15,
                        "consecutive_contradictions": 1, "harness_repair_rule": "guard",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    db_path = tmp_path / "wired.lbug"
    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=1) as engine:
        assert engine.derive_knowledge_next_decision()["decision"] == "NO_KNOWLEDGE_AVAILABLE"
        first = engine.wire_knowledge_and_memory(
            knowledge,
            bq_exports_root=bq,
            bigquery_ddl_root=ddl,
            sophia_db_path=sophia,
            puma_rules_path=puma,
            cognee_feedback_path=cognee,
        )
        assert first["status"] == "WIRED_WITH_SOURCE_PROVENANCE"
        assert first["components"]["knowledge_stores"]["status"] == "OK"
        assert first["next_decision"]["decision"] == "REVIEW_DOMAIN_PATTERN"
        assert first["next_decision"]["target_id"] == "DOM-1"
        counts_first = engine.count_summary()
        assert counts_first["node:KnowledgeDecisionNode"] == 1
        assert counts_first["node:DomainPatternNode"] == 5
        assert counts_first["node:PropertySpecTemplateNode"] == 2
        assert counts_first["node:CalibrationPairNode"] == 1
        assert counts_first["node:MultiDefectComboNode"] == 1
        assert counts_first["node:SophiaEpisode"] == 1
        assert counts_first["node:CogneeFeedbackNode"] == 1
        digest_first = engine._exec(
            "MATCH (c:CogneeFeedbackNode {insight_id: 'COG-1'}) RETURN c.content_digest"
        )[0][0]
        assert digest_first and digest_first != "RUN-1"
        second = engine.wire_knowledge_and_memory(
            knowledge,
            bq_exports_root=bq,
            bigquery_ddl_root=ddl,
            sophia_db_path=sophia,
            puma_rules_path=puma,
            cognee_feedback_path=cognee,
        )
        assert second["status"] == first["status"]
        assert second["next_decision"]["decision_id"] == first["next_decision"]["decision_id"]
        assert engine.count_summary() == counts_first
        assert engine._exec(
            "MATCH (c:CogneeFeedbackNode {insight_id: 'COG-1'}) RETURN c.content_digest"
        )[0][0] == digest_first
    with LadybugGraphEngine(
        db_path, buffer_pool_mb=64, max_num_threads=1, read_only=True, ensure_schema=False
    ) as reader:
        reopened = reader.derive_knowledge_next_decision()
        assert reopened["decision"] == second["next_decision"]["decision"]
        assert reopened["target_id"] == second["next_decision"]["target_id"]
        assert reopened["source_digest"] == second["next_decision"]["source_digest"]


def test_missing_bq_export_directory_is_not_measured_zero(tmp_path: pathlib.Path) -> None:
    with LadybugGraphEngine(tmp_path / "missing.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        result = engine.import_knowledge_stores(
            tmp_path / "knowledge", bq_exports_root=tmp_path / "absent_bq"
        )
        assert result["status"] == "PARTIAL"
        assert result["bq_exports"]["status"] == "MISSING"
        assert result["bq_exports"]["files"] is None
        assert result["bq_exports"]["records_read"] is None


def test_manifest_digest_accepts_raw_or_crlf_normalized_lf_but_not_corruption(
    tmp_path: pathlib.Path,
) -> None:
    knowledge = tmp_path / "knowledge"
    lf_bytes = b'{"patterns":[{"pattern_id":"DOM-LF","title":"oracle"}]}\n'
    crlf_bytes = lf_bytes.replace(b"\n", b"\r\n")
    _write_store(knowledge, "dokuwissen", {"catalog.json": crlf_bytes})
    # The helper wrote the raw CRLF hash. Replace only the fixture's expected
    # entry with the canonical LF hash to model the real Windows checkout.
    manifest_path = knowledge / "dokuwissen" / "STORE_MANIFEST.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"][0]["sha256"] = hashlib.sha256(lf_bytes).hexdigest()
    manifest["files"][0]["size_bytes"] = len(lf_bytes)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    verified = LadybugGraphEngine.read_knowledge_store_manifest(manifest_path)
    assert verified["files"][0]["status"] == "VERIFIED"
    assert verified["files"][0]["digest_normalization"] == "CRLF_TO_LF"
    assert verified["files"][0]["actual_sha256"] == hashlib.sha256(lf_bytes).hexdigest()
    (manifest_path.parent / "catalog.json").write_bytes(b'{"patterns":[]}\n')
    corrupted = LadybugGraphEngine.read_knowledge_store_manifest(manifest_path)
    assert corrupted["files"][0]["status"] == "DIGEST_MISMATCH"


def test_cognee_isolated_roundtrip_rollback_receipt(tmp_path: pathlib.Path) -> None:
    # Cognee imports the legacy writer lock module; keep it in a kuzu-free
    # subprocess so Ladybug's pybind11 collision guard remains intact.
    code = r"""
import json, pathlib, sys
from edge_memory.cognee_ecl_pipeline import CogneeEclPipeline
receipt = CogneeEclPipeline(storage_path=str(pathlib.Path(sys.argv[1]) / 'unused.json')).prove_isolated_roundtrip_rollback(sys.argv[1])
print(json.dumps(receipt, sort_keys=True))
"""
    proc = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)],
        cwd=ROOT,
        capture_output=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")
    receipt = json.loads(proc.stdout.decode("utf-8").splitlines()[-1])
    assert receipt["status"] == "ROUNDTRIP_ROLLBACK_VERIFIED"
    assert receipt["roundtrip_ok"] is True
    assert receipt["rollback_ok"] is True
    assert receipt["baseline_digest"] == receipt["rollback_digest"]
    assert receipt["roundtrip_digest"] != receipt["baseline_digest"]
    assert receipt["content_digest"] != receipt["run_id"]
    assert receipt["native_openclaw_memory_touched"] is False
    assert receipt["production_ucb_exported"] is False
    assert receipt["e3"] == 0
    assert receipt["full_loop_accepted"] is False
