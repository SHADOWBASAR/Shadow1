"""PKG-157 canonical VM-export generation handoff for Jetson priors."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tarfile

import pyarrow as pa
import pyarrow.ipc as pa_ipc
import pytest

from research.quality_atlas.release_learning import (
    compute_leontief_generation_id,
    write_canonical_leontief_sbf_and_arrow,
)
from scripts.ops.run_jetson_29k_cpg_warp_leontief import solve_cpg_gpu_leontief
from scripts.ops.run_jetson_cuda_leontief_worker import (
    main as worker_main,
    read_canonical_leontief_generation,
    run_jetson_leontief_pipeline,
)
from scripts.ops.shadow_multi_graph_feedback_daemon import (
    _atomic_write_arrow_file,
    _blend_jetson_priors_arrow,
    _read_arrow_any,
    _run_leontief_recompute_with_jetson_window,
)
from scripts.ops.sync_jetson_leontief_cross_node import (
    ARTIFACT_FILES,
    CANONICAL_ARTIFACT_FILE,
    build_atomic_bundle_tar,
    main as sync_main,
    sha256_file,
    validate_staged_jetson_artifacts,
)


CHECKPOINT = 341_905_794
SNAPSHOT = hashlib.sha256(b"pkg157-canonical-vm-export-fixture").hexdigest()
OTHER_SNAPSHOT = hashlib.sha256(b"pkg157-other-vm-export-fixture").hexdigest()


@pytest.fixture(autouse=True)
def _isolate_writer_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHADOW_LEONTIEF_WRITER_LOCK_ROOT", str(tmp_path / ".locks"))


def _write_canonical_export(
    root: Path,
    *,
    snapshot: str = SNAPSHOT,
    x: float = 1.0,
    y: float = 2.0,
    prior: float = 0.2,
) -> dict[str, object]:
    root.mkdir(parents=True, exist_ok=True)
    generation_id = compute_leontief_generation_id(snapshot, CHECKPOINT)
    row = {
        "target_key": "navi-prime::pool::swap",
        "doc_package_key": "navi-prime",
        "move_package_digest": "0x" + "1" * 64,
        "module_fn": "pool::swap",
        "primal_effort": x,
        "adjoint_leverage": y,
        "e1_prior_raw": prior,
        "spectral_radius_hat": 0.5,
        "kappa_cond": 2.0,
        "checkpoint_seq": CHECKPOINT,
        "generation_id": generation_id,
        "imported_at": "2026-12-26T00:00:00+00:00",
        "imported_at_unix": 1_800_000_000,
    }
    write_canonical_leontief_sbf_and_arrow(
        [row],
        arrow_path=root / "leontief_atlas_priors.arrow",
        sbf_path=root / "leontief_atlas_priors.sbf",
        json_compat_path=root / "leontief_atlas_priors.json",
        checkpoint_seq=CHECKPOINT,
        snapshot_sha256=snapshot,
        generation_id=generation_id,
        imported_at="2026-12-26T00:00:00+00:00",
    )
    return read_canonical_leontief_generation(root / "leontief_atlas_priors.arrow")


def _write_domain_gap_receipt_input(stage: Path, generation: dict[str, object]) -> None:
    (stage / "domain_gap_hypotheses.json").write_text(
        json.dumps({
            "checkpoint_seq": generation["checkpoint_seq"],
            "snapshot_sha256": generation["snapshot_sha256"],
            "generation_id": generation["generation_id"],
            "node_count": 17,
            "nnz": 32,
            "all_8_operators_executed": True,
            "all_guards_passed": True,
            "mrr_comparison": {"combined_8op": 0.986957},
        }),
        encoding="utf-8",
    )


def _write_delivery_receipt(
    jetson_dir: Path,
    canonical: dict[str, object],
) -> None:
    jetson_dir.mkdir(parents=True, exist_ok=True)
    arrow = jetson_dir / "leontief_atlas_priors.arrow"
    (jetson_dir / "jetson_delivery_receipt.json").write_text(
        json.dumps({
            "schema_version": "pkg157-jetson-delivery-receipt-v2",
            "canonical_generation_bound": True,
            "canonical_export_sha256": canonical["canonical_export_sha256"],
            "snapshot_sha256": canonical["snapshot_sha256"],
            "checkpoint_seq": canonical["checkpoint_seq"],
            "generation_id": canonical["generation_id"],
            "arrow_sha256": sha256_file(arrow),
        }),
        encoding="utf-8",
    )


def test_worker_and_delivery_inherit_canonical_vm_generation(tmp_path: Path) -> None:
    canonical = _write_canonical_export(tmp_path / "canonical")
    stage = tmp_path / "stage"

    result = run_jetson_leontief_pipeline(
        output_dir=stage,
        max_iters=100,
        force_cpu=True,
        checkpoint_seq=CHECKPOINT,
        canonical_export=Path(str(canonical["canonical_export_path"])),
    )

    assert result["snapshot_sha256"] == SNAPSHOT
    assert result["checkpoint_seq"] == CHECKPOINT
    assert result["generation_id"] == canonical["generation_id"]
    assert result["generation_identity_source"] == "canonical_vm_export_arrow"
    priors_doc = json.loads((stage / "leontief_atlas_priors.json").read_text(encoding="utf-8"))
    assert priors_doc["snapshot_sha256"] == SNAPSHOT
    assert priors_doc["generation_id"] == canonical["generation_id"]
    assert all(row["generation_id"] == canonical["generation_id"] for row in priors_doc["priors"])

    _write_domain_gap_receipt_input(stage, canonical)
    receipt = validate_staged_jetson_artifacts(stage, canonical_generation=canonical)
    assert receipt["schema_version"] == "pkg157-jetson-delivery-receipt-v2"
    assert receipt["canonical_generation_bound"] is True
    assert receipt["snapshot_sha256"] == SNAPSHOT
    assert receipt["generation_id"] == canonical["generation_id"]
    assert receipt["canonical_export_sha256"] == canonical["canonical_export_sha256"]
    assert receipt["mrr_combined_8op"] == 0.986957


def test_cpg_worker_inherits_canonical_generation(tmp_path: Path) -> None:
    canonical = _write_canonical_export(tmp_path / "canonical")
    cpg_path = tmp_path / "cpg.arrow"
    table = pa.table({
        "target_key": ["navi-prime::pool::swap"],
        "function_name": ["swap"],
        "defect_tags": ["oracle"],
        "vector_boost": [0.1],
        "cpg_semantic_links": [""],
    }, metadata={"checkpoint_seq": str(CHECKPOINT)})
    with pa_ipc.new_file(str(cpg_path), table.schema) as writer:
        writer.write_table(table)
    output = tmp_path / "domain_gap_hypotheses.json"
    result = solve_cpg_gpu_leontief(
        cpg_path,
        output,
        canonical_export=Path(str(canonical["canonical_export_path"])),
    )
    assert result["snapshot_sha256"] == SNAPSHOT
    assert result["generation_id"] == canonical["generation_id"]
    assert result["canonical_generation_bound"] is True
    assert result["canonical_export_sha256"] == canonical["canonical_export_sha256"]
    assert result["generation_identity_source"] == "canonical_vm_export_arrow"


def test_missing_or_inconsistent_generation_is_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SHADOW_LEONTIEF_CANONICAL_EXPORT", raising=False)
    monkeypatch.setattr(sys, "argv", ["jetson-worker", "--output-dir", str(tmp_path / "missing")])
    with pytest.raises(SystemExit) as worker_exit:
        worker_main()
    assert worker_exit.value.code == 2
    assert not (tmp_path / "missing").exists()
    monkeypatch.setattr(sys, "argv", ["jetson-sync"])
    with pytest.raises(SystemExit) as sync_exit:
        sync_main()
    assert sync_exit.value.code == 2

    canonical = _write_canonical_export(tmp_path / "canonical")
    other = _write_canonical_export(tmp_path / "other", snapshot=OTHER_SNAPSHOT)
    stage = tmp_path / "stage"
    run_jetson_leontief_pipeline(
        output_dir=stage,
        max_iters=100,
        force_cpu=True,
        canonical_export=Path(str(canonical["canonical_export_path"])),
    )
    _write_domain_gap_receipt_input(stage, canonical)
    with pytest.raises(ValueError, match="Generation mismatch"):
        validate_staged_jetson_artifacts(stage, canonical_generation=other)
    legacy_receipt = validate_staged_jetson_artifacts(stage)
    assert legacy_receipt["schema_version"] == "pkg85-jetson-delivery-receipt-v1"
    assert legacy_receipt["canonical_generation_bound"] is False

    arrow_path = Path(str(canonical["canonical_export_path"]))
    with arrow_path.open("rb") as stream:
        table = pa_ipc.open_file(stream).read_all()
    metadata = dict(table.schema.metadata or {})
    metadata[b"generation_id"] = b"gen-invalid"
    invalid_path = tmp_path / "invalid-canonical.arrow"
    _atomic_write_arrow_file(invalid_path, table.replace_schema_metadata(metadata))
    with pytest.raises(ValueError, match="generation_id does not match"):
        read_canonical_leontief_generation(invalid_path)


def test_blend_requires_exact_arrow_receipt_and_base_generation(tmp_path: Path) -> None:
    canonical = _write_canonical_export(tmp_path / "canonical", prior=0.1)
    jetson_source = tmp_path / "jetson-source"
    _write_canonical_export(jetson_source, x=2.0, y=4.0, prior=0.2)
    memory_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    jetson_dir = ipc_dir / "jetson"
    memory_dir.mkdir()
    jetson_dir.mkdir(parents=True)
    base_path = ipc_dir / "leontief_atlas_priors.arrow"
    jetson_path = jetson_dir / "leontief_atlas_priors.arrow"

    base_table, _ = _read_arrow_any(Path(str(canonical["canonical_export_path"])))
    jetson_table, _ = _read_arrow_any(jetson_source / "leontief_atlas_priors.arrow")
    assert base_table is not None and jetson_table is not None
    _atomic_write_arrow_file(base_path, base_table)
    _atomic_write_arrow_file(jetson_path, jetson_table)
    _write_delivery_receipt(
        jetson_dir, read_canonical_leontief_generation(base_path)
    )

    blended = _blend_jetson_priors_arrow(memory_dir, ipc_dir)
    assert blended["status"] == "BLENDED_ARROW_IPC_V2"
    assert blended["blended_rows"] == 1
    assert blended["delivery_receipt_verified"] is True
    verified, _ = _read_arrow_any(base_path)
    assert verified is not None
    assert verified.column("bounded_e1_prior")[0].as_py() == 0.125

    _atomic_write_arrow_file(base_path, base_table)
    (jetson_dir / "jetson_delivery_receipt.json").unlink()
    before_missing_receipt = base_path.read_bytes()
    missing_receipt = _blend_jetson_priors_arrow(memory_dir, ipc_dir)
    assert missing_receipt["status"] == "GENERATION_MISMATCH_SKIPPED"
    assert missing_receipt["blended_rows"] == 0
    assert base_path.read_bytes() == before_missing_receipt

    other = _write_canonical_export(
        tmp_path / "other", snapshot=OTHER_SNAPSHOT, x=9.0, y=9.0, prior=0.9
    )
    other_table, _ = _read_arrow_any(Path(str(other["canonical_export_path"])))
    assert other_table is not None
    _atomic_write_arrow_file(jetson_path, other_table)
    _write_delivery_receipt(jetson_dir, other)
    before_mismatch = base_path.read_bytes()
    mismatch = _blend_jetson_priors_arrow(memory_dir, ipc_dir)
    assert mismatch["status"] == "GENERATION_MISMATCH_SKIPPED"
    assert mismatch["blended_rows"] == 0
    assert mismatch["base_arrow_unchanged"] is True
    assert base_path.read_bytes() == before_mismatch


def test_blend_rejects_same_generation_from_different_canonical_bytes(
    tmp_path: Path,
) -> None:
    canonical = _write_canonical_export(tmp_path / "canonical", prior=0.1)
    jetson_source = _write_canonical_export(
        tmp_path / "jetson-source", x=2.0, y=4.0, prior=0.2
    )
    memory_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    jetson_dir = ipc_dir / "jetson"
    memory_dir.mkdir()
    jetson_dir.mkdir(parents=True)
    base_path = ipc_dir / "leontief_atlas_priors.arrow"
    jetson_path = jetson_dir / "leontief_atlas_priors.arrow"

    base_table, _ = _read_arrow_any(Path(str(canonical["canonical_export_path"])))
    assert base_table is not None
    metadata = dict(base_table.schema.metadata or {})
    metadata[b"math_feedback_id"] = b"same-generation-different-canonical-export"
    _atomic_write_arrow_file(base_path, base_table.replace_schema_metadata(metadata))
    jetson_path.write_bytes(
        Path(str(jetson_source["canonical_export_path"])).read_bytes()
    )
    _write_delivery_receipt(jetson_dir, canonical)

    before = base_path.read_bytes()
    rejected = _blend_jetson_priors_arrow(memory_dir, ipc_dir)
    assert rejected["status"] == "GENERATION_MISMATCH_SKIPPED"
    assert rejected["blended_rows"] == 0
    assert rejected["base_generation"] == rejected["jetson_generation"]
    assert rejected["receipt_canonical_export_sha256"] == canonical[
        "canonical_export_sha256"
    ]
    assert rejected["base_canonical_export_sha256"] != canonical[
        "canonical_export_sha256"
    ]
    assert rejected["base_arrow_unchanged"] is True
    assert base_path.read_bytes() == before


def test_generation_window_holds_base_until_blend_then_releases_next_generation(
    tmp_path: Path,
) -> None:
    canonical = _write_canonical_export(tmp_path / "canonical-g1", prior=0.1)
    jetson_g1 = _write_canonical_export(
        tmp_path / "jetson-g1", x=2.0, y=4.0, prior=0.2
    )
    next_canonical = _write_canonical_export(
        tmp_path / "canonical-g2", snapshot=OTHER_SNAPSHOT, x=3.0, y=6.0, prior=0.3
    )
    memory_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    jetson_dir = ipc_dir / "jetson"
    memory_dir.mkdir()
    jetson_dir.mkdir(parents=True)
    base_path = ipc_dir / "leontief_atlas_priors.arrow"
    mem_base_path = memory_dir / "leontief_atlas_priors.arrow"
    jetson_path = jetson_dir / "leontief_atlas_priors.arrow"
    canonical_g1_path = Path(str(canonical["canonical_export_path"]))
    canonical_g2_path = Path(str(next_canonical["canonical_export_path"]))
    for target in (base_path, mem_base_path):
        target.write_bytes(canonical_g1_path.read_bytes())
    jetson_path.write_bytes(Path(str(jetson_g1["canonical_export_path"])).read_bytes())
    _write_delivery_receipt(jetson_dir, canonical)

    recompute_calls: list[str] = []

    def publish_g2() -> dict[str, object]:
        recompute_calls.append("g2")
        for target in (base_path, mem_base_path):
            target.write_bytes(canonical_g2_path.read_bytes())
        return {
            "status": "PRIORS_UPDATED",
            "snapshot_sha256": next_canonical["snapshot_sha256"],
            "checkpoint_seq": next_canonical["checkpoint_seq"],
            "generation_id": next_canonical["generation_id"],
        }

    before_hold = base_path.read_bytes()
    held = _run_leontief_recompute_with_jetson_window(
        memory_dir, ipc_dir, publish_g2
    )
    assert held["status"] == "JETSON_GENERATION_WINDOW_HELD"
    assert held["base_arrow_unchanged"] is True
    assert recompute_calls == []
    assert base_path.read_bytes() == before_hold

    blended_g1 = _blend_jetson_priors_arrow(memory_dir, ipc_dir)
    assert blended_g1["status"] == "BLENDED_ARROW_IPC_V2"
    assert blended_g1["blended_rows"] == 1
    assert blended_g1["generation_window_completed"] is True
    blended_table, _ = _read_arrow_any(base_path)
    assert blended_table is not None
    blended_metadata = blended_table.schema.metadata or {}
    assert blended_metadata[b"jetson_generation_window_schema"] == (
        b"pkg157_generation_window_v1"
    )
    assert blended_metadata[b"jetson_blended_generation_id"].decode() == canonical[
        "generation_id"
    ]

    advanced = _run_leontief_recompute_with_jetson_window(
        memory_dir, ipc_dir, publish_g2
    )
    assert advanced["status"] == "PRIORS_UPDATED"
    assert advanced["jetson_generation_window"]["status"] == (
        "OPEN_FOR_EXACT_JETSON_DELIVERY"
    )
    assert recompute_calls == ["g2"]
    assert read_canonical_leontief_generation(base_path)["generation_id"] == (
        next_canonical["generation_id"]
    )

    before_stale_hold = base_path.read_bytes()
    held_g2 = _run_leontief_recompute_with_jetson_window(
        memory_dir, ipc_dir, publish_g2
    )
    assert held_g2["status"] == "JETSON_GENERATION_WINDOW_HELD"
    assert recompute_calls == ["g2"]
    assert base_path.read_bytes() == before_stale_hold
    stale = _blend_jetson_priors_arrow(memory_dir, ipc_dir)
    assert stale["status"] == "GENERATION_MISMATCH_SKIPPED"
    assert stale["blended_rows"] == 0
    assert stale["base_arrow_unchanged"] is True
    assert base_path.read_bytes() == before_stale_hold

    jetson_g2 = _write_canonical_export(
        tmp_path / "jetson-g2", snapshot=OTHER_SNAPSHOT, x=2.0, y=4.0, prior=0.2
    )
    jetson_path.write_bytes(Path(str(jetson_g2["canonical_export_path"])).read_bytes())
    _write_delivery_receipt(jetson_dir, next_canonical)
    blended_g2 = _blend_jetson_priors_arrow(memory_dir, ipc_dir)
    assert blended_g2["status"] == "BLENDED_ARROW_IPC_V2"
    assert blended_g2["blended_rows"] == 1
    assert blended_g2["generation_id"] == next_canonical["generation_id"]
    assert blended_g2["generation_window_completed"] is True


def test_sync_rejects_changed_canonical_bytes_without_touching_stage(
    tmp_path: Path,
) -> None:
    canonical = _write_canonical_export(tmp_path / "canonical")
    stage = tmp_path / "stage"
    run_jetson_leontief_pipeline(
        output_dir=stage,
        max_iters=100,
        force_cpu=True,
        canonical_export=Path(str(canonical["canonical_export_path"])),
    )
    _write_domain_gap_receipt_input(stage, canonical)
    staged_arrow = stage / "leontief_atlas_priors.arrow"
    before = staged_arrow.read_bytes()

    canonical_path = Path(str(canonical["canonical_export_path"]))
    canonical_table, _ = _read_arrow_any(canonical_path)
    assert canonical_table is not None
    metadata = dict(canonical_table.schema.metadata or {})
    metadata[b"math_feedback_id"] = b"canonical-file-advanced-before-sync"
    _atomic_write_arrow_file(
        canonical_path, canonical_table.replace_schema_metadata(metadata)
    )
    changed_canonical = read_canonical_leontief_generation(canonical_path)
    assert changed_canonical["generation_id"] == canonical["generation_id"]
    assert changed_canonical["canonical_export_sha256"] != canonical[
        "canonical_export_sha256"
    ]

    with pytest.raises(ValueError, match="canonical export SHA-256 mismatch"):
        validate_staged_jetson_artifacts(
            stage, canonical_generation=changed_canonical
        )
    assert staged_arrow.read_bytes() == before



def test_explicit_canonical_handoff_allows_divergent_live_base_without_data_loss(
    tmp_path: Path,
) -> None:
    """A newer live base may blend only through the separate canonical anchor."""
    canonical = _write_canonical_export(tmp_path / "canonical", prior=0.1)
    live = _write_canonical_export(
        tmp_path / "live-base", snapshot=OTHER_SNAPSHOT, x=3.0, y=6.0, prior=0.15
    )
    jetson_source = _write_canonical_export(
        tmp_path / "jetson-source", x=2.0, y=4.0, prior=0.2
    )
    memory_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    jetson_dir = ipc_dir / "jetson"
    memory_dir.mkdir()
    jetson_dir.mkdir(parents=True)
    base_path = ipc_dir / "leontief_atlas_priors.arrow"
    jetson_path = jetson_dir / "leontief_atlas_priors.arrow"
    canonical_path = Path(str(canonical["canonical_export_path"]))

    live_table, _ = _read_arrow_any(Path(str(live["canonical_export_path"])))
    jetson_table, _ = _read_arrow_any(
        Path(str(jetson_source["canonical_export_path"]))
    )
    assert live_table is not None and jetson_table is not None
    _atomic_write_arrow_file(base_path, live_table)
    jetson_metadata = dict(jetson_table.schema.metadata or {})
    jetson_metadata.update({
        b"canonical_generation_bound": b"true",
        b"canonical_export_sha256": str(canonical["canonical_export_sha256"]).encode("ascii"),
    })
    _atomic_write_arrow_file(
        jetson_path, jetson_table.replace_schema_metadata(jetson_metadata)
    )
    _write_delivery_receipt(jetson_dir, canonical)

    def forbidden_recompute() -> dict[str, object]:
        raise AssertionError("divergent base must wait for the verified blend")

    held = _run_leontief_recompute_with_jetson_window(
        memory_dir,
        ipc_dir,
        forbidden_recompute,
        canonical_export_path=canonical_path,
    )
    assert held["status"] == "JETSON_GENERATION_WINDOW_HELD"

    # A different anchor is not interchangeable with the receipt's anchor.
    before_rejected = base_path.read_bytes()
    rejected = _blend_jetson_priors_arrow(
        memory_dir,
        ipc_dir,
        canonical_export_path=Path(str(live["canonical_export_path"])),
    )
    assert rejected["status"] == "GENERATION_MISMATCH_SKIPPED"
    assert rejected["blended_rows"] == 0
    assert base_path.read_bytes() == before_rejected

    # PKG161-ASTRA-P0 (fail-closed divergent handoff): a divergent live
    # base (different snapshot_sha at the SAME checkpoint) may NO LONGER
    # continue the base generation label through an anchored jetson blend.
    # The blend is refused (base untouched -- no data loss); only an EXACT
    # snapshot re-solve blends.
    skipped = _blend_jetson_priors_arrow(
        memory_dir, ipc_dir, canonical_export_path=canonical_path
    )
    assert skipped["status"] == "GENERATION_MISMATCH_SKIPPED"
    assert skipped["blended_rows"] == 0
    assert skipped["canonical_handoff_verified"] is False
    assert skipped["divergent_base"] is True
    assert base_path.read_bytes() == before_rejected  # base stays untouched

    # NEGATIVE guard closed + POSITIVE exact-snapshot path: the base is
    # re-solved to the EXACT canonical snapshot (byte-identical canonical
    # export copy), so the anchored blend proceeds without any divergence.
    canonical_export_bytes = Path(str(canonical["canonical_export_path"])).read_bytes()
    base_path.write_bytes(canonical_export_bytes)
    exact = _blend_jetson_priors_arrow(
        memory_dir, ipc_dir, canonical_export_path=canonical_path
    )
    assert exact["status"] == "BLENDED_ARROW_IPC_V2"
    assert exact["blended_rows"] == 1
    assert exact["canonical_handoff_verified"] is True
    assert exact["divergent_base"] is False
    assert exact["jetson_generation_id"] == canonical["generation_id"]
    verified, _ = _read_arrow_any(base_path)
    assert verified is not None
    assert verified.num_rows == jetson_table.num_rows
    assert verified.schema.metadata[b"jetson_blended_generation_id"].decode() == canonical[
        "generation_id"
    ]

    def publish_next() -> dict[str, object]:
        return {
            "status": "PRIORS_UPDATED",
            "snapshot_sha256": live["snapshot_sha256"],
            "checkpoint_seq": live["checkpoint_seq"],
            "generation_id": live["generation_id"],
        }

    released = _run_leontief_recompute_with_jetson_window(
        memory_dir,
        ipc_dir,
        publish_next,
        canonical_export_path=canonical_path,
    )
    assert released["status"] == "PRIORS_UPDATED"


def test_sync_bundle_carries_separate_canonical_anchor(tmp_path: Path) -> None:
    stage = tmp_path / "stage"
    stage.mkdir()
    for name in (*ARTIFACT_FILES, "jetson_delivery_receipt.json"):
        (stage / name).write_bytes(name.encode("utf-8"))
    canonical = tmp_path / "canonical.arrow"
    canonical.write_bytes(b"canonical-arrow-anchor")
    bundle = tmp_path / "bundle.tgz"
    build_atomic_bundle_tar(stage, bundle, canonical)
    with tarfile.open(bundle, "r:gz") as archive:
        names = set(archive.getnames())
        assert CANONICAL_ARTIFACT_FILE in names
        assert archive.extractfile(CANONICAL_ARTIFACT_FILE).read() == canonical.read_bytes()
        assert "leontief_atlas_priors.arrow" in names
