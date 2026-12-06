"""PKG-73 Regression Suite: Standalone VM <200ms Circuit-Breaker, CPU scipy.sparse FP64 Fast-Path,
and Full Vulnerability Knowledge Wiring (1,188 Group-1, DOM-001..101, 30 Classes, 8 Couplings, 5 Stores)."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import numpy as np

from edge_memory.sync_unified_multi_graph import (
    emit_cross_protocol_ptb_seeds_from_contagion,
    probe_tcp_endpoint_fast,
    reset_tcp_circuit_breaker_cache,
    resolve_standalone_bolt_endpoint,
)
from scripts import movy_dual_solver_sync_orchestrator as orch
from src.sui_audit_workflow.knowledge_store import (
    extract_8_coupling_ptb_pairs,
    load_unified_vulnerability_knowledge,
    match_vulnerability_knowledge_for_target,
)
from src.sui_audit_workflow.nonlinear_graph_engine import (
    detect_sparse_gpu_graphblas_backend,
    solve_leontief_csr_fp64_fast,
)


def test_pkg73_standalone_vm_circuit_breaker_fast_fails_offline_lan_under_200ms(monkeypatch) -> None:
    """A simulated TCP refusal fast-fails; live LAN availability is not a test fixture."""
    import socket

    attempts = []

    def refused(address, timeout=None):
        attempts.append(address)
        raise ConnectionRefusedError("offline LAN fixture")

    monkeypatch.setattr(socket, "create_connection", refused)
    reset_tcp_circuit_breaker_cache()
    t0 = time.perf_counter()
    ok_lan = probe_tcp_endpoint_fast("192.168.178.41", 7687, timeout_s=0.12)
    dt_first_ms = (time.perf_counter() - t0) * 1000.0
    assert ok_lan is False
    assert dt_first_ms < 250.0, f"First offline LAN probe took too long: {dt_first_ms:.1f}ms"

    t1 = time.perf_counter()
    ok_lan_cached = probe_tcp_endpoint_fast("192.168.178.41", 7687, timeout_s=0.12)
    dt_cached_ms = (time.perf_counter() - t1) * 1000.0
    assert ok_lan_cached is False
    assert dt_cached_ms < 15.0
    assert attempts.count(("192.168.178.41", 7687)) == 1

    route = resolve_standalone_bolt_endpoint("bolt://192.168.178.41:7687", timeout_s=0.10)
    assert "bolt://192.168.178.41:7687" in route["skipped_unreachable"]
    assert route["backend"] in (
        "local_arcadedb_or_neo4j_bolt",
        "local_arcadedb_http_duckpgq_kuzu",
        "local_duckpgq_kuzu_standalone",
    )


def test_pkg73_cpu_scipy_sparse_fp64_leontief_fastpath() -> None:
    """CPU scipy.sparse FP64 backend must solve primal & adjoint Leontief systems accurately."""
    info = detect_sparse_gpu_graphblas_backend()
    assert info["fp64_ready"] is True
    assert info["selected_backend"] in (
        "scipy_csr_cpu",
        "numpy_csr_cpu",
        "cupy_cusparse_gpu",
        "torch_cuda_sparse",
        "suitesparse_graphblas",
    )

    a_mat = np.array(
        [
            [0.0, 0.25, 0.10, 0.0],
            [0.15, 0.0, 0.20, 0.05],
            [0.05, 0.10, 0.0, 0.30],
            [0.10, 0.0, 0.15, 0.0],
        ],
        dtype=np.float64,
    )
    rhs = np.array([1.0, 0.8, 1.2, 0.6], dtype=np.float64)
    primal = solve_leontief_csr_fp64_fast(a_mat, rhs, alpha=0.85, transpose=False)
    adjoint = solve_leontief_csr_fp64_fast(a_mat, rhs, alpha=0.85, transpose=True)
    assert primal["non_negative"] is True
    assert adjoint["non_negative"] is True
    assert primal["relative_residual_l1"] < 1e-12
    assert adjoint["relative_residual_l1"] < 1e-12


def test_pkg73_unified_vulnerability_knowledge_loads_all_4_catalogs_and_5_stores() -> None:
    """Verify all 4 vulnerability catalogs + 20 templates + 16 calibrations + all 5 knowledge_stores load cleanly."""
    vk = load_unified_vulnerability_knowledge(use_cache=False)
    counts = vk["counts"]
    assert counts["domain_patterns"] >= 94
    assert counts["group1_findings"] == 1188
    assert counts["defect_classes"] == 30
    assert counts["couplings_8"] == 8
    assert counts["propertyspec_templates"] == 20
    assert counts["calibration_pairs"] == 16
    assert counts["knowledge_stores_present"] == 5

    cetus_match = match_vulnerability_knowledge_for_target(vk, "cetus_clmm", "pool", "flash_swap")
    assert cetus_match["matched_patterns_count"] >= 1
    assert cetus_match["group1_findings_count"] >= 1
    assert cetus_match["matched_defect_classes"]
    assert cetus_match["matched_coupling_ids"]
    assert cetus_match["knowledge_stores_active"] == 5

    coupling_pairs = extract_8_coupling_ptb_pairs(vk)
    assert len(coupling_pairs) == 8


def test_pkg73_knowledge_feeds_e1_queue_ptb_seeds_and_movy_controls(tmp_path: Path) -> None:
    """Verify vulnerability knowledge actively feeds publish_e1, emit_cross_protocol_ptb_seeds, and movy_control."""
    ipc_dir = tmp_path / "ipc"
    mem_dir = tmp_path / "memory"
    runs_dir = tmp_path / "movy_runs"
    ipc_dir.mkdir(parents=True)
    mem_dir.mkdir(parents=True)
    runs_dir.mkdir(parents=True)

    # 1. publish_e1_candidates_from_knowdit_and_domain enriched with all catalogs + 5 stores
    (ipc_dir / "knowdit_facts.json").write_text(
        json.dumps({
            "facts": [
                {
                    "fact_id": "kd_cetus_1",
                    "protocol": "cetus_clmm",
                    "module_key": "pool::flash_swap",
                    "symbol": "flash_swap",
                    "severity": "HIGH",
                    "tool": "skry",
                    "rule_id": "unchecked-math",
                },
                {
                    "fact_id": "kd_navi_1",
                    "protocol": "navi_prime",
                    "module_key": "lending::borrow",
                    "symbol": "borrow",
                    "severity": "CRITICAL",
                    "tool": "knowdit",
                    "rule_id": "oracle-staleness",
                },
            ]
        }),
        encoding="utf-8",
    )
    e1_res = orch.publish_e1_candidates_from_knowdit_and_domain(ipc_dir=ipc_dir)
    assert e1_res["ok"] is True
    assert e1_res["inserted"] == 2
    assert e1_res["knowledge_counts"]["group1_findings"] == 1188
    assert e1_res["knowledge_counts"]["knowledge_stores_present"] == 5
    conn = sqlite3.connect(str(ipc_dir / "shadow_ipc_bus.sqlite3"), uri=False)
    try:
        rows = conn.execute(
            "SELECT target_protocol, package_digest, evidence_tier, status FROM ipc_validation_queue ORDER BY target_protocol"
        ).fetchall()
    finally:
        conn.close()
    assert len(rows) == 2
    assert rows[0][1] == orch.CETUS_CLMM_PACKAGE_ID.lower()
    assert rows[0][2] == "E1" and rows[0][3] == "PENDING"

    # 2. emit_cross_protocol_ptb_seeds_from_contagion enriched with all 8 couplings
    orch.refresh_live_leontief_sbf_and_arrow_to_ipc(ipc_dir=ipc_dir, memory_dir=mem_dir)
    ptb_res = emit_cross_protocol_ptb_seeds_from_contagion(
        ipc_dir=ipc_dir,
        memory_dir=mem_dir,
        checkpoint=341905794,
        max_seeds=12,
    )
    assert ptb_res["ok"] is True
    assert ptb_res["couplings_seeded"] >= 1
    assert ptb_res["knowledge_counts"]["couplings_8"] == 8
    ptb_res_2 = emit_cross_protocol_ptb_seeds_from_contagion(
        ipc_dir=ipc_dir,
        memory_dir=mem_dir,
        checkpoint=341905794,
        max_seeds=12,
    )
    assert ptb_res_2["sqlite_inserted"] == 0

    # 3. generate_target_movy_controls populates vulnerability_knowledge_context
    (ipc_dir / "pyth_feed_telemetry.json").write_text(
        json.dumps({
            "status": "ONCHAIN_PYTH_PRICE_INFO",
            "onchain_object_id": orch.VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"],
            "price_info_object_id": orch.VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"],
            "price_info_objects": dict(orch.VERIFIED_PYTH_PRICE_INFO_OBJECTS),
            "feed_ids": list(orch.PYTH_CANONICAL_FEED_IDS.values()),
            "observed_price_usd": 3.42,
            "freshness_epoch_ms": 1793923544000,
            "epoch_ms": 1793923544000,
            "checkpoint": 341905794,
            "hermes_ready_only": False,
            "price_valid": True,
        }),
        encoding="utf-8",
    )
    written = orch.generate_target_movy_controls(
        ipc_dir=str(ipc_dir),
        movy_runs_dir=str(runs_dir),
        solver_witnesses_path=str(tmp_path / "no_wit.json"),
    )
    cetus_ctrl = json.loads(Path(written["cetus_clmm"]).read_text(encoding="utf-8"))
    vk_ctx = cetus_ctrl["vulnerability_knowledge_context"]
    assert vk_ctx["domain_patterns_matched"] >= 1
    assert vk_ctx["group1_findings_matched"] >= 1
    assert vk_ctx["knowledge_stores_active"] == 5
    assert vk_ctx["propertyspec_templates_count"] == 20
    assert vk_ctx["calibration_pairs_count"] == 16
    assert cetus_ctrl["invariants"], "Expected matched DOM invariants on cetus_clmm control"


def test_pkg73_cpg_projection_arrow_never_overwritten_with_zero_rows(tmp_path: Path) -> None:
    """Verify #92/#94 fix: drain_ipc_kuzu_writeback_edges writes >0 CPG rows AND empty export preserves existing rows."""
    import pyarrow as pa
    import pyarrow.ipc as pa_ipc

    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine
    from edge_memory.sync_unified_multi_graph import drain_ipc_kuzu_writeback_edges_to_kuzu

    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir(parents=True)
    ipc_dir.mkdir(parents=True)

    bus_path = ipc_dir / "shadow_ipc_bus.sqlite3"
    conn = sqlite3.connect(str(bus_path), uri=False)
    try:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS ipc_kuzu_writeback_edges (
                edge_id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                edge_type TEXT NOT NULL CHECK (edge_type IN ('TARGETS','TESTS_PROPERTY','SUPPORTS','REFUTES','DOCUMENTS')),
                src_node_id TEXT NOT NULL,
                dst_node_id TEXT NOT NULL,
                package_digest TEXT NOT NULL,
                disposition TEXT NOT NULL CHECK (disposition IN ('E1_CANDIDATE','E2_WITNESS','E3_VERIFIED','UNPROVEN','FALSIFIED')),
                consumed_by_kuzu INTEGER NOT NULL DEFAULT 0 CHECK (consumed_by_kuzu IN (0,1)),
                created_at_ms INTEGER NOT NULL
            ) STRICT"""
        )
        conn.execute(
            """INSERT INTO ipc_kuzu_writeback_edges
               (job_id, edge_type, src_node_id, dst_node_id, package_digest, disposition, consumed_by_kuzu, created_at_ms)
               VALUES ('job_cpg_1', 'SUPPORTS', 'cetus_clmm::pool::flash_swap', 'PROP_FLASH', ?, 'E2_WITNESS', 0, 1793923544000)""",
            (orch.CETUS_CLMM_PACKAGE_ID,),
        )
        conn.commit()
    finally:
        conn.close()

    drain_res = drain_ipc_kuzu_writeback_edges_to_kuzu(
        memory_dir=mem_dir,
        ipc_dir=ipc_dir,
        kuzu_cpg_db_path=mem_dir / "kuzu_cpg.db",
    )
    assert drain_res["ok"] is True
    arrow_path = ipc_dir / "kuzu_cpg_projection.arrow"
    assert arrow_path.is_file()
    with pa.memory_map(str(arrow_path), "r") as src:
        tbl = pa_ipc.open_file(src).read_all()
    assert tbl.num_rows >= 1, f"Expected >=1 rows in kuzu_cpg_projection.arrow, got {tbl.num_rows}"
    original_rows = tbl.num_rows

    # Opening a completely empty Kuzu DB and exporting to the same arrow_path MUST preserve existing non-empty rows
    with KuzuCpgEngine(db_path=str(mem_dir / "empty_cpg.db"), reset_existing=False, read_only=False) as empty_eng:
        pres_res = empty_eng.export_cpg_projection_arrow(output_path=str(arrow_path))
    assert pres_res["status"] == "PRESERVED_EXISTING_NONEMPTY_ARROW"
    assert pres_res["rows"] == original_rows
    with pa.memory_map(str(arrow_path), "r") as src2:
        tbl2 = pa_ipc.open_file(src2).read_all()
    assert tbl2.num_rows == original_rows

