"""Regression tests for Domain Knowledge hydration, Kuzu W_DefectTriple upsert,
/dataflow cockpit extensions, and Prometheus exporter XSS + gauges (OpenClaw Brief C)."""

from __future__ import annotations

import builtins
import http.client
import json
import sys
import threading
from contextlib import ExitStack
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.monitoring import shadow_dataflow_analytics as dataflow_mod
from scripts.monitoring import shadow_prometheus_exporter as exporter
from scripts.ops import hydrate_domain_knowledge_and_kuzu_w as hydrate


def _sample_triples() -> list[dict]:
    return [
        {
            "triple_id": "TRIPLE-001",
            "protocol": "Cetus",
            "channel": "Betrag",
            "role": "Produzent",
            "pattern_code": "DOM-CETUS-SHLW-001",
            "severity": "CRITICAL",
        },
        {
            "triple_id": "TRIPLE-002",
            "protocol": "Scallop",
            "channel": "Zeit",
            "role": "Propagierer",
            "pattern_code": "DOM-SCALLOP-ORACLE-002",
            "severity": "HIGH",
        },
    ]


def test_hydrate_dry_run_no_kuzu_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Dry-run must read local sources without creating domain_live_pack.json or kuzu_db."""
    k_dir = tmp_path / "data" / "knowledge"
    k_dir.mkdir(parents=True)
    (k_dir / "defect_triples_sample.json").write_text(
        json.dumps(_sample_triples()), encoding="utf-8"
    )
    staging = tmp_path / "artifacts" / "memory_staging" / "architecture_and_swarm_chunks.jsonl"
    staging.parent.mkdir(parents=True)
    staging.write_text('{"chunk_id":"c1","text":"architecture chunk"}\n', encoding="utf-8")

    kuzu_path = tmp_path / "kuzu_db"
    out_pack = k_dir / "domain_live_pack.json"

    monkeypatch.setattr(hydrate, "SHADOW_DATA_ROOT", tmp_path)
    monkeypatch.setattr(hydrate, "KNOWLEDGE_DIR", k_dir)
    monkeypatch.setattr(hydrate, "STAGING_CHUNKS", staging)
    monkeypatch.setattr(hydrate, "KUZU_DB_PATH", kuzu_path)
    monkeypatch.setattr(hydrate, "OUTPUT_PACK", out_pack)
    monkeypatch.setattr(sys, "argv", ["hydrate_domain_knowledge_and_kuzu_w.py", "--dry-run"])

    rc = hydrate.main()
    assert rc == 0
    assert not out_pack.exists()
    assert not kuzu_path.exists()


def test_hydrate_writes_pack_with_triples(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Non-dry-run writes domain_live_pack.json with domain_pack_loaded=True and idempotent Kuzu upsert."""
    k_dir = tmp_path / "data" / "knowledge"
    k_dir.mkdir(parents=True)
    (k_dir / "defect_triples_sample.json").write_text(
        json.dumps(_sample_triples()), encoding="utf-8"
    )
    staging = tmp_path / "artifacts" / "memory_staging" / "architecture_and_swarm_chunks.jsonl"
    staging.parent.mkdir(parents=True)
    staging.write_text('{"chunk_id":"c1"}\n{"chunk_id":"c2"}\n', encoding="utf-8")

    kuzu_path = tmp_path / "kuzu_db"
    out_pack = k_dir / "domain_live_pack.json"

    monkeypatch.setattr(hydrate, "SHADOW_DATA_ROOT", tmp_path)
    monkeypatch.setattr(hydrate, "KNOWLEDGE_DIR", k_dir)
    monkeypatch.setattr(hydrate, "STAGING_CHUNKS", staging)
    monkeypatch.setattr(hydrate, "KUZU_DB_PATH", kuzu_path)
    monkeypatch.setattr(hydrate, "OUTPUT_PACK", out_pack)
    monkeypatch.setattr(sys, "argv", ["hydrate_domain_knowledge_and_kuzu_w.py"])

    assert hydrate.main() == 0
    assert out_pack.is_file()
    pack = json.loads(out_pack.read_text(encoding="utf-8"))
    assert pack["domain_pack_loaded"] is True
    assert pack["g1_triples_total"] == 2
    assert pack["g1_hits"] == 2
    assert pack["staging_chunks"] == 2

    # Second run must upsert idempotently without resetting Kuzu DB
    assert hydrate.main() == 0

    try:
        import kuzu
    except ImportError:
        kuzu = None
    if kuzu is not None:
        assert pack["kuzu_w_rows_upserted"] == 2
        db = kuzu.Database(str(kuzu_path), read_only=True)
        conn = kuzu.Connection(db)
        try:
            cnt = conn.execute("MATCH (n:W_DefectTriple) RETURN count(n)").get_next()[0]
            assert cnt == 2
        finally:
            conn.close()
            db.close()


def test_path_containment_raises_on_traversal(tmp_path: Path) -> None:
    """_resolve_contained_path must reject parent traversal, sibling prefix escape, and absolute paths."""
    with pytest.raises(ValueError):
        hydrate._resolve_contained_path(tmp_path, "../../../etc/passwd")
    with pytest.raises(ValueError):
        hydrate._resolve_contained_path(tmp_path, f"../{tmp_path.name}_evil/secret.json")
    with pytest.raises(ValueError):
        hydrate._resolve_contained_path(tmp_path, "/etc/passwd")
    with pytest.raises(ValueError):
        dataflow_mod._resolve_contained_path(tmp_path, "../../escape.json")

    valid = hydrate._resolve_contained_path(tmp_path, "data/knowledge/domain_live_pack.json")
    assert valid.is_relative_to(tmp_path.resolve())


def test_bq_pull_returns_empty_on_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Offline or missing BigQuery SDK must fail soft with [] and block unsafe table names."""
    real_import = builtins.__import__

    def _blocked_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name.startswith("google.cloud"):
            raise ImportError("offline test environment")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _blocked_import)
    assert hydrate.try_bigquery_pull("defect_triples_pareto_796") == []
    assert hydrate.try_bigquery_pull("bad_table; DROP TABLE x") == []


def test_prometheus_xss_header_text_plain(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exporter /metrics uses text/plain + charset=utf-8, escapes HTML/XSS, and exports 7 new gauges."""
    ipc_dir = tmp_path / "shm_ipc"
    mem_dir = tmp_path / "data" / "memory"
    knowledge_dir = tmp_path / "data" / "knowledge"
    ipc_dir.mkdir(parents=True)
    mem_dir.mkdir(parents=True)
    knowledge_dir.mkdir(parents=True)

    (ipc_dir / "strategy_pivots.jsonl").write_text(
        json.dumps({"target": "scallop_protocol", "reason": "abort_rate"}) + "\n",
        encoding="utf-8",
    )
    (knowledge_dir / "domain_live_pack.json").write_text(
        json.dumps({"domain_pack_loaded": True, "g1_hits": 10}),
        encoding="utf-8",
    )
    monkeypatch.setenv("SHADOW_DATA_ROOT", str(tmp_path))

    # Include an XSS payload in a Movy label/arm to verify html.escape sanitizes output
    with ExitStack() as stack:
        stack.enter_context(patch.object(exporter, "IPC_DIR", str(ipc_dir)))
        stack.enter_context(patch.object(exporter, "SOPHIA_DB", str(mem_dir / "missing.db")))
        stack.enter_context(patch.object(exporter, "SHADOW_UNIFIED_SQLITE", str(tmp_path / "none.db")))
        stack.enter_context(patch.object(exporter, "MOVY_L0_L9_STATUS_JSON", str(tmp_path / "none.json")))
        stack.enter_context(patch.object(exporter, "_CACHED_METRICS_TEXT", ""))
        stack.enter_context(
            patch.object(
                exporter,
                "get_movy_stats",
                return_value={
                    t: {
                        "executions": 2000 if t == "scallop_protocol" else 0,
                        "instructions_sum": 0,
                        "coverage_hits": 1 if t == "scallop_protocol" else 0,
                        "code_fb_edges_hit": 0,
                        "abort_seeds": 1990 if t == "scallop_protocol" else 0,
                        "objectives": 0,
                        "queue": 0,
                        "lcov_lines": 0,
                        "eval_fresh": False,
                    }
                    for t in exporter.MOVY_TARGETS
                },
            )
        )
        stack.enter_context(
            patch.object(
                exporter,
                "get_ucb1_arm_metrics",
                return_value={"<script>alert(1)</script>": {"pulls": 1.0, "reward_ema": 0.5, "penalty": 0.0}},
            )
        )
        stack.enter_context(patch.object(exporter, "get_movy_process_snapshot", return_value={}))
        stack.enter_context(patch.object(exporter, "get_ram_used_bytes", return_value=0))
        stack.enter_context(patch.object(exporter, "check_socket", return_value=0))
        stack.enter_context(patch.object(exporter, "get_dir_size_cached", return_value=0))
        stack.enter_context(patch.object(exporter, "probe_cli_ok", return_value=0))
        stack.enter_context(patch.object(exporter, "probe_cvlm_available", return_value=0))
        stack.enter_context(patch.object(exporter, "probe_neo4j_metrics", return_value=(None, None, None)))
        stack.enter_context(patch.object(exporter, "_resolve_bin", return_value=None))
        stack.enter_context(patch.object(exporter, "cached_call", side_effect=lambda k, t, fn, d: d))
        stack.enter_context(patch.object(exporter.urllib.request, "urlopen", side_effect=OSError("isolated")))
        stack.enter_context(patch.object(exporter.subprocess, "check_output", return_value=""))

        server = HTTPServer(("127.0.0.1", 0), exporter.MetricsHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            try:
                conn.request("GET", "/metrics")
                resp = conn.getresponse()
                assert resp.status == 200
                ctype = resp.getheader("Content-Type", "")
                assert ctype.startswith("text/plain")
                assert "charset=utf-8" in ctype
                assert resp.getheader("X-Content-Type-Options") == "nosniff"
                body = resp.read().decode("utf-8")

                assert "<script>" not in body
                assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body
                for metric_name in (
                    "shadow_vm_ram_avail_mb ",
                    "shadow_vm_swap_used_mb ",
                    "shadow_vm_load_1m ",
                    "shadow_vm_active_framework_procs ",
                    "shadow_framework_stagnant_targets 1",
                    "shadow_strategy_pivots_total 1",
                    "shadow_domain_pack_loaded 1.0",
                ):
                    assert metric_name in body

                conn.request("GET", "/dataflow")
                dresp = conn.getresponse()
                assert dresp.status == 200
                df = json.loads(dresp.read().decode("utf-8"))
                assert "vm_resources" in df
                assert "knowledge_and_graphs" in df
                assert "framework_performance" in df
                assert df["knowledge_and_graphs"]["domain_pack_loaded"] is True
                assert df["strategy_pivots_total"] == 1

                conn.request("GET", "/%3Cscript%3Ealert(1)%3C/script%3E")
                err_resp = conn.getresponse()
                assert err_resp.status == 404
                err_body = err_resp.read().decode("utf-8")
                assert "<script>" not in err_body
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()
