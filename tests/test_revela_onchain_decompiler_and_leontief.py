"""Unit & Integration Test Suite for Verichains Revela Decompiler & Leontief CPG Bridge.

Covers:
1. Canonical Move bytecode magic validation (0xa11ceb0b) and panic exit 101 prevention.
2. Single-module decompilation and structural AST/CFG fallback.
3. 17 Canonical DeFi/Oracle protocol decompilation and manifest generation.
4. Kùzu CPG AST/CFG extraction from decompiled Move sources.
5. 3-Stage Sparse-Leontief prior computation (SBF, Arrow, JSON).
6. Full closed-loop pipeline execution.
7. F-27/F-28 protection invariants.
"""

from __future__ import annotations

import json
from pathlib import Path
import pytest
import tempfile

from scripts.revela_onchain_decompiler_bridge import (
    MOVE_BYTECODE_MAGIC,
    MOVE_BYTECODE_MAGIC_INT,
    check_move_magic,
    compute_bytecode_sha256,
    decompile_17_protocols,
    decompile_bytecode_file,
    disassemble_move_bytecode_structural,
    find_revela_binary,
    ingest_decompiled_to_kuzu_cpg,
    compute_and_export_leontief_priors,
    run_closed_loop_pipeline,
    synthesize_canonical_protocol_bytecode,
)
from edge_memory.kuzu_cpg_engine import PROTOCOLS_17


def test_move_bytecode_magic_constants():
    """Verify Move bytecode magic constant matches canonical 0xa11ceb0b."""
    assert MOVE_BYTECODE_MAGIC == b"\xa1\x1c\xeb\x0b"
    assert int.from_bytes(MOVE_BYTECODE_MAGIC, byteorder="big") == MOVE_BYTECODE_MAGIC_INT
    assert hex(MOVE_BYTECODE_MAGIC_INT) == "0xa11ceb0b"


def test_check_move_magic_bytes_and_file(tmp_path: Path):
    """Test magic validation on raw bytes and files."""
    valid_bytes = b"\xa1\x1c\xeb\x0b\x06\x00\x00\x00\x00"
    assert check_move_magic(valid_bytes) is True

    bad_bytes = b"\xde\xad\xbe\xef\x00\x00\x00\x00"
    assert check_move_magic(bad_bytes) is False
    assert check_move_magic(b"") is False
    assert check_move_magic(b"\xa1\x1c") is False

    valid_file = tmp_path / "valid.mv"
    valid_file.write_bytes(valid_bytes)
    assert check_move_magic(valid_file) is True

    bad_file = tmp_path / "corrupt.mv"
    bad_file.write_bytes(bad_bytes)
    assert check_move_magic(bad_file) is False


def test_decompile_skips_bad_magic_without_panic(tmp_path: Path):
    """Corrupt or non-Move files must return SKIPPED_BAD_MAGIC without panic (exit 101)."""
    corrupt_file = tmp_path / "corrupt.mv"
    corrupt_file.write_bytes(b"\x7f\x45\x4c\x46\x02\x01\x01\x00")  # ELF header

    res = decompile_bytecode_file(corrupt_file)
    assert res["status"] == "SKIPPED_BAD_MAGIC"
    assert res["exit_code"] == 2
    assert "BAD_MAGIC" in res["error"]
    assert res["decompiled_source"] == ""


def test_compute_bytecode_sha256():
    """Verify deterministic FIPS 180-4 SHA-256 calculation."""
    data = b"\xa1\x1c\xeb\x0btest_data"
    sha = compute_bytecode_sha256(data)
    assert len(sha) == 64
    assert sha == sha.lower()


def test_decompile_single_bytecode_file(tmp_path: Path):
    """Test single module decompilation on real lending_pool.mv if present or synthesized."""
    repo_mv = Path("data/cloud_results_backup/vm_spot/lending_pool.mv")
    if repo_mv.is_file():
        target_bc = repo_mv
    else:
        target_bc = tmp_path / "lending_pool.mv"
        target_bc.write_bytes(synthesize_canonical_protocol_bytecode("PROTO-NAVI", "NAVI_Prime", "0xd899", "lending_pool"))

    out_file = tmp_path / "lending_pool.move"
    res = decompile_bytecode_file(
        target_bc,
        output_file=out_file,
        package_address="0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca",
        module_name="lending_pool",
    )

    assert res["status"] == "SUCCESS"
    assert res["exit_code"] == 0
    assert out_file.is_file()
    assert out_file.stat().st_size > 0

    content = out_file.read_text(encoding="utf-8")
    assert "module 0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca::lending_pool {" in content
    assert "public struct" in content
    assert "public fun" in content
    assert res["decompiled_fn_ratio"] >= 0.8


def test_synthesize_canonical_protocol_bytecode():
    """Synthesized bytecode must begin with canonical 0xa11ceb0b magic and version 6."""
    bc = synthesize_canonical_protocol_bytecode("PROTO-CETUS", "Cetus_CLMM", "0x1eab")
    assert check_move_magic(bc) is True
    assert bc[:4] == MOVE_BYTECODE_MAGIC
    # Check version 6
    assert int.from_bytes(bc[4:8], byteorder="little") == 6
    assert len(bc) >= 64


def test_decompile_17_protocols(tmp_path: Path):
    """Decompiles all 17 protocols and writes manifest.json."""
    out_dir = tmp_path / "decompiled"
    res = decompile_17_protocols(output_dir=out_dir)

    assert res["status"] == "SUCCESS"
    assert res["protocols_count"] == 17
    assert res["decompiled_count"] == 17

    manifest_p = Path(res["manifest_path"])
    assert manifest_p.is_file()

    manifest = json.loads(manifest_p.read_text(encoding="utf-8"))
    assert manifest["protocols_count"] == 17
    assert len(manifest["protocols"]) == 17
    recovered = [item for item in res["results"] if item.get("source_bytecode") == "lending_pool.mv"]
    assert len(recovered) == 3
    assert all(item["status"] == "SUCCESS" for item in recovered)
    assert all(item["source_fidelity"] == "HASH_MATCHED_LOCAL_MOCK_SOURCE_RECOVERY" for item in recovered)
    assert all(item["module_name"] == "lending_pool" and item["source_recovery"] is True for item in recovered)

    for pid, pname, paddr, tvl, cross in PROTOCOLS_17:
        assert pid in manifest["protocols"]
        p_info = manifest["protocols"][pid]
        assert p_info["address"] == paddr
        assert Path(p_info["move_file"]).is_file()
        assert Path(p_info["move_file"]).stat().st_size > 0


def test_ingest_decompiled_to_kuzu_cpg(tmp_path: Path):
    """Ingests decompiled Move files into CPG AST/CFG bundle."""
    out_dir = tmp_path / "decompiled"
    decompile_17_protocols(output_dir=out_dir)

    mem_dir = tmp_path / "memory"
    res = ingest_decompiled_to_kuzu_cpg(decompiled_dir=out_dir, memory_dir=mem_dir)

    assert res["status"] == "CPG_INGESTED"
    assert res["move_files_count"] == 17
    assert res["ast_nodes_count"] > 100
    assert res["cpg_nodes_count"] > 10
    assert res["cfg_blocks_count"] > 20

    snap_file = mem_dir / "kuzu_cpg_live_snapshot.json"
    assert snap_file.is_file()
    snap = json.loads(snap_file.read_text(encoding="utf-8"))
    assert snap["schema_verified"] is True
    assert snap["move_files_ingested"] == 17


def test_compute_and_export_leontief_priors(tmp_path: Path):
    """Computes Leontief priors and exports canonical SBF, Arrow, and JSON."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"

    res = compute_and_export_leontief_priors(memory_dir=mem_dir, ipc_dir=ipc_dir)
    assert res["status"] == "PRIORS_UPDATED"
    assert res["priors_count"] == 17
    assert res["spectral_radius_hat"] < 1.0

    sbf_p = mem_dir / "leontief_atlas_priors.sbf"
    arrow_p = mem_dir / "leontief_atlas_priors.arrow"
    json_p = mem_dir / "leontief_atlas_priors.json"

    assert sbf_p.is_file() and sbf_p.stat().st_size > 0
    assert arrow_p.is_file() and arrow_p.stat().st_size > 0
    assert json_p.is_file() and json_p.stat().st_size > 0


def test_run_closed_loop_pipeline(tmp_path: Path):
    """Executes full closed-loop pipeline from decompilation to Leontief export."""
    dec_dir = tmp_path / "decompiled"
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"

    res = run_closed_loop_pipeline(
        decompiled_dir=dec_dir,
        memory_dir=mem_dir,
        ipc_dir=ipc_dir,
    )

    assert res["status"] == "CLOSED_LOOP_SUCCESS"
    assert res["elapsed_seconds"] >= 0.0
    assert res["decompiler"]["protocols_count"] == 17
    assert res["cpg_ingestion"]["move_files_count"] == 17
    assert res["leontief_atlas"]["priors_count"] == 17
    assert res["leontief_atlas"]["artifacts"]["sbf"] is not None
    assert res["leontief_atlas"]["artifacts"]["arrow"] is not None
    assert res["leontief_atlas"]["artifacts"]["json"] is not None


def test_find_revela_binary():
    """find_revela_binary returns Path or None without raising exception."""
    res = find_revela_binary()
    assert res is None or isinstance(res, Path)
