"""Regression tests for `scripts/monitoring/shadow_runtime_snapshot.py` and
`scripts/monitoring/install_and_configure_cloud_ops_agent.sh` (`PKG-22-TOPO` / `@platforms-2`).
"""

from __future__ import annotations

import ast
import http.server
import json
import socket
import socketserver
import sys
import threading
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.monitoring import shadow_runtime_snapshot as srs  # noqa: E402


def test_remote_payload_parses_as_valid_python_and_includes_new_probes() -> None:
    ast.parse(srs.REMOTE)
    assert "127.0.0.1:9090/metrics" in srs.REMOTE
    assert "otelopscol" in srs.REMOTE
    assert "shadow-movy-engine" in srs.REMOTE
    assert "google-cloud-ops-agent-opentelemetry-collector" in srs.REMOTE
    assert "grpc_hydration_receipt.json" in srs.REMOTE
    assert "cross_protocol_ptb_*.json" in srs.REMOTE


def test_evaluate_snapshot_health_flags_otel_billing_kuzu_oom_and_cpg_vector() -> None:
    unhealthy_snapshot = {
        "services": {
            "shadow-movy-engine": {"ActiveState": "active"},
            "shadow-rust-controller": {"ActiveState": "failed"},
        },
        "ops_agent_processes": [
            {"pid": 377572, "cpu_percent": 106.0, "mem_percent": 0.2, "rss_bytes": 4096, "comm": "otelopscol"},
            {"pid": 377589, "cpu_percent": 0.1, "mem_percent": 0.1, "rss_bytes": 2048, "comm": "fluent-bit"},
        ],
        "movy_workers": [{"pid": 415700, "output_dir": "/mnt/disks/shadow-data/movy_runs/suilend/output_latest"}],
        "consumer_pipeline": {
            "movy_l0_l9_status": {"has_cpg_vector_node": False},
            "hydration_receipts_present": 0,
        },
        "runtime_diagnostics": {
            "kuzu_buffer_pool_oom_recent": True,
            "ops_agent_billing_permission_denied_recent": True,
        },
        "telemetry_metrics_error": "ConnectionRefusedError",
    }
    res = srs.evaluate_snapshot_health(unhealthy_snapshot)
    assert res["healthy"] is False
    assert set(res["alerts"]) == {
        "inactive_service:shadow-rust-controller",
        "otelopscol_high_cpu",
        "ops_agent_billing_permission_denied",
        "kuzu_buffer_pool_oom",
        "cpg_vector_node_missing",
        "missing_hydration_receipt",
        "telemetry_9090_unavailable",
    }
    assert res["details"]["otelopscol_cpu_percent"] == 106.0

    healthy_snapshot = {
        "services": {"shadow-movy-engine": {"ActiveState": "active"}},
        "ops_agent_processes": [{"pid": 10, "cpu_percent": 3.5, "comm": "otelopscol"}],
        "movy_workers": [{"pid": 20, "output_dir": "/tmp/w1"}],
        "consumer_pipeline": {
            "movy_l0_l9_status": {"has_cpg_vector_node": True},
            "hydration_receipts_present": 1,
        },
        "runtime_diagnostics": {
            "kuzu_buffer_pool_oom_recent": False,
            "ops_agent_billing_permission_denied_recent": False,
        },
    }
    ok = srs.evaluate_snapshot_health(healthy_snapshot)
    assert ok["healthy"] is True
    assert ok["alerts"] == []


def test_probe_lan_host_identities_reads_neo4j_discovery_and_ssh_banner() -> None:
    class _Neo4jHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = json.dumps(
                {
                    "neo4j_version": "5.26.0",
                    "neo4j_edition": "community",
                    "bolt_direct": "bolt://127.0.0.1:7687",
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

    http_srv = socketserver.TCPServer(("127.0.0.1", 0), _Neo4jHandler)
    http_port = http_srv.server_address[1]
    http_thread = threading.Thread(target=http_srv.serve_forever, daemon=True)
    http_thread.start()

    bolt_srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    bolt_srv.bind(("127.0.0.1", 0))
    bolt_srv.listen(2)
    bolt_port = bolt_srv.getsockname()[1]

    ssh_srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    ssh_srv.bind(("127.0.0.1", 0))
    ssh_srv.listen(2)
    ssh_port = ssh_srv.getsockname()[1]

    def _accept_bolt() -> None:
        conn, _ = bolt_srv.accept()
        conn.close()

    def _accept_ssh() -> None:
        conn, _ = ssh_srv.accept()
        conn.sendall(b"SSH-2.0-OpenSSH_9.6p1 Ubuntu-3ubuntu13.19\r\n")
        conn.close()

    t_bolt = threading.Thread(target=_accept_bolt, daemon=True)
    t_ssh = threading.Thread(target=_accept_ssh, daemon=True)
    t_bolt.start()
    t_ssh.start()

    try:
        res = srs.probe_lan_host_identities(
            neo4j_host="127.0.0.1",
            neo4j_http_port=http_port,
            neo4j_bolt_port=bolt_port,
            jetson_host="127.0.0.1",
            jetson_ssh_port=ssh_port,
            timeout=2.0,
        )
        assert res["neo4j_pc"]["bolt_open"] is True
        assert res["neo4j_pc"]["neo4j_version"] == "5.26.0"
        assert res["neo4j_pc"]["neo4j_edition"] == "community"
        assert res["jetson"]["ssh_open"] is True
        assert res["jetson"]["banner"] == "SSH-2.0-OpenSSH_9.6p1 Ubuntu-3ubuntu13.19"
    finally:
        http_srv.shutdown()
        http_srv.server_close()
        bolt_srv.close()
        ssh_srv.close()


def test_snapshot_attaches_health_and_optional_lan_hosts() -> None:
    fake_guest = json.dumps(
        {
            "observed_at": "2026-11-22T15:00:00Z",
            "services": {"shadow-movy-engine": {"ActiveState": "active"}},
            "movy_workers": [],
            "process_probe_errors": 0,
            "ops_agent_processes": [{"pid": 1, "cpu_percent": 110.0, "comm": "otelopscol"}],
            "runtime_diagnostics": {"ops_agent_billing_permission_denied_recent": True},
            "binary_sha256": {},
        }
    )

    def _fake_run(cmd, *args, **kwargs):
        if "instances" in cmd:
            return mock.Mock(returncode=0, stdout="RUNNING\n", stderr="")
        return mock.Mock(returncode=0, stdout=fake_guest, stderr="")

    with (
        mock.patch.object(srs.shutil, "which", return_value="gcloud"),
        mock.patch.object(srs.subprocess, "run", side_effect=_fake_run),
        mock.patch.object(srs, "probe_lan_host_identities", return_value={"neo4j_pc": {"bolt_open": True}}) as mock_hosts,
    ):
        snap = srs.snapshot(include_logs=False, include_hosts=True)
        assert snap["vm_status"] == "RUNNING"
        assert "otelopscol_high_cpu" in snap["health"]["alerts"]
        assert "ops_agent_billing_permission_denied" in snap["health"]["alerts"]
        assert snap["lan_hosts"]["neo4j_pc"]["bolt_open"] is True
        mock_hosts.assert_called_once()


def test_install_ops_agent_script_has_dry_run_yaml_and_billing_checks() -> None:
    script_text = (REPO_ROOT / "scripts/monitoring/install_and_configure_cloud_ops_agent.sh").read_text(encoding="utf-8")
    assert "--dry-run" in script_text
    assert "--skip-billing-check" in script_text
    assert "validate_ops_agent_yaml" in script_text
    assert "otelopscol" in script_text
    assert "PermissionDenied" in script_text
