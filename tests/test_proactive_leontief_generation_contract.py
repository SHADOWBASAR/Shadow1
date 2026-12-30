"""Synthetic, offline Leontief generation contract; no production graph/DB/VM access.

Writer: research/quality_atlas/release_learning.py (PKG-148D-T3: strict generation
binding implemented and enforced here). PKG-149 closes the Rust reader/selection/receipt
identity chain in rust_controller/src/{mission_filter,main,storage_router}.rs; these are
now mandatory non-xfail regression contracts.
"""

from __future__ import annotations

import hashlib
import json
import struct

import pyarrow as pa
import pytest

from research.quality_atlas.release_learning import (
    compute_leontief_generation_id,
    write_canonical_leontief_sbf_and_arrow,
)


CHECKPOINT = 341_905_794
SNAPSHOT = hashlib.sha256(b"synthetic-leontief-generation").hexdigest()
GENERATION = compute_leontief_generation_id(SNAPSHOT, CHECKPOINT)
GAP_OWNER = (
    "Owner: shadow-framework-engineer (Rust controller mission_filter.rs/main.rs/storage_router.rs); "
    "LeontiefAtlasPrior and ClosedLoopCycleReceipt have no generation_id, snapshot_sha256, "
    "checkpoint_seq identity; main.rs loads unbound priors and receipt stores only a scalar prior"
)
WRITER_OWNER = (
    "Owner: shadow-fw-leontief-atlas (research/quality_atlas/release_learning.py, PKG-148D-T3); "
    "strict generation binding implemented: an explicit envelope generation_id enforces "
    "per-row generation_id and checkpoint_seq equality, fail-closed, never silently re-stamped"
)


def _prior() -> dict[str, object]:
    return {
        "target_key": "cetus-clmm::pool::swap",
        "doc_package_key": "cetus-clmm",
        "move_package_digest": "0x" + "ab" * 32,
        "module_fn": "pool::swap",
        "bounded_e1_prior": 0.12,
        "stage_effort_x": 1.5,
        "adjoint_y": 0.8,
        "spectral_radius_hat": 0.4,
        "kappa_cond": 12.0,
        "checkpoint_seq": CHECKPOINT,
        "generation_id": GENERATION,
    }


def _publish(tmp_path, *, prior=None, checkpoint=CHECKPOINT, snapshot=SNAPSHOT):
    return write_canonical_leontief_sbf_and_arrow(
        [prior if prior is not None else _prior()],
        target_dirs=[tmp_path],
        json_compat_path=tmp_path / "leontief_atlas_priors.json",
        checkpoint_seq=checkpoint,
        snapshot_sha256=snapshot,
        imported_at="2026-11-30T00:00:00+00:00",
        describes_code_at=f"checkpoint:{checkpoint}",
        generation_id=compute_leontief_generation_id(snapshot, checkpoint),
    )


def test_writer_preserves_snapshot_hash_and_checkpoint_in_binary_and_json(tmp_path):
    _publish(tmp_path)
    sbf = (tmp_path / "leontief_atlas_priors.sbf").read_bytes()
    assert sbf[:16] == b"SHADOW_SBF_V1\0\0\0"
    assert sbf[16:48].hex() == SNAPSHOT
    assert struct.unpack_from("<Q", sbf, 48)[0] == CHECKPOINT
    assert sbf[-40:-32] == b"SBF_END1"
    assert sbf[-32:] == hashlib.sha256(sbf[:-40] + b"SBF_END1").digest()

    with pa.memory_map(str(tmp_path / "leontief_atlas_priors.arrow"), "r") as src:
        table = pa.ipc.open_file(src).read_all()
    assert table.schema.metadata[b"snapshot_sha256"].decode() == SNAPSHOT
    assert table.schema.metadata[b"checkpoint_seq"] == str(CHECKPOINT).encode()
    assert table.column("checkpoint_seq").to_pylist() == [CHECKPOINT]
    assert table.column("snapshot_sha256").to_pylist() == [SNAPSHOT]
    compat = json.loads((tmp_path / "leontief_atlas_priors.json").read_text(encoding="utf-8"))
    assert compat["snapshot_sha256"] == SNAPSHOT
    assert compat["checkpoint_seq"] == CHECKPOINT
    assert compat["generation_id"] == GENERATION
    assert compat["priors"][0]["generation_id"] == GENERATION


def test_writer_rejects_missing_generation_id(tmp_path):
    # An explicit prior generation must not be silently replaced by a new hash.
    prior = _prior()
    prior.pop("generation_id", None)
    with pytest.raises(ValueError, match="generation_id"):
        _publish(tmp_path, prior=prior)


def test_writer_rejects_mismatched_prior_and_envelope_generation(tmp_path):
    prior = _prior()
    prior["generation_id"] = "generation-old"
    with pytest.raises(ValueError, match="generation_id"):
        _publish(tmp_path, prior=prior)


def test_writer_rejects_mismatched_row_checkpoint(tmp_path):
    prior = _prior()
    prior["checkpoint_seq"] = CHECKPOINT - 1
    with pytest.raises(ValueError, match="checkpoint_seq"):
        _publish(tmp_path, prior=prior)


def test_reader_selection_receipt_preserve_prior_generation_identity(tmp_path):
    # These assertions deliberately inspect the real Rust boundaries, not a Python
    # stand-in that would manufacture a passing selection or receipt.
    _publish(tmp_path)
    from pathlib import Path

    repo = Path(__file__).resolve().parents[1]
    bandit = (repo / "rust_controller/src/bandit_policy.rs").read_text(encoding="utf-8")
    main = (repo / "rust_controller/src/main.rs").read_text(encoding="utf-8")
    receipt = (repo / "rust_controller/src/storage_router/provenance.rs").read_text(encoding="utf-8")
    prior_struct = bandit.split("pub struct LeontiefAtlasPrior {", 1)[1].split("\n}", 1)[0]
    receipt_struct = receipt.split("pub struct ClosedLoopCycleReceipt {", 1)[1].split("\n}", 1)[0]
    for field in ("generation_id", "snapshot_sha256", "checkpoint_seq"):
        assert f"pub {field}:" in prior_struct
        assert f"pub {field}:" in receipt_struct
    assert "load_leontief_atlas_priors_with_generation" in main
    assert "generation_id" in main.split("ClosedLoopCycleReceipt::new(", 1)[1].split(");", 1)[0]


def test_reader_fails_closed_on_missing_or_mismatched_generation_in_selection(tmp_path):
    # The loader's optional SHA/CP checks alone cannot reject a missing generation
    # when main.rs uses load_leontief_atlas_priors(...), nor carry it into selection.
    _publish(tmp_path)
    from pathlib import Path

    repo = Path(__file__).resolve().parents[1]
    mission = (repo / "rust_controller/src/mission_filter/mod.rs").read_text(encoding="utf-8")
    main = (repo / "rust_controller/src/main.rs").read_text(encoding="utf-8")
    loader = mission.split("pub fn load_leontief_atlas_priors_with_generation(", 1)[1].split(
        "pub fn lookup_bounded_leontief_e1_prior(", 1
    )[0]
    assert "expected_generation_id" in loader
    assert "generation_id" in loader
    selection = main.split("let leontief_priors = load_leontief_priors_with_data_fallback(", 1)[1].split(
        "let mission_idx = sel.mission_idx", 1
    )[0]
    assert "expected_generation_id" in selection
