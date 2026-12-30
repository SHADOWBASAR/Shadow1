from __future__ import annotations

import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from edge_memory import ladybug_graph_engine as lbe
from edge_memory import tree_sitter_move_ingest as tmi
from scripts.ops import vm2_static_decompile_loop as loop


def _count(engine: lbe.LadybugGraphEngine, table: str, *, rel: bool = False) -> int:
    keyword = "MATCH ()-[r:" if rel else "MATCH (n:"
    suffix = "]->() RETURN count(r)" if rel else ") RETURN count(n)"
    rows = engine._exec(f"{keyword}{table}{suffix}")
    return int(rows[0][0])


def _write_gzip_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows)
    path.write_bytes(gzip.compress(payload.encode("utf-8"), mtime=0))


def test_offline_extension_load_fallback_and_algo_are_honest() -> None:
    engine = object.__new__(lbe.LadybugGraphEngine)
    engine.read_only = True
    engine._vector_ext_loaded = False
    engine._fts_ext_loaded = False
    queries: list[str] = []

    def fake_exec(query: str, params=None):
        queries.append(query)
        if query.startswith("LOAD algo") or query.startswith("LOAD json"):
            raise RuntimeError("official extension is not installed")
        return []

    engine._exec = fake_exec
    statuses = engine.load_ladybug_extensions()
    assert statuses["vector"] == "loaded"
    assert statuses["fts"] == "loaded"
    assert statuses["algo"].startswith("unavailable:")
    assert statuses["json"].startswith("unavailable:")
    assert not any("INSTALL" in query for query in queries)

    algorithm = engine.run_graph_algorithm("PageRank")
    assert algorithm["status"] == "UNCHECKED"
    assert algorithm["result_count"] is None
    assert algorithm["results"] == []


def test_deploy_preinstall_is_the_only_install_path() -> None:
    engine = object.__new__(lbe.LadybugGraphEngine)
    engine.read_only = False
    engine._vector_ext_loaded = False
    engine._fts_ext_loaded = False
    queries: list[str] = []
    engine._exec = lambda query, params=None: queries.append(query) or []
    assert engine.preinstall_extensions(("vector",)) == {"vector": "loaded"}
    assert queries == ["INSTALL vector;", "LOAD vector;"]


def test_exact_pkg149_schema_names_and_canonical_function_mapping(tmp_path: Path) -> None:
    assert "DomainPatternNode" in lbe.ALL_NODE_TABLES
    assert "DomainPattern" not in lbe.ALL_NODE_TABLES
    assert lbe.map_pkg149_node_type({"node_type": "DefectClass30"}) == "DefectClass30"
    assert lbe.map_pkg149_node_type({"node_type": "DefectClassNode"}) == "DefectClassNode"
    assert lbe.map_pkg149_node_type({"node_type": "CanonicalFunction"}) == "FunctionNode"
    assert lbe.map_pkg149_node_type({"node_type": "CanonicalFunction", "source_tool": "Movy"}) == "MovyFunctionNode"
    with pytest.raises(ValueError, match="DomainPatternNode"):
        lbe.map_pkg149_node_type({"node_type": "DomainPattern"})

    with lbe.LadybugGraphEngine(tmp_path / "schema.lbug", max_num_threads=1) as engine:
        engine._upsert_knowledge_node(
            "DomainPatternNode",
            {"pattern_id": "DOM-PKG150", "title": "oracle"},
            source_path="fixture",
            source_revision="rev",
        )
        engine._upsert_knowledge_node(
            "DefectClass30",
            {"class_id": "A1", "primary_channel": "Betrag", "causal_role": "producer"},
            source_path="fixture",
            source_revision="rev",
        )
        engine._upsert_knowledge_node(
            "DefectClassNode",
            {"class_id": "A1", "name": "arithmetic", "primary_channel": "Betrag"},
            source_path="fixture",
            source_revision="rev",
        )
        for table, source_tool in (("FunctionNode", "TreeSitterMove"), ("MovyFunctionNode", "Movy")):
            node_type = lbe.map_pkg149_node_type({"node_type": "CanonicalFunction", "source_tool": source_tool})
            assert node_type == table
            engine._upsert_knowledge_node(
                table,
                {"id": f"FN-{table}", "package_id": "pkg", "module_name": "m", "function_name": "f"},
                source_path="fixture",
                source_revision="rev",
            )
        for table in ("DomainPatternNode", "DefectClass30", "DefectClassNode", "FunctionNode", "MovyFunctionNode"):
            assert _count(engine, table) == 1


def test_tree_sitter_structural_fallback_is_idempotent_and_has_no_fabricated_semantics(tmp_path: Path) -> None:
    source_root = tmp_path / "cetus_clmm" / "sources"
    source_root.mkdir(parents=True)
    (source_root / "pool.move").write_text(
        """module 0x1::pool {
    public entry fun swap(amount: u64): u64 { amount }
}
module 0x1::helper {
    public fun price(): u64 { 7 }
}
""",
        encoding="utf-8",
    )
    database = tmp_path / "ladybug_cpg_v27.lbug"
    kwargs = dict(
        grammar_path=tmp_path / "missing-move.so",
        ipc_root=tmp_path / "ipc",
        target="cetus_clmm",
    )
    first = tmi.ingest_move_sources(source_root, database, **kwargs)
    second = tmi.ingest_move_sources(source_root, database, **kwargs)
    assert first["status"] == "OK_STRUCTURAL_FALLBACK"
    assert second["stats"]["functions_merged"] == 2

    with lbe.LadybugGraphEngine(database, read_only=True, ensure_schema=False, max_num_threads=1) as engine:
        assert _count(engine, "AstNode") == 4
        assert _count(engine, "CfgBlock") == 2
        assert _count(engine, "FunctionNode") == 2
        assert _count(engine, "AST_CHILD", rel=True) == 2
        assert _count(engine, "CPG_CALLS", rel=True) == 0
        assert _count(engine, "CFG_NEXT", rel=True) == 0
        assert _count(engine, "TaintFlow") == 0

    caller = tmi.canonical_function_cpg_id("cetus_clmm", "0x1::pool", "swap")
    callee = tmi.canonical_function_cpg_id("cetus_clmm", "0x1::helper", "price")
    caller_block = tmi.canonical_cfg_block_id("cetus_clmm", "0x1::pool", "swap")
    callee_block = tmi.canonical_cfg_block_id("cetus_clmm", "0x1::helper", "price")
    evidence = {
        "grounded": True,
        "source_tool": "MoveScanner",
        "cpg_calls": [{"caller_cpg_id": caller, "callee_cpg_id": callee, "resolution": "ir_resolved"}],
        "cfg_next": [{
            "source_block_id": caller_block,
            "target_block_id": callee_block,
            "evidence_kind": "movescanner_cfg",
        }],
        # PKG-160 P1-A2 grounding contract: taint facts are accepted ONLY from
        # TreeTrace/IR/Skry-class tools, so this record carries its own
        # per-record source_tool (MoveScanner stays valid for calls/CFG).
        "taint_flows": [{
            "flow_id": "TAINT-PKG150",
            "source": "amount",
            "sink": "price",
            "source_cpg_id": caller,
            "sink_cpg_id": callee,
            "source_tool": "treetrace",
        }],
    }
    with lbe.LadybugGraphEngine(database, max_num_threads=1) as engine:
        grounded = tmi.ingest_grounded_evidence(engine, evidence, content_digest="grounded-fixture")
        assert grounded["cpg_calls_merged"] == 1
        assert grounded["cfg_next_merged"] == 1
        assert grounded["taint_flows_merged"] == 1
        assert _count(engine, "CPG_CALLS", rel=True) == 1
        assert _count(engine, "CFG_NEXT", rel=True) == 1
        assert _count(engine, "TaintFlow") == 1
        taint_kind = engine._exec("MATCH (t:TaintFlow) RETURN t.taint_kind")[0][0]
        assert taint_kind.startswith("grounded:treetrace:")


def test_grammar_architecture_is_checked_before_library_load(tmp_path: Path) -> None:
    grammar = tmp_path / "move.so"
    header = bytearray(64)
    header[:4] = b"\x7fELF"
    header[4] = 2
    header[5] = 1
    header[16:18] = (3).to_bytes(2, "little")
    header[18:20] = (62).to_bytes(2, "little")
    grammar.write_bytes(header)
    info = tmi.validate_grammar_architecture(grammar, host_machine="x86_64")
    assert info["status"] == "OK"
    with pytest.raises(Exception, match="architecture mismatch"):
        tmi.validate_grammar_architecture(grammar, host_machine="aarch64")


def test_bq_json_gz_shard_loader_counts_and_digests(tmp_path: Path) -> None:
    from edge_memory import sync_unified_multi_graph as sumg

    shard_root = tmp_path / "bq_exports"
    rows_by_file = {
        "defects-00000-of-00002.json.gz": [{"id": "d1", "score": 1}, {"id": "d2", "score": 2}],
        "defects-00001-of-00002.json.gz": [{"id": "d3", "score": 3}],
        "functions.json.gz": [{"id": "f1", "score": 4}],
    }
    manifest_files = []
    for name, rows in rows_by_file.items():
        path = shard_root / name
        _write_gzip_jsonl(path, rows)
        manifest_files.append({
            "file": name,
            "row_count": len(rows),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "classification": "pkg150_fixture",
        })
    manifest = shard_root / "manifest.json"
    manifest.write_text(json.dumps({"total_rows": 4, "total_files": 3, "files": manifest_files}), encoding="utf-8")
    eval_path = tmp_path / "eval.jsonl.gz"
    _write_gzip_jsonl(eval_path, [{"id": f"e{index}"} for index in range(5)])
    database = tmp_path / "shadow_pgq.duckdb"

    result = sumg.load_bq_json_gz_shards_locked_offline_writer(
        memory_dir=tmp_path,
        shard_root=shard_root,
        duckdb_path=database,
        manifest_path=manifest,
        corpus_eval_path=eval_path,
        max_eval_rows=None,
        expected_total_rows=4,
    )
    assert result["status"] == "NATIVE_BQ_OFFLINE_TABLES_LOADED", result.get("views_failed")
    assert result["manifest_total_rows"] == 4
    assert result["table_counts"] == {"bq_defects": 3, "bq_functions": 1}
    assert result["expected_total_rows_match"] is True
    assert result["full_823019_rows_verified"] is None
    assert result["eval_space_row_count"] == 5
    assert result["max_eval_rows"] is None
    assert result["writer_lock_released"] is True
    assert all(len(digest) == 64 for digest in result["table_digests"].values())

    import duckdb

    con = duckdb.connect(str(database), read_only=True)
    try:
        assert con.execute("SELECT count(*) FROM bq_defects").fetchone()[0] == 3
        assert con.execute("SELECT count(*) FROM bq_functions").fetchone()[0] == 1
        assert con.execute("SELECT count(*) FROM bq_offline_shard_registry").fetchone()[0] == 3
        assert con.execute("SELECT sum(row_count) FROM bq_offline_shard_registry").fetchone()[0] == 4
        assert con.execute("SELECT count(*) FROM bq_offline_table_registry").fetchone()[0] == 2
    finally:
        con.close()


def test_duckdb_hot_path_read_only_separation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from edge_memory import sync_unified_multi_graph as sumg

    shard_root = tmp_path / "bq_exports"
    _write_gzip_jsonl(shard_root / "defects.json.gz", [{"id": "d1"}])
    database = tmp_path / "shadow_pgq.duckdb"
    written = sumg.load_bq_json_gz_shards_locked_offline_writer(
        memory_dir=tmp_path,
        shard_root=shard_root,
        duckdb_path=database,
        expected_total_rows=1,
    )
    assert written["manifest_total_rows"] == 1
    before = hashlib.sha256(database.read_bytes()).hexdigest()

    monkeypatch.setenv("SHADOW_DUCKPGQ_READ_ONLY", "1")
    skipped = sumg.load_bq_json_gz_shards_locked_offline_writer(
        memory_dir=tmp_path,
        shard_root=shard_root,
        duckdb_path=database,
    )
    assert skipped["status"] == "SKIPPED_DUCKPGQ_READ_ONLY"
    assert skipped["manifest_total_rows"] is None
    assert skipped["table_counts"] is None
    assert hashlib.sha256(database.read_bytes()).hexdigest() == before

    monkeypatch.delenv("SHADOW_DUCKPGQ_READ_ONLY")
    hot_path = sumg.load_native_bq_offline_tables_into_duckpgq_and_neo4j(
        memory_dir=tmp_path,
        backup_root=shard_root,
        duckdb_path=database,
        corpus_eval_path=tmp_path / "missing-eval.jsonl.gz",
        offline_writer=False,
    )
    assert hot_path["status"] == "SKIPPED_DUCKPGQ_READ_ONLY"
    assert hashlib.sha256(database.read_bytes()).hexdigest() == before


def test_skry_timeout_is_noninteractive_and_does_not_touch_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "cetus_clmm"
    (target / "sources").mkdir(parents=True)
    (target / "sources" / "pool.move").write_text("module 0x1::pool {}", encoding="utf-8")
    captured = {}

    def timeout_run(cmd, **kwargs):
        captured.update(kwargs)
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])

    monkeypatch.setattr(loop.subprocess, "run", timeout_run)
    monkeypatch.setattr(loop.sqlite3, "connect", lambda *args, **kwargs: pytest.fail("Skry timeout touched SQLite"))
    result = loop.run_skry_target(target, timeout=3)
    assert result["rc"] == -1
    assert "TIMEOUT" in result["err_tail"]
    assert captured["stdin"] is subprocess.DEVNULL
    assert captured["start_new_session"] is True
    assert captured["env"]["SKRY_NO_LLM"] == "1"
    assert captured["env"]["SKRY_LLM_MODE"] == "manual"
    assert captured["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert captured["env"]["CI"] == "true"


@pytest.mark.parametrize("target_name", ["cetus_clmm", "deepbook", "scallop_protocol"])
def test_disassembled_source_fallback_for_no_move_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target_name: str
) -> None:
    target = tmp_path / target_name
    target.mkdir()
    disasm_root = tmp_path / "disassembled_v7"
    asm_dir = disasm_root / target_name
    asm_dir.mkdir(parents=True)
    (asm_dir / "pool.mv.asm").write_text(
        """// Move bytecode v7
module 0x1.pool {
  public swap(amount: u64): u64 {
    B0:
      0: Ret
  }
}
""",
        encoding="utf-8",
    )
    calls = []

    def fake_run_safe(cmd, timeout=45, env=None, cwd=None):
        calls.append(cmd)
        payload = json.dumps({"findings": []})
        return {"rc": 0, "stdout": payload, "stderr": "", "out_len": len(payload), "err_tail": ""}

    monkeypatch.setattr(loop, "run_safe", fake_run_safe)
    source_root = tmp_path / "disassembled_sources"
    result = loop.run_skry_target(
        target,
        ipc_revela_root=tmp_path / "revela",
        ipc_disasm_root=disasm_root,
        ipc_disasm_source_root=source_root,
    )
    assert result["fallback_status"] == "DISASSEMBLED_SOURCE_FALLBACK"
    assert result["scanned_dirs"] == ["disassembled_source"]
    generated = source_root / target_name / "pool.move"
    text = generated.read_text(encoding="utf-8")
    assert "module 0x1::pool" in text
    assert "fun swap" in text
    assert "abort 0" in text
    assert "UNAVAILABLE" in text
    assert len(calls) == 1


def test_revela_exit_101_preserves_disassembly_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "scallop_protocol"
    bytecode = target / "bytecode_modules"
    bytecode.mkdir(parents=True)
    mv = bytecode / "pool.mv"
    mv.write_bytes(loop.MOVE_MAGIC_BYTES + b"\x06\x00\x00\x00" + b"\x00" * 16)
    asm = "// Move bytecode v7\nmodule 0x1.pool { public swap(): u64 { B0: 0: Ret } }\n"

    def revela_101(cmd, timeout=45, env=None, cwd=None):
        return {"rc": 101, "stdout": "", "stderr": "panicked at revela", "out_len": 0, "err_tail": "panicked"}

    monkeypatch.setattr(loop, "run_safe", revela_101)
    monkeypatch.setattr(
        loop,
        "disassemble_standalone_mv",
        lambda path, timeout=20: {"ok": True, "stdout": asm, "rc": 0, "version": 7, "err": ""},
    )
    result = loop.decompile_target_mvs(
        target,
        ipc_revela_root=tmp_path / "revela",
        ipc_disasm_root=tmp_path / "disassembled",
    )
    assert result["revela_ok"] == 0
    assert result["disasm_v7"] == 1


def test_cycle_wires_tree_sitter_and_emits_clean_heartbeat_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    target = tmp_path / "targets" / "deepbook"
    target.mkdir(parents=True)
    monkeypatch.setattr(loop, "TARGETS_DIR", target.parent)
    for name in ("STATUS_PATH", "HEARTBEAT_PATH", "GATE_STATUS_PATH", "SKEW_REPORT_PATH"):
        monkeypatch.setattr(loop, name, tmp_path / f"{name.lower()}.json")
    monkeypatch.setattr(loop, "load_skry_rule_inventory", lambda: {
        "rule_count": 0,
        "rules_status": "EMPTY",
        "list_rules_rc": 0,
        "rules_error": "",
        "gate_status": "RULES_EMPTY",
    })
    monkeypatch.setattr(loop, "decompile_target_mvs", lambda *args, **kwargs: {
        "fns_by_mod": {}, "revela_ok": 0, "disasm_v7": 1,
    })
    monkeypatch.setattr(loop, "compute_w2_version_skew", lambda *args: [])
    monkeypatch.setattr(loop, "run_skry_target", lambda *args: {
        "rc": 0, "findings": [], "scanned_dirs": ["disassembled_source"], "err_tail": "",
    })
    monkeypatch.setattr(loop, "run_movescanner_6ir", lambda *args: {
        "detector_rc": 0, "findings": [], "graph_nodes": 0, "graph_edges": 0, "irs": {},
    })
    monkeypatch.setattr(loop, "enqueue_high_findings", lambda *args: 0)
    monkeypatch.setattr(loop, "write_static_kuzu_facts", lambda *args: [])
    monkeypatch.setattr(loop, "maybe_run_knowdit_neo4j", lambda *args: "SKIPPED_TEST")
    tree_calls = []
    monkeypatch.setattr(loop, "run_tree_sitter_ingest_cycle", lambda path: tree_calls.append(path) or {
        "status": "OK", "results": [], "errors": [],
    })
    monkeypatch.setattr(sys, "argv", ["vm2_static_decompile_loop.py", "--once"])

    loop.main()
    assert tree_calls == [target]
    status = json.loads(loop.STATUS_PATH.read_text(encoding="utf-8"))
    assert status["tree_sitter_ingest"]["status"] == "OK"
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert events[0]["event"] == "heartbeat"
    assert events[-1]["event"] == "cycle"
    assert events[-1]["tree_sitter"] == "OK"
    heartbeat = json.loads(loop.HEARTBEAT_PATH.read_text(encoding="utf-8"))
    assert heartbeat["event"] == "cycle"
    assert heartbeat["target"] == "deepbook"
