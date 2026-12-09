"""PKG-79 regression tests: SQLite WAL / DuckPGQ SHA-256 fast-path,
Adaptive 30-Defect-Class (A1..F5) x DOM-001..101 x Sophia/Cognee/Kuzu coupling,
and Step 2/2C decoupled framework execution hints in verifier projection metadata.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pyarrow as pa
import pyarrow.ipc as pa_ipc
import pytest

from edge_memory import sync_unified_multi_graph as sumg
from edge_memory.sophia_episodic_memory import SophiaEpisodicMemory


def _build_391_node_368_edge_graph() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Build a deterministic 391-node / 368-edge graph matching the Azure production topology size."""
    protocols = [p[1] for p in sumg.PROTOCOLS_17]
    nodes: List[Dict[str, Any]] = []
    for idx in range(391):
        proto = protocols[idx % len(protocols)]
        is_sink = (idx % 25) == 0
        nodes.append({
            "node_id": f"{proto.lower()}::mod_{idx % 13}::fn_{idx}" + ("_reserve_vault" if is_sink else ""),
            "protocol_name": proto,
            "node_label": "Vault" if is_sink else "Function",
            "channel": ("Betrag", "Position", "Zeit", "Objekt", "Berechtigung", "Nachricht")[idx % 6],
            "title": f"fn_{idx}" + (" reserve" if is_sink else ""),
            "is_econ_sink": is_sink,
        })
    edges: List[Dict[str, Any]] = []
    for idx in range(368):
        src = nodes[idx]["node_id"]
        dst = nodes[(idx + 1) % len(nodes)]["node_id"]
        edges.append({
            "edge_id": f"pgq_e_{idx:04d}",
            "source_id": src,
            "target_id": dst,
            "edge_type": "ORACLE_COUPLING" if (idx % 5) == 0 else "FLOWS_TO",
            "weight": 0.5 + 0.01 * (idx % 10),
        })
    return nodes, edges


def _write_knowdit_fixture(ipc_dir: Path) -> Path:
    ipc_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "pkg79-knowdit-facts-v1",
        "status": "OK",
        "facts": [
            {
                "fact_id": "kd_cetus_flash",
                "tool": "knowdit",
                "rule_id": "KNOWDIT_FLASHLOAN_CALL",
                "category": "flashloan_call",
                "severity": "CRITICAL",
                "protocol": "cetus_clmm",
                "module_key": "cetus_clmm::pool",
                "symbol": "flash_swap",
                "sink_distance_hops": 0.0,
            },
            {
                "fact_id": "kd_suilend_borrow",
                "tool": "knowdit",
                "rule_id": "KNOWDIT_LENDING_BORROW",
                "category": "lending_borrow",
                "severity": "HIGH",
                "protocol": "suilend",
                "module_key": "suilend::lending_market",
                "symbol": "borrow_request",
                "sink_distance_hops": 1.0,
            },
            {
                "fact_id": "kd_navi_oracle",
                "tool": "knowdit",
                "rule_id": "KNOWDIT_ORACLE_CALL",
                "category": "oracle_call",
                "severity": "HIGH",
                "protocol": "navi_prime",
                "module_key": "navi_prime::oracle_pro",
                "symbol": "update_single_oracle",
                "sink_distance_hops": 1.0,
            },
        ],
    }
    p = ipc_dir / "knowdit_facts.json"
    p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return p


def _insert_kuzu_writeback_edge(
    ipc_dir: Path,
    *,
    job_id: str,
    edge_type: str,
    src_node_id: str,
    dst_node_id: str,
    disposition: str,
) -> None:
    ipc_dir.mkdir(parents=True, exist_ok=True)
    bus_path = ipc_dir / "shadow_ipc_bus.sqlite3"
    conn = sqlite3.connect(str(bus_path), timeout=5.0)
    try:
        sumg._configure_sqlite_wal_connection(conn)
        with conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS ipc_kuzu_writeback_edges (
                    edge_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL,
                    edge_type TEXT NOT NULL,
                    src_node_id TEXT NOT NULL,
                    dst_node_id TEXT NOT NULL,
                    package_digest TEXT NOT NULL,
                    disposition TEXT NOT NULL,
                    consumed_by_kuzu INTEGER NOT NULL DEFAULT 0
                ) STRICT"""
            )
            conn.execute(
                """INSERT INTO ipc_kuzu_writeback_edges
                   (job_id, edge_type, src_node_id, dst_node_id, package_digest, disposition, consumed_by_kuzu)
                   VALUES (?, ?, ?, ?, ?, ?, 0)""",
                (job_id, edge_type, src_node_id, dst_node_id, "0x" + "a" * 64, disposition),
            )
    finally:
        conn.close()


def test_sqlite_wal_pragmas_include_busy_timeout_normal_sync_and_memory_temp_store(tmp_path: Path) -> None:
    db_path = tmp_path / "pkg79_wal_pragmas.sqlite3"
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    try:
        sumg._configure_sqlite_wal_connection(conn)
        assert conn.execute("PRAGMA journal_mode;").fetchone()[0].lower() == "wal"
        assert int(conn.execute("PRAGMA synchronous;").fetchone()[0]) == 1
        assert int(conn.execute("PRAGMA busy_timeout;").fetchone()[0]) == 5000
        assert int(conn.execute("PRAGMA temp_store;").fetchone()[0]) == 2
        assert int(conn.execute("PRAGMA wal_autocheckpoint;").fetchone()[0]) == 0
    finally:
        conn.close()


def test_sync_duckdb_pgq_store_cold_and_warm_cache_fastpath(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir()
    ipc_dir.mkdir()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(ipc_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc_dir))
    sumg._PGQ_TOPOLOGY_CACHE.clear()
    sumg._get_static_allowed_local_roots()

    nodes, edges = _build_391_node_368_edge_graph()

    # 1. Cold rebuild must complete well under 250 ms
    t0 = time.perf_counter()
    res_cold = sumg.sync_duckdb_pgq_store(mem_dir, nodes, edges)
    cold_ms = (time.perf_counter() - t0) * 1000.0
    assert res_cold["status"] in ("DUCKDB_PGQ_SYNCED", "SQLITE_PGQ_CSR_WAL_SYNCED")
    assert res_cold["cache_hit"] is False
    assert len(res_cold["pgq_topology_sha256"]) == 64
    assert res_cold["counts"]["nodes"] == 391
    assert res_cold["counts"]["edges"] == 368
    assert cold_ms < 250.0, f"Cold sync_duckdb_pgq_store took {cold_ms:.2f} ms (expected < 250 ms)"

    # 2. Warm in-process cached pass must complete in < 30 ms (typically < 5 ms)
    t1 = time.perf_counter()
    res_warm = sumg.sync_duckdb_pgq_store(mem_dir, nodes, edges)
    warm_ms = (time.perf_counter() - t1) * 1000.0
    assert res_warm["cache_hit"] is True
    assert res_warm["pgq_topology_sha256"] == res_cold["pgq_topology_sha256"]
    assert res_warm["counts"] == res_cold["counts"]
    assert warm_ms < 30.0, f"Warm cached sync_duckdb_pgq_store took {warm_ms:.2f} ms (expected < 30 ms)"

    # 3. Cross-process warm read-only hit (in-process cache cleared) must also stay < 30 ms
    sumg._PGQ_TOPOLOGY_CACHE.clear()
    t2 = time.perf_counter()
    res_ro = sumg.sync_duckdb_pgq_store(mem_dir, nodes, edges)
    ro_ms = (time.perf_counter() - t2) * 1000.0
    assert res_ro["cache_hit"] is True
    assert res_ro["pgq_topology_sha256"] == res_cold["pgq_topology_sha256"]
    assert res_ro["counts"] == res_cold["counts"]
    assert ro_ms < 30.0, f"Cross-process read-only PGQ hit took {ro_ms:.2f} ms (expected < 30 ms)"

    # 4. Topology mutation invalidates SHA-256 cache and upserts non-destructively (F-28)
    nodes_plus = list(nodes) + [{
        "node_id": "navi_prime::pool::extra_reserve_sink",
        "protocol_name": "NAVI_Prime",
        "node_label": "Vault",
        "channel": "Betrag",
        "title": "extra_reserve_sink",
        "is_econ_sink": True,
    }]
    edges_plus = list(edges) + [{
        "edge_id": "pgq_e_extra",
        "source_id": nodes[0]["node_id"],
        "target_id": "navi_prime::pool::extra_reserve_sink",
        "edge_type": "FLOWS_TO",
        "weight": 0.9,
    }]
    res_mut = sumg.sync_duckdb_pgq_store(mem_dir, nodes_plus, edges_plus)
    assert res_mut["cache_hit"] is False
    assert res_mut["pgq_topology_sha256"] != res_cold["pgq_topology_sha256"]
    assert res_mut["counts"]["nodes"] == 392
    assert res_mut["counts"]["edges"] == 369


def test_adaptive_30class_supports_vs_refutes_modulates_leontief_priors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Verify real 30-class taxonomy (A1..F5) and DOM-001..101 catalog load without mocks
    taxonomy = sumg._load_canonical_30_defect_taxonomy()
    assert len(taxonomy) == 30
    for prefix in ("A", "B", "C", "D", "E", "F"):
        for num in ("1", "2", "3", "4", "5"):
            assert f"{prefix}{num}" in taxonomy
    dom_patterns = sumg._load_dom_001_to_101_patterns()
    assert len(dom_patterns) >= 94

    dg_nodes, dg_edges = sumg.build_174_dual_graph_nodes_and_99_edges()

    # Baseline run (no Sophia/Cognee/Kuzu SUPPORTS/REFUTES episodes yet)
    base_mem = tmp_path / "base_mem"
    base_ipc = tmp_path / "base_ipc"
    _write_knowdit_fixture(base_ipc)
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(base_ipc))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(base_ipc))
    base_res = sumg.recompute_leontief_priors_from_graph(base_mem, dg_nodes, dg_edges, ipc_dir=base_ipc)
    assert base_res["adaptive_30class_coupling"]["taxonomy_classes_count"] == 30
    assert base_res["adaptive_30class_coupling"]["dom_patterns_mapped"] > 0

    base_rows = json.loads((base_ipc / "leontief_atlas_priors.json").read_text(encoding="utf-8"))["priors"]
    base_proto = {r["protocol_slug"]: r for r in base_rows if str(r.get("mission_id", "")).startswith("MISSION-4D-")}
    base_fn = {r["module_fn"]: r for r in base_rows if str(r.get("mission_id", "")).startswith("MISSION-FN-")}
    # Non-uniform baseline priors (no uniform/mock collapse)
    assert len({round(float(r["bounded_e1_prior"]), 4) for r in base_proto.values()}) >= 8

    # Scenario A: Corroborated 30-class Producer(E1)->Propagator(F2)->Monetizer(F1) SUPPORTS on suilend
    sup_mem = tmp_path / "sup_mem"
    sup_ipc = tmp_path / "sup_ipc"
    sup_mem.mkdir()
    _write_knowdit_fixture(sup_ipc)
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(sup_ipc))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(sup_ipc))

    with SophiaEpisodicMemory(db_path=str(sup_mem / "asi_arch_memory.db")) as sophia:
        sophia.record_episode(
            topology_hash="topo_suilend_e1_f2_f1",
            invariant_id="INV-E1-F2-F1",
            target_descriptor="suilend::lending_market::borrow_request",
            verdict="verified_pattern",
            confidence=0.95,
            notes="Corroborated E1 -> B3 -> F1 producer-propagator-monetizer chain on suilend",
        )
    _insert_kuzu_writeback_edge(
        sup_ipc,
        job_id="JOB-SUP-001",
        edge_type="SUPPORTS",
        src_node_id="suilend::lending_market::borrow_request",
        dst_node_id="PROP-E1-B3-F1",
        disposition="E2_WITNESS",
    )

    sup_res = sumg.recompute_leontief_priors_from_graph(sup_mem, dg_nodes, dg_edges, ipc_dir=sup_ipc)
    assert sup_res["adaptive_30class_coupling"]["total_supports_events"] >= 2
    assert "suilend" in sup_res["adaptive_30class_coupling"]["corroborated_chain_protocols"]

    sup_rows = json.loads((sup_ipc / "leontief_atlas_priors.json").read_text(encoding="utf-8"))["priors"]
    sup_proto = {r["protocol_slug"]: r for r in sup_rows if str(r.get("mission_id", "")).startswith("MISSION-4D-")}
    assert float(sup_proto["suilend"]["stage_effort_x"]) > float(base_proto["suilend"]["stage_effort_x"])
    assert float(sup_proto["suilend"]["adjoint_y"]) > float(base_proto["suilend"]["adjoint_y"])
    assert float(sup_proto["suilend"]["bounded_e1_prior"]) > float(base_proto["suilend"]["bounded_e1_prior"])

    # Scenario B: REFUTES / FALSIFIED dead-end via Sophia + Cognee + Kuzu on cetus_clmm::pool::flash_swap (A1)
    ref_mem = tmp_path / "ref_mem"
    ref_ipc = tmp_path / "ref_ipc"
    ref_mem.mkdir()
    _write_knowdit_fixture(ref_ipc)
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(ref_ipc))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ref_ipc))

    with SophiaEpisodicMemory(db_path=str(ref_mem / "asi_arch_memory.db")) as sophia:
        sophia.record_episode(
            topology_hash="topo_cetus_a1_refuted",
            invariant_id="INV-A1-REFUTED",
            target_descriptor="cetus_clmm::pool::flash_swap",
            verdict="dead_end_refuted",
            confidence=0.95,
            notes="Refuted A1 dead-end on cetus_clmm pool::flash_swap",
        )
    (ref_mem / "cognee_feedback.json").write_text(
        json.dumps(
            {
                "strategy_penalties": {"cetus_clmm::pool::flash_swap::A1": -0.40},
                "insights": [
                    {
                        "strategy_arm": "cetus_clmm::pool::flash_swap::A1",
                        "failure_category": "ADMIN_PAUSE_CAP_FP",
                        "root_cause_explanation": "A1 guard verified safe on cetus_clmm",
                        "ucb1_penalty_delta": -0.35,
                        "is_contradicted": True,
                    }
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    _insert_kuzu_writeback_edge(
        ref_ipc,
        job_id="JOB-REF-001",
        edge_type="REFUTES",
        src_node_id="cetus_clmm::pool::flash_swap",
        dst_node_id="PROP-A1",
        disposition="FALSIFIED",
    )

    ref_res = sumg.recompute_leontief_priors_from_graph(ref_mem, dg_nodes, dg_edges, ipc_dir=ref_ipc)
    assert ref_res["adaptive_30class_coupling"]["total_refutes_events"] >= 3
    assert "cetus_clmm" in ref_res["adaptive_30class_coupling"]["attenuated_refuted_protocols"]

    ref_rows = json.loads((ref_ipc / "leontief_atlas_priors.json").read_text(encoding="utf-8"))["priors"]
    ref_proto = {r["protocol_slug"]: r for r in ref_rows if str(r.get("mission_id", "")).startswith("MISSION-4D-")}
    ref_fn = {r["module_fn"]: r for r in ref_rows if str(r.get("mission_id", "")).startswith("MISSION-FN-")}
    assert float(ref_proto["cetus-clmm"]["stage_effort_x"]) < float(base_proto["cetus-clmm"]["stage_effort_x"])
    assert float(ref_proto["cetus-clmm"]["adjoint_y"]) < float(base_proto["cetus-clmm"]["adjoint_y"])
    assert float(ref_proto["cetus-clmm"]["bounded_e1_prior"]) < float(base_proto["cetus-clmm"]["bounded_e1_prior"])
    assert float(ref_fn["pool::flash_swap"]["stage_effort_x"]) < float(base_fn["pool::flash_swap"]["stage_effort_x"])


def test_step2_2c_decoupled_verifier_hints_in_arrow_json_and_projection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    _write_knowdit_fixture(ipc_dir)
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(ipc_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(ipc_dir))

    dg_nodes, dg_edges = sumg.build_174_dual_graph_nodes_and_99_edges()
    res = sumg.recompute_leontief_priors_from_graph(mem_dir, dg_nodes, dg_edges, ipc_dir=ipc_dir)

    # 1. Return payload verifier projection metadata
    vmeta = res["verifier_projection_metadata"]
    assert vmeta["skry_env"] == {"SKRY_NO_LLM": "1"}
    assert vmeta["sui_prover_same_fs_tmpdir"] is True
    assert vmeta["smt_racer_workers"] == 4
    assert vmeta["hydrated_master_snapshot_preferred"] is True

    # 2. JSON artifact metadata
    json_payload = json.loads((ipc_dir / "leontief_atlas_priors.json").read_text(encoding="utf-8"))
    jmeta = json_payload["verifier_projection_metadata"]
    assert jmeta["skry_env"] == {"SKRY_NO_LLM": "1"}
    assert jmeta["sui_prover_same_fs_tmpdir"] is True
    assert jmeta["smt_racer_workers"] == 4
    assert jmeta["hydrated_master_snapshot_preferred"] is True

    # 3. Arrow IPC v2 schema metadata
    with pa.memory_map(str(ipc_dir / "leontief_atlas_priors.arrow"), "r") as source:
        tbl = pa_ipc.open_file(source).read_all()
    ameta = {k.decode("utf-8"): v.decode("utf-8") for k, v in (tbl.schema.metadata or {}).items()}
    assert json.loads(ameta["skry_env"]) == {"SKRY_NO_LLM": "1"}
    assert ameta["sui_prover_same_fs_tmpdir"] == "true"
    assert int(ameta["smt_racer_workers"]) == 4
    assert ameta["hydrated_master_snapshot_preferred"] == "true"

    # 4. Adaptive decoupled verifier search parameter projection
    proj = sumg.project_adaptive_decoupled_verifier_parameters(
        protocol_key="NAVI_Prime",
        ipc_dir=ipc_dir,
        memory_dir=mem_dir,
    )
    assert proj["hot_path_coupled"] is False
    assert proj["evidence_tier"] == "E1_SEARCH_PRIOR_ONLY"
    pmeta = proj["verifier_projection_metadata"]
    assert pmeta["skry_env"] == {"SKRY_NO_LLM": "1"}
    assert pmeta["sui_prover_same_fs_tmpdir"] is True
    assert pmeta["smt_racer_workers"] == 4
    assert pmeta["hydrated_master_snapshot_preferred"] is True
    assert proj["verifiers"]["skry"]["env"] == {"SKRY_NO_LLM": "1"}
    assert proj["verifiers"]["sui_prover"]["same_fs_tmpdir"] is True
    assert proj["verifiers"]["z3_cvc5"]["smt_racer_workers"] == 4
    assert proj["verifiers"]["parallax"]["hydrated_master_snapshot_preferred"] is True
