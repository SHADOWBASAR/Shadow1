"""PKG174 W11/cognitive Writer->Reader proof on isolated Ladybug stores only.

Every writable path is below pytest tmp_path.  Sophia is a synthetic staging
SQLite DB, never the production memory DB.  E2=0, E3=0 and no Neo4j apply.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest


def _require_native_ladybug() -> None:
    try:
        import ladybug

        probe = Path(tempfile.mkdtemp(prefix="pkg174_lbug_probe_")) / "probe.lbug"
        db = ladybug.Database(str(probe))
        db.close()
    except Exception as exc:  # pragma: no cover - interpreter prerequisite
        pytest.skip(
            f"Ladybug native prerequisite unavailable: {type(exc).__name__}: {exc}; "
            "use the Python 3.12 worktree venv with bundled _lbug",
            allow_module_level=True,
        )


_require_native_ladybug()

from edge_memory.ladybug_graph_engine import LadybugGraphEngine
from edge_memory.sync_unified_multi_graph import (
    ingest_cognitive_bridges_into_ladybug,
    ingest_w11_predicates_into_ladybug,
)

REPO = Path(__file__).resolve().parents[1]
DEPTH_KEYS = (
    "cpg_nodes", "ast_nodes", "ast_child_edges", "cfg_blocks", "cfg_next_edges",
    "data_dep_edges", "taint_flows", "taint_source_edges", "taint_sink_edges",
    "taint_reaches_edges",
)


def _depth_seed(db_path: Path) -> dict[str, int]:
    engine = LadybugGraphEngine(str(db_path), max_num_threads=2)
    try:
        engine.ingest_movy_repo_graph(
            cpg_nodes=[
                {"cpg_id": "CPG-SRC", "protocol": "pkg", "module_id": "pkg::pool", "function_name": "swap"},
                {"cpg_id": "CPG-SINK", "protocol": "pkg", "module_id": "pkg::pool", "function_name": "liquidate"},
            ],
            ast_nodes=[
                {"node_id": "AST-X", "module_id": "pkg::pool", "ast_kind": "identifier", "code_text": "amount"},
                {"node_id": "AST-Y", "module_id": "pkg::pool", "ast_kind": "identifier", "code_text": "out"},
            ],
            cfg_blocks=[
                {"block_id": "BLK-A", "module_id": "pkg::pool", "function_name": "swap"},
                {"block_id": "BLK-B", "module_id": "pkg::pool", "function_name": "swap"},
            ],
            ast_child_edges=[{"src": "AST-X", "dst": "AST-Y", "child_role": "arg", "child_index": 0}],
            source_generation="pkg174-depth-nodes-v1",
        )
        engine.ingest_cpg_depth_facts(
            provenance="treetrace",
            source_generation="pkg174-depth-edges-v1",
            source_revision="a" * 64,
            scope="pkg174-staging",
            taint_flows=[{
                "flow_id": "TF-1", "defect_class": "oracle_lag", "severity": "HIGH",
                "source": "pyth_price", "sink": "liquidate",
            }],
            cfg_next_edges=[{"src": "BLK-A", "dst": "BLK-B", "branch_kind": "if", "guard_expr": "amount > 0"}],
            data_dep_edges=[{"src": "AST-X", "dst": "AST-Y", "var_name": "amount", "dep_kind": "def-use"}],
            taint_reaches_edges=[{"src": "CPG-SRC", "flow_id": "TF-1", "sink_node_id": "CPG-SINK"}],
        )
        counts = engine.read_cpg_depth_state()["counts"]
        selected = {key: counts[key] for key in DEPTH_KEYS}
        assert selected == {
            "cpg_nodes": 2, "ast_nodes": 2, "ast_child_edges": 1, "cfg_blocks": 2,
            "cfg_next_edges": 1, "data_dep_edges": 1, "taint_flows": 1,
            "taint_source_edges": 1, "taint_sink_edges": 1, "taint_reaches_edges": 1,
        }
        return selected
    finally:
        engine.close()


def _cognitive_sources(memory_dir: Path) -> None:
    con = sqlite3.connect(str(memory_dir / "asi_arch_memory.db"))
    try:
        con.executescript("""
            CREATE TABLE sophia_episodes (
                episode_id TEXT PRIMARY KEY, topology_hash TEXT, invariant_id TEXT,
                target_descriptor TEXT, verdict TEXT, confidence REAL, hit_count INTEGER,
                created_at TEXT, notes TEXT, negative_cache INTEGER);
            CREATE TABLE domain_patterns (
                pattern_id TEXT PRIMARY KEY, pattern_code TEXT, category TEXT, title TEXT,
                entry_protocol TEXT, module_name TEXT, function_name TEXT, triplet_channel TEXT,
                move_defect_class TEXT, severity TEXT, formal_invariant TEXT);
            CREATE TABLE multi_defect_combinations (
                combo_id TEXT PRIMARY KEY, tier TEXT, class_1_producer TEXT,
                class_2_propagator TEXT, class_3_monetizer TEXT, triplet_signature TEXT,
                shared_channel TEXT, target_protocols TEXT, combination_title TEXT,
                linked_pattern_code TEXT, linked_template_id TEXT,
                bounty_quality_score REAL, ucb1_bandit_score REAL);
        """)
        con.execute(
            "INSERT INTO sophia_episodes VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("EP-1", "topo-1", "inv-1", "pkg::pool::swap", "NEGATIVE", 0.9, 2,
             "2027-01-01T00:00:00Z", "staging episode", 1),
        )
        con.execute(
            "INSERT INTO domain_patterns VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            ("DOM-1", "ORACLE-01", "oracle", "oracle lag", "pkg", "pool", "swap",
             "oracle", "oracle_lag", "HIGH", "price_fresh"),
        )
        con.execute(
            "INSERT INTO multi_defect_combinations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("COMBO-1", "T1", "A1", "B1", "C1", "A1>B1>C1", "oracle", "pkg",
             "staging combo", "ORACLE-01", "PROP-1", 0.7, 0.2),
        )
        con.commit()
    finally:
        con.close()
    (memory_dir / "cognee_feedback.json").write_text(json.dumps({
        "format": "Cognee-ECL-v1",
        "strategy_penalties": {"Movy_Concolic": -0.25},
        "consecutive_contradictions": {"Movy_Concolic": 2},
        "harness_repair_rules": ["add_precondition: requires !paused;"],
    }), encoding="utf-8")
    (memory_dir / "dual_graph_state.json").write_text(json.dumps({"nodes": [{
        "node_id": "DG-1", "graph_plane": "ProtocolGraph", "node_label": "pool",
        "protocol_name": "pkg", "channel": "oracle",
    }]}), encoding="utf-8")
    (memory_dir / "latest_verified_bounties.json").write_text(json.dumps({"bounties": [
        {
            "job_id": "VB-VERIFIED-1", "property_spec": "PROP-1",
            "protocols": ["pkg"], "verification_status": "VERIFIED_ZERO_DAY",
            "formal_witness": "staging-witness",
        },
        {
            "job_id": "VB-CANDIDATE-1", "property_spec": "PROP-2",
            "protocols": ["other"], "verification_status": "ViolationCandidate",
        },
    ]}), encoding="utf-8")


def _fresh_reader(db_path: Path) -> dict:
    code = """
import json, sys
from edge_memory.ladybug_graph_engine import LadybugGraphEngine
eng = LadybugGraphEngine(sys.argv[1], read_only=True, max_num_threads=1)
try:
    state = eng.read_cpg_depth_state()
    bounties = eng._exec(
        "MATCH (v:VerifiedBounty) RETURN v.bounty_id, v.p_score, v.payload_json ORDER BY v.bounty_id"
    )
    episodes = eng._exec(
        "MATCH (e:SophiaEpisode) RETURN e.episode_id, e.target_descriptor, e.negative_cache"
    )
finally:
    eng.close()
print(json.dumps({"state": state, "bounties": bounties, "episodes": episodes}))
"""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO) + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, "-c", code, str(db_path)], cwd=str(REPO), env=env,
        capture_output=True, text=True, timeout=120, check=False,
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    return json.loads(proc.stdout.strip().splitlines()[-1])


def test_w11_and_cognitive_writer_reader_preserve_depth(tmp_path, monkeypatch):
    monkeypatch.delenv("SHADOW_LADYBUG_DEPTH_DB_PATH", raising=False)
    memory_dir = tmp_path / "staging-memory"
    ipc_dir = tmp_path / "staging-ipc"
    memory_dir.mkdir()
    ipc_dir.mkdir()
    db_path = memory_dir / "ladybug_cpg_depth_v1.lbug"
    before = _depth_seed(db_path)
    _cognitive_sources(memory_dir)

    w11 = ingest_w11_predicates_into_ladybug(
        memory_dir,
        rows=[{
            "w_key": "W11_CROSS_PROTOCOL_PTB_COUPLED", "module": "pkg::pool",
            "function": "swap", "evidence": "treetrace:staging-coupled-ptb",
        }],
        provenance="treetrace", source_generation="pkg174-w11-g1",
        source_revision="b" * 64, scope="pkg174-staging", ipc_dir=ipc_dir,
    )
    assert w11["ok"] is True and w11["rows_written"] == 1
    assert w11["reader"]["read_only"] is True
    assert w11["reader"]["w11"]["status"] == "SOURCED"
    assert {key: w11["reader"]["counts"][key] for key in DEPTH_KEYS} == before

    cognitive = ingest_cognitive_bridges_into_ladybug(
        memory_dir, ipc_dir=ipc_dir, max_rows=10, scope="pkg174-staging",
    )
    assert cognitive["ok"] is True, cognitive
    assert {key: cognitive["store_status"][key] for key in (
        "sophia_episodes", "domain_patterns", "multi_defect_combos",
        "cognee_feedback", "dual_graph_nodes", "verified_bounties",
    )} == {
        "sophia_episodes": "SOURCED", "domain_patterns": "SOURCED",
        "multi_defect_combos": "SOURCED", "cognee_feedback": "SOURCED",
        "dual_graph_nodes": "SOURCED", "verified_bounties": "SOURCED",
    }
    assert cognitive["store_status"]["propertyspec_templates"] == "MISSING_TABLE"
    assert cognitive["store_status"]["calibration_pairs"] == "MISSING_TABLE"
    assert cognitive["readback_validation"]["ok"] is True
    assert cognitive["readback_validation"]["receipt_verified"] is True
    assert cognitive["readback_validation"]["effect_verified"] is True
    assert len(cognitive["source_revision"]) == 64
    assert cognitive["source_generation"].endswith(cognitive["source_revision"][:24])
    for key in (
        "sophia_episodes", "cognee_feedback", "dual_graph_nodes", "domain_patterns",
        "multi_defect_combos", "verified_bounties",
    ):
        assert cognitive[key] == 1
    assert {key: cognitive["reader"]["counts"][key] for key in DEPTH_KEYS} == before

    # A second identical run is additive/idempotent at graph-count level.
    again = ingest_cognitive_bridges_into_ladybug(
        memory_dir, ipc_dir=ipc_dir, max_rows=10, scope="pkg174-staging",
    )
    assert again["source_generation"] == cognitive["source_generation"]
    assert again["reader"]["counts"] == cognitive["reader"]["counts"]

    readback = _fresh_reader(db_path)
    state = readback["state"]
    assert {key: state["counts"][key] for key in DEPTH_KEYS} == before
    assert state["w11"]["status"] == "SOURCED"
    assert state["w11"]["rows"][0]["source_generation"] == "pkg174-w11-g1"
    assert state["w11"]["rows"][0]["imported_at"]
    assert state["counts"]["verified_bounties"] == 1
    assert readback["bounties"][0][0] == "VB-VERIFIED-1"
    assert readback["bounties"][0][1] is None  # missing p_score != measured zero
    assert json.loads(readback["bounties"][0][2])["formal_witness"] == "staging-witness"
    assert readback["episodes"] == [["EP-1", "pkg::pool::swap", True]]
    assert {r["fact_kind"] for r in state["receipts"]} >= {"CPG_DEPTH", "COGNITIVE_BRIDGE"}


def test_cognitive_cpg_writer_reader_effect_and_schema_isolation(tmp_path, monkeypatch):
    """Canonical knowledge reaches the dedicated CPG reader with a receipt.

    The only writable store is below tmp_path; no Neo4j or production source is
    opened.  The explicit target_cpg_id makes the edge derivation grounded.
    """
    monkeypatch.delenv("SHADOW_LADYBUG_CPG_DB_PATH", raising=False)
    memory_dir = tmp_path / "cpg-memory"
    ipc_dir = tmp_path / "cpg-ipc"
    memory_dir.mkdir()
    ipc_dir.mkdir()
    cpg_path = memory_dir / "ladybug_cpg_v27.lbug"
    engine = LadybugGraphEngine(str(cpg_path), max_num_threads=2)
    try:
        engine.upsert_cpg_node({
            "cpg_id": "CPG-COG-1", "protocol": "pkg", "module_id": "pkg::pool",
            "function_name": "swap", "content_digest": "cpg-source-v1",
        })
    finally:
        engine.close()

    knowledge = {
        "domain_patterns": [{
            "pattern_id": "DOM-CPG-1", "pattern_code": "ORACLE-01", "category": "oracle",
            "title": "grounded oracle pattern", "entry_protocol": "pkg",
            "module_name": "pkg::pool", "function_name": "swap", "target_cpg_id": "CPG-COG-1",
            "formal_invariant": "price_fresh", "is_stale": False,
        }],
        "propertyspec_templates": [{
            "template_id": "TPL-CPG-1", "property_id": "PROP-1", "template_name": "freshness",
            "canonical_target_fn": "pkg::pool::swap", "compiler_status": "VERIFIED",
        }],
        "calibration_pairs": [{
            "calibration_id": "CAL-CPG-1", "protocol_name": "pkg", "pattern_code": "ORACLE-01",
            "template_id": "TPL-CPG-1", "historical_loss_usd": 12.5,
            "patched_false_positive_count": 0, "phase6_gate_passed": True,
        }],
        "multi_defect_combos": [{
            "combo_id": "COMBO-CPG-1", "tier": "T1", "class_1_producer": "A1",
            "class_2_propagator": "B1", "class_3_monetizer": "C1", "triplet_signature": "A1>B1>C1",
        }],
        "dual_graph_nodes": [{
            "node_id": "DG-CPG-1", "graph_plane": "PROTOCOL_GRAPH", "node_label": "Function",
            "protocol_name": "pkg", "title": "pkg::pool::swap", "channel": "oracle",
        }],
    }
    result = ingest_cognitive_bridges_into_ladybug(
        memory_dir, ipc_dir=ipc_dir, max_rows=20, scope="pkg174-cpg-staging",
        target_store="cpg", knowledge=knowledge,
    )
    assert result["ok"] is True, result
    assert result["target_store"] == "cpg"
    assert Path(result["db_path"]) == cpg_path.resolve()
    assert result["receipt_table"] == "StoreProvenanceNode"
    assert result["pattern_matches_cpg"] == 1
    assert result["readback_validation"]["ok"] is True, result["readback_validation"]
    assert result["readback_validation"]["effect_verified"] is True
    assert len(result["source_revision"]) == 64
    assert result["source_generation"].endswith(result["source_revision"][:24])

    reader = LadybugGraphEngine(str(cpg_path), read_only=True, max_num_threads=1)
    try:
        state = reader.read_cognitive_bridge_state(
            source_generation=result["source_generation"],
            source_revision=result["source_revision"], scope="pkg174-cpg-staging",
        )
        assert state["generation_counts"] == {
            "sophia_episodes": 0, "cognee_feedback": 0, "dual_graph_nodes": 1,
            "domain_patterns": 1, "propertyspec_templates": 1, "calibration_pairs": 1,
            "multi_defect_combos": 1, "verified_bounties": 0, "graphnosis_assertions": 0,
            "pattern_matches_cpg": 1,
        }
        assert not any(state["revision_mismatches"].values())
        assert state["receipts"][0]["receipt_table"] == "StoreProvenanceNode"
        assert len(state["receipts"][0]["digest"]) == 64
        assert state["effect"]["decision"] == "REVIEW_DOMAIN_PATTERN"
        assert state["effect"]["target_id"] == "DOM-CPG-1"
        assert state["effect"]["source_digest"] == result["source_generation"]
        with pytest.raises(Exception):
            reader._exec("MATCH (w:W11PredicateNode) RETURN count(w)")
        with pytest.raises(Exception):
            reader._exec("MATCH (r:CPGDepthFactNode) RETURN count(r)")
        mismatch = reader.verify_cognitive_bridge_readback(
            expected={"domain_patterns": 2}, source_generation=result["source_generation"],
            source_revision=result["source_revision"], scope="pkg174-cpg-staging", require_effect=True,
        )
        assert mismatch["ok"] is False and mismatch["status"] == "READBACK_MISMATCH"
    finally:
        reader.close()


def test_cognitive_generation_changes_with_content_not_only_count(tmp_path, monkeypatch):
    monkeypatch.delenv("SHADOW_LADYBUG_DEPTH_DB_PATH", raising=False)
    memory_dir = tmp_path / "staging-memory"
    ipc_dir = tmp_path / "staging-ipc"
    memory_dir.mkdir()
    ipc_dir.mkdir()
    _cognitive_sources(memory_dir)
    first = ingest_cognitive_bridges_into_ladybug(memory_dir, ipc_dir=ipc_dir, max_rows=10)
    assert first["ok"] is True
    feedback_path = memory_dir / "cognee_feedback.json"
    feedback = json.loads(feedback_path.read_text(encoding="utf-8"))
    feedback["strategy_penalties"]["Movy_Concolic"] = -0.40
    feedback_path.write_text(json.dumps(feedback), encoding="utf-8")
    second = ingest_cognitive_bridges_into_ladybug(memory_dir, ipc_dir=ipc_dir, max_rows=10)
    assert second["ok"] is True
    assert second["source_generation"] != first["source_generation"]
    assert second["source_revision"] != first["source_revision"]
    assert second["reader"]["counts"]["cognee_feedback_nodes"] == 1
    db_path = memory_dir / "ladybug_cpg_depth_v1.lbug"
    engine = LadybugGraphEngine(str(db_path), read_only=True, max_num_threads=1)
    try:
        rows = engine._exec(
            "MATCH (c:CogneeFeedbackNode {insight_id: 'COG-ARM-Movy_Concolic'}) "
            "RETURN c.ucb1_penalty_delta, c.content_digest"
        )
    finally:
        engine.close()
    assert rows[0][0] == -0.40
    assert rows[0][1] == second["source_generation"]


def test_domain_pattern_target_cpg_id_key_presence(tmp_path):
    engine = LadybugGraphEngine(
        str(tmp_path / "domain-pattern-key-presence.lbug"), max_num_threads=2
    )
    pattern = {"pattern_id": "DOM-PRESERVE", "pattern_code": "ORACLE-01"}

    def read_target_cpg_id_and_is_stale():
        return engine._exec(
            "MATCH (p:DomainPatternNode {pattern_id: 'DOM-PRESERVE'}) "
            "RETURN p.target_cpg_id, p.is_stale"
        )[0]

    try:
        engine.ingest_cognitive_bridge_facts(
            domain_patterns=[{
                **pattern, "target_cpg_id": "CPG-INITIAL", "is_stale": True,
            }],
            provenance="pkg174-regression",
            source_generation="pkg174-target-initial",
        )
        assert read_target_cpg_id_and_is_stale() == ["CPG-INITIAL", True]

        engine.ingest_cognitive_bridge_facts(
            domain_patterns=[pattern],
            provenance="pkg174-regression",
            source_generation="pkg174-target-key-missing",
        )
        assert read_target_cpg_id_and_is_stale() == ["CPG-INITIAL", True]

        for blank_target, generation in (("", "empty"), ("   ", "whitespace")):
            engine.ingest_cognitive_bridge_facts(
                domain_patterns=[{**pattern, "target_cpg_id": blank_target}],
                provenance="pkg174-regression",
                source_generation=f"pkg174-target-{generation}",
            )
            assert read_target_cpg_id_and_is_stale() == ["CPG-INITIAL", True]

        engine.ingest_cognitive_bridge_facts(
            domain_patterns=[{
                **pattern, "target_cpg_id": "CPG-UPDATED", "is_stale": False,
            }],
            provenance="pkg174-regression",
            source_generation="pkg174-target-explicit-update",
        )
        assert read_target_cpg_id_and_is_stale() == ["CPG-UPDATED", False]
    finally:
        engine.close()
