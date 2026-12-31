"""sync_jetson_leontief_cross_node.py — Project SHADOW (PKG-85).

Pulls Jetson Orin CUDA 13.2 8-Operator Leontief + Domain Knowledge artifacts
(`leontief_atlas_priors.{arrow,sbf,json}`, `domain_gap_hypotheses.json`),
verifies Arrow/SBF schemas, 5 stability guards, and checkpoint `341905794`,
and atomically delivers regular files + `jetson_delivery_receipt.json` to the
active Dual-Azure targets with SHA-256 readback. Historical GCP delivery is
explicit opt-in only.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sqlite3
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
from typing import Any, Mapping

import pyarrow.ipc as ipc

DEFAULT_JETSON_HOST = "or@192.168.178.36"
DEFAULT_JETSON_USB_HOST = "or@10.42.0.61"
DEFAULT_JETSON_IPC_DIR = "/home/or/shadow1/data/memory/shadow_ipc"
# PKG161-FINALREVIEW (1): defaults/allowlist follow the ACTIVE basar.ersin3
# topology (config/azure-targets.json): VM1 57.162.26.130 (all Movy
# subcommands) and VM2 135.222.208.253 (0 Movy, orthogonal frameworks).
# The pre-migration IPs 172.191.172.47 / 20.121.136.17 remain reachable ONLY
# via explicit legacy/rollback aliases -- never as a default.
DEFAULT_AZURE_HOST = "azureuser@57.162.26.130"
DEFAULT_AZURE_HEAVY_HOST = "azureuser@135.222.208.253"
# Explicit, opt-in Ersin5 canary targets.  They are intentionally NOT the
# defaults: the legacy defaults above are kept for rollback compatibility,
# while the bounded cross-node reader/writer proof targets these hosts only
# when the caller names them explicitly.
ERSIN5_VM1_HOST = "azureuser@20.7.147.218"
ERSIN5_VM2_HOST = "azureuser@20.84.49.17"
AZURE_LEGACY_HOST = "azureuser@172.191.172.47"
AZURE_LEGACY_HEAVY_HOST = "azureuser@20.121.136.17"
DEFAULT_GCP_INSTANCE = "shadow-gcp-worker"
DEFAULT_GCP_ZONE = "europe-west3-b"
DEFAULT_GCP_PROJECT = "groovy-camera-517513-i1"
DEFAULT_GCP_ACCOUNT = "ersin@antifalsebounty.de"
GCP_TARGETS = {
    "shadow-gcp-worker": ("groovy-camera-517513-i1", "europe-west3-b"),
    "shadow-spot-recovery": ("cs-poc-ztew0bop6s0tpsplajemt7d", "europe-west3-a"),
}
DEFAULT_CHECKPOINT = 341905794

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from scripts.ops.run_jetson_cuda_leontief_worker import (
    read_canonical_leontief_generation,
    validate_canonical_leontief_generation,
)

DEFAULT_RECEIPT_OUT = REPO_ROOT / "artifacts" / "pkg84_89_receipts" / "pkg85_jetson_cross_node_receipt.json"

SBF_MAGIC = b"SHADOW_SBF_V1\x00\x00\x00"
ARTIFACT_FILES = (
    "leontief_atlas_priors.arrow",
    "leontief_atlas_priors.sbf",
    "leontief_atlas_priors.json",
    "domain_gap_hypotheses.json",
)
CANONICAL_ARTIFACT_FILE = "canonical_vm_leontief_atlas_priors.arrow"
CROSS_NODE_CANARY_DEFAULT_STEPS = 12
CROSS_NODE_CANARY_MAX_STEPS = 64


def validate_cross_node_steps(value: Any = None) -> int:
    """Return a small, explicit canary step budget or raise ValueError."""
    if value is None:
        return CROSS_NODE_CANARY_DEFAULT_STEPS
    if isinstance(value, bool):
        raise ValueError("cross-node steps must be an integer in 1..64")
    try:
        steps = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("cross-node steps must be an integer in 1..64") from exc
    if str(value).strip() != str(steps) or not 1 <= steps <= CROSS_NODE_CANARY_MAX_STEPS:
        raise ValueError("cross-node steps must be an integer in 1..64")
    return steps


def validate_cross_node_canary_layout(
    *, ipc_dir: Any, memory_dir: Any, target_bus: Any,
    canonical_export: Any = None, evidence_dir: Any = None,
) -> tuple[Path, Path, Path]:
    """Require existing, explicit staging paths; never select daemon defaults."""
    if ipc_dir is None or memory_dir is None or target_bus is None:
        raise ValueError("explicit isolated ipc_dir, memory_dir and target_bus are required")
    raw_paths = [ipc_dir, memory_dir, target_bus]
    if canonical_export is not None:
        raw_paths.append(canonical_export)
    if evidence_dir is not None:
        raw_paths.append(evidence_dir)
    paths = [Path(raw).expanduser() for raw in raw_paths]
    if any(not path.is_absolute() for path in paths):
        raise ValueError("cross-node canary paths must be absolute")
    resolved = [path.resolve() for path in paths]
    forbidden = (
        Path("/srv/shadow/prod"), Path("/dev/shm/shadow_ipc"),
        REPO_ROOT / "ipc", REPO_ROOT / "data" / "memory",
    )
    for path in resolved:
        if any(path == root or root in path.parents for root in forbidden):
            raise ValueError(f"production/default path rejected: {path}")
    ipc_path, memory_path, bus_path = resolved[:3]
    if ipc_path == memory_path:
        raise ValueError("ipc_dir and memory_dir must be separate isolated directories")
    if not ipc_path.is_dir() or not memory_path.is_dir():
        raise ValueError("isolated ipc_dir and memory_dir must already exist")
    if bus_path.parent != ipc_path or bus_path == ipc_path:
        raise ValueError("target_bus must be an explicit file directly below isolated ipc_dir")
    if bus_path.exists() and (not bus_path.is_file() or bus_path.is_symlink()):
        raise ValueError("target_bus must be a regular isolated file")
    return ipc_path, memory_path, bus_path


def _resolve_allowed_jetson_host(raw: str) -> str:
    if raw in (DEFAULT_JETSON_HOST, "lan"):
        return DEFAULT_JETSON_HOST
    if raw in (DEFAULT_JETSON_USB_HOST, "usb"):
        return DEFAULT_JETSON_USB_HOST
    raise ValueError(f"Unsupported Jetson host: {raw}")


def _resolve_allowed_azure_host(raw: str) -> str:
    if raw in (DEFAULT_AZURE_HOST, "prod", "primary", "node1", "vm1"):
        return DEFAULT_AZURE_HOST
    if raw in (DEFAULT_AZURE_HEAVY_HOST, "heavy", "node2", "vm2"):
        return DEFAULT_AZURE_HEAVY_HOST
    if raw in ("both", "dual", "all", "nodes"):
        return "both"
    # explicit legacy/rollback ONLY (pre-migration basar.ersin2 topology,
    # rollback originals per F-28); never selected as a default.
    if raw in (AZURE_LEGACY_HOST, "legacy", "legacy1", "rollback", "rollback1"):
        return AZURE_LEGACY_HOST
    if raw in (AZURE_LEGACY_HEAVY_HOST, "legacy2", "rollback2"):
        return AZURE_LEGACY_HEAVY_HOST
    # Old Ersin5 targets are valid only as an explicit canary/rollback
    # selection; no implicit production cutover is inferred from them.
    if raw in (ERSIN5_VM1_HOST, "ersin5-vm1", "ersin5-primary"):
        return ERSIN5_VM1_HOST
    if raw in (ERSIN5_VM2_HOST, "ersin5-vm2", "ersin5-heavy"):
        return ERSIN5_VM2_HOST
    raise ValueError(f"Unsupported Azure host: {raw}")


def _resolve_allowed_gcp_instance(raw: str) -> str:
    if raw in (DEFAULT_GCP_INSTANCE, "prod", "node2"):
        return DEFAULT_GCP_INSTANCE
    if raw in ("shadow-spot-recovery", "primary", "node1"):
        return "shadow-spot-recovery"
    if raw in ("both", "dual", "all", "nodes"):
        return "both"
    raise ValueError(f"Unsupported GCP instance: {raw}")


def _resolve_allowed_receipt_out(raw: str | None) -> Path:
    if raw is not None and Path(raw).resolve() != DEFAULT_RECEIPT_OUT.resolve():
        raise ValueError(
            "Receipt output must target canonical artifacts/pkg84_89_receipts/pkg85_jetson_cross_node_receipt.json"
        )
    return DEFAULT_RECEIPT_OUT


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as src:
        while chunk := src.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _passes_five_guards(row: dict[str, Any]) -> bool:
    try:
        rho = float(row.get("spectral_radius_hat", float("nan")))
        kappa = float(row.get("kappa_cond", float("nan")))
        effort = float(row.get("stage_effort_x", row.get("effort_x", float("nan"))))
        adj = float(row.get("adjoint_y", row.get("adjoint_value", float("nan"))))
    except (TypeError, ValueError):
        return False
    if not (math.isfinite(rho) and math.isfinite(kappa) and math.isfinite(effort) and math.isfinite(adj)):
        return False
    return abs(rho) < (1.0 - 1e-10) and 1.0 <= kappa <= 1e12 and effort >= 0.0 and adj >= 0.0


def validate_staged_jetson_artifacts(
    stage_dir: Path,
    expected_checkpoint: int | None = None,
    canonical_generation: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate pulled Jetson artifacts offline/atomically and return receipt metadata."""
    canonical = (
        validate_canonical_leontief_generation(canonical_generation)
        if canonical_generation is not None
        else None
    )
    requested_checkpoint = expected_checkpoint
    if canonical is not None:
        expected_checkpoint = canonical["checkpoint_seq"]
        expected_snapshot = canonical["snapshot_sha256"]
        expected_generation_id = canonical["generation_id"]
        if requested_checkpoint is not None and int(requested_checkpoint) != expected_checkpoint:
            raise ValueError("Checkpoint mismatch with canonical export")
    else:
        # Legacy offline validation only. The production CLI below always
        # requires canonical_generation and never emits this unbound receipt.
        expected_checkpoint = requested_checkpoint or DEFAULT_CHECKPOINT
        expected_snapshot = None
        expected_generation_id = None
    resolved_dir = stage_dir.resolve()
    hashes: dict[str, str] = {}
    sizes: dict[str, int] = {}

    for fname in ARTIFACT_FILES:
        fpath = resolved_dir / fname
        if fpath.is_symlink() or not fpath.is_file():
            raise ValueError(f"Missing or non-regular Jetson artifact: {fpath}")
        sz = fpath.stat().st_size
        if sz <= 0:
            raise ValueError(f"Empty Jetson artifact: {fpath}")
        sizes[fname] = sz
        hashes[fname] = sha256_file(fpath)

    # 1. Verify .sbf header & SHA trailer when present
    sbf_raw = (resolved_dir / "leontief_atlas_priors.sbf").read_bytes()
    if len(sbf_raw) < 68 or sbf_raw[:16] != SBF_MAGIC:
        raise ValueError("Invalid SBF_MAGIC header in leontief_atlas_priors.sbf")
    sbf_cp_seq, _sbf_pub_ns, sbf_rec_cnt = struct.unpack_from("<QQI", sbf_raw, 48)
    if sbf_rec_cnt == 0:
        raise ValueError("SBF contains 0 prior records")
    if sbf_cp_seq != expected_checkpoint:
        raise ValueError("Checkpoint mismatch in SBF")
    if len(sbf_raw) >= 108:
        trailer_tag = sbf_raw[-40:-32]
        if trailer_tag == b"SBF_END1":
            expected_body_sha = hashlib.sha256(sbf_raw[:-32]).digest()
            if sbf_raw[-32:] != expected_body_sha:
                raise ValueError("SBF_END1 payload SHA-256 mismatch")

    # 2. Verify Arrow IPC readable & non-empty
    with (resolved_dir / "leontief_atlas_priors.arrow").open("rb") as af:
        reader = ipc.open_file(af)
        arrow_table = reader.read_all()
    if arrow_table.num_rows <= 0:
        raise ValueError("leontief_atlas_priors.arrow has 0 rows")

    # 3. Verify domain_gap_hypotheses.json checkpoint, 8-op & guards
    hyp = json.loads((resolved_dir / "domain_gap_hypotheses.json").read_text(encoding="utf-8"))
    hyp_cp = int(hyp.get("checkpoint_seq") or 0)
    if hyp_cp != expected_checkpoint:
        raise ValueError(f"Checkpoint mismatch in domain_gap_hypotheses.json: {hyp_cp} != {expected_checkpoint}")
    if canonical is not None and (
        str(hyp.get("snapshot_sha256") or "").strip().lower() != expected_snapshot
        or str(hyp.get("generation_id") or "").strip() != expected_generation_id
    ):
        raise ValueError("Generation mismatch in domain_gap_hypotheses.json")
    guards_obj = hyp.get("guards") if isinstance(hyp.get("guards"), dict) else {}
    all_guards_ok = bool(hyp.get("all_guards_passed") or guards_obj.get("all_guards_passed"))
    if not all_guards_ok or not hyp.get("all_8_operators_executed"):
        raise ValueError("Jetson domain_gap_hypotheses.json failed 8-op or stability guard check")

    # 4. Verify leontief_atlas_priors.json contains guard-passing rows
    priors_doc = json.loads((resolved_dir / "leontief_atlas_priors.json").read_text(encoding="utf-8"))
    rows = priors_doc.get("priors") if isinstance(priors_doc, dict) else priors_doc
    if not isinstance(rows, list) or not rows:
        raise ValueError("leontief_atlas_priors.json contains no prior rows")
    if not isinstance(priors_doc, dict) or priors_doc.get("checkpoint_seq") != expected_checkpoint:
        raise ValueError("Checkpoint mismatch in priors JSON")
    metadata = arrow_table.schema.metadata or {}
    if metadata.get(b"checkpoint_seq") != str(expected_checkpoint).encode():
        raise ValueError("Checkpoint mismatch in Arrow")
    snapshot = sbf_raw[16:48].hex()
    if (metadata.get(b"snapshot_sha256") != snapshot.encode()
            or priors_doc.get("snapshot_sha256") != snapshot):
        raise ValueError("Snapshot mismatch across Arrow/SBF/JSON")
    if canonical is not None and snapshot != expected_snapshot:
        raise ValueError("Snapshot mismatch with canonical export")
    if canonical is not None and (
        metadata.get(b"generation_id") != expected_generation_id.encode("ascii")
        or priors_doc.get("generation_id") != expected_generation_id
    ):
        raise ValueError("Generation mismatch across Arrow/JSON/canonical export")
    if canonical is not None:
        bound_token = metadata.get(b"canonical_generation_bound", b"").strip().lower()
        staged_export_sha256 = metadata.get(b"canonical_export_sha256", b"").decode(
            "ascii", "ignore"
        ).strip().lower()
        if bound_token != b"true":
            raise ValueError("Jetson Arrow is not bound to a canonical VM export")
        if staged_export_sha256 != str(canonical.get("canonical_export_sha256") or "").lower():
            raise ValueError(
                "canonical export SHA-256 mismatch between Jetson and VM; "
                "retry inside a stable generation window"
            )
    if canonical is not None and (
        "snapshot_sha256" not in arrow_table.column_names
        or "checkpoint_seq" not in arrow_table.column_names
    ):
        raise ValueError("Jetson Arrow is missing generation columns")
    if canonical is not None and any(
        str(value or "").strip().lower() != expected_snapshot
        for value in arrow_table.column("snapshot_sha256").to_pylist()
    ):
        raise ValueError("Generation mismatch in Arrow snapshot rows")
    if canonical is not None and any(
        value is None or isinstance(value, bool) or int(value) != expected_checkpoint
        for value in arrow_table.column("checkpoint_seq").to_pylist()
    ):
        raise ValueError("Generation mismatch in Arrow checkpoint rows")
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"Invalid Jetson prior row {index}")
        if canonical is not None and (
            str(row.get("snapshot_sha256") or "").strip().lower() != expected_snapshot
            or row.get("checkpoint_seq") != expected_checkpoint
            or str(row.get("generation_id") or "").strip() != expected_generation_id
        ):
            raise ValueError(f"Generation mismatch in priors JSON row {index}")
    if not (arrow_table.num_rows == sbf_rec_cnt == len(rows)):
        raise ValueError("Row count mismatch across Arrow/SBF/JSON")
    valid_rows = [r for r in rows if isinstance(r, dict) and _passes_five_guards(r)]
    if len(valid_rows) != len(rows):
        raise ValueError("Not all priors JSON rows passed the 5 stability guards")

    mrr_val = ((hyp.get("mrr_comparison") or {}).get("combined_8op"))
    if mrr_val is None and isinstance(hyp.get("baseline_comparison"), dict):
        baselines = hyp["baseline_comparison"].get("baselines") or {}
        if isinstance(baselines.get("combined_8op"), dict):
            mrr_val = baselines["combined_8op"].get("mrr")

    now_dt = datetime.now(timezone.utc)
    generation = int(now_dt.timestamp())
    return {
        "schema_version": (
            "pkg157-jetson-delivery-receipt-v2"
            if canonical is not None
            else "pkg85-jetson-delivery-receipt-v1"
        ),
        "canonical_generation_bound": canonical is not None,
        "canonical_export_sha256": (canonical or {}).get("canonical_export_sha256"),
        "snapshot_sha256": snapshot,
        "source_host": DEFAULT_JETSON_HOST,
        "checkpoint": expected_checkpoint,
        "checkpoint_seq": expected_checkpoint,
        "sbf_checkpoint_seq": int(sbf_cp_seq),
        "sbf_record_count": int(sbf_rec_cnt),
        "arrow_rows": int(arrow_table.num_rows),
        "valid_guard_rows": len(valid_rows),
        "generation": generation,
        "generation_id": (
            expected_generation_id
            if canonical is not None
            else f"gen-{expected_checkpoint}-{hashes['leontief_atlas_priors.arrow'][:12]}"
        ),
        "arrow_sha256": hashes["leontief_atlas_priors.arrow"],
        "sbf_sha256": hashes["leontief_atlas_priors.sbf"],
        "priors_json_sha256": hashes["leontief_atlas_priors.json"],
        "hypotheses_sha256": hashes["domain_gap_hypotheses.json"],
        "sizes_bytes": sizes,
        "node_count": int(hyp.get("node_count") or 0),
        "nnz": int(hyp.get("nnz") or 0),
        "all_8_operators_executed": bool(hyp.get("all_8_operators_executed")),
        "all_guards_passed": all_guards_ok,
        "domain_graph_nodes": int(priors_doc.get("domain_nodes_count") or len(valid_rows)),
        "mrr_combined_8op": mrr_val,
        "delivered_at_utc": now_dt.isoformat(),
    }



# ---------------------------------------------------------------------------
# PKG161 P1-6 (Astra-2): evidence lanes for the cross-node bridge.
# Observations, UCB1 assignments, REWARD events and closed-loop effect
# receipts are exported from the source IPC bus READ-ONLY (mode=ro,
# query_only=ON -- zero writes on the source, F-28), each lane digest-bound
# (SHA-256 over the canonical JSON row set) and generation-bound (the
# canonical Leontief generation identity travels with every lane file).
# Idempotency: the output file name is deterministic
# (evidence_<lane>_<digest16>.json); re-running with unchanged rows leaves
# the existing file byte-identical and reports UNCHANGED -- a changed row
# set produces a NEW additive file, never a rewrite or reset.
# ---------------------------------------------------------------------------
EVIDENCE_LANE_TABLES = {
    "observations": (
        "SELECT run_id, framework_id, target_slug, module_fn, defect_class,"
        " reward_class, observed_delta, source_sha256, observed_at_ms"
        " FROM ipc_framework_observations ORDER BY run_id"
    ),
    "assignments": (
        "SELECT generation_id, rank, target_key, is_exploration, channel"
        " FROM leontief_ucb1_assignment ORDER BY generation_id, rank"
    ),
    "rewards": (
        "SELECT event_id, run_id, event_kind, artifact_digest, payload_json"
        " FROM ipc_observation_events WHERE event_kind LIKE 'REWARD%'"
        " ORDER BY event_id"
    ),
    "effect_receipts": (
        "SELECT run_id, target, invariant_id, leontief_prior, ucb_arm,"
        " verifier_family, verdict, patched_control, next_decision,"
        " payload_sha256, recorded_at_ms, generation_id, snapshot_sha256,"
        " checkpoint_seq FROM ipc_closed_loop_receipts ORDER BY run_id"
    ),
}

CROSS_NODE_PROVENANCE_DDL = """CREATE TABLE IF NOT EXISTS cross_node_evidence_provenance (
    lane TEXT NOT NULL,
    run_id TEXT NOT NULL,
    generation_id TEXT NOT NULL,
    snapshot_sha256 TEXT NOT NULL,
    checkpoint_seq INTEGER NOT NULL,
    package_digest TEXT NOT NULL,
    row_sha256 TEXT NOT NULL,
    PRIMARY KEY(lane, run_id)
) STRICT"""


def _evidence_canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _generation_identity(generation: Mapping[str, Any]) -> dict[str, Any]:
    """Carry display generation, snapshot and checkpoint as separate fields."""
    if not isinstance(generation, Mapping):
        raise ValueError("generation binding must be a mapping")
    snapshot = str(generation.get("snapshot_sha256") or "").strip().lower()
    generation_id = str(generation.get("generation_id") or "").strip()
    raw_checkpoint = generation.get("checkpoint_seq")
    if (
        len(snapshot) != 64
        or any(ch not in "0123456789abcdef" for ch in snapshot)
        or not generation_id
        or isinstance(raw_checkpoint, bool)
    ):
        raise ValueError("generation binding requires generation_id, snapshot_sha256 and checkpoint_seq")
    try:
        checkpoint = int(raw_checkpoint)
    except (TypeError, ValueError) as exc:
        raise ValueError("generation checkpoint_seq must be a positive integer") from exc
    if checkpoint <= 0 or str(raw_checkpoint).strip() != str(checkpoint):
        raise ValueError("generation checkpoint_seq must be a positive integer")
    return {
        "generation_id": generation_id,
        "snapshot_sha256": snapshot,
        "checkpoint_seq": checkpoint,
    }


def _package_binding(package_digest: Any) -> str:
    """Validate an explicit package binding."""
    value = str(package_digest or "").strip()
    if not value or len(value) > 512 or any(ch.isspace() for ch in value):
        raise ValueError("package_digest binding must be a non-empty token")
    return value


def _lane_digest(
    generation_identity: Mapping[str, Any],
    generation_check: Mapping[str, Any],
    rows: list[dict[str, Any]],
    package_digest: str | None = None,
) -> str:
    """Recompute the additive lane digest."""
    identity_base = (
        str(generation_identity["generation_id"])
        + "|" + str(generation_identity["snapshot_sha256"])
        + "|" + str(int(generation_identity["checkpoint_seq"]))
    )
    material = identity_base + "|"
    if package_digest is not None:
        material += "package_digest=" + str(package_digest) + "|"
    if generation_check.get("status") != "UNBOUND":
        material += _evidence_canonical_json(generation_check) + "|"
    material += _evidence_canonical_json(rows)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def export_evidence_lanes(
    ipc_bus: Path,
    out_dir: Path,
    generation: Mapping[str, Any],
    *,
    source_generation: Mapping[str, Any] | None = None,
    package_digest: str | None = None,
) -> dict[str, Any]:
    """Export the four evidence lanes read-only, identity- and generation-bound.

    PKG161-FINALREVIEW (2):
    - Source generation check: the source bus's own newest
      leontief_ucb1_generation is compared with the passed canonical
      generation; a source without that table is marked honestly UNBOUND.
    - PKG163-CR snapshot identity: the comparison follows the canonical
      Rust CR4 reader (rust_controller/src/mission_filter/mod.rs): the bus
      generation binds via generation_id == the passed canonical
      snapshot_sha256 (case-insensitive) plus checkpoint_seq. The canonical
      PKG-148 CR3 schema has no snapshot_sha256 column and
      source_priors_sha256 carries the source priors export FILE hash --
      it is never the snapshot identity; ERROR/SKIPPED rows keep synthetic
      non-attributable generation ids and honestly mismatch.
    - Full identity in the content addressing AND the file name: the lane
      digest covers the canonical rows PLUS the complete generation identity
      (generation_id, snapshot_sha256, checkpoint_seq), and the deterministic
      file name carries lane + generation + digest.  Unchanged rows under a
      NEW generation therefore produce a NEW additive file -- the old
      evidence is never overwritten.
    - Consistent read snapshot: ALL lanes are read inside ONE deferred
      SQLite transaction, so no writer can interleave between lane queries.
    Honest MISSING: a lane whose table is absent on the source bus is
    reported MISSING, never as an empty measured set.
    """
    expected_identity = _generation_identity(generation)
    explicit_source_identity = (
        _generation_identity(source_generation) if source_generation is not None else None
    )
    if explicit_source_identity is not None and explicit_source_identity != expected_identity:
        raise ValueError("explicit source generation differs from the lane generation")
    bound_package = _package_binding(package_digest) if package_digest is not None else None
    if not Path(ipc_bus).is_file():
        return {
            "status": "MISSING_BUS",
            "bus_path": str(ipc_bus),
            "lanes": {},
        }
    out_dir.mkdir(parents=True, exist_ok=True)
    uri = "file:" + str(Path(ipc_bus).resolve()).replace(chr(92), "/").replace("?", "%3f") + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=5.0)
    lanes: dict[str, Any] = {}
    try:
        con.execute("PRAGMA busy_timeout=5000")
        con.execute("PRAGMA query_only=ON")
        con.row_factory = sqlite3.Row
        # ONE consistent read snapshot for every lane (WAL snapshot pinning).
        con.execute("BEGIN DEFERRED")
        tables = {
            r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        # --- source generation check / unbound marking ---
        source_generation_row: dict[str, Any] | None = None
        generation_schema_error: str | None = None
        if "leontief_ucb1_generation" in tables:
            generation_columns = {
                str(row[1])
                for row in con.execute("PRAGMA table_info(leontief_ucb1_generation)")
            }
            # PKG163-CR (canonical Rust CR4 reader contract,
            # rust_controller/src/mission_filter/mod.rs::
            # load_verified_leontief_ucb1_next_assignments, and the PKG-148
            # CR4 writer in research/quality_atlas/release_learning.py): the
            # bus generation identity binds via `generation_id` == the loaded
            # priors' `snapshot_sha256` (64-hex, case-insensitive) plus
            # `checkpoint_seq` -- NEVER via `source_priors_sha256`, which
            # carries the source priors export FILE hash (SUCCESS rows write
            # the envelope snapshot into generation_id; ERROR/SKIPPED rows
            # keep synthetic non-attributable `pkg148-cp<cp>-ws<seq>` ids and
            # honestly mismatch).  Legacy lane fixtures that carry an explicit
            # `snapshot_sha256` column keep the direct column read.
            snapshot_column = (
                "snapshot_sha256"
                if "snapshot_sha256" in generation_columns
                else "generation_id"
                if "generation_id" in generation_columns
                else None
            )
            required = {"generation_id", "checkpoint_seq", "write_seq"}
            if snapshot_column is None or not required.issubset(generation_columns):
                generation_schema_error = (
                    "leontief_ucb1_generation lacks generation_id/write_seq/"
                    "checkpoint_seq and no snapshot identity column"
                )
            else:
                gen_row = con.execute(
                    f"SELECT generation_id, {snapshot_column} AS snapshot_sha256, checkpoint_seq"
                    " FROM leontief_ucb1_generation ORDER BY write_seq DESC LIMIT 1"
                ).fetchone()
                if gen_row is not None:
                    source_generation_row = dict(gen_row)
        if generation_schema_error is not None:
            generation_check = {
                "status": "GENERATION_SCHEMA_MISMATCH",
                "reason": generation_schema_error,
            }
        elif source_generation_row is None:
            if explicit_source_identity is not None:
                generation_check = {
                    "status": "BOUND",
                    "source_generation": explicit_source_identity,
                    "binding": "explicit_source_generation",
                }
            else:
                generation_check = {
                    "status": "UNBOUND",
                    "reason": "source bus carries no leontief_ucb1_generation state;"
                              " the lane keeps only the passed canonical identity",
                }
        elif (
            # PKG163-CR: CR4 binding -- the source bus's snapshot identity
            # (explicit snapshot_sha256 column, else generation_id) must equal
            # the passed canonical snapshot_sha256 (case-insensitive) with the
            # same checkpoint_seq. The bus generation_id is NEVER compared to
            # the canonical export's display generation_id: on the bus it
            # plays the snapshot role (different identity domain).
            str(source_generation_row.get("snapshot_sha256") or "").strip().lower()
            != str(generation.get("snapshot_sha256") or "").strip().lower()
            or int(source_generation_row.get("checkpoint_seq") or 0) != int(generation.get("checkpoint_seq") or 0)
        ):
            generation_check = {
                "status": "GENERATION_MISMATCH",
                "reason": "the source bus's newest generation differs from the passed"
                          " canonical generation; lanes are exported as observed and marked",
                "source_generation": source_generation_row,
            }
        else:
            generation_check = {"status": "BOUND", "source_generation": source_generation_row}

        generation_identity = expected_identity
        gen_tag = (
            (generation_identity["snapshot_sha256"] or generation_identity["generation_id"] or "unbound")[:8]
        )
        receipt_columns = {
            str(row[1])
            for row in con.execute("PRAGMA table_info(ipc_closed_loop_receipts)")
        } if "ipc_closed_loop_receipts" in tables else set()
        receipt_bindings: dict[str, dict[str, Any]] = {}
        if "ipc_closed_loop_receipts" in tables:
            for receipt_row in con.execute(
                "SELECT run_id, generation_id, snapshot_sha256, checkpoint_seq"
                + (", package_digest" if "package_digest" in receipt_columns else "")
                + " FROM ipc_closed_loop_receipts"
            ):
                receipt_bindings[str(receipt_row[0])] = {
                    "generation_id": receipt_row[1],
                    "snapshot_sha256": receipt_row[2],
                    "checkpoint_seq": receipt_row[3],
                    **({"package_digest": receipt_row[4]} if "package_digest" in receipt_columns else {}),
                }

        if generation_check["status"] == "UNBOUND" and receipt_bindings:
            receipt_identities = {
                _evidence_canonical_json({
                    "generation_id": str(row.get("generation_id") or ""),
                    "snapshot_sha256": str(row.get("snapshot_sha256") or "").lower(),
                    "checkpoint_seq": int(row.get("checkpoint_seq") or 0),
                })
                for row in receipt_bindings.values()
            }
            if receipt_identities == {_evidence_canonical_json(generation_identity)}:
                generation_check = {
                    "status": "BOUND",
                    "source_generation": dict(generation_identity),
                    "binding": "receipt_rows",
                }

        for lane, query in EVIDENCE_LANE_TABLES.items():
            table = query.split(" FROM ", 1)[1].split(" ", 1)[0].strip()
            if table not in tables:
                lanes[lane] = {"status": "MISSING", "reason": f"{table} not present on the source bus"}
                continue
            if lane == "effect_receipts" and "package_digest" in receipt_columns:
                query = query.replace(
                    " checkpoint_seq FROM ipc_closed_loop_receipts",
                    " checkpoint_seq, package_digest FROM ipc_closed_loop_receipts",
                )
            rows = [dict(r) for r in con.execute(query)]
            if lane in ("observations", "rewards"):
                for row in rows:
                    binding = receipt_bindings.get(str(row.get("run_id") or ""))
                    if binding:
                        for key in ("generation_id", "snapshot_sha256", "checkpoint_seq", "package_digest"):
                            if key in binding and binding[key] is not None:
                                row[key] = binding[key]
            # Once a source generation exists (or its schema is malformed), the
            # complete generation_check is content-addressed too.  Otherwise a
            # BOUND -> GENERATION_MISMATCH transition with identical rows would
            # overwrite the prior lane under the same digest.  The absent-table
            # UNBOUND case retains the legacy identity+rows digest for additive
            # backwards compatibility; there is no source identity to bind yet.
            digest = _lane_digest(
                generation_identity, generation_check, rows, bound_package
            )
            payload = {
                "lane": lane,
                "generation": dict(generation_identity),
                "generation_check": dict(generation_check),
                "row_count": len(rows),
                "digest": digest,
                "rows": rows,
            }
            if bound_package is not None:
                payload["package_digest"] = bound_package
            fname = f"evidence_{lane}_{gen_tag}_{digest[:16]}.json"
            fpath = out_dir / fname
            body = json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n"
            if fpath.is_file() and fpath.read_text(encoding="utf-8") == body:
                lanes[lane] = {"status": "UNCHANGED", "file": fname, "digest": digest, "row_count": len(rows)}
            else:
                tmp = out_dir / f".{fname}.tmp.{os.getpid()}"
                tmp.write_text(body, encoding="utf-8")
                os.replace(tmp, fpath)
                lanes[lane] = {"status": "EXPORTED", "file": fname, "digest": digest, "row_count": len(rows)}
        con.execute("COMMIT")
    finally:
        con.close()
    return {
        "status": "EXPORTED_LANES",
        "bus_path": str(ipc_bus),
        "generation": {
            "generation_id": str(generation.get("generation_id") or ""),
            "snapshot_sha256": str(generation.get("snapshot_sha256") or ""),
            "checkpoint_seq": int(generation.get("checkpoint_seq") or 0),
        },
        "generation_check": generation_check,
        "lanes": lanes,
    }


class _LaneValidationError(ValueError):
    """A lane cannot be consumed without weakening its evidence contract."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def read_evidence_lane(
    lane_path: Path,
    generation: Mapping[str, Any],
    package_digest: str,
) -> dict[str, Any]:
    """Authenticate one lane; UNBOUND or mismatched input is not consumable."""
    expected = _generation_identity(generation)
    expected_package = _package_binding(package_digest)
    path = Path(lane_path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise _LaneValidationError("INVALID_LANE", f"lane JSON unreadable: {path}") from exc
    if not isinstance(payload, dict) or payload.get("lane") not in EVIDENCE_LANE_TABLES:
        raise _LaneValidationError("INVALID_LANE", f"unknown evidence lane: {path}")
    try:
        actual = _generation_identity(payload.get("generation") or {})
    except ValueError as exc:
        raise _LaneValidationError("GENERATION_MISSING", "lane generation is missing") from exc
    if actual != expected:
        raise _LaneValidationError(
            "GENERATION_MISMATCH",
            f"lane generation {actual} != expected {expected}",
        )
    if str(payload.get("package_digest") or "").strip() != expected_package:
        raise _LaneValidationError(
            "PACKAGE_MISMATCH", "lane package_digest is missing or differs from the reader binding"
        )
    check = payload.get("generation_check")
    if not isinstance(check, dict) or check.get("status") != "BOUND":
        raise _LaneValidationError(
            "GENERATION_MISSING", "lane has no BOUND source generation; UNBOUND evidence is not consumable"
        )
    rows = payload.get("rows")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise _LaneValidationError("INVALID_LANE", "lane rows must be a list of objects")
    if payload.get("row_count") != len(rows):
        raise _LaneValidationError("INVALID_LANE", "lane row_count does not match rows")
    digest = _lane_digest(actual, check, rows, expected_package)
    if str(payload.get("digest") or "") != digest:
        raise _LaneValidationError("INVALID_LANE", "lane digest mismatch")
    gen_tag = (actual["snapshot_sha256"] or actual["generation_id"] or "unbound")[:8]
    expected_name = f"evidence_{payload['lane']}_{gen_tag}_{digest[:16]}.json"
    if path.name != expected_name:
        raise _LaneValidationError("INVALID_LANE", "lane filename does not match its bound identity/digest")
    return payload


def _row_binding_status(
    row: Mapping[str, Any],
    lane: str,
    expected: Mapping[str, Any],
    package_digest: str,
) -> str | None:
    """Return None for an exactly bound row, otherwise a skip reason."""
    for key in ("generation_id", "snapshot_sha256", "checkpoint_seq"):
        value = row.get(key)
        if value is None or str(value).strip() == "":
            if lane in ("observations", "rewards", "effect_receipts"):
                return "GENERATION_MISSING"
            continue
        if key == "checkpoint_seq":
            try:
                matches = int(value) == int(expected[key]) and not isinstance(value, bool)
            except (TypeError, ValueError):
                matches = False
        elif key == "snapshot_sha256":
            matches = str(value).strip().lower() == str(expected[key]).lower()
        else:
            matches = str(value).strip() == str(expected[key])
        if not matches:
            return "GENERATION_MISMATCH"
    raw_package = row.get("package_digest")
    if raw_package is None or not str(raw_package).strip():
        return "PACKAGE_MISSING"
    elif str(raw_package).strip() != package_digest:
        return "PACKAGE_MISMATCH"
    return None


def _validate_observation_row(row: Mapping[str, Any]) -> None:
    required = (
        "run_id", "framework_id", "target_slug", "module_fn", "defect_class",
        "reward_class", "observed_delta", "source_sha256", "observed_at_ms",
    )
    if any(not str(row.get(key) or "").strip() for key in required[:6]):
        raise _LaneValidationError("INVALID_LANE", "observation identity fields are incomplete")
    if row.get("reward_class") not in {
        "CLASS2_COVERAGE", "CLASS3_REFUTED", "TIMEOUT", "ERROR", "UNPROVEN", "CALIBRATION_ONLY"
    }:
        raise _LaneValidationError("INVALID_LANE", "unknown observation reward_class")
    delta = row.get("observed_delta")
    if isinstance(delta, bool) or not isinstance(delta, (int, float)) or not math.isfinite(float(delta)) or float(delta) < 0:
        raise _LaneValidationError("INVALID_LANE", "invalid observed_delta")
    source_sha = str(row.get("source_sha256") or "")
    if len(source_sha) != 64 or any(ch not in "0123456789abcdefABCDEF" for ch in source_sha):
        raise _LaneValidationError("INVALID_LANE", "invalid observation source_sha256")
    try:
        observed_at = int(row.get("observed_at_ms") or 0)
    except (TypeError, ValueError) as exc:
        raise _LaneValidationError("INVALID_LANE", "invalid observed_at_ms") from exc
    if isinstance(row.get("observed_at_ms"), bool) or observed_at <= 0:
        raise _LaneValidationError("INVALID_LANE", "invalid observed_at_ms")


def _validate_receipt_row(row: Mapping[str, Any]) -> None:
    required = (
        "run_id", "target", "invariant_id", "ucb_arm", "verifier_family",
        "verdict", "patched_control", "next_decision", "payload_sha256",
    )
    if any(not str(row.get(key) or "").strip() for key in required):
        raise _LaneValidationError("INVALID_LANE", "receipt identity fields are incomplete")
    prior = row.get("leontief_prior")
    if isinstance(prior, bool) or not isinstance(prior, (int, float)) or not math.isfinite(float(prior)) or not 0 <= float(prior) <= 0.20:
        raise _LaneValidationError("INVALID_LANE", "invalid receipt leontief_prior")
    if row.get("patched_control") not in {"NOT_RUN", "ZERO_LOSS_PASS", "REPRODUCED_FP", "ERROR"}:
        raise _LaneValidationError("INVALID_LANE", "invalid receipt patched_control")
    payload_sha = str(row.get("payload_sha256") or "")
    if len(payload_sha) != 64 or any(ch not in "0123456789abcdefABCDEF" for ch in payload_sha):
        raise _LaneValidationError("INVALID_LANE", "invalid receipt payload_sha256")


def read_cross_node_bus(bus_path: Path, *, generation: Mapping[str, Any] | None = None, package_digest: str | None = None, run_ids: list[str] | None = None) -> dict[str, Any]:
    """Read both lanes from one RO snapshot with required provenance."""
    path = Path(bus_path)
    if not path.is_file():
        return {"status": "MISSING_BUS", "bus_path": str(path), "observations": [], "effect_receipts": []}
    expected = _generation_identity(generation) if generation is not None else None
    package = _package_binding(package_digest) if package_digest is not None else None
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0)
    try:
        con.execute("PRAGMA busy_timeout=5000")
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN DEFERRED")
        con.row_factory = sqlite3.Row
        tables = {str(row[0]) for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        provenance = {}
        if "cross_node_evidence_provenance" in tables:
            for row in con.execute("SELECT lane,run_id,generation_id,snapshot_sha256,checkpoint_seq,package_digest FROM cross_node_evidence_provenance"):
                provenance[(str(row[0]), str(row[1]))] = {"generation_id": row[2], "snapshot_sha256": row[3], "checkpoint_seq": row[4], "package_digest": row[5]}
        result: dict[str, Any] = {"status": "OK", "bus_path": str(path), "observations": [], "effect_receipts": [], "provenance_rows": len(provenance)}
        wanted = set(run_ids) if run_ids is not None else None
        for lane, table in (("observations", "ipc_framework_observations"), ("effect_receipts", "ipc_closed_loop_receipts")):
            if table not in tables:
                result.setdefault("missing_tables", []).append(table)
                continue
            for raw in con.execute(f"SELECT * FROM {table} ORDER BY run_id"):
                row = dict(raw)
                if wanted is not None and str(row.get("run_id")) not in wanted:
                    continue
                bound = provenance.get((lane, str(row.get("run_id"))))
                conflict = False
                for key in ("generation_id", "snapshot_sha256", "checkpoint_seq", "package_digest"):
                    if bound is None:
                        break
                    if row.get(key) not in (None, "") and str(row[key]) != str(bound[key]):
                        conflict = True
                        break
                    row[key] = bound[key]
                if conflict:
                    continue
                if expected is not None and _row_binding_status(row, lane, expected, package or str(row.get("package_digest") or "")) is not None:
                    continue
                if package is not None and str(row.get("package_digest") or "").strip() != package:
                    continue
                result[lane].append(row)
        result["observation_count"] = len(result["observations"])
        result["receipt_count"] = len(result["effect_receipts"])
        result["reader_effect"] = bool(expected is not None and package is not None and (result["observation_count"] or result["receipt_count"]))
        return result
    finally:
        try:
            con.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        con.close()


def discover_evidence_binding(ipc_bus: Path) -> dict[str, Any]:
    """Discover one immutable VM1 receipt identity read-only."""
    path = Path(ipc_bus)
    if not path.is_file():
        return {"status": "MISSING_BUS", "bus_path": str(path)}
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0)
    try:
        con.execute("PRAGMA query_only=ON")
        columns = {str(row[1]) for row in con.execute("PRAGMA table_info(ipc_closed_loop_receipts)")}
        required = {"run_id", "generation_id", "snapshot_sha256", "checkpoint_seq", "package_digest"}
        if not required.issubset(columns):
            return {"status": "UNBOUND", "reason": "receipt package/generation columns are absent"}
        rows = con.execute(
            "SELECT generation_id, snapshot_sha256, checkpoint_seq, package_digest, count(*)"
            " FROM ipc_closed_loop_receipts"
            " GROUP BY generation_id, snapshot_sha256, checkpoint_seq, package_digest"
        ).fetchall()
        if not rows:
            return {"status": "UNBOUND", "reason": "no receipt rows"}
        if len(rows) != 1:
            return {"status": "AMBIGUOUS", "reason": "multiple receipt generation/package bindings", "binding_count": len(rows)}
        generation = _generation_identity({
            "generation_id": rows[0][0], "snapshot_sha256": rows[0][1], "checkpoint_seq": rows[0][2],
        })
        package = _package_binding(rows[0][3])
        return {
            "status": "BOUND", "generation": generation,
            "package_digest": package, "row_count": int(rows[0][4]),
        }
    except (sqlite3.Error, ValueError, TypeError) as exc:
        return {"status": "UNBOUND", "error": f"{type(exc).__name__}: {exc}"}
    finally:
        con.close()


def import_evidence_lanes(lane_dir: Path, target_bus: Path, generation: Mapping[str, Any], package_digest: str, *, report_path: Path | None = None) -> dict[str, Any]:
    """Add validated VM1 rows; identical replay is ignored and conflict rolls back."""
    expected, package = _generation_identity(generation), _package_binding(package_digest)
    fail = lambda status, error=None, **extra: {"status": status, "error": error, "imported": 0, "duplicates": 0, "reader_effect": False, **extra}
    files = sorted(Path(lane_dir).glob("evidence_*.json")) if Path(lane_dir).is_dir() else []
    if not files:
        return fail("MISSING_LANES")
    accepted: dict[str, list[dict[str, Any]]] = {"observations": [], "effect_receipts": []}
    reports: dict[str, Any] = {}
    skipped: list[dict[str, str]] = []
    seen = 0
    for path in files:
        try:
            payload = read_evidence_lane(path, expected, package)
        except _LaneValidationError as exc:
            if exc.code in {"GENERATION_MISMATCH", "PACKAGE_MISMATCH", "GENERATION_MISSING", "PACKAGE_MISSING"}:
                skipped.append({"file": path.name, "status": exc.code})
                continue
            return fail(exc.code, str(exc))
        seen += 1
        lane = str(payload["lane"])
        if lane not in accepted:
            reports[lane] = {"status": "AUTHENTICATED_READ_ONLY", "row_count": len(payload["rows"])}
            continue
        kept, skipped_rows = [], 0
        for row in payload["rows"]:
            if _row_binding_status(row, lane, expected, package) is not None:
                skipped_rows += 1
                continue
            try:
                (_validate_observation_row if lane == "observations" else _validate_receipt_row)(row)
            except _LaneValidationError as exc:
                return fail(exc.code, str(exc))
            kept.append(row)
        accepted[lane].extend(kept)
        reports[lane] = {"status": "BOUND" if kept else "FILTERED", "row_count": len(payload["rows"]), "accepted_rows": len(kept), "skipped_rows": skipped_rows, "file": path.name}
    if not seen:
        codes = {item["status"] for item in skipped}
        status = "PACKAGE_MISMATCH_SKIPPED" if codes and codes <= {"PACKAGE_MISMATCH", "PACKAGE_MISSING"} else "GENERATION_MISSING" if "GENERATION_MISSING" in codes else "GENERATION_MISMATCH_SKIPPED" if skipped else "MISSING_LANES"
        return fail(status, skipped_files=skipped)
    if not accepted["observations"] and not accepted["effect_receipts"]:
        return fail("GENERATION_MISMATCH_SKIPPED", lanes=reports, skipped_files=skipped)
    bus = Path(target_bus)
    if not bus.is_file() or bus.is_symlink():
        return fail("MISSING_BUS")
    inserted = duplicates = 0
    run_ids: list[str] = []
    con = sqlite3.connect(str(bus), timeout=20.0, isolation_level=None)
    try:
        con.execute("PRAGMA busy_timeout=20000")
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("BEGIN IMMEDIATE")
        obs = ["run_id", "framework_id", "target_slug", "module_fn", "defect_class", "reward_class", "observed_delta", "source_sha256", "observed_at_ms"]
        rec = ["run_id", "target", "invariant_id", "leontief_prior", "ucb_arm", "verifier_family", "verdict", "patched_control", "next_decision", "payload_sha256", "recorded_at_ms", "generation_id", "snapshot_sha256", "checkpoint_seq"]
        target_columns = {table: {str(row[1]) for row in con.execute(f"PRAGMA table_info({table})")} for table in ("ipc_framework_observations", "ipc_closed_loop_receipts")}
        if not set(obs).issubset(target_columns["ipc_framework_observations"]) or not set(rec).issubset(target_columns["ipc_closed_loop_receipts"]):
            raise _LaneValidationError("TARGET_SCHEMA_MISSING", "target observation/receipt columns are missing")
        provenance_fields = ["generation_id", "snapshot_sha256", "checkpoint_seq", "package_digest"]
        native_obs = [key for key in provenance_fields if key in target_columns["ipc_framework_observations"]]
        if native_obs and len(native_obs) != len(provenance_fields):
            raise _LaneValidationError("TARGET_SCHEMA_MISSING", "partial native observation provenance is not representable")
        if native_obs:
            obs = obs + provenance_fields
        con.execute(CROSS_NODE_PROVENANCE_DDL)
        for lane, table, columns in (("observations", "ipc_framework_observations", obs), ("effect_receipts", "ipc_closed_loop_receipts", rec)):
            if table == "ipc_closed_loop_receipts" and "package_digest" in target_columns[table]:
                columns = columns + ["package_digest"]
            for row in accepted[lane]:
                before = con.total_changes
                values = [row.get(column) for column in columns]
                con.execute(f"INSERT OR IGNORE INTO {table} ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})", values)
                existing = con.execute(f"SELECT {','.join(columns)} FROM {table} WHERE run_id=?", (row["run_id"],)).fetchone()
                if existing is None:
                    raise _LaneValidationError("IMPORT_FAILED", "inserted row could not be read back")
                if list(existing) != values:
                    raise _LaneValidationError("REPLAY_CONFLICT", f"conflicting replay for run_id {row['run_id']}")
                core_changed = con.total_changes > before
                provenance_values = [
                    lane, str(row["run_id"]), str(row["generation_id"]),
                    str(row["snapshot_sha256"]), int(row["checkpoint_seq"]),
                    str(row["package_digest"]),
                    hashlib.sha256(_evidence_canonical_json(row).encode("utf-8")).hexdigest(),
                ]
                con.execute(
                    "INSERT OR IGNORE INTO cross_node_evidence_provenance "
                    "(lane,run_id,generation_id,snapshot_sha256,checkpoint_seq,package_digest,row_sha256)"
                    " VALUES (?,?,?,?,?,?,?)", provenance_values,
                )
                saved_provenance = con.execute(
                    "SELECT lane,run_id,generation_id,snapshot_sha256,checkpoint_seq,package_digest,row_sha256"
                    " FROM cross_node_evidence_provenance WHERE lane=? AND run_id=?",
                    (lane, str(row["run_id"])),
                ).fetchone()
                if saved_provenance is None or list(saved_provenance) != provenance_values:
                    raise _LaneValidationError(
                        "REPLAY_CONFLICT", f"provenance conflict for run_id {row['run_id']}"
                    )
                inserted += int(core_changed)
                duplicates += int(not core_changed)
                run_ids.append(str(row["run_id"]))
        con.execute("COMMIT")
    except _LaneValidationError as exc:
        try: con.execute("ROLLBACK")
        except sqlite3.Error: pass
        return fail(exc.code, str(exc))
    except (sqlite3.Error, OSError) as exc:
        try: con.execute("ROLLBACK")
        except sqlite3.Error: pass
        return fail("IMPORT_FAILED", f"{type(exc).__name__}: {exc}")
    finally:
        con.close()
    reader = read_cross_node_bus(bus, generation=expected, package_digest=package, run_ids=sorted(set(run_ids)))
    result = {"status": "IMPORTED" if inserted else "REPLAYED", "bus_path": str(bus), "generation": expected, "package_digest": package, "imported": inserted, "duplicates": duplicates, "lanes": reports, "skipped_files": skipped, "reader": reader, "reader_effect": bool(reader.get("reader_effect")), "provenance_storage": "cross_node_evidence_provenance", "E2": 0, "E3": 0, "full_loop_accepted": False}
    if report_path is not None:
        _write_json_atomic(Path(report_path), result)
    return result


def _write_json_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _rows_package_binding(rows: list[Mapping[str, Any]], fallback: Any = None) -> str:
    """Bind a prior export to its package set, including multi-package exports."""
    # Canonical VM exports may contain several target rows per package while
    # the Jetson compatibility JSON contains one aggregate row per package.
    # Target-row counts/names therefore are not package identity.  The common
    # immutable intersection is the set of Move package digests.
    digests = sorted({
        str(row.get("move_package_digest") or "").strip()
        for row in rows
        if str(row.get("move_package_digest") or "").strip()
    })
    if not digests:
        return _package_binding(fallback)
    if len(digests) == 1:
        return _package_binding(digests[0])
    return "manifest-sha256:" + hashlib.sha256(
        _evidence_canonical_json(digests).encode("utf-8")
    ).hexdigest()


def canonical_package_binding(canonical_export: Path) -> str:
    """Derive package provenance from canonical Arrow rows."""
    with Path(canonical_export).open("rb") as stream:
        table = ipc.open_file(stream).read_all()
    metadata = table.schema.metadata or {}
    fallback = metadata.get(b"package_digest", b"").decode("utf-8", "ignore")
    return _rows_package_binding(table.to_pylist(), fallback)


def _priors_document_rows(document: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    rows = document.get("priors") or document.get("top_hotspots") or []
    return [row for row in rows if isinstance(row, Mapping)] if isinstance(rows, list) else []


def _json_arrow_content_binding(document: Mapping[str, Any], json_path: Path, arrow_path: Path) -> dict[str, Any]:
    """Compare every canonical Arrow field with the planner's JSON rows."""
    result = {"verified": False, "json_sha256": sha256_file(json_path), "arrow_path": str(arrow_path)}
    try:
        with Path(arrow_path).open("rb") as stream:
            arrow_rows = ipc.open_file(stream).read_all().to_pylist()
        json_rows = _priors_document_rows(document)
        if len(json_rows) != len(arrow_rows) or not json_rows:
            result["error"] = "JSON/Arrow row count mismatch"
            return result
        for index, (json_row, arrow_row) in enumerate(zip(json_rows, arrow_rows)):
            for key, arrow_value in arrow_row.items():
                if key not in json_row:
                    result["error"] = f"JSON row {index} lacks Arrow field {key}"
                    return result
                json_value = json_row[key]
                if isinstance(arrow_value, float):
                    matches = (
                        isinstance(json_value, (int, float))
                        and not isinstance(json_value, bool)
                        and math.isfinite(float(json_value))
                        and math.isfinite(arrow_value)
                        and float(json_value) == arrow_value
                    )
                else:
                    matches = json_value == arrow_value
                if not matches:
                    result["error"] = f"JSON/Arrow content mismatch at row {index} field {key}"
                    return result
        result["verified"] = True
        result["arrow_sha256"] = sha256_file(arrow_path)
        return result
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        return result


def select_generation_bound_priors(*, canonical_export: Path, memory_dir: Path, ipc_dir: Path, package_digest: str | None = None) -> dict[str, Any]:
    """Select an exact canonical input; never overwrite a divergent base."""
    canonical = read_canonical_leontief_generation(canonical_export)
    derived = canonical_package_binding(canonical_export)
    package = _package_binding(package_digest) if package_digest is not None else derived
    if package != derived:
        return {"status": "PACKAGE_MISMATCH_SKIPPED", "expected_package_digest": derived, "actual_package_digest": package, "base_arrow_unchanged": True}
    memory_dir, ipc_dir = Path(memory_dir), Path(ipc_dir)
    candidates = ((memory_dir / "leontief_atlas_priors.json", "base_memory"), (ipc_dir / "leontief_atlas_priors.json", "base_ipc"), (ipc_dir / "jetson" / "leontief_atlas_priors.json", "jetson"))
    observations, seen, base_mismatch, content_mismatch = [], set(), False, False
    for path, source in candidates:
        if str(path) in seen:
            continue
        seen.add(str(path))
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            identity = _generation_identity(document)
            actual_package = _rows_package_binding(_priors_document_rows(document), document.get("package_digest"))
            exact = identity == {key: canonical[key] for key in ("generation_id", "snapshot_sha256", "checkpoint_seq")} and actual_package == package
            content = None
            if exact:
                arrow_path = path.parent / "leontief_atlas_priors.arrow"
                if source == "jetson":
                    receipt = json.loads((path.parent / "jetson_delivery_receipt.json").read_text(encoding="utf-8"))
                    content = _json_arrow_content_binding(document, path, arrow_path)
                    exact = bool(
                        receipt.get("canonical_generation_bound") is True
                        and str(receipt.get("generation_id") or "") == canonical["generation_id"]
                        and str(receipt.get("snapshot_sha256") or "").lower() == canonical["snapshot_sha256"]
                        and int(receipt.get("checkpoint_seq") or 0) == canonical["checkpoint_seq"]
                        and str(receipt.get("canonical_export_sha256") or "").lower() == canonical["canonical_export_sha256"].lower()
                        and str(receipt.get("arrow_sha256") or "").lower() == sha256_file(arrow_path)
                        and str(receipt.get("priors_json_sha256") or "").lower() == sha256_file(path)
                        and content["verified"]
                    )
                else:
                    # A base JSON is eligible only with its own Arrow whose
                    # bytes are exactly the canonical export.  Never fall
                    # back to a same-labelled sibling or to metadata alone.
                    if not arrow_path.is_file():
                        content = {"verified": False, "canonical_arrow_bound": False, "error": "base canonical Arrow is missing"}
                        exact = False
                    elif sha256_file(arrow_path).lower() != str(canonical["canonical_export_sha256"]).lower():
                        content = {"verified": False, "canonical_arrow_bound": False, "error": "base Arrow hash differs from canonical_export", "arrow_sha256": sha256_file(arrow_path)}
                        exact = False
                    else:
                        content = _json_arrow_content_binding(document, path, arrow_path)
                        content["canonical_arrow_bound"] = True
                        exact = content["verified"]
                content_mismatch = content_mismatch or not exact
            observations.append({"path": str(path), "source": source, "generation": identity, "package_digest": actual_package, "exact": exact, "content_binding": content})
            base_mismatch = base_mismatch or (source.startswith("base_") and not exact)
            if exact:
                dual = memory_dir / "dual_graph_state.json"
                if not dual.is_file():
                    return {"status": "SKIPPED_LIVE_INPUTS_MISSING", "reason": "dual_graph_state.json is missing", "canonical_generation": canonical, "package_digest": package, "priors_path": str(path), "dual_graph_state_path": str(dual), "base_arrow_unchanged": True}
                return {"status": "BOUND", "canonical_generation": canonical, "package_digest": package, "priors_path": path, "dual_graph_state_path": dual, "source": source, "base_generation_mismatch": base_mismatch, "candidates": observations, "base_arrow_unchanged": True}
        except (OSError, UnicodeError, ValueError, TypeError, json.JSONDecodeError) as exc:
            observations.append({"path": str(path), "source": source, "status": "INVALID", "error": str(exc)})
            base_mismatch = base_mismatch or source.startswith("base_")
    return {"status": "CONTENT_MISMATCH_SKIPPED" if content_mismatch else "GENERATION_MISMATCH_SKIPPED", "canonical_generation": canonical, "package_digest": package, "candidates": observations, "base_generation_mismatch": base_mismatch, "blended_rows": 0, "base_arrow_unchanged": True}


def run_generation_bound_ucb_effect(*, ipc_dir: Path, memory_dir: Path, canonical_export: Path, package_digest: str | None = None, evidence_dir: Path | None = None, evidence_generation: Mapping[str, Any] | None = None, evidence_package_digest: str | None = None, target_bus: Path | None = None, reader_id: str = "cross-node-reader", steps: int | None = None) -> dict[str, Any]:
    """Run writer -> independent reader -> measured effect on isolated inputs."""
    try:
        ipc_dir, memory_dir, bus = validate_cross_node_canary_layout(
            ipc_dir=ipc_dir, memory_dir=memory_dir, target_bus=target_bus,
            canonical_export=canonical_export, evidence_dir=evidence_dir,
        )
        bounded_steps = validate_cross_node_steps(steps)
    except (TypeError, ValueError) as exc:
        return {"status": "CANARY_PATH_REJECTED" if "steps" not in str(exc) else "INVALID_STEPS", "error": str(exc), "exit_code": 2, "E2": 0, "E3": 0, "full_loop_accepted": False}
    try:
        selection = select_generation_bound_priors(canonical_export=Path(canonical_export), memory_dir=memory_dir, ipc_dir=ipc_dir, package_digest=package_digest)
    except Exception as exc:
        return {"status": "GENERATION_MISSING", "error": f"{type(exc).__name__}: {exc}", "exit_code": 2, "E2": 0, "E3": 0}
    if selection.get("status") != "BOUND":
        selection.setdefault("exit_code", 2)
        selection.setdefault("E2", 0)
        selection.setdefault("E3", 0)
        return selection
    canonical = selection["canonical_generation"]
    imported = None
    if evidence_dir is not None:
        if evidence_package_digest is None:
            return {"status": "PACKAGE_MISSING", "error": "evidence_package_digest is required", "exit_code": 2, "E2": 0, "E3": 0}
        imported = import_evidence_lanes(Path(evidence_dir), bus, evidence_generation or canonical, evidence_package_digest, report_path=ipc_dir / "cross_node_evidence_import.json")
        if imported.get("status") not in {"IMPORTED", "REPLAYED"}:
            imported.setdefault("exit_code", 2)
            return imported
        if not imported.get("reader_effect"):
            imported.update(status="READER_EFFECT_MISSING", exit_code=2)
            return imported
    try:
        from research.quality_atlas.release_learning import load_verified_leontief_ucb1_next_assignments_from_bus, plan_next_audit_assignments
        kwargs = {"repo_root": REPO_ROOT, "priors_path": selection["priors_path"], "dual_graph_state_path": selection["dual_graph_state_path"], "bus_path": bus, "reward_policy": "zero", "provenance": {"package_digest": str(selection["package_digest"]), "generation_id": str(canonical["generation_id"]), "checkpoint_seq": str(canonical["checkpoint_seq"])}}
        kwargs["steps"] = bounded_steps
        writer = plan_next_audit_assignments(**kwargs)
        ucb_reader = load_verified_leontief_ucb1_next_assignments_from_bus(bus, expected_generation={"snapshot_sha256": canonical["snapshot_sha256"], "checkpoint_seq": canonical["checkpoint_seq"]})
    except Exception as exc:
        return {"status": "ERROR", "error": f"{type(exc).__name__}: {exc}", "selection": selection, "evidence_import": imported, "exit_code": 2, "E2": 0, "E3": 0, "full_loop_accepted": False}
    evidence_reader = (imported or {}).get("reader")
    effect = {"observations_read": int((evidence_reader or {}).get("observation_count") or 0), "receipts_read": int((evidence_reader or {}).get("receipt_count") or 0), "assignments_read": len((ucb_reader or {}).get("assignments") or []), "reader_receipts_read": len((ucb_reader or {}).get("receipts") or [])}
    evidence_ok = imported is None or (effect["observations_read"] > 0 and effect["receipts_read"] > 0)
    reader_ok = bool(ucb_reader and effect["assignments_read"] > 0 and effect["reader_receipts_read"] > 0 and evidence_ok)
    result = {"status": "READER_EFFECT_OK" if reader_ok else "READER_EFFECT_MISSING", "reader_id": reader_id, "generation": canonical, "package_digest": selection["package_digest"], "checkpoint_seq": canonical["checkpoint_seq"], "selection": selection, "evidence_import": imported, "writer": {"status": writer.get("status"), "bus": writer.get("bus"), "generation": (writer.get("inputs") or {}).get("generation"), "receipts": writer.get("receipts"), "leontief_effect": writer.get("leontief_effect")}, "reader": {"ucb": ucb_reader, "evidence": evidence_reader}, "effect": effect, "reader_effect": reader_ok, "base_arrow_unchanged": True, "E2": 0, "E3": 0, "full_loop_accepted": False, "production_claim": False, "exit_code": 0 if reader_ok else 2}
    _write_json_atomic(ipc_dir / "cross_node_reader_effect.json", result)
    return result


def write_receipt_atomically(stage_dir: Path, receipt: dict[str, Any]) -> Path:
    dest = stage_dir / "jetson_delivery_receipt.json"
    tmp = stage_dir / f".jetson_delivery_receipt.json.tmp.{os.getpid()}"
    tmp.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, dest)
    return dest


def pull_from_jetson(
    stage_dir: Path,
    *,
    jetson_host: str = DEFAULT_JETSON_HOST,
    remote_dir: str = DEFAULT_JETSON_IPC_DIR,
) -> None:
    safe_host = _resolve_allowed_jetson_host(jetson_host)
    if remote_dir != DEFAULT_JETSON_IPC_DIR:
        raise ValueError(f"Unsupported remote_dir: {remote_dir}")
    stage_dir.mkdir(parents=True, exist_ok=True)
    # Reject a timer generation change during the four separate transfers.
    before = _read_jetson_hashes(safe_host)
    for fname in ARTIFACT_FILES:
        remote_spec = f"{safe_host}:{DEFAULT_JETSON_IPC_DIR}/{fname}"
        local_tmp = stage_dir / f".{fname}.tmp.{os.getpid()}"
        local_dest = stage_dir / fname
        cmd = [
            "scp",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=15",
            "--",
            remote_spec,
            str(local_tmp),
        ]
        subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
        os.replace(local_tmp, local_dest)
    after = _read_jetson_hashes(safe_host)
    local = {name: sha256_file(stage_dir / name) for name in ARTIFACT_FILES}
    if before != after or local != after:
        raise ValueError("Jetson generation changed during pull; no delivery authorized")


def _read_jetson_hashes(host: str) -> dict[str, str]:
    safe_host = _resolve_allowed_jetson_host(host)
    command = "sha256sum " + " ".join(f"{DEFAULT_JETSON_IPC_DIR}/{name}" for name in ARTIFACT_FILES)
    proc = subprocess.run(
        ["ssh", "-n", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "--", safe_host, command],
        check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30,
    )
    hashes = {}
    for line in proc.stdout.splitlines():
        fields = line.split()
        if len(fields) == 2 and len(fields[0]) == 64:
            hashes[os.path.basename(fields[1])] = fields[0]
    if set(hashes) != set(ARTIFACT_FILES):
        raise ValueError("Incomplete Jetson source hash manifest")
    return hashes


def build_atomic_bundle_tar(
    stage_dir: Path,
    tar_path: Path,
    canonical_export: Path | None = None,
) -> None:
    with tarfile.open(tar_path, "w:gz") as tf:
        for fname in (*ARTIFACT_FILES, "jetson_delivery_receipt.json"):
            fpath = stage_dir / fname
            tf.add(fpath, arcname=fname)
        if canonical_export is not None:
            # Keep the immutable VM generation anchor separate from the live base.
            tf.add(canonical_export, arcname=CANONICAL_ARTIFACT_FILE)
        # PKG161 P1-6: the digest- and generation-bound evidence lanes travel
        # in the SAME atomic bundle (additive, deterministic file names).
        for evidence_file in sorted(stage_dir.glob("evidence_*.json")):
            tf.add(evidence_file, arcname=evidence_file.name)


def _remote_install_script() -> str:
    return (
        "set -e; "
        "ENV_FILE=/srv/shadow/prod/shadow-env; "
        "if [ -f \"$ENV_FILE\" ]; then set -a; . \"$ENV_FILE\"; set +a; fi; "
        "IPC_ROOT=\"${SHADOW_IPC_DIR:-/srv/shadow/prod/ipc}\"; IPC_ROOT=\"${IPC_ROOT%/}\"; "
        "case \"$IPC_ROOT\" in /srv/shadow/prod/ipc|/dev/shm/shadow_ipc) ;; *) echo \"Unsupported SHADOW_IPC_DIR=$IPC_ROOT\" >&2; exit 2 ;; esac; "
        "TMPD=\"$IPC_ROOT/.jetson_stage_$$\"; "
        "HIST=/srv/shadow/prod/ipc/jetson_backup_$(date -u +%Y%m%dT%H%M%SZ)_$$; "
        "rm -rf \"$TMPD\" && mkdir -p \"$TMPD\" \"$HIST/ipc\" \"$HIST/memory\" \"$IPC_ROOT/jetson\" /srv/shadow/prod/data/memory/jetson_latest; "
        "tar -xzf /tmp/pkg85_jetson_bundle.tgz -C \"$TMPD\"; "
        "rm -f /tmp/pkg85_jetson_bundle.tgz; "
        "chmod 644 \"$TMPD\"/*; "
        "for base in leontief_atlas_priors.arrow leontief_atlas_priors.sbf leontief_atlas_priors.json domain_gap_hypotheses.json jetson_delivery_receipt.json; do "
        "  f=\"$TMPD/$base\"; "
        "  base=$(basename \"$f\"); "
        "  if [ -f \"$IPC_ROOT/jetson/$base\" ]; then cp -a \"$IPC_ROOT/jetson/$base\" \"$HIST/ipc/$base\"; fi; "
        "  if [ -f \"/srv/shadow/prod/data/memory/jetson_latest/$base\" ]; then cp -a \"/srv/shadow/prod/data/memory/jetson_latest/$base\" \"$HIST/memory/$base\"; fi; "
        "  cp -f \"$f\" \"/srv/shadow/prod/data/memory/jetson_latest/.${base}.tmp.$$\"; "
        "  mv -f \"/srv/shadow/prod/data/memory/jetson_latest/.${base}.tmp.$$\" \"/srv/shadow/prod/data/memory/jetson_latest/${base}\"; "
        "  mv -f \"$f\" \"$IPC_ROOT/jetson/.${base}.tmp.$$\"; "
        "  mv -f \"$IPC_ROOT/jetson/.${base}.tmp.$$\" \"$IPC_ROOT/jetson/${base}\"; "
        "done; "
        "if [ -f \"$TMPD/canonical_vm_leontief_atlas_priors.arrow\" ]; then "
        "  base=canonical_vm_leontief_atlas_priors.arrow; f=\"$TMPD/$base\"; "
        "  if [ -f \"$IPC_ROOT/jetson/$base\" ]; then cp -a \"$IPC_ROOT/jetson/$base\" \"$HIST/ipc/$base\"; fi; "
        "  if [ -f \"/srv/shadow/prod/data/memory/jetson_latest/$base\" ]; then cp -a \"/srv/shadow/prod/data/memory/jetson_latest/$base\" \"$HIST/memory/$base\"; fi; "
        "  cp -f \"$f\" \"/srv/shadow/prod/data/memory/jetson_latest/.${base}.tmp.$$\"; "
        "  mv -f \"/srv/shadow/prod/data/memory/jetson_latest/.${base}.tmp.$$\" \"/srv/shadow/prod/data/memory/jetson_latest/${base}\"; "
        "  mv -f \"$f\" \"$IPC_ROOT/jetson/.${base}.tmp.$$\"; "
        "  mv -f \"$IPC_ROOT/jetson/.${base}.tmp.$$\" \"$IPC_ROOT/jetson/${base}\"; "
        "fi; "
        "for evf in \"$TMPD\"/evidence_*.json; do "
        "  if [ -f \"$evf\" ]; then evbase=$(basename \"$evf\"); "
        "  if [ -f \"$IPC_ROOT/jetson/$evbase\" ]; then cp -a \"$IPC_ROOT/jetson/$evbase\" \"$HIST/ipc/$evbase\"; fi; "
        "  cp -f \"$evf\" \"$IPC_ROOT/jetson/.${evbase}.tmp.$$\"; "
        "  mv -f \"$IPC_ROOT/jetson/.${evbase}.tmp.$$\" \"$IPC_ROOT/jetson/$evbase\"; "
        "  sha256sum \"$IPC_ROOT/jetson/$evbase\"; fi; "
        "done; "
        "rm -rf \"$TMPD\"; "
        "echo JETSON_BACKUP=$HIST; "
        "if [ -f \"$IPC_ROOT/jetson/canonical_vm_leontief_atlas_priors.arrow\" ]; then sha256sum \"$IPC_ROOT/jetson/canonical_vm_leontief_atlas_priors.arrow\"; fi; "
        "sha256sum \"$IPC_ROOT/jetson/leontief_atlas_priors.arrow\" \"$IPC_ROOT/jetson/leontief_atlas_priors.sbf\" \"$IPC_ROOT/jetson/leontief_atlas_priors.json\" \"$IPC_ROOT/jetson/domain_gap_hypotheses.json\" \"$IPC_ROOT/jetson/jetson_delivery_receipt.json\""
    )


def _azure_ssh_options(ssh_key: str | None) -> list[str]:
    if ssh_key is None:
        return []
    key_path = Path(ssh_key).expanduser()
    if not key_path.is_file():
        raise ValueError(f"Azure SSH key is not a regular file: {key_path}")
    return ["-i", str(key_path)]


def deliver_to_azure(
    tar_path: Path,
    expected_hashes: dict[str, str],
    host: str = DEFAULT_AZURE_HOST,
    *,
    ssh_key: str | None = None,
    connect_timeout_s: int = 15,
) -> dict[str, Any]:
    if not 1 <= connect_timeout_s <= 300:
        raise ValueError("connect_timeout_s must be between 1 and 300 seconds")
    safe_host = _resolve_allowed_azure_host(host)
    if safe_host == "both":
        primary = deliver_to_azure(
            tar_path, expected_hashes, host=DEFAULT_AZURE_HOST, ssh_key=ssh_key,
            connect_timeout_s=connect_timeout_s,
        )
        heavy = deliver_to_azure(
            tar_path, expected_hashes, host=DEFAULT_AZURE_HEAVY_HOST, ssh_key=ssh_key,
            connect_timeout_s=connect_timeout_s,
        )
        return {
            "node": "azure_dual",
            "targets": [primary, heavy],
            "sha256_verified": True,
        }
    ssh_options = _azure_ssh_options(ssh_key)
    subprocess.run(
        ["scp", *ssh_options, "-o", "BatchMode=yes", "-o", f"ConnectTimeout={connect_timeout_s}", "--", str(tar_path), f"{safe_host}:/tmp/pkg85_jetson_bundle.tgz"],
        check=True,
        stdin=subprocess.DEVNULL,
    )
    proc = subprocess.run(
        ["ssh", *ssh_options, "-n", "-o", "BatchMode=yes", "-o", f"ConnectTimeout={connect_timeout_s}", "--", safe_host, _remote_install_script()],
        check=True,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    return _verify_remote_sha_output("azure", safe_host, proc.stdout, expected_hashes)


def deliver_to_gcp(
    tar_path: Path,
    expected_hashes: dict[str, str],
    *,
    instance: str = DEFAULT_GCP_INSTANCE,
    zone: str | None = None,
    project: str | None = None,
    account: str = DEFAULT_GCP_ACCOUNT,
) -> dict[str, Any]:
    safe_instance = _resolve_allowed_gcp_instance(instance)
    if safe_instance == "both":
        if zone is not None or project is not None:
            raise ValueError("Dual GCP delivery uses canonical per-host projects and zones")
        res_node1 = deliver_to_gcp(
            tar_path, expected_hashes, instance=DEFAULT_GCP_INSTANCE, account=account
        )
        res_node2 = deliver_to_gcp(
            tar_path, expected_hashes, instance="shadow-spot-recovery", account=account
        )
        return {
            "node": "gcp_dual",
            "node1": res_node1,
            "node2": res_node2,
            "sha256_verified": True,
        }
    eff_project, eff_zone = GCP_TARGETS[safe_instance]
    if project not in (None, eff_project) or zone not in (None, eff_zone):
        raise ValueError("GCP target/project/zone mismatch")
    common_flags = [
        f"--account={account}", f"--project={eff_project}",
        f"--billing-project={eff_project}", f"--zone={eff_zone}",
        "--tunnel-through-iap", "--quiet",
    ]
    gcloud_exe = shutil.which("gcloud") or shutil.which("gcloud.cmd") or "gcloud"
    subprocess.run(
        [gcloud_exe, "compute", "scp", str(tar_path), f"{safe_instance}:/tmp/pkg85_jetson_bundle.tgz", *common_flags],
        check=True,
        stdin=subprocess.DEVNULL,
    )
    proc = subprocess.run(
        [gcloud_exe, "compute", "ssh", safe_instance, *common_flags, f"--command={_remote_install_script()}"],
        check=True,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    return _verify_remote_sha_output("gcp", safe_instance, proc.stdout, expected_hashes)


def _verify_remote_sha_output(
    node_key: str,
    target_name: str,
    stdout_text: str,
    expected_hashes: dict[str, str],
) -> dict[str, Any]:
    observed: dict[str, str] = {}
    for line in stdout_text.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and len(parts[0]) == 64:
            observed[os.path.basename(parts[1])] = parts[0]
    mismatches = [
        f"{k}: expected={v} got={observed.get(k)}"
        for k, v in expected_hashes.items()
        if observed.get(k) != v
    ]
    if mismatches:
        raise RuntimeError(f"{node_key} SHA-256 verification failed: {mismatches}")
    return {
        "node": node_key,
        "target": target_name,
        "sha256_verified": True,
        "observed_sha256": observed,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Atomic Jetson->Azure/GCP Leontief & Domain-Gap cross-node sync")
    parser.add_argument("--checkpoint", type=int, default=None)
    parser.add_argument(
        "--canonical-export",
        default=os.environ.get("SHADOW_LEONTIEF_CANONICAL_EXPORT", "").strip(),
        help="Canonical VM leontief_atlas_priors.arrow required for delivery authorization",
    )
    parser.add_argument("--jetson-host", default=DEFAULT_JETSON_HOST)
    parser.add_argument("--azure-host", default="both")
    parser.add_argument("--azure-ssh-key", default=os.environ.get("SHADOW_AZURE_SSH_KEY") or None)
    parser.add_argument(
        "--ssh-connect-timeout",
        type=int,
        default=int(os.environ.get("SHADOW_AZURE_SSH_CONNECT_TIMEOUT", "15")),
    )
    parser.add_argument("--gcp-instance", default=DEFAULT_GCP_INSTANCE)
    parser.add_argument("--skip-azure", action="store_true")
    parser.add_argument("--skip-gcp", action="store_true")
    parser.add_argument("--include-historical-gcp", action="store_true")
    parser.add_argument(
        "--receipt-out",
        default=str(DEFAULT_RECEIPT_OUT),
    )
    parser.add_argument(
        "--evidence-bus",
        default="",
        help="PKG161 P1-6: source IPC bus (shadow_ipc_bus.sqlite3) to export the"
             " four evidence lanes (observations/assignments/rewards/effect-"
             "receipts) read-only, digest- and generation-bound, idempotent",
    )
    parser.add_argument(
        "--evidence-generation",
        default=os.environ.get("SHADOW_CROSS_NODE_EVIDENCE_GENERATION", ""),
        help="Optional JSON generation binding for the source evidence bus; "
             "otherwise one unambiguous receipt identity is discovered read-only",
    )
    parser.add_argument(
        "--evidence-package-digest",
        default=os.environ.get("SHADOW_CROSS_NODE_EVIDENCE_PACKAGE_DIGEST", ""),
        help="Explicit package binding for evidence lanes (required for a bound reader)",
    )
    args = parser.parse_args(argv)
    if not args.canonical_export:
        parser.error(
            "--canonical-export (or SHADOW_LEONTIEF_CANONICAL_EXPORT) is required; "
            "unbound Jetson artifacts are not deliverable"
        )

    jetson_host = _resolve_allowed_jetson_host(str(args.jetson_host))
    azure_host = _resolve_allowed_azure_host(str(args.azure_host))
    gcp_instance = _resolve_allowed_gcp_instance(str(args.gcp_instance))
    out_path = _resolve_allowed_receipt_out(str(args.receipt_out) if args.receipt_out is not None else None)
    canonical_generation = read_canonical_leontief_generation(args.canonical_export)

    with tempfile.TemporaryDirectory(prefix="pkg85_jetson_") as tmp_str:
        stage_dir = Path(tmp_str)
        pull_from_jetson(stage_dir, jetson_host=jetson_host)
        canonical_after_pull = read_canonical_leontief_generation(args.canonical_export)
        if canonical_after_pull != canonical_generation:
            raise ValueError(
                "canonical export changed during Jetson pull; "
                "delivery aborted without accepting an older generation"
            )
        canonical_generation = canonical_after_pull
        receipt = validate_staged_jetson_artifacts(
            stage_dir,
            expected_checkpoint=args.checkpoint,
            canonical_generation=canonical_generation,
        )
        # PKG161 P1-6: export the evidence lanes from the source bus (read-
        # only) into the SAME atomic bundle; lane digests join the verified
        # remote hash manifest and the delivery receipt.
        evidence_lanes: dict[str, Any] = {}
        if args.evidence_bus:
            evidence_bus_path = Path(args.evidence_bus)
            discovered = discover_evidence_binding(evidence_bus_path)
            evidence_generation = canonical_generation
            if args.evidence_generation:
                evidence_generation = json.loads(args.evidence_generation)
                # Validate before any delivery or local compatibility write.
                _generation_identity(evidence_generation)
            elif discovered.get("status") == "BOUND":
                evidence_generation = discovered["generation"]
            elif discovered.get("status") == "AMBIGUOUS":
                raise ValueError("evidence bus has ambiguous generation/package binding")
            evidence_package = str(args.evidence_package_digest or "").strip() or (
                str(discovered.get("package_digest") or "").strip()
                if discovered.get("status") == "BOUND" else ""
            )
            # With no discoverable receipt identity, preserve the legacy
            # exporter's honest UNBOUND result; the new reader will reject it
            # instead of silently treating it as live evidence.
            evidence_lanes = export_evidence_lanes(
                evidence_bus_path,
                stage_dir,
                evidence_generation,
                source_generation=(
                    evidence_generation if args.evidence_generation else None
                ),
                package_digest=evidence_package or None,
            )
            evidence_lanes["source_binding_discovery"] = discovered
            evidence_lanes["evidence_generation"] = evidence_generation
            evidence_lanes["evidence_package_digest"] = evidence_package or None
            receipt["evidence_lanes"] = evidence_lanes
        receipt_path = write_receipt_atomically(stage_dir, receipt)
        tar_path = stage_dir / "pkg85_jetson_bundle.tgz"
        build_atomic_bundle_tar(stage_dir, tar_path, Path(args.canonical_export))

        local_mem_dir = REPO_ROOT / "data" / "memory"
        local_mem_dir.mkdir(parents=True, exist_ok=True)
        for fname in ARTIFACT_FILES:
            shutil.copy2(stage_dir / fname, local_mem_dir / fname)

        expected_hashes = {
            "leontief_atlas_priors.arrow": receipt["arrow_sha256"],
            "leontief_atlas_priors.sbf": receipt["sbf_sha256"],
            "leontief_atlas_priors.json": receipt["priors_json_sha256"],
            "domain_gap_hypotheses.json": receipt["hypotheses_sha256"],
            "jetson_delivery_receipt.json": sha256_file(receipt_path),
            CANONICAL_ARTIFACT_FILE: canonical_generation["canonical_export_sha256"],
        }
        for lane_info in (evidence_lanes.get("lanes") or {}).values():
            lane_file = lane_info.get("file")
            if lane_file and (stage_dir / str(lane_file)).is_file():
                expected_hashes[str(lane_file)] = sha256_file(stage_dir / str(lane_file))

        deliveries: dict[str, Any] = {}
        if not args.skip_azure:
            deliveries["azure"] = deliver_to_azure(
                tar_path, expected_hashes, host=azure_host, ssh_key=args.azure_ssh_key,
                connect_timeout_s=args.ssh_connect_timeout,
            )
        if args.include_historical_gcp and not args.skip_gcp:
            deliveries["gcp"] = deliver_to_gcp(tar_path, expected_hashes, instance=gcp_instance)

        full_report = {
            "package": "PKG-85",
            "receipt": receipt,
            "deliveries": deliveries,
        }
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_tmp = out_path.with_name(f".{out_path.name}.tmp.{os.getpid()}")
        out_tmp.write_text(json.dumps(full_report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(out_tmp, out_path)
        print(json.dumps(full_report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
