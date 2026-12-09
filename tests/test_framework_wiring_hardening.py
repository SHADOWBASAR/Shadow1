"""Targeted regression tests for framework wiring hardening tasks 1-7."""

from __future__ import annotations

from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))


def test_adk_verifier_forwards_protocol_graph_and_prior_verdicts() -> None:
    from sui_audit_workflow.adk_canonical_pipeline import (
        AgentParameters,
        VerifierAgent,
        VerifierParameters,
    )

    verifier = VerifierAgent(
        AgentParameters("VerifierAgent", ["sui_move_prove", "z3_cvc5_smt"]),
        VerifierParameters(
            invariants=["inv_reserve_solvency_conservation"],
            spec_targets=["repay_with_oracle_check"],
        ),
    )

    res_scoped = verifier.verify_specifications(
        target_protocol="NAVI_Prime",
        anomaly_data={"package_id": "0xee00", "target_function": "repay_with_oracle_check"},
        prior_verdicts=[
            {
                "invariant_id": "INV-ORACLE-LAG",
                "invariant_name": "Oracle Staleness Guard",
                "domains": ["oracle", "lending"],
            }
        ],
        graph_context=[
            {"query_id": "W1", "protocol": "NAVI_Prime", "row_count": 3, "sample": [{"id": "n1"}]}
        ],
    )
    assert res_scoped["protocol_filter_fallback"] is False
    assert res_scoped["protocol_matched_proofs"] >= 1
    assert res_scoped["proofs_executed"] <= res_scoped["total_runner_proofs"]
    assert res_scoped["prior_verdicts_applied"] is True
    assert res_scoped["prior_invariant_ids"] == ["INV-ORACLE-LAG"]
    assert res_scoped["graph_context_applied"] is True
    assert res_scoped["graph_query_ids"] == ["W1"]

    res_empty_ctx = verifier.verify_specifications(
        target_protocol="UnknownProtocolXYZ",
        anomaly_data={"package_id": "0x0", "target_function": "noop"},
        prior_verdicts=[],
        graph_context=[{}],
    )
    assert res_empty_ctx["protocol_filter_fallback"] is True
    assert res_empty_ctx["prior_verdicts_applied"] is False
    assert res_empty_ctx["graph_context_applied"] is False


def test_inspect_all_frameworks_tolerates_unreadable_search_prefix() -> None:
    from sui_audit_workflow.real_framework_runner import RealFrameworkRunner

    real_is_file = Path.is_file

    def is_file_raising_for_root(self: Path) -> bool:
        if self.as_posix().startswith("/root/"):
            raise PermissionError(13, "Permission denied", self.as_posix())
        return real_is_file(self)

    with mock.patch("shutil.which", return_value=None), mock.patch.object(
        Path, "is_file", is_file_raising_for_root
    ):
        frameworks = RealFrameworkRunner().inspect_all_frameworks()

    assert "movy" in frameworks


def test_framework_matrix_has_no_dead_mad_ai_decompiler() -> None:
    from sui_audit_workflow.framework_execution_matrix import FRAMEWORK_EXECUTION_MATRIX

    assert "shadow_mad_ai_engine" not in FRAMEWORK_EXECUTION_MATRIX
    for spec in FRAMEWORK_EXECUTION_MATRIX.values():
        assert "mad_ai_decompiler" not in spec.binary_path
        assert "shadow_mad_ai_engine" not in spec.downstream_consumers


def test_asi_arch_swarm_gates_bounty_score_on_fork_and_extraction(tmp_path: Path) -> None:
    from sui_audit_workflow.asi_arch_swarm import ASIArchSwarmCoordinator

    swarm = ASIArchSwarmCoordinator(
        db_path=tmp_path / "swarm.db",
        feedback_json_path=tmp_path / "cognee.json",
    )
    try:
        unreproduced = swarm.ingest_raw_framework_outputs(
            {
                "movy": {"invariant_breaches": [{"breach_id": "B-1"}]},
                "parallax": {"total_anomalous_extraction_usd": 0.0, "reproduced_on_fork": False},
                "prover": {"counterexample_trace": "sat trace"},
            },
            target_mission="MISSION-GATE-0",
            record_bandit_reward=False,
        )
        finding_unrepro = unreproduced["composed_findings"][0]
        assert finding_unrepro["verified_on_fork"] is False
        assert finding_unrepro["bounty_score"] == 0.0
        assert finding_unrepro["bounty_score_gated_reason"] == "requires_reproduced_on_fork_and_positive_extraction"

        reproduced_zero_ext = swarm.ingest_raw_framework_outputs(
            {
                "movy": {"invariant_breaches": [{"breach_id": "B-2"}]},
                "parallax": {"total_anomalous_extraction_usd": 0.0, "reproduced_on_fork": True},
            },
            target_mission="MISSION-GATE-1",
            record_bandit_reward=False,
        )
        assert reproduced_zero_ext["composed_findings"][0]["verified_on_fork"] is False
        assert reproduced_zero_ext["composed_findings"][0]["bounty_score"] == 0.0

        verified = swarm.ingest_raw_framework_outputs(
            {
                "movy": {"invariant_breaches": [{"breach_id": "B-3"}]},
                "parallax": {"total_anomalous_extraction_usd": 2500.0, "reproduced_on_fork": True},
                "prover": {"counterexample_trace": "sat trace"},
            },
            target_mission="MISSION-GATE-2",
            record_bandit_reward=False,
        )
        finding_ok = verified["composed_findings"][0]
        assert finding_ok["verified_on_fork"] is True
        assert finding_ok["bounty_score"] >= 0.90
        assert finding_ok["bounty_score_gated_reason"] is None
    finally:
        swarm.close()


def test_mcp_verified_bounty_graph_uses_real_context_and_readonly_telemetry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sui_audit_workflow.mcp_server as mcp_server
    from sui_audit_workflow.memory_graph import Neo4jMirrorBridge, SophiaEpisodicMemory

    db_path = tmp_path / "sophia.db"
    mem = SophiaEpisodicMemory(db_path=db_path)
    mem.record_episode(
        topology_hash="abc123",
        invariant_id="INV-NAVI-DUST",
        target_descriptor="NAVI_Prime::entry_borrow",
        verdict="dead_end_refuted",
        confidence=0.95,
        notes="Refuted in test",
    )
    mem._conn.close()

    monkeypatch.setattr(mcp_server, "_resolve_active_sophia_sqlite_path", lambda: db_path)

    # Online mocked Neo4j returning 1 known protocol + 1 unknown protocol
    class _FakeBridge:
        def __init__(self, memory=None):
            self.failover_active = False

        def get_verified_bounties(self, limit=10):
            return [
                {
                    "finding_id": "FIND-REAL-1",
                    "protocol_name": "NAVI_Prime",
                    "function_name": "entry_borrow",
                    "primary_tool": "Movy_v0.0.4",
                    "independent_tool": "Z3_SMT",
                    "checkpoint_seq": 339738000,
                    "delta_accum_net": 50000.0,
                },
                {
                    "finding_id": "FIND-REAL-2",
                    "protocol_name": "CustomProto",
                    "function_name": "custom_fn",
                    "primary_tool": "Movy_v0.0.4",
                    "independent_tool": "CVC5_SMT",
                    "checkpoint_seq": 339738001,
                    "delta_accum_net": 1000.0,
                },
            ]

        def close(self):
            pass

    monkeypatch.setattr("sui_audit_workflow.memory_graph.Neo4jMirrorBridge", _FakeBridge)
    res_online = mcp_server.get_live_verified_bounty_and_framework_graph(limit=5)
    assert res_online["framework_logic_status"]["status"] == "VERIFIED_ONLINE"
    assert res_online["framework_logic_status"]["sophia_sqlite_available"] is True
    assert res_online["framework_logic_status"]["anti_fp_gate_5stage_passed"] is True

    navi_pkt = res_online["verified_candidates"][0]["minimal_ai_context_packet"]
    assert "0xnavi_prime::pool::Pool" not in navi_pkt["relevant_graph_neighborhood"]["shared_objects"]
    assert "NAVI_Prime::entry_borrow::INV-NAVI-DUST" in navi_pkt["sophia_trajectory_and_negative_cache"]["refuted_dead_ends"]
    assert "single_ptb_gas_mist_underflow" not in navi_pkt["sophia_trajectory_and_negative_cache"]["refuted_dead_ends"]

    custom_pkt = res_online["verified_candidates"][1]["minimal_ai_context_packet"]
    assert custom_pkt["relevant_graph_neighborhood"]["shared_objects"] == []
    assert custom_pkt["sophia_trajectory_and_negative_cache"]["refuted_dead_ends"] == []

    # Telemetry endpoint reads SQLite strictly read-only without creating missing files
    ro_res = mcp_server.get_live_vm_and_belobog_telemetry(include_graph_storage_status=True)
    sqlite_stat = ro_res["storage_and_graph_mesh"]["sophia_iii_and_cognee_sqlite"]
    assert sqlite_stat["exists"] is True
    assert sqlite_stat["read_only"] is True
    assert sqlite_stat["sophia_episodes_count"] == 1

    missing_db = tmp_path / "does_not_exist.db"
    monkeypatch.setattr(mcp_server, "_resolve_active_sophia_sqlite_path", lambda: missing_db)
    missing_res = mcp_server.get_live_vm_and_belobog_telemetry(include_graph_storage_status=True)
    assert missing_res["storage_and_graph_mesh"]["sophia_iii_and_cognee_sqlite"]["status"] == "OFFLINE_MISSING"
    assert not missing_db.exists()


def test_mcp_run_heavy_verification_parallax_probe_honesty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import shutil
    import subprocess
    import sui_audit_workflow.mcp_server as mcp_server
    from sui_audit_workflow.asi_arch_swarm import ASIArchSwarmCoordinator
    from sui_audit_workflow.real_framework_runner import RealFrameworkRunner

    iso_swarm = ASIArchSwarmCoordinator(
        db_path=tmp_path / "swarm_heavy.db",
        feedback_json_path=tmp_path / "cognee_heavy.json",
    )
    monkeypatch.setattr(mcp_server, "get_swarm", lambda: iso_swarm)
    try:
        # Offline endpoint (non-isolated) reports ENDPOINT_UNAVAILABLE honestly
        monkeypatch.setattr(
            RealFrameworkRunner,
            "probe_parallax_endpoints",
            staticmethod(lambda *a, **kw: {"any_online": False, "ports": {"9002": {"listening": False}}}),
        )
        res_off = mcp_server.run_heavy_verification_pipeline(
            pipeline_mode="z3_formal_proofs",
            target_protocol="NAVI_Prime",
            defect_class="E1_F2_F1",
            isolated_data_dir=None,
        )
        assert res_off["data_provenance"]["parallax_status"] == "ENDPOINT_UNAVAILABLE"
        assert res_off["data_provenance"]["live_fork_replay_executed"] is False

        # Online mocked endpoint + grpcurl probes real gRPC services
        monkeypatch.setattr(
            RealFrameworkRunner,
            "probe_parallax_endpoints",
            staticmethod(lambda *a, **kw: {"any_online": True, "ports": {"9002": {"listening": True, "status": "ONLINE"}}}),
        )
        monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/grpcurl" if name == "grpcurl" else None)
        monkeypatch.setattr(
            subprocess,
            "run",
            lambda *a, **kw: SimpleNamespace(returncode=0, stdout="sui.rpc.v2.ReplayService\n", stderr=""),
        )
        res_on = mcp_server.run_heavy_verification_pipeline(
            pipeline_mode="z3_formal_proofs",
            target_protocol="NAVI_Prime",
            defect_class="E1_F2_F1",
            isolated_data_dir=None,
        )
        assert res_on["data_provenance"]["parallax_status"] == "ONLINE_RPC_PROBED"
        assert res_on["framework_signals_ingested"]["composed_findings"][0]["bounty_score"] == 0.0
    finally:
        iso_swarm.close()


def test_prometheus_exporter_graph_metrics_alignment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import scripts.monitoring.shadow_prometheus_exporter as exp

    sophia_db = tmp_path / "asi_arch_memory.db"
    with sqlite3.connect(sophia_db) as conn:
        conn.execute("CREATE TABLE domain_patterns (id INTEGER)")
        conn.execute("CREATE TABLE cognee_fp_penalties (id INTEGER)")
        conn.execute("CREATE TABLE sophia_episodes (id INTEGER)")
        conn.execute("CREATE TABLE multi_defect_combinations (id INTEGER)")
        conn.execute("CREATE TABLE verified_findings_v4 (id INTEGER)")
        conn.execute("CREATE TABLE graph_nodes (id INTEGER)")
        conn.execute("CREATE TABLE graph_edges (id INTEGER)")
        conn.executemany("INSERT INTO graph_nodes VALUES (?)", [(1,), (2,), (3,)])
        conn.executemany("INSERT INTO graph_edges VALUES (?)", [(1,), (2,)])

    unified_db = tmp_path / "shadow_unified_graph.sqlite3"
    with sqlite3.connect(unified_db) as conn:
        conn.execute("CREATE TABLE contract (id INTEGER)")
        conn.execute("CREATE TABLE function (id INTEGER)")
        conn.execute("CREATE TABLE function_call (id INTEGER)")
        conn.execute("CREATE TABLE move_struct (id INTEGER)")
        conn.execute("INSERT INTO contract VALUES (1)")
        conn.executemany("INSERT INTO function VALUES (?)", [(1,), (2,)])
        conn.executemany("INSERT INTO function_call VALUES (?)", [(1,), (2,), (3,), (4,)])
        conn.execute("INSERT INTO move_struct VALUES (1)")

    monkeypatch.setattr(exp, "SOPHIA_DB", str(sophia_db))
    monkeypatch.setattr(exp, "SHADOW_UNIFIED_SQLITE", str(unified_db))
    monkeypatch.setattr(exp, "MOVY_DIR", str(tmp_path / "movy_runs"))
    monkeypatch.setattr(exp, "probe_neo4j_metrics", lambda: (29, 13, 5))
    monkeypatch.setattr(exp, "check_socket", lambda host, port: 1 if port == 7687 else 0)
    monkeypatch.setattr(exp, "probe_cli_ok", lambda *a, **kw: 0)
    monkeypatch.setattr(exp, "probe_cvlm_available", lambda *a, **kw: 0)
    monkeypatch.setattr(exp, "cached_call", lambda *a, **kw: 0)
    monkeypatch.setattr(exp, "get_dir_size_cached", lambda *a, **kw: 0)
    monkeypatch.setattr(exp.subprocess, "check_output", lambda *a, **kw: "")

    text = exp.get_metrics_text()
    samples = {
        line.split()[0]: line.split()[1]
        for line in text.splitlines()
        if line and not line.startswith("#") and "{" not in line
    }
    assert samples["sqlite_graph_nodes"] == "3"
    assert samples["sqlite_graph_edges"] == "2"
    assert samples["sqlite_unified_cfg_nodes"] == "4"
    assert samples["sqlite_unified_cfg_edges"] == "4"
    assert samples["shadow_kuzu_cfg_nodes"] == "4"
    assert samples["shadow_kuzu_cfg_edges"] == "4"
    assert samples["neo4j_dual_graph_nodes"] == "5"
    assert samples["neo4j_relationships"] == "13"
    assert samples["shadow_neo4j_nodes_total"] == "29"
    assert samples["shadow_neo4j_dual_graph_nodes"] == "5"


def test_jetson_daemon_status_report_derives_from_probes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from edge_memory.jetson_shadow_daemon import JetsonShadowDaemon

    with JetsonShadowDaemon(base_dir=str(tmp_path / "jetson"), neo4j_hosts=[]) as daemon:
        # Mock degraded state (no neo4j, no /proc/meminfo on Windows)
        monkeypatch.setattr(daemon, "get_system_ram_metrics", lambda: {"error": "no /proc/meminfo"})
        daemon.neo4j_driver = None
        rep_deg = daemon.status_report()
        assert rep_deg["status"] == "DEGRADED"
        assert rep_deg["neo4j_connected"] is False
        assert rep_deg["probes"]["ram_probe_ok"] is False

        # Mock full ONLINE state
        daemon.kuzu = SimpleNamespace(conn=SimpleNamespace(execute=lambda q: SimpleNamespace(get_next=lambda: [1])))
        daemon.neo4j_driver = SimpleNamespace(verify_connectivity=lambda: None)
        monkeypatch.setattr(daemon, "get_system_ram_metrics", lambda: {"jetson_ram_budget_compliant": True})
        rep_ok = daemon.status_report()
        assert rep_ok["status"] == "ONLINE"
        assert rep_ok["probes"]["kuzu_connected"] is True
        assert rep_ok["probes"]["neo4j_connected"] is True
        assert rep_ok["probes"]["ram_budget_compliant"] is True

        # Mock full OFFLINE state
        daemon.kuzu = SimpleNamespace(conn=None)
        daemon.neo4j_driver = None
        daemon.sophia = SimpleNamespace(get_statistics=lambda: (_ for _ in ()).throw(RuntimeError("db closed")))
        rep_off = daemon.status_report()
        assert rep_off["status"] == "OFFLINE"


def test_vuln_lake_ingest_is_repo_relative_and_idempotent_merge() -> None:
    import cloud_platform.vuln_intelligence_lake_ingest as lake
    from google.cloud import bigquery

    src_text = Path(lake.__file__).read_text(encoding="utf-8")
    assert "C:\\Users\\User" not in src_text
    assert "CREATE OR REPLACE TABLE" not in src_text
    assert lake.REPO_ROOT == REPO_ROOT

    queries: list[str] = []
    deleted: list[str] = []
    loaded: list[tuple[str, int]] = []

    class _Done:
        def result(self):
            return None

    class _FakeClient:
        def query(self, sql: str):
            queries.append(sql)
            return _Done()

        def load_table_from_json(self, rows, dest, job_config=None):
            loaded.append((dest, len(rows)))
            return _Done()

        def delete_table(self, table_id: str, not_found_ok: bool = False):
            deleted.append(table_id)

    count = lake.merge_rows_idempotent(
        _FakeClient(),
        "vuln_lake_test",
        "id STRING NOT NULL, val INT64",
        [bigquery.SchemaField("id", "STRING", mode="REQUIRED"), bigquery.SchemaField("val", "INT64")],
        key_columns=("id",),
        all_columns=("id", "val"),
        rows=[{"id": "K1", "val": 1}],
    )
    assert count == 1
    assert any("CREATE TABLE IF NOT EXISTS" in q for q in queries)
    assert any("MERGE `shadow-511912.shadow_asi_arch.vuln_lake_test` T" in q for q in queries)
    assert len(loaded) == 1 and loaded[0][1] == 1
    assert len(deleted) == 1
