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
    assert len(rows) == 14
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
    assert row_cnt == 14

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
    assert t_row[0] == 14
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
