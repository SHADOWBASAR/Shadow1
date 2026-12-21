"""PKG-140 (Phase 5) tests: MAF CosmosCheckpointStorage, OTel GenAI spans, OTLP ShadowAcceptance_CL, Grafana 60s, DevTest Labs Bicep & 24h-Soak."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import pathlib
import subprocess
import sys
import time

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "scripts" / "monitoring"))
sys.path.insert(0, str(REPO_ROOT / "scripts" / "ops"))

from sui_audit_workflow.maf_cosmos_telemetry import (  # noqa: E402
    assert_no_deprecated_memory_providers,
    create_cosmos_checkpoint_storage,
    start_genai_audit_span,
)
import shadow_otlp_acceptance_exporter as otlp_exp  # noqa: E402
import shadow_24h_soak_verifier as soak_ver  # noqa: E402


class _FakeCosmosClient:
    def get_database_client(self, db_name: str):
        self.db_name = db_name
        return self

    def get_container_client(self, container_name: str):
        self.container_name = container_name
        return self


def test_maf_cosmos_checkpoint_storage_and_no_deprecated_providers():
    fake_client = _FakeCosmosClient()
    storage = create_cosmos_checkpoint_storage(
        endpoint="https://example.documents.azure.com:443/",
        database_name="agent-memory",
        container_role="sessions",
        cosmos_client=fake_client,
    )
    assert storage is not None
    assert getattr(storage, "database_name", None) == "agent-memory"
    assert getattr(storage, "container_name", None) == "sessions"
    assert assert_no_deprecated_memory_providers(REPO_ROOT) == []
    with pytest.raises(ValueError, match="Unsupported Cosmos container"):
        create_cosmos_checkpoint_storage(
            endpoint="https://example.documents.azure.com:443/",
            container_role="unauthorized_container",
            cosmos_client=fake_client,
        )


def test_genai_audit_span_emits_attributes_and_separates_digest_from_run_id():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("pkg140-test")

    with start_genai_audit_span(
        "triage",
        model="gpt-6.2-astra",
        pkg="PKG-140",
        run_id="run-20261221-01",
        content_digest="sha256:abcd1234",
        evidence_tier="E1",
        tracer=tracer,
    ):
        pass

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    attrs = dict(spans[0].attributes or {})
    assert attrs["gen_ai.operation.name"] == "triage"
    assert attrs["gen_ai.request.model"] == "gpt-6.2-astra"
    assert attrs["gen_ai.provider.name"] == "azure.foundry"
    assert attrs["shadow.pkg"] == "PKG-140"
    assert attrs["shadow.run_id"] != attrs["shadow.content_digest"]

    with pytest.raises(ValueError, match="strictly separated"):
        with start_genai_audit_span(
            "triage",
            model="gpt-6.2-astra",
            pkg="PKG-140",
            run_id="same-id",
            content_digest="same-id",
            tracer=tracer,
        ):
            pass


def test_otlp_acceptance_null_semantics_and_guards(tmp_path: pathlib.Path):
    now = datetime(2026, 12, 21, 16, 0, 0, tzinfo=timezone.utc)
    offline = otlp_exp.build_shadow_acceptance_record(None, env="prod", now_utc=now)
    assert offline["Table"] == "ShadowAcceptance_CL"
    assert offline["HeartbeatAge"] is None
    assert offline["DataAge"] is None
    assert offline["ApplyLag"] is None
    assert offline["Status"] == "OFFLINE_NULL_AGES"

    online = otlp_exp.build_shadow_acceptance_record(
        {
            "ts_utc": "2026-12-21T15:59:30+00:00",
            "node_role": "azure_primary_multirole",
            "kuzu_l2_arrow": {"updated_at": "2026-12-21T15:59:00Z"},
            "math_4maps": {"spectral_radius_hat": 0.175},
        },
        now_utc=now,
    )
    assert online["HeartbeatAge"] == 30.0
    assert online["DataAge"] == 60.0
    assert online["ApplyLag"] is None
    assert online["SpectralRadiusHat"] == 0.175

    with pytest.raises(ValueError, match="non-prod"):
        otlp_exp.build_shadow_acceptance_record(
            None, env="prod", telemetry_mode="non_prod_monitor_pipeline", now_utc=now
        )

    assert otlp_exp.validate_grafana_scrape_interval(60) == 60
    with pytest.raises(ValueError, match="minimum 60s"):
        otlp_exp.validate_grafana_scrape_interval(30)

    status_file = tmp_path / "multi_graph_feedback_status.json"
    status_file.write_text(json.dumps({"ts_utc": "2026-12-21T15:59:30Z"}), encoding="utf-8")
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "monitoring" / "shadow_otlp_acceptance_exporter.py"),
            "--status-file",
            str(status_file),
            "--dry-run",
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    parsed = json.loads(proc.stdout)
    assert parsed["ok"] is True
    assert parsed["mode"] == "dry_run"
    assert parsed["table"] == "ShadowAcceptance_CL"


def test_soak_verifier_honest_verdicts(tmp_path: pathlib.Path):
    ipc = tmp_path / "ipc"
    mem = tmp_path / "mem"
    ipc.mkdir()
    mem.mkdir()
    (ipc / "lbug_l2_w1_w10.arrow").write_bytes(b"arrow")
    (ipc / "multi_graph_feedback_status.json").write_text(
        json.dumps({"duckpgq_sync": {"mode": "read_only", "status": "DUCKDB_READONLY_OK"}}),
        encoding="utf-8",
    )
    now = time.time()

    in_prog = soak_ver.verify_soak(
        target_hours=24.0,
        ipc_dir=ipc,
        memory_dir=mem,
        uptime_hours_override=23.5,
        failed_units_override=0,
        now_epoch=now,
    )
    assert in_prog["soak_verdict"] == "IN_PROGRESS_WINDOW"

    passed = soak_ver.verify_soak(
        target_hours=24.0,
        ipc_dir=ipc,
        memory_dir=mem,
        uptime_hours_override=24.5,
        failed_units_override=0,
        now_epoch=now,
    )
    assert passed["soak_verdict"] == "PASS_24H"

    degraded = soak_ver.verify_soak(
        target_hours=24.0,
        ipc_dir=ipc,
        memory_dir=mem,
        uptime_hours_override=30.0,
        failed_units_override=1,
        now_epoch=now,
    )
    assert degraded["soak_verdict"] == "DEGRADED"


def test_bicep_and_grafana_contracts():
    tel = (REPO_ROOT / "bicep" / "telemetry.bicep").read_text(encoding="utf-8")
    assert "ShadowAcceptance_CL" in tel
    assert "HeartbeatAge" in tel and "DataAge" in tel and "ApplyLag" in tel
    assert "dataCollectionEndpoints" in tel

    dtl = (REPO_ROOT / "bicep" / "modules" / "devtest-lab-sandbox.bicep").read_text(encoding="utf-8")
    assert "Microsoft.DevTestLab/labs@2018-09-15" in dtl
    assert "labVmsShutdown" in dtl
    assert "status: 'Enabled'" in dtl
    assert "MaxVmsAllowedPerLab" in dtl

    graf = (REPO_ROOT / "config" / "grafana_cloud_free_scrape.yaml").read_text(encoding="utf-8")
    assert "scrape_interval: 60s" in graf
    assert "${GRAFANA_CLOUD_API_KEY}" in graf
    assert "glc_" not in graf


def test_pkg142_skill_env_template_and_otlp_systemd_timer(tmp_path: pathlib.Path):
    skill = REPO_ROOT / ".agents" / "skills" / "shadow-devtest-otlp-grafana" / "SKILL.md"
    assert skill.is_file()
    skill_txt = skill.read_text(encoding="utf-8")
    assert "azureMcpServer" in skill_txt
    assert "grafana-cloud-mcp" in skill_txt
    assert "devtest-lab-sandbox.bicep" in skill_txt

    env_ex = (REPO_ROOT / "config" / "shadow_telemetry_env.example").read_text(encoding="utf-8")
    for k in ("SHADOW_OTLP_ENDPOINT=", "GRAFANA_CLOUD_PROM_URL=", "GRAFANA_CLOUD_USER=", "GRAFANA_CLOUD_API_KEY="):
        assert k in env_ex

    svc = (REPO_ROOT / "scripts" / "monitoring" / "systemd" / "shadow-otlp-acceptance.service").read_text(encoding="utf-8")
    tmr = (REPO_ROOT / "scripts" / "monitoring" / "systemd" / "shadow-otlp-acceptance.timer").read_text(encoding="utf-8")
    assert "--out-file /srv/shadow/prod/ipc/otlp_acceptance_last.json" in svc
    assert "OnUnitActiveSec=60s" in tmr

    status_file = tmp_path / "status.json"
    out_file = tmp_path / "otlp_acceptance_last.json"
    status_file.write_text(json.dumps({"ts_utc": "2026-12-21T16:00:00Z"}), encoding="utf-8")
    subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "monitoring" / "shadow_otlp_acceptance_exporter.py"),
            "--status-file",
            str(status_file),
            "--out-file",
            str(out_file),
            "--dry-run",
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    out_data = json.loads(out_file.read_text(encoding="utf-8"))
    assert out_data["ok"] is True
    assert out_data["table"] == "ShadowAcceptance_CL"


def test_pkg143_dual_graph_merge_args_and_grafana_dashboard(tmp_path: pathlib.Path):
    daemon_txt = (
        REPO_ROOT / "scripts" / "ops" / "shadow_multi_graph_feedback_daemon.py"
    ).read_text(encoding="utf-8")
    assert "load_and_merge_persisted_dual_graph(\n            memory_dir, patterns_101[:75], calibrations_16" in daemon_txt
    assert "load_and_merge_persisted_dual_graph(\n            memory_dir, dg_nodes, dg_edges" not in daemon_txt

    sys.path.insert(0, str(REPO_ROOT / "edge_memory"))
    from edge_memory import sync_unified_multi_graph as sumg

    cat_path = REPO_ROOT / "data" / "knowledge" / "advanced_domain_catalog.json"
    patterns_101 = sumg.load_canonical_101_patterns(
        cat_path if cat_path.is_file() else None, memory_dir=tmp_path
    )
    calibrations_16 = sumg.build_16_calibration_pairs()

    mem_dir = tmp_path / "memory"
    mem_dir.mkdir()
    (mem_dir / "dual_graph_state.json").write_text(
        json.dumps(
            {
                "protocol_nodes": {
                    "PROTO_LIVE_TEST_1": {
                        "node_id": "PROTO_LIVE_TEST_1",
                        "node_label": "ProtocolFunction",
                        "title": "cetus::pool::swap",
                    }
                },
                "protocol_edges": [
                    {
                        "edge_id": "EDGE_LIVE_TEST_1",
                        "source_id": "PROTO_LIVE_TEST_1",
                        "target_id": "DG_PROP_DOM-CETUS-SHLW-001",
                        "edge_type": "READS_FEED",
                    }
                ],
                "execution_nodes": {
                    "EXEC_LIVE_TEST_1": {
                        "node_id": "EXEC_LIVE_TEST_1",
                        "node_label": "ExecutionEvent",
                        "title": "movy_run_1",
                    }
                },
                "execution_edges": [],
            }
        ),
        encoding="utf-8",
    )

    merged_nodes, merged_edges, merge_stats = sumg.load_and_merge_persisted_dual_graph(
        mem_dir, patterns_101[:75], calibrations_16
    )
    assert merge_stats["graph_load_state"] == "persisted_dual_graph_merged"
    assert merge_stats["merged_nodes_count"] > 174
    assert len(merged_nodes) > 174
    assert len(merged_edges) >= 100

    dash_path = REPO_ROOT / "config" / "grafana_shadow_dashboard.json"
    assert dash_path.is_file()
    dash = json.loads(dash_path.read_text(encoding="utf-8"))
    assert dash["title"] == "SHADOW Multi-VM Verification & Movy Telemetry"
    exprs = [
        t["expr"]
        for p in dash["panels"]
        for t in p.get("targets", [])
    ]
    assert "shadow_movy_executions_total" in exprs
    ds_uids = {
        p["datasource"]["uid"]
        for p in dash["panels"]
        if isinstance(p.get("datasource"), dict)
    }
    assert ds_uids == {"grafanacloud-prom"}
