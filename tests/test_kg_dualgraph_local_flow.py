"""Real isolated Kuzu + Graphnosis: native storage, no production graph opened."""
from pathlib import Path

from edge_memory.graphnosis_engine import GraphnosisEngine
from edge_memory.kuzu_cpg_engine import KuzuCpgEngine
from edge_memory.cognee_ecl_feedback import NormalizedExecutionResult
from src.sui_audit_workflow.property_spec import DualGraph, DualGraphElement


def test_movy_revela_skry_execution_graph_feedback_dedup(tmp_path: Path):
    db = tmp_path / "fresh_cpg"
    graph_path = tmp_path / "fresh.gai"
    protocol = DualGraph()
    graph = GraphnosisEngine(file_path=str(graph_path))
    with KuzuCpgEngine(db_path=str(db), max_db_size_mb=128, reset_existing=False) as kuzu:
        def count(label, rel=False):
            match = f"MATCH ()-[r:{label}]->() RETURN count(r)" if rel else f"MATCH (n:{label}) RETURN count(n)"
            return int(kuzu.query(match)[0][0][0])
        before = {key: count(key, key in ("WRITES_SHARED", "TAKES_CAP", "UPGRADED_FROM", "PINNED_TO", "CALLS")) for key in ("FunctionNode", "SharedObjectNode", "ProtocolNode", "ExecutionNode", "WRITES_SHARED", "TAKES_CAP", "UPGRADED_FROM", "PINNED_TO", "CALLS")}
        assert before["WRITES_SHARED"] == before["TAKES_CAP"] == before["PINNED_TO"] == 0
        run = NormalizedExecutionResult("kg-run-01", "0xabc", "pool", "guard_swap", "movy_fuzz", "SUCCESS", "UNKNOWN", gas_consumed=123)
        functions = [{"function_id": "pool::guard_swap", "name": "guard_swap", "args": "pool: &mut Pool, cap: &AdminCap, ctx: &TxContext", "path": "protocol/pool.move"}]
        edges = [("pool::guard_swap", "WRITES_SHARED", "0xabc::pool::Pool", "source-v1", "digest-v1"), ("pool::guard_swap", "TAKES_CAP", "0xabc::pool::AdminCap", "source-v1", "digest-v1"), ("PROTO-V2", "UPGRADED_FROM", "PROTO-V1", "revela-diff", "digest-v2"), ("EXEC-kg-run-01", "PINNED_TO", "PROTO-V2", "movy-run", "digest-v2")]
        for _ in range(2):
            stats = kuzu.ingest_movy_repo_graph(functions=functions, calls=[("pool::entry", "pool::guard_swap", "call_site")], skry_edges=edges)
            assert stats["skry_upgraded_from"] == stats["skry_pinned_to"] == 1
        after = {key: count(key, key in ("WRITES_SHARED", "TAKES_CAP", "UPGRADED_FROM", "PINNED_TO", "CALLS")) for key in before}
        assert after["WRITES_SHARED"] > before["WRITES_SHARED"]
        assert after["TAKES_CAP"] > before["TAKES_CAP"]
        assert after["UPGRADED_FROM"] > before["UPGRADED_FROM"]
        assert after["PINNED_TO"] > before["PINNED_TO"]
        assert after["CALLS"] > before["CALLS"]
        assert kuzu.query("MATCH (e:ExecutionNode)-[:PINNED_TO]->(p:ProtocolNode) WHERE e.id = 'EXEC-kg-run-01' RETURN p.id")[0] == [["PROTO-V2"]]
        print("KG_LOCAL_KUZU_COUNTS", before, after)
        for node_id, kind in (("PROTO-V1", "Package"), ("PROTO-V2", "Package"), ("pool::guard_swap", "Function"), ("0xabc::pool::Pool", "SharedObject")):
            protocol.add_protocol_node(DualGraphElement(node_id, kind, "PROTOCOL_GRAPH", source_ref="movy/revela/skry"))
            graph.add_node(node_id, kind, node_id, {"package_id": "PROTO-V1" if node_id == "pool::guard_swap" else node_id})
        execution_id = f"EXEC-{run.run_id}"
        protocol.add_execution_node(DualGraphElement(execution_id, "Execution", "EXECUTION_GRAPH", source_ref="movy_fuzz", properties={"property_status": run.property_status, "gas_consumed": run.gas_consumed}))
        graph.add_node(execution_id, "Execution", execution_id, {"execution_status": run.execution_status})
        graph.add_edge("pool::guard_swap", "0xabc::pool::Pool", "WRITES_SHARED")
        graph.add_edge(execution_id, "PROTO-V2", "PINNED_TO")
        protocol.add_protocol_edge("PROTO-V1", "PROTO-V2", "UPGRADES_TO")
        graph.trigger_upgrade_cascade("PROTO-V1", "PROTO-V2")
        assert protocol.execution_nodes[execution_id].properties["gas_consumed"] == 123
        assert any(e.relation == "UPGRADES_TO" for e in graph.edges.values())
        assert graph.save_engram()
        reopened = GraphnosisEngine(file_path=str(graph_path))
        assert reopened.get_summary()["total_edges"] == graph.get_summary()["total_edges"]
        print("KG_LOCAL_GAI_COUNTS", {"before": {"nodes": 0, "edges": 0}, "after": {"nodes": len(reopened.nodes), "edges": len(reopened.edges)}})
