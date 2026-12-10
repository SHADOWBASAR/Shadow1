"""CA2 Edge/Cloud Telemetry & CA3 4-Maps Schema/Consumer Contract Tests."""

from __future__ import annotations

import io
import json
import re
import socket
import subprocess
import urllib.error
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

import cloud_platform.jetson_and_vm_edge_bridge as edge_bridge
from sui_audit_workflow.cartography_and_4maps import (
    CAUSAL_EDGE_TYPES,
    TEMPORAL_WINDOWS,
    FourMapSnapshot,
    MathematicalCartographer,
)
from sui_audit_workflow.memory_graph import CogneePropertyGraph, SophiaEpisodicMemory
from sui_audit_workflow.nonlinear_graph_engine import NonlinearGraphEngine

REPO_ROOT = Path(__file__).resolve().parents[1]


class _FakeHTTPResponse:
    def __init__(self, payload: bytes, status: int = 200) -> None:
        self._payload = payload
        self.status = status

    def read(self) -> bytes:
        return self._payload

    def getcode(self) -> int:
        return self.status

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        return False


class _FakeSocket:
    def __init__(self, connect_results: list[int | BaseException]) -> None:
        self._results = connect_results
        self.closed = False

    def settimeout(self, timeout: float) -> None:
        return None

    def connect_ex(self, addr: tuple[str, int]) -> int:
        item = self._results.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    def close(self) -> None:
        self.closed = True


# ---------------------------------------------------------------------------
# CA2: Measured vs. Configured vs. Unknown Edge/Cloud Telemetry
# ---------------------------------------------------------------------------


def test_ca2_local_pc_cockpit_measured_ram_and_no_fixed_16gb_or_online(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(edge_bridge, "_measure_system_ram_bytes", lambda: 32 * 1024**3)
    res = edge_bridge.inspect_local_pc_cockpit()

    assert res["ram_gb"] == 32.0
    assert res["measured"]["ram_gb"] == 32.0
    assert res["measured"]["ram_total_bytes"] == 32 * 1024**3
    assert res["measured"]["python_process_active"] is True
    assert res["status"] == "unknown"
    assert res["unknown"]["status"] == "cockpit_services_not_probed"
    assert "role" in res["configured"]
    assert "role" not in res["measured"]

    monkeypatch.setattr(edge_bridge, "_measure_system_ram_bytes", lambda: None)
    unmeasured = edge_bridge.inspect_local_pc_cockpit()
    assert unmeasured["ram_gb"] == "unknown"
    assert "ram_gb" in unmeasured["unknown"]
    assert "ram_gb" not in unmeasured["measured"]
    assert unmeasured["status"] == "unknown"


def test_ca2_cloud_run_health_preserves_explicit_false_without_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = json.dumps(
        {
            "status": "healthy",
            "service": "shadow-adk-swarm",
            "version": "4.0.0",
            "z3_installed": False,
            "capabilities": ["z3_smt_bitvector_prover"],
            "gcp_cloud_bridge_loaded": False,
        }
    ).encode("utf-8")

    monkeypatch.setattr(
        edge_bridge.urllib.request,
        "urlopen",
        lambda req, timeout=8: _FakeHTTPResponse(payload, status=200),
    )

    res = edge_bridge.inspect_cloud_run_swarm()
    assert res["status"] == "healthy"
    assert res["z3_installed"] is False
    assert res["capabilities"] == ["z3_smt_bitvector_prover"]
    assert res["measured"]["z3_installed"] is False
    assert res["measured"]["gcp_cloud_bridge_loaded"] is False
    assert res["measured"]["http_status"] == 200
    assert res["unknown"] == {}
    assert res["configured"]["health_endpoint"] == f"{edge_bridge.CLOUD_RUN_SWARM_URL}/health"


@pytest.mark.parametrize(
    "raw_body, expected_status, expected_z3, expected_caps",
    [
        (b"{}", "unknown", "unknown", "unknown"),
        (b'{"service": "shadow-adk-swarm"}', "unknown", "unknown", "unknown"),
        (b'{"status": "healthy"}', "healthy", "unknown", "unknown"),
        (b'{"z3_installed": false}', "unknown", False, "unknown"),
        (b'{"status": null, "z3_installed": "yes", "capabilities": "all"}', "unknown", "unknown", "unknown"),
        (b"<html>502 Bad Gateway</html>", "unknown", "unknown", "unknown"),
        (b"", "unknown", "unknown", "unknown"),
        (b'["unexpected_list"]', "unknown", "unknown", "unknown"),
    ],
)
def test_ca2_cloud_run_health_partial_and_malformed_responses_become_unknown(
    monkeypatch: pytest.MonkeyPatch,
    raw_body: bytes,
    expected_status: str,
    expected_z3: Any,
    expected_caps: Any,
) -> None:
    monkeypatch.setattr(
        edge_bridge.urllib.request,
        "urlopen",
        lambda req, timeout=8: _FakeHTTPResponse(raw_body, status=200),
    )

    res = edge_bridge.inspect_cloud_run_swarm()
    assert res["status"] == expected_status
    assert res["z3_installed"] == expected_z3
    assert res["capabilities"] == expected_caps

    if expected_status == "unknown":
        assert "status" in res["unknown"]
        assert "status" not in res["measured"]
    if expected_z3 == "unknown":
        assert "z3_installed" in res["unknown"]
        assert "z3_installed" not in res["measured"]
    if expected_caps == "unknown":
        assert "capabilities" in res["unknown"]
        assert "capabilities" not in res["measured"]


def test_ca2_cloud_run_health_timeout_http_error_and_unreachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _raise_timeout(req: Any, timeout: float = 8) -> Any:
        raise urllib.error.URLError(socket.timeout("timed out"))

    monkeypatch.setattr(edge_bridge.urllib.request, "urlopen", _raise_timeout)
    timeout_res = edge_bridge.inspect_cloud_run_swarm()
    assert timeout_res["status"] == "unknown"
    assert timeout_res["z3_installed"] == "unknown"
    assert timeout_res["capabilities"] == "unknown"
    assert timeout_res["measured"]["timed_out"] is True
    assert timeout_res["unknown"]["status"] == "timeout"

    def _raise_http_503(req: Any, timeout: float = 8) -> Any:
        raise urllib.error.HTTPError(
            req.full_url, 503, "Service Unavailable", hdrs=None, fp=io.BytesIO(b"")
        )

    monkeypatch.setattr(edge_bridge.urllib.request, "urlopen", _raise_http_503)
    http_res = edge_bridge.inspect_cloud_run_swarm()
    assert http_res["status"] == "HTTP_ERROR"
    assert http_res["z3_installed"] == "unknown"
    assert http_res["measured"]["http_status"] == 503

    def _raise_conn_refused(req: Any, timeout: float = 8) -> Any:
        raise urllib.error.URLError(ConnectionRefusedError("refused"))

    monkeypatch.setattr(edge_bridge.urllib.request, "urlopen", _raise_conn_refused)
    unreach_res = edge_bridge.inspect_cloud_run_swarm()
    assert unreach_res["status"] == "UNREACHABLE"
    assert unreach_res["z3_installed"] == "unknown"
    assert unreach_res["measured"]["http_reachable"] is False


def test_ca2_gcp_vm_probe_missing_tool_timeout_malformed_and_partial(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(edge_bridge.shutil, "which", lambda name: None)

    def _raise_missing(*args: Any, **kwargs: Any) -> Any:
        raise FileNotFoundError("gcloud missing")

    monkeypatch.setattr(edge_bridge.subprocess, "run", _raise_missing)
    missing_res = edge_bridge.probe_gcp_vm_shadow_control()
    assert missing_res["status"] == "unknown"
    assert missing_res["network_ip"] == "unknown"
    assert missing_res["unknown"]["status"] == "missing_tool:gcloud"

    def _raise_timeout(*args: Any, **kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired(cmd="gcloud", timeout=8)

    monkeypatch.setattr(edge_bridge.subprocess, "run", _raise_timeout)
    to_res = edge_bridge.probe_gcp_vm_shadow_control()
    assert to_res["status"] == "unknown"
    assert to_res["network_ip"] == "unknown"
    assert to_res["unknown"]["status"] == "timeout"

    monkeypatch.setattr(
        edge_bridge.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a[0], 0, stdout="{bad json", stderr=""),
    )
    bad_json_res = edge_bridge.probe_gcp_vm_shadow_control()
    assert bad_json_res["status"] == "unknown"
    assert bad_json_res["network_ip"] == "unknown"
    assert bad_json_res["unknown"]["status"] == "malformed_json"

    monkeypatch.setattr(
        edge_bridge.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(
            a[0], 0, stdout='{"status": "TERMINATED", "networkInterfaces": []}', stderr=""
        ),
    )
    partial_res = edge_bridge.probe_gcp_vm_shadow_control()
    assert partial_res["status"] == "TERMINATED"
    assert partial_res["network_ip"] == "unknown"
    assert partial_res["measured"]["status"] == "TERMINATED"
    assert "network_ip" not in partial_res["measured"]
    assert partial_res["configured"]["project"] == "shadow-511912"

    monkeypatch.setattr(
        edge_bridge.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a[0], 0, stdout="{}", stderr=""),
    )
    empty_res = edge_bridge.probe_gcp_vm_shadow_control()
    assert empty_res["status"] == "unknown"
    assert empty_res["network_ip"] == "unknown"


def test_ca2_jetson_probe_ssh_missing_timeout_failure_success_and_offline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(edge_bridge.shutil, "which", lambda name: None)

    # TCP open + ssh binary missing -> reachable=True, status="unknown"
    monkeypatch.setattr(edge_bridge.socket, "socket", lambda *a, **kw: _FakeSocket([0]))
    monkeypatch.setattr(
        edge_bridge.subprocess,
        "run",
        lambda *a, **kw: (_ for _ in ()).throw(FileNotFoundError("ssh missing")),
    )
    res_missing = edge_bridge.probe_jetson_orin_nano(host="192.168.178.36")
    assert res_missing["reachable"] is True
    assert res_missing["ssh_verified"] == "unknown"
    assert res_missing["status"] == "unknown"
    assert res_missing["unknown"]["ssh_verified"] == "missing_tool:ssh"

    # TCP open + ssh timeout -> status="unknown"
    monkeypatch.setattr(edge_bridge.socket, "socket", lambda *a, **kw: _FakeSocket([0]))
    monkeypatch.setattr(
        edge_bridge.subprocess,
        "run",
        lambda *a, **kw: (_ for _ in ()).throw(subprocess.TimeoutExpired("ssh", 5)),
    )
    res_to = edge_bridge.probe_jetson_orin_nano(host="192.168.178.36")
    assert res_to["reachable"] is True
    assert res_to["status"] == "unknown"
    assert res_to["unknown"]["ssh_verified"] == "timeout"

    # TCP open + ssh exit 255 -> TCP_OPEN_SSH_FAILED
    monkeypatch.setattr(edge_bridge.socket, "socket", lambda *a, **kw: _FakeSocket([0]))
    monkeypatch.setattr(
        edge_bridge.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a[0], 255, stdout="", stderr="Permission denied"),
    )
    res_fail = edge_bridge.probe_jetson_orin_nano(host="192.168.178.36")
    assert res_fail["reachable"] is True
    assert res_fail["ssh_verified"] is False
    assert res_fail["status"] == "TCP_OPEN_SSH_FAILED"

    # TCP open + ssh success -> ONLINE_EDGE_WORKER with parsed metrics
    monkeypatch.setattr(edge_bridge.socket, "socket", lambda *a, **kw: _FakeSocket([0]))
    ssh_stdout = "Linux jetson 5.15.136-tegra aarch64\nMem: 7620 1240 4100 12 2280 6100\n"
    monkeypatch.setattr(
        edge_bridge.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a[0], 0, stdout=ssh_stdout, stderr=""),
    )
    res_ok = edge_bridge.probe_jetson_orin_nano(host="192.168.178.36")
    assert res_ok["reachable"] is True
    assert res_ok["ssh_verified"] is True
    assert res_ok["status"] == "ONLINE_EDGE_WORKER"
    assert res_ok["measured"]["ram_total_mb"] == 7620
    assert "tegra" in res_ok["measured"]["host_os"]

    # Both LAN & USB TCP connect timed out -> reachable=False, status="unknown", latency_ms="unknown"
    timeout_rc = sorted(edge_bridge._TIMEOUT_ERRNOS)[0]
    timeout_queue = [timeout_rc, timeout_rc]
    monkeypatch.setattr(
        edge_bridge.socket,
        "socket",
        lambda *a, **kw: _FakeSocket(timeout_queue),
    )
    res_offline_to = edge_bridge.probe_jetson_orin_nano(host="192.168.178.36")
    assert res_offline_to["reachable"] is False
    assert res_offline_to["latency_ms"] == "unknown"
    assert res_offline_to["status"] == "unknown"
    assert res_offline_to["unknown"]["tcp_reachable"] == "timeout"
    assert len(timeout_queue) == 0

    # LAN refused + USB fallback refused -> STANDBY_UNPLUGGED_FALLBACK_ACTIVE
    refused_rc = sorted(edge_bridge._CONNECTION_REFUSED_ERRNOS)[0]
    refused_queue = [refused_rc, refused_rc]
    monkeypatch.setattr(
        edge_bridge.socket,
        "socket",
        lambda *a, **kw: _FakeSocket(refused_queue),
    )
    res_offline_ref = edge_bridge.probe_jetson_orin_nano(host="192.168.178.36")
    assert res_offline_ref["reachable"] is False
    assert res_offline_ref["latency_ms"] == "unknown"
    assert res_offline_ref["status"] == "STANDBY_UNPLUGGED_FALLBACK_ACTIVE"
    assert len(refused_queue) == 0


def test_ca2_ubuntu_neo4j_probe_distinguishes_tcp_online_offline_and_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refused_rc = sorted(edge_bridge._CONNECTION_REFUSED_ERRNOS)[0]
    timeout_rc = sorted(edge_bridge._TIMEOUT_ERRNOS)[0]

    partial_open_queue = [0, refused_rc]
    monkeypatch.setattr(
        edge_bridge.socket,
        "socket",
        lambda *a, **kw: _FakeSocket(partial_open_queue),
    )
    ok_res = edge_bridge.probe_ubuntu_neo4j()
    assert ok_res["status"] == "TCP_ONLINE"
    assert ok_res["bolt_reachable"] is True
    assert ok_res["http_reachable"] is False
    assert ok_res["unknown"]["cypher_service_health"] == "not_probed_tcp_only"
    assert len(partial_open_queue) == 0

    offline_queue = [refused_rc, refused_rc]
    monkeypatch.setattr(
        edge_bridge.socket,
        "socket",
        lambda *a, **kw: _FakeSocket(offline_queue),
    )
    off_res = edge_bridge.probe_ubuntu_neo4j()
    assert off_res["status"] == "OFFLINE"
    assert off_res["bolt_reachable"] is False
    assert off_res["http_reachable"] is False
    assert len(offline_queue) == 0

    timeout_queue = [timeout_rc, timeout_rc]
    monkeypatch.setattr(
        edge_bridge.socket,
        "socket",
        lambda *a, **kw: _FakeSocket(timeout_queue),
    )
    to_res = edge_bridge.probe_ubuntu_neo4j()
    assert to_res["status"] == "unknown"
    assert to_res["bolt_reachable"] == "unknown"
    assert to_res["http_reachable"] == "unknown"
    assert to_res["unknown"]["bolt_reachable"] == "timeout"
    assert len(timeout_queue) == 0


def test_ca2_ingest_topology_separates_azure_config_and_nulls_unmeasured_sui_chain(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    asset_file = tmp_path / "assets.json"
    asset_file.write_text(json.dumps([{"name": "bucket-only"}]), encoding="utf-8")

    inserted_batches: list[tuple[str, list[dict[str, Any]]]] = []
    fake_bq = MagicMock()
    fake_bq.load_table_from_file.return_value.result.return_value = None
    fake_bq.get_table.return_value = MagicMock(num_rows=1, num_bytes=128)
    fake_bq.insert_rows_json.side_effect = (
        lambda table, rows: inserted_batches.append((table, rows)) or []
    )

    monkeypatch.setattr(edge_bridge, "SHADOW_ROOT", tmp_path)
    monkeypatch.setattr(edge_bridge, "ASSET_JSON_PATH", asset_file)
    monkeypatch.setattr(edge_bridge.bigquery, "Client", lambda project=None: fake_bq)
    monkeypatch.setattr(edge_bridge, "probe_jetson_orin_nano", lambda: {"status": "STANDBY", "measured": {}, "configured": {}, "unknown": {}})
    monkeypatch.setattr(edge_bridge, "inspect_local_pc_cockpit", lambda: {"status": "unknown", "ram_gb": 32.0, "measured": {}, "configured": {}, "unknown": {}})
    monkeypatch.setattr(edge_bridge, "inspect_cloud_run_swarm", lambda: {"status": "unknown", "z3_installed": "unknown", "measured": {}, "configured": {}, "unknown": {}})
    monkeypatch.setattr(edge_bridge, "probe_ubuntu_neo4j", lambda: {"status": "OFFLINE", "measured": {}, "configured": {}, "unknown": {}})
    monkeypatch.setattr(edge_bridge, "probe_gcp_vm_shadow_control", lambda: {"status": "unknown", "network_ip": "unknown", "measured": {}, "configured": {}, "unknown": {}})

    result = edge_bridge.ingest_gcp_asset_inventory_and_topology_to_bigquery()
    assert result["status"] == "SUCCESS"
    assert result["kb3_laufzeitwissen_updated"] is True

    az = result["topology"]["tier3_azure_heavy_vm"]
    assert az["status"] == "unknown"
    assert az["measured"] == {}
    assert az["configured"]["sku"] == "Standard_D8s_v5 (8 vCPU / 32 GB RAM)"
    assert az["unknown"]["status"] == "not_probed"

    assert len(inserted_batches) == 1
    lz_table, lz_rows = inserted_batches[0]
    assert lz_table.endswith(".kb3_laufzeitwissen")
    lz_row = lz_rows[0]
    for unmeasured_field in (
        "epoch",
        "protocol_version",
        "reference_gas_price_mist",
        "total_stake_mist",
        "active_validators_count",
        "clock_timestamp_ms",
        "normalized_modules_ingested",
        "normalized_functions_ingested",
    ):
        assert lz_row[unmeasured_field] is None

    asset_jsonl = tmp_path / "data" / "corpus" / "gcp_platform_and_asset_inventory.jsonl"
    asset_rec = json.loads(asset_jsonl.read_text(encoding="utf-8").splitlines()[0])
    assert asset_rec["state"] == "unknown"
    assert asset_rec["asset_type"] == "unknown"
    assert asset_rec["location"] == "unknown"

    # Simulate BigQuery insert failure -> must not report updated=True
    fake_bq.insert_rows_json.side_effect = lambda table, rows: [{"index": 0, "errors": [{"reason": "invalid"}]}]
    err_res = edge_bridge.ingest_gcp_asset_inventory_and_topology_to_bigquery()
    assert err_res["kb3_laufzeitwissen_updated"] is False
    assert err_res["status"] == "PARTIAL_BQ_INSERT_ERROR"


# ---------------------------------------------------------------------------
# CA3: Static 4-Maps Schema, Edge Direction, TVF & Consumer Contract Checks
# ---------------------------------------------------------------------------


def test_ca3_sql_4map_schema_tables_edge_directions_and_12node_separation() -> None:
    sql_4map = (REPO_ROOT / "cloud_platform" / "bigquery_nonlinear_4map_graph_and_bqml.sql").read_text(
        encoding="utf-8"
    )
    deploy_py = (REPO_ROOT / "cloud_platform" / "deploy_tables.py").read_text(encoding="utf-8")
    sql_12node = (REPO_ROOT / "cloud_platform" / "bigquery_canonical_12node_context_graph.sql").read_text(
        encoding="utf-8"
    )

    expected_node_tables = (
        "map1_program_nodes",
        "map2_state_object_nodes",
        "map3_economic_and_oracle_nodes",
        "map4_accumulation_and_epoch_nodes",
        "domain_exploit_and_spec_nodes",
    )
    expected_edge_directions = {
        "edge_ptb_composability": ("ProgramNode", "ProgramNode"),
        "edge_state_mutation": ("ProgramNode", "StateNode"),
        "edge_oracle_and_pool_coupling": ("StateNode", "EconomicNode"),
        "edge_causal_feedback_loop": ("EconomicNode", "EconomicNode"),
        "edge_temporal_accumulation": ("EconomicNode", "AccumulationNode"),
        "edge_paper_vs_code_divergence": ("DomainSpecNode", "ProgramNode"),
    }

    for tbl in expected_node_tables:
        assert f"shadow-511912.shadow_asi_arch.{tbl}" in sql_4map
        assert f"shadow-511912.shadow_asi_arch.{tbl}" in deploy_py

    for edge_tbl, (src_label, dst_label) in expected_edge_directions.items():
        assert f"shadow-511912.shadow_asi_arch.{edge_tbl}" in sql_4map
        assert f"shadow-511912.shadow_asi_arch.{edge_tbl}" in deploy_py
        pattern = re.compile(
            rf"{edge_tbl}.*?SOURCE KEY \(src_node_id\) REFERENCES {src_label} \(node_id\)\s+"
            rf"DESTINATION KEY \(dst_node_id\) REFERENCES {dst_label} \(node_id\)",
            re.DOTALL,
        )
        assert pattern.search(sql_4map), f"Missing or altered edge direction for {edge_tbl}"

    assert "CREATE OR REPLACE PROPERTY GRAPH `shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph`" in sql_4map
    assert "CREATE OR REPLACE PROPERTY GRAPH `shadow-511912.shadow_asi_arch.canonical_12node_context_graph`" in sql_12node
    assert "shadow_nonlinear_4map_graph" not in sql_12node


def test_ca3_python_4maps_divergence_from_sql_and_tvf_consumer_contracts() -> None:
    assert hasattr(FourMapSnapshot, "__dataclass_fields__")
    assert set(FourMapSnapshot.__dataclass_fields__.keys()) == {
        "program_map",
        "state_map",
        "economic_map",
        "causal_map",
        "snapshot_sha256",
    }
    # Python Map 4 models formal causal edges + 5 phase-based temporal windows, whereas SQL Map 4
    # (map4_accumulation_and_epoch_nodes) stores epoch/tx accumulation metrics (1_tx..30_epochs)
    # and causal loops live separately in edge_causal_feedback_loop.
    assert TEMPORAL_WINDOWS == (
        "intra_ptb",
        "short_checkpoint",
        "medium_drift",
        "cross_version",
        "cross_integration",
    )
    assert len(CAUSAL_EDGE_TYPES) == 6

    mem = SophiaEpisodicMemory(db_path=":memory:")
    try:
        graph = CogneePropertyGraph(mem)
        ddl = graph.export_bigquery_property_graph_ddl("shadow-511912")
        assert "graph_nodes" in ddl and "graph_edges" in ddl
        assert "shadow_nonlinear_4map_graph" not in ddl
        carto = MathematicalCartographer(mem, graph)
        snap = carto.build_four_maps(modules=[])
        assert set(snap.causal_map.keys()) == {
            "causal_edges",
            "supported_causal_edge_types",
            "supported_temporal_windows",
        }
    finally:
        mem.close()

    # NonlinearGraphEngine is an in-memory protocol mesh (not connected to BigQuery or cartography_and_4maps)
    engine = NonlinearGraphEngine()
    cycles = engine.find_all_cycles(max_hops=5)
    assert len(cycles) >= 1

    # Inspect TVFs and concrete SQL/Python/Rust consumers
    adv_sql = (REPO_ROOT / "cloud_platform" / "advanced_graph_functions.sql").read_text(encoding="utf-8")
    align_py = (REPO_ROOT / "scripts" / "cloud_migration" / "align_canonical_bq_views_and_tvfs.py").read_text(
        encoding="utf-8"
    )
    cloud_sync_rs = (REPO_ROOT / "rust_controller" / "src" / "cloud_sync.rs").read_text(encoding="utf-8")
    mcp_py = (REPO_ROOT / "src" / "sui_audit_workflow" / "mcp_server.py").read_text(encoding="utf-8")
    spark_py = (REPO_ROOT / "cloud_platform" / "spark_nonlinear_graph_analyzer.py").read_text(encoding="utf-8")

    for src_text in (adv_sql, align_py):
        assert "tvf_multi_hop_flash_loan_paths" in src_text
        assert "tvf_derive_cross_protocol_4d_missions" in src_text
        # Remediated CA3 contract: tvf_multi_hop_flash_loan_paths joins ProgramNode p2
        # through edge_state_mutation -> map2_state_object_nodes st -> edge_oracle_and_pool_coupling.
        assert "ON p2.node_id = e_mut.src_node_id" in src_text
        assert "ON e_mut.dst_node_id = st.node_id" in src_text
        assert "ON st.node_id = e_orac.src_node_id" in src_text
        assert "ON p2.node_id = e_orac.src_node_id" not in src_text

    assert "tvf_derive_cross_protocol_4d_missions" in cloud_sync_rs
    assert "fetch_prioritized_4d_missions" in cloud_sync_rs
    assert "shadow_nonlinear_4map_graph" in mcp_py
    assert "map4_accumulation_and_epoch_nodes" in spark_py
    assert "30_epochs" in spark_py


def test_ca4_adk_swarm_app_canonical_verify_endpoint(tmp_path: Path) -> None:
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from cloud_platform.adk_swarm_app.main import app

    client = TestClient(app)
    resp = client.post(
        "/canonical/verify",
        json={"protocol_name": "NAVI_Prime", "module_name": "lending", "solver_timeout_ms": 15000},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["result_id"].startswith("PROOF-REC-")
    assert isinstance(body["property_holds"], bool)
    assert isinstance(body["counterexample_found"], bool)
    assert isinstance(body["spec_coverage"], float)
    assert body["solver_engine"] == "sui_prover_z3_smt"
    assert body["graph_context_applied"] is True
    assert Path(body["persisted_path"]).exists() or body["persisted"] is True


def test_paket_b_4maps_kuzu_l1_projection_and_workflow_zero_mock_contracts(tmp_path: Path) -> None:
    """Paket B regression: 4-Maps L1 hash-gated projection, reproduced_on_fork=False, AntiFpGate, PropertySpec, Matrix, Z3/ADK provenance."""
    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine
    from sui_audit_workflow.adk_canonical_pipeline import (
        AdkCanonicalAuditPipeline,
        AgentParameters,
        ExecutorAgent,
        OpsParameters,
        OptimizerAgent,
    )
    from sui_audit_workflow.anti_fp_gate import AntiFpGate
    from sui_audit_workflow.cartography_and_4maps import (
        AccumulationSequenceMetrics,
        project_4maps_to_kuzu_l1,
    )
    from sui_audit_workflow.framework_execution_matrix import (
        FRAMEWORK_EXECUTION_MATRIX,
        build_nonlinear_verification_plan,
        execute_nonlinear_verification_plan,
    )
    from sui_audit_workflow.property_spec import (
        ExecutionStatus,
        PropertySpec,
        PropertyStatus,
        StateBinding,
        TransitionScope,
    )
    from sui_audit_workflow.real_framework_runner import RealFrameworkRunner
    from sui_audit_workflow.z3_formal_prover import Z3FormalProver

    # 1. cartography_and_4maps: default reproduced_on_fork=False & hash-gated Kùzu L1 projection (0 DDL collision)
    metrics = AccumulationSequenceMetrics(
        sequence_family="test_seq",
        temporal_window="intra_ptb",
        runs=2,
        state_versions=("v1",),
        cumulative_value_delta=10.0,
        cumulative_reserve_delta=-10.0,
        cumulative_share_drift=0.01,
        cumulative_debt_drift=0.0,
        oracle_age_and_deviation=0.0,
        rounding_remainder_sum=1,
        unique_state_transitions=2,
        version_mix=("v1",),
        cross_protocol_path_count=1,
        reproducibility_score=0.9,
    )
    assert metrics.to_argon_evidence_packet("DRIFT")["reproduced_on_fork"] is False

    snap = FourMapSnapshot(
        program_map={"package_versions": ["v1"]},
        state_map={"shared_and_owned_objects": []},
        economic_map={
            "navi_and_defi_entities": [
                {"node_id": "navi::pool::Reserve", "label": "Reserve", "has_version_field": True, "fields": ["id", "version"]}
            ],
            "oracle_consumers": [{"function_id": "navi::oracle::read_price", "checks_staleness": False}],
            "rounding_drift_paths": [{"function_id": "navi::math::div_mul", "defect": "div_before_mul"}],
        },
        causal_map={
            "causal_edges": [
                {"source": "fn_a", "edge_type": ct, "target": f"tgt_{i}", "channel": "Betrag"}
                for i, ct in enumerate(CAUSAL_EDGE_TYPES)
            ]
        },
        snapshot_sha256="sha256_paket_b_4maps_test",
    )
    with KuzuCpgEngine(db_path=str(tmp_path / "l1_4maps_db"), max_db_size_mb=64) as eng:
        p1 = project_4maps_to_kuzu_l1(snap, eng, protocol_name="NAVI_Prime")
        assert p1["status"] == "PROJECTED"
        assert p1["edges_projected"] == 6
        assert set(p1["causal_edge_types_projected"]) == set(CAUSAL_EDGE_TYPES)
        # Second call with identical snapshot_sha256 skips writes cleanly
        p2 = project_4maps_to_kuzu_l1(snap, eng, protocol_name="NAVI_Prime")
        assert p2["status"] == "SKIPPED_UNCHANGED"
        assert p2["edges_projected"] == 0

    # 2. AntiFpGate: single-tool bypass closed + E2 vs E3 separation + real score computation
    afp = AntiFpGate()
    single_tool = afp.evaluate_candidate({
        "finding_id": "F-SINGLE",
        "primary_solver_family": "Z3",
        "secondary_solver_family": "",
        "has_prover_counterexample": True,
        "concrete_witness": {"n": 1},
        "delta_accum_net": 5000.0,
        "fork_reproducibility": 1.0,
    })
    assert single_tool.passed is False
    assert single_tool.gate_stage_failed == "Gate_B"

    e2_sub = afp.evaluate_candidate({
        "finding_id": "F-E2-SUB",
        "primary_solver_family": "Z3",
        "secondary_solver_family": "Movy",
        "target_function": "swap",
        "root_cause_ast_sink": "checked_shlw",
        "delta_accum_net": 50.0,
        "fork_reproducibility": 1.0,
        "concrete_witness": {"n": 1},
        "non_vacuous_state": "CONFIRMED_NON_VACUOUS",
    })
    assert e2_sub.passed is True  # Decoupled: E2 technical pass
    assert e2_sub.details.get("e3_bounty_eligible", False) is False  # Below E3 >$100
    assert e2_sub.is_true_positive is True  # Valid E2 technical witness, NOT False Positive
    assert e2_sub.details["economic_tier"] == "E2_TECHNICAL_WITNESS_SUB_THRESHOLD"

    e3_high = afp.evaluate_candidate({
        "finding_id": "F-E3-HIGH",
        "primary_solver_family": "Z3",
        "secondary_solver_family": "Movy",
        "target_function": "swap_e3",
        "root_cause_ast_sink": "checked_shlw_e3",
        "delta_accum_net": 50000.0,
        "fork_reproducibility": 1.0,
        "concrete_witness": {"n": 1},
        "non_vacuous_state": "CONFIRMED_NON_VACUOUS",
    })
    assert e3_high.passed is True
    assert e3_high.details["economic_tier"] == "E3_BOUNTY_ELIGIBLE"
    assert e3_high.bounty_score > e2_sub.bounty_score

    # 3. PropertySpec: Zero-Belobog compile_movy_oracle, UNKNOWN/INFORMATIONAL_LINT, target-bound artifacts
    assert ExecutionStatus.UNKNOWN.value == "UNKNOWN"
    assert PropertyStatus.INFORMATIONAL_LINT.value == "INFORMATIONAL_LINT"
    pspec = PropertySpec(
        property_id="PROP-CETUS-SHLW",
        intent="Prevent shift overflow",
        target_versions=["0x1eabed72"],
        state_bindings={"pool": StateBinding("0xcf99", "cetus_clmm::clmm_math::Pool", True, 0.0, ["liquidity"])},
        preconditions=["shift == 64"],
        transition_scope=TransitionScope.SINGLE_CALL,
        observation="(val >> 192) == 0",
        source_refs=["cetus_clmm::clmm_math::checked_shlw"],
    )
    assert not hasattr(pspec, "compile_belobog_oracle")
    compiled = pspec.compile_all()
    assert "movy_oracle" in compiled["artifacts"]
    assert "belobog_oracle" not in compiled["artifacts"]
    assert "target_pkg::target_mod::target_fun" not in compiled["artifacts"]["sui_prover_spec"]["msl_code"]
    assert "cetus_clmm::clmm_math::checked_shlw" in compiled["artifacts"]["sui_prover_spec"]["msl_code"]
    assert "assert!(true, 0)" not in compiled["artifacts"]["regression_test"]["test_code"]
    assert "(val >> 192) == 0" in compiled["artifacts"]["regression_test"]["test_code"]
    assert compiled["artifacts"]["parallax_replay"]["ptb_simulation_payload"]["grpc_service"] == "sui.rpc.v2.TransactionExecutionService"

    # 4. framework_execution_matrix: TransactionExecutionService/SimulateTransaction & real .smt2 CLI
    assert "sui.rpc.v2.TransactionExecutionService" in FRAMEWORK_EXECUTION_MATRIX["parallax_sui_fork"].default_cli_flags
    plan = build_nonlinear_verification_plan("NAVI_Prime")
    assert "sui.rpc.v2.TransactionExecutionService/SimulateTransaction" in plan["nonlinear_stages"][3]["command"]
    assert "ReplayService" not in plan["nonlinear_stages"][3]["command"]
    exec_plan = execute_nonlinear_verification_plan("NAVI_Prime", execute_live_commands=False)
    z3_stage = next(s for s in exec_plan["stage_results"] if s["framework"] == "z3_cvc5_smt")
    assert z3_stage["smt2_cli_bypassed"] is False

    # 5. Z3FormalProver & RealFrameworkRunner provenance tagging
    z3_all = Z3FormalProver().run_all_formal_proofs()
    assert z3_all["provenance"] == "CALIBRATION_TOY_MODEL_ONLY"
    assert z3_all["is_mainnet_finding"] is False
    assert all(p["provenance"] == "CALIBRATION_TOY_MODEL_ONLY" and p["is_mainnet_finding"] is False for p in z3_all["proofs"])

    runner_proofs = RealFrameworkRunner().verify_all_invariants()
    assert all(p.provenance == "CALIBRATION_TOY_MODEL_ONLY" and p.is_mainnet_finding is False for p in runner_proofs)

    # 6. ADK pipeline: potential_anomaly_detected=False when execute_live_commands=False & real OptimizerAgent metrics
    ex = ExecutorAgent(AgentParameters("ExecutorAgent", ["movy_sui_fuzz"]))
    off_res = ex.run_movy_concolic({"protocol": "NAVI_Prime", "module_name": "lending"}, max_eval_scan=10, execute_live_commands=False)
    assert off_res["potential_anomaly_detected"] is False

    opt = OptimizerAgent(AgentParameters("OptimizerAgent", ["pareto"]), OpsParameters())
    opt_zero = opt.optimize_run({"latency_ms": 100, "cost_usd": 0.0, "proofs_executed": 0, "counterexamples_found": 0})
    assert opt_zero["pareto_fitness"] is None
    assert opt_zero["optimization_action"] == "NO_VERIFICATION_RUNS_MEASURED"
    opt_real = opt.optimize_run({"latency_ms": 100, "cost_usd": 0.0, "proofs_executed": 4, "counterexamples_found": 1, "live_executed": True})
    assert opt_real["measured_tpr"] == 0.25
    assert opt_real["optimization_action"] == "WITHIN_BUDGET_AND_LATENCY"
