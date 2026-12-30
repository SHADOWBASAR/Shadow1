"""Tests for PKG-127 Kuzu 189k CPG, L2 Arrow, and SHM IPC cognitive/atlas expansion."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from edge_memory.kuzu_cpg_engine import KuzuCpgEngine
from edge_memory.sync_unified_multi_graph import publish_ipc_cognitive_and_atlas_artifacts
from scripts.ops.generate_rich_kuzu_l2_arrow_and_index import build_rich_l2_dataset


def test_cpg_engine_ingests_aux_artifacts_and_populates_structural_nodes(tmp_path: Path) -> None:
    pkg = tmp_path / "cetus_clmm"
    (pkg / "sources").mkdir(parents=True)
    (pkg / "sources" / "pool.move").write_text(
        "module cetus_clmm::pool {\n"
        "    struct Pool has key { id: u64 }\n"
        "    public entry fun flash_swap(p: &mut Pool) { repay_flash(p); }\n"
        "    fun repay_flash(p: &mut Pool) {}\n"
        "}\n",
        encoding="utf-8",
    )
    (pkg / "disassembled_v7").mkdir(parents=True)
    (pkg / "disassembled_v7" / "tick_math.mv.asm").write_text(
        "module cetus_clmm::tick_math {\n"
        "struct TickState { val: u64 }\n"
        "public fun max_sqrt_price(): u128 {\n"
        "  Call helper()\n"
        "}\n"
        "}\n",
        encoding="utf-8",
    )
    (pkg / "movy_call_graph_cetus.dot").write_text(
        'digraph G { "cetus_clmm::pool::flash_swap" -> "cetus_clmm::pool::repay_flash"; }\n',
        encoding="utf-8",
    )
    ir_dir = pkg / "movescanner_ir" / "cetus_clmm"
    ir_dir.mkdir(parents=True)
    (ir_dir / "cfg.json").write_text(
        json.dumps([{"module": "pool", "function": "ir_check_fee"}]),
        encoding="utf-8",
    )
    repo_db = pkg / "repo_cetus.sqlite3"
    con = sqlite3.connect(repo_db)
    con.execute("CREATE TABLE functions (function_name TEXT)")
    con.execute("INSERT INTO functions VALUES ('repo_exported_swap')")
    con.commit()
    con.close()

    cpg_db = tmp_path / "kuzu_cpg.db"
    eng = KuzuCpgEngine(db_path=cpg_db, read_only=False)
    res = eng.populate_ast_cfg_cpg_from_sources([pkg])

    struct_written = res["structural_nodes_written"]
    assert struct_written["ProtocolNode"] >= 1
    assert struct_written["ContractNode"] >= 2
    assert struct_written["FunctionNode"] >= 4
    assert struct_written["StructNode"] >= 2
    assert eng.conn.execute("MATCH (n:FunctionNode) RETURN count(n)").get_next()[0] >= 4
    assert eng.conn.execute("MATCH (n:ContractNode) RETURN count(n)").get_next()[0] >= 2
    assert eng.conn.execute("MATCH (n:CpgNode {function_name: 'max_sqrt_price'}) RETURN count(n)").get_next()[0] >= 1


def test_build_rich_l2_dataset_ingests_skry_movescanner_revela_and_asm(tmp_path: Path) -> None:
    (tmp_path / "skry_facts" / "suilend").mkdir(parents=True)
    (tmp_path / "skry_facts" / "suilend" / "facts.json").write_text(
        json.dumps({"findings": [{"protocol": "Suilend", "module": "reserve", "function": "deposit_ctokens_skry"}]}),
        encoding="utf-8",
    )
    (tmp_path / "movescanner_ir" / "suilend").mkdir(parents=True)
    (tmp_path / "movescanner_ir" / "suilend" / "cg.json").write_text(
        json.dumps([{"module": "lending_market", "function": "borrow_ir_fn"}]),
        encoding="utf-8",
    )
    (tmp_path / "movy_runs" / "navi_prime").mkdir(parents=True)
    (tmp_path / "movy_runs" / "navi_prime" / "static_analysis.json").write_text(
        json.dumps([{"module": "lending", "function": "navi_sa_liquidation"}]),
        encoding="utf-8",
    )
    (tmp_path / "deepbook" / "revela_decompiled").mkdir(parents=True)
    (tmp_path / "deepbook" / "revela_decompiled" / "book.move").write_text(
        "module deepbook::book {\n    public entry fun revelaed_place_order() {}\n}\n",
        encoding="utf-8",
    )
    (tmp_path / "deepbook" / "disassembled_v7").mkdir(parents=True)
    (tmp_path / "deepbook" / "disassembled_v7" / "clob_v2.mv.asm").write_text(
        "public fun asm_match_order() {}\n",
        encoding="utf-8",
    )

    arrow_rows, index_payload, summary_payload = build_rich_l2_dataset(cpg_db_path=None, extra_roots=[tmp_path])
    targets = set(index_payload["by_target"].keys())
    assert summary_payload["index_status"] == "COMPLETE"
    assert len(arrow_rows) > 0
    assert any("deposit_ctokens_skry" in t for t in targets)
    assert any("borrow_ir_fn" in t for t in targets)
    assert any("navi_sa_liquidation" in t for t in targets)
    assert any("revelaed_place_order" in t for t in targets)
    assert any("asm_match_order" in t for t in targets)


def test_publish_ipc_cognitive_and_atlas_artifacts_writes_nonempty_files(tmp_path: Path) -> None:
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    (ipc_dir / "movy_objects_cetus.json").write_text(json.dumps({"pool": "0x1"}), encoding="utf-8")

    res = publish_ipc_cognitive_and_atlas_artifacts(memory_dir=mem_dir, ipc_dir=ipc_dir)
    for fname in (
        "puma_rules.metta",
        "graphnosis.gai",
        "quality_atlas_4maps.json",
        "evidence_cube.json",
        "objects_snapshot.json",
    ):
        fpath = ipc_dir / fname
        assert fpath.is_file()
        assert fpath.stat().st_size > 0
        assert res["published_bytes"][fname] > 0
