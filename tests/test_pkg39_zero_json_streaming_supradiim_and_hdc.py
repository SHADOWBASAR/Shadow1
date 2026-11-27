"""Regression & throughput test suite for Zero-JSON Arrow/SBF Streaming, 4096-bit HDC,
Proactive Supra-DIIM Leontief worker flag injection, and Calibration Exclusion (`PKG-32/39`).
"""

from __future__ import annotations

import sqlite3
import struct
from pathlib import Path

import pyarrow as pa
import pytest

from edge_memory.sync_unified_multi_graph import (
    compute_hdc_hv64_signature,
    ingest_verified_finding_and_recompute_priors,
    is_calibration_finding_record,
    recompute_leontief_priors_from_graph,
)
from scripts.movy_dual_solver_sync_orchestrator import (
    CETUS_CLMM_PACKAGE_ID,
    build_worker_launch_argv,
    resolve_supradiim_privilege_selectors,
)


def _hamming_similarity_512b(a: bytes, b: bytes) -> float:
    assert len(a) == 512 and len(b) == 512
    diff_bits = sum((x ^ y).bit_count() for x, y in zip(a, b))
    return 1.0 - (diff_bits / 4096.0)


def test_hdc_4096bit_role_filler_hypervector_properties() -> None:
    hv_a = compute_hdc_hv64_signature("Cetus_CLMM", "Betrag", "A1", "pool::swap")
    hv_a_dup = compute_hdc_hv64_signature("Cetus_CLMM", "Betrag", "A1", "pool::swap")
    hv_b = compute_hdc_hv64_signature("Scallop", "Zeit", "E2", "liquidate::liquidate")

    assert len(hv_a) == 512
    assert hv_a == hv_a_dup
    assert _hamming_similarity_512b(hv_a, hv_a_dup) == pytest.approx(1.0)
    # Quasi-orthogonal across distinct role-filler tuples (~0.50 Hamming similarity)
    sim_ab = _hamming_similarity_512b(hv_a, hv_b)
    assert 0.40 <= sim_ab <= 0.60


def test_supradiim_arrow_sbf_generation_metadata_and_worker_privilege_injection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shm_dir = tmp_path / "shm_ipc"
    shm_dir.mkdir()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(shm_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(shm_dir))

    res = recompute_leontief_priors_from_graph(tmp_path / "mem", [], [])
    assert res["status"] == "PRIORS_UPDATED"
    snap_hash = res["snapshot_sha256"]
    assert len(snap_hash) == 64

    # 1. Verify Arrow IPC file in SHM has exact generation metadata & canonical 0x... package IDs
    arrow_shm = shm_dir / "leontief_atlas_priors.arrow"
    assert arrow_shm.is_file()
    with pa.memory_map(str(arrow_shm), "r") as src:
        tbl = pa.ipc.open_file(src).read_all()
    assert tbl.schema.metadata[b"snapshot_sha256"].decode("ascii") == snap_hash
    rows = tbl.to_pylist()
    assert len(rows) == 17
    pkg_digests = {r["move_package_digest"] for r in rows}
    assert CETUS_CLMM_PACKAGE_ID in pkg_digests
    for r in rows:
        assert r["bounded_e1_prior"] == r["e1_prior_bonus"]
        assert r["kappa_cond"] == r["condition_number"]
        assert r["stage_effort_x"] > 0.0
        assert r["adjoint_y"] > 0.0

    # 2. Verify wire-exact Shadow Binary Format (.sbf) 68-byte header matching mission_filter.rs::SbfHeader
    sbf_shm = shm_dir / "leontief_atlas_priors.sbf"
    raw_sbf = sbf_shm.read_bytes()
    assert raw_sbf[:16] == b"SHADOW_SBF_V1\x00\x00\x00"
    assert raw_sbf[16:48].hex() == snap_hash
    cp_seq, pub_ns, row_cnt = struct.unpack("<QQI", raw_sbf[48:68])
    assert cp_seq == res["checkpoint_seq"]
    assert pub_ns > 0
    assert row_cnt == 17

    # 3. Verify measured streaming telemetry persisted into shadow_ipc_bus.sqlite3 STRICT table
    bus_db = shm_dir / "shadow_ipc_bus.sqlite3"
    assert bus_db.is_file()
    conn = sqlite3.connect(str(bus_db))
    try:
        t_row = conn.execute(
            "SELECT rows_transferred, bytes_transferred, rows_per_sec, p50_us, p99_us "
            "FROM ipc_stream_telemetry WHERE stream_id = 'supradiim_leontief_to_controller'"
        ).fetchone()
    finally:
        conn.close()
    assert t_row is not None
    assert t_row[0] == 17
    assert t_row[1] > 500
    assert t_row[2] > 0.0
    assert t_row[3] > 0.0
    assert t_row[4] >= t_row[3]

    # 4. Verify Proactive Supra-DIIM injects --privilege-functions BEFORE Movy worker execution
    selectors = resolve_supradiim_privilege_selectors("cetus_clmm", ipc_dir=str(shm_dir))
    assert any(s.startswith(f"{CETUS_CLMM_PACKAGE_ID}::pool::swap/") for s in selectors)
    argv = build_worker_launch_argv(
        "cetus_clmm",
        "/usr/local/bin/movy sui fuzz --flash-wrapper cetus -r http://127.0.0.1:9005 -o /tmp/out --time-limit 60",
        ipc_dir=str(shm_dir),
    )
    assert "--privilege-functions" in argv
    pf_val = argv[argv.index("--privilege-functions") + 1]
    assert f"{CETUS_CLMM_PACKAGE_ID}::pool::swap/" in pf_val


def test_calibration_benchmarks_excluded_from_live_findings(tmp_path: Path) -> None:
    assert is_calibration_finding_record({"pattern_code": "DOM-CETUS-002"}) is True
    assert is_calibration_finding_record({"pattern_code": "DOM-NAVI-001"}) is True
    assert is_calibration_finding_record({"detector": "CALIB-07"}) is True

    with pytest.raises(ValueError, match="calibration"):
        ingest_verified_finding_and_recompute_priors(
            tmp_path,
            {
                "pattern_code": "DOM-CETUS-002",
                "protocol": "cetus_clmm",
                "detector": "DOM-CETUS-002",
                "simulated_or_mock": False,
            },
        )


def test_live_leontief_t_to_t1_wiring_in_orchestrator_and_telemetry_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import importlib.util
    import json
    import scripts.movy_dual_solver_sync_orchestrator as orch

    mem_dir = tmp_path / "memory"
    shm_dir = tmp_path / "shm_ipc"
    runs_dir = tmp_path / "movy_runs"
    mem_dir.mkdir()
    shm_dir.mkdir()
    runs_dir.mkdir()

    monkeypatch.setenv("SHADOW_IPC_ROOT", str(shm_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(shm_dir))
    monkeypatch.setattr(orch, "SHM_IPC", str(shm_dir))
    monkeypatch.setattr(orch, "KUZU_DIR", str(mem_dir / "kuzu_db"))
    monkeypatch.setattr(orch, "MOVY_RUNS", str(runs_dir))
    monkeypatch.setattr(orch, "POC_CATALOG_PATH", str(tmp_path / "pocs.json"))
    orch._LEONTIEF_FED_KEYS.clear()

    # 1. Orchestrator: new Movy crash triggers live t->t+1 ingest + atomic SBF/Arrow write
    crash_dir = runs_dir / "cetus_clmm" / "output_latest" / "crashes"
    crash_dir.mkdir(parents=True)
    (crash_dir / "crash_001.json").write_text(
        json.dumps(
            {
                "sequence": {"commands": [{"MoveCall": "cetus::pool::swap"}]},
                "outcome": {"findings": [{"oracle": "PrecisionLossOracle", "extra": {"delta": 123}}], "events": []},
                "display": "cetus_clmm::pool::swap PrecisionLossOracle",
            }
        ),
        encoding="utf-8",
    )
    poc_res = orch.consolidate_all_crashes_and_pocs()
    assert poc_res["new_pocs"] == 1
    assert (shm_dir / "leontief_atlas_priors.arrow").is_file()
    assert (shm_dir / "leontief_atlas_priors.sbf").is_file()
    assert (mem_dir / "leontief_atlas_priors.arrow").is_file()
    assert (mem_dir / "leontief_atlas_priors.sbf").is_file()
    ledger_lines = (mem_dir / "verified_findings_ledger.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(ledger_lines) == 1

    # Error guard: simulated failure inside ingest_verified_finding_and_recompute_priors must NOT crash caller
    import edge_memory.sync_unified_multi_graph as smg

    def boom_ingest(*_args, **_kwargs):
        raise RuntimeError("simulated transient IO failure")

    monkeypatch.setattr(smg, "ingest_verified_finding_and_recompute_priors", boom_ingest)
    guard_res = orch.feed_new_findings_to_leontief_priors(
        [
            {
                "protocol": "navi_prime",
                "module": "lending",
                "function": "borrow",
                "detector": "BORROW_CAP_DRIFT",
                "simulated_or_mock": False,
            }
        ],
        memory_dir=mem_dir,
        ipc_dir=shm_dir,
    )
    assert guard_res["status"] == "ERROR_GUARDED"
    assert guard_res["errors"] == 1

    # 2. Telemetry / Closed-Loop Engine: orthogonal_scan_summary (Knowdit/Skry/MoveScanner) triggers live t->t+1
    monkeypatch.undo()
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(shm_dir))
    monkeypatch.setenv("SHADOW_IPC_DIR", str(shm_dir))

    telem_path = Path(__file__).resolve().parents[1] / "scripts" / "monitoring" / "shadow_closed_loop_and_telemetry_engine.py"
    spec = importlib.util.spec_from_file_location("telem_leontief_test", telem_path)
    assert spec is not None and spec.loader is not None
    telem = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(telem)
    telem._LEONTIEF_SEEN_KEYS.clear()

    # Read-only closed_loop_feedback_cycle invariant remains untouched
    ro = telem.closed_loop_feedback_cycle()
    assert ro["status"] == "READ_ONLY_TELEMETRY_MODE"

    telem_mem = tmp_path / "telem_mem"
    telem_shm = tmp_path / "telem_shm"
    telem_runs = tmp_path / "telem_runs"
    telem_mem.mkdir()
    telem_shm.mkdir()
    telem_runs.mkdir()
    (telem_runs / "orthogonal_scan_summary.json").write_text(
        json.dumps(
            {
                "targets": {
                    "suilend": {
                        "move_scanner_findings": 1,
                        "skry_violations": 1,
                        "knowdit_findings": 1,
                        "sui_prover_status": "COUNTEREXAMPLE_FOUND",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    sync_res = telem.sync_live_findings_to_leontief_priors(
        memory_dir=telem_mem,
        ipc_dir=telem_shm,
        movy_runs_dir=telem_runs,
        sqlite_asi_arch=tmp_path / "missing_asi.db",
        sqlite_unified=tmp_path / "missing_uni.db",
        verified_crashes_json=tmp_path / "missing_crashes.json",
        latest_bounties_json=tmp_path / "missing_bounties.json",
        live_findings_summary_json=tmp_path / "missing_live.json",
    )
    assert sync_res["status"] == "PRIORS_UPDATED"
    assert sync_res["ingested_count"] == 4
    assert (telem_shm / "leontief_atlas_priors.arrow").is_file()
    assert (telem_shm / "leontief_atlas_priors.sbf").is_file()
    assert (telem_mem / "leontief_atlas_priors.arrow").is_file()
    assert (telem_mem / "leontief_atlas_priors.sbf").is_file()
