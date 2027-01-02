"""PKG-145: real LadybugDB AST/CFG/CPG parity tests (no Kuzu import).

These tests exercise the PKG-145 parity work end to end against a throwaway
LadybugDB temp database only. They never touch a productive DB and never import
kuzu:

* AST/CFG/CPG node + edge ingestion from the canonical
  ``_extract_ast_cfg_cpg_bundle`` dict forms (Kuzu parity, no kuzu import),
* idempotency and ``content_digest``/``source_generation`` binding,
* missing endpoints are counted, never materialised as detached nodes,
* the Rust-compatibility columns on ``CpgNode``
  (``node_id``/``protocol_name``/``node_type``/``is_entry`` with
  ``cpg_id == node_id`` and ``protocol == protocol_name``),
* ``UPGRADED_FROM``/``PINNED_TO`` Skry ingestion,
* in-place ``ensure_v27_schema`` migration of a legacy temp DB without a reset,
* PKG-148 additive, idempotent migration of the historical Kuzu
  L2/W1-W10 Arrow + index snapshots and BigQuery/Neo4j-style CPG JSON exports
  with canonical_finding_key dedup, enrichment preservation and a
  Writer->Reader->Effect receipt verified from a read-only connection,
* PKG-148 CR3: duplicate L2 rows fill the kept first record's still-empty
  fields (no silent field loss across or within sources), and every
  Arrow/Index/Summary/Projection source file is read exactly once as
  immutable bytes so the provenance digest binds to the bytes that were
  actually imported (atomic publisher replacement safe).
"""
from __future__ import annotations

import gc
import json
import sys
import types

import edge_memory.ladybug_graph_engine as ladybug_engine
from edge_memory.ladybug_graph_engine import (
    CANONICAL_W1_TO_W10_KEYS,
    L2_ARROW_ROW_FIELDS,
    LadybugGraphEngine,
    _l2_rows_from_index,
    compute_canonical_finding_key,
)


def _bundle():
    """Canonical _extract_ast_cfg_cpg_bundle shape (id-keyed maps + edge lists)."""
    cpg_nodes = {
        "CPG_MOD_alpha::0x1::vault": {
            "node_id": "CPG_MOD_alpha::0x1::vault",
            "protocol_name": "alpha",
            "module_id": "alpha::0x1::vault",
            "function_name": "vault",
            "node_type": "MODULE_DEF",
            "is_entry": False,
        },
        "CPG_FN_alpha::0x1::vault::withdraw": {
            "node_id": "CPG_FN_alpha::0x1::vault::withdraw",
            "protocol_name": "alpha",
            "module_id": "alpha::0x1::vault",
            "function_name": "withdraw",
            "node_type": "FUNCTION_ENTRY",
            "is_entry": True,
        },
        "CPG_FN_alpha::0x1::vault::helper": {
            "node_id": "CPG_FN_alpha::0x1::vault::helper",
            "protocol_name": "alpha",
            "module_id": "alpha::0x1::vault",
            "function_name": "helper",
            "node_type": "FUNCTION_ENTRY",
            "is_entry": False,
        },
        "CPG_FN_beta::0x1::vault::withdraw": {
            "node_id": "CPG_FN_beta::0x1::vault::withdraw",
            "protocol_name": "beta",
            "module_id": "beta::0x1::vault",
            "function_name": "withdraw",
            "node_type": "FUNCTION_ENTRY",
            "is_entry": True,
        },
    }
    ast_nodes = {
        "AST_MOD_alpha::0x1::vault": {
            "node_id": "AST_MOD_alpha::0x1::vault",
            "cpg_node_id": "CPG_MOD_alpha::0x1::vault",
            "module_id": "alpha::0x1::vault",
            "function_name": "vault",
            "ast_kind": "module_definition",
            "code_text": "module alpha::vault",
            "line_number": 1,
        },
        "AST_FN_alpha::0x1::vault::withdraw": {
            "node_id": "AST_FN_alpha::0x1::vault::withdraw",
            "cpg_node_id": "CPG_FN_alpha::0x1::vault::withdraw",
            "module_id": "alpha::0x1::vault",
            "function_name": "withdraw",
            "ast_kind": "function_definition",
            "code_text": "fun withdraw(pool: &mut Pool)",
            "line_number": 4,
        },
        "AST_FN_alpha::0x1::vault::helper": {
            "node_id": "AST_FN_alpha::0x1::vault::helper",
            "cpg_node_id": "CPG_FN_alpha::0x1::vault::helper",
            "module_id": "alpha::0x1::vault",
            "function_name": "helper",
            "ast_kind": "function_definition",
            "code_text": "fun helper()",
            "line_number": 9,
        },
        "AST_PARAM_alpha::0x1::vault::withdraw::pool": {
            "node_id": "AST_PARAM_alpha::0x1::vault::withdraw::pool",
            "cpg_node_id": "CPG_FN_alpha::0x1::vault::withdraw",
            "module_id": "alpha::0x1::vault",
            "function_name": "withdraw",
            "ast_kind": "parameter",
            "code_text": "pool: &mut Pool",
            "line_number": 4,
        },
    }
    cfg_blocks = {
        "CFG_alpha::0x1::vault::withdraw::0": {
            "block_id": "CFG_alpha::0x1::vault::withdraw::0",
            "cpg_node_id": "CPG_FN_alpha::0x1::vault::withdraw",
            "module_id": "alpha::0x1::vault",
            "function_name": "withdraw",
            "block_kind": "entry",
            "condition_expr": "",
            "block_index": 0,
        },
        "CFG_alpha::0x1::vault::withdraw::1": {
            "block_id": "CFG_alpha::0x1::vault::withdraw::1",
            "cpg_node_id": "CPG_FN_alpha::0x1::vault::withdraw",
            "module_id": "alpha::0x1::vault",
            "function_name": "withdraw",
            "block_kind": "branch",
            "condition_expr": "pool.balance > 0",
            "block_index": 1,
        },
        "CFG_alpha::0x1::vault::withdraw::2": {
            "block_id": "CFG_alpha::0x1::vault::withdraw::2",
            "cpg_node_id": "CPG_FN_alpha::0x1::vault::withdraw",
            "module_id": "alpha::0x1::vault",
            "function_name": "withdraw",
            "block_kind": "exit",
            "condition_expr": "",
            "block_index": 2,
        },
    }
    taint_flows = {
        "TAINT-alpha::0x1::vault::withdraw::0": {
            "flow_id": "TAINT-alpha::0x1::vault::withdraw::0",
            "id": "TAINT-alpha::0x1::vault::withdraw::0",
            "defect_class": "B5",
            "severity": "HIGH",
            "source": "oracle",
            "sink": "abort",
            "taint_kind": "TreeTracer->MoveAbort",
        },
    }
    ast_child_edges = [
        {"src": "AST_MOD_alpha::0x1::vault", "dst": "AST_FN_alpha::0x1::vault::withdraw", "child_role": "function_member", "child_index": 0},
        {"src": "AST_FN_alpha::0x1::vault::withdraw", "dst": "AST_PARAM_alpha::0x1::vault::withdraw::pool", "child_role": "parameter", "child_index": 0},
        {"src": "AST_MOD_alpha::0x1::vault", "dst": "AST_MISSING", "child_role": "ghost", "child_index": 1},
    ]
    cfg_next_edges = [
        {"src": "CFG_alpha::0x1::vault::withdraw::0", "dst": "CFG_alpha::0x1::vault::withdraw::1", "branch_kind": "fallthrough", "guard_expr": ""},
        {"src": "CFG_alpha::0x1::vault::withdraw::1", "dst": "CFG_alpha::0x1::vault::withdraw::2", "branch_kind": "then", "guard_expr": "pool.balance > 0"},
        {"src": "CFG_alpha::0x1::vault::withdraw::1", "dst": "CFG_MISSING", "branch_kind": "else", "guard_expr": ""},
    ]
    data_dep_edges = [
        {"src": "AST_PARAM_alpha::0x1::vault::withdraw::pool", "dst": "AST_FN_alpha::0x1::vault::withdraw", "var_name": "pool", "dep_kind": "read"},
        {"src": "AST_MISSING", "dst": "AST_FN_alpha::0x1::vault::withdraw", "var_name": "x", "dep_kind": "read"},
    ]
    calls_cpg_edges = [
        {"src": "CPG_FN_alpha::0x1::vault::withdraw", "dst": "CPG_FN_alpha::0x1::vault::helper", "call_site": "call_helper", "call_kind": "internal"},
        {"src": "CPG_FN_alpha::0x1::vault::withdraw", "dst": "CPG_FN_MISSING", "call_site": "call_ghost", "call_kind": "external"},
    ]
    acquires_edges = [
        {"src": "CPG_FN_alpha::0x1::vault::withdraw", "dst": "CPG_FN_alpha::0x1::vault::helper"},
        {"src": "CPG_FN_alpha::0x1::vault::withdraw", "dst": "CPG_FN_MISSING"},
    ]
    taint_reaches_edges = [
        {"src": "CPG_FN_alpha::0x1::vault::withdraw", "flow_id": "TAINT-alpha::0x1::vault::withdraw::0", "sink_node_id": "CPG_FN_alpha::0x1::vault::helper", "taint_kind": "TreeTracer->MoveAbort"},
        {"src": "CPG_FN_alpha::0x1::vault::withdraw", "flow_id": "TAINT-MISSING", "sink_node_id": "CPG_FN_MISSING", "taint_kind": "x"},
    ]
    return {
        "cpg_nodes": cpg_nodes,
        "ast_nodes": ast_nodes,
        "cfg_blocks": cfg_blocks,
        "taint_flows": taint_flows,
        "ast_child_edges": ast_child_edges,
        "cfg_next_edges": cfg_next_edges,
        "data_dep_edges": data_dep_edges,
        "calls_cpg_edges": calls_cpg_edges,
        "acquires_edges": acquires_edges,
        "taint_reaches_edges": taint_reaches_edges,
    }


def test_ast_cfg_cpg_bundle_ingest_is_idempotent_and_counted(tmp_path):
    db_path = tmp_path / "ast_cfg_cpg.lbug"
    bundle = _bundle()
    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=2) as engine:
        before = engine.count_summary()
        stats = engine.ingest_movy_repo_graph(source_generation="gen-cpg-1", **bundle)
        after = engine.count_summary()
        stats2 = engine.ingest_movy_repo_graph(source_generation="gen-cpg-1", **bundle)
        after2 = engine.count_summary()

        assert before["node:AstNode"] == 0
        assert before["node:CfgBlock"] == 0
        assert before["node:TaintFlow"] == 0

        assert stats["source_generation"] == "gen-cpg-1"
        assert stats["cpg_nodes_ingested"] == 4
        assert stats["ast_nodes_ingested"] == 4
        assert stats["cfg_blocks_ingested"] == 3
        assert stats["taint_flows_ingested"] == 1
        assert stats["ast_child_edges_ingested"] == 2
        assert stats["ast_child_edges_skipped_missing_endpoint"] == 1
        assert stats["cfg_next_edges_ingested"] == 2
        assert stats["cfg_next_edges_skipped_missing_endpoint"] == 1
        assert stats["data_dep_edges_ingested"] == 1
        assert stats["data_dep_edges_skipped_missing_endpoint"] == 1
        assert stats["cpg_calls_edges_ingested"] == 1
        assert stats["cpg_calls_edges_skipped_missing_endpoint"] == 1
        assert stats["cpg_acquires_edges_ingested"] == 1
        assert stats["cpg_acquires_edges_skipped_missing_endpoint"] == 1
        assert stats["taint_reaches_edges_ingested"] == 1
        assert stats["taint_reaches_edges_skipped_missing_endpoint"] == 1

        assert after["node:CpgNode"] == 4
        assert after["node:AstNode"] == 4
        assert after["node:CfgBlock"] == 3
        assert after["node:TaintFlow"] == 1
        assert after["rel:AST_CHILD"] == 2
        assert after["rel:CFG_NEXT"] == 2
        assert after["rel:DATA_DEP"] == 1
        assert after["rel:CPG_CALLS"] == 1
        assert after["rel:CPG_ACQUIRES"] == 1
        assert after["rel:TAINT_SOURCE_OF"] == 1
        assert after["rel:TAINT_SINKS_INTO"] == 1

        # Idempotency: a second identical ingest changes nothing.
        assert stats2 == stats
        assert after2 == after

        # content_digest is bound to the source generation on the new nodes.
        assert {row[0] for row in engine._exec("MATCH (a:AstNode) RETURN a.content_digest")} == {"gen-cpg-1"}
        assert {row[0] for row in engine._exec("MATCH (b:CfgBlock) RETURN b.content_digest")} == {"gen-cpg-1"}
        assert {row[0] for row in engine._exec("MATCH (t:TaintFlow) RETURN t.content_digest")} == {"gen-cpg-1"}

        # Missing endpoints are counted, never materialised as detached nodes.
        ast_ids = {row[0] for row in engine._exec("MATCH (a:AstNode) RETURN a.node_id")}
        cfg_ids = {row[0] for row in engine._exec("MATCH (b:CfgBlock) RETURN b.block_id")}
        cpg_ids = {row[0] for row in engine._exec("MATCH (c:CpgNode) RETURN c.cpg_id")}
        assert "AST_MISSING" not in ast_ids
        assert "CFG_MISSING" not in cfg_ids
        assert "CPG_FN_MISSING" not in cpg_ids

        # Edge properties land on the right relations.
        assert engine._exec(
            "MATCH (:AstNode {node_id: 'AST_MOD_alpha::0x1::vault'})-[r:AST_CHILD]->"
            "(:AstNode {node_id: 'AST_FN_alpha::0x1::vault::withdraw'}) "
            "RETURN r.child_role, r.child_index"
        ) == [["function_member", 0]]
        assert engine._exec(
            "MATCH (:CfgBlock {block_id: 'CFG_alpha::0x1::vault::withdraw::1'})-[r:CFG_NEXT]->"
            "(:CfgBlock {block_id: 'CFG_alpha::0x1::vault::withdraw::2'}) "
            "RETURN r.branch_kind, r.guard_expr"
        ) == [["then", "pool.balance > 0"]]
        assert engine._exec(
            "MATCH (:AstNode {node_id: 'AST_PARAM_alpha::0x1::vault::withdraw::pool'})-[r:DATA_DEP]->"
            "(:AstNode {node_id: 'AST_FN_alpha::0x1::vault::withdraw'}) "
            "RETURN r.var_name, r.dep_kind"
        ) == [["pool", "read"]]
        assert engine._exec(
            "MATCH (:CpgNode {cpg_id: 'CPG_FN_alpha::0x1::vault::withdraw'})-[r:CPG_CALLS]->"
            "(:CpgNode {cpg_id: 'CPG_FN_alpha::0x1::vault::helper'}) RETURN r.variable_name"
        ) == [["call_helper"]]
        assert engine._exec(
            "MATCH (:CpgNode {cpg_id: 'CPG_FN_alpha::0x1::vault::withdraw'})-[r:CPG_ACQUIRES]->"
            "(:CpgNode {cpg_id: 'CPG_FN_alpha::0x1::vault::helper'}) RETURN count(r)"
        ) == [[1]]
        assert engine._exec(
            "MATCH (:CpgNode {cpg_id: 'CPG_FN_alpha::0x1::vault::withdraw'})-[:TAINT_SOURCE_OF]->"
            "(:TaintFlow {flow_id: 'TAINT-alpha::0x1::vault::withdraw::0'}) RETURN count(*)"
        ) == [[1]]
        assert engine._exec(
            "MATCH (:TaintFlow {flow_id: 'TAINT-alpha::0x1::vault::withdraw::0'})-[:TAINT_SINKS_INTO]->"
            "(:CpgNode {cpg_id: 'CPG_FN_alpha::0x1::vault::helper'}) RETURN count(*)"
        ) == [[1]]

    with LadybugGraphEngine(db_path, read_only=True, buffer_pool_mb=64, max_num_threads=1) as reader:
        assert reader.count_summary() == after


def test_bundle_endpoint_existence_uses_ingest_cache_and_keeps_missing_skips(monkeypatch):
    bundle = _bundle()
    written_ids = (
        set(bundle["cpg_nodes"])
        | set(bundle["ast_nodes"])
        | set(bundle["cfg_blocks"])
        | set(bundle["taint_flows"])
    )
    endpoint_lookups = []
    batch_writes = []
    db_ids = set()
    engine = object.__new__(LadybugGraphEngine)

    def fake_exec(query, params=None):
        if " RETURN n." in query and " LIMIT 1" in query:
            endpoint_lookups.append((query, dict(params or {})))
            value = params["v"]
            return [[value]] if value in db_ids else []
        if query.lstrip().startswith("UNWIND $rows AS row"):
            rows = list((params or {}).get("rows") or [])
            batch_writes.append((query, rows))
            for row in rows:
                if "MERGE (c:CpgNode" in query:
                    db_ids.add(row["cpg_id"])
                elif "MERGE (a:AstNode" in query:
                    db_ids.add(row["node_id"])
                elif "MERGE (b:CfgBlock" in query:
                    db_ids.add(row["block_id"])
                elif "MERGE (t:TaintFlow" in query:
                    db_ids.add(row["flow_id"])
        return []

    def fail_single_upsert(*_args, **_kwargs):
        raise AssertionError("bundle ingest must use bounded UNWIND batches")

    monkeypatch.setattr(engine, "_exec", fake_exec)
    monkeypatch.setattr(engine, "upsert_cpg_node", fail_single_upsert)
    monkeypatch.setattr(engine, "upsert_ast_node", fail_single_upsert)
    monkeypatch.setattr(engine, "upsert_cfg_block", fail_single_upsert)
    monkeypatch.setattr(engine, "upsert_taint_flow", fail_single_upsert)
    monkeypatch.setattr(engine, "link_taint_reaches", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(engine, "ensure_cross_layer_bridges", lambda: {})
    stats = engine.ingest_movy_repo_graph(source_generation="gen-cpg-cache", **bundle)

    # Every successfully upserted bundle endpoint is answered from the
    # ingest-local cache, not looked up again with a single-node query.
    assert endpoint_lookups
    assert all(params["v"] not in written_ids for _query, params in endpoint_lookups)

    # Unknown endpoints still use the read-only DB existence check and
    # retain the exact fail-closed skip accounting (no ghost nodes/edges).
    assert {params["v"] for _query, params in endpoint_lookups} >= {
        "AST_MISSING",
        "CFG_MISSING",
        "CPG_FN_MISSING",
        "TAINT-MISSING",
    }
    for key in (
        "ast_child_edges_skipped_missing_endpoint",
        "cfg_next_edges_skipped_missing_endpoint",
        "data_dep_edges_skipped_missing_endpoint",
        "cpg_calls_edges_skipped_missing_endpoint",
        "cpg_acquires_edges_skipped_missing_endpoint",
        "taint_reaches_edges_skipped_missing_endpoint",
    ):
        assert stats[key] == 1
    assert stats["ast_child_edges_ingested"] == 2
    assert stats["cfg_next_edges_ingested"] == 2
    assert stats["data_dep_edges_ingested"] == 1
    assert stats["cpg_calls_edges_ingested"] == 1
    assert stats["cpg_acquires_edges_ingested"] == 1
    assert stats["taint_reaches_edges_ingested"] == 1

    # All four node types use UNWIND.  A second identical run emits the same
    # bounded writes and retains the same idempotent stats/missing-endpoint
    # decisions; native state parity is covered by the integration test above.
    for marker in ("CpgNode", "AstNode", "CfgBlock", "TaintFlow"):
        assert any(f"MERGE" in query and marker in query for query, _rows in batch_writes)
    first_writes = batch_writes.copy()
    first_lookups = endpoint_lookups.copy()
    stats2 = engine.ingest_movy_repo_graph(source_generation="gen-cpg-cache", **bundle)
    assert stats2 == stats
    assert batch_writes[len(first_writes):] == first_writes
    assert endpoint_lookups[len(first_lookups):] == first_lookups


def test_bundle_node_upserts_are_bounded_unwind_batches(monkeypatch):
    monkeypatch.setattr(ladybug_engine, "_MOVY_REPO_GRAPH_UPSERT_BATCH_SIZE", 2)
    engine = object.__new__(LadybugGraphEngine)
    writes = []

    def fake_exec(query, params=None):
        if query.lstrip().startswith("UNWIND $rows AS row"):
            writes.append((query, list((params or {}).get("rows") or [])))
        return []

    monkeypatch.setattr(engine, "_exec", fake_exec)
    monkeypatch.setattr(engine, "ensure_cross_layer_bridges", lambda: {})
    stats = engine.ingest_movy_repo_graph(
        source_generation="gen-batches",
        cpg_nodes=[{"node_id": f"CPG-{index}"} for index in range(5)],
        ast_nodes=[{"node_id": f"AST-{index}"} for index in range(5)],
        cfg_blocks=[{"block_id": f"CFG-{index}"} for index in range(5)],
        taint_flows=[{"flow_id": f"TAINT-{index}"} for index in range(5)],
    )

    for marker, stat_key in (
        ("CpgNode", "cpg_nodes_ingested"),
        ("AstNode", "ast_nodes_ingested"),
        ("CfgBlock", "cfg_blocks_ingested"),
        ("TaintFlow", "taint_flows_ingested"),
    ):
        batches = [(query, rows) for query, rows in writes if f"MERGE" in query and marker in query]
        assert len(batches) == 3
        assert [len(rows) for _query, rows in batches] == [2, 2, 1]
        assert all(query.lstrip().startswith("UNWIND $rows AS row") for query, _rows in batches)
        assert stats[stat_key] == 5


def test_bundle_batch_rows_and_clauses_match_single_upsert_semantics(monkeypatch):
    cpg = {
        "node_id": "CPG-SEM",
        "protocol_name": "pkg",
        "cpg_vec_64": [0.25, float("nan")],
        "first_affected": None,
        "first_fixed": None,
        "is_entry": "false",
        "is_stale": True,
    }
    ast = {"node_id": "AST-SEM", "cpg_node_id": "CPG-SEM", "code_text": "new code", "line_number": 0}
    cfg = {"block_id": "CFG-SEM", "condition_expr": "", "block_index": 0}
    taint = {"flow_id": "TAINT-SEM", "source": "new source", "sink": "", "severity": "high"}
    enriched = [
        {**record, "content_digest": "gen-semantics"}
        for record in (cpg, ast, cfg, taint)
    ]

    def capture_single(method_name, record, **kwargs):
        calls = []
        single = object.__new__(LadybugGraphEngine)

        def fake_exec(query, params=None):
            calls.append((query, dict(params or {})))
            return []

        monkeypatch.setattr(single, "_exec", fake_exec)
        getattr(single, method_name)(record, **kwargs)
        assert len(calls) == 1
        assert not calls[0][0].lstrip().startswith("UNWIND")
        return calls[0]

    single_regular = [
        capture_single("upsert_cpg_node", enriched[0], _preserve_content_digest=False),
        capture_single("upsert_ast_node", enriched[1], _historical_migration=False),
        capture_single("upsert_cfg_block", enriched[2], _historical_migration=False),
        capture_single("upsert_taint_flow", enriched[3], _historical_migration=False),
    ]

    engine = object.__new__(LadybugGraphEngine)
    writes = []

    def fake_exec(query, params=None):
        if query.lstrip().startswith("UNWIND $rows AS row"):
            writes.append((query, list((params or {}).get("rows") or [])))
        return []

    monkeypatch.setattr(engine, "_exec", fake_exec)
    monkeypatch.setattr(engine, "ensure_cross_layer_bridges", lambda: {})
    payload = {
        "source_generation": "gen-semantics",
        "cpg_nodes": [cpg],
        "ast_nodes": [ast],
        "cfg_blocks": [cfg],
        "taint_flows": [taint],
    }
    engine.ingest_movy_repo_graph(**payload)
    assert len(writes) == 4

    # Batch parameters are exactly the public single-upsert parameters; the
    # additional has_* flags only preserve optional-field presence semantics.
    for (query, rows), (_single_query, single_params) in zip(writes, single_regular):
        assert len(rows) == 1
        row = rows[0]
        assert {key: value for key, value in row.items() if not key.startswith("has_")} == single_params
        assert "ON CREATE SET" in query and "ON MATCH SET" in query

    cpg_query, ast_query, cfg_query, taint_query = [query for query, _rows in writes]
    cpg_match = cpg_query.split("ON MATCH SET", 1)[1]
    ast_match = ast_query.split("ON MATCH SET", 1)[1]
    cfg_match = cfg_query.split("ON MATCH SET", 1)[1]
    taint_match = taint_query.split("ON MATCH SET", 1)[1]
    assert cpg_match.endswith("c.content_digest = row.content_digest")
    assert (
        "a.code_text = CASE WHEN NOT row.has_code_text THEN a.code_text "
        "WHEN row.code_text IS NULL OR row.code_text = '' THEN a.code_text ELSE row.code_text END"
    ) in ast_match
    assert (
        "a.module_id = CASE WHEN NOT row.has_module_id THEN a.module_id "
        "WHEN a.module_id IS NULL OR a.module_id = '' THEN row.module_id ELSE a.module_id END"
    ) in ast_match
    assert (
        "a.line_number = CASE WHEN row.line_number IS NULL THEN a.line_number "
        "WHEN a.line_number IS NULL THEN row.line_number ELSE a.line_number END"
    ) in ast_match
    assert (
        "b.condition_expr = CASE WHEN NOT row.has_condition_expr THEN b.condition_expr "
        "WHEN row.condition_expr IS NULL OR row.condition_expr = '' "
        "THEN b.condition_expr ELSE row.condition_expr END"
    ) in cfg_match
    assert (
        "b.block_index = CASE WHEN row.block_index IS NULL THEN b.block_index "
        "WHEN b.block_index IS NULL THEN row.block_index ELSE b.block_index END"
    ) in cfg_match
    assert (
        "t.source = CASE WHEN NOT row.has_source THEN t.source "
        "WHEN row.source IS NULL OR row.source = '' THEN t.source ELSE row.source END"
    ) in taint_match
    assert writes[1][1][0]["has_module_id"] is False
    assert writes[1][1][0]["has_code_text"] is True
    assert writes[1][1][0]["has_content_digest"] is True
    assert writes[2][1][0]["has_function_name"] is False
    assert writes[3][1][0]["has_defect_class"] is False

    writes.clear()
    engine.ingest_movy_repo_graph(_historical_migration=True, **payload)
    historical = {query.split("MERGE (", 1)[1].split(" ", 1)[0]: query for query, _rows in writes}
    cpg_historical = historical["c:CpgNode"].split("ON MATCH SET", 1)[1]
    ast_historical = historical["a:AstNode"].split("ON MATCH SET", 1)[1]
    taint_historical = historical["t:TaintFlow"].split("ON MATCH SET", 1)[1]
    assert (
        "c.content_digest = CASE WHEN c.content_digest IS NULL OR c.content_digest = '' "
        "THEN row.content_digest ELSE c.content_digest END"
    ) in cpg_historical
    assert (
        "a.code_text = CASE WHEN NOT row.has_code_text THEN a.code_text "
        "WHEN a.code_text IS NULL OR a.code_text = '' THEN row.code_text ELSE a.code_text END"
    ) in ast_historical
    assert (
        "t.source = CASE WHEN NOT row.has_source THEN t.source "
        "WHEN t.source IS NULL OR t.source = '' THEN row.source ELSE t.source END"
    ) in taint_historical


def test_cpg_node_rust_compatibility_columns(tmp_path):
    db_path = tmp_path / "cpg_compat.lbug"
    bundle = _bundle()
    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=2) as engine:
        engine.ingest_movy_repo_graph(source_generation="gen-compat", **bundle)

        columns = engine._table_columns("CpgNode")
        assert {"cpg_id", "protocol", "node_id", "protocol_name", "node_type", "is_entry"} <= columns

        rows = engine._exec(
            "MATCH (c:CpgNode) RETURN c.cpg_id, c.node_id, c.protocol, c.protocol_name, c.node_type, c.is_entry"
        )
        assert rows
        for cpg_id, node_id, protocol, protocol_name, _node_type, _is_entry in rows:
            assert cpg_id == node_id
            assert protocol == protocol_name
        by_id = {row[0]: row for row in rows}
        assert by_id["CPG_FN_alpha::0x1::vault::withdraw"][4:] == ["FUNCTION_ENTRY", True]
        assert by_id["CPG_FN_alpha::0x1::vault::helper"][4:] == ["FUNCTION_ENTRY", False]
        assert by_id["CPG_MOD_alpha::0x1::vault"][4:] == ["MODULE_DEF", False]

        # The legacy Movy form (cpg_id/protocol only) also fills the mirrors.
        engine.upsert_cpg_node(
            {
                "cpg_id": "CPG_FN_gamma::0x1::vault::deposit",
                "protocol": "gamma",
                "module_id": "gamma::0x1::vault",
                "function_name": "deposit",
                "content_digest": "gen-compat",
            }
        )
        legacy = engine._exec(
            "MATCH (c:CpgNode {cpg_id: 'CPG_FN_gamma::0x1::vault::deposit'}) "
            "RETURN c.cpg_id, c.node_id, c.protocol, c.protocol_name"
        )
        assert legacy == [
            [
                "CPG_FN_gamma::0x1::vault::deposit",
                "CPG_FN_gamma::0x1::vault::deposit",
                "gamma",
                "gamma",
            ]
        ]


def test_skry_upgraded_from_and_pinned_to(tmp_path):
    db_path = tmp_path / "skry_upgrade.lbug"
    functions = [
        ("movy-pkg:alpha:function:1", "alpha::0x1::vault::withdraw#gen-old@alpha"),
        ("movy-pkg:alpha:function:2", "alpha::0x1::vault::withdraw#gen-new@alpha"),
    ]
    skry_edges = [
        {
            "from": "alpha::0x1::vault::withdraw#gen-new@alpha",
            "rel": "UPGRADED_FROM",
            "to": "alpha::0x1::vault::withdraw#gen-old@alpha",
            "old_digest": "gen-old",
            "new_digest": "gen-new",
        },
        {
            "from": "alpha::0x1::vault::withdraw#gen-new@alpha",
            "rel": "PINNED_TO",
            "to": "OBJ-CKPT-alpha::0x1::vault-checkpoint",
            "checkpoint": 7,
        },
        {
            "from": "alpha::0x1::vault::withdraw#gen-new@alpha",
            "rel": "UPGRADED_FROM",
            "to": "alpha::0x1::vault::missing#gen-old@alpha",
        },
    ]
    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=1) as engine:
        stats = engine.ingest_movy_repo_graph(
            functions=functions, skry_edges=skry_edges, source_generation="gen-new"
        )
        assert stats["skry_upgraded_from"] == 1
        assert stats["skry_pinned_to"] == 1
        assert stats["skry_edges_skipped_missing_endpoint"] == 1

        upgraded = engine._exec(
            "MATCH (a:ProgramNode {node_id: 'FN-alpha::0x1::vault::withdraw#gen-new@alpha'})"
            "-[r:UPGRADED_FROM]->"
            "(b:ProgramNode {node_id: 'FN-alpha::0x1::vault::withdraw#gen-old@alpha'}) "
            "RETURN r.old_digest, r.new_digest"
        )
        assert upgraded == [["gen-old", "gen-new"]]
        pinned = engine._exec(
            "MATCH (p:ProgramNode {node_id: 'FN-alpha::0x1::vault::withdraw#gen-new@alpha'})"
            "-[r:PINNED_TO]->(o:StateObjectNode) "
            "RETURN o.object_id, r.checkpoint"
        )
        assert pinned == [["OBJ-CKPT-alpha::0x1::vault-checkpoint", 7]]
        assert engine.count_summary()["rel:UPGRADED_FROM"] == 1
        assert engine.count_summary()["rel:PINNED_TO"] == 1


def _make_legacy_db(db_path):
    """Create a pre-PKG-145 temp DB (CpgNode without compat columns)."""
    import ladybug

    db = ladybug.Database(str(db_path))
    conn = ladybug.Connection(db)
    conn.execute(
        "CREATE NODE TABLE CpgNode(cpg_id STRING, protocol STRING, module_id STRING, "
        "function_name STRING, defect_tags STRING, cpg_vec_64 FLOAT[64], content_digest STRING, "
        "first_affected INT64, first_fixed INT64, is_stale BOOL, PRIMARY KEY(cpg_id))"
    )
    conn.execute(
        "CREATE (:CpgNode {cpg_id: 'CPG_FN_legacy::0x1::vault::withdraw', protocol: 'legacy', "
        "module_id: 'legacy::0x1::vault', function_name: 'withdraw', defect_tags: '', "
        "cpg_vec_64: $vec, content_digest: 'legacy-gen', first_affected: 0, first_fixed: -1, is_stale: false})",
        parameters={"vec": [0.0] * 64},
    )
    conn.close()
    db.close()
    del conn, db
    gc.collect()


def test_ensure_v27_schema_migrates_legacy_temp_db_without_reset(tmp_path):
    db_path = tmp_path / "legacy_migrate.lbug"
    _make_legacy_db(db_path)

    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=2) as engine:
        columns = engine._table_columns("CpgNode")
        for column in ("cpg_id", "protocol", "node_id", "protocol_name", "node_type", "is_entry"):
            assert column in columns

        # The pre-existing row survives and its mirrors are backfilled in place.
        rows = engine._exec(
            "MATCH (c:CpgNode {cpg_id: 'CPG_FN_legacy::0x1::vault::withdraw'}) "
            "RETURN c.cpg_id, c.node_id, c.protocol, c.protocol_name"
        )
        assert rows == [
            [
                "CPG_FN_legacy::0x1::vault::withdraw",
                "CPG_FN_legacy::0x1::vault::withdraw",
                "legacy",
                "legacy",
            ]
        ]

        # New canonical upserts keep cpg_id == node_id / protocol == protocol_name.
        engine.upsert_cpg_node(
            {
                "node_id": "CPG_FN_legacy::0x1::vault::entry",
                "protocol_name": "legacy",
                "module_id": "legacy::0x1::vault",
                "function_name": "entry",
                "node_type": "FUNCTION_ENTRY",
                "is_entry": True,
            }
        )
        entry = engine._exec(
            "MATCH (c:CpgNode {cpg_id: 'CPG_FN_legacy::0x1::vault::entry'}) "
            "RETURN c.cpg_id, c.node_id, c.protocol, c.protocol_name, c.node_type, c.is_entry"
        )
        assert entry == [
            [
                "CPG_FN_legacy::0x1::vault::entry",
                "CPG_FN_legacy::0x1::vault::entry",
                "legacy",
                "legacy",
                "FUNCTION_ENTRY",
                True,
            ]
        ]

    # Reopening is idempotent: the migration is a no-op the second time.
    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=2) as engine2:
        assert engine2.count_summary()["node:CpgNode"] == 2


def test_reingest_preserves_enrichments_and_map_key_ids(tmp_path):
    """Historical-migration reingest keeps every stored payload (purely
    additive enrichment); the regular ingest's content refresh semantics are
    covered by test_regular_reingest_updates_ast_cfg_taint_content.
    """
    cpg_id = "pkg::mod::fn"
    ast_id = "pkg::mod::ast1"
    block_id = "pkg::mod::block1"
    flow_id = "pkg::mod::flow1"
    with LadybugGraphEngine(tmp_path / "payload.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        def ingest(generation, code, line, condition, index, source, sink):
            return engine.ingest_movy_repo_graph(
                source_generation=generation,
                cpg_nodes={cpg_id: {"protocol_name": "pkg", "module_id": "pkg::mod", "function_name": "fn"}},
                ast_nodes={ast_id: {"cpg_node_id": cpg_id, "module_id": "pkg::mod", "ast_kind": "identifier", "code_text": code, "line_number": line}},
                cfg_blocks={block_id: {"cpg_node_id": cpg_id, "module_id": "pkg::mod", "block_kind": "branch", "condition_expr": condition, "block_index": index}},
                taint_flows={flow_id: {"defect_class": "oracle", "severity": "high", "source": source, "sink": sink, "taint_kind": "price"}},
                _historical_migration=True,
            )

        first = ingest("gen-old", "old_code", 1, "old_condition", 0, "old_source", "old_sink")
        assert first["cpg_nodes_ingested"] == 1
        assert first["ast_nodes_ingested"] == 1
        assert first["cfg_blocks_ingested"] == 1
        assert first["taint_flows_ingested"] == 1
        engine._exec(
            "MATCH (c:CpgNode {cpg_id: $id}) SET c.is_entry = true, c.first_affected = 11, "
            "c.first_fixed = 12, c.is_stale = true, c.defect_tags = 'keep-defect', c.cpg_vec_64 = $vec",
            {"id": cpg_id, "vec": [0.5] * 64},
        )
        ingest("gen-new", "new_code", 7, "new_condition", 3, "new_source", "new_sink")

        assert engine._exec(
            "MATCH (a:AstNode {node_id: $id}) RETURN a.code_text, a.line_number, a.content_digest",
            {"id": ast_id},
        ) == [["old_code", 1, "gen-old"]]
        assert engine._exec(
            "MATCH (b:CfgBlock {block_id: $id}) RETURN b.condition_expr, b.block_index, b.content_digest",
            {"id": block_id},
        ) == [["old_condition", 0, "gen-old"]]
        assert engine._exec(
            "MATCH (t:TaintFlow {flow_id: $id}) RETURN t.defect_class, t.severity, t.source, t.sink, t.taint_kind, t.content_digest",
            {"id": flow_id},
        ) == [["oracle", "high", "old_source", "old_sink", "price", "gen-old"]]
        assert engine._exec(
            "MATCH (c:CpgNode {cpg_id: $id}) RETURN c.node_id, c.content_digest, c.is_entry, "
            "c.first_affected, c.first_fixed, c.is_stale, c.defect_tags, c.cpg_vec_64",
            {"id": cpg_id},
        ) == [[cpg_id, "gen-old", True, 11, 12, True, "keep-defect", [0.5] * 64]]

        # Partial records fill empty fields without erasing any other payload.
        engine._exec(
            "MATCH (a:AstNode {node_id: $aid}), (b:CfgBlock {block_id: $bid}), (t:TaintFlow {flow_id: $fid}) "
            "SET a.ast_kind = '', b.block_kind = '', t.taint_kind = ''",
            {"aid": ast_id, "bid": block_id, "fid": flow_id},
        )
        engine.upsert_ast_node({"node_id": ast_id, "ast_kind": "call"})
        engine.upsert_cfg_block({"block_id": block_id, "block_kind": "loop"})
        engine.upsert_taint_flow({"flow_id": flow_id, "taint_kind": "amount", "source": ""})
        assert engine._exec(
            "MATCH (a:AstNode {node_id: $id}) RETURN a.ast_kind, a.code_text, a.line_number",
            {"id": ast_id},
        ) == [["call", "old_code", 1]]
        assert engine._exec(
            "MATCH (b:CfgBlock {block_id: $id}) RETURN b.block_kind, b.condition_expr, b.block_index",
            {"id": block_id},
        ) == [["loop", "old_condition", 0]]
        assert engine._exec(
            "MATCH (t:TaintFlow {flow_id: $id}) RETURN t.taint_kind, t.source, t.sink",
            {"id": flow_id},
        ) == [["amount", "old_source", "old_sink"]]


def test_cpg_json_export_versions_survive_merge_and_remigration(tmp_path):
    records = [
        {"node_id": "CPG_DEFAULTS"},
        {"node_id": "CPG_MERGED"},
        {"node_id": "CPG_MERGED", "first_affected": "7", "first_fixed": "9", "is_stale": "true"},
        {"node_id": "CPG_EXPLICIT", "first_affected": 0, "first_fixed": 0, "is_stale": False},
        {"node_id": "CPG_EXPLICIT", "first_affected": 88, "first_fixed": 99, "is_stale": True},
    ]
    expected = {
        "CPG_DEFAULTS": [0, -1, False],
        "CPG_EXPLICIT": [0, 0, False],
        "CPG_MERGED": [7, 9, True],
    }

    with LadybugGraphEngine(tmp_path / "cpg_versions.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        result = engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=records, source_revision="versions-v1"
        )
        assert result["stats"]["cpg_export_records_read"] == 5
        assert result["stats"]["cpg_nodes_new"] == 3

        def read_versions():
            rows = engine._exec(
                "MATCH (c:CpgNode) RETURN c.cpg_id, c.first_affected, c.first_fixed, c.is_stale"
            )
            return {row[0]: row[1:] for row in rows}

        assert read_versions() == expected

        # Existing graph enrichments win over every later historical payload.
        engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=[
                {"node_id": node_id, "first_affected": 100, "first_fixed": 101, "is_stale": True}
                for node_id in expected
            ],
            source_revision="versions-v2",
        )
        assert read_versions() == expected


def test_ast_cfg_missing_numbers_fill_once_and_migration_preserves_zero(tmp_path):
    ast_id = "AST_NUMERIC"
    block_id = "CFG_NUMERIC"
    with LadybugGraphEngine(tmp_path / "numeric_fields.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        engine.ingest_movy_repo_graph(
            source_generation="g1",
            ast_nodes={ast_id: {"node_id": ast_id}},
            cfg_blocks={block_id: {"block_id": block_id}},
        )

        def read_numbers():
            return engine._exec(
                "MATCH (a:AstNode {node_id: $aid}), (b:CfgBlock {block_id: $bid}) "
                "RETURN a.line_number, b.block_index",
                {"aid": ast_id, "bid": block_id},
            )

        assert read_numbers() == [[None, None]]

        # Explicit zero is data, not a missing-value default.
        engine.ingest_movy_repo_graph(
            source_generation="g2",
            ast_nodes={ast_id: {"node_id": ast_id, "line_number": 0}},
            cfg_blocks={block_id: {"block_id": block_id, "block_index": 0}},
        )
        assert read_numbers() == [[0, 0]]

        engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_bundle={
                "ast_nodes": {ast_id: {"node_id": ast_id, "line_number": 7}},
                "cfg_blocks": {block_id: {"block_id": block_id, "block_index": 3}},
            },
            source_revision="historical-g3",
        )
        assert read_numbers() == [[0, 0]]


def test_regular_reingest_updates_digest_and_migration_preserves_it(tmp_path):
    cpg_id = "CPG_VERSIONED"
    cpg_node = {"node_id": cpg_id, "protocol_name": "alpha", "module_id": "alpha::vault"}
    contracts = [("contract", "alpha::vault", "Move.toml")]

    with LadybugGraphEngine(tmp_path / "digest_scope.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        for generation in ("g1", "g2"):
            engine.ingest_movy_repo_graph(
                contracts=contracts,
                cpg_nodes={cpg_id: cpg_node},
                source_generation=generation,
            )
        assert engine._exec(
            "MATCH (p:ProgramNode {node_id: 'MOD-alpha::vault'}), (c:CpgNode {cpg_id: $cid}) "
            "RETURN p.content_digest, c.content_digest",
            {"cid": cpg_id},
        ) == [["g2", "g2"]]

        assert engine.mark_stale_on_upgrade("g2", "g3") == 1
        assert engine._exec(
            "MATCH (c:CpgNode {cpg_id: $cid}) RETURN c.is_stale", {"cid": cpg_id}
        ) == [[True]]

        engine._exec(
            "MATCH (c:CpgNode {cpg_id: $cid}) SET c.content_digest = 'enriched-generation', "
            "c.first_affected = 4, c.first_fixed = 8",
            {"cid": cpg_id},
        )
        engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_bundle={
                "cpg_nodes": {cpg_id: {**cpg_node, "content_digest": "historical-g4"}}
            },
            source_revision="historical-g4",
        )
        assert engine._exec(
            "MATCH (c:CpgNode {cpg_id: $cid}) "
            "RETURN c.content_digest, c.first_affected, c.first_fixed, c.is_stale",
            {"cid": cpg_id},
        ) == [["enriched-generation", 4, 8, True]]


# ---------------------------------------------------------------------------
# PKG-148: additive, idempotent migration of the historical Kuzu
# CFG / L2 / W1-W10 snapshot universe (no Kuzu import in this process).
# ---------------------------------------------------------------------------


def _write_l2_w1_w10_arrow(path, rows):
    """Write a historical-style Zero-JSON L2 W1..W10 Arrow IPC stream."""
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    schema = pa.schema([(field, pa.string()) for field in L2_ARROW_ROW_FIELDS])
    table = pa.Table.from_pylist(rows, schema=schema)
    with pa.OSFile(str(path), "wb") as sink:
        with pa_ipc.new_stream(sink, schema) as writer:
            writer.write_table(table)


def _write_kuzu_index_json(path, by_target, *, kuzu_nodes=0, kuzu_edges=0, w1_w10_counts=None):
    payload = {
        "schema_version": "pkg45_kuzu_shm_v2",
        "kuzu_index_complete": True,
        "index_status": "COMPLETE",
        "corpus_sha256": "a" * 64,
        "stats": {
            "index_complete": True,
            "query_pages_truncated": [],
            "targets_indexed": len(by_target),
            "modules_indexed": len({rec.get("module") for rec in by_target.values()}),
            "entries_count": len(by_target),
            "kuzu_nodes": kuzu_nodes,
            "kuzu_edges": kuzu_edges,
        },
        "w1_w10_counts": w1_w10_counts or {key: 0 for key in CANONICAL_W1_TO_W10_KEYS},
        "by_target": by_target,
        "entries": [by_target[key] for key in sorted(by_target)],
    }
    path.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")


def test_l2_index_entries_preserve_identities_and_hints_without_target_dict():
    index_obj = {
        "entries": [
            {
                "module": "alpha::vault", "function": "withdraw",
                "hints": ["W1_UNCHECKED_SHARED_OBJECT", "W2_VERSION_GUARD"],
                "relations": ["WRITES_SHARED"],
            },
            {
                "module": "alpha::vault", "function": "withdraw",
                "hints": ["W5_CAPABILITY_OWNERSHIP"], "relations": ["READS_FEED"],
            },
            {
                "module": "beta::vault", "function": "withdraw",
                "hints": ["W4_LAG_WINDOW_BREAKER"],
            },
            {
                "target": "shared::target", "module": "gamma", "function": "first",
                "hints": ["W9_STALE_TAINT_FLOW"],
            },
            {
                "target": "shared::target", "module": "gamma", "function": "second",
                "hints": ["W10_UPGRADE_STORAGE_MISMATCH", "W6"],
            },
        ]
    }

    rows, stats = _l2_rows_from_index(index_obj)

    assert stats == {}
    assert [(row["target"], row["module"], row["w_predicate"]) for row in rows] == [
        ("alpha::vault::withdraw", "alpha::vault", "W1_UNCHECKED_SHARED_OBJECT"),
        ("alpha::vault::withdraw", "alpha::vault", "W2_VERSION_GUARD"),
        ("alpha::vault::withdraw", "alpha::vault", "W5_CAPABILITY_OWNERSHIP"),
        ("beta::vault::withdraw", "beta::vault", "W4_LAG_WINDOW_BREAKER"),
        ("shared::target", "gamma", "W9_STALE_TAINT_FLOW"),
        ("shared::target", "gamma", "W10_UPGRADE_STORAGE_MISMATCH"),
        ("shared::target", "gamma", "W6"),
    ]


def test_kuzu_l2_w1_w10_snapshot_migration_is_additive_and_idempotent(tmp_path):
    db_path = tmp_path / "l2_migration.lbug"
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    navi_w1_row = {
        "target": "navi::borrow", "module": "navi_lending", "protocol": "navi_prime",
        "defect_class": "A1", "w_predicate": "W1_UNCHECKED_SHARED_OBJECT",
        "pattern_id": "PAT-1", "category": "kuzu_l2", "title": "navi borrow",
        "relation_hint": "WRITES_SHARED",
    }
    arrow_rows = [
        navi_w1_row,
        {
            "target": "cetus::swap", "module": "cetus_clmm", "protocol": "cetus",
            "defect_class": "B5", "w_predicate": "W4_LAG_WINDOW_BREAKER",
            "pattern_id": "PAT-2", "category": "kuzu_l2", "title": "cetus swap",
            "relation_hint": "READS_FEED",
        },
        dict(navi_w1_row),  # exact duplicate row -> within-source dedup
        {
            "target": "navi::borrow", "module": "navi_lending", "protocol": "navi_prime",
            "defect_class": "A1", "w_predicate": "W2_VERSION_GUARD",
            "pattern_id": "PAT-1", "category": "kuzu_l2", "title": "navi borrow",
            "relation_hint": "UPGRADED_FROM",
        },
    ]
    _write_l2_w1_w10_arrow(snapshot / "kuzu_l2_w1_w10.arrow", arrow_rows)
    by_target = {
        # same semantic identity as the first arrow row (module differs only in
        # case) -> cross-source dedup onto one canonical_finding_key
        "navi::borrow": {
            "target": "navi::borrow", "module": "NAVI_LENDING", "function": "borrow",
            "hints": ["W1_UNCHECKED_SHARED_OBJECT"], "relations": ["WRITES_SHARED"],
        },
        "navi_lending::borrow": {
            "target": "navi_lending::borrow", "module": "navi_lending", "function": "borrow",
            "hints": ["W1_UNCHECKED_SHARED_OBJECT", "W5_CAPABILITY_OWNERSHIP"],
            "relations": ["WRITES_SHARED", "TAKES_CAP"],
        },
        "cetus_clmm::swap": {
            "target": "cetus_clmm::swap", "module": "cetus_clmm", "function": "swap",
            "hints": ["W4_LAG_WINDOW_BREAKER"], "relations": ["READS_FEED"],
        },
    }
    _write_kuzu_index_json(
        snapshot / "kuzu_l2_w1_w10_index.json", by_target, kuzu_nodes=278554, kuzu_edges=41231
    )
    (snapshot / "kuzu_l2_summary.json").write_text(
        json.dumps({"kuzu_nodes": 278554, "kuzu_edges": 41231, "corpus_sha256": "b" * 64}, sort_keys=True),
        encoding="utf-8",
    )

    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=2) as engine:
        before = engine.count_summary()
        first = engine.migrate_kuzu_l2_w1_w10_snapshot(
            snapshot, source_revision="kuzu-snapshot-1", receipt_path=tmp_path / "receipt.json"
        )
        after = engine.count_summary()
        assert first["status"] == "MIGRATED_L2_W1_W10_OK"
        assert before["node:L2WTargetNode"] == 0
        assert before["node:MigrationReceiptNode"] == 0
        assert after["node:L2WTargetNode"] == 6
        assert after["node:MigrationReceiptNode"] == 1

        stats = first["stats"]
        # 4 arrow rows + 4 index rows (1+2+1 hints)
        assert stats["l2_rows_read"] == 8
        assert stats["l2_duplicates_within_source"] == 1
        assert stats["l2_duplicates_cross_source"] == 1
        assert stats["l2_unique_keys"] == 6
        assert stats["l2_keys_new"] == 6
        assert stats["l2_keys_existing"] == 0
        assert stats["sources_used"] == ["l2_arrow", "l2_index_json", "l2_summary_json"]

        assert first["source_summary"]["kuzu_nodes"] == 278554
        assert first["source_summary"]["kuzu_edges"] == 41231
        assert first["source_summary"]["corpus_sha256"] == "a" * 64
        assert first["l2_targets_total"] == 6
        assert first["effect"]["l2_targets_by_w_predicate"] == {
            "W1_UNCHECKED_SHARED_OBJECT": 2,
            "W2_VERSION_GUARD": 1,
            "W4_LAG_WINDOW_BREAKER": 2,
            "W5_CAPABILITY_OWNERSHIP": 1,
        }
        # The duplicate Arrow/index W1 rows canonicalize to two distinct
        # targets; prefix coverage must not resurrect the removed duplicate.
        assert first["effect"]["canonical_w_coverage_prefix"]["W1_UNCHECKED_SHARED_OBJECT"] == 2
        assert first["effect"]["canonical_w_coverage_prefix"]["W10_UPGRADE_STORAGE_MISMATCH"] == 0
        assert first["effect"]["l2_modules_total"] == 2
        assert first["sources"]["l2_arrow"]["rows"] == 4
        assert len(first["sources"]["l2_arrow"]["sha256"]) == 64

        # The canonical_finding_key row is bound to the first source that
        # carried it (the historical Kuzu arrow artifact).
        key_row = engine._exec(
            "MATCH (w:L2WTargetNode {w_predicate: 'W1_UNCHECKED_SHARED_OBJECT', target: 'navi::borrow'}) "
            "RETURN w.canonical_finding_key, w.source_kind, w.source_revision"
        )
        assert len(key_row) == 1
        assert key_row[0][1] == "kuzu_l2_w1_w10_arrow"
        assert key_row[0][2] == "kuzu-snapshot-1"

        # Independent enrichments survive re-migrations; emptied fields refill.
        engine._exec(
            "MATCH (w:L2WTargetNode {target: 'navi::borrow', w_predicate: 'W2_VERSION_GUARD'}) "
            "SET w.defect_class = 'ENRICHED-DEFECT', w.title = 'ENRICHED-TITLE'"
        )
        engine._exec(
            "MATCH (w:L2WTargetNode {target: 'cetus_clmm::swap', w_predicate: 'W4_LAG_WINDOW_BREAKER'}) "
            "SET w.title = ''"
        )
        second = engine.migrate_kuzu_l2_w1_w10_snapshot(snapshot, source_revision="kuzu-snapshot-1")
        third = engine.migrate_kuzu_l2_w1_w10_snapshot(snapshot, source_revision="kuzu-snapshot-1")
        after_third = engine.count_summary()
        assert second["status"] == "MIGRATED_L2_W1_W10_OK"
        assert second["stats"]["l2_keys_new"] == 0
        assert second["stats"]["l2_keys_existing"] == 6
        assert second["l2_targets_total"] == 6
        assert third["l2_targets_total"] == 6
        assert after_third["node:L2WTargetNode"] == 6
        # enrichment changed the corpus -> a new receipt id; unchanged state
        # afterwards -> the receipt id is stable again (idempotent MERGE)
        assert second["receipt_id"] != first["receipt_id"]
        assert third["receipt_id"] == second["receipt_id"]
        assert third["l2_corpus_digest"] == second["l2_corpus_digest"]
        assert after_third["node:MigrationReceiptNode"] == 2

        preserved = engine._exec(
            "MATCH (w:L2WTargetNode {target: 'navi::borrow', w_predicate: 'W2_VERSION_GUARD'}) "
            "RETURN w.defect_class, w.title"
        )
        assert preserved == [["ENRICHED-DEFECT", "ENRICHED-TITLE"]]
        refilled = engine._exec(
            "MATCH (w:L2WTargetNode {target: 'cetus_clmm::swap', w_predicate: 'W4_LAG_WINDOW_BREAKER'}) "
            "RETURN w.title"
        )
        assert refilled == [["cetus_clmm::swap"]]

        # The atomically published receipt file matches the persisted receipt.
        file_receipt = json.loads((tmp_path / "receipt.json").read_text(encoding="utf-8"))
        assert file_receipt["receipt_id"] == first["receipt_id"]
        assert file_receipt["receipt_digest"] == first["receipt_digest"]
        assert file_receipt["l2_corpus_digest"] == first["l2_corpus_digest"]
        assert file_receipt["status"] == "MIGRATED_L2_W1_W10_OK"

    with LadybugGraphEngine(db_path, read_only=True, buffer_pool_mb=64, max_num_threads=1) as reader:
        verdict = reader.read_migration_receipt()
        assert verdict["mode"] == "READER_RECEIPT_VERIFIED"
        assert verdict["receipt_id"] == second["receipt_id"]
        assert verdict["checks"] == {
            "receipt_digest": True,
            "l2_corpus_digest": True,
            "after_counts": True,
            "effect": True,
        }
        assert verdict["reader"]["l2_targets_total"] == 6
        assert verdict["reader"]["counts"]["node:L2WTargetNode"] == 6
        assert verdict["writer"]["effect"] == verdict["reader"]["effect"]


def test_kuzu_cpg_json_export_migration_preserves_enrichments(tmp_path):
    db_path = tmp_path / "cpg_export.lbug"
    cpg_nodes = [
        {
            "node_id": "CPG_TYPE_CROSS_MARGIN_POOL", "protocol_name": "NAVI_Prime",
            "module_id": "0xnavi_prime::cross_margin_pool", "function_name": "cross_margin_pool",
            "node_type": "TYPE_STRUCT_DEF",
            "code_snippet": "public struct CrossMarginPool<phantom T> has key { id: UID }",
            "ast_type": "StructDef", "type_signature": "CrossMarginPool<phantom T> has key",
            "is_entry": False, "visibility": "public", "line_number": 20,
            "metadata": {"abilities": ["key"], "hot_path": True, "is_shared": True},
        },
        {
            "node_id": "CPG_FN_DEPOSIT_COLLATERAL", "protocol_name": "NAVI_Prime",
            "module_id": "0xnavi_prime::deposit", "function_name": "deposit_collateral",
            "node_type": "FUNCTION_ENTRY", "is_entry": "False",  # Neo4j-style string
        },
        {"node_id": "", "protocol_name": "broken"},  # skipped: no node id
    ]
    cpg_edges = [
        {"edge_id": "E1", "source_node_id": "CPG_FN_DEPOSIT_COLLATERAL", "target_node_id": "CPG_TYPE_CROSS_MARGIN_POOL", "edge_type": "CALLS", "variable_name": "bal"},
        {"edge_id": "E2", "source_node_id": "CPG_FN_DEPOSIT_COLLATERAL", "target_node_id": "CPG_MISSING", "edge_type": "CALLS"},
        {"edge_id": "E3", "source_node_id": "CPG_FN_DEPOSIT_COLLATERAL", "target_node_id": "CPG_TYPE_CROSS_MARGIN_POOL", "edge_type": "OWNS"},
        {"edge_id": "E4", "source_node_id": "CPG_FN_DEPOSIT_COLLATERAL", "target_node_id": "CPG_TYPE_CROSS_MARGIN_POOL", "edge_type": "ACQUIRES"},
    ]
    cpg_taint_flows = [
        {
            "flow_id": "TAINT-FLOW-001", "source_node_id": "CPG_FN_DEPOSIT_COLLATERAL",
            "sink_node_id": "CPG_TYPE_CROSS_MARGIN_POOL",
            "source_expr": "deposit_coin -> into_balance",
            "sink_expr": "balance::join(&mut pool.reserve, bal)",
            "taint_channel": "AMOUNT", "defect_class": "A1_UNCHECKED_RETURN_VALUE",
            "severity": "CRITICAL",
        },
        {"flow_id": "TAINT-FLOW-002", "source_node_id": "CPG_FN_MISSING_SRC", "sink_node_id": "CPG_TYPE_CROSS_MARGIN_POOL", "taint_channel": "PRICE"},
    ]
    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=2) as engine:
        result = engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=cpg_nodes,
            cpg_edges=cpg_edges,
            cpg_taint_flows=cpg_taint_flows,
            source_revision="bq-export-1",
        )
        assert result["status"] == "MIGRATED_L2_W1_W10_OK"
        stats = result["stats"]
        assert stats["cpg_export_records_read"] == 2
        assert stats["cpg_export_records_skipped_no_id"] == 1
        assert stats["cpg_nodes_new"] == 2
        assert stats["cpg_edges_read"] == 4
        assert stats["cpg_edges_linked"] == 2
        assert stats["cpg_edges_skipped_missing_endpoint"] == 1
        assert stats["cpg_edges_skipped_unsupported"] == 1
        assert stats["taint_flows_read"] == 2
        assert stats["taint_flows_new"] == 2
        assert stats["taint_edges_linked"] == 1
        assert stats["taint_edges_skipped_missing_endpoint"] == 1

        counts = engine.count_summary()
        assert counts["node:CpgNode"] == 2
        assert counts["rel:CPG_CALLS"] == 1
        assert counts["rel:CPG_ACQUIRES"] == 1
        assert counts["node:TaintFlow"] == 2
        assert counts["rel:TAINT_SOURCE_OF"] == 1
        assert counts["rel:TAINT_SINKS_INTO"] == 1

        rows = engine._exec(
            "MATCH (c:CpgNode {cpg_id: 'CPG_TYPE_CROSS_MARGIN_POOL'}) "
            "RETURN c.node_id, c.protocol_name, c.node_type, c.legacy_export_json"
        )
        assert rows[0][0] == "CPG_TYPE_CROSS_MARGIN_POOL"
        assert rows[0][1] == "NAVI_Prime"
        assert rows[0][2] == "TYPE_STRUCT_DEF"
        legacy = json.loads(rows[0][3])
        assert legacy[0]["code_snippet"].startswith("public struct CrossMarginPool")
        assert legacy[0]["metadata"]["abilities"] == ["key"]

        # Honest boolean parsing: the Neo4j-style string "False" stays False.
        assert engine._exec(
            "MATCH (c:CpgNode {cpg_id: 'CPG_FN_DEPOSIT_COLLATERAL'}) RETURN c.is_entry"
        ) == [[False]]

        taint_row = engine._exec(
            "MATCH (t:TaintFlow {flow_id: 'TAINT-FLOW-001'}) "
            "RETURN t.source, t.sink, t.taint_kind, t.legacy_export_json, t.migrated_at"
        )
        assert taint_row[0][0] == "deposit_coin -> into_balance"
        assert taint_row[0][1] == "balance::join(&mut pool.reserve, bal)"
        assert taint_row[0][2] == "AMOUNT"
        assert json.loads(taint_row[0][3])[0]["defect_class"] == "A1_UNCHECKED_RETURN_VALUE"
        assert taint_row[0][4]

        # Independent enrichments (defect tags, vectors, versions, generation
        # binding) must survive a re-migration with the same historical source.
        engine._exec(
            "MATCH (c:CpgNode) SET c.defect_tags = 'keep-defect', c.first_affected = 31, "
            "c.first_fixed = 32, c.is_stale = true, c.content_digest = 'keep-gen'"
        )
        engine._exec(
            "MATCH (c:CpgNode {cpg_id: 'CPG_TYPE_CROSS_MARGIN_POOL'}) SET c.cpg_vec_64 = $vec",
            {"vec": [0.25] * 64},
        )
        engine._exec("MATCH (c:CpgNode {cpg_id: 'CPG_FN_DEPOSIT_COLLATERAL'}) SET c.module_id = ''")
        remigrated = engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=cpg_nodes,
            cpg_edges=cpg_edges,
            cpg_taint_flows=cpg_taint_flows,
            source_revision="bq-export-2",
        )
        assert remigrated["stats"]["cpg_nodes_existing"] == 2
        assert remigrated["stats"]["cpg_nodes_new"] == 0
        enriched = engine._exec(
            "MATCH (c:CpgNode) RETURN c.cpg_id, c.defect_tags, c.cpg_vec_64, "
            "c.first_affected, c.first_fixed, c.is_stale, c.content_digest"
        )
        by_id = {row[0]: row for row in enriched}
        assert by_id["CPG_TYPE_CROSS_MARGIN_POOL"][1] == "keep-defect"
        assert list(by_id["CPG_TYPE_CROSS_MARGIN_POOL"][2]) == [0.25] * 64
        assert by_id["CPG_TYPE_CROSS_MARGIN_POOL"][3:] == [31, 32, True, "keep-gen"]
        # An emptied module_id is refilled additively from the historical export.
        assert engine._exec(
            "MATCH (c:CpgNode {cpg_id: 'CPG_FN_DEPOSIT_COLLATERAL'}) RETURN c.module_id"
        ) == [["0xnavi_prime::deposit"]]

    with LadybugGraphEngine(db_path, read_only=True, buffer_pool_mb=64, max_num_threads=1) as reader:
        verdict = reader.read_migration_receipt()
        assert verdict["mode"] == "READER_RECEIPT_VERIFIED"
        assert verdict["reader"]["counts"]["node:CpgNode"] == 2
        assert verdict["reader"]["counts"]["node:TaintFlow"] == 2
        assert verdict["reader"]["effect"]["taint_source_edges"] == 1


def test_migration_combines_cpg_bundle_with_l2_rows(tmp_path):
    db_path = tmp_path / "combined.lbug"
    bundle = _bundle()
    l2_rows = [
        {
            "target": "alpha::0x1::vault::withdraw", "module": "alpha::0x1::vault",
            "protocol": "alpha", "defect_class": "B5",
            "w_predicate": "W9_STALE_TAINT_FLOW", "pattern_id": "PAT-9",
            "category": "kuzu_l2", "title": "withdraw taint",
            "relation_hint": "TAINT_REACHES",
        },
    ]
    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=2) as engine:
        result = engine.migrate_kuzu_l2_w1_w10_snapshot(
            l2_rows=l2_rows, cpg_bundle=bundle, source_revision="gen-combined-1"
        )
        assert result["status"] == "MIGRATED_L2_W1_W10_OK"
        bundle_stats = result["bundle_ingest_stats"]
        assert bundle_stats["cpg_nodes_ingested"] == 4
        assert bundle_stats["ast_nodes_ingested"] == 4
        assert bundle_stats["cfg_blocks_ingested"] == 3
        assert bundle_stats["taint_flows_ingested"] == 1
        assert bundle_stats["cpg_calls_edges_ingested"] == 1
        counts = engine.count_summary()
        assert counts["node:CpgNode"] == 4
        assert counts["node:AstNode"] == 4
        assert counts["node:CfgBlock"] == 3
        assert counts["node:TaintFlow"] == 1
        assert counts["node:L2WTargetNode"] == 1
        # Effect: the migrated L2 target links to the CPG module universe.
        assert result["effect"]["l2_modules_total"] == 1
        assert result["effect"]["l2_modules_with_cpg_nodes"] == 1
        assert result["effect"]["cfg_blocks_total"] == 3
        assert result["effect"]["taint_source_edges"] == 1
        assert result["stats"]["sources_used"] == ["cpg_bundle", "inline_l2_rows"]
        assert result["before_counts"]["node:CpgNode"] == 0
        assert result["before_counts"]["node:AstNode"] == 0
        assert result["after_counts"]["node:CpgNode"] == 4
        assert result["after_counts"]["node:AstNode"] == 4

        second = engine.migrate_kuzu_l2_w1_w10_snapshot(
            l2_rows=l2_rows, cpg_bundle=bundle, source_revision="gen-combined-1"
        )
        assert second["status"] == "MIGRATED_L2_W1_W10_OK"
        assert second["l2_corpus_digest"] == result["l2_corpus_digest"]
        assert second["receipt_id"] == result["receipt_id"]
        assert engine.count_summary()["node:L2WTargetNode"] == 1
        assert engine.count_summary()["node:CpgNode"] == 4
        assert second["before_counts"]["node:CpgNode"] == 4
        assert second["after_counts"]["node:CpgNode"] == 4

    with LadybugGraphEngine(db_path, read_only=True, buffer_pool_mb=64, max_num_threads=1) as reader:
        assert reader.read_migration_receipt()["mode"] == "READER_RECEIPT_VERIFIED"


def test_cpg_export_merge_fills_zero_vector_without_replacing_real_vector(tmp_path):
    zero = [0.0] * 64
    first_real = [0.25] * 64
    later_real = [0.75] * 64
    cpg_nodes = [
        {"node_id": "CPG_ZERO_FIRST", "cpg_vec_64": zero},
        {"node_id": "CPG_ZERO_FIRST", "cpg_vec_64": first_real},
        {"node_id": "CPG_REAL_FIRST", "cpg_vec_64": first_real},
        {"node_id": "CPG_REAL_FIRST", "cpg_vec_64": later_real},
    ]

    with LadybugGraphEngine(tmp_path / "cpg_vector_merge.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        result = engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=cpg_nodes, source_revision="vector-merge"
        )

        assert result["stats"]["cpg_export_records_read"] == 4
        assert result["stats"]["cpg_nodes_new"] == 2
        rows = engine._exec(
            "MATCH (c:CpgNode) WHERE c.cpg_id IN $ids RETURN c.cpg_id, c.cpg_vec_64",
            {"ids": ["CPG_ZERO_FIRST", "CPG_REAL_FIRST"]},
        )
        by_id = {row[0]: list(row[1]) for row in rows}
        assert by_id == {"CPG_ZERO_FIRST": first_real, "CPG_REAL_FIRST": first_real}


def test_taint_export_digest_prefers_record_and_preserves_stored_binding(tmp_path):
    initial_flows = [
        {"flow_id": "TAINT_RECORD_DIGEST", "content_digest": "record-generation"},
        {"flow_id": "TAINT_REVISION_FALLBACK"},
    ]

    with LadybugGraphEngine(tmp_path / "taint_digest.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_taint_flows=initial_flows, source_revision="global-generation"
        )
        rows = engine._exec("MATCH (t:TaintFlow) RETURN t.flow_id, t.content_digest")
        assert {row[0]: row[1] for row in rows} == {
            "TAINT_RECORD_DIGEST": "record-generation",
            "TAINT_REVISION_FALLBACK": "global-generation",
        }

        engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_taint_flows=[
                {"flow_id": "TAINT_RECORD_DIGEST", "content_digest": "replacement-record"},
                {"flow_id": "TAINT_REVISION_FALLBACK", "content_digest": "replacement-record"},
            ],
            source_revision="replacement-global",
        )
        rows = engine._exec("MATCH (t:TaintFlow) RETURN t.flow_id, t.content_digest")
        assert {row[0]: row[1] for row in rows} == {
            "TAINT_RECORD_DIGEST": "record-generation",
            "TAINT_REVISION_FALLBACK": "global-generation",
        }


def test_migration_ingests_export_nodes_before_bundle_edges(tmp_path):
    bundle = _bundle()
    export_node = {
        "node_id": "CPG_EXPORT_ONLY", "protocol_name": "alpha",
        "module_id": "alpha::0x1::vault", "function_name": "export_only",
    }
    bundle["calls_cpg_edges"].append(
        {
            "src": "CPG_EXPORT_ONLY",
            "dst": "CPG_FN_alpha::0x1::vault::helper",
            "call_site": "cross_source",
        }
    )

    with LadybugGraphEngine(tmp_path / "combined_cross_source.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        result = engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=[export_node], cpg_bundle=bundle, source_revision="combined-cross-source"
        )

        assert result["before_counts"]["node:CpgNode"] == 0
        assert result["after_counts"]["node:CpgNode"] == 5
        assert result["stats"]["cpg_nodes_new"] == 1
        assert result["bundle_ingest_stats"]["cpg_calls_edges_ingested"] == 2
        assert engine._exec(
            "MATCH (:CpgNode {cpg_id: 'CPG_EXPORT_ONLY'})-[r:CPG_CALLS]->"
            "(:CpgNode {cpg_id: 'CPG_FN_alpha::0x1::vault::helper'}) RETURN r.variable_name"
        ) == [["cross_source"]]


def test_canonical_finding_key_is_independent_of_blake3_availability(monkeypatch):
    identity = {"w_predicate": "W1_UNCHECKED_SHARED_OBJECT", "target": "navi::borrow", "module": "NAVI"}
    fake_blake3 = types.SimpleNamespace(
        blake3=lambda _payload: types.SimpleNamespace(hexdigest=lambda: "f" * 64)
    )
    monkeypatch.setitem(sys.modules, "blake3", fake_blake3)
    with_blake3 = compute_canonical_finding_key(**identity)
    monkeypatch.setitem(sys.modules, "blake3", None)
    without_blake3 = compute_canonical_finding_key(**identity)

    assert with_blake3 == without_blake3
    assert with_blake3[1] == "sha256"
    assert with_blake3[0] != "f" * 64


def test_migration_recognizes_legacy_hash_keys_without_blake3(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "blake3", None)
    legacy_key = "b" * 64
    row = {
        "target": "navi::borrow", "module": "NAVI_LENDING", "protocol": "navi",
        "defect_class": "A1", "w_predicate": "W1_UNCHECKED_SHARED_OBJECT",
        "pattern_id": "PAT-1", "category": "legacy", "title": "borrow",
        "relation_hint": "WRITES_SHARED",
    }
    with LadybugGraphEngine(tmp_path / "legacy_key.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        engine._exec(
            "MERGE (n:L2WTargetNode {canonical_finding_key: $key}) "
            "ON CREATE SET n.target = $target, n.module = $module, n.w_predicate = $w_predicate",
            {"key": legacy_key, **row},
        )
        result = engine.migrate_kuzu_l2_w1_w10_snapshot(l2_rows=[row], source_revision="legacy-blake3")

        assert result["stats"]["l2_keys_new"] == 0
        assert result["stats"]["l2_keys_existing"] == 1
        assert engine.count_summary()["node:L2WTargetNode"] == 1
        assert engine._exec(
            "MATCH (n:L2WTargetNode) RETURN n.canonical_finding_key, n.protocol, n.title"
        ) == [[legacy_key, "navi", "borrow"]]


def test_export_provenance_merges_across_migrations_without_array_growth(tmp_path):
    cpg_v1 = {
        "node_id": "CPG_PROVENANCE", "protocol_name": "navi", "module_id": "navi::pool",
        "code_snippet": "struct Pool {}",
    }
    taint_v1 = {
        "flow_id": "TAINT_PROVENANCE", "defect_class": "A1", "severity": "CRITICAL",
        "source_expr": "oracle", "sink_expr": "withdraw", "taint_channel": "AMOUNT",
    }
    with LadybugGraphEngine(tmp_path / "provenance.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=[cpg_v1], cpg_taint_flows=[taint_v1], source_revision="export-v1"
        )
        engine._exec(
            "MATCH (c:CpgNode {cpg_id: 'CPG_PROVENANCE'}) SET c.defect_tags = 'keep-defect', "
            "c.content_digest = 'keep-gen', c.is_entry = true, c.first_affected = 7, c.first_fixed = 8"
        )
        engine._exec("MATCH (t:TaintFlow {flow_id: 'TAINT_PROVENANCE'}) SET t.content_digest = 'keep-taint'")

        engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=[cpg_v1], cpg_taint_flows=[taint_v1], source_revision="export-v1-repeat"
        )
        repeated = engine._exec(
            "MATCH (c:CpgNode {cpg_id: 'CPG_PROVENANCE'}), (t:TaintFlow {flow_id: 'TAINT_PROVENANCE'}) "
            "RETURN c.legacy_export_json, t.legacy_export_json"
        )
        assert json.loads(repeated[0][0]) == [cpg_v1]
        assert json.loads(repeated[0][1]) == [taint_v1]

        cpg_v2 = dict(cpg_v1, metadata={"new_evidence": True})
        taint_v2 = dict(
            taint_v1, severity="LOW", source_expr="replacement", metadata={"new_evidence": True}
        )
        engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=[cpg_v2], cpg_taint_flows=[taint_v2], source_revision="export-v2"
        )
        merged = engine._exec(
            "MATCH (c:CpgNode {cpg_id: 'CPG_PROVENANCE'}), (t:TaintFlow {flow_id: 'TAINT_PROVENANCE'}) "
            "RETURN c.legacy_export_json, c.defect_tags, c.content_digest, c.is_entry, c.first_affected, "
            "c.first_fixed, t.legacy_export_json, t.defect_class, t.severity, t.source, t.sink, t.taint_kind, t.content_digest"
        )[0]
        assert json.loads(merged[0]) == [cpg_v1, cpg_v2]
        assert merged[1:6] == ["keep-defect", "keep-gen", True, 7, 8]
        assert json.loads(merged[6]) == [taint_v1, taint_v2]
        assert merged[7:] == ["A1", "CRITICAL", "oracle", "withdraw", "AMOUNT", "keep-taint"]

        # Empty stored fields are refillable; a fourth identical export still
        # leaves exactly two distinct provenance objects per node.
        engine._exec(
            "MATCH (c:CpgNode {cpg_id: 'CPG_PROVENANCE'}), (t:TaintFlow {flow_id: 'TAINT_PROVENANCE'}) "
            "SET c.module_id = '', t.defect_class = '', t.severity = '', t.source = '', t.sink = '', t.taint_kind = ''"
        )
        engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=[cpg_v2], cpg_taint_flows=[taint_v2], source_revision="export-v2-repeat"
        )
        refilled = engine._exec(
            "MATCH (c:CpgNode {cpg_id: 'CPG_PROVENANCE'}), (t:TaintFlow {flow_id: 'TAINT_PROVENANCE'}) "
            "RETURN c.module_id, c.legacy_export_json, t.defect_class, t.severity, t.source, t.sink, "
            "t.taint_kind, t.legacy_export_json"
        )[0]
        assert refilled[0] == "navi::pool"
        assert json.loads(refilled[1]) == [cpg_v1, cpg_v2]
        assert refilled[2:7] == ["A1", "LOW", "replacement", "withdraw", "AMOUNT"]
        assert json.loads(refilled[7]) == [taint_v1, taint_v2]


def test_cpg_calls_export_identity_matches_bundle_and_preserves_missing_name(tmp_path):
    with LadybugGraphEngine(tmp_path / "cpg_calls_identity.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        engine.ingest_movy_repo_graph(
            source_generation="gen-calls",
            cpg_nodes={"CPG_A": {"protocol_name": "p"}, "CPG_B": {"protocol_name": "p"}},
            calls_cpg_edges=[{"src": "CPG_A", "dst": "CPG_B", "call_site": "helper"}],
        )
        base_edge = {"source_node_id": "CPG_A", "target_node_id": "CPG_B", "edge_type": "CALLS"}
        engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_edges=[dict(base_edge, variable_name="helper")], source_revision="calls-same"
        )
        engine.migrate_kuzu_l2_w1_w10_snapshot(cpg_edges=[base_edge], source_revision="calls-missing-name")
        assert engine._exec(
            "MATCH (:CpgNode {cpg_id: 'CPG_A'})-[r:CPG_CALLS]->(:CpgNode {cpg_id: 'CPG_B'}) "
            "RETURN r.variable_name"
        ) == [["helper"]]

        engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_edges=[dict(base_edge, variable_name="other")], source_revision="calls-other-name"
        )
        names = engine._exec(
            "MATCH (:CpgNode {cpg_id: 'CPG_A'})-[r:CPG_CALLS]->(:CpgNode {cpg_id: 'CPG_B'}) "
            "RETURN r.variable_name"
        )
        assert {row[0] for row in names} == {"helper", "other"}
        assert len(names) == 2


def test_l2_migration_scales_past_100k_targets(tmp_path):
    """The owner-claimed >100k historical nodes migrate and verify for real."""
    db_path = tmp_path / "scale.lbug"
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    total = 100_001
    w_keys = CANONICAL_W1_TO_W10_KEYS
    rows = [
        {
            "target": f"proto{i % 37}::mod_{i % 421}::fn_{i}",
            "module": f"proto{i % 37}::mod_{i % 421}",
            "protocol": f"proto{i % 37}",
            "defect_class": "A1",
            "w_predicate": w_keys[i % 10],
            "pattern_id": f"PAT-{i}",
            "category": "kuzu_l2",
            "title": f"target {i}",
            "relation_hint": "WRITES_SHARED",
        }
        for i in range(total)
    ]
    _write_l2_w1_w10_arrow(snapshot / "kuzu_l2_w1_w10.arrow", rows)
    with LadybugGraphEngine(db_path, buffer_pool_mb=256, max_num_threads=2) as engine:
        result = engine.migrate_kuzu_l2_w1_w10_snapshot(
            snapshot, source_revision="scale-1", batch_size=25000
        )
        assert result["status"] == "MIGRATED_L2_W1_W10_OK"
        assert result["stats"]["l2_rows_read"] == total
        assert result["stats"]["l2_keys_new"] == total
        assert result["l2_targets_total"] == total
        assert engine.count_summary()["node:L2WTargetNode"] == total
        assert result["effect"]["canonical_w_coverage_prefix"][w_keys[0]] > 10000
        assert all(result["effect"]["canonical_w_coverage_prefix"][key] >= 10000 for key in w_keys)

        again = engine.migrate_kuzu_l2_w1_w10_snapshot(
            snapshot, source_revision="scale-1", batch_size=25000
        )
        assert again["stats"]["l2_keys_new"] == 0
        assert again["stats"]["l2_keys_existing"] == total
        assert engine.count_summary()["node:L2WTargetNode"] == total
        assert again["receipt_id"] == result["receipt_id"]
        assert again["l2_corpus_digest"] == result["l2_corpus_digest"]

    with LadybugGraphEngine(db_path, read_only=True, buffer_pool_mb=256, max_num_threads=1) as reader:
        verdict = reader.read_migration_receipt()
        assert verdict["mode"] == "READER_RECEIPT_VERIFIED"
        assert verdict["reader"]["l2_targets_total"] == total


# ---------------------------------------------------------------------------
# PKG-148 CR (CodeRabbit) regression fixes: cross-source endpoint ordering,
# nine-field corpus digest, content-bound sources/receipt ids, pre-upsert
# bundle+export record merge and correct duplicate counting.
# ---------------------------------------------------------------------------


def test_migration_links_taint_edges_across_bundle_and_export_sources(tmp_path):
    """CR fix 1: TaintFlow nodes from every source exist before bundle edges.

    A bundle taint_reaches edge may reference a TaintFlow that only the JSON
    export source carries, and an exported taint flow's CPG endpoints may only
    exist inside the bundle -- both directions must link because every node
    source (exports, projection, bundle) is written before any edge phase.
    """
    bundle = _bundle()
    bundle["taint_reaches_edges"].append(
        {
            "src": "CPG_FN_alpha::0x1::vault::withdraw",
            "flow_id": "TAINT-EXPORT-ONLY",
            "sink_node_id": "CPG_FN_alpha::0x1::vault::helper",
        }
    )
    export_flow = {
        "flow_id": "TAINT-EXPORT-ONLY",
        "source_node_id": "CPG_FN_alpha::0x1::vault::withdraw",
        "sink_node_id": "CPG_FN_alpha::0x1::vault::helper",
        "defect_class": "A1_UNCHECKED_RETURN_VALUE",
        "severity": "CRITICAL",
    }
    with LadybugGraphEngine(
        tmp_path / "taint_cross_source.lbug", buffer_pool_mb=64, max_num_threads=1
    ) as engine:
        result = engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_taint_flows=[export_flow],
            cpg_bundle=bundle,
            source_revision="taint-cross-source",
        )
        # The bundle edge found the export-only TaintFlow node (written before
        # the bundle ingest), and the export flow found its bundle endpoints
        # (written before the export edge phase).
        assert result["bundle_ingest_stats"]["taint_reaches_edges_ingested"] == 2
        assert result["bundle_ingest_stats"]["taint_reaches_edges_skipped_missing_endpoint"] == 1
        assert result["stats"]["taint_edges_linked"] == 1
        assert result["stats"]["taint_edges_skipped_missing_endpoint"] == 0
        counts = engine.count_summary()
        assert counts["node:TaintFlow"] == 2
        assert counts["rel:TAINT_SOURCE_OF"] == 2
        assert counts["rel:TAINT_SINKS_INTO"] == 2
        assert engine._exec(
            "MATCH (:CpgNode {cpg_id: 'CPG_FN_alpha::0x1::vault::withdraw'})-[:TAINT_SOURCE_OF]->"
            "(t:TaintFlow {flow_id: 'TAINT-EXPORT-ONLY'}) RETURN t.flow_id"
        ) == [["TAINT-EXPORT-ONLY"]]


def test_l2_corpus_digest_covers_title_and_relation_hint_fields(tmp_path):
    """CR fix 2: the L2 corpus digest runs over all nine exported fields.

    Enriching ONLY the previously undigested display fields title and
    relation_hint must change the corpus digest and therefore the receipt id.
    """
    row = {
        "target": "navi::borrow", "module": "navi_lending", "protocol": "navi_prime",
        "defect_class": "A1", "w_predicate": "W1_UNCHECKED_SHARED_OBJECT",
        "pattern_id": "PAT-1", "category": "kuzu_l2", "title": "navi borrow",
        "relation_hint": "WRITES_SHARED",
    }
    with LadybugGraphEngine(tmp_path / "l2_digest_fields.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        first = engine.migrate_kuzu_l2_w1_w10_snapshot(
            l2_rows=[row], source_revision="digest-fields"
        )
        engine._exec(
            "MATCH (w:L2WTargetNode) SET w.title = 'ENRICHED-TITLE', w.relation_hint = 'ENRICHED-HINT'"
        )
        second = engine.migrate_kuzu_l2_w1_w10_snapshot(
            l2_rows=[row], source_revision="digest-fields"
        )
        third = engine.migrate_kuzu_l2_w1_w10_snapshot(
            l2_rows=[row], source_revision="digest-fields"
        )
        assert second["l2_corpus_digest"] != first["l2_corpus_digest"]
        assert second["receipt_id"] != first["receipt_id"]
        assert third["l2_corpus_digest"] == second["l2_corpus_digest"]
        assert third["receipt_id"] == second["receipt_id"]
        assert engine.count_summary()["node:MigrationReceiptNode"] == 2
        assert engine._exec(
            "MATCH (w:L2WTargetNode) RETURN w.title, w.relation_hint"
        ) == [["ENRICHED-TITLE", "ENRICHED-HINT"]]


def test_sources_meta_and_receipt_id_bind_to_content_digests(tmp_path):
    """CR fix 3: every migration source carries a content digest and the
    receipt id binds to those digests -- re-migrating the same source contents
    from a different snapshot directory stays idempotent (path independent).
    """
    rows = [
        {
            "target": "navi::borrow", "module": "navi_lending", "protocol": "navi_prime",
            "defect_class": "A1", "w_predicate": "W1_UNCHECKED_SHARED_OBJECT",
            "pattern_id": "PAT-1", "category": "kuzu_l2", "title": "navi borrow",
            "relation_hint": "WRITES_SHARED",
        }
    ]
    snapshot_a = tmp_path / "snapshot_a"
    snapshot_b = tmp_path / "snapshot_b"
    snapshot_a.mkdir()
    snapshot_b.mkdir()
    _write_l2_w1_w10_arrow(snapshot_a / "kuzu_l2_w1_w10.arrow", rows)
    _write_l2_w1_w10_arrow(snapshot_b / "kuzu_l2_w1_w10.arrow", rows)
    bundle = _bundle()
    with LadybugGraphEngine(tmp_path / "content_binding.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        first = engine.migrate_kuzu_l2_w1_w10_snapshot(
            snapshot_a, cpg_bundle=bundle, source_revision="content-bound"
        )
        assert first["stats"]["sources_used"] == ["cpg_bundle", "l2_arrow"]
        for name in first["stats"]["sources_used"]:
            assert len(first["sources"][name]["content_sha256"]) == 64
        second = engine.migrate_kuzu_l2_w1_w10_snapshot(
            snapshot_b, cpg_bundle=bundle, source_revision="content-bound"
        )
        assert second["receipt_id"] == first["receipt_id"]
        assert second["l2_corpus_digest"] == first["l2_corpus_digest"]
        assert engine.count_summary()["node:MigrationReceiptNode"] == 1
        third = engine.migrate_kuzu_l2_w1_w10_snapshot(
            l2_rows=rows,
            cpg_nodes=[{"node_id": "CPG_CONTENT_DIGESTED", "protocol_name": "alpha"}],
            cpg_taint_flows=[{"flow_id": "TAINT_CONTENT_DIGESTED"}],
            source_revision="content-bound-inline",
        )
        for name in ("inline_l2_rows", "cpg_nodes", "cpg_taint_flows"):
            assert len(third["sources"][name]["content_sha256"]) == 64
        assert third["receipt_id"] != first["receipt_id"]


def test_bundle_and_export_cpg_records_merge_before_upsert(tmp_path):
    """CR fix 4: bundle and export CPG records for the same cpg_id merge into
    ONE combined record before the upsert -- the bundle's explicit is_entry
    True and real vector survive (a missing export field is not a default),
    the bundle fills the export's gaps, and both provenance objects persist.
    """
    real_vec = [0.5] * 64
    bundle = _bundle()
    bundle["cpg_nodes"]["CPG_MERGE_SHARED"] = {
        "node_id": "CPG_MERGE_SHARED", "protocol_name": "alpha",
        "module_id": "alpha::0x1::vault", "function_name": "shared",
        "node_type": "FUNCTION_ENTRY", "is_entry": True, "cpg_vec_64": real_vec,
    }
    export_nodes = [
        {"node_id": "CPG_MERGE_SHARED", "protocol_name": "alpha", "module_id": "alpha::0x1::vault"},
    ]
    with LadybugGraphEngine(tmp_path / "bundle_export_merge.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        result = engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=export_nodes, cpg_bundle=bundle, source_revision="merge-before-upsert"
        )
        assert result["stats"]["cpg_export_records_read"] == 1
        assert result["stats"]["cpg_bundle_records_read"] == 5
        assert result["stats"]["cpg_bundle_records_merged"] == 1
        assert result["stats"]["cpg_nodes_new"] == 1
        assert engine._exec(
            "MATCH (c:CpgNode {cpg_id: 'CPG_MERGE_SHARED'}) RETURN c.is_entry"
        ) == [[True]]
        row = engine._exec(
            "MATCH (c:CpgNode {cpg_id: 'CPG_MERGE_SHARED'}) "
            "RETURN c.function_name, c.node_type, c.cpg_vec_64, c.legacy_export_json"
        )[0]
        assert row[0] == "shared"
        assert row[1] == "FUNCTION_ENTRY"
        assert list(row[2]) == real_vec
        provenance = json.loads(row[3])
        assert len(provenance) == 2
        assert provenance[0] == export_nodes[0]
        assert provenance[1] == bundle["cpg_nodes"]["CPG_MERGE_SHARED"]


def test_l2_duplicate_counting_first_cross_then_within_per_source(tmp_path):
    """CR fix 5: the first hit of source B on a key already carried by source
    A counts as a cross-source duplicate; every further hit of the same source
    on that key counts as an intra-source duplicate.
    """
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    row = {
        "target": "navi::borrow", "module": "navi_lending", "protocol": "navi_prime",
        "defect_class": "A1", "w_predicate": "W1_UNCHECKED_SHARED_OBJECT",
        "pattern_id": "PAT-1", "category": "kuzu_l2", "title": "navi borrow",
        "relation_hint": "WRITES_SHARED",
    }
    fresh = dict(row, target="cetus::swap", w_predicate="W4_LAG_WINDOW_BREAKER")
    _write_l2_w1_w10_arrow(snapshot / "kuzu_l2_w1_w10.arrow", [row])
    with LadybugGraphEngine(tmp_path / "dup_counting.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        result = engine.migrate_kuzu_l2_w1_w10_snapshot(
            snapshot, l2_rows=[row, dict(row), fresh], source_revision="dup-counting"
        )
        stats = result["stats"]
        assert stats["l2_rows_read"] == 4
        assert stats["l2_unique_keys"] == 2
        assert stats["l2_duplicates_cross_source"] == 1
        assert stats["l2_duplicates_within_source"] == 1
        assert stats["l2_keys_new"] == 2
        assert result["l2_targets_total"] == 2


# ---------------------------------------------------------------------------
# PKG-148 CR round 2 (CodeRabbit) regression fixes: monotonic receipt_seq per
# successful write, normalized merged bundle records (no second original
# upsert, nullable version fields) and regular-ingest content refreshes with
# purely additive enrichment staying the _historical_migration contract.
# ---------------------------------------------------------------------------


def test_receipt_seq_advances_on_every_write_and_reader_reads_last_written_state(tmp_path):
    """CR2 fix 1: receipt_seq increases monotonically on EVERY successful
    migration write; the content-bound receipt_id may stay identical.

    A (edge skipped) -> B (other source) -> A again (same sources, the edge
    now links): the third write must take seq 3 even though it MERGEs onto
    A's existing receipt node, so the default read_migration_receipt returns
    the last written state (A-with-edge) instead of B's older snapshot.
    """
    db_path = tmp_path / "receipt_seq.lbug"
    edge = {
        "edge_id": "E-SEQ-1",
        "source_node_id": "CPG_SEQ_A",
        "target_node_id": "CPG_SEQ_B",
        "edge_type": "CALLS",
        "variable_name": "seq_call",
    }
    node_a = {"node_id": "CPG_SEQ_A", "protocol_name": "alpha", "module_id": "alpha::mod"}
    node_b = {"node_id": "CPG_SEQ_B", "protocol_name": "beta", "module_id": "beta::mod"}
    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=1) as engine:
        first = engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=[node_a], cpg_edges=[edge], source_revision="seq-source-a"
        )
        assert first["status"] == "MIGRATED_L2_W1_W10_OK"
        # A's edge is skipped: the CPG_SEQ_B endpoint does not exist yet.
        assert first["stats"]["cpg_edges_skipped_missing_endpoint"] == 1
        assert first["receipt_seq"] == 1

        # B: a different source (creates the missing endpoint).
        second = engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=[node_b], source_revision="seq-source-b"
        )
        assert second["receipt_seq"] == 2
        assert second["receipt_id"] != first["receipt_id"]

        # A again with the edge: identical sources -> the stable receipt_id
        # MERGEs onto A's receipt node, but the seq must still advance.
        third = engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=[node_a], cpg_edges=[edge], source_revision="seq-source-a"
        )
        assert third["receipt_id"] == first["receipt_id"]
        assert third["receipt_seq"] == 3
        assert third["stats"]["cpg_edges_linked"] == 1
        assert engine._exec(
            "MATCH (:CpgNode {cpg_id: 'CPG_SEQ_A'})-[r:CPG_CALLS]->(:CpgNode {cpg_id: 'CPG_SEQ_B'}) "
            "RETURN r.variable_name"
        ) == [["seq_call"]]
        # Two receipt nodes: A (rewritten with seq 3) and B (seq 2).
        assert engine.count_summary()["node:MigrationReceiptNode"] == 2

    with LadybugGraphEngine(db_path, read_only=True, buffer_pool_mb=64, max_num_threads=1) as reader:
        verdict = reader.read_migration_receipt()
        # The default reader returns the LAST written state: A-again (seq 3),
        # not B (seq 2) -- and that state verifies against the live graph.
        assert verdict["mode"] == "READER_RECEIPT_VERIFIED"
        assert verdict["receipt_id"] == third["receipt_id"]
        assert verdict["receipt_seq"] == 3
        assert verdict["reader"]["counts"]["rel:CPG_CALLS"] == 1
        # B's snapshot is the honest older state: its recorded counts predate
        # the edge and therefore no longer verify.
        stale = reader.read_migration_receipt(receipt_id=second["receipt_id"])
        assert stale["receipt_seq"] == 2
        assert stale["mode"] == "READER_RECEIPT_MISMATCH"


def test_bundle_ingest_uses_merged_records_and_survives_nullable_version_fields(tmp_path):
    """CR2 fix 2: the migration's bundle ingest never re-upserts the ORIGINAL
    cpg_nodes; the normalized merged records are used instead.

    Nullable first_affected/first_fixed (an explicit null in a bundle or
    export record) must not raise a TypeError after the merged partial
    writes, merged semantics keep winning (the export's explicit versions
    survive, bundle-only nulls land as the honest defaults 0/-1) and
    AST/CFG/taint nodes plus every edge phase still ingest.  An id-less
    original bundle record must not materialise a cpg_id='' ghost row.
    """
    bundle = _bundle()
    bundle["cpg_nodes"]["CPG_NULLABLE_SHARED"] = {
        "node_id": "CPG_NULLABLE_SHARED", "protocol_name": "alpha",
        "module_id": "alpha::0x1::vault", "function_name": "nullable_shared",
        "node_type": "FUNCTION_ENTRY", "is_entry": True,
        "first_affected": None, "first_fixed": None,
    }
    bundle["cpg_nodes"]["CPG_NULLABLE_ONLY"] = {
        "node_id": "CPG_NULLABLE_ONLY", "protocol_name": "alpha",
        "module_id": "alpha::0x1::vault", "function_name": "nullable_only",
        "node_type": "FUNCTION_ENTRY", "is_entry": False,
        "first_affected": None, "first_fixed": None,
    }
    # List form on purpose: the trailing id-less record is an ORIGINAL that
    # must never reach upsert_cpg_node (no cpg_id='' ghost row).
    bundle["cpg_nodes"] = list(bundle["cpg_nodes"].values()) + [{"protocol_name": "ghost-no-id"}]
    export_nodes = [
        {"node_id": "CPG_NULLABLE_SHARED", "protocol_name": "alpha",
         "module_id": "alpha::0x1::vault", "first_affected": 5, "first_fixed": 9},
    ]
    with LadybugGraphEngine(tmp_path / "nullable_bundle.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        result = engine.migrate_kuzu_l2_w1_w10_snapshot(
            cpg_nodes=export_nodes, cpg_bundle=bundle, source_revision="nullable-bundle"
        )
        assert result["status"] == "MIGRATED_L2_W1_W10_OK"
        bundle_stats = result["bundle_ingest_stats"]
        # 4 canonical + 2 nullable merged records counted by the bundle ingest.
        assert bundle_stats["cpg_nodes_ingested"] == 6
        assert bundle_stats["ast_nodes_ingested"] == 4
        assert bundle_stats["cfg_blocks_ingested"] == 3
        assert bundle_stats["taint_flows_ingested"] == 1
        assert bundle_stats["cpg_calls_edges_ingested"] == 1
        # Export-side accounting: the shared id is export-carried (new), the
        # bundle-only ids stay inside the bundle ingest stats.
        assert result["stats"]["cpg_export_records_read"] == 1
        assert result["stats"]["cpg_bundle_records_read"] == 6
        assert result["stats"]["cpg_bundle_records_merged"] == 1
        assert result["stats"]["cpg_nodes_new"] == 1
        # No ghost row for the id-less original, no duplicates: exactly the
        # 4 canonical + 2 nullable nodes exist.
        counts = engine.count_summary()
        assert counts["node:CpgNode"] == 6
        # Merged semantics survive the bundle ingest: the export's explicit
        # versions win over the bundle's nulls, bundle-only nulls land as the
        # honest defaults 0/-1.
        rows = {
            row[0]: row[1:]
            for row in engine._exec(
                "MATCH (c:CpgNode) WHERE c.cpg_id IN $ids "
                "RETURN c.cpg_id, c.first_affected, c.first_fixed, c.is_entry",
                {"ids": ["CPG_NULLABLE_SHARED", "CPG_NULLABLE_ONLY"]},
            )
        }
        assert rows["CPG_NULLABLE_SHARED"] == [5, 9, True]
        assert rows["CPG_NULLABLE_ONLY"] == [0, -1, False]
        # AST/CFG/taint nodes and the edges still landed through the bundle path.
        assert counts["node:AstNode"] == 4
        assert counts["node:CfgBlock"] == 3
        assert counts["node:TaintFlow"] == 1
        assert counts["rel:CPG_CALLS"] == 1
        assert counts["rel:TAINT_SOURCE_OF"] == 1


def test_regular_reingest_updates_ast_cfg_taint_content_and_protects_enrichments(tmp_path):
    """CR2 fix 3: a REGULAR ingest_movy_repo_graph with stable ids and changed
    content refreshes code_text/content_digest/condition_expr and the TaintFlow
    payload fields.

    Purely additive enrichment stays the _historical_migration contract:
    independently enriched CpgNode state (entry flag, versions, staleness,
    defect tags, vectors), fill-once numbers, metadata fields and empty
    incoming values never erase stored payload in either mode.
    """
    cpg_id = "pkg3::mod::fn"
    ast_id = "pkg3::mod::ast1"
    block_id = "pkg3::mod::block1"
    flow_id = "pkg3::mod::flow1"

    def payload(generation, code, condition, source, sink):
        return {
            "source_generation": generation,
            "cpg_nodes": {cpg_id: {"protocol_name": "pkg3", "module_id": "pkg3::mod", "function_name": "fn"}},
            "ast_nodes": {ast_id: {"cpg_node_id": cpg_id, "module_id": "pkg3::mod", "ast_kind": "identifier", "code_text": code, "line_number": 3}},
            "cfg_blocks": {block_id: {"cpg_node_id": cpg_id, "module_id": "pkg3::mod", "block_kind": "branch", "condition_expr": condition, "block_index": 2}},
            "taint_flows": {flow_id: {"defect_class": "B5", "severity": "high", "source": source, "sink": sink, "taint_kind": "amount"}},
        }

    with LadybugGraphEngine(tmp_path / "regular_update.lbug", buffer_pool_mb=64, max_num_threads=1) as engine:
        first = engine.ingest_movy_repo_graph(**payload("gen-r1", "code_r1", "cond_r1", "src_r1", "snk_r1"))
        assert first["cpg_nodes_ingested"] == 1
        assert first["ast_nodes_ingested"] == 1
        assert first["cfg_blocks_ingested"] == 1
        assert first["taint_flows_ingested"] == 1
        # Independent graph enrichment (protected in every ingest mode).
        engine._exec(
            "MATCH (c:CpgNode {cpg_id: $id}) SET c.is_entry = true, c.first_affected = 41, "
            "c.first_fixed = 42, c.is_stale = true, c.defect_tags = 'keep-tags', c.cpg_vec_64 = $vec",
            {"id": cpg_id, "vec": [0.5] * 64},
        )

        second = engine.ingest_movy_repo_graph(**payload("gen-r2", "code_r2", "cond_r2", "src_r2", "snk_r2"))
        # Stable id generation (map-key ids): the reingest updates the SAME
        # rows -- no id drift, no duplicate nodes.
        assert second["ast_nodes_ingested"] == 1
        counts = engine.count_summary()
        assert counts["node:CpgNode"] == 1
        assert counts["node:AstNode"] == 1
        assert counts["node:CfgBlock"] == 1
        assert counts["node:TaintFlow"] == 1
        # Content fields follow the new generation...
        assert engine._exec(
            "MATCH (a:AstNode {node_id: $id}) RETURN a.code_text, a.content_digest, a.line_number",
            {"id": ast_id},
        ) == [["code_r2", "gen-r2", 3]]
        assert engine._exec(
            "MATCH (b:CfgBlock {block_id: $id}) RETURN b.condition_expr, b.content_digest, b.block_index",
            {"id": block_id},
        ) == [["cond_r2", "gen-r2", 2]]
        assert engine._exec(
            "MATCH (t:TaintFlow {flow_id: $id}) RETURN t.defect_class, t.severity, t.source, t.sink, t.taint_kind, t.content_digest",
            {"id": flow_id},
        ) == [["B5", "high", "src_r2", "snk_r2", "amount", "gen-r2"]]
        # ...while the independently enriched CpgNode fields stay protected
        # and its digest binding follows the regular generation.
        assert engine._exec(
            "MATCH (c:CpgNode {cpg_id: $id}) RETURN c.content_digest, c.is_entry, c.first_affected, "
            "c.first_fixed, c.is_stale, c.defect_tags, c.cpg_vec_64",
            {"id": cpg_id},
        ) == [["gen-r2", True, 41, 42, True, "keep-tags", [0.5] * 64]]
        # Metadata fields stay additive and empty incoming content never erases.
        engine.upsert_ast_node({"node_id": ast_id, "code_text": "", "ast_kind": "call_expr"})
        engine.upsert_cfg_block({"block_id": block_id, "condition_expr": ""})
        engine.upsert_taint_flow({"flow_id": flow_id, "source": "", "sink": ""})
        assert engine._exec(
            "MATCH (a:AstNode {node_id: $id}) RETURN a.code_text, a.ast_kind, a.module_id",
            {"id": ast_id},
        ) == [["code_r2", "identifier", "pkg3::mod"]]
        assert engine._exec(
            "MATCH (b:CfgBlock {block_id: $id}) RETURN b.condition_expr",
            {"id": block_id},
        ) == [["cond_r2"]]
        assert engine._exec(
            "MATCH (t:TaintFlow {flow_id: $id}) RETURN t.source, t.sink",
            {"id": flow_id},
        ) == [["src_r2", "snk_r2"]]

        # Purely additive enrichment remains the _historical_migration contract.
        engine.ingest_movy_repo_graph(_historical_migration=True, **payload("gen-r3", "code_r3", "cond_r3", "src_r3", "snk_r3"))
        assert engine._exec(
            "MATCH (a:AstNode {node_id: $id}) RETURN a.code_text, a.content_digest",
            {"id": ast_id},
        ) == [["code_r2", "gen-r2"]]
        assert engine._exec(
            "MATCH (b:CfgBlock {block_id: $id}) RETURN b.condition_expr, b.content_digest",
            {"id": block_id},
        ) == [["cond_r2", "gen-r2"]]
        assert engine._exec(
            "MATCH (t:TaintFlow {flow_id: $id}) RETURN t.source, t.sink, t.content_digest",
            {"id": flow_id},
        ) == [["src_r2", "snk_r2", "gen-r2"]]
        assert engine._exec(
            "MATCH (c:CpgNode {cpg_id: $id}) RETURN c.content_digest",
            {"id": cpg_id},
        ) == [["gen-r2"]]
        # Still exactly one row per table: stable ids across all three modes.
        final_counts = engine.count_summary()
        assert final_counts["node:AstNode"] == 1
        assert final_counts["node:CfgBlock"] == 1
        assert final_counts["node:TaintFlow"] == 1
        assert final_counts["node:CpgNode"] == 1


# ---------------------------------------------------------------------------
# PKG-148 CR round 3 (Ladybug data losses): duplicate L2 W-target rows fill
# the kept first record instead of being dropped whole, and every
# Arrow/Index/Summary/Projection source file is read exactly once as
# immutable bytes so the provenance digest binds to the bytes that were
# actually imported.
# ---------------------------------------------------------------------------


def test_l2_duplicates_fill_empty_fields_of_kept_record_across_and_within_sources(tmp_path):
    """CR3 fix 1: a counted duplicate fills the kept first record's still-empty
    display fields BEFORE the continue -- across sources, on repeated hits of
    the same source and across a full re-migration of the same sources --
    while non-empty first-source values keep precedence.
    """
    db_path = tmp_path / "l2_dup_fill.lbug"
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    # key1 first arrives from the arrow source carrying only its category; the
    # inline source repeats it twice: the first inline hit fills protocol,
    # defect_class, title and relation_hint (cross-source duplicate), the
    # second hit fills pattern_id (repeated same-source duplicate).  Every
    # "IGNORED*" value must never overwrite a kept non-empty field.
    arrow_first = {
        "target": "navi::borrow", "module": "navi_lending", "protocol": "",
        "defect_class": "", "w_predicate": "W1_UNCHECKED_SHARED_OBJECT",
        "pattern_id": "", "category": "kuzu_l2", "title": "", "relation_hint": "",
    }
    inline_cross = {
        "target": "navi::borrow", "module": "navi_lending", "protocol": "navi_prime",
        "defect_class": "A1", "w_predicate": "W1_UNCHECKED_SHARED_OBJECT",
        "pattern_id": "", "category": "INLINE-MUST-NOT-OVERWRITE",
        "title": "navi borrow", "relation_hint": "WRITES_SHARED",
    }
    inline_repeat = {
        "target": "navi::borrow", "module": "navi_lending", "protocol": "IGNORED-PROTOCOL",
        "defect_class": "IGNORED-CLASS", "w_predicate": "W1_UNCHECKED_SHARED_OBJECT",
        "pattern_id": "PAT-1", "category": "IGNORED-CATEGORY",
        "title": "IGNORED-TITLE", "relation_hint": "IGNORED-HINT",
    }
    # key2 repeats WITHIN the arrow source itself: the second arrow row fills
    # the kept first record's still-empty title and protocol.
    arrow_key2_first = {
        "target": "cetus::swap", "module": "cetus_clmm", "protocol": "",
        "defect_class": "", "w_predicate": "W4_LAG_WINDOW_BREAKER",
        "pattern_id": "", "category": "kuzu_l2", "title": "", "relation_hint": "",
    }
    arrow_key2_repeat = {
        "target": "cetus::swap", "module": "cetus_clmm", "protocol": "cetus",
        "defect_class": "", "w_predicate": "W4_LAG_WINDOW_BREAKER",
        "pattern_id": "", "category": "LATER-MUST-NOT-OVERWRITE",
        "title": "cetus swap", "relation_hint": "",
    }
    _write_l2_w1_w10_arrow(
        snapshot / "kuzu_l2_w1_w10.arrow",
        [arrow_first, arrow_key2_first, arrow_key2_repeat],
    )
    query = (
        "MATCH (n:L2WTargetNode) RETURN n.target, n.protocol, n.defect_class, "
        "n.pattern_id, n.category, n.title, n.relation_hint"
    )
    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=1) as engine:
        first = engine.migrate_kuzu_l2_w1_w10_snapshot(
            snapshot,
            l2_rows=[inline_cross, inline_repeat],
            source_revision="cr3-dup-fill",
        )
        stats = first["stats"]
        assert stats["l2_rows_read"] == 5
        assert stats["l2_unique_keys"] == 2
        assert stats["l2_duplicates_cross_source"] == 1
        assert stats["l2_duplicates_within_source"] == 2
        # key2: title + protocol from the repeated arrow row; key1: protocol,
        # defect_class, title, relation_hint (cross-source) and pattern_id
        # (repeated same-source hit).
        assert stats["l2_duplicates_fields_filled"] == 7

        rows = {row[0]: row for row in engine._exec(query)}
        assert rows["navi::borrow"][1:] == [
            "navi_prime", "A1", "PAT-1", "kuzu_l2", "navi borrow", "WRITES_SHARED",
        ]
        assert rows["cetus::swap"][1:] == ["cetus", "", "", "kuzu_l2", "cetus swap", ""]

        # Repeating the SAME sources re-applies the same additive fill and
        # stays idempotent: no new keys, no field loss, stable receipt content
        # while receipt_seq keeps advancing (CR2).
        second = engine.migrate_kuzu_l2_w1_w10_snapshot(
            snapshot,
            l2_rows=[inline_cross, inline_repeat],
            source_revision="cr3-dup-fill",
        )
        assert second["receipt_id"] == first["receipt_id"]
        assert second["receipt_seq"] == first["receipt_seq"] + 1
        assert second["stats"]["l2_keys_new"] == 0
        assert second["stats"]["l2_keys_existing"] == 2
        assert second["stats"]["l2_duplicates_fields_filled"] == 7
        assert {row[0]: row for row in engine._exec(query)} == rows
        assert engine.count_summary()["node:L2WTargetNode"] == 2


def _write_cpg_projection_arrow(path, rows):
    """Write a historical-style kuzu_cpg_projection.arrow IPC stream."""
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    schema = pa.schema([
        ("node_id", pa.string()),
        ("target_key", pa.string()),
        ("module_id", pa.string()),
        ("embedding", pa.list_(pa.float64())),
    ])
    table = pa.Table.from_pylist(rows, schema=schema)
    with pa.OSFile(str(path), "wb") as sink:
        with pa_ipc.new_stream(sink, schema) as writer:
            writer.write_table(table)


def test_source_files_are_read_once_and_provenance_survives_atomic_replacement(tmp_path, monkeypatch):
    """CR3 fix 2: every Arrow/Index/Summary/Projection source file is read
    exactly ONCE as immutable bytes; the imported rows AND the content_sha256
    digest come from that single read.

    A publisher that atomically replaces a file right after the engine's read
    (between read calls) can no longer make the receipt bind to bytes that
    were never imported: the digests still describe the imported v1 content
    and the engine never re-reads the swapped file.
    """
    import builtins
    import hashlib
    import os
    from pathlib import Path

    import pyarrow as pa

    db_path = tmp_path / "provenance_once.lbug"
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    v2_dir = tmp_path / "v2"
    v2_dir.mkdir()

    l2_v1 = [
        {
            "target": "arrow-v1-target", "module": "navi_lending", "protocol": "navi_prime",
            "defect_class": "A1", "w_predicate": "W1_UNCHECKED_SHARED_OBJECT",
            "pattern_id": "PAT-1", "category": "kuzu_l2", "title": "v1 title",
            "relation_hint": "WRITES_SHARED",
        }
    ]
    l2_v2 = [dict(l2_v1[0], target="arrow-v2-target", title="v2 title")]
    index_v1_by_target = {
        "index-v1-target": {
            "module": "gamma", "function": "first",
            "hints": ["W9_STALE_TAINT_FLOW"], "relations": ["READS_FEED"],
        }
    }
    index_v2_by_target = {
        "index-v2-target": {
            "module": "delta", "function": "second",
            "hints": ["W10_UPGRADE_STORAGE_MISMATCH"],
        }
    }
    summary_v1 = {"kuzu_nodes": 11, "kuzu_edges": 22, "corpus_sha256": "b" * 64}
    summary_v2 = {"kuzu_nodes": 999, "kuzu_edges": 888, "corpus_sha256": "c" * 64}
    projection_v1 = [
        {"node_id": "CPG_PROJ_V1", "target_key": "alpha", "module_id": "alpha::mod", "embedding": [0.25] * 64}
    ]
    projection_v2 = [
        {"node_id": "CPG_PROJ_V2", "target_key": "beta", "module_id": "beta::mod", "embedding": [0.75] * 64}
    ]

    arrow_path = snapshot / "kuzu_l2_w1_w10.arrow"
    index_path = snapshot / "kuzu_l2_w1_w10_index.json"
    summary_path = snapshot / "kuzu_l2_summary.json"
    projection_path = snapshot / "kuzu_cpg_projection.arrow"

    _write_l2_w1_w10_arrow(arrow_path, l2_v1)
    _write_kuzu_index_json(index_path, index_v1_by_target)
    summary_path.write_text(json.dumps(summary_v1, sort_keys=True), encoding="utf-8")
    _write_cpg_projection_arrow(projection_path, projection_v1)
    v1_bytes = {
        "l2_arrow": arrow_path.read_bytes(),
        "l2_index_json": index_path.read_bytes(),
        "l2_summary_json": summary_path.read_bytes(),
        "cpg_projection_arrow": projection_path.read_bytes(),
    }

    # The publisher's next generation, staged for an atomic os.replace().
    _write_l2_w1_w10_arrow(v2_dir / "kuzu_l2_w1_w10.arrow", l2_v2)
    _write_kuzu_index_json(v2_dir / "kuzu_l2_w1_w10_index.json", index_v2_by_target)
    (v2_dir / "kuzu_l2_summary.json").write_text(
        json.dumps(summary_v2, sort_keys=True), encoding="utf-8"
    )
    _write_cpg_projection_arrow(v2_dir / "kuzu_cpg_projection.arrow", projection_v2)
    v2_bytes = {
        "l2_arrow": (v2_dir / "kuzu_l2_w1_w10.arrow").read_bytes(),
        "l2_index_json": (v2_dir / "kuzu_l2_w1_w10_index.json").read_bytes(),
        "l2_summary_json": (v2_dir / "kuzu_l2_summary.json").read_bytes(),
        "cpg_projection_arrow": (v2_dir / "kuzu_cpg_projection.arrow").read_bytes(),
    }
    assert all(v2_bytes[name] != v1_bytes[name] for name in v1_bytes)

    watch = {
        str(arrow_path): "l2_arrow",
        str(index_path): "l2_index_json",
        str(summary_path): "l2_summary_json",
        str(projection_path): "cpg_projection_arrow",
    }
    real_read_bytes = Path.read_bytes
    real_open = builtins.open
    real_memory_map = pa.memory_map
    read_counts = {}
    swapped = set()
    open_calls = []
    memory_map_calls = []

    def tracking_read_bytes(self):
        key = str(self)
        if key not in watch:
            return real_read_bytes(self)
        name = watch[key]
        read_counts[name] = read_counts.get(name, 0) + 1
        data = real_read_bytes(self)
        if name not in swapped:
            # The publisher atomically replaces the file right AFTER the
            # engine's single immutable read: any later read would see v2.
            swapped.add(name)
            os.replace(str(v2_dir / Path(key).name), key)
        return data

    def tracking_open(file, *args, **kwargs):
        if str(file) in watch:
            open_calls.append(str(file))
        return real_open(file, *args, **kwargs)

    def tracking_memory_map(path, *args, **kwargs):
        if str(path) in watch:
            memory_map_calls.append(str(path))
        return real_memory_map(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_bytes", tracking_read_bytes)
    monkeypatch.setattr(builtins, "open", tracking_open)
    monkeypatch.setattr(pa, "memory_map", tracking_memory_map)

    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=1) as engine:
        result = engine.migrate_kuzu_l2_w1_w10_snapshot(snapshot, source_revision="cr3-provenance")

        assert result["stats"]["sources_used"] == [
            "cpg_projection_arrow", "l2_arrow", "l2_index_json", "l2_summary_json",
        ]
        sources = result["sources"]
        for name, raw in v1_bytes.items():
            digest = hashlib.sha256(raw).hexdigest()
            assert sources[name]["content_sha256"] == digest
            assert sources[name]["sha256"] == digest
            assert sources[name]["bytes"] == len(raw)
        assert sources["l2_arrow"]["rows"] == 1
        assert sources["l2_index_json"]["rows"] == 1
        assert sources["l2_summary_json"]["rows"] == 0
        assert sources["cpg_projection_arrow"]["rows"] == 1

        # The imported content is exactly the pre-swap v1 content: the v2-only
        # identities never reached the graph.
        l2_rows_db = sorted(
            (row[0], row[1])
            for row in engine._exec("MATCH (n:L2WTargetNode) RETURN n.target, n.title")
        )
        assert l2_rows_db == [
            ("arrow-v1-target", "v1 title"),
            ("index-v1-target", "index-v1-target"),
        ]
        projection_rows = engine._exec(
            "MATCH (c:CpgNode) RETURN c.cpg_id, c.protocol, c.cpg_vec_64"
        )
        assert len(projection_rows) == 1
        assert projection_rows[0][0] == "CPG_PROJ_V1"
        assert projection_rows[0][1] == "alpha"
        assert list(projection_rows[0][2]) == [0.25] * 64

    # Exactly ONE immutable read per source file; the engine never opened or
    # memory-mapped any source file for a second read.
    assert read_counts == {name: 1 for name in v1_bytes}
    assert open_calls == []
    assert memory_map_calls == []
    # The publisher's atomic replacement really hit the disk between the
    # engine's read call and this verification -- every source file now holds
    # the v2 generation on disk while the receipt still binds to v1.
    assert real_read_bytes(arrow_path) == v2_bytes["l2_arrow"]
    assert real_read_bytes(index_path) == v2_bytes["l2_index_json"]
    assert real_read_bytes(summary_path) == v2_bytes["l2_summary_json"]
    assert real_read_bytes(projection_path) == v2_bytes["cpg_projection_arrow"]

    with LadybugGraphEngine(db_path, read_only=True, buffer_pool_mb=64, max_num_threads=1) as reader:
        verdict = reader.read_migration_receipt()
        assert verdict["mode"] == "READER_RECEIPT_VERIFIED"
        assert verdict["receipt_id"] == result["receipt_id"]
