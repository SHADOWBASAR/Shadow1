"""PKG-22B regression tests:
1. Legacy pre-existing `kuzu_cpg.db` migration creates `CpgVectorNode`, persists legacy `CpgNode` +
   BigQuery/Corpus defect vectors (`bq_vec > 0`), and reads back matches via `query_similar_cpg_functions`.
2. Explicit provenance records (`host_id`, `store_id`, `revision`, `checkpoint`, `digest`) with strict
   store-role separation (`jetson/kuzu_tier1`, `vm/kuzu_cpg`, `pc/neo4j_l3`, `vm/sophia_sqlite`) and
   strict readback validation (`MATCH` | `STALE` | `MISSING` | `MISMATCH`).
3. `config/cloud-ops-agent-config.yaml` disables Cloud Monitoring metrics export while billing is
   delinquent; the local :9090/:9101 exporters remain separately configured (valid YAML).
4. Python UCB/Reward/Bayes harmonization 1:1 with Rust `scheduler.rs`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import kuzu
import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def test_pkg22_legacy_kuzu_cpg_db_migration_creates_cpgvectornode_and_bq_vectors(tmp_path: Path) -> None:
    from edge_memory.kuzu_cpg_engine import (
        KuzuCpgEngine,
        compute_move_cpg_feature_vector,
        inspect_kuzu_db_schema_and_counts,
    )
    from scripts.shadow_movy_l0_l9_engine import MovyOfflineEngine

    legacy_db_path = tmp_path / "legacy_kuzu_cpg.db"
    db = kuzu.Database(str(legacy_db_path))
    conn = kuzu.Connection(db)
    try:
        conn.execute(
            """CREATE NODE TABLE IF NOT EXISTS CpgNode (
                node_id STRING,
                protocol_name STRING,
                module_id STRING,
                function_name STRING,
                node_type STRING,
                is_entry BOOLEAN,
                PRIMARY KEY (node_id)
            )"""
        )
        conn.execute(
            """CREATE NODE TABLE IF NOT EXISTS AstNode (
                node_id STRING, cpg_node_id STRING, module_id STRING, function_name STRING,
                ast_kind STRING, code_text STRING, line_number INT64, PRIMARY KEY (node_id)
            )"""
        )
        conn.execute(
            """CREATE NODE TABLE IF NOT EXISTS CfgBlock (
                block_id STRING, cpg_node_id STRING, module_id STRING, function_name STRING,
                block_kind STRING, condition_expr STRING, block_index INT64, PRIMARY KEY (block_id)
            )"""
        )
        conn.execute(
            """CREATE NODE TABLE IF NOT EXISTS TaintFlow (
                flow_id STRING, defect_class STRING, severity STRING, PRIMARY KEY (flow_id)
            )"""
        )
        conn.execute(
            "MERGE (n:CpgNode {node_id: 'suilend::lending::liquidate_obligation'}) "
            "SET n.protocol_name='suilend', n.module_id='suilend::lending', "
            "n.function_name='liquidate_obligation', n.node_type='function', n.is_entry=true"
        )
        conn.execute("CHECKPOINT;")
    finally:
        conn.close()
        db.close()

    pre_probe = inspect_kuzu_db_schema_and_counts(legacy_db_path)
    assert pre_probe["counts"]["CpgNode"] == 1
    assert "CpgVectorNode" not in pre_probe["counts"]

    # Run MovyOfflineEngine.sync_kuzu_cpg_and_extract_taint_flows against the pre-existing legacy DB
    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "work"),
        kuzu_db_path=str(tmp_path / "l2_db"),
        kuzu_cpg_db_path=str(legacy_db_path),
        shm_dir=str(tmp_path / "ipc"),
        search_paths=[],
        run_movy_campaigns=False,
    )
    cpg_info = engine.sync_kuzu_cpg_and_extract_taint_flows(pkg_paths=[], treetrace_paths=[])
    assert cpg_info["cpg_vector_table_status"]["present"] is True
    assert cpg_info["legacy_cpg_vectors_migrated"] >= 1
    assert cpg_info["bq_corpus_vectors_persisted"] > 0
    assert cpg_info["bq_corpus_vector_matches_count"] > 0

    post_probe = inspect_kuzu_db_schema_and_counts(legacy_db_path)
    assert post_probe["counts"]["CpgNode"] == 1
    assert post_probe["counts"]["CpgVectorNode"] > 1

    # Verify readback via query_similar_cpg_functions on the migrated DB
    ro_eng = KuzuCpgEngine(db_path=str(legacy_db_path), read_only=True)
    try:
        q = compute_move_cpg_feature_vector(
            function_name="liquidate_obligation",
            target_name="suilend",
            code_text="liquidate collateral debt oracle reserve",
            defect_tags="liquidation_solvency,oracle_staleness",
        )
        hits = ro_eng.query_similar_cpg_functions(q, top_k=5)
        assert hits
        cpg_hits = ro_eng.query_similar_cpg_functions(q, top_k=5, node_kinds=("CpgNode",))
        assert any(h["function_name"] == "liquidate_obligation" for h in cpg_hits)
        bq_hits = ro_eng.query_similar_cpg_functions(
            q, top_k=5, node_kinds=("BqDefectSignature", "CorpusDefectSignature")
        )
        assert any(h["node_kind"] in ("BqDefectSignature", "CorpusDefectSignature") for h in bq_hits)
    finally:
        ro_eng.close()


def test_pkg22_provenance_contract_strict_store_roles_and_readback_verdicts(tmp_path: Path) -> None:
    from edge_memory.kuzu_cpg_engine import (
        CANONICAL_STORE_ROLES,
        KuzuCpgEngine,
        build_store_provenance_record,
        validate_store_provenance_readback,
    )

    assert set(CANONICAL_STORE_ROLES.keys()) == {
        "jetson/kuzu_tier1",
        "vm/kuzu_cpg",
        "pc/neo4j_l3",
        "vm/sophia_sqlite",
    }

    # Spoofed/conflated store roles MUST be rejected
    with pytest.raises(ValueError, match="Unknown or conflated store role"):
        build_store_provenance_record("vm", "kuzu_tier1", "7ffc45a", 341905794, "deadbeef")
    with pytest.raises(ValueError, match="Role conflict"):
        build_store_provenance_record(
            "vm",
            "kuzu_cpg",
            "7ffc45a",
            341905794,
            "deadbeef",
            role="l3_cross_protocol_dual_graph",
        )

    expected = build_store_provenance_record("vm", "kuzu_cpg", "7ffc45a", 341905794, "abc123digest")
    db_path = tmp_path / "prov_cpg.db"
    eng = KuzuCpgEngine(db_path=str(db_path), reset_existing=True, read_only=False)
    try:
        eng.record_store_provenance("vm", "kuzu_cpg", "7ffc45a", 341905794, "abc123digest")
        observed = eng.read_store_provenance("vm", "kuzu_cpg")
    finally:
        eng.close()

    assert validate_store_provenance_readback(expected, observed)["status"] == "MATCH"
    assert validate_store_provenance_readback(expected, None)["status"] == "MISSING"
    assert (
        validate_store_provenance_readback(expected, observed, edge_or_store_present=False)["status"]
        == "MISSING"
    )
    assert (
        validate_store_provenance_readback(expected, {**observed, "checkpoint": 339738000})["status"]
        == "STALE"
    )
    assert (
        validate_store_provenance_readback(expected, {**observed, "revision": "old_rev"})["status"]
        == "STALE"
    )
    assert (
        validate_store_provenance_readback(expected, {**observed, "digest": "tampered"})["status"]
        == "MISMATCH"
    )
    assert (
        validate_store_provenance_readback(expected, {**observed, "host_id": "jetson"})["status"]
        == "MISMATCH"
    )


def test_pkg22_cloud_ops_agent_metrics_cpu_fix_valid_yaml() -> None:
    cfg_path = REPO_ROOT / "config" / "cloud-ops-agent-config.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    assert isinstance(cfg, dict)

    metrics = cfg["metrics"]
    assert metrics["receivers"]["hostmetrics"]["collection_interval"] == "120s"
    scrape_cfgs = metrics["receivers"]["prometheus_metrics"]["config"]["scrape_configs"]
    assert all(sc["scrape_interval"] == "120s" for sc in scrape_cfgs)

    proc = metrics["processors"]["exclude_process_metrics"]
    assert proc["type"] == "exclude_metrics"
    assert "agent.googleapis.com/processes/*" in proc["metrics_pattern"]
    assert metrics["service"]["pipelines"] == {}  # No export despite declared receivers.
    targets = {target for job in scrape_cfgs for static in job["static_configs"] for target in static["targets"]}
    assert {"127.0.0.1:9090", "127.0.0.1:9101"} <= targets


def test_pkg22_reset_existing_rejects_production_and_non_test_temp_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine

    # No DB file or lock is opened/created on rejected paths.
    production = tmp_path / "movy_engine" / "kuzu_cpg.db"
    with pytest.raises(RuntimeError, match="^PRODUCTION_DB_RESET_FORBIDDEN$"):
        KuzuCpgEngine(db_path=str(production), reset_existing=True)
    assert not production.parent.exists()

    for path in (
        REPO_ROOT / "data" / "memory" / "kuzu_cpg.db",
        Path("/mnt/disks/shadow-data/movy_engine/kuzu_cpg.db"),
        Path("/tmp/not-pytest/kuzu_cpg.db"),
    ):
        with pytest.raises(RuntimeError, match="^PRODUCTION_DB_RESET_FORBIDDEN$"):
            KuzuCpgEngine(db_path=str(path), reset_existing=True)

    # Symlinked pytest-looking temp roots cannot redirect resets outside pytest.
    monkeypatch.setattr("edge_memory.kuzu_cpg_engine.tempfile.gettempdir", lambda: str(tmp_path))
    with pytest.raises(RuntimeError, match="^PRODUCTION_DB_RESET_FORBIDDEN$"):
        KuzuCpgEngine(db_path=str(tmp_path / "pytest-of-user" / "pytest-0" / "cpg.db"), reset_existing=True)


def test_pkg22_ucb_and_bayes_harmonization_with_rust_scheduler() -> None:
    from src.sui_audit_workflow.scheduler import (
        CANONICAL_BAYES_FPR,
        CANONICAL_BAYES_PRIOR,
        CANONICAL_BAYES_SENSITIVITY,
        CANONICAL_GATE_B_THRESHOLD,
        CANONICAL_REWARD_WEIGHTS,
        CANONICAL_UCB_GAMMA,
        Ucb1Bandit,
        compute_grounded_execution_reward,
        compute_measured_reward,
        compute_two_witness_posterior,
    )

    assert CANONICAL_UCB_GAMMA == 0.95
    assert Ucb1Bandit().gamma == 0.95
    assert CANONICAL_REWARD_WEIGHTS == (0.35, 0.25, 0.30, -0.10)
    assert CANONICAL_GATE_B_THRESHOLD == 0.9346

    measured = compute_measured_reward(
        coverage_delta_bps=10_000,
        smt_ig_bits=64.0,
        has_orthogonal_witness=True,
        duration_ms=500,
        budget_ms=1000,
        fp_penalty=0.0,
    )
    assert abs(measured - 0.85) < 1e-12

    assert (
        compute_grounded_execution_reward(
            "Completed", 0, "NotApplicable", "TARGET_BOUND_COMPANION_SPEC", True, 5000, 32.0, 100, 1000
        )
        == 0.0
    )
    assert (
        compute_grounded_execution_reward(
            "Completed", 0, "Confirmed", "MODEL_TEMPLATE_UNGROUNDED", True, 5000, 32.0, 100, 1000
        )
        == 0.0
    )
    assert (
        compute_grounded_execution_reward(
            "Completed", 0, "Confirmed", "TARGET_BOUND_COMPANION_SPEC", False, 5000, 32.0, 100, 1000
        )
        == 0.0
    )

    posterior = compute_two_witness_posterior(
        CANONICAL_BAYES_PRIOR,
        CANONICAL_BAYES_SENSITIVITY,
        CANONICAL_BAYES_FPR,
        CANONICAL_BAYES_SENSITIVITY,
        CANONICAL_BAYES_FPR,
    )
    assert abs(posterior - 0.9346153846153846) < 1e-12
    assert posterior >= CANONICAL_GATE_B_THRESHOLD
