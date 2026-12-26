"""Regression tests for Kùzu lock/schema unification, Move AST parser, Orchestrator, ADK/MCP, BQ binding, and KS1-KS5 starters."""

from __future__ import annotations

import importlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))


# ---------------------------------------------------------------------------
# 1. Kùzu Lock Order, Deterministic Close, Tuple+Dict Skry Edges, Multi-DB
# ---------------------------------------------------------------------------


def test_kuzu_writer_lock_acquired_before_rw_database_open_and_fail_closed_ro(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import edge_memory.kuzu_cpg_engine as kce

    events: list[str] = []
    db_path = tmp_path / "memory" / "kuzu_db"

    orig_lock = kce.acquire_edge_writer_lock

    class _LockProxy:
        def __init__(self, cm):
            self._cm = cm

        def __enter__(self):
            events.append("lock_enter")
            return self._cm.__enter__()

        def __exit__(self, *args):
            events.append("lock_exit")
            return self._cm.__exit__(*args)

    monkeypatch.setattr(kce, "acquire_edge_writer_lock", lambda p, **kw: _LockProxy(orig_lock(p, **kw)))

    def _fake_db(path, buffer_pool_size=0, read_only=False):
        events.append(f"db_open:ro={read_only}")
        if read_only:
            raise RuntimeError("simulated read-only lock failure")
        return SimpleNamespace(close=lambda: events.append("db_close"))

    monkeypatch.setattr(
        kce,
        "kuzu",
        SimpleNamespace(
            Database=_fake_db,
            Connection=lambda _db: SimpleNamespace(
                execute=lambda *a, **kw: SimpleNamespace(has_next=lambda: False, close=lambda: None),
                close=lambda: events.append("conn_close"),
            ),
        ),
    )
    monkeypatch.setattr(kce.KuzuCpgEngine, "init_schema", lambda self: events.append("init_schema"))

    eng = kce.KuzuCpgEngine(db_path=str(db_path), reset_existing=False, read_only=False)
    assert events[:3] == ["lock_enter", "db_open:ro=False", "init_schema"]
    eng.close()
    assert "conn_close" in events
    assert "db_close" in events
    assert events[-1] == "lock_exit"

    # Fail-closed when read_only=True fails (no silent fallback to RW mode)
    db_path.mkdir(parents=True, exist_ok=True)
    with pytest.raises(RuntimeError, match="fail-closed"):
        kce.KuzuCpgEngine(db_path=str(db_path), reset_existing=False, read_only=True)

    # main_cli(--query) must ALSO fail closed and NEVER fall back to read_only=False
    events.clear()
    monkeypatch.setattr("sys.argv", ["kuzu_cpg_engine.py", "--db-path", str(db_path), "--query", "MATCH (n) RETURN count(n)"])
    with pytest.raises(RuntimeError, match="fail-closed"):
        kce.main_cli()
    assert "db_open:ro=False" not in events, f"main_cli --query illegally fell back to RW: {events}"


def test_kuzu_tuple_and_dict_skry_edges_and_w1_to_w10_seeds(tmp_path: Path) -> None:
    if importlib.util.find_spec("kuzu") is None:
        pytest.skip("kuzu Python binding not installed")
    from edge_memory.kuzu_cpg_engine import (
        KuzuCpgEngine,
        inspect_kuzu_db_schema_and_counts,
        resolve_kuzu_db_targets,
    )

    db_dir = tmp_path / "memory" / "kuzu_db"
    catalog = REPO_ROOT / "data" / "knowledge_stores" / "dokuwissen" / "advanced_domain_catalog.json"

    with KuzuCpgEngine(db_path=str(db_dir), max_db_size_mb=128) as eng:
        seed_stats = eng.populate_seed_data(
            domain_catalog_path=str(catalog) if catalog.is_file() else None,
            triplets_data=[
                {
                    "mission_id": "MISSION-RANK1-E1-F2-F1",
                    "tier": "Tier_1_Same_Channel",
                    "channel": "Zeit",
                    "producer": "E1",
                    "propagator": "F2",
                    "monetizer": "F1",
                    "bounty_score": 0.968,
                    "oracle_rule": "oracle_lag <= 15000",
                }
            ],
        )
        assert seed_stats["protocols"] == 17
        assert seed_stats["missions"] == 1

        mixed_skry = [
            ("FN-fn_tuple_feed", "READS_FEED", "0x2::clock::Clock"),
            ("FN-fn_tuple_write", "WRITES_SHARED", "SharedObjectState"),
            ("FN-fn_tuple_cap", "TAKES_CAP", "AdminCap"),
            ("FN-fn_tuple_sender", "CHECKS_SENDER", "TxSender"),
            ("FN-fn_tuple_guard", "GUARDS", "ConditionAssert"),
            ("PROTO-TUPLE-V2", "UPGRADED_FROM", "PROTO-TUPLE-V1"),
            ("PROTO-NAVI", "UPGRADED_FROM", "PROTO-TUPLE-V2"),
            ("EXEC-TUPLE-1", "PINNED_TO", "PROTO-TUPLE-V2"),
            ("EXEC-TUPLE-2", "PINNED_TO", "PROTO-NAVI"),
            ("OBJ-TUPLE-OUTER", "WRAPS_OBJECT", "OBJ-TUPLE-INNER"),
            {"src": "FN-fn_dict_src", "rel": "WRITES_SHARED", "dst": "OBJ-DICT-DST"},
            {"from": "FN-fn_dict_from", "rel": "READS_FEED", "to": "OBJ-DICT-FEED"},
        ]
        real_calls = [
            ("FN-entry_router", "FN-fn_tuple_write", "router_shared_mutation"),
        ]
        ing = eng.ingest_movy_repo_graph(calls=real_calls, skry_edges=mixed_skry)
        assert ing["skry_reads_feed"] >= 2
        assert ing["skry_writes_shared"] >= 2
        assert ing["skry_takes_cap"] >= 1
        assert ing["skry_checks_sender"] >= 1
        assert ing["skry_guards"] >= 1
        assert ing["skry_upgraded_from"] >= 2
        assert ing["skry_pinned_to"] >= 2
        assert ing["skry_wraps_object"] >= 1

        w_res = eng.run_w1_to_w10_multihop_queries(iterations=1)
        assert w_res["status"] == "OK"
        assert w_res["queries"]["W1"]["row_count"] >= 1
        assert w_res["queries"]["W4"]["row_count"] >= 1
        assert w_res["queries"]["W5"]["row_count"] >= 1

    # After __exit__ / close(), lock file is cleaned up and RO inspection works cleanly
    assert not (db_dir.parent / "edge_recovery.writer.lock").exists()
    probe = inspect_kuzu_db_schema_and_counts(db_dir)
    assert probe["status"] == "read_only_verified"
    assert probe["counts"]["ProtocolNode"] == 19  # 17 canonical (PROTOCOLS_17) + 2 tuple UPGRADED_FROM nodes
    assert probe["counts"]["MissionTripletNode"] == 1
    assert probe["counts"]["FunctionNode"] >= 5

    targets = resolve_kuzu_db_targets(tmp_path)
    assert set(targets.keys()) == {"kuzu_db", "kuzu_cpg.db", "kuzu_l2_db"}


# ---------------------------------------------------------------------------
# 2. MoveAstParser Move-2024 Tuples/Refs & KuzuL2Graph Logging/Close
# ---------------------------------------------------------------------------


def test_move_ast_parser_move2024_tuple_and_ref_returns_and_l2_close(tmp_path: Path, capsys) -> None:
    from scripts.shadow_movy_l0_l9_engine import KuzuL2Graph, MoveAstParser

    move_file = tmp_path / "clmm_pool.move"
    move_file.write_text(
        """
module cetus::clmm_pool {
    public struct Pool<phantom A, phantom B> has key {
        id: UID,
        balance_a: u64,
    }

    public fun swap_with_tuple<A, B>(
        pool: &mut Pool<A, B>,
        clock: &Clock,
        amount: u64,
    ): (u64, u64) {
        let _ts = clock::timestamp_ms(clock);
        (amount, amount / 2)
    }

    public(package) fun borrow_pool_ref<A, B>(pool: &mut Pool<A, B>): &mut Pool<A, B> {
        pool
    }
}
""",
        encoding="utf-8",
    )
    structs, funcs = MoveAstParser.parse_file(str(move_file), "cetus_clmm")
    assert "Pool" in structs
    by_name = {f.name: f for f in funcs}
    assert "swap_with_tuple" in by_name
    assert by_name["swap_with_tuple"].return_type == "(u64, u64)"
    assert any(p[0] == "pool" and "&mut Pool<A, B>" in p[1] for p in by_name["swap_with_tuple"].params)
    assert any("Pool" in ws for ws in by_name["swap_with_tuple"].writes_shared)
    assert "borrow_pool_ref" in by_name
    assert by_name["borrow_pool_ref"].return_type == "&mut Pool<A, B>"

    if importlib.util.find_spec("kuzu") is not None:
        l2_dir = tmp_path / "movy_engine" / "kuzu_l2_db"
        g = KuzuL2Graph(db_path=str(l2_dir))
        assert g.ensure_open(read_only=False) is True
        g.close()
        assert g.conn is None and g.db is None and g.is_ready is False
        assert not (l2_dir.parent / "edge_recovery.writer.lock").exists()

        # Simulate write error in populate() -> must log cleanly instead of silent pass
        g_err = KuzuL2Graph(db_path=str(tmp_path / "err_l2"))
        g_err.is_ready = True
        g_err.conn = SimpleNamespace(execute=Mock(side_effect=RuntimeError("boom_cypher")))
        g_err.populate([])
        captured = capsys.readouterr()
        assert "Kùzu L2 Populate Warning" in captured.err
        assert len(g_err.last_populate_errors) >= 1
        g_err.conn = None
        g_err.is_ready = False


# ---------------------------------------------------------------------------
# 3. Orchestrator: sys.executable, Zero MoveFunction, RO->RW Clean, Seeds/Skry
# ---------------------------------------------------------------------------


def test_orchestrator_uses_sys_executable_and_schema_valid_kuzu_sync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import scripts.movy_dual_solver_sync_orchestrator as orch

    racer = tmp_path / "real_dual_solver_smt_racer.py"
    racer.write_text("print('ok')\n", encoding="utf-8")
    monkeypatch.setattr(orch, "SOLVER_RACER_PY", str(racer))
    monkeypatch.setattr(orch, "IS_VM", False)
    monkeypatch.setattr(orch, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(orch, "TARGET_COMMANDS", {})

    popen_calls = []

    def _fake_popen(argv, **kwargs):
        popen_calls.append(argv)
        return SimpleNamespace(pid=4242)

    with monkeypatch.context() as mp:
        mp.setattr(orch.subprocess, "check_output", Mock(return_value="PID USER %CPU %MEM ELAPSED ARGS\n"))
        mp.setattr(orch.subprocess, "Popen", _fake_popen)
        mp.setattr(orch.os, "setpgrp", lambda: None, raising=False)
        proc_info = orch.check_and_monitor_processes()

    assert proc_info["real_dual_solver_smt_racer"]["status"] == "RESTARTED"
    assert popen_calls[0][0] == sys.executable

    if importlib.util.find_spec("kuzu") is None:
        return

    # Build a small SQLite unified graph and sync into isolated Kùzu DB
    sqlite_path = tmp_path / "shadow_unified_graph.sqlite3"
    sq = sqlite3.connect(str(sqlite_path))
    sq.executescript(
        """
        CREATE TABLE contract (id INTEGER PRIMARY KEY, name TEXT, relative_file_path TEXT);
        CREATE TABLE function (id INTEGER PRIMARY KEY, name TEXT, args TEXT, relative_file_path TEXT);
        CREATE TABLE function_call (lhs_id INTEGER, rhs_id INTEGER);
        CREATE TABLE move_struct (id INTEGER PRIMARY KEY, contract_id INTEGER, name TEXT, generic_params TEXT, fields TEXT);
        CREATE TABLE contract_functions (contract_id INTEGER, function_id INTEGER);
        INSERT INTO contract VALUES (1, 'pool', 'sources/pool.move');
        INSERT INTO function VALUES (1, 'pool::flash_swap', 'pool: &mut Pool, clock: &Clock, cap: &AdminCap', 'sources/pool.move');
        INSERT INTO function VALUES (2, 'pool::checked_shlw', 'n: u256', 'sources/pool.move');
        INSERT INTO function_call VALUES (1, 2);
        INSERT INTO move_struct VALUES (1, 1, 'Pool', 'A,B', 'id: UID, reserve: u64');
        INSERT INTO contract_functions VALUES (1, 1);
        """
    )
    sq.commit()
    sq.close()

    kuzu_dir = tmp_path / "memory" / "kuzu_db"
    monkeypatch.setattr(orch, "SHADOW_UNIFIED_SQLITE", str(sqlite_path))
    monkeypatch.setattr(orch, "KUZU_DIR", str(kuzu_dir))
    monkeypatch.setattr(orch, "NEO4J_URI", "bolt://127.0.0.1:1")  # offline immediately
    monkeypatch.setenv("SHADOW_ENABLE_LEGACY_KUZU_WRITES", "1")

    res = orch.sync_movy_graphs_to_neo4j_and_kuzu()
    assert res["kuzu_synced"] is True
    assert res["contracts"] == 1
    assert res["functions"] == 2
    assert res["kuzu_stats"]["seed_info"]["seed_populated"] is True
    assert res["kuzu_stats"]["skry_edges"] >= 3
    assert not (kuzu_dir.parent / "edge_recovery.writer.lock").exists()

    # Subsequent probe + forwarding must not raise MoveFunction errors or leave RO lock conflicts
    probe = orch._probe_kuzu_readonly_counts(str(kuzu_dir))
    assert probe["mode"] == "read_only_verified"
    assert probe["counts"]["FunctionNode"] >= 2
    assert "probe_note" not in str(probe)

    move_pkg = tmp_path / "move_pkg"
    move_pkg.mkdir()
    (move_pkg / "sample.move").write_text(
        "module demo::vault { public fun run(v: &mut Vault, ctx: &TxContext) { assert!(tx_context::sender(ctx) != @0x0, 1); } }",
        encoding="utf-8",
    )
    fw = orch.forward_movy_candidates_to_orthogonal_frameworks(str(move_pkg))
    assert fw["skry_datalog"]["edges_derived"] >= 3
    assert fw["skry_datalog"]["kuzu_ingest"]["skry_edges"] >= 3


# ---------------------------------------------------------------------------
# 4. Framework Matrix Flags, ADK Live Dispatch, MCP & Analyze BQ Binding
# ---------------------------------------------------------------------------


def test_framework_matrix_flags_and_adk_live_vs_isolated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sui_audit_workflow.adk_canonical_pipeline import AgentParameters, ExecutorAgent
    from sui_audit_workflow.framework_execution_matrix import (
        FRAMEWORK_EXECUTION_MATRIX,
        build_nonlinear_verification_plan,
    )

    assert FRAMEWORK_EXECUTION_MATRIX["revela_decompiler"].default_cli_flags == ["--bytecode-file"]
    movy_flags = FRAMEWORK_EXECUTION_MATRIX["movy_sovereign_core"].default_cli_flags
    assert "--max-depth" not in movy_flags
    assert "--package-id" not in movy_flags

    plan = build_nonlinear_verification_plan("NAVI_Prime")
    revela_cmd = plan["nonlinear_stages"][0]["command"]
    movy_cmd = plan["nonlinear_stages"][2]["command"]
    assert revela_cmd.startswith("revela --bytecode-file ")
    assert "--disassemble" not in revela_cmd and "--package " not in revela_cmd
    assert movy_cmd.startswith("movy sui fuzz ")
    assert "--onchains " in movy_cmd and "--objects " in movy_cmd
    assert "--package-id" not in movy_cmd and "--max-depth" not in movy_cmd

    executor = ExecutorAgent(AgentParameters("ExecutorAgent", ["movy_sui_fuzz"]))
    mod_info = {"protocol": "NAVI_Prime", "module_name": "lending", "package_id": "0x834a"}

    # Isolated/offline fast path remains deterministic
    res_iso = executor.run_movy_concolic(mod_info, max_eval_scan=20, isolated_data_dir=tmp_path)
    assert res_iso["execution_mode"] == "offline_isolated"
    assert res_iso["live_dispatch"]["status"] == "SkippedOfflineOrIsolated"

    # Live mode without movy binary fails closed with honest ToolUnavailable
    monkeypatch.setattr(executor.runner, "inspect_all_frameworks", lambda: {"movy": {"binary_available": False, "binary_path": None}})
    monkeypatch.setattr("sui_audit_workflow.adk_canonical_pipeline.shutil.which", lambda _name: None)
    res_missing = executor.run_movy_concolic(mod_info, max_eval_scan=20, execute_live_commands=True)
    assert res_missing["execution_mode"] == "live_native"
    assert res_missing["live_dispatch"]["status"] == "ToolUnavailable"
    assert res_missing["potential_anomaly_detected"] is False

    # Live mode with movy binary & package_path dispatches subprocess cleanly
    pkg_dir = tmp_path / "pkg"
    pkg_dir.mkdir()
    fake_movy = tmp_path / "movy"
    fake_movy.write_text("", encoding="utf-8")
    monkeypatch.setattr(executor.runner, "inspect_all_frameworks", lambda: {"movy": {"binary_available": True, "binary_path": str(fake_movy)}})
    monkeypatch.setattr(
        "sui_audit_workflow.adk_canonical_pipeline.subprocess.run",
        lambda cmd, **kw: SimpleNamespace(returncode=0, stdout="static ok", stderr=""),
    )
    res_live = executor.run_movy_concolic(
        {**mod_info, "package_path": str(pkg_dir)},
        max_eval_scan=20,
        execute_live_commands=True,
    )
    assert res_live["live_dispatch"]["status"] == "ExecutedNative"
    assert res_live["live_dispatch"]["executed"] is True
    assert res_live["potential_anomaly_detected"] is True


def test_mcp_and_analyze_bigquery_explicit_project_binding_and_cwd_safety(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import scripts.analyze_bigquery_funnel as funnel
    import sui_audit_workflow.mcp_server as mcp_mod

    # These resolvers bind the active runtime project, not historical storage buckets/datasets.
    assert mcp_mod.resolve_project_id_from_gcp_targets() == "cs-poc-ztew0bop6s0tpsplajemt7d"
    assert funnel.resolve_project_id_from_gcp_targets() == "cs-poc-ztew0bop6s0tpsplajemt7d"

    # Importing mcp_server from another CWD (even with unreadable/missing .env) must not crash
    proc = subprocess.run(
        [
            sys.executable,
            "-W",
            "error",
            "-c",
            (
                f"import sys; sys.path.insert(0, {str(REPO_ROOT / 'src')!r}); "
                "from sui_audit_workflow import mcp_server; "
                "print(mcp_server.resolve_project_id_from_gcp_targets())"
            ),
        ],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode == 0, proc.stderr
    assert "cs-poc-ztew0bop6s0tpsplajemt7d" in proc.stdout

    # Wrong ADC project must return structured diagnostic error without bare Client() crash
    import google.auth
    import sui_audit_workflow.gcp_cloud_bridge as gcb

    monkeypatch.setattr(gcb, "resolve_gcp_access_token", lambda *a, **kw: "")
    monkeypatch.setattr(funnel, "resolve_gcp_access_token", lambda *a, **kw: "")
    monkeypatch.setattr(
        google.auth,
        "default",
        lambda: (SimpleNamespace(quota_project_id="wrong-project-999", service_account_email="wrong@example.com"), "wrong-project-999"),
    )

    mcp_res = mcp_mod.query_bigquery_nonlinear_graph_and_ai(query_type="iso_gql_attack_chain", limit=1)
    assert mcp_res["status"] == "query_failed"
    assert mcp_res["expected_project"] == "cs-poc-ztew0bop6s0tpsplajemt7d"
    assert mcp_res["detected_project"] == "wrong-project-999"

    client, diag = funnel.create_bigquery_client()
    assert client is None
    assert diag["status"] == "credential_project_mismatch"
    assert diag["expected_project"] == "cs-poc-ztew0bop6s0tpsplajemt7d"
    assert diag["detected_project"] == "wrong-project-999"


# ---------------------------------------------------------------------------
# 5. Knowledge Starters, Quarantine Guard & KS1-KS5 Gate Preservation
# ---------------------------------------------------------------------------


def test_starters_quarantine_and_ks1_to_ks5_pending_gate(tmp_path: Path) -> None:
    import cloud_platform.vuln_intelligence_lake_ingest as lake
    import scripts.generate_all_56_findings_catalog as cat56
    import scripts.hooks.inject_cognitive_state as hook_py
    import scripts.inject_kuzu_neo4j_smt_seeds_into_movy_corpus as seed_inj
    from edge_memory.jetson_shadow_daemon import JetsonShadowDaemon
    from sui_audit_workflow.gcp_cloud_bridge import ThreeLayerMemoryAndSearchBridge
    from sui_audit_workflow.knowledge_store import load_approved_records

    assert lake.PROJECT_ID == "shadow-511912"

    bridge_default = ThreeLayerMemoryAndSearchBridge()
    assert bridge_default.gcp_project_primary == "cs-poc-ztew0bop6s0tpsplajemt7d"
    assert bridge_default.code_assist_config.enabled_projects == ("cs-poc-ztew0bop6s0tpsplajemt7d",)

    bridge_explicit = ThreeLayerMemoryAndSearchBridge(
        gcp_project_primary="shadow-9cd16",
        gcp_project_secondary="shadow-511912",
    )
    assert bridge_explicit.gcp_project_primary == "shadow-9cd16"
    assert "shadow-9cd16" in bridge_explicit.code_assist_config.enabled_projects

    with JetsonShadowDaemon(base_dir=str(tmp_path / "jetson")) as daemon:
        assert daemon.gcp_project_id == "shadow-511912"
        assert all("192.168.178." not in h for h in daemon.neo4j_candidates)

    with pytest.raises(cat56.QuarantinedLegacyArtifactError, match="Rule 9"):
        cat56.generate_catalog()
    assert cat56.main([]) == 2

    # KS1-KS5 read-only hook & seed injector report all 5 stores while preserving pending gate
    assert hook_py.main() == 0
    hook_status = hook_py.inspect_knowledge_stores_status(REPO_ROOT)
    assert hook_status["all_5_present"] is True
    assert hook_status["stores"]["verifikationswissen"]["pending_review_records"] == 12
    assert hook_status["stores"]["verifikationswissen"]["approved_records"] == 0

    seed_status = seed_inj.inspect_5_knowledge_stores_read_only(REPO_ROOT)
    assert seed_status["all_5_present"] is True
    assert seed_status["stores"]["verifikationswissen"]["approved_count"] == 0
    assert seed_status["stores"]["verifikationswissen"]["blocked_pending_count"] == 13

    approved, blocked = load_approved_records(REPO_ROOT / "data" / "knowledge_stores" / "verifikationswissen")
    assert approved == []
    assert len(blocked) == 13
    assert sum("human/cloud review is pending" in msg for msg in blocked) == 12


# ---------------------------------------------------------------------------
# 6. Azure-First Path Resolution, SHM Self-Heal & 6-Engine Parity Contracts
# ---------------------------------------------------------------------------


def test_resolve_kuzu_db_targets_azure_first_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from edge_memory.kuzu_cpg_engine import resolve_kuzu_db_targets

    az_root = tmp_path / "srv_shadow_prod"
    (az_root / "data" / "memory").mkdir(parents=True)
    monkeypatch.setenv("SHADOW_DATA_ROOT", str(az_root))

    resolved = resolve_kuzu_db_targets()
    assert resolved["kuzu_db"] == az_root / "data" / "memory" / "kuzu_db"
    assert resolved["kuzu_cpg.db"] == az_root / "data" / "memory" / "kuzu_cpg.db"
    assert resolved["kuzu_l2_db"] == az_root / "data" / "memory" / "kuzu_l2_db"

    explicit = tmp_path / "explicit_base"
    explicit.mkdir()
    explicit_res = resolve_kuzu_db_targets(explicit)
    assert explicit_res["kuzu_db"] == explicit / "kuzu_db"


def test_publish_kuzu_shm_index_rust_contract_and_self_heal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import json
    from edge_memory.sync_unified_multi_graph import (
        CANONICAL_W1_TO_W10_KEYS,
        heal_shm_from_memory_mirror,
        publish_kuzu_shm_fresh_index_and_status,
    )

    mem_dir = tmp_path / "mem"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(ipc_dir))

    nodes = [{"node_id": "n1", "protocol_name": "cetus_clmm", "module_name": "pool", "function_name": "swap"}]
    edges = [{"edge_id": "e1", "source_id": "n1", "target_id": "n1", "edge_type": "READS_FEED"}]
    patterns = [{"pattern_id": "W3_ORACLE_BOUNDARY", "entry_protocol": "cetus_clmm"}]

    res = publish_kuzu_shm_fresh_index_and_status(mem_dir, nodes, edges, patterns)
    assert res["indexed_targets"] >= 1
    assert set(res["w1_w10_counts"].keys()) == set(CANONICAL_W1_TO_W10_KEYS)

    # Verify Rust KuzuHintCache structural contract in BOTH ipc_dir and persistent mem_dir
    for root in (ipc_dir, mem_dir):
        idx = json.loads((root / "kuzu_l2_w1_w10_index.json").read_text(encoding="utf-8"))
        st = json.loads((root / "movy_l0_l9_status.json").read_text(encoding="utf-8"))
        sm = json.loads((root / "kuzu_l2_summary.json").read_text(encoding="utf-8"))
        assert isinstance(idx["by_target"], dict) and "pool::swap" in idx["by_target"]
        assert isinstance(idx["by_module"], dict) and "pool" in idx["by_module"]
        assert isinstance(idx["entries"], list) and len(idx["entries"]) >= 1
        assert idx["stats"]["index_complete"] is True
        assert idx["stats"]["query_pages_truncated"] == []
        assert idx["corpus_sha256"] == st["corpus_sha256"] == sm["corpus_sha256"]
        assert sm["counts"]["nodes"] == sm["kuzu_nodes"] == 1
        assert set(sm["w1_w10_counts"].keys()) == set(CANONICAL_W1_TO_W10_KEYS)

    # Dual-mirror SBF self-heal after SHM wipe
    sbf_bytes = b"SHADOW_SBF_V1\x00\x00\x00" + b"\xab" * 48
    (mem_dir / "leontief_atlas_priors.sbf").write_bytes(sbf_bytes)
    for f in list(ipc_dir.iterdir()):
        f.unlink()

    heal_res = heal_shm_from_memory_mirror(mem_dir, ipc_dir)
    assert "kuzu_l2_w1_w10_index.json" in heal_res["restored_to_shm"]
    assert "kuzu_l2_summary.json" in heal_res["restored_to_shm"]
    assert "movy_l0_l9_status.json" in heal_res["restored_to_shm"]
    assert "leontief_atlas_priors.sbf" in heal_res["restored_to_shm"]
    assert (ipc_dir / "leontief_atlas_priors.sbf").read_bytes() == sbf_bytes


def test_publish_kuzu_shm_reads_live_kuzu_w1_w10_counts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import json
    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine
    from edge_memory.sync_unified_multi_graph import (
        CANONICAL_W1_TO_W10_KEYS,
        publish_kuzu_shm_fresh_index_and_status,
    )

    mem_dir = tmp_path / "mem"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(ipc_dir))

    with KuzuCpgEngine(db_path=str(mem_dir / "kuzu_db"), reset_existing=True) as eng:
        eng.populate_seed_data()

    res = publish_kuzu_shm_fresh_index_and_status(mem_dir, [], [], [])
    assert res["kuzu_nodes"] > 0
    assert res["kuzu_edges"] > 0
    assert set(res["w1_w10_counts"].keys()) == set(CANONICAL_W1_TO_W10_KEYS)
    sm = json.loads((ipc_dir / "kuzu_l2_summary.json").read_text(encoding="utf-8"))
    assert sm["kuzu_nodes"] == res["kuzu_nodes"]
    assert sm["counts"]["edges"] == res["kuzu_edges"]


def test_sync_arcadedb_store_http_mock_upserts_dual_graph_edges(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import io
    import json
    import urllib.request
    from edge_memory.sync_unified_multi_graph import sync_arcadedb_store

    mem_dir = tmp_path / "mem"
    mem_dir.mkdir()
    monkeypatch.setenv("SHADOW_ARCADEDB_HTTP_URL", "http://127.0.0.1:2480")
    monkeypatch.setenv("SHADOW_ARCADEDB_DB", "shadow_l3_graph")
    monkeypatch.setenv("ARCADEDB_USER", "root")
    monkeypatch.setenv("ARCADEDB_PASSWORD", "test-secret-only-local")

    commands: list[str] = []

    class _FakeResp:
        def __init__(self, body: dict) -> None:
            self._buf = io.BytesIO(json.dumps(body).encode("utf-8"))

        def read(self) -> bytes:
            return self._buf.read()

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

    def _fake_urlopen(req, timeout=4.0):
        raw = req.data.decode("utf-8") if req.data else "{}"
        payload = json.loads(raw)
        cmd = str(payload.get("command", ""))
        commands.append(cmd)
        if "FROM DualGraphEdge WHERE edge_id" in cmd:
            return _FakeResp({"result": [{"c": 0}]})
        if "SELECT count(*) AS c FROM" in cmd:
            return _FakeResp({"result": [{"c": 2}]})
        return _FakeResp({"result": []})

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    nodes = [
        {"node_id": "n1", "protocol_name": "NAVI", "channel": "DualGraph"},
        {"node_id": "n2", "protocol_name": "Cetus", "channel": "DualGraph"},
    ]
    edges = [
        {"edge_id": "edge_n1_n2", "source_id": "n1", "target_id": "n2", "edge_type": "COUPLES", "channel": "DualGraph"}
    ]
    res = sync_arcadedb_store(mem_dir, nodes, edges, [], [])
    assert res["status"] == "ONLINE_HTTP_SYNCED"
    assert res["counts"]["dual_graph_edges"] == 2
    assert any("CREATE EDGE DualGraphEdge FROM" in c for c in commands)


def test_leontief_round_robin_covers_all_17_protocols_and_deprioritizes_stubs() -> None:
    from edge_memory.sync_unified_multi_graph import (
        _classify_function_sink_distance,
        _deduplicate_function_candidates,
    )

    assert _classify_function_sink_distance("migrate", "kuzu_cpg", "HIGH", True) >= 5.0
    assert _classify_function_sink_distance("emit_price_feed_update", "kuzu_cpg", "HIGH", True) >= 5.0
    assert _classify_function_sink_distance("flash_swap", "kuzu_cpg", "HIGH", True) <= 1.0

    # Simulate protocol 0 having 100 functions while protocols 10..16 have 3 functions each
    raw = []
    for i in range(100):
        raw.append({
            "proto_idx": 0,
            "module_fn": f"pool::swap_{i:03d}",
            "severity": "HIGH",
            "connected_to_sink": True,
            "sink_distance_hops": 0.5,
        })
    for pidx in range(10, 17):
        for j in range(3):
            raw.append({
                "proto_idx": pidx,
                "module_fn": f"dex::swap_{j}",
                "severity": "HIGH",
                "connected_to_sink": True,
                "sink_distance_hops": 0.5,
            })

    selected = _deduplicate_function_candidates(raw, set(), max_function_rows=32)
    assert len(selected) == 32
    by_proto: dict[int, int] = {}
    for row in selected:
        by_proto[row["proto_idx"]] = by_proto.get(row["proto_idx"], 0) + 1
    for pidx in range(10, 17):
        assert by_proto.get(pidx, 0) == 3, f"protocol {pidx} was starved: {by_proto}"


def test_phase3_sqlite_wal_pragmas_arrow_w1_w10_and_zero_gcp_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import sqlite3
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc
    from edge_memory.sophia_episodic_memory import SophiaEpisodicMemory
    from edge_memory.sync_unified_multi_graph import (
        _configure_sqlite_wal_connection,
        publish_arrow_ipc_streams_and_telemetry,
        publish_kuzu_shm_fresh_index_and_status,
    )

    # 1. Verify SQLite WAL + synchronous=NORMAL (1) + busy_timeout=5000 + wal_autocheckpoint=0
    db_path = tmp_path / "wal_check.sqlite3"
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    try:
        _configure_sqlite_wal_connection(conn)
        assert conn.execute("PRAGMA journal_mode;").fetchone()[0].lower() == "wal"
        assert int(conn.execute("PRAGMA synchronous;").fetchone()[0]) == 1
        assert int(conn.execute("PRAGMA busy_timeout;").fetchone()[0]) == 5000
        assert int(conn.execute("PRAGMA wal_autocheckpoint;").fetchone()[0]) == 0
    finally:
        conn.close()

    with SophiaEpisodicMemory(db_path=str(tmp_path / "sophia_wal.db")) as sophia:
        sconn = sophia._get_connection()
        try:
            assert sconn.execute("PRAGMA journal_mode;").fetchone()[0].lower() == "wal"
            assert int(sconn.execute("PRAGMA synchronous;").fetchone()[0]) == 1
            assert int(sconn.execute("PRAGMA busy_timeout;").fetchone()[0]) == 5000
            assert int(sconn.execute("PRAGMA wal_autocheckpoint;").fetchone()[0]) == 0
        finally:
            sconn.close()

    # 2. Verify kuzu_l2_w1_w10.arrow contains full W1..W10 schema columns for Rust & Python consumers
    mem_dir = tmp_path / "mem"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(ipc_dir))
    dg_nodes = [{"node_id": "n1", "protocol_name": "flowx_clmm", "module_name": "pool", "function_name": "swap"}]
    dg_edges = [{"edge_id": "e1", "source_id": "n1", "target_id": "n1", "edge_type": "READS_FEED"}]
    patterns = [{
        "pattern_id": "DOM-001",
        "entry_protocol": "kriya_dex",
        "module_name": "spot_dex",
        "function_name": "swap_token_x",
        "move_defect_class": "ARITH-04",
        "title": "Kriya swap rounding",
    }]
    publish_kuzu_shm_fresh_index_and_status(mem_dir, dg_nodes, dg_edges, patterns)
    publish_arrow_ipc_streams_and_telemetry(mem_dir, dg_nodes, dg_edges, patterns, ipc_dir=ipc_dir)

    arrow_path = ipc_dir / "kuzu_l2_w1_w10.arrow"
    assert arrow_path.is_file()
    assert (mem_dir / "kuzu_l2_w1_w10.arrow").is_file()
    with pa.memory_map(str(arrow_path), "r") as src:
        tbl = pa_ipc.open_stream(src).read_all()
    for col in ("target", "module", "protocol", "defect_class", "w_predicate", "pattern_id", "category", "title", "relation_hint"):
        assert col in tbl.column_names, f"Missing Arrow column: {col}"
    assert tbl.num_rows >= 2

    # 3. Verify legacy /mnt/disks/shadow-data paths removed from edge_memory core files
    for rel in (
        "edge_memory/kuzu_cpg_engine.py",
        "edge_memory/sync_unified_multi_graph.py",
        "edge_memory/jetson_shadow_daemon.py",
    ):
        txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "/mnt/disks/shadow-data" not in txt, f"Legacy GCP path still present in {rel}"
