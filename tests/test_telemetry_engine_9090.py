"""Regression tests for :9090 Telemetry Engine (V13 E0.6).

Covers the 4 proven telemetry bugs fixed in E0.6:
1. movy_runs bound to real /proc / ps movy worker processes (never 0 when workers run; NaN on error).
2. kuzu_nodes / kuzu_edges strictly decoupled from SQLite graph_nodes / graph_edges
   (bounded RO subprocess or NaN when unavailable; never mirrored from SQLite).
3. unified_verified_findings exported under unified_graph_verified_findings (distinct from Sophia
   and asi_arch_verified_findings_v4; no mislabeled sophia_verified_findings).
4. Probe exceptions/unavailability emit Prometheus NaN (and strict JSON null), never silent 0.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import sqlite3
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest


def _load_engine_module():
    path = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "monitoring"
        / "shadow_closed_loop_and_telemetry_engine.py"
    )
    spec = importlib.util.spec_from_file_location("telemetry_engine_9090_under_test", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def engine(tmp_path, monkeypatch):
    mod = _load_engine_module()
    mod.GLOBAL_STATE = copy.deepcopy(mod.GLOBAL_STATE)
    mod._KUZU_PROBE_CACHE.update(
        {"key": None, "ts": 0.0, "result": (math.nan, math.nan, math.nan, "not_probed")}
    )
    monkeypatch.setattr(mod, "KUZU_PROBE_TTL_SEC", 0.0)
    monkeypatch.setattr(mod, "MOVY_RUNS_DIR", str(tmp_path / "movy_runs"))
    monkeypatch.setattr(mod, "SQLITE_ASI_ARCH", str(tmp_path / "asi_arch_memory.db"))
    monkeypatch.setattr(mod, "SQLITE_UNIFIED", str(tmp_path / "shadow_unified_graph.sqlite3"))
    monkeypatch.setattr(mod, "KUZU_DB_PATH", str(tmp_path / "kuzu_db"))
    monkeypatch.setattr(mod, "GRAPHNOSIS_GAI", str(tmp_path / "graphnosis.gai"))
    monkeypatch.setattr(mod, "METRICS_FILE", str(tmp_path / "metrics.prom"))
    monkeypatch.setattr(mod, "LIVE_STATE_FILE", str(tmp_path / "live_state.json"))
    monkeypatch.setattr(mod, "_discover_movy_runs", lambda: [])
    monkeypatch.setattr(mod, "check_port_open", lambda host, port, timeout=0.5: False)
    monkeypatch.setattr(mod, "probe_sui_fork_checkpoint", lambda port=9002: math.nan)

    def forbid_network(*args, **kwargs):
        raise AssertionError("Unit tests must not open real network sockets")

    monkeypatch.setattr(mod.socket, "socket", forbid_network)
    return mod


def _parse_prom_samples(rendered: str) -> dict[str, str]:
    out = {}
    for line in rendered.splitlines():
        if not line or line.startswith("#"):
            continue
        metric, val = line.split(None, 1)
        out[metric] = val.strip()
    return out


def _assert_strict_json(path: Path) -> dict:
    def reject_constant(val):
        raise AssertionError(f"Non-standard JSON constant emitted: {val}")

    return json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_constant)


def test_movy_runs_counts_real_proc_workers_and_ignores_zombies_and_python(engine, tmp_path):
    fake_proc = tmp_path / "fake_proc"
    fake_proc.mkdir()

    # 12 real active movy workers
    for pid in range(1001, 1013):
        pdir = fake_proc / str(pid)
        pdir.mkdir()
        (pdir / "comm").write_text("movy\n", encoding="utf-8")
        (pdir / "cmdline").write_bytes(b"/usr/local/bin/movy\x00sui\x00fuzz\x00--checkpoint\x0034208\x00")
        (pdir / "stat").write_text(f"{pid} (movy) R 1 1 1 0 -1 0\n", encoding="utf-8")

    # 1 zombie movy process -> must NOT be counted
    zdir = fake_proc / "2001"
    zdir.mkdir()
    (zdir / "comm").write_text("movy\n", encoding="utf-8")
    (zdir / "cmdline").write_bytes(b"/usr/local/bin/movy\x00sui\x00fuzz\x00")
    (zdir / "stat").write_text("2001 (movy) Z 1 1 1 0 -1 0\n", encoding="utf-8")

    # 1 python orchestrator whose args mention movy -> must NOT be counted
    pydir = fake_proc / "2002"
    pydir.mkdir()
    (pydir / "comm").write_text("python\n", encoding="utf-8")
    (pydir / "cmdline").write_bytes(b"/venv/bin/python\x00/Shadow1/scripts/movy_dual_solver_sync_orchestrator.py\x00")
    (pydir / "stat").write_text("2002 (python) S 1 1 1 0 -1 0\n", encoding="utf-8")

    count, err = engine.probe_active_movy_workers(proc_root=str(fake_proc))
    assert err is None
    assert count == 12


def test_movy_runs_ps_fallback_and_nan_on_probe_failure(engine, monkeypatch):
    # Force /proc unavailable, succeed via ps fallback
    ps_stdout = "\n".join(
        [
            "  PID STAT COMMAND         COMMAND",
            " 1221 Sl   movy            /usr/local/bin/movy sui fuzz --flash-wrapper cetus",
            " 1225 Sl   movy            /usr/local/bin/movy sui fuzz --flash-wrapper navi",
            " 1226 Z    movy            [movy] <defunct>",
            "  861 Ss   python          /venv/bin/python /Shadow1/scripts/shadow_movy_l0_l9_engine.py",
        ]
    )
    monkeypatch.setattr(
        engine.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(returncode=0, stdout=ps_stdout, stderr=""),
    )
    count, err = engine.probe_active_movy_workers(proc_root="/nonexistent_proc_path_e06")
    assert err is None
    assert count == 2

    # When both /proc and ps fail -> must emit NaN, never 0
    def failing_run(*a, **kw):
        raise OSError("ps unavailable")

    monkeypatch.setattr(engine.subprocess, "run", failing_run)
    count_fail, err_fail = engine.probe_active_movy_workers(proc_root="/nonexistent_proc_path_e06")
    assert math.isnan(count_fail)
    assert err_fail is not None


def test_kuzu_strictly_decoupled_from_sqlite_and_never_mirrors_sqlite(engine, tmp_path, monkeypatch):
    with sqlite3.connect(engine.SQLITE_ASI_ARCH) as conn:
        conn.execute("CREATE TABLE graph_nodes (id INTEGER)")
        conn.execute("CREATE TABLE graph_edges (id INTEGER)")
        conn.executemany("INSERT INTO graph_nodes VALUES (?)", [(i,) for i in range(15)])
        conn.executemany("INSERT INTO graph_edges VALUES (?)", [(i,) for i in range(25)])

    # Case 1: Kuzu DB file missing -> SQLite reports 15/25, Kuzu MUST report NaN (never 15/25 or 0)
    monkeypatch.setattr(engine, "probe_active_movy_workers", lambda: (12, None))
    engine.collect_telemetry()
    rendered = engine.write_prometheus_metrics()
    samples = _parse_prom_samples(rendered)
    assert samples["movy_runs"] == "12"
    assert samples["sqlite_graph_nodes"] == "15"
    assert samples["sqlite_graph_edges"] == "25"
    assert samples["kuzu_nodes"] == "NaN"
    assert samples["kuzu_edges"] == "NaN"
    assert samples["kuzu_tables"] == "NaN"

    # Case 2: Kuzu subprocess succeeds with distinct real counts -> Kuzu != SQLite
    Path(engine.KUZU_DB_PATH).write_bytes(b"placeholder-kuzu-file")
    monkeypatch.setattr(
        engine.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            returncode=0,
            stdout=json.dumps({"nodes": 7168, "edges": 72041, "tables": 35}),
            stderr="",
        ),
    )
    engine.collect_telemetry()
    rendered2 = engine.write_prometheus_metrics()
    samples2 = _parse_prom_samples(rendered2)
    assert samples2["sqlite_graph_nodes"] == "15"
    assert samples2["sqlite_graph_edges"] == "25"
    assert samples2["kuzu_nodes"] == "7168"
    assert samples2["kuzu_edges"] == "72041"
    assert samples2["kuzu_tables"] == "35"

    # Case 3: refresh_sqlite_graph_gauges updates ONLY sqlite_graph_* and never touches kuzu_*
    with sqlite3.connect(engine.SQLITE_ASI_ARCH) as conn:
        conn.execute("INSERT INTO graph_nodes VALUES (999)")
        conn.commit()
        assert engine.refresh_sqlite_graph_gauges(conn) is True
    assert engine.GLOBAL_STATE["sqlite_graph_nodes"] == 16
    assert engine.GLOBAL_STATE["kuzu_nodes"] == 7168
    assert engine.GLOBAL_STATE["kuzu_edges"] == 72041

    # Case 4: Kuzu subprocess fails (lock contention / crash / timeout) -> NaN, never SQLite or 0
    monkeypatch.setattr(
        engine.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            returncode=1,
            stdout="",
            stderr="RuntimeError: IO exception: Could not set lock on file",
        ),
    )
    monkeypatch.setattr(engine.time, "sleep", lambda _s: None)
    engine.collect_telemetry()
    rendered3 = engine.write_prometheus_metrics()
    samples3 = _parse_prom_samples(rendered3)
    assert samples3["sqlite_graph_nodes"] == "16"
    assert samples3["kuzu_nodes"] == "NaN"
    assert samples3["kuzu_edges"] == "NaN"
    assert samples3["kuzu_tables"] == "NaN"


def test_real_kuzu_ro_subprocess_when_kuzu_installed(engine, tmp_path):
    kuzu = pytest.importorskip("kuzu")
    kdb_path = str(tmp_path / "real_kuzu_test.db")
    db = kuzu.Database(kdb_path)
    conn = kuzu.Connection(db)
    conn.execute("CREATE NODE TABLE FunctionNode(id STRING, PRIMARY KEY (id))")
    conn.execute("CREATE REL TABLE CallsEdge(FROM FunctionNode TO FunctionNode)")
    conn.execute("CREATE (:FunctionNode {id: 'f1'}), (:FunctionNode {id: 'f2'}), (:FunctionNode {id: 'f3'})")
    conn.execute("MATCH (a:FunctionNode {id: 'f1'}), (b:FunctionNode {id: 'f2'}) CREATE (a)-[:CallsEdge]->(b)")
    del conn
    del db

    nodes, edges, tables, err = engine.probe_kuzu_counts(kdb_path, timeout_sec=15.0, ttl_sec=0.0)
    assert err is None
    assert nodes == 3
    assert edges == 1
    assert tables == 2


def test_distinct_finding_metrics_no_sophia_mislabeling(engine, monkeypatch):
    with sqlite3.connect(engine.SQLITE_UNIFIED) as conn:
        conn.execute("CREATE TABLE unified_verified_findings (finding_id TEXT PRIMARY KEY)")
        conn.executemany(
            "INSERT INTO unified_verified_findings VALUES (?)",
            [(f"UF-{i}",) for i in range(24)],
        )

    with sqlite3.connect(engine.SQLITE_ASI_ARCH) as conn:
        conn.execute("CREATE TABLE graph_nodes (id INTEGER)")
        conn.execute("CREATE TABLE graph_edges (id INTEGER)")
        conn.execute("CREATE TABLE verified_findings_v4 (finding_id TEXT PRIMARY KEY)")
        conn.executemany(
            "INSERT INTO verified_findings_v4 VALUES (?)",
            [(f"VF-{i}",) for i in range(38)],
        )
        conn.execute(
            """CREATE TABLE sophia_episodes (
                episode_id TEXT PRIMARY KEY,
                verdict TEXT NOT NULL,
                tokens_saved_estimate INTEGER NOT NULL,
                hit_count INTEGER NOT NULL,
                negative_cache INTEGER NOT NULL
            )"""
        )
        conn.executemany(
            "INSERT INTO sophia_episodes VALUES (?, ?, ?, ?, ?)",
            [
                ("e1", "WITNESS_CONFIRMED", 1500, 2, 0),
                ("e2", "WITNESS_CONFIRMED", 1500, 1, 0),
                ("e3", "verified_pattern", 2000, 3, 0),
                ("e4", "CLEAN_EXECUTION", 1000, 1, 0),
                ("e5", "WITNESS_REJECTED_FP", 1000, 1, 1),
                ("e6", "WITNESS_REJECTED_FP", 1000, 2, 1),
            ],
        )

    monkeypatch.setattr(engine, "probe_active_movy_workers", lambda: (12, None))
    monkeypatch.setattr(engine, "probe_kuzu_counts", lambda _p=None: (10, 20, 4, None))
    engine.collect_telemetry()
    rendered = engine.write_prometheus_metrics()
    samples = _parse_prom_samples(rendered)

    assert "sophia_verified_findings" not in samples
    assert "sophia_verified_findings" not in rendered
    assert samples["unified_graph_verified_findings"] == "24"
    assert samples["asi_arch_verified_findings_v4"] == "38"
    assert samples["sophia_confirmed_episodes"] == "3"
    assert samples["sophia_episodes_total"] == "6"
    assert samples["sophia_negative_cache_total"] == "2"
    assert samples["sophia_tokens_saved_total"] == str(3000 + 1500 + 6000 + 1000 + 1000 + 2000)


def test_probe_exceptions_emit_nan_and_strict_json_null(engine, tmp_path, monkeypatch):
    # Corrupt SQLite files, corrupt Graphnosis JSON, corrupt Movy eval.json, failing Neo4j, failing movy probe
    Path(engine.SQLITE_ASI_ARCH).write_bytes(b"not-a-valid-sqlite-database")
    Path(engine.SQLITE_UNIFIED).write_bytes(b"corrupt-unified-sqlite")
    Path(engine.GRAPHNOSIS_GAI).write_text("{corrupt-json", encoding="utf-8")

    run_dir = Path(engine.MOVY_RUNS_DIR) / "cetus_clmm" / "output_latest"
    run_dir.mkdir(parents=True)
    (run_dir / "eval.json").write_text("{broken-eval-json", encoding="utf-8")
    monkeypatch.setattr(engine, "_discover_movy_runs", lambda: ["cetus_clmm"])

    monkeypatch.setattr(engine, "probe_active_movy_workers", lambda: (math.nan, "probe_failed"))
    monkeypatch.setattr(engine, "probe_kuzu_counts", lambda _p=None: (math.nan, math.nan, math.nan, "kuzu_timeout"))
    monkeypatch.setattr(engine, "check_port_open", lambda host, port, timeout=0.5: True if port == 7687 else None)

    def broken_driver(*args, **kwargs):
        raise RuntimeError("Neo4j Bolt connection refused")

    engine.GraphDatabase = SimpleNamespace(driver=broken_driver)

    engine.collect_telemetry()
    rendered = engine.write_prometheus_metrics()
    samples = _parse_prom_samples(rendered)

    expected_nan_metrics = [
        "movy_runs",
        'movy_campaign_cycles{run="cetus_clmm"}',
        'movy_campaign_seeds{run="cetus_clmm"}',
        "movy_campaign_cycles_total",
        "sqlite_graph_nodes",
        "sqlite_graph_edges",
        "kuzu_nodes",
        "kuzu_edges",
        "kuzu_tables",
        "unified_graph_verified_findings",
        "asi_arch_verified_findings_v4",
        "sophia_confirmed_episodes",
        "sophia_episodes_total",
        "sophia_negative_cache_total",
        "sophia_tokens_saved_total",
        "graphnosis_nodes",
        "graphnosis_edges",
        "graphnosis_assertions",
        "graphnosis_matroid_rank",
        "graphnosis_spectral_laplacian_trace",
        "graphnosis_spectral_laplacian_fiedler",
        "graphnosis_ricci_curvature_mean",
        "neo4j_dual_graph_nodes",
        "neo4j_relationships",
        "neo4j_nodes_total",
        "neo4j_edges_total",
        "neo4j_dual_graph_synced",
        "sui_fork_checkpoint",
        "sui_fork_9002_listening",
        "sui_fork_9005_listening",
    ]
    for metric in expected_nan_metrics:
        assert samples[metric] == "NaN", f"Expected {metric} to be NaN on probe failure, got {samples[metric]}"

    saved = _assert_strict_json(Path(engine.LIVE_STATE_FILE))
    assert saved["movy_runs"] is None
    assert saved["kuzu_nodes"] is None
    assert saved["unified_graph_verified_findings"] is None
    assert saved["neo4j_dual_graph_nodes"] is None
    assert saved["probe_errors"]["neo4j"] == "Neo4j Bolt connection refused"
    assert "kuzu" in saved["probe_errors"]
    assert "graphnosis" in saved["probe_errors"]
    assert "movy_eval:cetus_clmm" in saved["probe_errors"]


def test_9090_read_only_honest_parallax_zero_0xefe8_zero_sqlite_writes_and_12_targets(
    engine, tmp_path, monkeypatch
):
    # All 12 active workers must be registered in KNOWN_MOVY_TARGETS
    assert len(engine.KNOWN_MOVY_TARGETS) == 12
    for req_target in (
        "sui_x_oracle_rules",
        "turbos_bucket_aftermath",
        "w9_clmm_hydrated",
        "w10_orderbook_hydrated",
    ):
        assert req_target in engine.KNOWN_MOVY_TARGETS

    # Create raw crashes and target queue dirs; :9090 must remain strictly read-only
    crash_dir = Path(engine.MOVY_RUNS_DIR) / "cetus_clmm" / "output_latest" / "crashes"
    queue_dir = Path(engine.MOVY_RUNS_DIR) / "suilend" / "output_latest" / "queue"
    crash_dir.mkdir(parents=True)
    queue_dir.mkdir(parents=True)
    (crash_dir / "raw_0.json").write_text('{"display": "raw crash"}', encoding="utf-8")

    with sqlite3.connect(engine.SQLITE_ASI_ARCH) as conn:
        conn.execute("CREATE TABLE graph_nodes (node_id TEXT PRIMARY KEY)")
        conn.execute("CREATE TABLE graph_edges (edge_id TEXT PRIMARY KEY)")
        conn.execute(
            """CREATE TABLE verified_findings_v4 (
                finding_id TEXT PRIMARY KEY,
                protocol TEXT,
                affected_target TEXT,
                bounty_estimate_usd REAL,
                gate_status TEXT,
                updated_at TEXT
            )"""
        )
        conn.executemany(
            "INSERT INTO verified_findings_v4 VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("F-SYNTH-1", "cetus", "cetus_defensive_audit::pool", 5000.0, "WITNESS_CONFIRMED", "2026-11-19T12:00:00Z"),
                ("F-PRE-1", "cetus", "cetus::pool", 5000.0, "WITNESS_CONFIRMED", "2026-10-01T12:00:00Z"),
                ("F-LOW-1", "cetus", "cetus::pool", 50.0, "WITNESS_CONFIRMED", "2026-11-19T12:00:00Z"),
                ("F-PEND-1", "deepbook", "deepbook::pool", 9000.0, "PENDING_VERIFICATION", "2026-11-19T12:00:00Z"),
                ("F-REAL-E3", "deepbook", "deepbook::pool", 250.0, "WITNESS_CONFIRMED", "2026-11-19T12:00:00Z"),
            ],
        )
        conn.commit()

    monkeypatch.setattr(engine, "probe_active_movy_workers", lambda: (12, None))
    monkeypatch.setattr(engine, "probe_kuzu_counts", lambda _p=None: (10, 20, 2, None))
    monkeypatch.setattr(engine, "_discover_movy_runs", lambda: ["cetus_clmm", "w10_orderbook_hydrated"])

    # Calling closed_loop_feedback_cycle must be a strict read-only no-op
    res = engine.closed_loop_feedback_cycle()
    assert res["status"] == "READ_ONLY_TELEMETRY_MODE"
    assert res["files_created"] == 0
    assert res["sqlite_writes"] == 0
    assert list(queue_dir.glob("*.json")) == []

    engine.collect_telemetry()
    rendered = engine.write_prometheus_metrics()
    samples = _parse_prom_samples(rendered)

    # Zero 0xefe8::flash_loan queue files created & zero SQLite graph_nodes/graph_edges inserts
    assert list(queue_dir.glob("*")) == []
    with sqlite3.connect(engine.SQLITE_ASI_ARCH) as conn:
        assert conn.execute("SELECT count(*) FROM graph_nodes").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM graph_edges").fetchone()[0] == 0

    # Raw crashes do NOT increment parallax_anomalous_extractions; only the 1 real post-cutover E3 >$100 row counts!
    assert samples["parallax_anomalous_extractions"] == "1"
    # Missing eval.json for w10_orderbook_hydrated & cetus_clmm emits NaN, never 0!
    assert samples['movy_campaign_cycles{run="w10_orderbook_hydrated"}'] == "NaN"
    assert samples['movy_campaign_cycles{run="cetus_clmm"}'] == "NaN"
    assert samples["movy_campaign_cycles_total"] == "NaN"


def test_movy_analysis_dir_override_is_exclusive_and_default_is_memory_dir(engine, tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    memory_dir = data_dir / "memory"
    default_export_dir = memory_dir / "movy_analysis"
    override_export_dir = tmp_path / "override-analysis"
    default_export_dir.mkdir(parents=True)
    override_export_dir.mkdir()
    canonical = data_dir / "movy_analysis.sqlite3"
    default_db = default_export_dir / "default.sqlite3"
    override_db = override_export_dir / "override.sqlite3"
    for path in (canonical, default_db, override_db):
        path.write_bytes(f"presence-only:{path.name}".encode("utf-8"))

    monkeypatch.setattr(engine, "DATA_DIR", str(data_dir))
    monkeypatch.setattr(engine, "MEMORY_DIR", str(memory_dir))
    monkeypatch.delenv("SHADOW_MOVY_ANALYSIS_DIR", raising=False)
    assert engine._discover_movy_analysis_db_paths() == [
        str(canonical.resolve()),
        str(default_db.resolve()),
    ]

    monkeypatch.setenv("SHADOW_MOVY_ANALYSIS_DIR", str(override_export_dir))
    assert engine._discover_movy_analysis_db_paths() == [
        str(canonical.resolve()),
        str(override_db.resolve()),
    ]
    assert str(default_db.resolve()) not in engine._discover_movy_analysis_db_paths()


def test_9090_l2_summary_and_grounded_solver_metrics(engine, tmp_path, monkeypatch):
    l2_sum = tmp_path / "kuzu_l2_summary.json"
    l2_sum.write_text(json.dumps({"nodes": 4321, "edges": 9876, "schema_valid": True}), encoding="utf-8")
    monkeypatch.setattr(engine, "KUZU_L2_SUMMARY_FILE", str(l2_sum))
    monkeypatch.setattr(engine, "probe_active_movy_workers", lambda: (12, None))
    monkeypatch.setattr(engine, "probe_kuzu_counts", lambda _p=None: (100, 200, 5, None))

    # 1. Legacy ungrounded solver_racing_metrics.json -> 0 grounded SATs
    runs_dir = Path(engine.MOVY_RUNS_DIR)
    runs_dir.mkdir(parents=True, exist_ok=True)
    solver_metrics = runs_dir / "solver_racing_metrics.json"
    solver_metrics.write_text(
        json.dumps({"sat_count": 9999, "recent_races": [{"z3": {"status": "SAT"}, "cvc5": {"status": "SAT"}}]}),
        encoding="utf-8",
    )
    engine.collect_telemetry()
    samples = _parse_prom_samples(engine.write_prometheus_metrics())
    assert samples["kuzu_l2_nodes"] == "4321"
    assert samples["kuzu_l2_edges"] == "9876"
    assert samples["kuzu_l2_schema_valid"] == "1"
    assert samples["kuzu_nodes"] == "100"
    assert samples["z3_sat_models"] == "0"
    assert samples["cvc5_sat_models"] == "0"

    # 2. Grounded solver_racing_metrics.json -> exact grounded counts
    solver_metrics.write_text(
        json.dumps({"grounded_only": True, "z3_grounded_sat_count": 2, "cvc5_grounded_sat_count": 3, "recent_races": []}),
        encoding="utf-8",
    )
    engine.collect_telemetry()
    samples2 = _parse_prom_samples(engine.write_prometheus_metrics())
    assert samples2["z3_sat_models"] == "2"
    assert samples2["cvc5_sat_models"] == "3"

    # 3. Corrupt solver_racing_metrics.json -> NaN
    solver_metrics.write_text("{corrupt", encoding="utf-8")
    engine.collect_telemetry()
    samples3 = _parse_prom_samples(engine.write_prometheus_metrics())
    assert samples3["z3_sat_models"] == "NaN"
    assert samples3["cvc5_sat_models"] == "NaN"

