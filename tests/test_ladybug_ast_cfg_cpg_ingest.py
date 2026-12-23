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
* in-place ``ensure_v27_schema`` migration of a legacy temp DB without a reset.
"""
from __future__ import annotations

import gc

import ladybug

from edge_memory.ladybug_graph_engine import LadybugGraphEngine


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


def test_reingest_updates_payload_and_preserves_map_key_ids(tmp_path):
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
            )

        first = ingest("gen-old", "old_code", 1, "old_condition", 0, "old_source", "old_sink")
        assert first["cpg_nodes_ingested"] == 1
        assert first["ast_nodes_ingested"] == 1
        assert first["cfg_blocks_ingested"] == 1
        assert first["taint_flows_ingested"] == 1
        ingest("gen-new", "new_code", 7, "new_condition", 3, "new_source", "new_sink")

        assert engine._exec(
            "MATCH (a:AstNode {node_id: $id}) RETURN a.code_text, a.line_number, a.content_digest",
            {"id": ast_id},
        ) == [["new_code", 7, "gen-new"]]
        assert engine._exec(
            "MATCH (b:CfgBlock {block_id: $id}) RETURN b.condition_expr, b.block_index, b.content_digest",
            {"id": block_id},
        ) == [["new_condition", 3, "gen-new"]]
        assert engine._exec(
            "MATCH (t:TaintFlow {flow_id: $id}) RETURN t.source, t.sink, t.content_digest",
            {"id": flow_id},
        ) == [["new_source", "new_sink", "gen-new"]]
        assert engine._exec(
            "MATCH (c:CpgNode {cpg_id: $id}) RETURN c.node_id, c.content_digest",
            {"id": cpg_id},
        ) == [[cpg_id, "gen-new"]]

        # Partial records update only their explicitly supplied fields.
        engine.upsert_ast_node({"node_id": ast_id, "ast_kind": "call"})
        engine.upsert_cfg_block({"block_id": block_id, "block_kind": "loop"})
        engine.upsert_taint_flow({"flow_id": flow_id, "taint_kind": "amount"})
        assert engine._exec(
            "MATCH (a:AstNode {node_id: $id}) RETURN a.ast_kind, a.code_text, a.line_number",
            {"id": ast_id},
        ) == [["call", "new_code", 7]]
        assert engine._exec(
            "MATCH (b:CfgBlock {block_id: $id}) RETURN b.block_kind, b.condition_expr, b.block_index",
            {"id": block_id},
        ) == [["loop", "new_condition", 3]]
        assert engine._exec(
            "MATCH (t:TaintFlow {flow_id: $id}) RETURN t.taint_kind, t.source, t.sink",
            {"id": flow_id},
        ) == [["amount", "new_source", "new_sink"]]
