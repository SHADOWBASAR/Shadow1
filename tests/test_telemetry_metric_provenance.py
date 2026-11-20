"""Source provenance and V13 E0.6 honest telemetry contract tests; no live services.

Aligned with E0.6 `:9090` (`scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py`):
- `kuzu_nodes` / `kuzu_edges` / `kuzu_tables` are strictly decoupled from SQLite `graph_nodes`/`graph_edges`.
- Unavailable or failed probes emit Prometheus `NaN` (and RFC-8259 JSON `null`), never silent `0`.
- Only Neo4j legacy aliases (`neo4j_nodes` -> `neo4j_dual_graph_nodes`, `neo4j_edges` -> `neo4j_relationships`) remain;
  no `kuzu_*` SQLite mirroring and no mislabeled `sophia_verified_findings` alias.
"""

import copy
import importlib.util
import json
import math
from pathlib import Path
import sqlite3
from types import SimpleNamespace

import pytest


@pytest.fixture
def engine(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py"
    spec = importlib.util.spec_from_file_location("telemetry_provenance_test_engine", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.GLOBAL_STATE = copy.deepcopy(module.GLOBAL_STATE)
    module._KUZU_PROBE_CACHE.update(
        {"key": None, "ts": 0.0, "result": (math.nan, math.nan, math.nan, "not_probed")}
    )
    monkeypatch.setattr(module, "KUZU_PROBE_TTL_SEC", 0.0)
    for name in (
        "SQLITE_ASI_ARCH",
        "SQLITE_UNIFIED",
        "GRAPHNOSIS_GAI",
        "KUZU_DB_PATH",
        "LIVE_FINDINGS_SUMMARY_JSON",
    ):
        monkeypatch.setattr(module, name, str(tmp_path / name))
    monkeypatch.setattr(module, "METRICS_FILE", str(tmp_path / "metrics.prom"))
    monkeypatch.setattr(module, "LIVE_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(module, "_discover_movy_runs", lambda: [])
    monkeypatch.setattr(module, "probe_active_movy_workers", lambda: (0, None))
    monkeypatch.setattr(module, "check_port_open", lambda host, port, timeout=0.5: port == 7687)
    monkeypatch.setattr(module, "probe_sui_fork_checkpoint", lambda port=9002: math.nan)

    def forbid_network(*args, **kwargs):
        raise AssertionError("Telemetry tests must not access the network")

    monkeypatch.setattr(module.socket, "socket", forbid_network)
    return module


def test_collection_keeps_sqlite_mirror_kuzu_and_neo4j_label_counts_strictly_separate(engine, monkeypatch):
    with sqlite3.connect(engine.SQLITE_ASI_ARCH) as conn:
        conn.execute("CREATE TABLE graph_nodes (id INTEGER)")
        conn.execute("CREATE TABLE graph_edges (id INTEGER)")
        conn.executemany("INSERT INTO graph_nodes VALUES (?)", [(1,), (2,), (3,)])
        conn.executemany("INSERT INTO graph_edges VALUES (?)", [(1,), (2,)])

    # Kuzu L2 count comes strictly from probe_kuzu_counts (independent of SQLite graph_nodes/graph_edges)
    monkeypatch.setattr(engine, "probe_kuzu_counts", lambda _p=None: (101, 202, 7, None))

    queries = []
    closed = []

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def run(self, query):
            queries.append(query)
            # The fake database has 29 nodes in total, of which only 5 carry
            # DualGraphNode. All 13 relationships are counted regardless of label.
            count = 5 if "n:DualGraphNode" in query else 13 if "[r]" in query else 29
            return SimpleNamespace(single=lambda: {"cnt": count})

    driver = SimpleNamespace(session=Session, close=lambda: closed.append(True))
    engine.GraphDatabase = SimpleNamespace(driver=lambda *args, **kwargs: driver)

    engine.collect_telemetry()
    state = engine.GLOBAL_STATE
    assert state["sqlite_graph_nodes"] == 3
    assert state["sqlite_graph_edges"] == 2
    assert state["kuzu_nodes"] == 101
    assert state["kuzu_edges"] == 202
    assert state["kuzu_tables"] == 7
    assert state["neo4j_dual_graph_nodes"] == state["neo4j_nodes"] == 5
    assert state["neo4j_relationships"] == state["neo4j_edges"] == 13
    assert state["neo4j_dual_graph_synced"] == 1
    assert queries == [
        "MATCH (n:DualGraphNode) RETURN count(n) as cnt",
        "MATCH ()-[r]->() RETURN count(r) as cnt",
    ]
    assert closed == [True]

    # A fresh collection follows the real SQLite table without leaking into Kuzu or Neo4j.
    with sqlite3.connect(engine.SQLITE_ASI_ARCH) as conn:
        conn.execute("INSERT INTO graph_nodes VALUES (4)")
    engine.collect_telemetry()
    assert state["sqlite_graph_nodes"] == 4
    assert state["kuzu_nodes"] == 101
    assert state["neo4j_dual_graph_nodes"] == 5


def test_renderer_exports_decoupled_sqlite_kuzu_neo4j_and_no_sophia_verified_alias(engine):
    # Exercise the existing renderer directly, with distinct SQLite vs Kuzu values.
    engine.GLOBAL_STATE.update(
        sqlite_graph_nodes=7,
        sqlite_graph_edges=11,
        kuzu_nodes=7168,
        kuzu_edges=72041,
        kuzu_tables=35,
        neo4j_dual_graph_nodes=17,
        neo4j_nodes=17,
        neo4j_relationships=23,
        neo4j_edges=23,
    )
    rendered = engine.write_prometheus_metrics()
    samples = {
        line.split()[0]: line.split()[1]
        for line in rendered.splitlines() if line and not line.startswith("#")
    }
    assert samples["sqlite_graph_nodes"] == "7"
    assert samples["sqlite_graph_edges"] == "11"
    assert samples["kuzu_nodes"] == "7168"
    assert samples["kuzu_edges"] == "72041"
    assert samples["kuzu_tables"] == "35"
    assert samples["neo4j_dual_graph_nodes"] == samples["neo4j_nodes_total"] == "17"
    assert samples["neo4j_relationships"] == samples["neo4j_edges_total"] == "23"
    assert "sophia_verified_findings" not in samples
    assert "sophia_verified_findings" not in rendered

    assert "# TYPE sqlite_graph_nodes gauge" in rendered
    assert "# TYPE kuzu_nodes gauge" in rendered
    assert "SQLite mirror; not Kuzu L2" in rendered
    assert "Real total nodes across NODE tables in Kuzu L1 (kuzu_db) database" in rendered
    assert "DualGraphNode label subset, not all Neo4j nodes" in rendered
    assert "all directed relationships, not only verified or DualGraph" in rendered

    saved = json.loads(Path(engine.LIVE_STATE_FILE).read_text(encoding="utf-8"))
    assert saved["deprecated_metric_aliases"] == {
        "neo4j_nodes": "neo4j_dual_graph_nodes",
        "neo4j_edges": "neo4j_relationships",
    }
    assert "not Kuzu L2" in saved["metric_sources"]["sqlite_graph_nodes"]
    assert "isolated read_only subprocess" in saved["metric_sources"]["kuzu_nodes"]
    assert "label subset" in saved["metric_sources"]["neo4j_dual_graph_nodes"]
    assert Path(engine.METRICS_FILE).read_text(encoding="utf-8") == rendered


def test_unavailable_sources_emit_honest_nan_and_json_null_never_silent_zero(engine, monkeypatch):
    engine.GraphDatabase = None
    monkeypatch.setattr(engine, "probe_kuzu_counts", lambda _p=None: (math.nan, math.nan, math.nan, "kuzu_missing"))
    engine.collect_telemetry()
    for key in (
        "sqlite_graph_nodes",
        "sqlite_graph_edges",
        "kuzu_nodes",
        "kuzu_edges",
        "kuzu_tables",
        "neo4j_dual_graph_nodes",
        "neo4j_relationships",
        "neo4j_nodes",
        "neo4j_edges",
        "neo4j_dual_graph_synced",
    ):
        assert math.isnan(engine.GLOBAL_STATE[key]), f"Expected {key} to be NaN when unavailable"

    rendered = engine.write_prometheus_metrics()
    samples = {
        line.split()[0]: line.split()[1]
        for line in rendered.splitlines() if line and not line.startswith("#")
    }
    for metric in (
        "sqlite_graph_nodes",
        "kuzu_nodes",
        "neo4j_dual_graph_nodes",
        "neo4j_dual_graph_synced",
    ):
        assert samples[metric] == "NaN"
    saved = json.loads(Path(engine.LIVE_STATE_FILE).read_text(encoding="utf-8"))
    assert saved["kuzu_nodes"] is None
    assert saved["sqlite_graph_nodes"] is None
    assert saved["neo4j_dual_graph_nodes"] is None


def test_committed_duplicate_seed_refreshes_only_sqlite_gauges_not_kuzu(engine):
    engine.GLOBAL_STATE["kuzu_nodes"] = 999
    engine.GLOBAL_STATE["kuzu_edges"] = 888
    with sqlite3.connect(engine.SQLITE_ASI_ARCH) as conn:
        conn.execute("CREATE TABLE graph_nodes (node_id TEXT PRIMARY KEY)")
        conn.execute("CREATE TABLE graph_edges (edge_id TEXT PRIMARY KEY)")
        # Repeated feedback for the same seed commits successfully both times,
        # while the second INSERT OR IGNORE adds no rows.
        for _ in range(2):
            conn.execute("INSERT OR IGNORE INTO graph_nodes VALUES ('FEEDBACK-SEED-1')")
            conn.execute("INSERT OR IGNORE INTO graph_edges VALUES ('EDGE-SOLVE-1')")
            conn.commit()
            assert engine.refresh_sqlite_graph_gauges(conn) is True
            assert engine.GLOBAL_STATE["sqlite_graph_nodes"] == 1
            assert engine.GLOBAL_STATE["sqlite_graph_edges"] == 1
            # Kuzu gauges remain strictly decoupled from SQLite refreshes.
            assert engine.GLOBAL_STATE["kuzu_nodes"] == 999
            assert engine.GLOBAL_STATE["kuzu_edges"] == 888

        # A missing edge table must not publish a partial node count, even if
        # that count has changed. Keep previous SQLite gauges intact.
        conn.execute("INSERT INTO graph_nodes VALUES ('FEEDBACK-SEED-2')")
        conn.execute("DROP TABLE graph_edges")
        conn.commit()
        assert engine.refresh_sqlite_graph_gauges(conn) is False
        assert engine.GLOBAL_STATE["sqlite_graph_nodes"] == 1
        assert engine.GLOBAL_STATE["sqlite_graph_edges"] == 1
        assert engine.GLOBAL_STATE["kuzu_nodes"] == 999


def test_ops_agent_config_excludes_worker_logs_and_knowdit_has_no_static_db_poisoning(tmp_path, monkeypatch):
    repo_root = Path(__file__).resolve().parents[1]
    ops_cfg = (repo_root / "config" / "cloud-ops-agent-config.yaml").read_text(encoding="utf-8")
    # Ensure movy_runs/*.log is removed from include_paths while structured eval.jsonl stays active
    active_lines = [ln.strip() for ln in ops_cfg.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    assert "- /mnt/disks/shadow-data/movy_runs/*.log" not in active_lines
    assert "- /mnt/disks/shadow-data/movy_runs/*/output_latest/eval.jsonl" in active_lines
    assert "- /mnt/disks/shadow-data/shadow-rust-controller.log" in active_lines
    assert "- /mnt/disks/shadow-data/movy_orchestrator_systemd.log" in active_lines

    # Verify knowdit_rex_ityfuzz_graph_engine reports UNSUPPORTED_MOVE_V6_V7_BYTECODE & writes 0 DB rows
    kpath = repo_root / "scripts" / "knowdit_rex_ityfuzz_graph_engine.py"
    spec = importlib.util.spec_from_file_location("knowdit_under_test", kpath)
    kmod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(kmod)

    sophia_db = tmp_path / "asi_arch_memory.db"
    with sqlite3.connect(str(sophia_db)) as conn:
        conn.execute("CREATE TABLE sophia_episodes (episode_id TEXT PRIMARY KEY)")
        conn.execute("CREATE TABLE cognee_fp_penalties (strategy_arm TEXT PRIMARY KEY)")
        conn.commit()
    monkeypatch.setattr(kmod, "SOPHIA_DB", str(sophia_db))

    pkg = tmp_path / "demo_pkg"
    (pkg / "sources").mkdir(parents=True)
    (pkg / "sources" / "m.move").write_text("module demo::m { public fun f() {} }", encoding="utf-8")
    out_json = tmp_path / "knowdit_out.json"
    rc = kmod.main(["--package", str(pkg), "--output-json", str(out_json)])
    assert rc == 0
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["ityfuzz_status"] == "UNSUPPORTED_MOVE_V6_V7_BYTECODE"
    assert payload["ityfuzz_snapshots_active"] == 0
    assert payload["ityfuzz_snapshot_file"] is None
    assert payload["sophia_synced"] is False
    with sqlite3.connect(str(sophia_db)) as conn:
        assert conn.execute("SELECT count(*) FROM sophia_episodes").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM cognee_fp_penalties").fetchone()[0] == 0


def test_live_findings_summary_honest_nan_and_exact_counts(engine):
    # Missing summary file must emit honest NaN (and JSON null), never silent 0
    engine.collect_telemetry()
    for key in (
        "live_e3_bounties",
        "live_e2_witnesses",
        "live_gate_candidates",
        "live_rejected_fps",
    ):
        assert math.isnan(engine.GLOBAL_STATE[key]), f"Expected {key} to be NaN when summary missing"
    rendered_missing = engine.write_prometheus_metrics()
    samples_missing = {
        line.split()[0]: line.split()[1]
        for line in rendered_missing.splitlines() if line and not line.startswith("#")
    }
    assert samples_missing["shadow_live_e3_bounties"] == "NaN"
    assert samples_missing["shadow_live_e2_witnesses"] == "NaN"
    assert samples_missing["shadow_live_gate_candidates"] == "NaN"
    assert samples_missing["shadow_live_rejected_fps"] == "NaN"

    # Present summary file must emit exact integer gauges
    Path(engine.LIVE_FINDINGS_SUMMARY_JSON).write_text(
        json.dumps(
            {
                "e3_verified_bounties_count": 2,
                "e2_technical_witnesses_count": 5,
                "gate_candidates_seen": 11,
                "rejected_fps_total": 4,
            }
        ),
        encoding="utf-8",
    )
    engine.collect_telemetry()
    rendered_ok = engine.write_prometheus_metrics()
    samples_ok = {
        line.split()[0]: line.split()[1]
        for line in rendered_ok.splitlines() if line and not line.startswith("#")
    }
    assert samples_ok["shadow_live_e3_bounties"] == "2"
    assert samples_ok["shadow_live_e2_witnesses"] == "5"
    assert samples_ok["shadow_live_gate_candidates"] == "11"
    assert samples_ok["shadow_live_rejected_fps"] == "4"


