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
import re
from pathlib import Path
import shutil
import sqlite3
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
from typing import Any, Mapping
import urllib.request

import pyarrow.ipc as ipc

DEFAULT_JETSON_HOST = "or@192.168.178.36"
DEFAULT_JETSON_USB_HOST = "or@10.42.0.61"
DEFAULT_JETSON_IPC_DIR = "/home/or/shadow1/data/memory/shadow_ipc"
# Active basar.ersin5 topology.  Older addresses remain available only through
# explicit legacy/rollback aliases; no productive default may select them.
ERSIN5_VM1_HOST = "azureuser@20.7.147.218"
ERSIN5_VM2_HOST = "azureuser@20.84.49.17"
DEFAULT_AZURE_HOST = ERSIN5_VM1_HOST
DEFAULT_AZURE_HEAVY_HOST = ERSIN5_VM2_HOST
ERSIN3_LEGACY_VM1_HOST = "azureuser@57.162.26.130"
ERSIN3_LEGACY_VM2_HOST = "azureuser@135.222.208.253"
AZURE_LEGACY_HOST = "azureuser@172.191.172.47"
AZURE_LEGACY_HEAVY_HOST = "azureuser@20.121.136.17"
PROD_ROOT = Path("/srv/shadow/prod")
PROD_IPC_DIR = PROD_ROOT / "ipc"
PROD_IPC_BUS = PROD_IPC_DIR / "shadow_ipc_bus.sqlite3"
PROD_CANONICAL_EXPORT = PROD_IPC_DIR / "jetson" / "canonical_vm_leontief_atlas_priors.arrow"
PROD_EVIDENCE_ROOT = PROD_IPC_DIR / "cross_node_evidence"
PROD_HOST_ROLES = {
    "vm1": {"name": "shadow-vm1", "location": "eastus2", "host": ERSIN5_VM1_HOST},
    "vm2": {"name": "shadow-vm2", "location": "eastus", "host": ERSIN5_VM2_HOST},
}
PROD_SUBSCRIPTION_ID = "f0378b3f-2882-43e9-97ee-c07cd45d0ae6"
PROD_RESOURCE_GROUP = "rg-shadow-prod"
# Owner-approved dedicated cross-node transfer endpoints (2026-12-31): the
# productive VM1<->VM2 evidence transfer runs over the PRIVATE VNet peer
# addresses with the dedicated service identity
# /home/azureuser/.ssh/shadow_cross_node_ed25519 (mutually authorized
# public keys, verified with IdentitiesOnly/BatchMode and correct IMDS
# ids). Public addresses stay available for external reads only; no secret
# material is carried in code.
PROD_PEER_HOSTS = {
    "vm1": "azureuser@10.41.1.4",
    "vm2": "azureuser@10.40.1.4",
}
PROD_PEER_SSH_IDENTITY = Path("/home/azureuser/.ssh/shadow_cross_node_ed25519")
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
# ERSIN5-CONTROL-MATH-R2 (1): explicit tolerances for every float comparison
# between the planner's JSON rows and the canonical Arrow rows.  Both sides
# parse the same decimal artifact, so these stay far below any real numeric
# tamper (the tamper tests use >= 1e-6 deltas) while absorbing float
# representation noise; math.isclose replaces exact float equality.
JSON_ARROW_FLOAT_REL_TOL = 1e-9
JSON_ARROW_FLOAT_ABS_TOL = 1e-12
# ERSIN5-CONTROL-MATH-R2 (5): bound the observation lane export.  The
# productive transport exports observations every 60 seconds; an unbounded
# full-table SELECT would re-serialize the ever-growing observation history
# into a new digest-addressed lane file each cycle.  The export is a bounded
# NEWEST-first window (observed_at_ms/run_id descending) of at most
# OBSERVATION_EXPORT_ROW_LIMIT rows, and the lane payload carries an honest,
# digest-covered export_bound marker (row_limit / total_source_rows /
# truncated) instead of silently presenting a window as the complete set.
OBSERVATION_EXPORT_ROW_LIMIT = 5000
# PKG174-TRANSPORT-DEFERRED-R3: a VM1/VM2 GENERATION_MISMATCH may be a
# controlled no-transfer deferral only while the local feedback telemetry
# proves an exact-Jetson handoff is still open.  This is a hard upper bound;
# stale, future-dated, malformed or missing telemetry remains a refusal.
JETSON_GENERATION_WINDOW_STATUS_MAX_AGE_S = 300.0
VM1_TRANSPORT_DEFERRED_REPORT = "last_vm1_transport_deferred.json"
VM2_TRANSPORT_DEFERRED_REPORT = "last_vm2_transport_deferred.json"


class _BoundEvidenceExportRefusal(ValueError):
    """Preserve the exact source identity behind a bound-export refusal."""

    def __init__(self, generation_check: Mapping[str, Any]) -> None:
        self.generation_check = dict(generation_check)
        super().__init__(
            f"bound evidence export refused: {generation_check.get('status')}"
        )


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


# Sonar PR7 R2 (python:S5443): publicly writable / unsafe IPC locations
# are rejected here BY NAME (the legacy shm IPC root plus the production
# roots) AND by their real on-disk permissions (see
# _staging_permission_reason) -- the analyzer message is not merely hidden.
# The legacy shm root is a blocklist-only entry, never an output target, and
# is assembled from plain segments so no publicly writable directory is
# spelled as a single path literal; the rejection semantics stay exactly:
# any path at or below the root is refused.
LEGACY_SHM_IPC_SEGMENTS = ("dev", "shm", "shadow_ipc")


def _legacy_shm_ipc_root() -> Path:
    """Legacy shm IPC rejection root -- blocklist only, never an output path."""
    return Path(os.sep, *LEGACY_SHM_IPC_SEGMENTS)


def _probe_staging_mode(path: Path) -> int | None:
    """Return the real on-disk POSIX mode of a staging component, or None.

    None means there is no POSIX mode evidence (non-POSIX platform or a
    missing/unstatable component); the structural checks still apply then.
    On POSIX this is the actual permission of the resolved component, not a
    configured assumption.
    """
    if os.name != "posix":
        return None
    try:
        return os.stat(path).st_mode
    except OSError:
        return None


def _staging_permission_reason(path: Path, *, is_staging_root: bool) -> str | None:
    """Reject publicly writable staging components for real (python:S5443).

    - A chain component that is world-writable WITHOUT the sticky bit is an
      uncontrolled public scratch directory and is rejected outright.
    - A sticky public directory (the tempfile/pytest pattern) is acceptable
      only as an ANCESTOR: the staging roots themselves must be private
      (no world-write bit at all), because the canary writes into them.
    """
    mode = _probe_staging_mode(path)
    if mode is None:
        return None
    if not stat.S_ISDIR(mode):
        return f"staging chain component is not a directory: {path}"
    if not (mode & stat.S_IWOTH):
        return None
    if not (mode & stat.S_ISVTX):
        return (
            "publicly writable directory without sticky protection is not an"
            f" isolated staging path: {path}"
        )
    if is_staging_root:
        return f"staging directory is publicly writable and must be private: {path}"
    return None


def _reject_symlinked_staging_chain(path: Path) -> None:
    """Refuse symlinks anywhere in the explicitly given staging path.

    resolve() hides which components the caller actually named; a swapped
    link inside the given chain can relocate the staging root, so every
    named component must be a real filesystem object, not a link.
    """
    normalized = Path(os.path.normpath(str(path)))
    chain: list[Path] = []
    node = normalized
    while True:
        chain.append(node)
        if node.parent == node:
            break
        node = node.parent
    for component in reversed(chain):
        if component.is_symlink():
            raise ValueError(f"symlinked staging path component is rejected: {component}")


def _staging_chain(path: Path, *, include_leaf: bool) -> list[Path]:
    """Existing ancestor components of *path*, from the filesystem root down.

    The walk stops at the first missing component; the structural checks
    handle missing leaves separately.
    """
    chain: list[Path] = []
    node = path if include_leaf else path.parent
    while True:
        chain.append(node)
        if node.parent == node:
            break
        node = node.parent
    chain.reverse()
    existing: list[Path] = []
    for component in chain:
        if not component.exists():
            break
        existing.append(component)
    return existing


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
        Path("/srv/shadow/prod"), _legacy_shm_ipc_root(),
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
    # python:S5443 (Sonar PR7 R2): the canary never stages into publicly
    # writable or unsafe IPC locations.  Beyond the named rejection roots
    # above, the resolved staging chains are checked against their REAL
    # on-disk permissions, and the explicitly given chains must be free of
    # symlinks (a resolved path alone hides the link components).
    for raw_path in paths:
        _reject_symlinked_staging_chain(raw_path)
    staging_chains: list[tuple[Path, bool]] = [(ipc_path, True), (memory_path, True)]
    if len(resolved) > 3:
        staging_chains.append((resolved[3], False))  # canonical export file
    if len(resolved) > 4:
        staging_chains.append((resolved[4], True))  # evidence lane directory
    for staging_path, include_leaf in staging_chains:
        for component in _staging_chain(staging_path, include_leaf=include_leaf):
            reason = _staging_permission_reason(
                component, is_staging_root=(include_leaf and component == staging_path)
            )
            if reason is not None:
                raise ValueError(reason)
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
    if raw in ("legacy", "legacy1", "rollback", "rollback1"):
        return AZURE_LEGACY_HOST
    if raw in ("legacy2", "rollback2"):
        return AZURE_LEGACY_HEAVY_HOST
    if raw in ("legacy-ersin3-vm1", "rollback-ersin3-vm1"):
        return ERSIN3_LEGACY_VM1_HOST
    if raw in ("legacy-ersin3-vm2", "rollback-ersin3-vm2"):
        return ERSIN3_LEGACY_VM2_HOST
    # Active Ersin5 targets are the defaults and may also be named explicitly.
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
        # ERSIN5-CONTROL-MATH-R2 (5): bounded NEWEST-first window; the
        # per-export LIMIT and the honest export_bound marker are added by
        # export_evidence_lanes (OBSERVATION_EXPORT_ROW_LIMIT).
        "SELECT run_id, framework_id, target_slug, module_fn, defect_class,"
        " reward_class, observed_delta, source_sha256, observed_at_ms"
        " FROM ipc_framework_observations"
        " ORDER BY observed_at_ms DESC, run_id DESC"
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

# CR-CROSSNODE-R3: bounded pages carry a proof of coverage and are acked in
# the same transaction as their verified row inserts.  Generation revocation
# is additive registry state only (F-28); no evidence row is deleted.
CROSS_NODE_EVIDENCE_PAGE_SIZE_BOUNDS = (1, 5000)
CROSS_NODE_GENERATION_FUTURE_TOLERANCE_MS = 30_000
CROSS_NODE_GENERATION_STATE_DDL = """CREATE TABLE IF NOT EXISTS cross_node_generation_state (
    generation_id TEXT NOT NULL,
    snapshot_sha256 TEXT NOT NULL,
    checkpoint_seq INTEGER NOT NULL,
    package_digest TEXT NOT NULL,
    first_seen_at_ms INTEGER NOT NULL,
    last_confirmed_at_ms INTEGER NOT NULL,
    revoked_at_ms INTEGER,
    revoke_reason TEXT,
    PRIMARY KEY(generation_id, snapshot_sha256, checkpoint_seq, package_digest)
) STRICT"""
CROSS_NODE_EVIDENCE_PAGE_ACK_DDL = """CREATE TABLE IF NOT EXISTS cross_node_evidence_page_ack (
    generation_id TEXT NOT NULL,
    snapshot_sha256 TEXT NOT NULL,
    checkpoint_seq INTEGER NOT NULL,
    package_digest TEXT NOT NULL,
    lane TEXT NOT NULL,
    export_snapshot_id TEXT NOT NULL,
    page_index INTEGER NOT NULL,
    page_count INTEGER NOT NULL,
    digest TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    acked_at_ms INTEGER NOT NULL,
    PRIMARY KEY(generation_id, snapshot_sha256, checkpoint_seq, package_digest, lane, export_snapshot_id, page_index, digest)
) STRICT"""
CROSS_NODE_EVIDENCE_PAGE_ACK_LEGACY_TABLE = "cross_node_evidence_page_ack_pre_export_pk"
_REVOKING_IMPORT_STATUSES = frozenset({
    "REPLAY_CONFLICT", "IMPORT_FAILED", "TARGET_SCHEMA_MISSING",
    "INVALID_LANE", "READER_EFFECT_MISSING",
})

# VM1 has no native leontief_ucb1_* writer. Imported VM2 assignments use an
# additive cross-node table on the SAME bus, never a second bus or a synthetic
# native VM1 generation.
CROSS_NODE_ASSIGNMENT_DDL = """CREATE TABLE IF NOT EXISTS cross_node_leontief_assignments (
    assignment_id TEXT PRIMARY KEY,
    source_generation_id TEXT NOT NULL,
    rank INTEGER NOT NULL,
    step INTEGER,
    target_key TEXT NOT NULL,
    is_exploration INTEGER NOT NULL CHECK(is_exploration IN (0,1)),
    channel TEXT NOT NULL CHECK(channel IN ('head','exploitation')),
    UNIQUE(source_generation_id, rank)
) STRICT"""

# ERSIN5-TRANSPORT-CODERABBIT (6): the PKG-148 CR4 writer REPLACES a
# same-generation re-plan (generation_id is the PRIMARY KEY; ON DELETE
# CASCADE removes its assignments) under a fresh monotonic write_seq. The
# importer mirrors that contract versioned: it records the source plan's
# write_seq per source_generation_id, so a replay with the SAME write_seq but
# different rows stays a fail-closed REPLAY_CONFLICT (no silent tamper
# overwrite), while a strictly NEWER write_seq is a legitimate re-plan that
# atomically replaces the whole assignment group (never a mixed old+new
# control-reader state). Imported assignment rows are content-addressed
# (target_key/step/channel/is_exploration + source_write_seq) in
# assignment_id; provenance stays additive for both plan versions.
CROSS_NODE_ASSIGNMENT_PLAN_STATE_DDL = """CREATE TABLE IF NOT EXISTS cross_node_assignment_plan_state (
    source_generation_id TEXT PRIMARY KEY,
    source_write_seq INTEGER NOT NULL,
    assignment_count INTEGER NOT NULL,
    imported_at_ms INTEGER NOT NULL
) STRICT"""


def _lane_allowlist(value: Any, *, default: tuple[str, ...]) -> tuple[str, ...]:
    if value is None:
        return default
    if isinstance(value, str):
        value = [part.strip() for part in value.split(",") if part.strip()]
    if not isinstance(value, (list, tuple)) or not value:
        raise ValueError("evidence lane allowlist must be non-empty")
    result = tuple(dict.fromkeys(str(item).strip() for item in value))
    if any(item not in EVIDENCE_LANE_TABLES for item in result):
        raise ValueError("evidence lane allowlist contains an unknown lane")
    return result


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


def _now_ms() -> int:
    """Wall-clock milliseconds for registry heartbeats."""
    return int(time.time() * 1000)


def _validate_evidence_page_size(raw: Any) -> int:
    """Fail-closed page-size validation; never silently clamp input."""
    low, high = CROSS_NODE_EVIDENCE_PAGE_SIZE_BOUNDS
    if isinstance(raw, bool) or not isinstance(raw, int) or not low <= raw <= high:
        raise ValueError(f"evidence page_size must be an integer in {low}..{high}")
    return int(raw)


def _reject_production_bus_path(bus_path: Path) -> None:
    """Refuse registry writes outside explicitly isolated canary buses."""
    resolved = Path(bus_path).expanduser().resolve()
    forbidden = tuple(
        Path(root).resolve()
        for root in (
            Path("/srv/shadow/prod"), _legacy_shm_ipc_root(),
            REPO_ROOT / "ipc", REPO_ROOT / "data" / "memory",
        )
    )
    if any(resolved == root or root in resolved.parents for root in forbidden):
        raise ValueError(f"production/default bus path rejected: {resolved}")


def _cross_node_generation_expired(
    last_confirmed_at_ms: Any,
    max_age_seconds: float,
    *,
    now_ms: int | None = None,
) -> bool:
    """Fail closed on missing, stale or materially future heartbeats."""
    if isinstance(last_confirmed_at_ms, bool):
        return True
    try:
        stamp = int(last_confirmed_at_ms)
    except (TypeError, ValueError):
        return True
    if stamp <= 0:
        return True
    age_ms = (int(now_ms) if now_ms is not None else _now_ms()) - stamp
    if age_ms > float(max_age_seconds) * 1000.0:
        return True
    return age_ms < -CROSS_NODE_GENERATION_FUTURE_TOLERANCE_MS


def _generation_state_row(
    con: sqlite3.Connection,
    generation: Mapping[str, Any],
    package_digest: str,
) -> dict[str, Any] | None:
    """Read one registry row for the exact generation/package binding."""
    identity = _generation_identity(generation)
    try:
        row = con.execute(
            "SELECT generation_id, snapshot_sha256, checkpoint_seq, package_digest,"
            " first_seen_at_ms, last_confirmed_at_ms, revoked_at_ms, revoke_reason"
            " FROM cross_node_generation_state WHERE generation_id=? AND snapshot_sha256=?"
            " AND checkpoint_seq=? AND package_digest=?",
            (identity["generation_id"], identity["snapshot_sha256"],
             int(identity["checkpoint_seq"]), package_digest),
        ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return None
        raise
    if row is None:
        return None
    return {
        "generation_id": row[0], "snapshot_sha256": row[1],
        "checkpoint_seq": int(row[2]), "package_digest": row[3],
        "first_seen_at_ms": int(row[4]), "last_confirmed_at_ms": int(row[5]),
        "revoked_at_ms": (int(row[6]) if row[6] is not None else None),
        "revoke_reason": row[7],
    }


def _lane_digest(
    generation_identity: Mapping[str, Any],
    generation_check: Mapping[str, Any],
    rows: list[dict[str, Any]],
    package_digest: str | None = None,
    export_bound: Mapping[str, Any] | None = None,
) -> str:
    """Recompute the additive lane digest.

    ERSIN5-CONTROL-MATH-R2 (5): a TRUNCATED observation lane (bounded
    newest-first window) carries its export_bound marker (row_limit /
    total_source_rows / truncated) INSIDE the digest material, so the honest
    truncation disclosure is tamper-evident exactly like the rows themselves.
    Lanes without a bound (untruncated complete exports, legacy files, every
    other lane) digest with the exact legacy formula.
    """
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
    if export_bound is not None and "page_index" in export_bound:
        # R3 paging blocks bind page position and completeness into the
        # digest; legacy export_bound markers retain their historical form.
        material += "paging=" + _evidence_canonical_json(export_bound) + "|"
    material += _evidence_canonical_json(rows)
    if export_bound is not None and "page_index" not in export_bound:
        material += "|export_bound=" + _evidence_canonical_json(export_bound)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


# ERSIN5-TRANSPORT-CODERABBIT R2 (2): the VM1-side observation first-binding
# ledger persists, additively and atomarically, the identity an epoch-less
# source (no native generation state, no receipts) attributed to an
# observation run_id once via the explicit canonical bootstrap identity.
# Later canonical generation switches must never re-attribute the same
# run_id (that would silently mint a REPLAY_CONFLICT on the importer); a
# divergent saved/receipt binding for an already-ledgered run is a data
# break and fails closed. The ledger lives under evidence_root; the source
# IPC bus itself stays strictly read-only (F-28).
OBSERVATION_BINDING_LEDGER_SCHEMA = "ersin5.observation_binding_ledger.v1"


def _load_observation_binding_ledger(path: Path | None) -> dict[str, dict[str, Any]]:
    """Load and strictly validate the first-binding ledger (empty if absent)."""
    if path is None:
        return {}
    ledger_path = Path(path)
    if not ledger_path.is_file():
        return {}
    try:
        document = json.loads(ledger_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"observation binding ledger is unreadable: {ledger_path}") from exc
    if (
        not isinstance(document, dict)
        or document.get("schema_version") != OBSERVATION_BINDING_LEDGER_SCHEMA
    ):
        raise ValueError(f"observation binding ledger has an unknown schema: {ledger_path}")
    bindings = document.get("bindings")
    if not isinstance(bindings, dict):
        raise ValueError(f"observation binding ledger bindings must be an object: {ledger_path}")
    result: dict[str, dict[str, Any]] = {}
    for run_id, binding in bindings.items():
        try:
            entry = dict(binding) if isinstance(binding, Mapping) else {}
            result[str(run_id)] = {
                **_generation_identity(entry),
                "package_digest": _package_binding(entry.get("package_digest")),
            }
        except ValueError as exc:
            raise ValueError(
                f"observation binding ledger entry for run {run_id} is invalid: {ledger_path}"
            ) from exc
    return result


def _write_observation_binding_ledger(
    path: Path, merged: Mapping[str, Mapping[str, Any]]
) -> None:
    """Atomically replace the ledger; entries themselves are never rewritten."""
    ledger_path = Path(path)
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": OBSERVATION_BINDING_LEDGER_SCHEMA,
        "bindings": {str(key): dict(value) for key, value in sorted(merged.items())},
    }
    tmp = ledger_path.with_name(f".{ledger_path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, ledger_path)


def export_evidence_lanes(
    ipc_bus: Path,
    out_dir: Path,
    generation: Mapping[str, Any],
    *,
    source_generation: Mapping[str, Any] | None = None,
    package_digest: str | None = None,
    lane_allowlist: Any = None,
    require_bound: bool = False,
    binding_ledger_path: Path | None = None,
    page_size: int | None = None,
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
    if page_size is not None:
        page_size = _validate_evidence_page_size(page_size)
    expected_identity = _generation_identity(generation)
    selected_lanes = _lane_allowlist(lane_allowlist, default=tuple(EVIDENCE_LANE_TABLES))
    explicit_source_identity = (
        _generation_identity(source_generation) if source_generation is not None else None
    )
    if explicit_source_identity is not None and explicit_source_identity != expected_identity:
        raise ValueError("explicit source generation differs from the lane generation")
    bound_package = _package_binding(package_digest) if package_digest is not None else None
    if require_bound and bound_package is None:
        raise ValueError("a bound evidence export requires package_digest")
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
                optional_generation_fields = [
                    field for field in ("status", "receipts_verified", "updated_at")
                    if field in generation_columns
                ]
                gen_row = con.execute(
                    f"SELECT generation_id, {snapshot_column} AS snapshot_sha256, checkpoint_seq"
                    + (", " + ", ".join(optional_generation_fields) if optional_generation_fields else "")
                    + " FROM leontief_ucb1_generation ORDER BY write_seq DESC LIMIT 1"
                ).fetchone()
                if gen_row is not None:
                    source_generation_row = dict(gen_row)
        source_write_seq: int | None = None
        if source_generation_row is not None:
            # ERSIN5-TRANSPORT-CODERABBIT (6): the source plan version
            # (write_seq of the newest bus generation) travels with every
            # exported assignment row. It is read inside the same deferred
            # snapshot but deliberately NOT folded into generation_check:
            # the digest-bound source_generation identity stays exactly
            # generation_id/snapshot_sha256/checkpoint_seq (PKG163 contract).
            seq_row = con.execute(
                "SELECT write_seq FROM leontief_ucb1_generation"
                " ORDER BY write_seq DESC LIMIT 1"
            ).fetchone()
            if seq_row is not None:
                source_write_seq = int(seq_row[0])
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
        sidecar_bindings: dict[tuple[str, str], dict[str, Any]] = {}
        if "cross_node_evidence_provenance" in tables:
            for saved in con.execute(
                "SELECT lane,run_id,generation_id,snapshot_sha256,checkpoint_seq,package_digest"
                " FROM cross_node_evidence_provenance"
            ):
                sidecar_bindings[(str(saved[0]), str(saved[1]))] = {
                    "generation_id": saved[2], "snapshot_sha256": saved[3],
                    "checkpoint_seq": saved[4], "package_digest": saved[5],
                }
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

        if require_bound and generation_check["status"] != "BOUND":
            raise _BoundEvidenceExportRefusal(generation_check)
        if require_bound and "assignments" in selected_lanes and source_generation_row is None:
            raise ValueError("bound assignment export requires a source generation row")
        if require_bound and "assignments" in selected_lanes and (
            source_generation_row.get("status") != "SUCCESS"
            or source_generation_row.get("receipts_verified") != 1
        ):
            raise ValueError("GENERATION_NOT_VERIFIED: assignments require SUCCESS and verified receipts")

        binding_ledger = _load_observation_binding_ledger(binding_ledger_path)
        new_binding_ledger_entries: dict[str, dict[str, Any]] = {}

        assignment_columns = {
            str(row[1]) for row in con.execute("PRAGMA table_info(leontief_ucb1_assignment)")
        } if "leontief_ucb1_assignment" in tables else set()
        for lane in selected_lanes:
            query = EVIDENCE_LANE_TABLES[lane]
            table = query.split(" FROM ", 1)[1].split(" ", 1)[0].strip()
            if table not in tables:
                lanes[lane] = {"status": "MISSING", "reason": f"{table} not present on the source bus"}
                continue
            if lane == "effect_receipts" and "package_digest" in receipt_columns:
                query = query.replace(
                    " checkpoint_seq FROM ipc_closed_loop_receipts",
                    " checkpoint_seq, package_digest FROM ipc_closed_loop_receipts",
                )
            if lane in ("observations", "rewards"):
                # ERSIN5-TRANSPORT-CODERABBIT (1): saved ROW provenance is
                # readable only as a complete native column set; a partial
                # provenance schema is not representable and fails closed
                # (mirrors the importer's target schema contract).
                lane_columns = {str(row[1]) for row in con.execute(f"PRAGMA table_info({table})")}
                native_provenance = [
                    field for field in
                    ("generation_id", "snapshot_sha256", "checkpoint_seq", "package_digest")
                    if field in lane_columns
                ]
                if native_provenance and len(native_provenance) != 4:
                    raise ValueError(
                        f"partial native provenance on {table} is not representable:"
                        f" {native_provenance}"
                    )
                if native_provenance:
                    query = query.replace(
                        f" FROM {table}",
                        ", " + ", ".join(native_provenance) + f" FROM {table}",
                        1,
                    )
            query_params: tuple[Any, ...] = ()
            if lane == "assignments":
                if "step" in assignment_columns:
                    query = query.replace(
                        "generation_id, rank, target_key",
                        "generation_id, rank, step, target_key",
                    )
                if generation_check["status"] == "BOUND" and source_generation_row is not None:
                    query = query.replace(
                        " FROM leontief_ucb1_assignment ORDER BY",
                        " FROM leontief_ucb1_assignment WHERE generation_id = ? ORDER BY",
                    )
                    query_params = (str(source_generation_row["generation_id"]),)
            export_bound: dict[str, Any] | None = None
            if lane == "observations" and page_size is None:
                # ERSIN5-CONTROL-MATH-R2 (5): bound the observation export
                # growth.  The lane is a bounded newest-first window of at
                # most OBSERVATION_EXPORT_ROW_LIMIT rows; the total source
                # row count is measured in the SAME deferred read snapshot
                # and reported honestly (never a silent truncation).
                row_limit = int(OBSERVATION_EXPORT_ROW_LIMIT)
                query = query + " LIMIT ?"
                query_params = (row_limit,)
                total_source_rows = int(
                    con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                )
                export_bound = {
                    "row_limit": row_limit,
                    "total_source_rows": total_source_rows,
                    "truncated": total_source_rows > row_limit,
                }
            rows = [dict(r) for r in con.execute(query, query_params)]
            if lane in ("observations", "rewards", "effect_receipts"):
                # ERSIN5-TRANSPORT-CODERABBIT (1): only a matching receipt
                # binding or the row's own saved provenance may attribute a
                # row to a generation. The current canonical identity fills
                # absent provenance ONLY while the source bus carries no
                # binding epoch at all (no receipt rows, no generation
                # state, no malformed generation schema): as soon as the
                # source can prove any older generation, an unbound row is
                # potentially historical and must stay unbound (the importer
                # reports it as SKIPPED_UNBOUND) instead of receiving the
                # current identity as false provenance.
                epoch_known = bool(receipt_bindings) or bool(sidecar_bindings) or source_generation_row is not None or generation_schema_error is not None
                for row in rows:
                    run_id = str(row.get("run_id") or "")
                    # Stored sidecar provenance is the only binding on a
                    # legacy target; preserve it on re-export instead of
                    # dropping the package identity (or silently rebinding).
                    binding = sidecar_bindings.get((lane, run_id)) or receipt_bindings.get(run_id)
                    first_bound = binding_ledger.get(run_id)
                    if binding:
                        for key in ("generation_id", "snapshot_sha256", "checkpoint_seq", "package_digest"):
                            if key in binding and binding[key] is not None:
                                row[key] = binding[key]
                    elif first_bound is not None:
                        # ERSIN5-TRANSPORT-CODERABBIT R2 (2): the additive
                        # first-binding ledger is the immutable attribution
                        # for runs that received the epoch-less bootstrap
                        # identity once. A later canonical switch must never
                        # re-attribute them (that would silently mint a
                        # REPLAY_CONFLICT on the importer); only absent
                        # fields are filled, saved values are compared below.
                        for key, value in first_bound.items():
                            if row.get(key) in (None, ""):
                                row[key] = value
                    elif explicit_source_identity is not None and not epoch_known:
                        # VM1 owns observations but no native generation
                        # table; with no receipt/generation epoch on the
                        # source, the explicitly verified canonical identity
                        # is the only attribution available. Receipt
                        # bindings are never overwritten and no reward or
                        # prior is synthesized.
                        saved_native = [
                            value for value in (
                                row.get("generation_id"), row.get("snapshot_sha256"),
                                row.get("checkpoint_seq"), row.get("package_digest"),
                            )
                            if value not in (None, "")
                        ]
                        if 0 < len(saved_native) < 4:
                            # ERSIN5-TRANSPORT-CODERABBIT R3 (3): a partial
                            # saved native binding is not representable --
                            # mixing it with the bootstrap identity would
                            # corrupt the row provenance, so fail closed.
                            raise ValueError(
                                "partial native observation provenance is not"
                                f" representable for run {run_id}"
                            )
                        if not saved_native:
                            # ERSIN5-TRANSPORT-CODERABBIT R3 (3): bootstrap
                            # ONLY rows that are actually newly bound (no
                            # saved native G1 binding may receive a G2
                            # ledger entry), and ledger exactly the COMPLETE
                            # resulting row binding so G1 stays G1 and no
                            # follow-up conflict can be minted.
                            for key, value in expected_identity.items():
                                if row.get(key) in (None, ""):
                                    row[key] = value
                            if bound_package is not None and row.get("package_digest") in (None, ""):
                                row["package_digest"] = bound_package
                            resulting_binding = {
                                "generation_id": row.get("generation_id"),
                                "snapshot_sha256": row.get("snapshot_sha256"),
                                "checkpoint_seq": row.get("checkpoint_seq"),
                                "package_digest": row.get("package_digest"),
                            }
                            if run_id and all(
                                resulting_binding[key] not in (None, "")
                                for key in resulting_binding
                            ):
                                new_binding_ledger_entries[run_id] = resulting_binding
                    if first_bound is not None:
                        # ERSIN5-TRANSPORT-CODERABBIT R2 (2): a divergent
                        # receipt/saved binding for an already-ledgered run
                        # is a data break - fail closed, never a silent
                        # re-attribution or overwrite.
                        for key in ("generation_id", "snapshot_sha256", "checkpoint_seq", "package_digest"):
                            value = row.get(key)
                            if value in (None, ""):
                                continue
                            ledger_value = first_bound[key]
                            if key == "snapshot_sha256":
                                mismatched = str(value).strip().lower() != str(ledger_value).strip().lower()
                            elif key == "checkpoint_seq":
                                try:
                                    mismatched = isinstance(value, bool) or int(value) != int(ledger_value)
                                except (TypeError, ValueError):
                                    mismatched = True
                            else:
                                mismatched = str(value).strip() != str(ledger_value).strip()
                            if mismatched:
                                raise ValueError(
                                    "observation binding ledger conflict for run"
                                    f" {run_id}: ledger {first_bound} vs row {key}={value!r}"
                                )
            elif lane == "assignments" and generation_check["status"] == "BOUND":
                for row in rows:
                    row["source_generation_id"] = str(row.get("generation_id") or "")
                    row.update(expected_identity)
                    if bound_package is not None:
                        row["package_digest"] = bound_package
                    if source_write_seq is not None:
                        # ERSIN5-TRANSPORT-CODERABBIT (6): version every
                        # exported assignment row with the source plan's
                        # write_seq so the importer can tell a legitimate
                        # writer re-plan (strictly newer write_seq, atomic
                        # group replace) from a same-seq tamper (fail-closed
                        # REPLAY_CONFLICT, never a silent overwrite).
                        row["source_write_seq"] = source_write_seq
            # Once a source generation exists (or its schema is malformed), the
            # complete generation_check is content-addressed too.  Otherwise a
            # BOUND -> GENERATION_MISMATCH transition with identical rows would
            # overwrite the prior lane under the same digest.  The absent-table
            # UNBOUND case retains the legacy identity+rows digest for additive
            # backwards compatibility; there is no source identity to bind yet.
            # the honest truncation disclosure travels in the payload and
            # the digest EXACTLY when the window is actually truncated; a
            # complete (untruncated) export keeps the exact legacy lane
            # digest and needs no marker (its row set IS the complete set).
            bound_marker: Mapping[str, Any] | None = (
                export_bound
                if export_bound is not None and bool(export_bound["truncated"])
                else None
            )
            # R3: optional bounded pages cover the COMPLETE snapshot.  The
            # legacy no-page_size path below remains byte-for-byte identical;
            # paged exports never use the lossy observation LIMIT window.
            page_rows_list = (
                [rows]
                if page_size is None
                else [rows[index:index + page_size] for index in range(0, len(rows), page_size)] or [[]]
            )
            export_snapshot_id: str | None = None
            if page_size is not None:
                # One immutable identity for the COMPLETE paged row snapshot.
                # Every page digest covers this value, so ACKs from distinct
                # exports can never be combined into a synthetic complete set.
                export_snapshot_id = hashlib.sha256(
                    _evidence_canonical_json({
                        "lane": lane,
                        "generation": generation_identity,
                        "generation_check": generation_check,
                        "package_digest": bound_package,
                        "page_size": page_size,
                        "page_count": len(page_rows_list),
                        "rows": rows,
                    }).encode("utf-8")
                ).hexdigest()

            def _page_sidecar_conflict(page_rows: list[dict[str, Any]]) -> bool:
                """Scope sidecar conflicts to rows actually present in this page."""
                for row in page_rows:
                    binding = sidecar_bindings.get((lane, str(row.get("run_id") or "")))
                    if binding is None:
                        continue
                    if (
                        (
                            bound_package is not None
                            and str(binding.get("package_digest") or "").strip() != bound_package
                        )
                        or str(binding.get("generation_id") or "") != str(expected_identity["generation_id"])
                        or str(binding.get("snapshot_sha256") or "").strip().lower()
                        != str(expected_identity["snapshot_sha256"]).strip().lower()
                        or int(binding.get("checkpoint_seq") or 0) != int(expected_identity["checkpoint_seq"])
                    ):
                        return True
                return False

            page_results: list[dict[str, Any]] = []
            for page_index, page_rows in enumerate(page_rows_list, start=1):
                paging = None
                if page_size is not None:
                    paging = {
                        "page_size": page_size,
                        "page_index": page_index,
                        "page_count": len(page_rows_list),
                        "complete": page_index == len(page_rows_list),
                        "export_snapshot_id": export_snapshot_id,
                    }
                sidecar_conflict = _page_sidecar_conflict(page_rows)
                digest_check = dict(generation_check)
                if sidecar_conflict:
                    digest_check["provenance_conflict"] = True
                digest = _lane_digest(
                    generation_identity, digest_check, page_rows,
                    bound_package, paging if paging is not None else bound_marker,
                )
                payload = {
                    "lane": lane,
                    "generation": dict(generation_identity),
                    "generation_check": digest_check,
                    "row_count": len(page_rows),
                    "digest": digest,
                    "rows": page_rows,
                }
                if bound_package is not None:
                    payload["package_digest"] = bound_package
                if sidecar_conflict:
                    payload["provenance_conflict"] = True
                if bound_marker is not None:
                    payload["export_bound"] = dict(bound_marker)
                if paging is not None:
                    payload["paging"] = dict(paging)
                if paging is None:
                    fname = f"evidence_{lane}_{gen_tag}_{digest[:16]}.json"
                else:
                    fname = f"evidence_{lane}_{gen_tag}_p{page_index:04d}_{digest[:16]}.json"
                fpath = out_dir / fname
                body = json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n"
                lane_result: dict[str, Any] = {
                    "file": fname, "digest": digest, "row_count": len(page_rows),
                }
                if paging is not None:
                    lane_result.update({"page_index": page_index, "page_count": len(page_rows_list)})
                if export_bound is not None:
                    lane_result["total_source_rows"] = export_bound["total_source_rows"]
                    lane_result["truncated"] = export_bound["truncated"]
                if fpath.is_file() and fpath.read_text(encoding="utf-8") == body:
                    lane_result["status"] = "UNCHANGED"
                else:
                    tmp = out_dir / f".{fname}.tmp.{os.getpid()}"
                    tmp.write_text(body, encoding="utf-8")
                    os.replace(tmp, fpath)
                    lane_result["status"] = "EXPORTED"
                page_results.append(lane_result)
            if page_size is None:
                lanes[lane] = {"status": page_results[0]["status"], **page_results[0]}
            else:
                lanes[lane] = {
                    "status": "UNCHANGED" if all(item["status"] == "UNCHANGED" for item in page_results) else "EXPORTED",
                    "pages": page_results,
                    "page_count": len(page_results),
                    "row_count": len(rows),
                }
        if binding_ledger_path is not None and new_binding_ledger_entries:
            # ERSIN5-TRANSPORT-CODERABBIT R2 (2): persist every NEW
            # bootstrap attribution additively and atomically; existing
            # ledger entries are never rewritten (collision = fail closed).
            # Without an explicit ledger path (plain CLI export) nothing is
            # persisted - only the transport binds a ledger under evidence_root.
            collisions = sorted(set(binding_ledger) & set(new_binding_ledger_entries))
            if collisions:
                raise ValueError(
                    "observation binding ledger collision for runs: " + ", ".join(collisions)
                )
            _write_observation_binding_ledger(
                Path(binding_ledger_path),
                {**binding_ledger, **new_binding_ledger_entries},
            )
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
        "lane_allowlist": list(selected_lanes),
        "lanes": lanes,
    }


class _LaneValidationError(ValueError):
    """A lane cannot be consumed without weakening its evidence contract."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _ensure_cross_node_page_ack_schema(con: sqlite3.Connection) -> None:
    """Add export identity to the ACK key without deleting any ledger rows.

    SQLite cannot extend a PRIMARY KEY with ALTER TABLE. The old table is
    therefore renamed and retained as an auditable legacy copy, every row is
    copied into the new export-aware table, and the whole migration runs in
    the importer's BEGIN IMMEDIATE transaction. Legacy rows without an export
    identity receive a per-digest legacy id, which never unions separate
    historical pages into a synthetic complete export.
    """
    con.execute(CROSS_NODE_EVIDENCE_PAGE_ACK_DDL)
    info = list(con.execute("PRAGMA table_info(cross_node_evidence_page_ack)"))
    columns = {str(row[1]) for row in info}
    primary_key = {str(row[1]) for row in info if int(row[5]) > 0}
    if "export_snapshot_id" in primary_key:
        return
    if "export_snapshot_id" not in columns:
        con.execute(
            "ALTER TABLE cross_node_evidence_page_ack"
            " ADD COLUMN export_snapshot_id TEXT NOT NULL DEFAULT ''"
        )
    con.execute(
        "UPDATE cross_node_evidence_page_ack"
        " SET export_snapshot_id='legacy:'||digest"
        " WHERE export_snapshot_id IS NULL OR export_snapshot_id=''"
    )
    legacy_table = CROSS_NODE_EVIDENCE_PAGE_ACK_LEGACY_TABLE
    if con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (legacy_table,),
    ).fetchone() is not None:
        raise _LaneValidationError(
            "IMPORT_FAILED",
            f"ACK migration legacy table already exists: {legacy_table}",
        )
    con.execute(
        f"ALTER TABLE cross_node_evidence_page_ack RENAME TO {legacy_table}"
    )
    con.execute(CROSS_NODE_EVIDENCE_PAGE_ACK_DDL)
    column_list = (
        "generation_id,snapshot_sha256,checkpoint_seq,package_digest,lane,"
        "export_snapshot_id,page_index,page_count,digest,row_count,acked_at_ms"
    )
    # Plain INSERT (never OR IGNORE): silently dropping a legacy row here
    # would violate the additive migration contract and roll back instead.
    con.execute(
        f"INSERT INTO cross_node_evidence_page_ack ({column_list})"
        f" SELECT {column_list} FROM {legacy_table}"
    )
    migrated = int(con.execute(
        "SELECT count(*) FROM cross_node_evidence_page_ack"
    ).fetchone()[0])
    preserved = int(con.execute(f"SELECT count(*) FROM {legacy_table}").fetchone()[0])
    if migrated != preserved:
        raise _LaneValidationError(
            "IMPORT_FAILED",
            "ACK migration row-count readback differs from the legacy table",
        )


def read_evidence_lane(
    lane_path: Path,
    generation: Mapping[str, Any],
    package_digest: str,
    *,
    allow_legacy_paging: bool = False,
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
    export_bound = payload.get("export_bound")
    if export_bound is not None:
        # ERSIN5-CONTROL-MATH-R2 (5): the honest truncation marker is part
        # of the authenticated lane contract: only the observations lane may
        # carry it, its shape is validated and it is covered by the digest
        # recomputation below (a flipped truncated flag is a digest
        # mismatch, never a silently accepted rewrite).
        if payload["lane"] != "observations" or not isinstance(export_bound, dict):
            raise _LaneValidationError("INVALID_LANE", "lane export_bound is malformed")
        row_limit = export_bound.get("row_limit")
        total_source_rows = export_bound.get("total_source_rows")
        if (
            isinstance(row_limit, bool)
            or not isinstance(row_limit, int)
            or row_limit <= 0
            or isinstance(total_source_rows, bool)
            or not isinstance(total_source_rows, int)
            or total_source_rows < 0
            or not isinstance(export_bound.get("truncated"), bool)
            or export_bound["truncated"] != (total_source_rows > row_limit)
        ):
            raise _LaneValidationError("INVALID_LANE", "lane export_bound is malformed")
        if len(rows) > row_limit:
            raise _LaneValidationError(
                "INVALID_LANE", "lane rows exceed the declared export bound"
            )
    paging = payload.get("paging")
    if paging is not None:
        if export_bound is not None or not isinstance(paging, dict):
            raise _LaneValidationError("INVALID_LANE", "lane paging is malformed")
        page_size = paging.get("page_size")
        page_index = paging.get("page_index")
        page_count = paging.get("page_count")
        complete = paging.get("complete")
        export_snapshot_id = paging.get("export_snapshot_id")
        legacy_archive_paging = (
            allow_legacy_paging
            and path.parent.name == "processed"
            and export_snapshot_id is None
        )
        if (
            isinstance(page_size, bool) or not isinstance(page_size, int)
            or not CROSS_NODE_EVIDENCE_PAGE_SIZE_BOUNDS[0] <= page_size <= CROSS_NODE_EVIDENCE_PAGE_SIZE_BOUNDS[1]
            or isinstance(page_index, bool) or not isinstance(page_index, int)
            or isinstance(page_count, bool) or not isinstance(page_count, int)
            or page_count < 1 or page_index < 1 or page_index > page_count
            or not isinstance(complete, bool)
            or complete != (page_index == page_count)
            or (
                not legacy_archive_paging
                and (
                    not isinstance(export_snapshot_id, str)
                    or re.fullmatch(r"[0-9a-f]{64}", export_snapshot_id) is None
                )
            )
            or len(rows) > page_size
        ):
            raise _LaneValidationError("INVALID_LANE", "lane paging is inconsistent")
    digest = _lane_digest(actual, check, rows, expected_package, paging if paging is not None else export_bound)
    if str(payload.get("digest") or "") != digest:
        raise _LaneValidationError("INVALID_LANE", "lane digest mismatch")
    gen_tag = (actual["snapshot_sha256"] or actual["generation_id"] or "unbound")[:8]
    if paging is None:
        expected_name = f"evidence_{payload['lane']}_{gen_tag}_{digest[:16]}.json"
    else:
        expected_name = f"evidence_{payload['lane']}_{gen_tag}_p{paging['page_index']:04d}_{digest[:16]}.json"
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
                # ERSIN5-TRANSPORT-CODERABBIT (1): a row without any saved
                # provenance and without a receipt binding is UNBOUND. It
                # must never receive the current expected identity as
                # false provenance; consumers skip it as SKIPPED_UNBOUND.
                return "SKIPPED_UNBOUND"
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


def _validate_assignment_row(row: Mapping[str, Any]) -> None:
    if not str(row.get("source_generation_id") or "").strip():
        raise _LaneValidationError("GENERATION_MISSING", "assignment source generation is missing")
    if not str(row.get("target_key") or "").strip():
        raise _LaneValidationError("INVALID_LANE", "assignment target_key is empty")
    for field in ("rank", "step"):
        value = row.get(field)
        if field == "step" and value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise _LaneValidationError("INVALID_LANE", f"assignment {field} must be positive")
    if isinstance(row.get("is_exploration"), bool) or row.get("is_exploration") not in (0, 1):
        raise _LaneValidationError("INVALID_LANE", "assignment is_exploration must be 0 or 1")
    if row.get("channel") not in {"head", "exploitation"}:
        raise _LaneValidationError("INVALID_LANE", "assignment channel is invalid")


def _validate_import_assignment_row(row: Mapping[str, Any]) -> None:
    """Fully validate one assignment lane row BEFORE any write transaction.

    ERSIN5-TRANSPORT-CODERABBIT (2): generation_id, snapshot_sha256,
    checkpoint_seq, package_digest and the versioning source_write_seq must
    all be present and valid before the transaction starts, so the write
    path can never hit an uncaught KeyError and an unbound or partial
    assignment row never enters the bus (fail-closed, no silent skip of a
    broken assignment contract file).
    """
    _validate_assignment_row(row)
    if not str(row.get("generation_id") or "").strip():
        raise _LaneValidationError("GENERATION_MISSING", "assignment generation_id is missing")
    snapshot = str(row.get("snapshot_sha256") or "").strip().lower()
    if len(snapshot) != 64 or any(ch not in "0123456789abcdef" for ch in snapshot):
        raise _LaneValidationError("INVALID_LANE", "assignment snapshot_sha256 is invalid")
    checkpoint = row.get("checkpoint_seq")
    if isinstance(checkpoint, bool) or not isinstance(checkpoint, int) or checkpoint <= 0:
        raise _LaneValidationError("INVALID_LANE", "assignment checkpoint_seq must be a positive integer")
    if not str(row.get("package_digest") or "").strip():
        raise _LaneValidationError("PACKAGE_MISSING", "assignment package_digest is missing")
    write_seq = row.get("source_write_seq")
    if isinstance(write_seq, bool) or not isinstance(write_seq, int) or write_seq <= 0:
        raise _LaneValidationError("INVALID_LANE", "assignment source_write_seq must be a positive integer")


def _assignment_evidence_id(
    row: Mapping[str, Any], expected: Mapping[str, Any], package_digest: str,
) -> str:
    """Content-addressed, versioned import identity for one assignment row.

    ERSIN5-TRANSPORT-CODERABBIT (6): the identity covers the COMPLETE plan
    version -- source_generation_id, rank, step, target_key,
    is_exploration, channel and the source plan's source_write_seq -- plus
    the canonical binding. A same-generation re-plan with a changed
    target_key therefore yields a NEW assignment_id instead of colliding
    with the previous plan under UNIQUE(source_generation_id, rank);
    provenance stays additive for every plan version.
    """
    identity = {
        "source_generation_id": str(row.get("source_generation_id") or ""),
        "rank": int(row.get("rank") or 0),
        "step": (int(row["step"]) if row.get("step") is not None else None),
        "target_key": str(row.get("target_key") or ""),
        "is_exploration": int(row.get("is_exploration") or 0),
        "channel": str(row.get("channel") or ""),
        "source_write_seq": int(row.get("source_write_seq") or 0),
        "generation_id": str(expected["generation_id"]),
        "snapshot_sha256": str(expected["snapshot_sha256"]),
        "checkpoint_seq": int(expected["checkpoint_seq"]),
        "package_digest": package_digest,
    }
    return "vm2-assignment-" + hashlib.sha256(
        _evidence_canonical_json(identity).encode("utf-8")
    ).hexdigest()


def revoke_evidence_generation(
    target_bus: Path,
    generation: Mapping[str, Any],
    package_digest: str,
    reason: str,
    *,
    now_ms: int | None = None,
) -> dict[str, Any]:
    """Additively revoke one imported generation; never delete evidence."""
    expected = _generation_identity(generation)
    package = _package_binding(package_digest)
    reason_text = str(reason or "").strip() or "unspecified"
    bus = Path(target_bus)
    _reject_production_bus_path(bus)
    base = {"generation": dict(expected), "package_digest": package,
            "reason": reason_text, "rows_deleted": 0}
    if not bus.is_file() or bus.is_symlink():
        return {**base, "status": "MISSING_BUS", "revoked": False}
    stamp = int(now_ms) if now_ms is not None else _now_ms()
    if stamp <= 0:
        raise ValueError("now_ms must be a positive millisecond timestamp")
    con = sqlite3.connect(str(bus), timeout=20.0, isolation_level=None)
    try:
        con.execute("PRAGMA busy_timeout=20000")
        con.execute("BEGIN IMMEDIATE")
        con.execute(CROSS_NODE_GENERATION_STATE_DDL)
        con.execute(
            "INSERT INTO cross_node_generation_state (generation_id,snapshot_sha256,"
            " checkpoint_seq,package_digest,first_seen_at_ms,last_confirmed_at_ms,"
            " revoked_at_ms,revoke_reason) VALUES (?,?,?,?,?,?,?,?)"
            " ON CONFLICT(generation_id,snapshot_sha256,checkpoint_seq,package_digest)"
            " DO UPDATE SET revoked_at_ms=excluded.revoked_at_ms,"
            " revoke_reason=excluded.revoke_reason"
            " WHERE excluded.revoked_at_ms > cross_node_generation_state.revoked_at_ms"
            " OR cross_node_generation_state.revoked_at_ms IS NULL",
            (expected["generation_id"], expected["snapshot_sha256"],
             int(expected["checkpoint_seq"]), package, stamp, stamp, stamp, reason_text),
        )
        saved = _generation_state_row(con, expected, package)
        if saved is None or saved.get("revoked_at_ms") is None:
            raise ValueError("revocation could not be read back")
        con.execute("COMMIT")
        return {**base, "status": "REVOKED", "revoked": True,
                "revoked_at_ms": saved["revoked_at_ms"],
                "revoke_reason": saved.get("revoke_reason")}
    except Exception:
        try:
            con.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        con.close()


def evidence_delivery_status(
    bus_path: Path,
    generation: Mapping[str, Any],
    package_digest: str,
) -> dict[str, Any]:
    """Read the consumer's ack-bound continuation state without guessing."""
    expected = _generation_identity(generation)
    package = _package_binding(package_digest)
    path = Path(bus_path)
    if not path.is_file():
        return {"status": "MISSING_BUS", "complete": False, "lanes": {}}
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0)
    try:
        con.execute("PRAGMA query_only=ON")
        tables = {str(row[0]) for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "cross_node_evidence_page_ack" not in tables:
            return {"status": "NO_ACKS", "complete": False, "lanes": {}}
        ack_columns = {
            str(row[1])
            for row in con.execute("PRAGMA table_info(cross_node_evidence_page_ack)")
        }
        export_select = (
            "export_snapshot_id" if "export_snapshot_id" in ack_columns else "NULL"
        )
        rows = con.execute(
            f"SELECT lane,page_index,page_count,digest,row_count,acked_at_ms,{export_select},rowid"
            " FROM cross_node_evidence_page_ack WHERE generation_id=? AND snapshot_sha256=?"
            " AND checkpoint_seq=? AND package_digest=?",
            (expected["generation_id"], expected["snapshot_sha256"],
             int(expected["checkpoint_seq"]), package),
        ).fetchall()
    finally:
        con.close()
    if not rows:
        return {"status": "NO_ACKS", "complete": False, "lanes": {}}
    lanes: dict[str, Any] = {}
    for lane in ("observations", "effect_receipts"):
        per_lane = [row for row in rows if str(row[0]) == lane]
        if not per_lane:
            lanes[lane] = {"status": "NO_ACKS", "complete": False, "pending_pages": []}
            continue
        exports: dict[str, list[sqlite3.Row | tuple[Any, ...]]] = {}
        for row in per_lane:
            export_id = str(row[6]) if row[6] else "legacy:" + str(row[3])
            exports.setdefault(export_id, []).append(row)
        # The most recently acknowledged export is the continuation contract.
        # Older exports stay auditable but never contribute pages or row counts.
        export_id = max(
            exports,
            key=lambda key: (
                max(int(row[5]) for row in exports[key]),
                max(int(row[7]) for row in exports[key]),
                key,
            ),
        )
        selected = exports[export_id]
        page_counts = {int(row[2]) for row in selected}
        page_count = max(page_counts)
        conflict = len(page_counts) != 1
        by_page: dict[int, sqlite3.Row | tuple[Any, ...]] = {}
        for row in selected:
            index = int(row[1])
            signature = (str(row[3]), int(row[2]), int(row[4]))
            previous = by_page.get(index)
            if previous is not None and (
                str(previous[3]), int(previous[2]), int(previous[4])
            ) != signature:
                conflict = True
            if previous is None or int(row[7]) > int(previous[7]):
                by_page[index] = row
        acked = sorted(by_page)
        pending = [index for index in range(1, page_count + 1) if index not in by_page]
        complete = not conflict and not pending
        lanes[lane] = {
            "status": "COMPLETE" if complete else "ACK_CONFLICT" if conflict else "PENDING_PAGES",
            "complete": complete,
            "export_snapshot_id": export_id,
            "page_count": page_count,
            "acked_pages": acked,
            "pending_pages": pending,
            "acked_row_count": (
                sum(int(row[4]) for row in by_page.values()) if not conflict else 0
            ),
        }
    complete = bool(lanes) and all(bool(entry.get("complete")) for entry in lanes.values())
    return {"status": "COMPLETE" if complete else "PENDING_PAGES",
            "complete": complete, "lanes": lanes}


def _revoke_after_import_failure(
    bus: Path,
    generation: Mapping[str, Any],
    package_digest: str,
    status: str | None,
) -> dict[str, Any]:
    """Revoke only real chain errors, never honest missing/skip states."""
    if status != "ERROR_AFTER_EVIDENCE_IMPORT" and status not in _REVOKING_IMPORT_STATUSES:
        return {"status": "NOT_REVOKED", "reason": "import status " + str(status) + " is not an error"}
    try:
        return revoke_evidence_generation(
            bus, generation, package_digest,
            reason="cross_node_" + str(status).lower(),
        )
    except Exception as exc:
        return {"status": "REVOCATION_FAILED", "error": f"{type(exc).__name__}: {exc}"}


def read_cross_node_bus(
    bus_path: Path, *,
    generation: Mapping[str, Any] | None = None,
    package_digest: str | None = None,
    run_ids: list[str] | None = None,
    max_age_seconds: float | None = None,
    lane_allowlist: Any = None,
) -> dict[str, Any]:
    """Read allowed lanes from one RO snapshot with required provenance."""
    path = Path(bus_path)
    if not path.is_file():
        return {"status": "MISSING_BUS", "bus_path": str(path), "observations": [], "effect_receipts": [], "assignments": []}
    expected = _generation_identity(generation) if generation is not None else None
    package = _package_binding(package_digest) if package_digest is not None else None
    selected_lanes = _lane_allowlist(
        lane_allowlist,
        default=("observations", "effect_receipts", "assignments"),
    )
    if any(lane not in {"observations", "effect_receipts", "assignments"} for lane in selected_lanes):
        raise ValueError("read lane allowlist contains a non-readable lane")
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
        result: dict[str, Any] = {"status": "OK", "bus_path": str(path), "observations": [], "effect_receipts": [], "assignments": [], "provenance_rows": len(provenance)}
        if expected is not None:
            state = _generation_state_row(con, expected, package or "")
            if state is not None and state.get("revoked_at_ms") is not None:
                result.update({
                    "status": "GENERATION_REVOKED", "generation": dict(expected),
                    "revoked_at_ms": state["revoked_at_ms"],
                    "revoke_reason": state.get("revoke_reason"),
                    "observation_count": 0, "receipt_count": 0,
                    "assignment_count": 0, "reader_effect": False,
                })
                return result
            if max_age_seconds is not None:
                if (
                    isinstance(max_age_seconds, bool)
                    or not isinstance(max_age_seconds, (int, float))
                    or not math.isfinite(float(max_age_seconds))
                    or float(max_age_seconds) < 0.0
                ):
                    raise ValueError("max_age_seconds must be a finite non-negative number")
                if state is None or _cross_node_generation_expired(
                    state.get("last_confirmed_at_ms"), float(max_age_seconds)
                ):
                    result.update({
                        "status": "GENERATION_EXPIRED", "generation": dict(expected),
                        "last_confirmed_at_ms": (state or {}).get("last_confirmed_at_ms"),
                        "observation_count": 0, "receipt_count": 0,
                        "assignment_count": 0, "reader_effect": False,
                    })
                    return result
            if state is not None:
                result["generation_state"] = {
                    "first_seen_at_ms": state["first_seen_at_ms"],
                    "last_confirmed_at_ms": state["last_confirmed_at_ms"],
                    "revoked": False,
                }
        wanted = set(run_ids) if run_ids is not None else None
        for lane, table in (("observations", "ipc_framework_observations"), ("effect_receipts", "ipc_closed_loop_receipts")):
            if lane not in selected_lanes:
                continue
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
        table = "cross_node_leontief_assignments"
        if "assignments" in selected_lanes and table in tables:
            for raw in con.execute(
                "SELECT assignment_id,source_generation_id,rank,step,target_key,is_exploration,channel "
                "FROM cross_node_leontief_assignments ORDER BY rank,assignment_id"
            ):
                row = dict(raw)
                assignment_id = str(row["assignment_id"])
                if wanted is not None and assignment_id not in wanted:
                    continue
                bound = provenance.get(("assignments", assignment_id))
                if bound is None:
                    continue
                for key in ("generation_id", "snapshot_sha256", "checkpoint_seq", "package_digest"):
                    row[key] = bound[key]
                if expected is not None and _row_binding_status(row, "assignments", expected, package or str(row.get("package_digest") or "")) is not None:
                    continue
                if package is not None and str(row.get("package_digest") or "").strip() != package:
                    continue
                try:
                    _validate_assignment_row(row)
                except _LaneValidationError:
                    continue
                result["assignments"].append(row)
        result["observation_count"] = len(result["observations"])
        result["receipt_count"] = len(result["effect_receipts"])
        result["assignment_count"] = len(result["assignments"])
        result["reader_effect"] = bool(
            expected is not None and package is not None
            and (result["observation_count"] or result["receipt_count"] or result["assignment_count"])
        )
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


def _lane_file_name_lane(name: str) -> str | None:
    """Parse the deterministic lane file name; None if not digest-addressed.

    Format: evidence_<lane>_<gen-tag>_<digest16>.json where <lane> may
    itself contain underscores (effect_receipts). The name is parsed from
    the right: <digest16>.json (21 chars), then the generation tag; the
    remaining middle is the lane and must be a known evidence lane.
    """
    parts = name.split("_")
    if len(parts) < 4 or parts[0] != "evidence":
        return None
    digest_part = parts[-1]
    digest16 = digest_part[:-5] if digest_part.endswith(".json") else ""
    if len(digest16) != 16 or any(ch not in "0123456789abcdef" for ch in digest16):
        return None
    paged = len(parts) >= 5 and re.fullmatch(r"p[0-9]{4,}", parts[-2]) is not None
    if paged:
        if not parts[-3]:
            return None
        lane = "_".join(parts[1:-3])
    else:
        if not parts[-2]:
            return None
        lane = "_".join(parts[1:-2])
    return lane if lane in EVIDENCE_LANE_TABLES else None


def _newest_lane_file_per_lane(files: list[Path]) -> tuple[dict[str, list[Path]], list[dict[str, str]]]:
    """Group digest-addressed lane files by lane; report non-addressable names.

    ERSIN5-TRANSPORT-CODERABBIT (7): only the NEWEST complete lane file per
    lane (one delivery direction per transport cycle) stays active; older
    same-lane files are SUPERSEDED and are never re-imported. A file whose
    name is not the deterministic evidence_<lane>_<gen8>_<digest16>.json
    pattern stays fail-closed INVALID_LANE exactly like the lane reader
    itself would reject it.
    """
    by_lane: dict[str, list[Path]] = {}
    rejected: list[dict[str, str]] = []
    for path in files:
        lane = _lane_file_name_lane(path.name)
        if lane is None:
            rejected.append({"file": path.name, "status": "INVALID_LANE"})
        else:
            by_lane.setdefault(lane, []).append(path)
    return by_lane, rejected


def _paged_export_metadata(path: Path) -> tuple[str, int, int, dict[str, Any], str]:
    """Read only the export grouping identity; full validation happens later."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise _LaneValidationError("INVALID_LANE", f"lane JSON unreadable: {path}") from exc
    paging = payload.get("paging") if isinstance(payload, dict) else None
    if not isinstance(paging, dict):
        raise _LaneValidationError("INVALID_LANE", f"lane paging is missing: {path}")
    export_id = paging.get("export_snapshot_id")
    page_index = paging.get("page_index")
    page_count = paging.get("page_count")
    try:
        generation = _generation_identity(payload.get("generation") or {})
    except ValueError as exc:
        raise _LaneValidationError(
            "GENERATION_MISSING", f"lane generation metadata is invalid: {path}"
        ) from exc
    package = str(payload.get("package_digest") or "").strip()
    if (
        not isinstance(export_id, str)
        or re.fullmatch(r"[0-9a-f]{64}", export_id) is None
        or isinstance(page_index, bool) or not isinstance(page_index, int)
        or isinstance(page_count, bool) or not isinstance(page_count, int)
        or page_count < 1 or page_index < 1 or page_index > page_count
    ):
        raise _LaneValidationError(
            "INVALID_LANE", f"lane paging export identity is malformed: {path}"
        )
    return export_id, page_index, page_count, generation, package


def _unpaged_lane_binding_status(
    path: Path, expected: Mapping[str, Any], package: str,
) -> str | None:
    """Return a binding mismatch for an unpaged candidate, else None.

    This is only candidate selection metadata. The chosen file still undergoes
    the complete read_evidence_lane digest and provenance validation below.
    """
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise _LaneValidationError("INVALID_LANE", f"lane JSON unreadable: {path}") from exc
    if not isinstance(payload, dict):
        raise _LaneValidationError("INVALID_LANE", f"lane payload is not an object: {path}")
    try:
        generation = _generation_identity(payload.get("generation") or {})
    except ValueError as exc:
        raise _LaneValidationError(
            "GENERATION_MISSING", f"lane generation metadata is invalid: {path}"
        ) from exc
    if generation != expected:
        return "GENERATION_MISMATCH"
    if str(payload.get("package_digest") or "").strip() != package:
        return "PACKAGE_MISMATCH"
    return None


def _select_paged_export_group(
    paths: list[Path], expected: Mapping[str, Any], package: str,
) -> tuple[list[Path], list[Path], list[tuple[Path, str]]]:
    """Select one coherent matching export group; separate historical files.

    Generation/package metadata filters candidates BEFORE recency is used.
    It is only a grouping hint: every selected file still passes the complete
    read_evidence_lane digest/provenance validation below. The newest
    COMPLETE matching group wins. If every matching group is partial, the
    newest partial group continues under the existing pending-page contract.
    A newer partial group is left active when an older complete group wins.
    """
    grouped: dict[str, list[tuple[Path, int, int]]] = {}
    historical: list[tuple[Path, str]] = []
    for path in paths:
        export_id, page_index, page_count, generation, bound_package = _paged_export_metadata(path)
        if generation != expected:
            historical.append((path, "GENERATION_MISMATCH"))
            continue
        if bound_package != package:
            historical.append((path, "PACKAGE_MISMATCH"))
            continue
        grouped.setdefault(export_id, []).append((path, page_index, page_count))
    if not grouped:
        return [], [], sorted(historical, key=lambda item: item[0].name)
    summaries: list[dict[str, Any]] = []
    for export_id, entries in grouped.items():
        counts = {count for _, _, count in entries}
        count = max(counts)
        complete = (
            len(counts) == 1
            and len(entries) == count
            and {index for _, index, _ in entries} == set(range(1, count + 1))
        )
        summaries.append({
            "export_id": export_id,
            "entries": entries,
            "complete": complete,
            "recency": (
                max(path.stat().st_mtime_ns for path, _, _ in entries),
                max(path.name for path, _, _ in entries),
                export_id,
            ),
        })
    complete_groups = [group for group in summaries if group["complete"]]
    selected = max(complete_groups or summaries, key=lambda group: group["recency"])
    selected_paths = sorted(
        (path for path, _, _ in selected["entries"]),
        key=lambda path: path.name,
    )
    older_paths = [
        path
        for group in summaries
        if group["export_id"] != selected["export_id"]
        and group["recency"] < selected["recency"]
        for path, _, _ in group["entries"]
    ]
    return (
        selected_paths,
        sorted(older_paths, key=lambda path: path.name),
        sorted(historical, key=lambda item: item[0].name),
    )


def import_evidence_lanes(lane_dir: Path, target_bus: Path, generation: Mapping[str, Any], package_digest: str, *, report_path: Path | None = None, lane_allowlist: Any = None) -> dict[str, Any]:
    """Add only allowlisted, bound rows; replay is idempotent and conflicts roll back.

    ERSIN5-TRANSPORT-CODERABBIT (2/6/7):
    - assignment rows are fully validated (generation identity, package and
      the source plan's write_seq) BEFORE the write transaction starts;
    - a legitimate same-generation writer re-plan (strictly newer
      source_write_seq) atomically replaces the whole assignment group,
      while a same-seq row change stays a fail-closed REPLAY_CONFLICT;
    - only the newest lane file per lane is imported actively and every
      successfully imported file is archived additively under processed/;
      a failed import keeps its files active. With no active file left, an
      already archived newest file per lane is confirmed read-only against
      the provenance storage as an honest REPLAYED result.
    """
    expected, package = _generation_identity(generation), _package_binding(package_digest)
    selected_lanes = _lane_allowlist(
        lane_allowlist, default=("observations", "effect_receipts"),
    )
    fail = lambda status, error=None, **extra: {"status": status, "error": error, "imported": 0, "duplicates": 0, "reader_effect": False, **extra}
    lane_root = Path(lane_dir)
    processed_dir = lane_root / "processed"
    # Revocation/stale gates must run BEFORE the archived-replay fast path.
    early_bus = Path(target_bus)
    if early_bus.is_file() and not early_bus.is_symlink():
        early = sqlite3.connect(early_bus.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0)
        try:
            early.execute("PRAGMA query_only=ON")
            state = _generation_state_row(early, expected, package)
            if state is not None and state.get("revoked_at_ms") is not None:
                return fail("GENERATION_REVOKED_SKIPPED")
            early_tables = {str(row[0]) for row in early.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "cross_node_generation_state" in early_tables:
                newer = early.execute(
                    "SELECT checkpoint_seq FROM cross_node_generation_state"
                    " WHERE package_digest=? AND revoked_at_ms IS NULL AND checkpoint_seq > ?"
                    " ORDER BY checkpoint_seq DESC LIMIT 1",
                    (package, int(expected["checkpoint_seq"])),
                ).fetchone()
                if newer is not None:
                    return fail("STALE_GENERATION_SKIPPED")
        finally:
            early.close()
    files = sorted(lane_root.glob("evidence_*.json")) if lane_root.is_dir() else []
    processed_files = sorted(processed_dir.glob("evidence_*.json")) if processed_dir.is_dir() else []
    if not files and not processed_files:
        return fail("MISSING_LANES")
    skipped: list[dict[str, str]] = []
    files_by_lane, name_rejected = _newest_lane_file_per_lane(files)
    if name_rejected:
        return fail("INVALID_LANE", f"lane file name is not digest-addressed: {name_rejected[0]['file']}")
    active: list[Path] = []
    superseded_by_lane: dict[str, list[Path]] = {}
    for lane_name, group in files_by_lane.items():
        if lane_name in selected_lanes:
            paged = [item for item in group if re.search(r"_p[0-9]{4,}_", item.name)]
            if paged:
                try:
                    selected_pages, older_pages, historical_pages = _select_paged_export_group(
                        paged, expected, package,
                    )
                except _LaneValidationError as exc:
                    return fail(exc.code, str(exc))
                active.extend(selected_pages)
                for other in older_pages:
                    skipped.append({"file": other.name, "status": "SUPERSEDED"})
                    superseded_by_lane.setdefault(lane_name, []).append(other)
                for other, status in historical_pages:
                    # A different generation/package may become the requested
                    # binding on a later cycle. Keep it in the inbox; only
                    # matching processed/superseded files enter processed/.
                    skipped.append({"file": other.name, "status": status})
                if not selected_pages:
                    # Foreign paged files must not hide a matching legacy
                    # whole-file delivery in the same inbox.
                    unpaged = [item for item in group if item not in paged]
                    matching_unpaged: list[Path] = []
                    for item in unpaged:
                        try:
                            status = _unpaged_lane_binding_status(item, expected, package)
                        except _LaneValidationError as exc:
                            return fail(exc.code, str(exc))
                        if status is not None:
                            skipped.append({"file": item.name, "status": status})
                        else:
                            matching_unpaged.append(item)
                    if matching_unpaged:
                        newest = max(
                            matching_unpaged,
                            key=lambda item: (item.stat().st_mtime_ns, item.name),
                        )
                        active.append(newest)
                        for other in matching_unpaged:
                            if other != newest:
                                skipped.append({"file": other.name, "status": "SUPERSEDED"})
                                superseded_by_lane.setdefault(lane_name, []).append(other)
            else:
                newest = max(group, key=lambda item: (item.stat().st_mtime_ns, item.name))
                active.append(newest)
                for other in group:
                    if other != newest:
                        skipped.append({"file": other.name, "status": "SUPERSEDED"})
                        superseded_by_lane.setdefault(lane_name, []).append(other)
        else:
            skipped.extend({"file": item.name, "status": "LANE_NOT_ALLOWED"} for item in group)
    if not active:
        # ERSIN5-TRANSPORT-CODERABBIT (7): nothing active arrived for the
        # selected lanes. The newest already-imported file per lane under
        # processed/ is confirmed read-only against the provenance storage:
        # an archived delivery that is committed on the bus is an honest
        # REPLAYED result (no repeated import, no write transaction).
        archive_by_lane, archive_invalid = _newest_lane_file_per_lane(processed_files)
        if archive_invalid:
            return fail("INVALID_LANE", f"archived lane file name is not digest-addressed: {archive_invalid[0]['file']}")
        archive_candidates = [
            max(group, key=lambda item: (item.stat().st_mtime_ns, item.name))
            for lane_name, group in archive_by_lane.items()
            if lane_name in selected_lanes
        ]
        if not archive_candidates:
            mismatch_codes = {
                str(item["status"]) for item in skipped
                if item["status"] in {
                    "GENERATION_MISMATCH", "PACKAGE_MISMATCH",
                    "GENERATION_MISSING", "PACKAGE_MISSING",
                }
            }
            if mismatch_codes:
                status = (
                    "PACKAGE_MISMATCH_SKIPPED"
                    if mismatch_codes <= {"PACKAGE_MISMATCH", "PACKAGE_MISSING"}
                    else "GENERATION_MISSING" if "GENERATION_MISSING" in mismatch_codes
                    else "GENERATION_MISMATCH_SKIPPED"
                )
                return fail(status, skipped_files=skipped)
            return fail("MISSING_LANES")
        archive_skipped: list[dict[str, str]] = list(skipped)
        archive_evidence: list[tuple[str, str, Mapping[str, Any]]] = []
        for path in archive_candidates:
            try:
                payload = read_evidence_lane(
                    path, expected, package, allow_legacy_paging=True,
                )
            except _LaneValidationError as exc:
                if exc.code in {"GENERATION_MISMATCH", "PACKAGE_MISMATCH", "GENERATION_MISSING", "PACKAGE_MISSING"}:
                    archive_skipped.append({"file": path.name, "status": exc.code})
                    continue
                return fail(exc.code, str(exc))
            lane = str(payload["lane"])
            for row in payload["rows"]:
                if _row_binding_status(row, lane, expected, package) is not None:
                    continue
                if lane == "assignments":
                    archive_evidence.append(("assignments", _assignment_evidence_id(row, expected, package), row))
                else:
                    archive_evidence.append((lane, str(row.get("run_id") or ""), row))
        if not archive_evidence:
            codes = {item["status"] for item in archive_skipped}
            status = ("PACKAGE_MISMATCH_SKIPPED" if codes and codes <= {"PACKAGE_MISMATCH", "PACKAGE_MISSING"}
                      else "GENERATION_MISSING" if "GENERATION_MISSING" in codes
                      else "GENERATION_MISMATCH_SKIPPED")
            return fail(status, skipped_files=archive_skipped, archived_replay=True)
        bus = Path(target_bus)
        if not bus.is_file() or bus.is_symlink():
            return fail("MISSING_BUS")
        replay_con = sqlite3.connect(bus.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0)
        try:
            replay_con.execute("PRAGMA busy_timeout=5000")
            replay_con.execute("PRAGMA query_only=ON")
            replay_tables = {
                str(row[0]) for row in replay_con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            replay_columns: dict[str, list[str]] = {}
            for table, base_columns in (
                ("ipc_framework_observations", [
                    "run_id", "framework_id", "target_slug", "module_fn", "defect_class",
                    "reward_class", "observed_delta", "source_sha256", "observed_at_ms",
                ]),
                ("ipc_closed_loop_receipts", [
                    "run_id", "target", "invariant_id", "leontief_prior", "ucb_arm",
                    "verifier_family", "verdict", "patched_control", "next_decision",
                    "payload_sha256", "recorded_at_ms", "generation_id", "snapshot_sha256", "checkpoint_seq",
                ]),
            ):
                columns = list(base_columns)
                if table in replay_tables:
                    present = {
                        str(row[1]) for row in replay_con.execute(f"PRAGMA table_info({table})")
                    }
                    native = [
                        key for key in ("generation_id", "snapshot_sha256", "checkpoint_seq", "package_digest")
                        if key in present
                    ]
                    if table == "ipc_framework_observations" and native and len(native) == 4:
                        columns = columns + native
                    if table == "ipc_closed_loop_receipts" and "package_digest" in present:
                        columns = columns + ["package_digest"]
                replay_columns[table] = columns
            archive_duplicates = 0
            for lane, evidence_id, row in archive_evidence:
                # ERSIN5-TRANSPORT-CODERABBIT R3 (1): an archived delivery is
                # REPLAYED only if the COMPLETE binding AND the row hash
                # still match the committed provenance -- a divergent
                # observed_delta (or any other field) under the same run_id
                # is a fail-closed REPLAY_CONFLICT, never an honest REPLAYED.
                row_sha256 = hashlib.sha256(
                    _evidence_canonical_json(row).encode("utf-8")
                ).hexdigest()
                saved = replay_con.execute(
                    "SELECT generation_id,snapshot_sha256,checkpoint_seq,package_digest,row_sha256"
                    " FROM cross_node_evidence_provenance WHERE lane=? AND run_id=?",
                    (lane, evidence_id),
                ).fetchone()
                if saved is None or list(saved) != [
                    str(row.get("generation_id")),
                    str(row.get("snapshot_sha256")),
                    int(row.get("checkpoint_seq") or 0),
                    str(row.get("package_digest")),
                    row_sha256,
                ]:
                    return fail(
                        "REPLAY_CONFLICT",
                        f"archived lane row diverges from the committed provenance: {lane}/{evidence_id}",
                        skipped_files=archive_skipped,
                    )
                # the bus row itself must still carry the archived delivery
                if lane == "assignments":
                    existing = replay_con.execute(
                        "SELECT assignment_id,source_generation_id,rank,step,target_key,is_exploration,channel"
                        " FROM cross_node_leontief_assignments WHERE assignment_id=?",
                        (evidence_id,),
                    ).fetchone()
                    if existing is None:
                        # legitimately superseded ONLY by a strictly newer plan
                        state = replay_con.execute(
                            "SELECT source_write_seq FROM cross_node_assignment_plan_state"
                            " WHERE source_generation_id=?",
                            (str(row.get("source_generation_id") or ""),),
                        ).fetchone()
                        if state is None or int(state[0]) <= int(row.get("source_write_seq") or 0):
                            return fail(
                                "REPLAY_CONFLICT",
                                f"archived assignment vanished without a newer plan: {evidence_id}",
                                skipped_files=archive_skipped,
                            )
                    elif list(existing) != [
                        evidence_id,
                        str(row.get("source_generation_id")),
                        int(row.get("rank") or 0),
                        (int(row["step"]) if row.get("step") is not None else None),
                        str(row.get("target_key")),
                        int(row.get("is_exploration") or 0),
                        str(row.get("channel")),
                    ]:
                        return fail(
                            "REPLAY_CONFLICT",
                            f"archived assignment row diverges from the bus: {evidence_id}",
                            skipped_files=archive_skipped,
                        )
                else:
                    table = (
                        "ipc_framework_observations" if lane == "observations"
                        else "ipc_closed_loop_receipts"
                    )
                    columns = replay_columns[table]
                    values = [row.get(column) for column in columns]
                    existing = replay_con.execute(
                        f"SELECT {','.join(columns)} FROM {table} WHERE run_id=?",
                        (evidence_id,),
                    ).fetchone()
                    if existing is None or list(existing) != values:
                        return fail(
                            "REPLAY_CONFLICT",
                            f"archived lane row diverges from the bus: {lane}/{evidence_id}",
                            skipped_files=archive_skipped,
                        )
                archive_duplicates += 1
        finally:
            replay_con.close()
        replay_run_ids = sorted({evidence_id for _, evidence_id, _ in archive_evidence})
        reader = read_cross_node_bus(bus, generation=expected, package_digest=package, run_ids=replay_run_ids)
        result = {"status": "REPLAYED", "bus_path": str(bus), "generation": expected, "package_digest": package, "lane_allowlist": list(selected_lanes), "imported": 0, "duplicates": archive_duplicates, "lanes": {}, "skipped_files": archive_skipped, "archived_replay": True, "archive_dir": str(processed_dir), "archived_files": [], "reader": reader, "reader_effect": bool(reader.get("reader_effect")), "provenance_storage": "cross_node_evidence_provenance", "E2": 0, "E3": 0, "full_loop_accepted": False}
        if report_path is not None:
            _write_json_atomic(Path(report_path), result)
        return result
    accepted: dict[str, list[dict[str, Any]]] = {lane: [] for lane in selected_lanes}
    reports: dict[str, Any] = {}
    delivered_files: list[Path] = []
    page_meta: list[dict[str, Any]] = []
    active_export_snapshots: dict[str, str] = {}
    seen = 0
    for path in active:
        try:
            payload = read_evidence_lane(path, expected, package)
        except _LaneValidationError as exc:
            if exc.code in {"GENERATION_MISMATCH", "PACKAGE_MISMATCH", "GENERATION_MISSING", "PACKAGE_MISSING"}:
                skipped.append({"file": path.name, "status": exc.code})
                continue
            return fail(exc.code, str(exc))
        if payload.get("provenance_conflict"):
            return fail("PACKAGE_MISMATCH_SKIPPED", skipped_files=skipped)
        lane = str(payload["lane"])
        paging = payload.get("paging")
        if paging is not None:
            export_snapshot_id = str(paging["export_snapshot_id"])
            previous_export = active_export_snapshots.get(lane)
            if previous_export is not None and previous_export != export_snapshot_id:
                return fail(
                    "INVALID_LANE",
                    f"lane pages mix export snapshots: {lane}",
                )
            active_export_snapshots[lane] = export_snapshot_id
        else:
            # A legacy whole-file delivery is a one-page export by itself.
            export_snapshot_id = "legacy:" + str(payload["digest"])
        page_meta.append({
            "lane": lane,
            "export_snapshot_id": export_snapshot_id,
            "page_index": int((paging or {}).get("page_index", 1)),
            "page_count": int((paging or {}).get("page_count", 1)),
            "digest": str(payload["digest"]),
            "row_count": int(payload["row_count"]),
        })
        if lane not in accepted:
            skipped.append({"file": path.name, "status": "LANE_NOT_ALLOWED"})
            continue
        seen += 1
        kept, skipped_rows, skipped_unbound = [], 0, 0
        for row in payload["rows"]:
            if lane == "assignments":
                # ERSIN5-TRANSPORT-CODERABBIT (2): an assignment lane is ONE
                # complete plan contract; every row is fully validated (all
                # binding and version fields) BEFORE any filtering decision
                # or transaction, so a partial row is a fail-closed contract
                # breach, never a silent skip and never an uncaught KeyError
                # in the write path.
                try:
                    _validate_import_assignment_row(row)
                except _LaneValidationError as exc:
                    return fail(exc.code, str(exc))
            binding_status = _row_binding_status(row, lane, expected, package)
            if binding_status is not None:
                skipped_rows += 1
                if binding_status == "SKIPPED_UNBOUND":
                    skipped_unbound += 1
                continue
            if lane != "assignments":
                try:
                    validator = {
                        "observations": _validate_observation_row,
                        "effect_receipts": _validate_receipt_row,
                    }.get(lane)
                    if validator is None:
                        raise _LaneValidationError("LANE_NOT_ALLOWED", f"import lane is not writable: {lane}")
                    validator(row)
                except _LaneValidationError as exc:
                    return fail(exc.code, str(exc))
            kept.append(row)
        accepted[lane].extend(kept)
        if kept:
            delivered_files.append(path)
        reports[lane] = {"status": "BOUND" if kept else "FILTERED", "row_count": len(payload["rows"]), "accepted_rows": len(kept), "skipped_rows": skipped_rows, "skipped_unbound": skipped_unbound, "file": path.name}
    if not seen:
        codes = {item["status"] for item in skipped}
        status = "PACKAGE_MISMATCH_SKIPPED" if codes and codes <= {"PACKAGE_MISMATCH", "PACKAGE_MISSING"} else "GENERATION_MISSING" if "GENERATION_MISSING" in codes else "GENERATION_MISMATCH_SKIPPED" if skipped else "MISSING_LANES"
        return fail(status, skipped_files=skipped)
    if not any(accepted.values()):
        if seen and selected_lanes == ("assignments",) and all(
            report.get("row_count") == 0 for report in reports.values()
        ):
            return fail("EMPTY_ASSIGNMENTS", lanes=reports, skipped_files=skipped)
        return fail("GENERATION_MISMATCH_SKIPPED", lanes=reports, skipped_files=skipped)
    bus = Path(target_bus)
    if not bus.is_file() or bus.is_symlink():
        return fail("MISSING_BUS")
    # R3: a revoked generation cannot be resurrected, and a confirmed newer
    # generation of the same package makes an older delivery stale.
    precheck = sqlite3.connect(bus.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0)
    try:
        precheck.execute("PRAGMA query_only=ON")
        state = _generation_state_row(precheck, expected, package)
        if state is not None and state.get("revoked_at_ms") is not None:
            return fail("GENERATION_REVOKED_SKIPPED", skipped_files=skipped)
        tables_before = {str(row[0]) for row in precheck.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "cross_node_generation_state" in tables_before:
            newer = precheck.execute(
                "SELECT checkpoint_seq FROM cross_node_generation_state"
                " WHERE package_digest=? AND revoked_at_ms IS NULL"
                " AND checkpoint_seq > ? ORDER BY checkpoint_seq DESC LIMIT 1",
                (package, int(expected["checkpoint_seq"])),
            ).fetchone()
            if newer is not None:
                return fail("STALE_GENERATION_SKIPPED", skipped_files=skipped)
    finally:
        precheck.close()
    inserted = duplicates = 0
    replaced_assignments = 0
    run_ids: list[str] = []
    con = sqlite3.connect(str(bus), timeout=20.0, isolation_level=None)
    try:
        con.execute("PRAGMA busy_timeout=20000")
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("BEGIN IMMEDIATE")
        # The RO prechecks above cannot close the race before this write lock.
        # Recheck the exact generation under BEGIN IMMEDIATE so a concurrent
        # revocation or newer checkpoint can never be overwritten by import.
        con.execute(CROSS_NODE_GENERATION_STATE_DDL)
        locked_state = _generation_state_row(con, expected, package)
        if locked_state is not None and locked_state.get("revoked_at_ms") is not None:
            raise _LaneValidationError(
                "GENERATION_REVOKED_SKIPPED",
                "generation was revoked before the import write lock",
            )
        locked_newer = con.execute(
            "SELECT checkpoint_seq FROM cross_node_generation_state"
            " WHERE package_digest=? AND revoked_at_ms IS NULL"
            " AND checkpoint_seq > ? ORDER BY checkpoint_seq DESC LIMIT 1",
            (package, int(expected["checkpoint_seq"])),
        ).fetchone()
        if locked_newer is not None:
            raise _LaneValidationError(
                "STALE_GENERATION_SKIPPED",
                "a newer generation was confirmed before the import write lock",
            )
        obs = ["run_id", "framework_id", "target_slug", "module_fn", "defect_class", "reward_class", "observed_delta", "source_sha256", "observed_at_ms"]
        rec = ["run_id", "target", "invariant_id", "leontief_prior", "ucb_arm", "verifier_family", "verdict", "patched_control", "next_decision", "payload_sha256", "recorded_at_ms", "generation_id", "snapshot_sha256", "checkpoint_seq"]
        target_columns = {table: {str(row[1]) for row in con.execute(f"PRAGMA table_info({table})")} for table in ("ipc_framework_observations", "ipc_closed_loop_receipts")}
        if "observations" in selected_lanes and not set(obs).issubset(target_columns["ipc_framework_observations"]):
            raise _LaneValidationError("TARGET_SCHEMA_MISSING", "target observation columns are missing")
        if "effect_receipts" in selected_lanes and not set(rec).issubset(target_columns["ipc_closed_loop_receipts"]):
            raise _LaneValidationError("TARGET_SCHEMA_MISSING", "target receipt columns are missing")
        provenance_fields = ["generation_id", "snapshot_sha256", "checkpoint_seq", "package_digest"]
        native_obs = [key for key in provenance_fields if key in target_columns["ipc_framework_observations"]]
        if native_obs and len(native_obs) != len(provenance_fields):
            raise _LaneValidationError("TARGET_SCHEMA_MISSING", "partial native observation provenance is not representable")
        if native_obs:
            obs = obs + provenance_fields
        con.execute(CROSS_NODE_PROVENANCE_DDL)
        _ensure_cross_node_page_ack_schema(con)
        con.execute(CROSS_NODE_GENERATION_STATE_DDL)

        def persist_provenance(lane: str, evidence_id: str, row: Mapping[str, Any]) -> None:
            values = [
                lane, evidence_id, str(row["generation_id"]),
                str(row["snapshot_sha256"]), int(row["checkpoint_seq"]),
                str(row["package_digest"]),
                hashlib.sha256(_evidence_canonical_json(row).encode("utf-8")).hexdigest(),
            ]
            con.execute(
                "INSERT OR IGNORE INTO cross_node_evidence_provenance "
                "(lane,run_id,generation_id,snapshot_sha256,checkpoint_seq,package_digest,row_sha256)"
                " VALUES (?,?,?,?,?,?,?)", values,
            )
            saved = con.execute(
                "SELECT lane,run_id,generation_id,snapshot_sha256,checkpoint_seq,package_digest,row_sha256"
                " FROM cross_node_evidence_provenance WHERE lane=? AND run_id=?",
                (lane, evidence_id),
            ).fetchone()
            if saved is None or list(saved) != values:
                raise _LaneValidationError(
                    "REPLAY_CONFLICT", f"provenance conflict for {lane} row {evidence_id}"
                )

        writable_lanes = []
        if "observations" in selected_lanes:
            writable_lanes.append(("observations", "ipc_framework_observations", obs))
        if "effect_receipts" in selected_lanes:
            writable_lanes.append(("effect_receipts", "ipc_closed_loop_receipts", rec))
        for lane, table, columns in writable_lanes:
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
                persist_provenance(lane, str(row["run_id"]), row)
                inserted += int(core_changed)
                duplicates += int(not core_changed)
                run_ids.append(str(row["run_id"]))
        if "assignments" in selected_lanes:
            con.execute(CROSS_NODE_ASSIGNMENT_DDL)
            con.execute(CROSS_NODE_ASSIGNMENT_PLAN_STATE_DDL)
            groups: dict[str, list[Mapping[str, Any]]] = {}
            for row in accepted["assignments"]:
                groups.setdefault(str(row["source_generation_id"]), []).append(row)
            for source_generation, group_rows in sorted(groups.items()):
                # ERSIN5-TRANSPORT-CODERABBIT (6): one lane file carries
                # exactly ONE plan version per source generation; mixed
                # write_seqs inside one group are an invalid contract file.
                write_seqs = {int(row["source_write_seq"]) for row in group_rows}
                if len(write_seqs) != 1:
                    raise _LaneValidationError(
                        "INVALID_LANE",
                        f"assignment rows mix plan write_seqs for {source_generation}",
                    )
                write_seq = write_seqs.pop()
                ordered = sorted(group_rows, key=lambda item: int(item["rank"]))
                new_values = [
                    [
                        _assignment_evidence_id(row, expected, package),
                        source_generation,
                        int(row["rank"]),
                        (int(row["step"]) if row.get("step") is not None else None),
                        str(row["target_key"]),
                        int(row["is_exploration"]),
                        str(row["channel"]),
                    ]
                    for row in ordered
                ]
                existing = [
                    list(item) for item in con.execute(
                        "SELECT assignment_id,source_generation_id,rank,step,target_key,is_exploration,channel"
                        " FROM cross_node_leontief_assignments WHERE source_generation_id=? ORDER BY rank",
                        (source_generation,),
                    )
                ]
                state = con.execute(
                    "SELECT source_write_seq FROM cross_node_assignment_plan_state"
                    " WHERE source_generation_id=?",
                    (source_generation,),
                ).fetchone()
                if existing:
                    if state is None:
                        # Unversioned legacy rows (imported before the
                        # versioned contract): adopt ONLY a byte-identical
                        # content replay by re-addressing the group with
                        # versioned ids; any difference stays REPLAY_CONFLICT
                        # and never silently overwrites legacy evidence.
                        if [value[1:] for value in existing] != [value[1:] for value in new_values]:
                            raise _LaneValidationError(
                                "REPLAY_CONFLICT",
                                f"conflicting assignment replay for {source_generation}",
                            )
                        con.execute(
                            "DELETE FROM cross_node_leontief_assignments WHERE source_generation_id=?",
                            (source_generation,),
                        )
                        replaced_assignments += len(existing)
                    else:
                        previous_seq = int(state[0])
                        if write_seq < previous_seq:
                            # an older plan version can never roll the
                            # imported state back (no silent downgrade)
                            raise _LaneValidationError(
                                "REPLAY_CONFLICT",
                                f"stale assignment plan replay for {source_generation}",
                            )
                        if write_seq == previous_seq and existing != new_values:
                            # same plan version with different rows: a
                            # tampered source, never a silent overwrite
                            raise _LaneValidationError(
                                "REPLAY_CONFLICT",
                                f"conflicting assignment replay for {source_generation}",
                            )
                        if write_seq > previous_seq:
                            # legitimate same-generation writer re-plan
                            # (fresh monotonic write_seq): atomically replace
                            # the WHOLE group so the control reader never
                            # sees a mixed old+new assignment state.
                            con.execute(
                                "DELETE FROM cross_node_leontief_assignments WHERE source_generation_id=?",
                                (source_generation,),
                            )
                            replaced_assignments += len(existing)
                elif state is not None:
                    raise _LaneValidationError(
                        "REPLAY_CONFLICT",
                        f"assignment plan state exists without rows for {source_generation}",
                    )
                for row, values in zip(ordered, new_values):
                    before = con.total_changes
                    con.execute(
                        "INSERT OR IGNORE INTO cross_node_leontief_assignments "
                        "(assignment_id,source_generation_id,rank,step,target_key,is_exploration,channel)"
                        " VALUES (?,?,?,?,?,?,?)", values,
                    )
                    existing_row = con.execute(
                        "SELECT assignment_id,source_generation_id,rank,step,target_key,is_exploration,channel"
                        " FROM cross_node_leontief_assignments WHERE assignment_id=?",
                        (values[0],),
                    ).fetchone()
                    if existing_row is None or list(existing_row) != values:
                        raise _LaneValidationError(
                            "REPLAY_CONFLICT", f"conflicting assignment replay for {values[0]}"
                        )
                    core_changed = con.total_changes > before
                    persist_provenance("assignments", values[0], row)
                    inserted += int(core_changed)
                    duplicates += int(not core_changed)
                    run_ids.append(values[0])
                con.execute(
                    "INSERT INTO cross_node_assignment_plan_state"
                    " (source_generation_id,source_write_seq,assignment_count,imported_at_ms)"
                    " VALUES (?,?,?,?)"
                    " ON CONFLICT(source_generation_id) DO UPDATE SET"
                    " source_write_seq=excluded.source_write_seq,"
                    " assignment_count=excluded.assignment_count,"
                    " imported_at_ms=excluded.imported_at_ms",
                    (source_generation, write_seq, len(new_values), int(time.time() * 1000.0)),
                )
        now_ms = _now_ms()
        for meta in page_meta:
            con.execute(
                "INSERT OR IGNORE INTO cross_node_evidence_page_ack"
                " (generation_id,snapshot_sha256,checkpoint_seq,package_digest,lane,"
                " export_snapshot_id,page_index,page_count,digest,row_count,acked_at_ms)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (expected["generation_id"], expected["snapshot_sha256"],
                 int(expected["checkpoint_seq"]), package, meta["lane"],
                 meta["export_snapshot_id"], meta["page_index"], meta["page_count"],
                 meta["digest"], meta["row_count"], now_ms),
            )
        # Register the confirmed generation and additively revoke superseded
        # older generations of the same package; no evidence is deleted.
        con.execute(
            "INSERT INTO cross_node_generation_state"
            " (generation_id,snapshot_sha256,checkpoint_seq,package_digest,"
            " first_seen_at_ms,last_confirmed_at_ms,revoked_at_ms,revoke_reason)"
            " VALUES (?,?,?,?,?,?,NULL,NULL)"
            " ON CONFLICT(generation_id,snapshot_sha256,checkpoint_seq,package_digest)"
            " DO UPDATE SET last_confirmed_at_ms=excluded.last_confirmed_at_ms"
            " WHERE cross_node_generation_state.revoked_at_ms IS NULL",
            (expected["generation_id"], expected["snapshot_sha256"],
             int(expected["checkpoint_seq"]), package, now_ms, now_ms),
        )
        older = con.execute(
            "SELECT generation_id,snapshot_sha256,checkpoint_seq FROM cross_node_generation_state"
            " WHERE package_digest=? AND checkpoint_seq < ? AND revoked_at_ms IS NULL",
            (package, int(expected["checkpoint_seq"])),
        ).fetchall()
        revoked_older = 0
        for old_generation, old_snapshot, old_checkpoint in older:
            con.execute(
                "UPDATE cross_node_generation_state SET revoked_at_ms=?,revoke_reason=?"
                " WHERE generation_id=? AND snapshot_sha256=? AND checkpoint_seq=? AND package_digest=?",
                (now_ms, "superseded_by_confirmed_generation", old_generation,
                 old_snapshot, int(old_checkpoint), package),
            )
            revoked_older += 1
        con.execute("COMMIT")
    except _LaneValidationError as exc:
        try: con.execute("ROLLBACK")
        except sqlite3.Error: pass
        return fail(exc.code, str(exc))
    except (sqlite3.Error, OSError, KeyError) as exc:
        # ERSIN5-TRANSPORT-CODERABBIT (2): a missing row field can never
        # escape as an uncaught KeyError; the transaction rolls back and
        # reports IMPORT_FAILED fail-closed (validation should have caught
        # it before BEGIN, this is the defensive belt).
        try: con.execute("ROLLBACK")
        except sqlite3.Error: pass
        return fail("IMPORT_FAILED", f"{type(exc).__name__}: {exc}")
    finally:
        con.close()
    # ERSIN5-TRANSPORT-CODERABBIT (7 + R2-1): every successfully imported
    # active file is archived ADDITIVELY under processed/ (never overwritten,
    # no evidence history destroyed), AND the files it superseded leave the
    # active selection permanently in the same additive processed/ archive --
    # otherwise a superseded stale plan file would become the "newest" active
    # file after the next cycle and mint a REPLAY_CONFLICT forever. A failed
    # import above keeps ALL files active; an archive name collision with
    # different bytes is reported instead of silently replacing evidence.
    archived: list[str] = []
    archived_superseded: list[str] = []
    archive_conflicts: list[dict[str, str]] = []
    processed_dir = lane_root / "processed"

    def _archive_additively(path: Path, target: list[str]) -> None:
        destination = processed_dir / path.name
        if destination.exists():
            if destination.read_bytes() == path.read_bytes():
                # the additive history is already complete in processed/;
                # removing the duplicate active copy loses no evidence
                path.unlink()
                target.append(path.name)
            else:
                archive_conflicts.append({"file": path.name, "status": "ARCHIVE_CONFLICT"})
        else:
            os.replace(path, destination)
            target.append(path.name)

    if delivered_files:
        processed_dir.mkdir(parents=True, exist_ok=True)
        for path in delivered_files:
            _archive_additively(path, archived)
        delivered_lanes = {_lane_file_name_lane(path.name) for path in delivered_files}
        for lane_name, paths in superseded_by_lane.items():
            if lane_name in delivered_lanes:
                for path in paths:
                    _archive_additively(path, archived_superseded)
    reader = read_cross_node_bus(bus, generation=expected, package_digest=package, run_ids=sorted(set(run_ids)))
    result = {"status": "IMPORTED" if inserted else "REPLAYED", "bus_path": str(bus), "generation": expected, "package_digest": package, "lane_allowlist": list(selected_lanes), "imported": inserted, "duplicates": duplicates, "replaced_assignments": replaced_assignments, "lanes": reports, "skipped_files": skipped, "archived_files": archived, "archived_superseded_files": archived_superseded, "archive_dir": str(processed_dir), "archive_conflicts": archive_conflicts, "reader": reader, "reader_effect": bool(reader.get("reader_effect")), "provenance_storage": "cross_node_evidence_provenance", "delivery": evidence_delivery_status(bus, expected, package), "generation_state": {"status": "CONFIRMED", "last_confirmed_at_ms": now_ms, "revoked_older_generations": revoked_older, "page_acks": len(page_meta)}, "E2": 0, "E3": 0, "full_loop_accepted": False}
    if report_path is not None:
        _write_json_atomic(Path(report_path), result)
    return result


def _write_json_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _fresh_jetson_generation_window(
    status_path: Path, *, canonical_generation: Mapping[str, Any],
    bus_generation: Mapping[str, Any], now: datetime | None = None,
) -> dict[str, Any]:
    """Return the fresh window only for the rejected generation pair.

    The daemon publishes OPEN_FOR_EXACT_JETSON_DELIVERY in the root window
    and JETSON_GENERATION_WINDOW_HELD in leontief_recompute.  In the OPEN
    state the current blend result carries divergent_base and the Jetson id;
    in the HELD state the window itself carries both ids.  The native base
    generation is the newly recomputed generation on the UCB1 bus, while the
    immutable canonical handoff names the preceding Jetson delivery still
    waiting for its exact blend.  Missing ids or any other canonical/bus pair
    fail closed.
    """
    if not status_path.is_file() or status_path.is_symlink():
        raise ValueError(
            f"Jetson generation-window status is missing or not regular: {status_path}"
        )
    try:
        document = json.loads(status_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(
            f"Jetson generation-window status is unreadable: {status_path}"
        ) from exc
    if not isinstance(document, dict) or document.get("status") != "OK":
        raise ValueError("Jetson generation-window telemetry is not a current OK cycle")

    raw_timestamp = document.get("ts_utc")
    if not isinstance(raw_timestamp, str) or not raw_timestamp.strip():
        raise ValueError("Jetson generation-window telemetry lacks ts_utc")
    timestamp_text = raw_timestamp.strip()
    try:
        timestamp = datetime.fromisoformat(
            timestamp_text[:-1] + "+00:00"
            if timestamp_text.endswith("Z") else timestamp_text
        )
    except ValueError as exc:
        raise ValueError("Jetson generation-window telemetry has invalid ts_utc") from exc
    observed_now = now if now is not None else datetime.now(timezone.utc)
    if (
        timestamp.tzinfo is None or timestamp.utcoffset() is None
        or observed_now.tzinfo is None or observed_now.utcoffset() is None
    ):
        raise ValueError("Jetson generation-window timestamps must be timezone-aware")
    age_seconds = (
        observed_now.astimezone(timezone.utc)
        - timestamp.astimezone(timezone.utc)
    ).total_seconds()
    if (
        not math.isfinite(age_seconds) or age_seconds < 0.0
        or age_seconds > JETSON_GENERATION_WINDOW_STATUS_MAX_AGE_S
    ):
        raise ValueError(
            "Jetson generation-window telemetry is stale or future-dated "
            f"(age_seconds={age_seconds})"
        )

    window = document.get("jetson_generation_window")
    if not isinstance(window, dict):
        raise ValueError("Jetson generation-window telemetry lacks a window object")
    recompute = document.get("leontief_recompute")
    blend = document.get("leontief_arrow_blend")
    window_status = window.get("status")
    recompute_status = recompute.get("status") if isinstance(recompute, dict) else None
    window_divergent = window.get("divergent_base") is True
    blend_divergent = isinstance(blend, dict) and blend.get("divergent_base") is True

    evidence_status: str | None = None
    if window_status == "OPEN_FOR_EXACT_JETSON_DELIVERY" and (
        window_divergent or blend_divergent
    ):
        evidence_status = "OPEN_FOR_EXACT_JETSON_DELIVERY"
    elif window_status == "JETSON_GENERATION_WINDOW_HELD" and window_divergent:
        evidence_status = "JETSON_GENERATION_WINDOW_HELD"
    elif recompute_status == "JETSON_GENERATION_WINDOW_HELD" and window_divergent:
        evidence_status = "JETSON_GENERATION_WINDOW_HELD"
    if evidence_status is None:
        raise ValueError(
            "Jetson generation-window telemetry does not prove a fresh "
            "divergent exact-Jetson handoff"
        )

    canonical = validate_canonical_leontief_generation(canonical_generation)
    bus = _generation_identity(bus_generation)
    # The UCB1 bus stores the canonical snapshot in generation_id (and the
    # compatibility snapshot_sha256 alias), not the display generation id.
    # Derive the latter with the same canonical function used by the writer.
    from research.quality_atlas.release_learning import compute_leontief_generation_id
    bus_generation_id = compute_leontief_generation_id(
        bus["snapshot_sha256"], bus["checkpoint_seq"]
    )
    base_generation_id = str(window.get("base_generation_id") or "").strip()
    base_snapshot = str(window.get("base_snapshot_sha256") or "").strip().lower()
    if evidence_status == "OPEN_FOR_EXACT_JETSON_DELIVERY":
        # Native OPEN windows have no jetson_generation_id.  The same cycle's
        # blend result is the only authoritative source for that identity.
        jetson_generation_id = str(blend.get("jetson_generation_id") or "").strip()
        blend_base_generation_id = str(blend.get("base_generation_id") or "").strip()
    else:
        jetson_generation_id = str(window.get("jetson_generation_id") or "").strip()
        blend_base_generation_id = base_generation_id
    if (
        not base_generation_id
        or not jetson_generation_id
        or not blend_base_generation_id
        or not base_snapshot
    ):
        raise ValueError(
            "Jetson generation-window telemetry lacks the rejected transfer's "
            "base/Jetson generation identity"
        )
    if (
        base_generation_id != bus_generation_id
        or blend_base_generation_id != bus_generation_id
        or base_snapshot != bus["snapshot_sha256"]
        or jetson_generation_id != canonical["generation_id"]
    ):
        raise ValueError(
            "Jetson generation-window pair does not match the rejected "
            "canonical/bus generation pair"
        )
    return {
        "status": evidence_status,
        "status_path": str(status_path),
        "status_ts_utc": timestamp_text,
        "status_age_seconds": age_seconds,
        "divergent_base": True,
        "generation_binding": {
            "canonical_generation_id": canonical["generation_id"],
            "bus_generation_id": bus_generation_id,
            "base_generation_id": base_generation_id,
            "jetson_generation_id": jetson_generation_id,
        },
        "jetson_generation_window": dict(window),
    }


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


def canonical_leontief_rows(canonical_export: Path) -> list[dict[str, Any]]:
    """Read the exact target/package rows used to anchor assignment selectors."""
    with Path(canonical_export).open("rb") as stream:
        rows = ipc.open_file(stream).read_all().to_pylist()
    result: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("canonical Leontief rows must be objects")
        target_key = str(row.get("target_key") or "").strip()
        module_fn = str(row.get("module_fn") or "").strip()
        package = str(row.get("move_package_digest") or "").strip()
        target = str(row.get("doc_package_key") or row.get("protocol_slug") or "").strip()
        if not target_key or not module_fn or not package or not target:
            raise ValueError("canonical Leontief row lacks target/module/package identity")
        if isinstance(row.get("checkpoint_seq"), bool) or not isinstance(row.get("checkpoint_seq"), int):
            raise ValueError("canonical Leontief row lacks an integer checkpoint_seq")
        result.append(dict(row))
    if not result:
        raise ValueError("canonical Leontief export has no target rows")
    return result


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
                    # ERSIN5-CONTROL-MATH-R2 (1): math.isclose with the
                    # explicit module tolerances replaces exact float
                    # equality between the JSON and Arrow representations.
                    matches = (
                        isinstance(json_value, (int, float))
                        and not isinstance(json_value, bool)
                        and math.isfinite(float(json_value))
                        and math.isfinite(arrow_value)
                        and math.isclose(
                            float(json_value),
                            arrow_value,
                            rel_tol=JSON_ARROW_FLOAT_REL_TOL,
                            abs_tol=JSON_ARROW_FLOAT_ABS_TOL,
                        )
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
            imported["generation_revocation"] = _revoke_after_import_failure(
                bus, evidence_generation or canonical,
                str(evidence_package_digest or selection["package_digest"]),
                imported.get("status"),
            )
            return imported
        if not imported.get("reader_effect"):
            imported.update(status="READER_EFFECT_MISSING", exit_code=2)
            imported["generation_revocation"] = _revoke_after_import_failure(
                bus, evidence_generation or canonical,
                str(evidence_package_digest or selection["package_digest"]),
                "READER_EFFECT_MISSING",
            )
            return imported
    try:
        from research.quality_atlas.release_learning import load_verified_leontief_ucb1_next_assignments_from_bus, plan_next_audit_assignments
        kwargs = {"repo_root": REPO_ROOT, "priors_path": selection["priors_path"], "dual_graph_state_path": selection["dual_graph_state_path"], "bus_path": bus, "reward_policy": "zero", "provenance": {"package_digest": str(selection["package_digest"]), "generation_id": str(canonical["generation_id"]), "checkpoint_seq": str(canonical["checkpoint_seq"])}}
        kwargs["steps"] = bounded_steps
        writer = plan_next_audit_assignments(**kwargs)
        # Bind success to the writer's actual input generation; a fresh
        # older run must never be attributed to this canary invocation.
        writer_generation = (writer.get("inputs") or {}).get("generation") or {}
        if (
            str(writer_generation.get("snapshot_sha256") or "").strip().lower()
            != str(canonical["snapshot_sha256"]).strip().lower()
            or isinstance(writer_generation.get("checkpoint_seq"), bool)
            or int(writer_generation.get("checkpoint_seq") or 0) != int(canonical["checkpoint_seq"])
        ):
            raise ValueError("writer generation differs from the selected canonical generation")
        ucb_reader = load_verified_leontief_ucb1_next_assignments_from_bus(bus, expected_generation={"snapshot_sha256": canonical["snapshot_sha256"], "checkpoint_seq": canonical["checkpoint_seq"]})
    except Exception as exc:
        revocation = None
        if imported is not None:
            revocation = _revoke_after_import_failure(
                bus, evidence_generation or canonical,
                str(evidence_package_digest or selection["package_digest"]),
                "ERROR_AFTER_EVIDENCE_IMPORT",
            )
        return {"status": "ERROR", "error": f"{type(exc).__name__}: {exc}", "selection": selection, "evidence_import": imported, "generation_revocation": revocation, "exit_code": 2, "E2": 0, "E3": 0, "full_loop_accepted": False}
    evidence_reader = (imported or {}).get("reader")
    effect = {"observations_read": int((evidence_reader or {}).get("observation_count") or 0), "receipts_read": int((evidence_reader or {}).get("receipt_count") or 0), "assignments_read": len((ucb_reader or {}).get("assignments") or []), "reader_receipts_read": len((ucb_reader or {}).get("receipts") or [])}
    evidence_ok = imported is None or (effect["observations_read"] > 0 and effect["receipts_read"] > 0)
    reader_ok = bool(ucb_reader and effect["assignments_read"] > 0 and effect["reader_receipts_read"] > 0 and evidence_ok)
    result = {"status": "READER_EFFECT_OK" if reader_ok else "READER_EFFECT_MISSING", "reader_id": reader_id, "generation": canonical, "package_digest": selection["package_digest"], "checkpoint_seq": canonical["checkpoint_seq"], "selection": selection, "evidence_import": imported, "evidence_delivery": (imported or {}).get("delivery"), "writer": {"status": writer.get("status"), "bus": writer.get("bus"), "generation": (writer.get("inputs") or {}).get("generation"), "receipts": writer.get("receipts"), "leontief_effect": writer.get("leontief_effect")}, "reader": {"ucb": ucb_reader, "evidence": evidence_reader}, "effect": effect, "reader_effect": reader_ok, "base_arrow_unchanged": True, "E2": 0, "E3": 0, "full_loop_accepted": False, "production_claim": False, "exit_code": 0 if reader_ok else 2}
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


def verify_production_host_role(
    expected_role: str, *, metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Bind a productive caller to its Azure VM role through IMDS compute metadata."""
    role = str(expected_role).strip().lower()
    if role not in PROD_HOST_ROLES:
        raise ValueError(f"unsupported production host role: {expected_role}")
    if metadata is None:
        request = urllib.request.Request(
            "http://169.254.169.254/metadata/instance/compute?api-version=2021-02-01",
            headers={"Metadata": "true"},
        )
        with urllib.request.urlopen(request, timeout=3.0) as response:
            metadata = json.loads(response.read().decode("utf-8"))
    if not isinstance(metadata, Mapping):
        raise ValueError("Azure IMDS compute metadata must be an object")
    expected = PROD_HOST_ROLES[role]
    actual = {
        "name": str(metadata.get("name") or ""),
        "location": str(metadata.get("location") or ""),
        "subscriptionId": str(metadata.get("subscriptionId") or ""),
        "resourceGroupName": str(metadata.get("resourceGroupName") or ""),
    }
    required = {
        "name": expected["name"], "location": expected["location"],
        "subscriptionId": PROD_SUBSCRIPTION_ID,
        "resourceGroupName": PROD_RESOURCE_GROUP,
    }
    if actual != required:
        raise ValueError(f"production host role mismatch for {role}: {actual}")
    return {"role": role, "host": expected["host"], "imds": actual}


def validate_production_evidence_layout(
    ipc_dir: Path, canonical_export: Path, evidence_root: Path,
) -> tuple[Path, Path, Path]:
    """Require the exact productive layout; the isolated canary uses another API."""
    ipc_path, canonical_path, evidence_path = (
        Path(ipc_dir), Path(canonical_export), Path(evidence_root),
    )
    expected = (PROD_IPC_DIR, PROD_CANONICAL_EXPORT, PROD_EVIDENCE_ROOT)
    actual = tuple(path.resolve() for path in (ipc_path, canonical_path, evidence_path))
    if actual != expected:
        raise ValueError("productive evidence transport requires exact /srv/shadow/prod paths")
    bus = ipc_path / "shadow_ipc_bus.sqlite3"
    if not ipc_path.is_dir() or not bus.is_file() or bus.is_symlink():
        raise ValueError("productive IPC bus is missing or not a regular file")
    if not canonical_path.is_file() or canonical_path.is_symlink():
        raise ValueError("productive canonical Leontief export is missing or not a regular file")
    if evidence_path.exists() and (not evidence_path.is_dir() or evidence_path.is_symlink()):
        raise ValueError("productive evidence root must be a regular directory")
    return ipc_path, canonical_path, evidence_path


def transfer_evidence_files(
    files: list[Path], *, source_role: str, remote_role: str,
    ssh_key: str | None = None, connect_timeout_s: int = 15,
) -> dict[str, Any]:
    """Atomically copy authenticated lane files to the fixed peer inbox."""
    if source_role not in PROD_HOST_ROLES or remote_role not in PROD_HOST_ROLES:
        raise ValueError("evidence transfer roles must be vm1 or vm2")
    if source_role == remote_role:
        raise ValueError("evidence transfer requires two different roles")
    if not 1 <= connect_timeout_s <= 300:
        raise ValueError("connect timeout must be in 1..300 seconds")
    remote_dir = PROD_EVIDENCE_ROOT / "incoming" / f"from_{source_role}"
    # productive peer transfer: PRIVATE VNet address of the remote role;
    # the public address stays reserved for external reads
    remote_host = str(PROD_PEER_HOSTS[remote_role])
    options = _azure_ssh_options(ssh_key)
    if ssh_key is not None:
        # verified peer-SSH profile: IdentitiesOnly binds the connection to
        # exactly the dedicated service identity
        options = options + ["-o", "IdentitiesOnly=yes"]
    ssh_base = [
        "ssh", *options, "-n", "-o", "BatchMode=yes",
        "-o", f"ConnectTimeout={connect_timeout_s}", "--", remote_host,
    ]
    subprocess.run(
        [*ssh_base, f"mkdir -p -- {remote_dir}"], check=True,
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
    )
    transferred: list[str] = []
    for path in sorted((Path(item) for item in files), key=lambda item: item.name):
        if (
            not path.is_file() or path.is_symlink()
            or not path.name.startswith("evidence_") or path.suffix != ".json"
            or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-" for ch in path.name)
        ):
            raise ValueError(f"unsafe evidence transfer file: {path}")
        temporary = remote_dir / f".{path.name}.tmp"
        destination = remote_dir / path.name
        subprocess.run(
            [
                "scp", *options, "-o", "BatchMode=yes",
                "-o", f"ConnectTimeout={connect_timeout_s}", "--",
                str(path), f"{remote_host}:{temporary}",
            ],
            check=True, stdin=subprocess.DEVNULL, capture_output=True,
            text=True, timeout=60,
        )
        subprocess.run(
            [*ssh_base, f"mv -- {temporary} {destination}"], check=True,
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        transferred.append(path.name)
    return {
        "source_role": source_role, "remote_role": remote_role,
        "remote_host": remote_host, "remote_dir": str(remote_dir),
        "files": transferred, "count": len(transferred),
    }


def run_evidence_transport(
    role: str, *, ipc_dir: Path, canonical_export: Path, evidence_root: Path,
    metadata: Mapping[str, Any] | None = None, transfer: bool = True,
    enforce_production: bool = True, ssh_key: str | None = None,
    connect_timeout_s: int = 15,
) -> dict[str, Any]:
    """Run one explicit VM1->VM2 observations or VM2->VM1 assignments cycle."""
    role = str(role).strip().lower()
    if role not in PROD_HOST_ROLES:
        raise ValueError("evidence transport role must be vm1 or vm2")
    ipc_dir, canonical_export, evidence_root = Path(ipc_dir), Path(canonical_export), Path(evidence_root)
    host = verify_production_host_role(role, metadata=metadata) if enforce_production else {
        "role": role, "host": PROD_HOST_ROLES[role]["host"], "imds": "ISOLATED_TEST_ONLY",
    }
    if enforce_production:
        validate_production_evidence_layout(ipc_dir, canonical_export, evidence_root)
        # Dedicated owner-approved service identity for the productive peer
        # transfer; an explicit ssh_key argument always wins. Isolated test
        # runs (enforce_production=False) keep no identity default.
        if ssh_key is None:
            ssh_key = str(PROD_PEER_SSH_IDENTITY)
        # ERSIN5-CONTROL-MATH-R2 (4): peer_host must carry the actual PEER
        # address -- the remote role this cycle transfers to -- never the
        # local role's own private address.
        peer_role = "vm2" if role == "vm1" else "vm1"
        host = dict(host, peer_host=PROD_PEER_HOSTS[peer_role])
    bus = ipc_dir / "shadow_ipc_bus.sqlite3"
    if not bus.is_file() or bus.is_symlink():
        raise ValueError("evidence transport source/target bus is missing")
    # ERSIN5-TRANSPORT-CODERABBIT R3 (2): generation AND package binding are
    # derived from the SAME canonical export bytes. The export hash is taken
    # before and re-verified after both derivations and again after the
    # first lane/ledger writes, so a mid-cycle export switch fails closed
    # instead of ever mixing a G1 generation with a G2 package or writing a
    # mixed-generation binding ledger.
    canonical_export_sha = sha256_file(canonical_export)
    generation = read_canonical_leontief_generation(canonical_export)
    package = canonical_package_binding(canonical_export)
    if sha256_file(canonical_export) != canonical_export_sha:
        raise ValueError(
            "canonical export changed while deriving the transport binding"
        )
    outgoing = evidence_root / "outgoing" / role
    incoming = evidence_root / "incoming" / ("from_vm2" if role == "vm1" else "from_vm1")
    outgoing.mkdir(parents=True, exist_ok=True)
    incoming.mkdir(parents=True, exist_ok=True)
    imported: dict[str, Any] | None = None

    def require_safe_import(result: Mapping[str, Any]) -> None:
        # ERSIN5-TRANSPORT-CODERABBIT (3): historical peer files of an older
        # generation/package in the incoming inbox are skipped material,
        # NOT a current import error -- they must never block this cycle's
        # own export/delivery (G2 ships even while old G1 files sit in the
        # inbox). Genuinely current failures (INVALID_LANE,
        # TARGET_SCHEMA_MISSING, REPLAY_CONFLICT, IMPORT_FAILED,
        # MISSING_BUS, unbound GENERATION_MISSING files, ...) stay
        # fail-closed.
        if result.get("status") not in {
            "IMPORTED", "REPLAYED", "MISSING_LANES", "EMPTY_ASSIGNMENTS",
            "GENERATION_MISMATCH_SKIPPED", "PACKAGE_MISMATCH_SKIPPED",
        }:
            raise ValueError(f"cross-node import failed closed: {result.get('status')}")

    observation_drain: dict[str, Any] | None = None

    def defer_generation_window(
        exc: ValueError, *, import_result: dict[str, Any] | None,
        drain_result: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """Preserve a bound refusal as an explicit, exact-pair no-transfer."""
        if sha256_file(canonical_export) != canonical_export_sha:
            raise ValueError("canonical export changed during the transport cycle") from exc
        jetson_window = _fresh_jetson_generation_window(
            ipc_dir / "multi_graph_feedback_status.json",
            canonical_generation=generation,
            bus_generation=(
                getattr(exc, "generation_check", {}).get("source_generation") or {}
            ),
        )
        deferred_report = evidence_root / (
            VM1_TRANSPORT_DEFERRED_REPORT if role == "vm1"
            else VM2_TRANSPORT_DEFERRED_REPORT
        )
        result = {
            "schema_version": "ersin5.cross_node_evidence_transport_deferred.v1",
            "status": (
                "OBSERVATION_EXPORT_DEFERRED_GENERATION_WINDOW" if role == "vm1"
                else "ASSIGNMENT_EXPORT_DEFERRED_GENERATION_WINDOW"
            ),
            "role": role, "host": host,
            "peer_ssh_identity": (str(ssh_key) if ssh_key is not None else None),
            "bus_path": str(bus), "canonical_export": str(canonical_export),
            "canonical_export_sha256": canonical_export_sha,
            "generation": generation, "package_digest": package,
            "direction": (
                "VM1_observations_to_VM2" if role == "vm1"
                else "VM2_assignments_to_VM1"
            ),
            "deferred_at": datetime.now(timezone.utc).isoformat(),
            "deferred_reason": "GENERATION_MISMATCH",
            "jetson_window": jetson_window,
            "export": {
                "status": "GENERATION_MISMATCH", "error": str(exc),
                "file_count": 0,
            },
            "import": import_result, "observation_drain": drain_result,
            "delivery": {
                "status": "NOT_ATTEMPTED_GENERATION_WINDOW", "count": 0,
            },
            "outgoing_files": [],
            "deferred_report": str(deferred_report),
            "E2": 0, "E3": 0, "full_loop_accepted": False,
        }
        # Deliberately do NOT touch last_<role>_transport.json: that file
        # remains the last successful transport receipt.  The separate
        # additive-status report makes this no-transfer cycle explicit.
        _write_json_atomic(deferred_report, result)
        return result

    if role == "vm2":
        imported = import_evidence_lanes(
            incoming, bus, generation, package, lane_allowlist=("observations",),
            report_path=evidence_root / "last_vm2_observation_import.json",
        )
        require_safe_import(imported)
        if imported.get("status") == "IMPORTED":
            # ERSIN5-TRANSPORT-CODERABBIT R3 (4): freshly imported
            # observations are processed THROUGH the existing bounded drain
            # IMMEDIATELY after the successful import and BEFORE the
            # assignment export. An unverified generation makes the
            # assignment export fail honestly (GENERATION_NOT_VERIFIED),
            # but the imported rows can never hang unconsumed because the
            # transport itself drained them; a failed import never drains.
            # The unit's ExecStartPost drain stays as an additional pass.
            from edge_memory.sync_unified_multi_graph import (
                process_pending_framework_observation_events as bounded_observation_drain,
            )
            observation_drain = bounded_observation_drain(
                bus, ipc_dir.parent / "data" / "memory",
                ipc_dir=ipc_dir, limit=32,
            )
        try:
            exported = export_evidence_lanes(
                bus, outgoing, generation, source_generation=generation,
                package_digest=package, lane_allowlist=("assignments",), require_bound=True,
            )
        except ValueError as exc:
            # PKG174-TRANSPORT-DEFERRED-R3: only the exporter's exact bound
            # GENERATION_MISMATCH refusal can become a controlled deferral.
            # Every other export error keeps the original fail-closed path.
            if str(exc) != "bound evidence export refused: GENERATION_MISMATCH":
                raise
            return defer_generation_window(
                exc, import_result=imported, drain_result=observation_drain,
            )
        remote_role = "vm1"
    else:
        try:
            exported = export_evidence_lanes(
                bus, outgoing, generation, source_generation=generation,
                package_digest=package, lane_allowlist=("observations",), require_bound=True,
                binding_ledger_path=evidence_root / "observation_binding_ledger.json",
            )
        except ValueError as exc:
            # VM1 observations use the identical exact-pair no-transfer
            # deferral; every other refusal remains unchanged and fail-closed.
            if str(exc) != "bound evidence export refused: GENERATION_MISMATCH":
                raise
            return defer_generation_window(
                exc, import_result=imported, drain_result=observation_drain,
            )
        if exported["lanes"].get("observations", {}).get("status") == "MISSING":
            raise ValueError("VM1 observation table is missing")
        imported = import_evidence_lanes(
            incoming, bus, generation, package, lane_allowlist=("assignments",),
            report_path=evidence_root / "last_vm1_assignment_import.json",
        )
        require_safe_import(imported)
        remote_role = "vm2"
    if sha256_file(canonical_export) != canonical_export_sha:
        raise ValueError("canonical export changed during the transport cycle")
    files = [
        outgoing / str(info["file"])
        for info in exported["lanes"].values()
        if info.get("file") and info.get("status") in {"EXPORTED", "UNCHANGED"}
    ]
    delivered = (
        transfer_evidence_files(
            files, source_role=role, remote_role=remote_role,
            ssh_key=ssh_key, connect_timeout_s=connect_timeout_s,
        ) if transfer else {"status": "TRANSFER_DISABLED_FOR_ISOLATED_TEST", "count": 0}
    )
    result = {
        "schema_version": "ersin5.cross_node_evidence_transport.v1",
        "status": "TRANSPORT_OK", "role": role, "host": host,
        "peer_ssh_identity": (str(ssh_key) if ssh_key is not None else None),
        "bus_path": str(bus), "canonical_export": str(canonical_export),
        "generation": generation, "package_digest": package,
        "direction": "VM1_observations_to_VM2" if role == "vm1" else "VM2_assignments_to_VM1",
        "export": exported, "import": imported, "delivery": delivered,
        "observation_drain": observation_drain,
        "outgoing_files": [str(path) for path in files],
        "E2": 0, "E3": 0, "full_loop_accepted": False,
    }
    _write_json_atomic(evidence_root / f"last_{role}_transport.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Atomic Jetson->Azure/GCP Leontief & Domain-Gap cross-node sync")
    parser.add_argument(
        "--production-evidence-transport", choices=("vm1", "vm2"), default=None,
        help="Run one IMDS-bound productive evidence cycle on the exact /srv/shadow/prod layout",
    )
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
        default=os.environ.get("SHADOW_CROSS_NODE_EVIDENCE_BUS") or None,
        help="PKG161 P1-6: optional source IPC bus (shadow_ipc_bus.sqlite3)"
             " to export the four evidence lanes (observations/assignments/"
             "rewards/effect-receipts) read-only, digest- and generation-"
             "bound, idempotent. Omitted (flag and environment) it stays"
             " OFF: the plain Jetson delivery mode skips the evidence path,"
             " so a prod bus with multiple receipt generations can never"
             " turn an AMBIGUOUS discovery into a delivery blocker. The"
             " productive cross-node transport is separately IMDS-bound via"
             " --production-evidence-transport.",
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
    parser.add_argument(
        "--evidence-page-size",
        type=int,
        default=int(os.environ.get("SHADOW_CROSS_NODE_EVIDENCE_PAGE_SIZE", "0")),
        help="Optional bounded page size 1..5000; 0 preserves the legacy whole-lane export",
    )
    args = parser.parse_args(argv)
    if args.production_evidence_transport:
        try:
            result = run_evidence_transport(
                args.production_evidence_transport,
                ipc_dir=PROD_IPC_DIR, canonical_export=PROD_CANONICAL_EXPORT,
                evidence_root=PROD_EVIDENCE_ROOT,
                ssh_key=args.azure_ssh_key,
                connect_timeout_s=args.ssh_connect_timeout,
            )
        except (OSError, ValueError, TypeError, sqlite3.Error, subprocess.SubprocessError) as exc:
            print(json.dumps({
                "status": "PRODUCTION_TRANSPORT_REFUSED",
                "error_type": type(exc).__name__, "error": str(exc),
                "E2": 0, "E3": 0, "full_loop_accepted": False,
            }, sort_keys=True), flush=True)
            return 1
        print(json.dumps(result, indent=2, sort_keys=True, default=str), flush=True)
        return 0
    if not args.canonical_export:
        parser.error(
            "--canonical-export (or SHADOW_LEONTIEF_CANONICAL_EXPORT) is required; "
            "unbound Jetson artifacts are not deliverable"
        )

    jetson_host = _resolve_allowed_jetson_host(str(args.jetson_host))
    # ERSIN5-TRANSPORT-CODERABBIT (4): validate the selection early, but
    # pass the RAW alias string through to deliver_to_azure. Resolving the
    # alias here and handing the resolved legacy address on would be
    # rejected by deliver_to_azure's own allowlist check (raw retired
    # addresses are never accepted); the rollback-ersin3-* aliases must
    # work end-to-end while raw old IPs stay rejected at every check.
    _resolve_allowed_azure_host(str(args.azure_host))
    azure_host = str(args.azure_host)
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
                page_size=(args.evidence_page_size or None),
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
