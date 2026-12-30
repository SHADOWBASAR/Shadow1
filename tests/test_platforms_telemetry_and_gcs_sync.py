"""Regression tests for PKG-23-PLATFORMS: Prometheus exporter consumer/framework probes,
framework metric checker, GCS artifact sync config, and lazy Azure memory MCP."""
from __future__ import annotations

from contextlib import ExitStack
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _load_module(name: str, rel_path: str):
    path = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("has_shared_memory", [False, True])
def test_exporter_uses_controller_ipc_paths(tmp_path: Path, monkeypatch, has_shared_memory: bool) -> None:
    data_dir = tmp_path / "data"
    monkeypatch.setenv("SHADOW_DATA_DIR", str(data_dir))
    monkeypatch.delenv("SHADOW_IPC_DIR", raising=False)
    monkeypatch.delenv("SHADOW_IPC_ROOT", raising=False)
    monkeypatch.delenv("SHADOW_SHM_BASE", raising=False)
    real_isdir = os.path.isdir

    def has_directory(path):
        norm = str(path).replace("\\", "/")
        return has_shared_memory if norm == "/dev/shm" else real_isdir(path)

    monkeypatch.setattr(os.path, "isdir", has_directory)
    exporter = _load_module(f"prom_exp_default_ipc_{has_shared_memory}", "scripts/monitoring/shadow_prometheus_exporter.py")
    expected_ipc = os.path.abspath("/dev/shm/shadow_ipc") if has_shared_memory else os.path.abspath(str(data_dir / "memory" / "shadow_ipc"))
    assert exporter.IPC_DIR == expected_ipc
    # Strictly read-only: importing the exporter must NOT create data_dir/memory/shadow_ipc
    assert not (data_dir / "memory" / "shadow_ipc").exists()


def test_prometheus_exporter_consumer_metrics_fail_closed_fc_fd_and_backlog(tmp_path: Path) -> None:
    exp = _load_module("prom_exp_pkg23", "scripts/monitoring/shadow_prometheus_exporter.py")

    ipc_dir = tmp_path / "ipc"
    movy_dir = tmp_path / "movy_runs"
    (ipc_dir / "seeds").mkdir(parents=True)
    (ipc_dir / "seeds" / "cross_protocol_ptb_pair_1.json").write_text("{}", encoding="utf-8")
    (ipc_dir / "seeds" / "cross_protocol_ptb_pair_2.json").write_text("{}", encoding="utf-8")

    # Target 1 (cetus_clmm): healthy Kuzu, usable signed VAA Pyth, valid F-C hydration receipt
    signed_vaa = "ab" * 64
    (ipc_dir / "movy_control_cetus_clmm.json").write_text(
        json.dumps({
            "kuzu_read_outcome": "FreshIndex",
            "kuzu_index_complete": True,
            "cpg_vector_boost_factor": 1.35,
            "oracle_mutation_generation": 4,
            "pyth_feed_telemetry": {
                "status": "HERMES_VERIFIED_VAA",
                "vaa_verified": True,
                "hermes_ready_only": False,
                "feed_ids": ["0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37"],
                "freshness_epoch_ms": 1794885283000,
                "vaa_hex": signed_vaa,
            },
        }),
        encoding="utf-8",
    )
    cetus_out = movy_dir / "cetus_clmm" / "output_latest"
    cetus_out.mkdir(parents=True)
    cetus_objs = [{"object_id": "0x2", "version": 10, "digest": "dig2"}, {"object_id": "0x1", "version": 5, "digest": "dig1"}]
    cetus_digest = exp.compute_grpc_hydration_digest_sha256(341905794, "http://127.0.0.1:9005", cetus_objs)
    (cetus_out / "grpc_hydration_receipt.json").write_text(
        json.dumps({
            "checkpoint": 341905794,
            "rpc_url": "http://127.0.0.1:9005",
            "source_mode": "LOCAL_GRPC_HYDRATED",
            "hydrated_count": 2,
            "requested_count": 2,
            "hydration_digest_sha256": cetus_digest,
            "timestamp_utc": "2026-11-22T15:00:00Z",
            "hydrated_objects": cetus_objs,
        }),
        encoding="utf-8",
    )

    # Target 2 (deepbook): F-A IndexUnavailableFailClosed, F-D bare HERMES_VERIFIED_VAA without signed VAA/price, F-C relabeled checkpoint
    (ipc_dir / "movy_control_deepbook.json").write_text(
        json.dumps({
            "kuzu_read_outcome": "IndexUnavailableFailClosed",
            "kuzu_index_complete": False,
            "cpg_vector_boost_factor": 1.0,
            "oracle_mutation_generation": 2,
            "pyth_feed_telemetry": {
                "status": "HERMES_VERIFIED_VAA",
                "vaa_verified": True,
                "hermes_ready_only": False,
                "feed_ids": [],
                "freshness_epoch_ms": 0,
                "vaa_hex": "504e415501000000",
            },
        }),
        encoding="utf-8",
    )
    deepbook_out = movy_dir / "deepbook" / "output_latest"
    deepbook_out.mkdir(parents=True)
    (deepbook_out / "grpc_hydration_receipt.json").write_text(
        json.dumps({
            "checkpoint": 341905795,  # relabeled without recomputing digest!
            "rpc_url": "http://127.0.0.1:9005",
            "source_mode": "LOCAL_GRPC_HYDRATED",
            "hydrated_count": 2,
            "requested_count": 2,
            "hydration_digest_sha256": cetus_digest,
            "timestamp_utc": "2026-11-22T15:00:00Z",
            "hydrated_objects": cetus_objs,
        }),
        encoding="utf-8",
    )

    status_path = ipc_dir / "movy_l0_l9_status.json"
    status_path.write_text(
        json.dumps({
            "index_status": "COMPLETE",
            "kuzu_index_complete": True,
            "cpg_vector_table_status": {"present": True},
            "bq_corpus_vectors_persisted": 42,
        }),
        encoding="utf-8",
    )
    delta_log = tmp_path / "sync_delta_log.jsonl"
    delta_log.write_bytes(b'{"op":"upsert"}\n')

    metrics = exp.get_consumer_pipeline_metrics(
        ipc_dir=ipc_dir,
        movy_dir=movy_dir,
        targets=["cetus_clmm", "deepbook"],
        status_path=status_path,
        delta_log_paths=[str(delta_log)],
    )
    assert metrics == {
        "kuzu_read_fail_closed_targets": 1,
        "kuzu_read_healthy_targets": 1,
        "cpg_vector_boosted_targets": 1,
        "oracle_mutation_generation_max": 4,
        "pyth_usable_targets": 1,
        "pyth_unusable_targets": 1,
        "grpc_hydration_valid_targets": 1,
        "grpc_hydration_drift_targets": 1,
        "kuzu_l2_index_complete": 0,
        "kuzu_cpg_vector_table_present": 1,
        "kuzu_cpg_bq_vectors_persisted": 42,
        "cross_protocol_ptb_seeds_total": 2,
        "sync_delta_log_bytes": len('{"op":"upsert"}\n'),
    }


def test_prometheus_exporter_renders_knowdit_movescanner_and_consumer_metrics(tmp_path: Path) -> None:
    exp = _load_module("prom_exp_pkg23_render", "scripts/monitoring/shadow_prometheus_exporter.py")
    stats = {
        target: dict(executions=0, instructions_sum=0, coverage_hits=0, code_fb_edges_hit=0,
                     abort_seeds=0, objectives=0, queue=0, lcov_lines=0, eval_fresh=False)
        for target in exp.MOVY_TARGETS
    }

    def fake_probe(cmd, ttl=60.0):
        return 1 if cmd[0] in ("knowdit", "move-scanner") else 0

    with ExitStack() as stack:
        stack.enter_context(patch.object(exp, "get_movy_stats", return_value=stats))
        stack.enter_context(patch.object(exp, "get_movy_process_snapshot", return_value={}))
        stack.enter_context(patch.object(exp, "get_ram_used_bytes", return_value=1024))
        stack.enter_context(patch.object(exp, "check_socket", return_value=0))
        stack.enter_context(patch.object(exp, "get_dir_size_cached", return_value=0))
        stack.enter_context(patch.object(exp, "probe_cli_ok", side_effect=fake_probe))
        stack.enter_context(patch.object(exp, "probe_cvlm_available", return_value=0))
        stack.enter_context(patch.object(exp, "probe_neo4j_metrics", return_value=(None, None, None)))
        stack.enter_context(patch.object(exp, "_resolve_bin", return_value=None))
        stack.enter_context(patch.object(exp, "cached_call", side_effect=lambda k, t, fn, d: d))
        stack.enter_context(patch.object(exp.os.path, "exists", return_value=False))
        stack.enter_context(patch.object(exp.os.path, "isdir", return_value=False))
        stack.enter_context(patch.object(exp.subprocess, "check_output", return_value=""))
        text = exp.get_metrics_text()

    assert "shadow_knowdit_status 1\n" in text
    assert "shadow_movescanner_status 1\n" in text
    assert "shadow_kuzu_read_fail_closed_targets 0\n" in text
    assert "shadow_pyth_usable_targets 0\n" in text
    assert "shadow_grpc_hydration_valid_targets 0\n" in text
    assert "shadow_sync_delta_log_bytes 0\n" in text


def test_check_framework_metrics_includes_knowdit_ucb1_gate_pyth_hydration(tmp_path: Path, monkeypatch) -> None:
    cfm = _load_module("check_fw_pkg23", "scripts/monitoring/check_framework_metrics.py")
    body_9101 = "\n".join([
        "shadow_knowdit_status 1",
        'shadow_ucb1_arm_pulls{arm="Z3_DualSolver"} 12.0',
        'shadow_gate_rejections_total{gate="gate_b",reason="POSTERIOR"} 5',
        "shadow_pyth_usable_targets 0",
        "shadow_grpc_hydration_valid_targets 12",
    ])
    monkeypatch.setattr(cfm, "capture", lambda url: {"reachable": True, "samples": cfm.parse_samples(body_9101) if "9101" in url else {}})
    monkeypatch.setattr(cfm.time, "sleep", lambda _s: None)
    out_file = tmp_path / "fw_report.json"
    monkeypatch.setattr(sys, "argv", ["check_framework_metrics.py", "--output", str(out_file), "--interval", "1"])
    cfm.main()

    report = json.loads(out_file.read_text(encoding="utf-8"))
    for key in ("knowdit", "ucb1", "gate", "pyth", "hydration"):
        assert report["frameworks"][key]["status"] == "samples_observed", key


def test_sync_to_gcs_resolves_canonical_bucket_and_dry_run_manifest(tmp_path: Path) -> None:
    sync_mod = _load_module("sync_to_gcs_pkg23", "cloud_platform/sync_to_gcs.py")

    cfg = sync_mod.resolve_gcs_sync_config()
    assert cfg["project_id"] == "project-6edb9a2f-24f9-4dec-a8c"
    assert cfg["bucket_name"] == "project-6edb9a2f-24f9-4dec-a8c-import-513712-asi-arch-artifacts"

    summary = sync_mod.sync_artifacts(dry_run=True, strict=True)
    assert summary["dry_run"] is True
    assert summary["bucket_name"] == "project-6edb9a2f-24f9-4dec-a8c-import-513712-asi-arch-artifacts"
    assert summary["missing_files"] == []
    assert summary["uploaded_count"] == len(sync_mod.SYNC_SPECS)
    assert all(item["gcs_uri"].startswith("gs://project-6edb9a2f-24f9-4dec-a8c-import-513712-asi-arch-artifacts/") for item in summary["uploaded"])

    with pytest.raises(FileNotFoundError, match="Missing sync artifacts"):
        sync_mod.sync_artifacts(repo_root=tmp_path, dry_run=True, strict=True)


def test_shadow_memory_mcp_no_legacy_cosmos_fallback_and_search_bounds(monkeypatch) -> None:
    mem_mcp = _load_module("shadow_memory_mcp_pkg23", "scripts/shadow_memory_mcp.py")

    for k in ("COSMOS_ENDPOINT", "COSMOS_DATABASE", "COSMOS_CONTAINER", "SHADOW_SEARCH_ENDPOINT", "SHADOW_SEARCH_INDEX"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("SHADOW_COSMOS_ENDPOINT", "https://old.invalid")
    monkeypatch.setenv("SHADOW_APPROVED_FOR_CLOUD_ONLY", "false")

    health = mem_mcp.memory_health()
    assert health["read_only"] is True
    assert health["cosmos_settings_present"] is False
    assert health["search_settings_present"] is False
    assert "endpoint" not in " ".join(health)
    for method in (mem_mcp.list_decisions, mem_mcp.list_progress):
        with pytest.raises(RuntimeError, match="Legacy Cosmos reads disabled"):
            method()
    with pytest.raises(ValueError, match="approved Azure Search target"):
        mem_mcp._search_plan("offline")
    monkeypatch.setenv("SHADOW_SEARCH_ENDPOINT", "https://example-fixture.search.windows.net")
    monkeypatch.setenv("SHADOW_SEARCH_INDEX", "test-index")

    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["json"] = json
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"value": [{"title": "T1", "source": "S1", "content": "x" * 5000}]},
        )

    fake_cred = SimpleNamespace(get_token=lambda scope: SimpleNamespace(token="tok-dummy"))
    results = mem_mcp._search_plan("cetus shift", top=999, credential=fake_cred, http_post=fake_post)
    assert captured["url"] == "https://example-fixture.search.windows.net/indexes/test-index/docs/search?api-version=2024-07-01"
    assert captured["json"]["top"] == mem_mcp.MAX_TOP
    assert captured["json"]["filter"] == "approved_for_cloud eq true"
    assert len(results) == 1
    assert len(results[0]["content"]) == mem_mcp.MAX_CHARS
