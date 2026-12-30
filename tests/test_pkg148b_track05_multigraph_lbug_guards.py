"""PKG-148B Track 05: LadybugDB-primary hardening, FalkorDB hooks, ArcadeDB CVE guard, DuckPGQ read-only.

Honesty contracts under test:
- FalkorDB NOT_PROVISIONED is an honest status, never a fake OK (no version invented).
- DuckPGQ read-only mode never writes shadow_pgq.duckdb (rowid-CSR segfault hardening).
- ArcadeDB sync refuses known versions below 26.10.1 (CVE guard, no bypass).
- lbug_* metrics distinguish missing (NaN/None) from measured zero.
- Knowdit reads Neo4j credentials strictly from the environment (no hardcoding).
- The live-graph module never writes protected dual-graph Arrow artifacts (ERR-BUS-01).
- No production store is opened by these tests; all fixtures are temporary files.
"""

from __future__ import annotations

import importlib
import io
import json
import math
import os
from pathlib import Path
import sys
import urllib.request

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from edge_memory import sync_unified_multi_graph as sumg  # noqa: E402
from scripts.monitoring import shadow_closed_loop_and_telemetry_engine as closed_loop  # noqa: E402
from scripts.monitoring import shadow_prometheus_exporter as exporter  # noqa: E402


def _clear_lbug_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    isolate_file_probes: bool = False,
) -> None:
    monkeypatch.setattr(exporter, "IPC_DIR", str(tmp_path))
    monkeypatch.setattr(exporter, "LOCAL_MEMORY_DIR", tmp_path)
    monkeypatch.setattr(exporter, "VM_SHADOW_DIR", str(tmp_path))
    monkeypatch.setenv("SHADOW_DATA_ROOT", str(tmp_path))
    for var in ("SHADOW_LADYBUG_CPG_DB_PATH", "SHADOW_FALKORDB_URI"):
        monkeypatch.delenv(var, raising=False)
    if isolate_file_probes:
        # PKG162-ENV-CONTRACT-CLOSURE (fixture isolation only -- production
        # code untouched): probe_lbug_metrics() consults a last-resort
        # candidate dir (/srv/shadow/prod/data/memory) that exists on the
        # VMs with REAL production artifacts and cannot be redirected via
        # the patched attributes above.  The missing-vs-zero honesty
        # contract requires FULL fixture isolation: file-existence probes
        # are scoped to tmp_path, so a missing fixture honestly stays NaN
        # and no live production count can leak into the contract test.
        # No skip/xfail/gate loosening, no live-count hardcoding: the
        # positive summary+arrow roundtrip still measures REAL fixture
        # counts, and present production data keeps its real values
        # outside these isolated contract tests.
        real_isfile = os.path.isfile

        def _tmp_scoped_isfile(path, *args, **kwargs):
            candidate = os.fspath(path)
            return candidate.startswith(str(tmp_path)) and real_isfile(candidate)

        monkeypatch.setattr(os.path, "isfile", _tmp_scoped_isfile)


def test_falkordb_status_is_honest_not_provisioned(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _clear_lbug_env(monkeypatch, tmp_path)
    monkeypatch.setenv("SHADOW_FALKORDB_URI", "127.0.0.1:1")
    monkeypatch.setattr("shutil.which", lambda name: None)
    for probe_result in (sumg.probe_falkordb_status(), exporter.probe_falkordb_status()):
        assert probe_result["status"] == "NOT_PROVISIONED"
        assert probe_result["server_binary"] is None
        assert probe_result["endpoint_reachable"] is False
        assert probe_result["version"] is None
        assert probe_result["expected_version"] == "6.2.1"


def test_arcadedb_version_parser_and_minimum() -> None:
    assert sumg._parse_arcadedb_version_tuple("26.10.1") == (26, 10, 1)
    assert sumg._parse_arcadedb_version_tuple("26.1.0") == (26, 1, 0)
    assert sumg._parse_arcadedb_version_tuple("ArcadeDB") is None
    assert sumg._parse_arcadedb_version_tuple(None) is None
    assert sumg.ARCADEDB_MIN_SECURE_VERSION == (26, 10, 1)
    assert (26, 1, 0) < sumg.ARCADEDB_MIN_SECURE_VERSION
    assert "CVE-2026-114059" in sumg.ARCADEDB_GUARD_CVES


def test_sync_arcadedb_store_blocks_known_insecure_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARCADEDB_HTTP_URL", "http://127.0.0.1:2480")
    monkeypatch.setenv("ARCADEDB_USER", "root")
    monkeypatch.setenv("ARCADEDB_PASSWORD", "test-secret-only-local")

    class _FakeResp:
        def __init__(self, body: dict) -> None:
            self._buf = io.BytesIO(json.dumps(body).encode("utf-8"))

        def read(self) -> bytes:
            return self._buf.read()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

    def _fake_urlopen(req, timeout=4.0):
        if "/api/v1/server" in req.full_url:
            return _FakeResp({"version": "26.1.0"})
        return _FakeResp({"result": []})

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    res = sumg.sync_arcadedb_store(tmp_path, [], [], [], [])
    assert res["status"] == "BLOCKED_ARCADEDB_CVE_VERSION"
    assert res["server_version"] == "26.1.0"
    assert res["required_min_version"] == "26.10.1"
    assert "CVE-2026-114059" in res["cve_guard"]


def test_duckpgq_read_only_mode_verifies_store_without_writes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import duckdb

    mem = tmp_path / "mem"
    mem.mkdir()
    con = duckdb.connect(str(mem / "shadow_pgq.duckdb"))
    con.execute("CREATE TABLE pgq_nodes (node_id TEXT, csr_idx INTEGER)")
    con.execute("INSERT INTO pgq_nodes VALUES ('n1', 0), ('n2', 1)")
    con.execute("CREATE TABLE sentinel_no_write (marker TEXT)")
    con.close()

    monkeypatch.setenv("SHADOW_DUCKPGQ_READ_ONLY", "1")
    res = sumg.sync_duckdb_pgq_store(mem, [], [])
    assert res["status"] == "READ_ONLY_VERIFIED"
    assert res["mode"] == "read_only"
    assert res["pgq_nodes"] == 2
    assert res["pgq_edges"] is None
    assert res["pgq_sink_distances"] is None

    check_con = duckdb.connect(str(mem / "shadow_pgq.duckdb"))
    tables = {row[0] for row in check_con.execute("SHOW TABLES").fetchall()}
    check_con.close()
    assert tables == {"pgq_nodes", "sentinel_no_write"}


def test_duckpgq_read_only_mode_missing_store_is_not_measured_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHADOW_DUCKPGQ_READ_ONLY", "1")
    res = sumg.sync_duckdb_pgq_store(tmp_path, [], [])
    assert res["status"] == "DUCKDB_MISSING"
    assert res["table_count"] is None
    assert res["pgq_nodes"] is None
    assert not (tmp_path / "shadow_pgq.duckdb").exists()


def test_bq_loader_skips_duckdb_writes_in_read_only_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHADOW_DUCKPGQ_READ_ONLY", "1")
    res = sumg.load_native_bq_offline_tables_into_duckpgq_and_neo4j(
        memory_dir=tmp_path,
        neo4j_uri="bolt://127.0.0.1:1",
    )
    assert res["status"] == "SKIPPED_DUCKPGQ_READ_ONLY"
    assert res["duckpgq_mode"] == "read_only_no_write"
    assert not (tmp_path / "shadow_pgq.duckdb").exists()


def test_publish_lbug_store_summary_counts_and_missing_semantics(tmp_path: Path) -> None:
    mem = tmp_path / "memory"
    mem.mkdir()
    (mem / "graphnosis.gai").write_text(
        json.dumps(
            {
                "nodes": {},
                "edges": {},
                "assertions": {
                    "a1": {"status": "STALE"},
                    "a2": {"status": "CONFIRMED"},
                    "a3": {"status": "STALE"},
                },
            }
        ),
        encoding="utf-8",
    )
    summary = sumg.publish_lbug_store_summary(
        mem,
        ladybug_sync_result={
            "status": "EMBEDDED_SYNCED",
            "counts": {"dual_graph_nodes": 178, "dual_graph_edges": 101, "defect_classes": 30},
        },
        cpg_probe={"status": "MISSING", "counts": None},
    )
    assert summary["status"] == "PUBLISHED"
    assert summary["primary_store"] == "ladybug"
    assert summary["counts"]["ladybug_dual_graph_nodes"] == 178
    assert summary["counts"]["ladybug_dual_graph_edges"] == 101
    assert summary["counts"]["stale_count"] == 2
    assert summary["counts"]["ladybug_cpg_ast_facts"] is None
    assert summary["counts"]["ladybug_nodes_total"] is None
    assert summary["missing_note"].startswith("None values")
    written = json.loads((mem / "lbug_store_summary.json").read_text(encoding="utf-8"))
    assert written["counts"] == summary["counts"]


def test_probe_ladybug_cpg_store_readonly_reports_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SHADOW_LADYBUG_CPG_DB_PATH", raising=False)
    res = sumg.probe_ladybug_cpg_store_readonly(tmp_path)
    assert res["status"] == "MISSING"
    assert res["counts"] is None
    assert res["reason"] == "ladybug_cpg_store_missing"


def test_exporter_lbug_metrics_missing_is_nan_never_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_lbug_env(monkeypatch, tmp_path, isolate_file_probes=True)
    metrics = exporter.probe_lbug_metrics()
    for key in ("nodes", "edges", "cpg_ast_facts", "dual_graph_edges", "stale_count", "l2_arrow_rows"):
        assert math.isnan(metrics[key])
    assert metrics["sources"] == []


def test_exporter_lbug_metrics_real_counts_from_summary_and_arrow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import pyarrow as pa

    ipc = tmp_path / "ipc"
    ipc.mkdir()
    (ipc / "lbug_store_summary.json").write_text(
        json.dumps(
            {
                "counts": {
                    "ladybug_nodes_total": 55105,
                    "ladybug_edges_total": 61234,
                    "ladybug_cpg_ast_facts": 78569,
                    "ladybug_dual_graph_edges": 101,
                    "stale_count": 3,
                }
            }
        ),
        encoding="utf-8",
    )
    tbl = pa.table({"w": ["W1", "W2", "W3", "W4", "W5", "W6", "W7"]})
    sink = pa.BufferOutputStream()
    with pa.ipc.new_stream(sink, tbl.schema) as writer:
        writer.write_table(tbl)
    (ipc / "lbug_l2_w1_w10.arrow").write_bytes(sink.getvalue().to_pybytes())

    _clear_lbug_env(monkeypatch, tmp_path, isolate_file_probes=True)
    monkeypatch.setattr(exporter, "IPC_DIR", str(ipc))
    metrics = exporter.probe_lbug_metrics()
    assert metrics["nodes"] == 55105
    assert metrics["edges"] == 61234
    assert metrics["cpg_ast_facts"] == 78569
    assert metrics["dual_graph_edges"] == 101
    assert metrics["stale_count"] == 3
    assert metrics["l2_arrow_rows"] == 7
    assert "lbug_store_summary.json" in metrics["sources"]
    assert "lbug_l2_w1_w10.arrow" in metrics["sources"]


def test_exporter_metrics_text_exposes_lbug_and_falkordb_metrics(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(exporter, "probe_neo4j_metrics", lambda: (None, None, None))
    monkeypatch.setattr(
        exporter,
        "probe_lbug_metrics",
        lambda: {
            "nodes": 55105.0,
            "edges": 61234.0,
            "cpg_ast_facts": 78569.0,
            "dual_graph_edges": 101.0,
            "dual_graph_nodes": 178.0,
            "stale_count": 3.0,
            "l2_arrow_rows": 54964.0,
            "cpg_projection_rows": math.nan,
            "dual_graph_stream_rows": 446.0,
            "sources": ["lbug_store_summary.json"],
        },
    )
    monkeypatch.setattr(
        exporter,
        "probe_falkordb_status",
        lambda: {
            "status": "NOT_PROVISIONED",
            "expected_version": "6.2.1",
            "server_binary": None,
            "endpoint": "127.0.0.1:6379",
            "endpoint_reachable": False,
            "version": None,
            "version_source": None,
        },
    )
    text = exporter.get_metrics_text()
    assert "shadow_lbug_nodes 55105" in text
    assert "shadow_lbug_cpg_ast_facts 78569" in text
    assert "shadow_lbug_dual_graph_edges 101" in text
    assert "shadow_lbug_stale_count 3" in text
    assert "shadow_lbug_l2_arrow_rows 54964" in text
    assert "shadow_falkordb_status 0" in text


def test_closed_loop_lbug_summary_probe_missing_and_present(tmp_path: Path) -> None:
    missing_data, missing_reason = closed_loop.probe_lbug_store_summary(str(tmp_path / "absent.json"))
    assert missing_data is None
    assert "lbug_store_summary_missing" in missing_reason
    summary_path = tmp_path / "lbug_store_summary.json"
    summary_path.write_text(json.dumps({"counts": {"ladybug_nodes_total": 5}}), encoding="utf-8")
    data, err = closed_loop.probe_lbug_store_summary(str(summary_path))
    assert err is None
    assert data["counts"]["ladybug_nodes_total"] == 5


def test_knowdit_neo4j_env_chain_no_hardcoded_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    env_vars = (
        "SHADOW_NEO4J_URI",
        "NEO4J_URI",
        "SHADOW_NEO4J_BOLT_URL",
        "SHADOW_NEO4J_USER",
        "NEO4J_USER",
        "SHADOW_NEO4J_PASS",
        "NEO4J_PASSWORD",
    )
    for var in env_vars:
        monkeypatch.delenv(var, raising=False)
    import scripts.knowdit_rex_ityfuzz_graph_engine as knowdit

    module = importlib.reload(knowdit)
    assert module.NEO4J_URI == "bolt://127.0.0.1:7687"
    assert module.NEO4J_USER == "neo4j"
    assert module.NEO4J_PASS == ""

    monkeypatch.setenv("NEO4J_URI", "bolt://10.0.0.9:7687")
    monkeypatch.setenv("NEO4J_PASSWORD", "env-only-secret")
    module = importlib.reload(knowdit)
    assert module.NEO4J_URI == "bolt://10.0.0.9:7687"
    assert module.NEO4J_PASS == "env-only-secret"

    for var in env_vars:
        monkeypatch.delenv(var, raising=False)
    importlib.reload(knowdit)


def test_live_graph_never_writes_protected_dual_graph_arrow_artifacts(tmp_path: Path) -> None:
    from edge_memory import live_graph_analytics_and_sheaf_mutator as lga

    with pytest.raises(ValueError, match="ERR-BUS-01"):
        lga._atomic_write_json(tmp_path / "dual_graph_projection_stream.arrow", {})
    with pytest.raises(ValueError, match="ERR-BUS-01"):
        lga._atomic_write_json(tmp_path / "kuzu_cpg_projection.arrow", {})
    lga._atomic_write_json(tmp_path / "graph_analytics_summary.json", {"ok": True})
    assert json.loads((tmp_path / "graph_analytics_summary.json").read_text(encoding="utf-8")) == {"ok": True}
