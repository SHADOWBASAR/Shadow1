"""Offline tests for PKG-85 atomic Jetson->Azure/GCP receipt validation and SHA-256 verification."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct

import pyarrow as pa
import pyarrow.ipc as ipc
import pytest

from scripts.ops.sync_jetson_leontief_cross_node import (
    DEFAULT_RECEIPT_OUT,
    SBF_MAGIC,
    _resolve_allowed_azure_host,
    _resolve_allowed_gcp_instance,
    _resolve_allowed_jetson_host,
    _resolve_allowed_receipt_out,
    _verify_remote_sha_output,
    build_atomic_bundle_tar,
    sha256_file,
    validate_staged_jetson_artifacts,
    write_receipt_atomically,
)


def _write_valid_stage_fixture(stage_dir: Path, checkpoint: int = 341905794) -> None:
    stage_dir.mkdir(parents=True, exist_ok=True)
    # 1. Valid SBF with SBF_END1 + SHA-256 trailer
    body = bytearray()
    body.extend(SBF_MAGIC)
    body.extend(b"\x11" * 32)
    body.extend(struct.pack("<QQI", checkpoint, 1765106400_000_000_000, 1))
    body.extend(b"\x00" * 64)
    body.extend(b"SBF_END1")
    trailer_sha = hashlib.sha256(bytes(body)).digest()
    (stage_dir / "leontief_atlas_priors.sbf").write_bytes(bytes(body) + trailer_sha)

    # 2. Valid Arrow IPC
    table = pa.table({"doc_package_key": ["cetus_clmm"], "bounded_e1_prior": [0.18]})
    with (stage_dir / "leontief_atlas_priors.arrow").open("wb") as dst:
        with ipc.new_file(dst, table.schema) as writer:
            writer.write_table(table)

    # 3. Valid priors JSON & domain_gap_hypotheses.json
    (stage_dir / "leontief_atlas_priors.json").write_text(
        json.dumps({
            "domain_nodes_count": 529,
            "priors": [
                {
                    "mission_id": "MISSION-FN-1",
                    "doc_package_key": "cetus_clmm",
                    "spectral_radius_hat": 0.42,
                    "kappa_cond": 3.5,
                    "stage_effort_x": 0.12,
                    "adjoint_y": 0.19,
                    "bounded_e1_prior": 0.18,
                }
            ],
        }),
        encoding="utf-8",
    )
    (stage_dir / "domain_gap_hypotheses.json").write_text(
        json.dumps({
            "checkpoint_seq": checkpoint,
            "backend": "cuda_13_2_cusparse_fp64_8op",
            "node_count": 29196,
            "nnz": 112182,
            "all_8_operators_executed": True,
            "all_guards_passed": True,
            "mrr_comparison": {"combined_8op": 0.986957},
        }),
        encoding="utf-8",
    )


def test_pkg85_validates_jetson_artifacts_and_builds_receipt_tar(tmp_path: Path) -> None:
    stage = tmp_path / "stage"
    _write_valid_stage_fixture(stage, checkpoint=341905794)

    receipt = validate_staged_jetson_artifacts(stage, expected_checkpoint=341905794)
    assert receipt["checkpoint"] == 341905794
    assert receipt["checkpoint_seq"] == 341905794
    assert isinstance(receipt["generation"], int) and receipt["generation"] > 0
    assert receipt["node_count"] == 29196
    assert receipt["all_8_operators_executed"] is True
    assert receipt["all_guards_passed"] is True
    assert len(receipt["arrow_sha256"]) == 64
    assert len(receipt["sbf_sha256"]) == 64

    receipt_path = write_receipt_atomically(stage, receipt)
    tar_path = tmp_path / "bundle.tgz"
    build_atomic_bundle_tar(stage, tar_path)
    assert tar_path.is_file() and tar_path.stat().st_size > 0

    expected = {
        "leontief_atlas_priors.arrow": receipt["arrow_sha256"],
        "leontief_atlas_priors.sbf": receipt["sbf_sha256"],
        "domain_gap_hypotheses.json": receipt["hypotheses_sha256"],
        "jetson_delivery_receipt.json": sha256_file(receipt_path),
    }
    stdout_fake = "\n".join(f"{digest}  /dev/shm/shadow_ipc/jetson/{name}" for name, digest in expected.items())
    ver = _verify_remote_sha_output("azure", "azureuser@40.90.237.97", stdout_fake, expected)
    assert ver["sha256_verified"] is True


def test_pkg85_rejects_checkpoint_mismatch_and_sha_mismatch(tmp_path: Path) -> None:
    stage = tmp_path / "stage_bad"
    _write_valid_stage_fixture(stage, checkpoint=337017592)

    with pytest.raises(ValueError, match="Checkpoint mismatch"):
        validate_staged_jetson_artifacts(stage, expected_checkpoint=341905794)

    with pytest.raises(RuntimeError, match="SHA-256 verification failed"):
        _verify_remote_sha_output(
            "gcp",
            "shadow-spot-control",
            "0" * 64 + "  /dev/shm/shadow_ipc/jetson/leontief_atlas_priors.arrow\n",
            {"leontief_atlas_priors.arrow": "f" * 64},
        )


def test_pkg85_rejects_disallowed_hosts_and_receipt_paths(tmp_path: Path) -> None:
    assert _resolve_allowed_jetson_host("lan") == "or@192.168.178.36"
    assert _resolve_allowed_azure_host("prod") == "azureuser@40.90.237.97"
    assert _resolve_allowed_gcp_instance("prod") == "shadow-spot-control"
    assert _resolve_allowed_receipt_out(str(DEFAULT_RECEIPT_OUT)) == DEFAULT_RECEIPT_OUT

    with pytest.raises(ValueError, match="Unsupported Jetson host"):
        _resolve_allowed_jetson_host("-oProxyCommand=id")
    with pytest.raises(ValueError, match="Unsupported Azure host"):
        _resolve_allowed_azure_host("evil.example.org")
    with pytest.raises(ValueError, match="Unsupported GCP instance"):
        _resolve_allowed_gcp_instance("--help")
    with pytest.raises(ValueError, match="canonical"):
        _resolve_allowed_receipt_out(str(tmp_path / "outside.json"))
