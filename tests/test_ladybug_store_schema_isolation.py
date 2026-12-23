"""PKG-145 regression tests: LadybugDB Dual-Graph store is schema-isolated from the CPG store.

Proves with real, separate temp LadybugDB stores (ladybug 0.24.0+):
- sync_ladybug_store (DualGraphNode/DefectClassNode/DualEdge) defaults to the
  dedicated <memory_dir>/ladybug_dual_graph.lbug and honors the
  SHADOW_LADYBUG_DUAL_GRAPH_DB_PATH override without ever touching
  ladybug_cpg_v27.lbug;
- the Dual-Graph writer and the LadybugGraphEngine CPG writer can run one
  after the other in either order and no schema depends on writer order;
- Dual-Graph rows and CPG rows stay separated and remain readable from their
  own stores only.

The Dual-Graph writer runs in an isolated subprocess on purpose: importing the
sync module chain loads kuzu into that process, and kuzu plus ladybug must never
share one Python process (pybind11 Database symbol collision). The pytest
process itself stays kuzu-free, so LadybugGraphEngine runs in-process exactly
like in the pkg136/pkg137 regressions.
"""

from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys

import pytest

from edge_memory.ladybug_graph_engine import (
    LADYBUG_VECTOR_DIM_CPG,
    LadybugGraphEngine,
    import_ladybug_module,
)

ROOT = pathlib.Path(__file__).resolve().parents[1]

DUAL_NODE_TABLES = {"DualGraphNode", "DefectClassNode"}
DUAL_REL_TABLES = {"DualEdge"}
DUAL_ALL_TABLES = DUAL_NODE_TABLES | DUAL_REL_TABLES

CPG_NODE_TABLES = {
    "ProgramNode",
    "StateObjectNode",
    "EconomicNode",
    "CpgNode",
    "SecurityProperty",
    "ExecutionRunNode",
    "DefectClass30",
    "AstNode",
    "CfgBlock",
    "TaintFlow",
}
CPG_REL_TABLES = {
    "WRITES_SHARED",
    "READS_FEED",
    "GUARDS",
    "UPGRADED_FROM",
    "PINNED_TO",
    "TAKES_CAP",
    "CHECKS_SENDER",
    "WRAPS_OBJECT",
    "CALLS_CPG",
    "TAINT_REACHES",
    "PRODUCER_TO_PROPAGATOR",
    "PROPAGATOR_TO_MONETIZER",
    "TESTS_PROPERTY",
    "AST_CHILD",
    "CFG_NEXT",
    "DATA_DEP",
    "CPG_CALLS",
    "CPG_ACQUIRES",
    "TAINT_SOURCE_OF",
    "TAINT_SINKS_INTO",
}
CPG_ALL_TABLES = CPG_NODE_TABLES | CPG_REL_TABLES

# Worker that calls the real sync_ladybug_store in its own Python process.
DUAL_WORKER_CODE = """import json, sys
root, payload_json = sys.argv[1], sys.argv[2]
sys.path.insert(0, root)
from edge_memory.sync_unified_multi_graph import sync_ladybug_store
payload = json.loads(payload_json)
result = sync_ladybug_store(payload['memory_dir'], payload['nodes'], payload['edges'], patterns=[])
print(json.dumps(result))
"""


def _ladybug_available() -> bool:
    return any(importlib.util.find_spec(cand) is not None for cand in ("ladybug", "real_ladybug"))


def _require_ladybug() -> None:
    if not _ladybug_available():
        pytest.skip("ladybug (0.24.0+) not installed")


def _dual_nodes() -> list:
    return [
        {"node_id": "DG-SEC-001", "protocol_name": "NAVI_Prime", "channel": "Berechtigung"},
        {"node_id": "DG-FN-001", "protocol_name": "Cetus", "channel": "Betrag"},
    ]


def _dual_edges() -> list:
    return [
        {"source_id": "DG-FN-001", "target_id": "DG-SEC-001", "edge_type": "IMPLEMENTS_PROPERTY"},
    ]


def _run_dual_writer(memory: pathlib.Path, nodes=None, edges=None) -> dict:
    """Run the real sync_ladybug_store Dual-Graph writer in an isolated subprocess."""
    payload = {
        "memory_dir": str(memory),
        "nodes": _dual_nodes() if nodes is None else nodes,
        "edges": _dual_edges() if edges is None else edges,
    }
    proc = subprocess.run(
        [sys.executable, "-c", DUAL_WORKER_CODE, str(ROOT), json.dumps(payload)],
        capture_output=True,
        timeout=180,
        cwd=str(ROOT),
        env=dict(os.environ),
    )
    out = proc.stdout.decode("utf-8", errors="replace")
    err = proc.stderr.decode("utf-8", errors="replace")
    assert proc.returncode == 0, err[-2000:]
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert lines, out[-2000:]
    result = json.loads(lines[-1])
    assert result["status"] == "EMBEDDED_SYNCED", result
    assert result["reopened"] is True
    return result


def _run_cpg_writer(cpg_db: pathlib.Path) -> None:
    with LadybugGraphEngine(cpg_db, buffer_pool_mb=64, max_num_threads=2) as eng:
        eng.upsert_program_node(
            {
                "node_id": "fn::navi::borrow::v1",
                "package_key": "navi_lending",
                "move_package_digest": "dig_v1",
                "module_id": "navi::lending",
                "function_name": "borrow",
                "abilities": ["key", "store"],
                "imported_at": "2026-12-22T10:00:00Z",
                "describes_code_at": "2026-12-01T00:00:00Z",
                "modeled_effect_lag": 4,
                "first_affected": 1,
                "first_fixed": 3,
                "content_digest": "dig_v1",
            }
        )
        cpg_vec = [0.0] * LADYBUG_VECTOR_DIM_CPG
        cpg_vec[0] = 1.0
        eng.upsert_cpg_node(
            {
                "cpg_id": "cpg::navi::borrow",
                "protocol": "navi",
                "module_id": "navi::lending",
                "function_name": "borrow",
                "defect_tags": "oracle_staleness",
                "cpg_vec_64": cpg_vec,
                "content_digest": "dig_v1",
            }
        )


def _table_names(db_path: pathlib.Path) -> set:
    """Introspect NODE/REL table names of an existing LadybugDB store."""
    mod, _ = import_ladybug_module()
    db = mod.Database(str(db_path), buffer_pool_size=64 * 1024 * 1024, max_num_threads=2)
    conn = mod.Connection(db)
    try:
        res = conn.execute("CALL SHOW_TABLES() RETURN *;")
        names = set()
        try:
            while res.has_next():
                row = res.get_next()
                if len(row) >= 3 and str(row[2]).upper() in ("NODE", "REL"):
                    names.add(str(row[1]))
        finally:
            if hasattr(res, "close"):
                res.close()
        return names
    finally:
        conn.close()
        db.close()


def _count(db_path: pathlib.Path, query: str) -> int:
    """Run one count query against an existing LadybugDB store."""
    mod, _ = import_ladybug_module()
    db = mod.Database(str(db_path), buffer_pool_size=64 * 1024 * 1024, max_num_threads=2)
    conn = mod.Connection(db)
    try:
        res = conn.execute(query)
        try:
            return int(res.get_next()[0])
        finally:
            if hasattr(res, "close"):
                res.close()
    finally:
        conn.close()
        db.close()


def test_dual_writer_defaults_to_dedicated_dual_store(tmp_path, monkeypatch):
    _require_ladybug()
    monkeypatch.delenv("SHADOW_LADYBUG_DUAL_GRAPH_DB_PATH", raising=False)
    memory = tmp_path / "memory"
    memory.mkdir()
    cpg_default = memory / "ladybug_cpg_v27.lbug"

    result = _run_dual_writer(memory)

    dual_path = pathlib.Path(result["path"])
    assert dual_path == (memory / "ladybug_dual_graph.lbug").resolve()
    assert result["path_source"] == "default"
    # PKG-145: the Dual-Graph writer no longer creates or touches the CPG store path.
    assert not cpg_default.exists()

    assert _table_names(dual_path) == DUAL_ALL_TABLES
    assert _count(dual_path, "MATCH (n:DualGraphNode) RETURN count(n)") == 2
    assert _count(dual_path, "MATCH (d:DefectClassNode) RETURN count(d)") == 30
    assert _count(dual_path, "MATCH ()-[r:DualEdge]->() RETURN count(r)") == 1


def test_dual_writer_honors_absolute_env_override(tmp_path, monkeypatch):
    _require_ladybug()
    memory = tmp_path / "memory"
    memory.mkdir()
    override = tmp_path / "custom" / "nested" / "ops_dual.lbug"
    monkeypatch.setenv("SHADOW_LADYBUG_DUAL_GRAPH_DB_PATH", str(override))

    result = _run_dual_writer(memory)

    assert pathlib.Path(result["path"]) == override.resolve()
    assert result["path_source"] == "env:SHADOW_LADYBUG_DUAL_GRAPH_DB_PATH"
    assert override.exists()
    assert not (memory / "ladybug_dual_graph.lbug").exists()
    assert not (memory / "ladybug_cpg_v27.lbug").exists()
    assert _count(override, "MATCH (n:DualGraphNode) RETURN count(n)") == 2


def test_dual_writer_honors_relative_env_override(tmp_path, monkeypatch):
    _require_ladybug()
    memory = tmp_path / "memory"
    memory.mkdir()
    monkeypatch.setenv("SHADOW_LADYBUG_DUAL_GRAPH_DB_PATH", "nested/rel_dual.lbug")

    result = _run_dual_writer(memory)

    expected = (memory / "nested" / "rel_dual.lbug").resolve()
    assert pathlib.Path(result["path"]) == expected
    assert expected.exists()


@pytest.mark.parametrize("dual_first", [True, False], ids=["dual-then-cpg", "cpg-then-dual"])
def test_dual_and_cpg_writers_are_order_independent_and_isolated(tmp_path, monkeypatch, dual_first):
    _require_ladybug()
    monkeypatch.delenv("SHADOW_LADYBUG_DUAL_GRAPH_DB_PATH", raising=False)
    memory = tmp_path / "memory"
    memory.mkdir()
    cpg_db = memory / "ladybug_cpg_v27.lbug"

    if dual_first:
        result = _run_dual_writer(memory)
        _run_cpg_writer(cpg_db)
    else:
        _run_cpg_writer(cpg_db)
        result = _run_dual_writer(memory)

    dual_path = pathlib.Path(result["path"])
    assert dual_path != cpg_db

    # Exact schema sets are identical regardless of writer order: no schema
    # depends on writer order, and each store only carries its own tables.
    assert _table_names(dual_path) == DUAL_ALL_TABLES
    assert _table_names(cpg_db) == CPG_ALL_TABLES

    # Dual rows are readable from the Dual-Graph store.
    assert _count(dual_path, "MATCH (n:DualGraphNode) RETURN count(n)") == 2
    assert _count(dual_path, "MATCH (d:DefectClassNode) RETURN count(d)") == 30
    assert _count(dual_path, "MATCH ()-[r:DualEdge]->() RETURN count(r)") == 1
    # CPG rows are readable from the CPG store.
    assert _count(cpg_db, "MATCH (n:ProgramNode) RETURN count(n)") == 1
    assert _count(cpg_db, "MATCH (c:CpgNode) RETURN count(c)") == 1

    # Cross-store leakage is absent: dual labels do not exist in the CPG store
    # and CPG labels do not exist in the Dual-Graph store.
    with pytest.raises(Exception):
        _count(cpg_db, "MATCH (n:DualGraphNode) RETURN count(n)")
    with pytest.raises(Exception):
        _count(cpg_db, "MATCH (d:DefectClassNode) RETURN count(d)")
    with pytest.raises(Exception):
        _count(dual_path, "MATCH (n:ProgramNode) RETURN count(n)")
    with pytest.raises(Exception):
        _count(dual_path, "MATCH (c:CpgNode) RETURN count(c)")

    # Canonical CPG reader still reads its own store after both writers ran.
    with LadybugGraphEngine(
        cpg_db, buffer_pool_mb=64, max_num_threads=2, read_only=True, ensure_schema=False
    ) as ro:
        active = ro.query_active_nodes_for_version("navi_lending", 2)
        assert [r["node_id"] for r in active] == ["fn::navi::borrow::v1"]


def test_dual_writer_additively_migrates_legacy_dual_rows(tmp_path, monkeypatch):
    _require_ladybug()
    monkeypatch.delenv("SHADOW_LADYBUG_DUAL_GRAPH_DB_PATH", raising=False)
    memory = tmp_path / "memory"
    memory.mkdir()
    legacy = memory / "ladybug_cpg_v27.lbug"
    mod, _ = import_ladybug_module()
    db = mod.Database(str(legacy), buffer_pool_size=64 * 1024 * 1024, max_num_threads=2)
    conn = mod.Connection(db)
    try:
        conn.execute("CREATE NODE TABLE DualGraphNode(node_id STRING, protocol_name STRING, channel STRING, PRIMARY KEY(node_id))").close()
        conn.execute("CREATE NODE TABLE DefectClassNode(class_id STRING, primary_channel STRING, causal_role STRING, PRIMARY KEY(class_id))").close()
        conn.execute("CREATE REL TABLE DualEdge(FROM DualGraphNode TO DualGraphNode, edge_type STRING)").close()
        conn.execute("MERGE (d:DefectClassNode {class_id: 'D2'}) SET d.primary_channel = 'legacy', d.causal_role = 'legacy'").close()
        for nid in ("DG-HIST-001", "DG-HIST-002"):
            conn.execute(
                "MERGE (n:DualGraphNode {node_id: $nid}) SET n.protocol_name = 'legacy', n.channel = 'history'",
                {"nid": nid},
            ).close()
        conn.execute(
            "MATCH (a:DualGraphNode {node_id: 'DG-HIST-001'}), (b:DualGraphNode {node_id: 'DG-HIST-002'}) "
            "MERGE (a)-[:DualEdge {edge_type: 'HISTORICAL'}]->(b)"
        ).close()
    finally:
        conn.close()
        db.close()

    result = _run_dual_writer(memory)
    dual_path = pathlib.Path(result["path"])

    assert dual_path != legacy
    assert _count(dual_path, "MATCH (n:DualGraphNode) RETURN count(n)") == 4
    assert _count(dual_path, "MATCH ()-[r:DualEdge]->() RETURN count(r)") == 2
    assert _count(dual_path, "MATCH (n:DualGraphNode {node_id: 'DG-HIST-001'}) RETURN count(n)") == 1
    assert _count(dual_path, "MATCH (d:DefectClassNode) RETURN count(d)") == 30
    assert result["counts"]["defect_classes"] == 30
    assert _count(legacy, "MATCH (n:DualGraphNode) RETURN count(n)") == 2
    assert _count(legacy, "MATCH ()-[r:DualEdge]->() RETURN count(r)") == 1

    newer = _dual_nodes() + [{"node_id": "DG-HIST-001", "protocol_name": "newer", "channel": "current"}]
    _run_dual_writer(memory, nodes=newer)
    assert _count(dual_path, "MATCH (n:DualGraphNode {node_id: 'DG-HIST-001', protocol_name: 'newer'}) RETURN count(n)") == 1
    _run_dual_writer(memory)
    assert _count(dual_path, "MATCH (n:DualGraphNode {node_id: 'DG-HIST-001', protocol_name: 'newer'}) RETURN count(n)") == 1
