"""PKG-160 P1-A2: real Writer->Reader->Effect graph depth for Ladybug stores.

All stores live strictly under pytest tmp_path (F-28: 0 production DB mutations,
0 resets).  Fixtures are REAL excerpts: Move.lock text from
data/cloud_results_backup/vm_spot/navi_prime_mock_package, the productive
asi_arch_memory.db via a read-only sqlite .backup() into tmp_path, the real
cognee_feedback.json, and a repo-info SQLite snapshot in the exact
knowdit-repo-model-0.6.0 exporter schema.  Bridge calls run as real
subprocesses (pybind11 isolation); the fair writer lock from P1-A is used
end-to-end.  E2=0, E3=0, full_loop_accepted=false.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

import pytest


def _require_working_ladybug_native() -> None:
    """Honest native prerequisite guard (no assertion is weakened or removed).

    LadybugDB loads its bundled native extension per interpreter.  A green,
    reproducible run requires the WORKTREE venv interpreter
    (C:/Users/User/Desktop/Shadow1-openclaw-wt/.venv, Python 3.12, bundled
    _lbug.cp312-win_amd64.pyd) -- e.g.:

        C:/Users/User/Desktop/Shadow1-openclaw-wt/.venv/Scripts/python.exe \
            -m pytest test_pkg160_ladybug_graph_depth.py -q

    No LBUG_C_API_LIB_PATH is needed there.  On an interpreter whose bundled
    _lbug cannot load (e.g. system Python 3.13), the real Database open fails
    with 'Could not find lbug C API shared library'; such runs SKIP here with
    this exact remedy instead of failing confusingly mid-suite.  Alternatively
    set LBUG_C_API_LIB_PATH to a shared lbug library built for that
    interpreter (LBUG_LIB_KIND=shared scripts/download_lbug.sh).
    """
    import tempfile
    from pathlib import Path

    try:
        import ladybug

        probe = Path(tempfile.mkdtemp(prefix="pkg_lbug_probe_")) / "probe.lbug"
        db = ladybug.Database(str(probe))
        db.close()
    except Exception as exc:  # pragma: no cover - environment prerequisite
        pytest.skip(
            "LadybugDB native prerequisite unavailable in this interpreter "
            f"({type(exc).__name__}: {exc}). Reproducible green run: "
            "C:/Users/User/Desktop/Shadow1-openclaw-wt/.venv/Scripts/python.exe "
            "-m pytest test_pkg160_ladybug_graph_depth.py -q (Python 3.12 worktree venv, "
            "bundled _lbug; or set LBUG_C_API_LIB_PATH to a valid lbug shared "
            "library for this interpreter).  NOTE: on such a skip pytest exits "
            "with code 5 (NO_TESTS_RAN) -- the expected, clearly distinguishable "
            "prerequisite signal, never a silent green.",
            allow_module_level=True,
        )


_require_working_ladybug_native()

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_MOVE_LOCK = REPO_ROOT / "data" / "cloud_results_backup" / "vm_spot" / "navi_prime_mock_package" / "Move.lock"
REAL_SOPHIA = REPO_ROOT / "data" / "memory" / "asi_arch_memory.db"
REAL_COGNEE = REPO_ROOT / "data" / "memory" / "cognee_feedback.json"

from edge_memory.ladybug_graph_engine import (
    LadybugGraphEngine,
    UngroundedDepthFactError,
    build_upgrade_entries_from_move_locks,
    parse_move_lock_pinned_packages,
)
from scripts.ops.movy_repo_info_graph_adapter import (
    graph_facts_to_ladybug_movy_projection,
    read_repo_info_graph_facts,
)


@pytest.fixture()
def depth_store(tmp_path: Path):
    engine = LadybugGraphEngine(str(tmp_path / "ladybug_cpg_depth_v1.lbug"), max_num_threads=2)
    try:
        yield engine, tmp_path
    finally:
        engine.close()


def _run_bridge(code: str, timeout: float = 240.0) -> dict:
    env = dict(os.environ)
    env.pop("SHADOW_LADYBUG_CPG_DB_PATH", None)
    env["PYTHONPATH"] = str(REPO_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, "-c", code], env=env, cwd=str(REPO_ROOT),
        capture_output=True, text=True, timeout=timeout,
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _make_repo_info_db(path: Path) -> Path:
    # Exact knowdit-repo-model-0.6.0 exporter fidelity: NOT NULL columns,
    # single-column INTEGER PRIMARY KEY, the declared foreign keys and the
    # indexed columns the read-only adapter validates.
    con = sqlite3.connect(str(path))
    try:
        con.execute("CREATE TABLE contract (id INTEGER PRIMARY KEY, name TEXT NOT NULL, relative_file_path TEXT NOT NULL, start_line INTEGER NOT NULL, start_column INTEGER NOT NULL, end_line INTEGER NOT NULL, end_column INTEGER NOT NULL, content TEXT NOT NULL)")
        con.execute("CREATE TABLE function (id INTEGER PRIMARY KEY, name TEXT NOT NULL, args TEXT NOT NULL, relative_file_path TEXT NOT NULL, start_line INTEGER NOT NULL, start_column INTEGER NOT NULL, end_line INTEGER NOT NULL, end_column INTEGER NOT NULL)")
        con.execute("CREATE TABLE function_call (id INTEGER PRIMARY KEY, lhs_id INTEGER NOT NULL REFERENCES function(id), rhs_id INTEGER NOT NULL REFERENCES function(id))")
        con.execute("CREATE TABLE move_struct (id INTEGER PRIMARY KEY, contract_id INTEGER NOT NULL REFERENCES contract(id), name TEXT NOT NULL, generic_params TEXT NOT NULL, fields TEXT NOT NULL)")
        con.execute("CREATE TABLE contract_functions (id INTEGER PRIMARY KEY, contract_id INTEGER NOT NULL REFERENCES contract(id), function_id INTEGER NOT NULL REFERENCES function(id))")
        con.execute("CREATE INDEX ix_fc_lhs ON function_call(lhs_id)")
        con.execute("CREATE INDEX ix_fc_rhs ON function_call(rhs_id)")
        con.execute("CREATE INDEX ix_ms_contract ON move_struct(contract_id)")
        con.execute("CREATE INDEX ix_cf_contract ON contract_functions(contract_id)")
        con.execute("CREATE INDEX ix_cf_function ON contract_functions(function_id)")
        con.execute("INSERT INTO contract (id, name, relative_file_path, start_line, start_column, end_line, end_column, content) VALUES (1, 'pool', 'sources/pool.move', 1, 1, 40, 1, 'module pkg::pool')")
        con.execute("INSERT INTO function (id, name, args, relative_file_path, start_line, start_column, end_line, end_column) VALUES (10, 'swap', 'u64,u64', 'sources/pool.move', 2, 5, 30, 5)")
        con.execute("INSERT INTO function (id, name, args, relative_file_path, start_line, start_column, end_line, end_column) VALUES (11, 'flash_loan', 'u64', 'sources/pool.move', 32, 5, 38, 5)")
        con.execute("INSERT INTO function_call (id, lhs_id, rhs_id) VALUES (100, 10, 11)")
        con.execute("INSERT INTO move_struct (id, contract_id, name, generic_params, fields) VALUES (7, 1, 'Pool', '[]', '[{\"name\": \"id\", \"type\": \"ID\"}]')")
        con.execute("INSERT INTO contract_functions (id, contract_id, function_id) VALUES (1000, 1, 10)")
        con.execute("INSERT INTO contract_functions (id, contract_id, function_id) VALUES (1001, 1, 11)")
        con.commit()
    finally:
        con.close()
    return path


# ---------------------------------------------------------------------------
# 1. grounded CFG_NEXT / DATA_DEP writer -> reader -> query effect
# ---------------------------------------------------------------------------
def test_cfg_next_data_dep_writer_reader_effect_and_idempotency(depth_store):
    engine, tmp_path = depth_store
    seed = engine.ingest_movy_repo_graph(
        cfg_blocks=[
            {"block_id": "BLK-A", "module_id": "pkg::pool", "function_name": "swap"},
            {"block_id": "BLK-B", "module_id": "pkg::pool", "function_name": "swap"},
        ],
        ast_nodes=[
            {"node_id": "AST-X", "module_id": "pkg::pool", "ast_kind": "identifier", "code_text": "amount"},
            {"node_id": "AST-Y", "module_id": "pkg::pool", "ast_kind": "identifier", "code_text": "out"},
        ],
        source_generation="gen-seed-1",
    )
    assert seed["cfg_blocks_ingested"] == 2 and seed["ast_nodes_ingested"] == 2

    res = engine.ingest_cpg_depth_facts(
        provenance="movescanner",
        source_generation="gen-depth-1",
        source_revision="rev-42",
        scope="pkg::pool",
        cfg_next_edges=[{"src": "BLK-A", "dst": "BLK-B", "branch_kind": "if", "guard_expr": "amount > 0"}],
        data_dep_edges=[{"src": "AST-X", "dst": "AST-Y", "var_name": "amount", "dep_kind": "def-use"}],
    )
    assert res["status"] == "WRITTEN"
    assert res["facts_written"] == 2 and res["facts_rejected_missing_endpoint"] == 0
    assert res["receipt_id"].startswith("DEPTH-")

    state = engine.read_cpg_depth_state()
    assert state["counts"]["cfg_next_edges"] == 1
    assert state["counts"]["data_dep_edges"] == 1
    receipt = [r for r in state["receipts"] if r["fact_kind"] == "CPG_DEPTH"][0]
    assert receipt["provenance"] == "movescanner"
    assert receipt["source_generation"] == "gen-depth-1"
    assert receipt["source_revision"] == "rev-42"
    assert receipt["scope"] == "pkg::pool"

    # Reader -> query effect (the chain a UCB/Leontief consumer would run):
    rows = engine._exec("MATCH (a:CfgBlock)-[r:CFG_NEXT]->(b:CfgBlock) RETURN a.block_id, b.block_id, r.branch_kind")
    assert rows and rows[0][0] == "BLK-A" and rows[0][1] == "BLK-B"

    # Idempotency: IDENTICAL facts again (same merge props) -> same counts,
    # no duplicates.  (Differing merge props are a different fact by contract.)
    engine.ingest_cpg_depth_facts(
        provenance="movescanner",
        source_generation="gen-depth-1",
        cfg_next_edges=[{"src": "BLK-A", "dst": "BLK-B", "branch_kind": "if", "guard_expr": "amount > 0"}],
        data_dep_edges=[{"src": "AST-X", "dst": "AST-Y", "var_name": "amount", "dep_kind": "def-use"}],
    )
    state2 = engine.read_cpg_depth_state()
    assert state2["counts"]["cfg_next_edges"] == 1 and state2["counts"]["data_dep_edges"] == 1


# ---------------------------------------------------------------------------
# 2. fail-closed provenance negatives (tree-sitter may never assert depth/taint)
# ---------------------------------------------------------------------------
def test_ungrounded_provenance_fail_closed(depth_store):
    engine, tmp_path = depth_store
    engine.ingest_movy_repo_graph(
        cfg_blocks=[{"block_id": "BLK-A"}, {"block_id": "BLK-B"}],
        source_generation="gen-seed-1",
    )
    with pytest.raises(UngroundedDepthFactError):
        engine.ingest_cpg_depth_facts(
            provenance="tree-sitter",
            source_generation="gen-bad-1",
            cfg_next_edges=[{"src": "BLK-A", "dst": "BLK-B"}],
        )
    with pytest.raises(UngroundedDepthFactError):
        engine.ingest_cpg_depth_facts(
            provenance="movescanner",  # grounded for CFG but NOT for taint
            source_generation="gen-bad-2",
            taint_flows=[{"flow_id": "TF-1"}],
        )
    with pytest.raises(UngroundedDepthFactError):
        engine.ingest_cpg_depth_facts(
            provenance="movescanner",
            source_generation="",
            cfg_next_edges=[{"src": "BLK-A", "dst": "BLK-B"}],
        )
    state = engine.read_cpg_depth_state()
    assert state["counts"]["cfg_next_edges"] == 0
    assert state["counts"]["taint_flows"] == 0


# ---------------------------------------------------------------------------
# 3. taint only from TreeTrace/IR/Skry with provenance + generation
# ---------------------------------------------------------------------------
def test_taint_writer_reader_effect(depth_store):
    engine, tmp_path = depth_store
    engine.ingest_movy_repo_graph(
        cpg_nodes=[
            {"cpg_id": "CPG-SRC", "protocol": "pkg", "module_id": "pkg::pool", "function_name": "swap"},
            {"cpg_id": "CPG-SINK", "protocol": "pkg", "module_id": "pkg::pool", "function_name": "swap"},
        ],
        source_generation="gen-seed-1",
    )
    res = engine.ingest_cpg_depth_facts(
        provenance="treetrace",
        source_generation="gen-taint-1",
        scope="pkg::pool",
        taint_flows=[{
            "flow_id": "TF-ORACLE-1", "defect_class": "oracle_lag",
            "severity": "HIGH", "source": "pyth_price", "sink": "liquidate",
        }],
        taint_reaches_edges=[{"src": "CPG-SRC", "flow_id": "TF-ORACLE-1", "sink_node_id": "CPG-SINK"}],
    )
    assert res["facts_written"] == 2  # one TaintFlow + one reaches edge set
    state = engine.read_cpg_depth_state()
    assert state["counts"]["taint_flows"] == 1
    assert state["counts"]["taint_source_edges"] == 1
    assert state["counts"]["taint_sink_edges"] == 1
    assert state["counts"]["taint_reaches_edges"] == 1
    # Reader -> effect: the canonical exploit-chain query backend now has edges.
    rows = engine._exec("MATCH ()-[r:TAINT_REACHES]->() RETURN count(r)")
    assert int(rows[0][0]) == 1


# ---------------------------------------------------------------------------
# 4. UPGRADED_FROM strictly from real Move.lock history (no *_v2 heuristics)
# ---------------------------------------------------------------------------
def test_upgrade_history_from_real_move_lock_excerpts(depth_store):
    engine, tmp_path = depth_store
    assert REAL_MOVE_LOCK.is_file(), "real Move.lock fixture excerpt missing from repo"
    lock_text = REAL_MOVE_LOCK.read_text(encoding="utf-8", errors="ignore")
    pinned = parse_move_lock_pinned_packages(lock_text)
    assert pinned, "real Move.lock excerpt must pin at least one package"
    navi = [p for p in pinned if p["package_id"] == "navi_prime_mock"]
    assert navi and navi[0]["manifest_digest"]

    # Two real-format generations: the second pins a DIFFERENT manifest digest.
    newer_text = lock_text.replace(
        navi[0]["manifest_digest"], "9" * 64, 1,
    )
    built = build_upgrade_entries_from_move_locks([
        {"text": lock_text, "source_generation": "navi-g1", "revision": "r1"},
        {"text": newer_text, "source_generation": "navi-g2", "revision": "r2"},
    ])
    assert built["status"] == "SOURCED"
    entry = [e for e in built["entries"] if e["package_id"] == "navi_prime_mock"][0]
    assert entry["from_manifest_digest"] == navi[0]["manifest_digest"]
    assert entry["to_manifest_digest"] == "9" * 64

    # Real endpoints must exist as ProgramNodes; nothing is invented.
    engine.upsert_program_node({"node_id": "PKG-navi_prime_mock@g1", "kind": "PACKAGE", "package_key": "navi_prime_mock"})
    engine.upsert_program_node({"node_id": "PKG-navi_prime_mock@g2", "kind": "PACKAGE", "package_key": "navi_prime_mock"})
    entry["from_node_id"] = "PKG-navi_prime_mock@g1"
    entry["to_node_id"] = "PKG-navi_prime_mock@g2"
    res = engine.ingest_upgrade_history(
        [entry], provenance="move-lock", source_generation="navi-g2", scope="navi_prime_mock",
    )
    assert res["status"] == "SOURCED" and res["edges_written"] == 1
    state = engine.read_cpg_depth_state()
    assert state["counts"]["upgraded_from_edges"] == 1
    sample = state["upgrade_history_sample"][0]
    assert sample["old_digest"] == navi[0]["manifest_digest"]
    assert sample["new_digest"] == "9" * 64


def test_upgrade_history_missing_or_identical_stays_open(depth_store):
    engine, tmp_path = depth_store
    single = build_upgrade_entries_from_move_locks([
        {"text": REAL_MOVE_LOCK.read_text(encoding="utf-8", errors="ignore"), "source_generation": "g1"},
    ])
    assert single["status"] == "OPEN" and not single["entries"]

    # Identical digests and digest-free entries never produce edges.
    res = engine.ingest_upgrade_history(
        [
            {"package_id": "pkg_x", "from_manifest_digest": "ABCD", "to_manifest_digest": "ABCD"},
            {"package_id": "pkg_y"},  # *_v2-style heuristic input without digests
        ],
        provenance="move-lock", source_generation="g-open",
    )
    assert res["status"] == "OPEN" and res["edges_written"] == 0
    assert "pkg_x" in res["entries_open"] and "pkg_y" in res["entries_open"]
    assert engine.read_cpg_depth_state()["counts"]["upgraded_from_edges"] == 0


# ---------------------------------------------------------------------------
# 5. W11 as a separate versioned predicate (never mixed into W1..W10)
# ---------------------------------------------------------------------------
def test_w11_separate_versioned_predicate(depth_store):
    engine, tmp_path = depth_store
    assert engine.read_w11_predicate_state()["status"] == "MISSING"
    res = engine.ingest_w11_predicate_state(
        rows=[{"w_key": "W11_CROSS_PROTOCOL_PTB_COUPLED", "module": "pkg::pool", "function": "swap",
               "evidence": "treetrace:coupled_ptb_replay"}],
        provenance="treetrace", source_generation="w11-g1", scope="pkg",
    )
    assert res["status"] == "SOURCED" and res["rows_written"] == 1
    state = engine.read_w11_predicate_state()
    assert state["status"] == "SOURCED"
    assert state["predicate_version"] == "W11-v1"
    assert state["rows"][0]["w_key"] == "W11_CROSS_PROTOCOL_PTB_COUPLED"
    # Separate from W1..W10: no L2WTargetNode carries a W11 predicate.
    l2_w11 = engine._exec("MATCH (t:L2WTargetNode) WHERE t.w_predicate CONTAINS 'W11' RETURN count(t)")
    assert int(l2_w11[0][0]) == 0

    # Missing fachliche Quelle -> explicit OPEN state (never silent coverage).
    engine2 = LadybugGraphEngine(str(tmp_path / "ladybug_cpg_depth_v2.lbug"), max_num_threads=2)
    try:
        res2 = engine2.ingest_w11_predicate_state(
            status="OPEN", open_reason="fachliche W11-Quelle (PTB-Kopplungsevidenz) fehlt",
            scope="prod",
        )
        assert res2["status"] == "OPEN" and res2["rows_written"] == 0
        state2 = engine2.read_w11_predicate_state()
        assert state2["status"] == "OPEN"
        assert "W11-Quelle" in state2["open_reason"]
    finally:
        engine2.close()
    with pytest.raises(UngroundedDepthFactError):
        engine.ingest_w11_predicate_state(
            rows=[{"w_key": "W11_X"}], provenance="", source_generation="",
        )


# ---------------------------------------------------------------------------
# 6. MovyFunctionNode/MovyCallsEdge from a real-schema repo-info snapshot
# ---------------------------------------------------------------------------
def test_movy_repo_info_projection_and_writer(depth_store, tmp_path):
    engine = depth_store[0]
    repo_db = _make_repo_info_db(tmp_path / "movy_analysis.sqlite3")
    facts = read_repo_info_graph_facts(repo_db)
    projection = graph_facts_to_ladybug_movy_projection(facts, package_id="0xpkg")
    assert projection["provenance"].startswith("movy-repo-info:")
    assert len(projection["functions"]) == 2  # only functions with contract binding
    assert len(projection["calls"]) == 1

    res = engine.ingest_movy_repo_info_functions(
        projection["functions"], projection["calls"],
        provenance=projection["provenance"],
        source_generation=projection["source_generation"],
        source_revision=projection["source_sha256"],
    )
    assert res["functions_ingested"] == 2 and res["calls_ingested"] == 1
    state = engine.read_cpg_depth_state()
    assert state["counts"]["movy_function_nodes"] == 2
    assert state["counts"]["movy_calls_edges"] == 1

    # Missing function endpoint -> counted skip, never invented.
    res2 = engine.ingest_movy_repo_info_functions(
        projection["functions"],
        [{"caller_repo_id": "10", "callee_repo_id": "99999"}],
        provenance=projection["provenance"],
        source_generation=projection["source_generation"],
    )
    assert res2["calls_ingested"] == 0 and res2["calls_skipped_missing_endpoint"] == 1
    with pytest.raises(UngroundedDepthFactError):
        engine.ingest_movy_repo_info_functions([], [], provenance="p", source_generation="")


# ---------------------------------------------------------------------------
# 7. cognitive bridges only from real records; endpoints never invented
# ---------------------------------------------------------------------------
def test_cognitive_bridge_writer_and_endpoint_honesty(depth_store):
    engine = depth_store[0]
    engine.ingest_movy_repo_graph(
        cpg_nodes=[{"cpg_id": "CPG-POOL-SWAP", "protocol": "pkg", "module_id": "pkg::pool", "function_name": "swap"}],
        source_generation="gen-seed-1",
    )
    res = engine.ingest_cognitive_bridge_facts(
        sophia_episodes=[{
            "episode_id": "EP-1", "topology_hash": "th-1", "invariant_id": "inv-1",
            "target_descriptor": "pkg::pool::swap", "verdict": "NEGATIVE",
            "confidence": 0.9, "hit_count": 3, "created_at": "2026-12-28T00:00:00Z",
            "notes": "repeat negative", "negative_cache": True,
        }],
        cognee_feedback=[{
            "insight_id": "COG-ARM-Movy_Concolic", "strategy_arm": "Movy_Concolic",
            "failure_category": "Cognee-ECL-v1", "ucb1_penalty_delta": -0.15,
            "consecutive_contradictions": 2, "harness_repair_rule": "",
        }],
        dual_graph_nodes=[{"node_id": "DG-1", "graph_plane": "ProtocolGraph", "node_label": "pool"}],
        domain_patterns=[{
            "pattern_id": "DOM-ORACLE-01", "pattern_code": "ORACLE-01", "title": "oracle lag",
            "target_cpg_id": "CPG-POOL-SWAP",
        }],
        verified_bounties=[{"bounty_id": "VB-1", "protocol_name": "pkg", "defect_class": "oracle_lag", "p_score": 0.8}],
        pattern_matches_cpg=[{"pattern_id": "DOM-ORACLE-01", "cpg_id": "CPG-POOL-SWAP"},
                             {"pattern_id": "DOM-MISSING", "cpg_id": "CPG-NOWHERE"}],
        provenance="local-stores:test", source_generation="bridge-g1",
    )
    assert res["sophia_episodes"] == 1
    assert res["cognee_feedback"] == 1
    assert res["dual_graph_nodes"] == 1
    assert res["domain_patterns"] == 1
    assert res["verified_bounties"] == 1
    assert res["pattern_matches_cpg"] == 1
    assert res["pattern_matches_skipped_missing_endpoint"] == 1
    state = engine.read_cpg_depth_state()
    assert state["counts"]["sophia_episodes"] == 1
    assert state["counts"]["pattern_matches_cpg"] == 1


# ---------------------------------------------------------------------------
# 8. dedicated CPG store keeps its schema isolation (receipts/W11 stay out)
# ---------------------------------------------------------------------------
def test_dedicated_cpg_store_schema_isolation_unchanged(tmp_path):
    engine = LadybugGraphEngine(str(tmp_path / "ladybug_cpg_v27.lbug"), max_num_threads=2)
    try:
        with pytest.raises(RuntimeError):
            engine.ingest_cpg_depth_facts(
                provenance="movescanner", source_generation="g1",
                cfg_next_edges=[{"src": "A", "dst": "B"}],
            )
        # The plain CPG writer contract is untouched:
        seed = engine.ingest_movy_repo_graph(
            cfg_blocks=[{"block_id": "BLK-1"}, {"block_id": "BLK-2"}],
            source_generation="g-seed",
        )
        assert seed["cfg_blocks_ingested"] == 2
        engine.ingest_movy_repo_graph(
            cfg_next_edges=[{"src": "BLK-1", "dst": "BLK-2", "branch_kind": "ir"}],
            source_generation="g-seed",
        )
        rows = engine._exec("MATCH ()-[r:CFG_NEXT]->() RETURN count(r)")
        assert int(rows[0][0]) == 1
    finally:
        engine.close()


# ---------------------------------------------------------------------------
# 9. real bridge subprocesses: fair lock, committed generation, reader readback
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# PKG161-CODERABBIT triage regressions (negatives for every fixed finding)
# ---------------------------------------------------------------------------
from edge_memory.ladybug_graph_engine import (  # noqa: E402
    LadybugWriterLockError,
    ladybug_fair_writer_lock,
    parse_move_lock_pinned_packages,
)


def test_move_lock_parser_section_isolation(tmp_path):
    """A manifest_digest in a FOLLOWING non-pin section must never be
    attributed to a previous pin block (PKG161-CODERABBIT #1)."""
    lock_text = (
        "# fake Move.lock excerpt\n"
        "[pinned.mainnet.pkg_a]\n"
        'source = { local = "x" }\n'
        "[move]\n"
        'manifest_digest = "' + "A" * 64 + '"\n'
        "[pinned.mainnet.pkg_b]\n"
        'manifest_digest = "' + "B" * 64 + '"\n'
    )
    records = parse_move_lock_pinned_packages(lock_text)
    by_pkg = {r["package_id"]: r for r in records}
    assert "pkg_a" not in by_pkg  # no digest of its own -> not exported
    assert by_pkg["pkg_b"]["manifest_digest"] == "B" * 64  # only its own


def test_upgrade_history_env_and_snapshot_separation():
    """Same package in two ENVIRONMENTS inside ONE snapshot is never an
    upgrade; only cross-snapshot pairs are (PKG161-CODERABBIT #8)."""
    from edge_memory.ladybug_graph_engine import build_upgrade_entries_from_move_locks

    one_snapshot = (
        "[pinned.mainnet.pkg]\nmanifest_digest = \"" + "A" * 64 + "\"\n"
        "[pinned.testnet.pkg]\nmanifest_digest = \"" + "C" * 64 + "\"\n"
    )
    built = build_upgrade_entries_from_move_locks([{"text": one_snapshot, "source_generation": "g1"}])
    assert built["status"] == "OPEN" and not built["entries"]

    snap1 = "[pinned.mainnet.pkg]\nmanifest_digest = \"" + "A" * 64 + "\"\n"
    snap2 = "[pinned.mainnet.pkg]\nmanifest_digest = \"" + "D" * 64 + "\"\n"
    built2 = build_upgrade_entries_from_move_locks([
        {"text": snap1, "source_generation": "g1"},
        {"text": snap2, "source_generation": "g2"},
    ])
    assert built2["status"] == "SOURCED" and len(built2["entries"]) == 1


def test_taint_gate_on_public_ingest_entry(tmp_path):
    """ingest_movy_repo_graph rejects taint facts without a non-empty
    source_generation (PKG161-CODERABBIT #5)."""
    engine = LadybugGraphEngine(str(tmp_path / "ladybug_cpg_depth_v1.lbug"), max_num_threads=2)
    try:
        with pytest.raises(UngroundedDepthFactError):
            engine.ingest_movy_repo_graph(
                taint_flows=[{"flow_id": "TF-X"}], source_generation=""
            )
        ok = engine.ingest_movy_repo_graph(
            taint_flows=[{"flow_id": "TF-X"}], source_generation="gen-ok"
        )
        assert ok["taint_flows_ingested"] == 1
    finally:
        engine.close()


def test_lease_invalidated_after_release(tmp_path):
    """record_commit after leaving the lock context fails closed
    (PKG161-CODERABBIT #2)."""
    with ladybug_fair_writer_lock(tmp_path, max_wait_secs=5) as lease:
        assert lease.acquired is True
    assert lease.acquired is False
    with pytest.raises(LadybugWriterLockError) as exc_info:
        lease.record_commit()
    assert exc_info.value.kind == "not_owner"


def test_owner_crash_file_recovery_metadata_only(tmp_path):
    """An unreadable crashed claim is recovered only after the stale window,
    touching lock metadata only (PKG161-CODERABBIT #6)."""
    import hashlib
    import os as _os

    lock_root = tmp_path / "locks"
    lock_root.mkdir(parents=True)
    store = tmp_path / "store.lbug"
    store.write_bytes(b"STORE")
    before = hashlib.sha256(store.read_bytes()).hexdigest()
    # Fresh crashed claim (no readable payload): blocks within a small budget.
    (lock_root / "ladybug_cpg_v27.write.owner").write_text("{not json", encoding="utf-8")
    with pytest.raises(LadybugWriterLockError) as exc_info:
        with ladybug_fair_writer_lock(lock_root, max_wait_secs=0.4, stale_owner_secs=180.0):
            raise AssertionError("must not acquire a fresh crashed claim")
    assert exc_info.value.kind == "timeout"
    # Aged crashed claim: recovered (metadata-only), the store stays untouched.
    _os.utime(lock_root / "ladybug_cpg_v27.write.owner", (1, 1))
    with ladybug_fair_writer_lock(lock_root, max_wait_secs=5, stale_owner_secs=60.0) as lease:
        assert lease.acquired is True
    assert hashlib.sha256(store.read_bytes()).hexdigest() == before


def test_upgrade_direction_new_to_old(tmp_path):
    """UPGRADED_FROM is written new -> old, consistent with
    mark_stale_on_upgrade (PKG161-CODERABBIT #12)."""
    engine = LadybugGraphEngine(str(tmp_path / "ladybug_cpg_depth_v1.lbug"), max_num_threads=2)
    try:
        engine.upsert_program_node({"node_id": "PKG-p@old", "kind": "PACKAGE", "package_key": "p"})
        engine.upsert_program_node({"node_id": "PKG-p@new", "kind": "PACKAGE", "package_key": "p"})
        res = engine.ingest_upgrade_history(
            [{"package_id": "p", "from_manifest_digest": "A" * 64, "to_manifest_digest": "B" * 64,
              "from_node_id": "PKG-p@old", "to_node_id": "PKG-p@new"}],
            provenance="move-lock", source_generation="g",
        )
        assert res["edges_written"] == 1
        rows = engine._exec(
            "MATCH (a:ProgramNode {node_id: $new})-[r:UPGRADED_FROM]->(b:ProgramNode {node_id: $old})"
            " RETURN r.old_digest, r.new_digest",
            {"new": "PKG-p@new", "old": "PKG-p@old"},
        )
        assert rows and rows[0][0] == "A" * 64 and rows[0][1] == "B" * 64
        sample = engine.read_cpg_depth_state()["upgrade_history_sample"][0]
        assert sample["new_node_id"] == "PKG-p@new" and sample["legacy_node_id"] == "PKG-p@old"
    finally:
        engine.close()


def test_w11_newer_open_overrides_sourced(tmp_path):
    """The ACTIVE W11 status per scope is the newest record, so a later OPEN
    report wins over historical sourced rows (PKG161-CODERABBIT #13)."""
    engine = LadybugGraphEngine(str(tmp_path / "ladybug_cpg_depth_v1.lbug"), max_num_threads=2)
    try:
        engine.ingest_w11_predicate_state(
            rows=[{"w_key": "W11_X", "module": "m", "function": "f", "evidence": "e"}],
            provenance="treetrace", source_generation="g1", scope="prod",
        )
        assert engine.read_w11_predicate_state()["status"] == "SOURCED"
        engine.ingest_w11_predicate_state(
            status="OPEN", open_reason="quelle fehlt neu", scope="prod",
        )
        state = engine.read_w11_predicate_state()
        assert state["status"] == "OPEN"
        assert state["scope_status"]["prod"] == "OPEN"
        assert state["rows"]  # historical sourced rows are retained
    finally:
        engine.close()


def test_reader_raises_on_connection_error(tmp_path):
    """Query/connection errors propagate instead of counting as 0
    (PKG161-CODERABBIT #10)."""
    engine = LadybugGraphEngine(str(tmp_path / "ladybug_cpg_depth_v1.lbug"), max_num_threads=2)
    engine.close()
    with pytest.raises(Exception):
        engine.read_cpg_depth_state()


def test_metta_equations_same_rule_name_preserved(tmp_path):
    """Multiple definitions of one MeTTa rule name are all preserved with
    per-equation identities (PKG161-CODERABBIT #3)."""
    engine = LadybugGraphEngine(str(tmp_path / "ladybug_cpg_depth_v1.lbug"), max_num_threads=2)
    try:
        metta = tmp_path / "rules.metta"
        metta.write_text(
            "(= (hot_potato x) (linear x))\n(= (hot_potato y) (nonlinear y))\n",
            encoding="utf-8",
        )
        res = engine.import_puma_rules(metta)
        assert res["status"] == "OK" and res["nodes_written"] == 2
        ids = [r[0] for r in engine._exec(
            "MATCH (d:DomainPatternNode) WHERE d.pattern_code = 'hot_potato' RETURN d.pattern_id"
        )]
        assert len(ids) == 2 and len(set(ids)) == 2
    finally:
        engine.close()


def test_vector_validated_before_any_write(tmp_path):
    """An invalid vector leaves NO half-written record behind
    (PKG161-CODERABBIT #11)."""
    engine = LadybugGraphEngine(str(tmp_path / "ladybug_cpg_depth_v1.lbug"), max_num_threads=2)
    try:
        with pytest.raises(ValueError):
            engine.upsert_security_property({
                "prop_id": "PROP-BAD", "class_id": "c", "protocol": "p",
                "semantic_vec_1536": [0.1] * 1535,
            })
        rows = engine._exec("MATCH (s:SecurityProperty {prop_id: 'PROP-BAD'}) RETURN count(s)")
        assert int(rows[0][0]) == 0
    finally:
        engine.close()


def test_l2_evidence_bridge_target_change(tmp_path):
    """A changed SecurityProperty target invalidates the replaced
    L2_EVIDENCE_FOR bridge (PKG161-CODERABBIT #7)."""
    engine = LadybugGraphEngine(str(tmp_path / "ladybug_cpg_depth_v1.lbug"), max_num_threads=2)
    try:
        engine.upsert_cpg_node({"cpg_id": "CPG-A", "protocol": "p", "module_id": "m", "function_name": "f"})
        engine.upsert_cpg_node({"cpg_id": "CPG-B", "protocol": "p", "module_id": "m", "function_name": "g"})
        engine.upsert_security_property({"prop_id": "PROP-1", "class_id": "c", "protocol": "p", "target_cpg_id": "CPG-A"})
        engine.ensure_cross_layer_bridges()
        assert int(engine._exec("MATCH (c:CpgNode {cpg_id:'CPG-A'})-[r:L2_EVIDENCE_FOR]->(:SecurityProperty {prop_id:'PROP-1'}) RETURN count(r)")[0][0]) == 1
        engine.upsert_security_property({"prop_id": "PROP-1", "class_id": "c", "protocol": "p", "target_cpg_id": "CPG-B"})
        engine.ensure_cross_layer_bridges()
        assert int(engine._exec("MATCH (c:CpgNode {cpg_id:'CPG-A'})-[r:L2_EVIDENCE_FOR]->(:SecurityProperty {prop_id:'PROP-1'}) RETURN count(r)")[0][0]) == 0
        assert int(engine._exec("MATCH (c:CpgNode {cpg_id:'CPG-B'})-[r:L2_EVIDENCE_FOR]->(:SecurityProperty {prop_id:'PROP-1'}) RETURN count(r)")[0][0]) == 1
    finally:
        engine.close()


def test_manifest_toctou_swap_fails_closed(tmp_path, monkeypatch):
    """A file swapped between manifest verification and import can never be
    imported unverified; rows/sha/bytes always describe the verified
    generation (PKG161-CODERABBIT #4)."""
    import hashlib as _hl
    import json as _json

    store = tmp_path / "kb" / "dokuwissen"
    store.mkdir(parents=True)
    data_file = store / "patterns.json"
    v1 = _json.dumps({"patterns": [{"pattern_id": "DOM-TOCTOU-1", "title": "v1 verified"}]}).encode("utf-8")
    data_file.write_bytes(v1)
    manifest = {
        "store_name": "dokuwissen",
        "updated_at": "2026-12-29T00:00:00Z",
        "files": [{
            "filename": "patterns.json",
            "sha256": _hl.sha256(v1).hexdigest(),
            "size_bytes": len(v1),
        }],
    }
    (store / "STORE_MANIFEST.json").write_text(_json.dumps(manifest), encoding="utf-8")

    engine = LadybugGraphEngine(str(tmp_path / "ladybug_cpg_depth_v1.lbug"), max_num_threads=2)
    try:
        # Positive: unchanged file imports from the EXACT verified bytes.
        res = engine.import_knowledge_stores(tmp_path / "kb")
        assert res["stores"]["dokuwissen"]["status"] == "OK", res["stores"]["dokuwissen"]
        assert res["stores"]["dokuwissen"]["nodes_written"] >= 1
        assert int(engine._exec(
            "MATCH (n) WHERE n.title CONTAINS 'v1 verified' RETURN count(n)"
        )[0][0]) >= 1

        # Negative: atomic publisher swap RIGHT AFTER manifest verification.
        v2 = _json.dumps({"patterns": [{"pattern_id": "DOM-TOCTOU-2", "title": "v2 SWAPPED"}]}).encode("utf-8")
        real_read = LadybugGraphEngine.read_knowledge_store_manifest

        def swap_after_verify(manifest_path, *, verify_files=True):
            result = real_read(manifest_path, verify_files=verify_files)
            data_file.write_bytes(v2)  # swapped between verification and import
            return result

        monkeypatch.setattr(
            LadybugGraphEngine, "read_knowledge_store_manifest",
            staticmethod(swap_after_verify),
        )
        res2 = engine.import_knowledge_stores(tmp_path / "kb")
        store_result = res2["stores"]["dokuwissen"]
        assert store_result["status"] == "PARTIAL"
        err = next(e for e in store_result["errors"] if e["status"] == "SWAPPED_AFTER_VERIFICATION")
        assert err["actual_sha256"] == _hl.sha256(v2).hexdigest()
        assert err["expected_sha256"] == _hl.sha256(v1).hexdigest()
        # The swapped content was NEVER imported (fail closed).
        assert int(engine._exec(
            "MATCH (n) WHERE n.title CONTAINS 'SWAPPED' RETURN count(n)"
        )[0][0]) == 0
    finally:
        engine.close()


# --- tree-sitter triage regressions (pure functions, no store needed) -----
def test_strict_grounded_bool_rejects_truthy_text(tmp_path):
    """'grounded': 'false' must never be laundered into grounded
    (PKG161-CODERABBIT #22)."""
    import edge_memory.tree_sitter_move_ingest as tmi

    engine = LadybugGraphEngine(str(tmp_path / "ladybug_cpg_depth_v1.lbug"), max_num_threads=2)
    try:
        engine.upsert_cpg_node({"cpg_id": "CPG-1", "protocol": "p", "module_id": "m", "function_name": "f"})
        engine.upsert_cpg_node({"cpg_id": "CPG-2", "protocol": "p", "module_id": "m", "function_name": "g"})
        stats = tmi.ingest_grounded_evidence(
            engine,
            {
                "grounded": "false",  # truthy text -- must be rejected
                "source_tool": "treetrace",
                "source_generation": "g",
                "cpg_calls": [{"caller_cpg_id": "CPG-1", "callee_cpg_id": "CPG-2", "resolution": "ir_resolved"}],
            },
        )
        assert stats["cpg_calls_merged"] == 0
        assert stats["skipped_ungrounded"] == 1
    finally:
        engine.close()


def test_function_prefix_bounded_to_current_declaration():
    """A prior sibling fun keyword must not skip the next valid function
    (PKG161-CODERABBIT #21)."""
    import edge_memory.tree_sitter_move_ingest as tmi

    modules = tmi.parse_move_structure(
        "module a::m { fun first() {} fun second() {} }"
    )
    assert len(modules) == 1
    assert [f.name for f in modules[0].functions] == ["first", "second"]


def test_generic_ast_id_target_namespace():
    """Identical relative paths/spans in different targets produce different
    AST ids (PKG161-CODERABBIT #19)."""
    import edge_memory.tree_sitter_move_ingest as tmi

    class _Node:
        type = "identifier"
        start_byte = 10
        end_byte = 20

    id_a = tmi._generic_ast_id("sources/pool.move", _Node(), target="cetus_clmm")
    id_b = tmi._generic_ast_id("sources/pool.move", _Node(), target="deepbook")
    assert id_a != id_b and id_a.startswith("AST_TS_") and id_b.startswith("AST_TS_")


def test_canonical_spans_use_byte_offsets():
    """Multi-byte UTF-8 before a declaration must not break the
    canonical span keys (PKG161-CODERABBIT #23)."""
    import edge_memory.tree_sitter_move_ingest as tmi

    text = '// kommentar: \u00fcberpr\u00fcfen\nmodule a::m { fun first() {} }\n'
    modules = tmi.parse_move_structure(text)
    assert modules, "module must be found after multi-byte comment"
    byte_key = (tmi._byte_offset(text, modules[0].start), tmi._byte_offset(text, modules[0].end))
    assert byte_key[0] > len("// kommentar: ".encode("utf-8"))  # bytes, not chars


def test_grounded_evidence_missing_endpoint_counted_separately(tmp_path):
    """A resolved callee missing in the store is skipped, never counted as a
    merged edge (PKG161-CODERABBIT #18)."""
    import edge_memory.tree_sitter_move_ingest as tmi

    engine = LadybugGraphEngine(str(tmp_path / "ladybug_cpg_depth_v1.lbug"), max_num_threads=2)
    try:
        engine.upsert_cpg_node({"cpg_id": "CPG-ONLY", "protocol": "p", "module_id": "m", "function_name": "f"})
        stats = tmi.ingest_grounded_evidence(
            engine,
            {
                "grounded": True,
                "source_tool": "treetrace",
                "source_generation": "g",
                "cpg_calls": [{"caller_cpg_id": "CPG-ONLY", "callee_cpg_id": "CPG-MISSING", "resolution": "ir_resolved"}],
            },
        )
        assert stats["cpg_calls_merged"] == 0
        assert stats["skipped_missing_endpoint"] == 1
    finally:
        engine.close()


def test_bridge_movy_repo_info_subprocess_writer_reader(tmp_path):
    repo_db = _make_repo_info_db(tmp_path / "movy_analysis.sqlite3")
    memory_dir = tmp_path / "mem"
    memory_dir.mkdir()
    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir()
    code = (
        "import json, sys\n"
        "sys.path.insert(0, r'" + str(REPO_ROOT) + "')\n"
        "from edge_memory.sync_unified_multi_graph import ingest_movy_repo_info_into_ladybug\n"
        "print(json.dumps(ingest_movy_repo_info_into_ladybug(\n"
        "    r'" + str(memory_dir) + "', r'" + str(repo_db) + "',\n"
        "    ipc_dir=r'" + str(ipc_dir) + "', package_id='0xpkg', scope='test')))\n"
    )
    res = _run_bridge(code)
    assert res["ok"] is True, res
    assert res["functions_ingested"] == 2 and res["calls_ingested"] == 1
    assert res["committed_generation"] >= 1

    # Reader (separate process, fair-lock state + depth counts):
    reader_code = (
        "import json, sys\n"
        "sys.path.insert(0, r'" + str(REPO_ROOT) + "')\n"
        "from edge_memory.ladybug_graph_engine import LadybugGraphEngine, read_ladybug_writer_state\n"
        "eng = LadybugGraphEngine(r'" + str(memory_dir / "ladybug_cpg_depth_v1.lbug") + "', read_only=True, max_num_threads=1)\n"
        "try:\n"
        "    state = eng.read_cpg_depth_state()\n"
        "finally:\n"
        "    eng.close()\n"
        "print(json.dumps({'counts': state['counts'], 'receipts': state['receipts']}))\n"
    )
    state = _run_bridge(reader_code)
    assert state["counts"]["movy_function_nodes"] == 2
    assert state["counts"]["movy_calls_edges"] == 1
    assert any(r["fact_kind"] == "MOVY_REPO_INFO" for r in state["receipts"])


def test_bridge_cognitive_stores_real_excerpts_and_missing(tmp_path):
    assert REAL_SOPHIA.is_file() and REAL_COGNEE.is_file()
    memory_dir = tmp_path / "mem"
    memory_dir.mkdir()
    # F-28-safe: read-only source, .backup() into tmp_path (0 bytes on prod DB).
    src = sqlite3.connect("file:" + str(REAL_SOPHIA) + "?mode=ro", uri=True)
    try:
        dst = sqlite3.connect(str(memory_dir / "asi_arch_memory.db"))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    shutil.copyfile(REAL_COGNEE, memory_dir / "cognee_feedback.json")
    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir()

    code = (
        "import json, sys\n"
        "sys.path.insert(0, r'" + str(REPO_ROOT) + "')\n"
        "from edge_memory.sync_unified_multi_graph import ingest_cognitive_bridges_into_ladybug\n"
        "print(json.dumps(ingest_cognitive_bridges_into_ladybug(\n"
        "    r'" + str(memory_dir) + "', ipc_dir=r'" + str(ipc_dir) + "', max_rows=3, scope='test')))\n"
    )
    res = _run_bridge(code)
    assert res["ok"] is True, res
    assert res["store_status"]["sophia_episodes"] == "SOURCED"
    assert res["store_status"]["cognee_feedback"] == "SOURCED"
    assert res["store_status"]["dual_graph_nodes"] == "MISSING"  # honest: not provided
    assert res["committed_generation"] >= 1
    # Real excerpt bound: at most max_rows episodes, penalties from the real file.
    assert 0 < res["sophia_episodes"] <= 3
    assert res["cognee_feedback"] >= 1

    # Missing repo-info snapshot stays MISSING (fail-closed, nothing invented).
    code_missing = (
        "import json, sys\n"
        "sys.path.insert(0, r'" + str(REPO_ROOT) + "')\n"
        "from edge_memory.sync_unified_multi_graph import ingest_movy_repo_info_into_ladybug\n"
        "print(json.dumps(ingest_movy_repo_info_into_ladybug(\n"
        "    r'" + str(memory_dir) + "', r'" + str(tmp_path / "does_not_exist.sqlite3") + "',\n"
        "    ipc_dir=r'" + str(ipc_dir) + "')))\n"
    )
    missing = _run_bridge(code_missing)
    assert missing["ok"] is False and missing["status"] == "MISSING"
