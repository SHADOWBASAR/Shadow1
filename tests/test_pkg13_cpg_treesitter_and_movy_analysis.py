"""Regression tests for PKG-13 (F-07 Kùzu AST/CFG/CPG + tree-sitter/structural parser, F-04 ingest_movy_sqlite_to_kuzu, and all 10 Movy v0.0.4 CLI wrappers)."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from edge_memory.kuzu_cpg_engine import (
    KuzuCpgEngine,
    inspect_kuzu_db_schema_and_counts,
)


SAMPLE_MOVE_SOURCE = """
module navi_prime::lending_pool {
    use sui::coin::{Self, Coin};
    use sui::balance::{Self, Balance};
    use sui::clock::{Self, Clock};
    use sui::transfer;
    use sui::object::UID;

    public struct AdminCap has key, store {
        id: UID,
    }

    public struct FlashReceipt {
        pool_id: address,
        repay_amount: u64,
    }

    public struct Pool<phantom T> has key {
        id: UID,
        reserve: Balance<T>,
        total_debt: u64,
        paused: bool,
    }

    public entry fun borrow_with_oracle<T>(
        pool: &mut Pool<T>,
        clock: &Clock,
        price_feed: &PriceFeed,
        amount: u64,
        cap: &AdminCap,
        ctx: &mut TxContext,
    ) {
        assert!(!pool.paused, 1001);
        let now_ms = clock::timestamp_ms(clock);
        let oracle_px = pyth_oracle::get_price(price_feed, now_ms);
        let mut scaled = (amount << 16);
        if (oracle_px == 0) {
            abort 1002;
        } else {
            scaled = scaled / oracle_px;
        };
        let mut i = 0;
        while (i < 2) {
            i = i + 1;
        };
        loop {
            break;
        };
        pool.total_debt = pool.total_debt + scaled;
        let out_coin = coin::take(&mut pool.reserve, amount, ctx);
        transfer::public_transfer(out_coin, tx_context::sender(ctx));
    }

    public fun helper_check(val: u64): u64 {
        val + 1
    }

    public entry fun entry_caller(pool: &mut Pool<u64>, clock: &Clock, price_feed: &PriceFeed, amount: u64, cap: &AdminCap, ctx: &mut TxContext) {
        let checked = helper_check(amount);
        borrow_with_oracle(pool, clock, price_feed, checked, cap, ctx);
    }
}
"""


def test_kuzu_cpg_populate_ast_cfg_cpg_idempotent_and_all_relations(tmp_path: Path) -> None:
    """F-07: Populate CpgNode, AstNode, CfgBlock, TaintFlow & AST_CHILD/CFG_NEXT/DATA_DEP/CALLS_CPG/TAINT_REACHES idempotently."""
    pkg_dir = tmp_path / "navi_pkg"
    src_dir = pkg_dir / "sources"
    src_dir.mkdir(parents=True)
    (pkg_dir / "Move.toml").write_text('[package]\nname = "navi_prime"\nversion = "0.1.0"\n', encoding="utf-8")
    (src_dir / "lending_pool.move").write_text(SAMPLE_MOVE_SOURCE, encoding="utf-8")

    # Movy DOT call-graph + type-graph JSON
    cg_dot = tmp_path / "call_graph.dot"
    cg_dot.write_text(
        'digraph {\n  "navi_prime::lending_pool::entry_caller" -> "navi_prime::lending_pool::borrow_with_oracle" [label="dot_call"];\n}\n',
        encoding="utf-8",
    )
    tg_json = tmp_path / "movy_internal_graph.json"
    tg_json.write_text(
        json.dumps({
            "graph": {
                "nodes": ["Function(navi_prime::lending_pool::borrow_with_oracle)", "Type(Pool<SUI>)"],
                "edges": [[0, 1, "MutableReference"]],
            }
        }),
        encoding="utf-8",
    )
    tt_json = tmp_path / "treetrace_navi.json"
    tt_json.write_text(
        json.dumps({
            "target": "navi_prime",
            "function": "navi_prime::lending_pool::borrow_with_oracle",
            "branches": [
                {"function": "navi_prime::lending_pool::borrow_with_oracle", "branch_pc": 12, "taken": True},
                {"function": "navi_prime::lending_pool::borrow_with_oracle", "branch_pc": 24, "taken": False, "abort_code": 1002},
            ],
        }),
        encoding="utf-8",
    )

    cpg_db = tmp_path / "kuzu_cpg.db"
    with KuzuCpgEngine(db_path=str(cpg_db), max_db_size_mb=128) as eng:
        res1 = eng.populate_ast_cfg_cpg_from_sources(
            [pkg_dir],
            movy_analysis_json=[cg_dot, tg_json],
            treetrace_json=tt_json,
        )
        assert res1["files_parsed"] == 1
        assert res1["rel_edges_written"] > 0
        assert res1["persisted_rel_edges_total"] > 0
        assert res1["ast_child_edges"] > 0
        assert res1["cfg_next_edges"] > 0
        assert res1["data_dep_edges"] > 0
        assert res1["calls_cpg_edges"] > 0
        assert res1["taint_reaches_edges"] > 0
        assert res1["persisted_node_counts"]["CpgNode"] >= 5
        assert res1["persisted_node_counts"]["AstNode"] >= 10
        assert res1["persisted_node_counts"]["CfgBlock"] >= 8
        assert res1["persisted_node_counts"]["TaintFlow"] >= 2
        for rel_name in ("AST_CHILD", "CFG_NEXT", "DATA_DEP", "CALLS_CPG", "TAINT_REACHES"):
            assert res1["persisted_rel_counts"][rel_name] > 0, f"Expected >0 edges in {rel_name}"

        # Verify Hot Potato struct & CFG control blocks (if/else, while, loop, assert!, abort)
        hp_rows, _ = eng.query("MATCH (n:CpgNode) WHERE n.node_type = 'TYPE_HOT_POTATO' RETURN n.function_name")
        assert any(r[0] == "FlashReceipt" for r in hp_rows)
        cfg_rows, _ = eng.query("MATCH (b:CfgBlock) RETURN DISTINCT b.block_kind")
        cfg_kinds = {r[0] for r in cfg_rows}
        assert {"ENTRY", "IF_COND", "IF_THEN", "ELSE_BRANCH", "WHILE_HEADER", "LOOP_HEADER", "ASSERT_CHECK", "ABORT_EXIT", "TREETRACE_BRANCH", "EXIT"}.issubset(cfg_kinds)

        # Idempotency check: second invocation must not duplicate any node or relationship
        res2 = eng.populate_ast_cfg_cpg_from_sources(
            [pkg_dir],
            movy_analysis_json=[cg_dot, tg_json],
            treetrace_json=tt_json,
        )
        assert res2["rel_edges_written"] > 0
        assert res2["persisted_node_counts"] == res1["persisted_node_counts"]
        assert res2["persisted_rel_counts"] == res1["persisted_rel_counts"]

    probe = inspect_kuzu_db_schema_and_counts(cpg_db)
    assert probe["status"] == "read_only_verified"
    assert probe["total_rel_edges"] > 0
    assert probe["counts"]["CpgNode"] >= 5
    assert probe["counts"]["AstNode"] >= 10
    assert probe["counts"]["CfgBlock"] >= 8


def test_kuzu_cpg_uses_tree_sitter_when_grammar_available(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When tree_sitter + tree_sitter_move are available, parser_backend='tree_sitter_move' and TS AST nodes are emitted."""
    import edge_memory.kuzu_cpg_engine as kce

    pkg_dir = tmp_path / "ts_pkg"
    (pkg_dir / "sources").mkdir(parents=True)
    (pkg_dir / "sources" / "vault.move").write_text(
        "module demo::vault { public fun deposit(x: u64): u64 { let y = x + 1; y } }\n",
        encoding="utf-8",
    )

    class _FakeTsNode:
        def __init__(self, ntype: str, start_b: int, end_b: int, row: int, children=None):
            self.type = ntype
            self.start_byte = start_b
            self.end_byte = end_b
            self.start_point = (row, 0)
            self.is_named = True
            self.children = children or []

    class _FakeParser:
        def parse(self, src_bytes: bytes):
            child = _FakeTsNode("function_definition", 20, len(src_bytes) - 2, 0)
            root = _FakeTsNode("source_file", 0, len(src_bytes), 0, [child])
            return SimpleNamespace(root_node=root)

    monkeypatch.setattr(kce, "_try_init_tree_sitter_move", lambda: _FakeParser())

    cpg_db = tmp_path / "ts_cpg.db"
    with KuzuCpgEngine(db_path=str(cpg_db), max_db_size_mb=128) as eng:
        res = eng.populate_ast_cfg_cpg_from_sources([pkg_dir])
        assert res["parser_backend"] == "tree_sitter_move"
        ts_rows, _ = eng.query("MATCH (a:AstNode) WHERE a.ast_kind STARTS WITH 'ts:' RETURN a.ast_kind")
        assert any(r[0] == "ts:function_definition" for r in ts_rows)


def test_storage_router_ingest_movy_sqlite_to_kuzu_real_persistence(tmp_path: Path) -> None:
    """F-04: StorageRouter::ingest_movy_sqlite_to_kuzu no longer returns static False; embedded Python persists SQLite into Kùzu & IPC."""
    sr_path = REPO_ROOT / "rust_controller" / "src" / "storage_router" / "mod.rs"
    sr_text = sr_path.read_text(encoding="utf-8")

    fn_idx = sr_text.index("pub fn ingest_movy_sqlite_to_kuzu(")
    fn_block = sr_text[fn_idx : sr_text.index("pub fn record_sophia_episode_cli(", fn_idx)]
    assert '"kuzu_write_performed": False' not in fn_block.split("except Exception", 1)[0]
    assert "delegated_to_l2_engine" not in fn_block
    assert "KuzuCpgEngine" in fn_block
    assert "ingest_movy_repo_graph" in fn_block
    assert "populate_ast_cfg_cpg_from_sources" in fn_block

    m = re.search(r'let py_code = (?:format_python_with_sqlite_wal\(\s*)?r#"(.*?)"#', fn_block, flags=re.DOTALL)
    assert m is not None, "Could not extract embedded Python block from ingest_movy_sqlite_to_kuzu"
    py_code = m.group(1)
    if "_shadow_sqlite_connect" in py_code:
        py_code = "import sqlite3 as _s\ndef _shadow_sqlite_connect(p, **kw): return _s.connect(p, **kw)\n" + py_code

    sqlite_path = tmp_path / "movy_repo_info.sqlite3"
    conn = sqlite3.connect(str(sqlite_path))
    conn.executescript(
        """
        CREATE TABLE contract (id INTEGER PRIMARY KEY, name TEXT, relative_file_path TEXT);
        CREATE TABLE function (id INTEGER PRIMARY KEY, name TEXT, args TEXT, relative_file_path TEXT);
        CREATE TABLE function_call (lhs_id INTEGER, rhs_id INTEGER, description TEXT);
        CREATE TABLE move_struct (id INTEGER PRIMARY KEY, contract_id INTEGER, name TEXT, generic_params TEXT, fields TEXT);
        INSERT INTO contract VALUES (1, 'lending', 'sources/lending.move');
        INSERT INTO function VALUES (1, 'lending::liquidate', 'pool: &mut Pool, clock: &Clock', 'sources/lending.move');
        INSERT INTO function VALUES (2, 'oracle::get_price', 'clock: &Clock', 'sources/oracle.move');
        INSERT INTO function_call VALUES (1, 2, 'oracle_price_lookup');
        INSERT INTO move_struct VALUES (1, 1, 'Pool', 'T', 'id: UID, debt: u64');
        """
    )
    conn.commit()
    conn.close()

    kuzu_db = tmp_path / "memory" / "kuzu_db"
    kuzu_cpg_db = tmp_path / "memory" / "kuzu_cpg.db"
    ipc_dir = tmp_path / "shadow_ipc"

    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            py_code,
            str(sqlite_path),
            "deadbeef" * 8,
            str(kuzu_db),
            str(kuzu_cpg_db),
            str(ipc_dir),
            str(REPO_ROOT),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"stderr={proc.stderr}\nstdout={proc.stdout}"
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    assert payload["kuzu_write_performed"] is True
    assert payload["status"] == "kuzu_ingested"
    assert payload["nodes_ingested"] > 0
    assert payload["edges_ingested"] > 0
    assert payload["oracles_extracted"] == 2
    assert (ipc_dir / "movy_repo_ingest_latest.json").is_file()

    l1_probe = inspect_kuzu_db_schema_and_counts(kuzu_db)
    assert l1_probe["status"] == "read_only_verified"
    assert l1_probe["counts"]["FunctionNode"] >= 2

    cpg_probe = inspect_kuzu_db_schema_and_counts(kuzu_cpg_db)
    assert cpg_probe["status"] == "read_only_verified"
    assert cpg_probe["counts"]["CpgNode"] >= 2
    assert cpg_probe["total_rel_edges"] > 0


def test_vm_execution_bridge_wires_all_10_movy_v004_subcommands() -> None:
    """Verify all 10 Movy v0.0.4 subcommands and missing wrapper/CLI builders in vm_execution_bridge.rs."""
    bridge_path = REPO_ROOT / "rust_controller" / "src" / "vm_execution_bridge.rs"
    src = bridge_path.read_text(encoding="utf-8")

    required_subcommand_tokens = [
        '["sui", "trace-tx"]',
        '["sui", "fuzz"]',
        '["sui", "fuzz-one"]',
        '["sui", "test"]',
        '["sui", "build-deploy"]',
        '["sui", "replay-seed"]',
        '["sui", "static-analysis"]',
        '["analysis", "export-repo-info"]',
        '["analysis", "call-graph"]',
        '["analysis", "type-graph"]',
    ]
    for tok in required_subcommand_tokens:
        assert tok in src, f"Missing MovySubcommand token mapping: {tok}"

    required_fns = [
        "pub fn build_movy_graph_analysis_args(",
        "pub async fn run_movy_graph_analysis(",
        "pub fn build_movy_trace_tx_args(",
        "pub async fn run_movy_trace_tx(",
        "pub fn build_movy_build_deploy_args(",
        "pub async fn run_movy_build_deploy(",
        "pub fn build_movy_cmd_args(",
        "pub fn build_movy_replay_seed_args(",
        "pub fn build_movy_static_analysis_args(",
        "pub fn build_movy_analysis_export_repo_info_args(",
        "pub async fn run_movy_fuzzer_with_context(",
        "pub async fn run_movy_fuzz_one_trace(",
        "pub async fn run_movy_sui_test(",
        "pub async fn replay_smt_seed_with_movy_full(",
        "pub async fn run_movy_static_analysis(",
        "pub async fn run_movy_analysis_export_repo_info(",
        "pub async fn run_movy_analysis_call_graph(",
        "pub async fn run_movy_analysis_type_graph(",
        "fn test_all_10_movy_subcommands_builders_and_guardrails()",
    ]
    for fn_sig in required_fns:
        assert fn_sig in src, f"Missing required Movy CLI wrapper/test in vm_execution_bridge.rs: {fn_sig}"
