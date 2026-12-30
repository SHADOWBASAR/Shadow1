"""Deterministic unit & integration tests for PKG-63 Live Graph Analytics & Sheaf Mutator."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import struct
import subprocess
import sys
from typing import Any

import numpy as np
import pytest

from edge_memory import live_graph_analytics_and_sheaf_mutator as lgm


def _build_sbf_bytes(records: list[tuple[str, str, str, float, float, float]]) -> bytes:
    buf = bytearray(lgm.SBF_MAGIC_HEADER)
    buf.extend(b"\x00" * (48 - len(lgm.SBF_MAGIC_HEADER)))
    buf.extend(struct.pack("<QQI", 1, 1_700_000_000, len(records)))
    for doc_key, pkg_digest, mod_fn, stage_x, adj_y, e1_bonus in records:
        for text in (doc_key, pkg_digest, mod_fn):
            raw = text.encode("utf-8")
            buf.extend(struct.pack("<H", len(raw)))
            buf.extend(raw)
        buf.extend(struct.pack("<dddddB", stage_x, adj_y, e1_bonus, 0.42, 1.1, 0))
    return bytes(buf)


def _seed_sample_ipc_workspace(tmp_path: Path) -> dict[str, Path]:
    ipc_dir = tmp_path / "shm_ipc"
    data_root = tmp_path / "data_root"
    mem_dir = data_root / "memory"
    oracles_dir = ipc_dir / "oracles"
    ipc_dir.mkdir(parents=True, exist_ok=True)
    mem_dir.mkdir(parents=True, exist_ok=True)
    oracles_dir.mkdir(parents=True, exist_ok=True)

    hotspots = {
        "hotspots": [
            {
                "source_module": "deepbook::pool",
                "target_module": "x_oracle::price_info",
                "interface_kind": "FlashLoan-Receipt",
                "tension_score": 0.92,
                "adjoint_sensitivity": 0.45,
                "recommended_defect_classes": ["D1", "F1"],
            },
            {
                "source_module": "x_oracle::price_info",
                "target_module": "navi_prime::lending",
                "interface_kind": "Oracle-Timestamp",
                "tension_score": 0.88,
                "adjoint_sensitivity": 0.50,
                "recommended_defect_classes": ["C1", "C3"],
            },
            {
                "source_module": "cetus_clmm::pool",
                "target_module": "scallop_protocol::market",
                "interface_kind": "Decimals",
                "tension_score": 0.74,
                "adjoint_sensitivity": 0.30,
                "recommended_defect_classes": ["A1", "A4"],
            },
        ]
    }
    (ipc_dir / "sheaf_tension_hotspots.json").write_text(
        json.dumps(hotspots, indent=2),
        encoding="utf-8",
    )

    priors_json = {
        "priors": [
            {
                "doc_package_key": "deepbook",
                "move_package_digest": "0xdeepbook",
                "module_fn": "pool::flash_borrow",
                "stage_effort_x": 0.85,
                "adjoint_y": 0.70,
                "e1_prior_raw": 0.42,
                "hdc_hv64_hex": "0f0f0f0f0f0f0f0f",
            },
            {
                "doc_package_key": "x_oracle",
                "move_package_digest": "0xxoracle",
                "module_fn": "price_info::update",
                "stage_effort_x": 0.91,
                "adjoint_y": 0.82,
                "e1_prior_raw": 0.51,
                "hdc_hv64_hex": "0f0f0f0f0f0f0f0f",
            },
            {
                "doc_package_key": "navi_prime",
                "move_package_digest": "0xnavi",
                "module_fn": "lending::borrow",
                "stage_effort_x": 0.78,
                "adjoint_y": 0.65,
                "e1_prior_raw": 0.39,
                "hdc_hv64_hex": "0f0f0f0f0f0f0f0f",
            },
            {
                "doc_package_key": "cetus_clmm",
                "move_package_digest": "0xcetus",
                "module_fn": "pool::swap",
                "stage_effort_x": 0.80,
                "adjoint_y": 0.60,
                "e1_prior_raw": 0.48,
                "hdc_hv64_hex": "f0f0f0f0f0f0f0f0",
            },
        ]
    }
    (mem_dir / "leontief_atlas_priors.json").write_text(
        json.dumps(priors_json, indent=2),
        encoding="utf-8",
    )

    gate_status = {
        "targets": {
            "navi_prime::lending": {
                "module_key": "navi_prime::lending",
                "skry_violations": 2,
                "move_scanner_findings": 1,
            }
        }
    }
    (ipc_dir / "skry_movescanner_gate_status.json").write_text(
        json.dumps(gate_status, indent=2),
        encoding="utf-8",
    )

    knowdit_facts = {
        "facts": [
            {
                "fact_id": "kd_001",
                "tool": "knowdit",
                "rule_id": "SHARED_OBJ_UNCHECKED",
                "severity": "HIGH",
                "module_key": "x_oracle::price_info",
            }
        ]
    }
    (ipc_dir / "knowdit_facts.json").write_text(
        json.dumps(knowdit_facts, indent=2),
        encoding="utf-8",
    )

    oracle_src = (
        "// T3_CROSS_PROTOCOL_FLASH_PTB\n"
        "module shadow_oracle::recombined_guard {\n"
        "    use x_oracle::price_info;\n"
        "    use navi_prime::lending;\n"
        "}\n"
    )
    (oracles_dir / "shadow_oracle_x_oracle_navi.move").write_text(
        oracle_src,
        encoding="utf-8",
    )

    ledger_rec = {
        "evidence_tier": "VERIFIED_E2",
        "protocol": "x_oracle",
        "module": "x_oracle::price_info",
        "function": "update",
    }
    (mem_dir / "verified_findings_ledger.jsonl").write_text(
        json.dumps(ledger_rec) + "\n",
        encoding="utf-8",
    )

    return {"ipc_dir": ipc_dir, "data_root": data_root, "mem_dir": mem_dir}


class _FakeNeo4jResult:
    def __init__(self, merged_count: int) -> None:
        self._merged_count = merged_count

    def single(self) -> dict[str, int]:
        return {"merged": self._merged_count}


class _FakeNeo4jSession:
    def __init__(self, recorded: list[dict[str, Any]]) -> None:
        self._recorded = recorded

    def __enter__(self) -> _FakeNeo4jSession:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None

    def run(self, cypher: str, params: dict[str, Any]) -> _FakeNeo4jResult:
        rows = list(params.get("rows") or [])
        self._recorded.append({"cypher": cypher, "rows": rows})
        return _FakeNeo4jResult(len(rows))


class _FakeNeo4jDriver:
    def __init__(self, recorded: list[dict[str, Any]]) -> None:
        self._recorded = recorded
        self.closed = False

    def session(self) -> _FakeNeo4jSession:
        return _FakeNeo4jSession(self._recorded)

    def close(self) -> None:
        self.closed = True


def test_live_ipc_ingestion_and_idempotent_cypher_batches(tmp_path: Path) -> None:
    env = _seed_sample_ipc_workspace(tmp_path)
    payload = lgm.build_live_graph_payload(
        env["ipc_dir"],
        data_root=env["data_root"],
        repo_root=tmp_path,
    )

    assert payload.sources_loaded["sheaf_hotspots"] == 3
    assert payload.sources_loaded["leontief_priors"] == 4
    assert payload.sources_loaded["static_datalog_facts"] == 3
    assert payload.sources_loaded["recombined_oracles"] == 1
    assert "x_oracle::price_info" in payload.verified_seed_modules
    assert len(payload.leontief_edges) >= 1

    batches_a = lgm._build_cypher_merge_batches(payload, "2026-11-28T00:00:00+00:00")
    batches_b = lgm._build_cypher_merge_batches(payload, "2026-11-28T00:00:00+00:00")
    assert batches_a == batches_b
    assert len(batches_a["modules"]) == len(payload.protocol_modules)
    assert len(batches_a["oracles"]) == 1
    assert len(batches_a["facts"]) == 3


def test_sbf_binary_first_ingestion_enriches_hdc_from_json(tmp_path: Path) -> None:
    env = _seed_sample_ipc_workspace(tmp_path)
    sbf_bytes = _build_sbf_bytes([
        ("deepbook", "0xdeepbook_sbf", "pool::flash_borrow", 0.99, 0.88, 0.55),
    ])
    (env["mem_dir"] / "leontief_atlas_priors.sbf").write_bytes(sbf_bytes)

    priors = lgm._read_leontief_priors(env["ipc_dir"], env["data_root"], tmp_path)
    assert len(priors) == 1
    assert priors[0]["move_package_digest"] == "0xdeepbook_sbf"
    assert priors[0]["stage_effort_x"] == pytest.approx(0.99, rel=1e-6)
    assert priors[0]["hdc_hv64_hex"] == "0f0f0f0f0f0f0f0f"


def test_neo4j_unwind_merge_and_idempotency(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NEO4J_AUTH_NONE", "1")
    env = _seed_sample_ipc_workspace(tmp_path)
    payload = lgm.build_live_graph_payload(
        env["ipc_dir"],
        data_root=env["data_root"],
        repo_root=tmp_path,
    )
    recorded: list[dict[str, Any]] = []
    drivers: list[_FakeNeo4jDriver] = []

    def _driver_factory(uri: str, auth: Any = None, connection_timeout: float = 3.0) -> _FakeNeo4jDriver:
        assert uri == "bolt://localhost:7687"
        assert auth is None
        assert connection_timeout > 0.0
        drv = _FakeNeo4jDriver(recorded)
        drivers.append(drv)
        return drv

    res1 = lgm.sync_live_graph_to_neo4j(
        payload,
        repo_root=tmp_path,
        driver_factory=_driver_factory,
        uri="bolt://localhost:7687",
        enable_live_probe=False,
    )
    first_call_count = len(recorded)
    res2 = lgm.sync_live_graph_to_neo4j(
        payload,
        repo_root=tmp_path,
        driver_factory=_driver_factory,
        uri="bolt://localhost:7687",
        enable_live_probe=False,
    )

    assert res1["status"] == lgm.STATUS_SYNCED
    assert res2["status"] == lgm.STATUS_SYNCED
    assert res1["nodes_merged"] == res2["nodes_merged"]
    assert res1["edges_merged"] == res2["edges_merged"]
    assert all(d.closed for d in drivers)

    all_cypher = "\n".join(call["cypher"] for call in recorded[:first_call_count])
    assert "UNWIND $rows AS row MERGE" in all_cypher
    for token in (
        lgm.NODE_PROTOCOL_MODULE,
        lgm.NODE_RECOMBINED_ORACLE,
        lgm.NODE_STATIC_FACT,
        lgm.EDGE_SHEAF_TENSION,
        lgm.EDGE_LEONTIEF_CONTAGION,
        lgm.EDGE_GUARDS_MODULE,
        lgm.EDGE_FLAGS_MODULE,
    ):
        assert token in all_cypher


def test_arcadedb_http_opencypher_ddl_and_merge(tmp_path: Path) -> None:
    env = _seed_sample_ipc_workspace(tmp_path)
    calls: list[dict[str, Any]] = []

    def _fake_transport(method: str, path: str, body: dict[str, Any] | None) -> dict[str, Any]:
        assert method == "POST"
        assert path == "/api/v1/command/shadow_test_db"
        assert body is not None
        calls.append(body)
        if body.get("language") == "cypher":
            rows = (body.get("params") or {}).get("rows") or []
            return {"result": [{"merged": len(rows)}]}
        return {"result": []}

    summary = lgm.run_live_graph_analytics_and_mutation_pass(
        ipc_dir=env["ipc_dir"],
        data_root=env["data_root"],
        arcadedb_transport=_fake_transport,
        arcadedb_url="http://localhost:2480",
        arcadedb_db="shadow_test_db",
        # PKG-148 Track 05: explicit compliant server version for the Rule 30 CVE guard
        # (the guard honestly refuses unverified versions; tests exercise the MERGE path).
        arcadedb_server_version="26.10.1",
        enable_live_probes=False,
    )

    assert summary["arcadedb_status"] == lgm.STATUS_SYNCED
    assert summary["arcadedb_nodes_merged"] == summary["graph_counts"]["total_nodes"]
    assert summary["arcadedb_edges_merged"] == summary["graph_counts"]["total_edges"]

    ddl_cmds = [c["command"] for c in calls if c.get("language") == "sql"]
    cypher_cmds = [c["command"] for c in calls if c.get("language") == "cypher"]
    assert len(ddl_cmds) == 7
    assert all("IF NOT EXISTS" in cmd for cmd in ddl_cmds)
    assert any("UNWIND $rows AS row MERGE" in cmd for cmd in cypher_cmds)


def test_duckpgq_sqlite_mirror_additive_and_preserves_existing_rows(tmp_path: Path) -> None:
    env = _seed_sample_ipc_workspace(tmp_path)
    payload = lgm.build_live_graph_payload(
        env["ipc_dir"],
        data_root=env["data_root"],
        repo_root=tmp_path,
    )
    sqlite_path = env["mem_dir"] / lgm.DEFAULT_PGQ_SQLITE_NAME

    res1 = lgm.sync_live_graph_to_duckpgq_sqlite(payload, sqlite_path)
    assert res1["status"] == lgm.STATUS_SYNCED

    # Insert a pre-existing custom vertex to verify additive non-destructive behavior
    conn = sqlite3.connect(str(sqlite_path))
    try:
        conn.execute(
            "INSERT INTO pgq_vertices VALUES (?, ?, ?, ?, ?, ?)",
            ("custom::legacy_node", "LegacyNode", "legacy", "legacy::mod", "{}", "2026-11-28T00:00:00Z"),
        )
        conn.commit()
    finally:
        conn.close()

    res2 = lgm.sync_live_graph_to_duckpgq_sqlite(payload, sqlite_path)
    assert res2["total_vertices"] == res1["vertices_merged"] + 1
    assert res2["total_edges"] == res1["edges_merged"]

    conn = sqlite3.connect(str(sqlite_path))
    try:
        row = conn.execute(
            "SELECT vertex_id FROM pgq_vertices WHERE vertex_id = ?",
            ("custom::legacy_node",),
        ).fetchone()
        assert row is not None
    finally:
        conn.close()


def test_compute_katz_leontief_centrality_exact_residual_and_ranking() -> None:
    nodes = ["deepbook::pool", "x_oracle::price_info", "navi_prime::lending"]
    edges = [
        {"source": "deepbook::pool", "target": "x_oracle::price_info", "weight": 0.9},
        {"source": "x_oracle::price_info", "target": "navi_prime::lending", "weight": 1.2},
        {"source": "deepbook::pool", "target": "navi_prime::lending", "weight": 0.5},
    ]
    res = lgm.compute_katz_leontief_centrality(nodes, edges, damping_factor=0.85)
    assert res["residual_linf"] < 1e-9
    assert res["alpha"] == pytest.approx(0.85 / max(1.0, res["spectral_radius"] + 0.1), rel=1e-7)

    # Verify exact linear system (I - alpha * A^T) * x = e
    adj = np.array(
        [
            [0.0, 0.9, 0.5],
            [0.0, 0.0, 1.2],
            [0.0, 0.0, 0.0],
        ],
        dtype=np.float64,
    )
    idx_order = ["deepbook::pool", "navi_prime::lending", "x_oracle::price_info"]
    # Build expected directly in sorted label order
    sorted_nodes = sorted(nodes)
    idx_of = {lbl: i for i, lbl in enumerate(sorted_nodes)}
    adj_sorted = np.zeros((3, 3), dtype=np.float64)
    for e in edges:
        adj_sorted[idx_of[e["source"]], idx_of[e["target"]]] = e["weight"]
    expected = np.linalg.solve(np.eye(3) - res["alpha"] * adj_sorted.T, np.ones(3))
    for i, lbl in enumerate(sorted_nodes):
        assert res["scores"][lbl] == pytest.approx(float(expected[i]), abs=1e-5)

    assert len(idx_order) == 3
    assert res["top_katz_nodes"][0]["module_key"] == "navi_prime::lending"


def test_find_shortest_flash_oracle_attack_paths_bfs() -> None:
    nodes = [
        "deepbook::pool",
        "x_oracle::price_info",
        "navi_prime::lending",
        "cetus_clmm::pool",
    ]
    edges = [
        {
            "source": "deepbook::pool",
            "target": "x_oracle::price_info",
            "edge_type": lgm.EDGE_SHEAF_TENSION,
            "interface_kind": "FlashLoan-Receipt",
            "weight": 0.95,
        },
        {
            "source": "x_oracle::price_info",
            "target": "navi_prime::lending",
            "edge_type": lgm.EDGE_SHEAF_TENSION,
            "interface_kind": "Oracle-Timestamp",
            "weight": 0.90,
        },
        {
            "source": "cetus_clmm::pool",
            "target": "deepbook::pool",
            "edge_type": lgm.EDGE_LEONTIEF_CONTAGION,
            "interface_kind": "Leontief-Contagion",
            "weight": 0.60,
        },
    ]
    paths = lgm.find_shortest_flash_oracle_attack_paths(nodes, edges, max_hops=4)
    assert len(paths) >= 1
    shortest_db = [p for p in paths if p["source"] == "deepbook::pool" and p["target"] == "navi_prime::lending"]
    assert len(shortest_db) == 1
    assert shortest_db[0]["hop_count"] == 2
    assert shortest_db[0]["path"] == ["deepbook::pool", "x_oracle::price_info", "navi_prime::lending"]
    assert "x_oracle::price_info" in shortest_db[0]["sheaf_oracle_waypoints"]


def test_compute_contagion_components_and_bridges_tarjan_and_hubs() -> None:
    nodes = [
        "deepbook::pool",
        "x_oracle::price_info",
        "navi_prime::lending",
        "cetus_clmm::pool",
        "isolated::vault",
    ]
    edges = [
        {"source": "deepbook::pool", "target": "x_oracle::price_info", "weight": 1.0},
        {"source": "x_oracle::price_info", "target": "navi_prime::lending", "weight": 1.0},
        {"source": "x_oracle::price_info", "target": "cetus_clmm::pool", "weight": 1.0},
    ]
    res = lgm.compute_contagion_components_and_bridges(nodes, edges)
    assert res["wcc_count"] == 2
    assert res["largest_wcc_size"] == 4
    assert len(res["bridges"]) == 3
    assert res["articulation_points"] == ["x_oracle::price_info"]
    assert res["bridge_hubs"][0]["module_key"] == "x_oracle::price_info"
    assert res["bridge_hubs"][0]["is_articulation_point"] is True


def test_compute_defect_knn_transfer_candidates_from_verified_e2() -> None:
    nodes = {
        "x_oracle::price_info": {
            "module_key": "x_oracle::price_info",
            "protocol": "x_oracle",
            "stage_effort_x": 0.9,
            "adjoint_y": 0.8,
            "e1_prior_raw": 0.5,
            "hdc_hv64_hex": "0f0f0f0f0f0f0f0f",
            "defect_classes": ["C1", "C3"],
            "interface_kinds": ["Oracle-Timestamp"],
            "evidence_tier": "VERIFIED_E2",
        },
        "navi_prime::lending": {
            "module_key": "navi_prime::lending",
            "protocol": "navi_prime",
            "stage_effort_x": 0.85,
            "adjoint_y": 0.75,
            "e1_prior_raw": 0.45,
            "hdc_hv64_hex": "0f0f0f0f0f0f0f0f",
            "defect_classes": [],
            "interface_kinds": ["Oracle-Timestamp"],
            "evidence_tier": "UNPROVEN",
        },
        "isolated::module": {
            "module_key": "isolated::module",
            "protocol": "isolated",
            "stage_effort_x": 0.1,
            "adjoint_y": 0.1,
            "e1_prior_raw": 0.05,
            "hdc_hv64_hex": "ff00ff00ff00ff00",
            "defect_classes": [],
            "interface_kinds": [],
            "evidence_tier": "UNPROVEN",
        },
    }
    edges = [
        {
            "source": "x_oracle::price_info",
            "target": "navi_prime::lending",
            "interface_kind": "Oracle-Timestamp",
            "weight": 0.9,
        }
    ]
    candidates = lgm.compute_defect_knn_transfer_candidates(
        nodes,
        edges,
        verified_modules={"x_oracle::price_info": "VERIFIED_E2"},
        k=3,
    )
    assert len(candidates) == 2
    assert candidates[0]["target_module"] == "navi_prime::lending"
    assert candidates[0]["is_graph_neighbor"] is True
    assert candidates[0]["knn_transfer_score"] > candidates[1]["knn_transfer_score"]
    assert "C1" in candidates[0]["suggested_defect_classes"]


def test_atomic_summary_json_and_cli_no_live_probes(tmp_path: Path) -> None:
    env = _seed_sample_ipc_workspace(tmp_path)
    repo_root = Path(__file__).resolve().parent.parent
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "edge_memory.live_graph_analytics_and_sheaf_mutator",
            "--ipc-dir",
            str(env["ipc_dir"]),
            "--data-root",
            str(env["data_root"]),
            "--no-live-probes",
        ],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    summary_path = env["ipc_dir"] / lgm.SUMMARY_FILENAME
    assert summary_path.is_file()
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    for required_key in (
        "ok",
        "schema_version",
        "sources_loaded",
        "graph_counts",
        "neo4j_status",
        "arcadedb_status",
        "pgq_vertices_merged",
        "pgq_edges_merged",
        "katz_metrics",
        "top_katz_nodes",
        "shortest_attack_paths",
        "wcc_count",
        "bridges_count",
        "articulation_points",
        "bridge_hubs",
        "knn_transfer_targets",
    ):
        assert required_key in summary
    assert summary["ok"] is True
    assert summary["schema_version"] == lgm.SCHEMA_VERSION


def test_orchestrator_export_full_status_and_run_single_pass_wiring(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from scripts import movy_dual_solver_sync_orchestrator as orch

    status_file = tmp_path / "orchestrator_status.json"
    monkeypatch.setattr(orch, "STATUS_EXPORT_PATH", str(status_file))
    monkeypatch.setattr(orch, "collect_grpc_hydration_receipts_status", lambda: {"ok": True})
    monkeypatch.setattr(orch, "load_cross_protocol_ptb_seeds", lambda: [])
    monkeypatch.setattr(orch, "check_system_resource_budget", lambda: {"ok": True})

    ga_sample = {
        "ok": True,
        "schema_version": lgm.SCHEMA_VERSION,
        "wcc_count": 1,
    }
    exported = orch.export_full_status(
        proc_status={"movy": "idle"},
        graph_status={"synced": True},
        solver_status={"sat_seeds": 0},
        poc_status={"pocs": 0},
        exec_metrics={"runs": 0},
        graph_analytics_status=ga_sample,
    )
    assert exported["live_graph_analytics"] == ga_sample
    assert status_file.is_file()
    persisted = json.loads(status_file.read_text(encoding="utf-8"))
    assert persisted["live_graph_analytics"] == ga_sample

    # Verify run_single_pass calls run_live_graph_analytics_and_mutation_pass and passes result
    env = _seed_sample_ipc_workspace(tmp_path)
    monkeypatch.setattr(orch, "SHM_IPC", str(env["ipc_dir"]))
    monkeypatch.setattr(orch, "BASE_DIR", str(env["data_root"]))
    monkeypatch.setattr(orch, "stage_persistent_shm_cache", lambda: None)
    monkeypatch.setattr(orch, "check_and_monitor_processes", lambda: {})
    monkeypatch.setattr(orch, "sync_movy_graphs_to_neo4j_and_kuzu", lambda: {})
    monkeypatch.setattr(orch, "inject_smt_witnesses_into_ipc_and_queues", lambda: {})
    monkeypatch.setattr(orch, "generate_target_movy_objects", lambda: None)
    monkeypatch.setattr(orch, "generate_target_movy_controls", lambda: None)
    monkeypatch.setattr(orch, "materialize_autocombo_and_elite_ptb_seeds", lambda: None)
    monkeypatch.setattr(orch, "publish_sheaf_hotspots_and_373k_batch", lambda active_targets: {"ok": True})
    monkeypatch.setattr(orch, "run_parallel_orthogonal_scans", lambda: {})
    monkeypatch.setattr(orch, "consolidate_all_crashes_and_pocs", lambda: {})
    monkeypatch.setattr(orch, "collect_movy_execution_metrics", lambda: {})

    called: dict[str, Any] = {}

    def _stub_ga_pass(*, ipc_dir: str, data_root: str) -> dict[str, Any]:
        called["ipc_dir"] = ipc_dir
        called["data_root"] = data_root
        return {"ok": True, "stubbed": True, "wcc_count": 2}

    monkeypatch.setattr(lgm, "run_live_graph_analytics_and_mutation_pass", _stub_ga_pass)
    report = orch.run_single_pass()
    assert called["ipc_dir"] == str(env["ipc_dir"])
    assert called["data_root"] == str(env["data_root"])
    assert report["live_graph_analytics"]["stubbed"] is True
