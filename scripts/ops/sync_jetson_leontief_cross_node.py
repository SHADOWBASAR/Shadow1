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


def _evidence_canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def export_evidence_lanes(
    ipc_bus: Path, out_dir: Path, generation: Mapping[str, Any]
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
        source_generation: dict[str, Any] | None = None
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
                    source_generation = dict(gen_row)
        if generation_schema_error is not None:
            generation_check = {
                "status": "GENERATION_SCHEMA_MISMATCH",
                "reason": generation_schema_error,
            }
        elif source_generation is None:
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
            str(source_generation.get("snapshot_sha256") or "").strip().lower()
            != str(generation.get("snapshot_sha256") or "").strip().lower()
            or int(source_generation.get("checkpoint_seq") or 0) != int(generation.get("checkpoint_seq") or 0)
        ):
            generation_check = {
                "status": "GENERATION_MISMATCH",
                "reason": "the source bus's newest generation differs from the passed"
                          " canonical generation; lanes are exported as observed and marked",
                "source_generation": source_generation,
            }
        else:
            generation_check = {"status": "BOUND", "source_generation": source_generation}

        generation_identity = {
            "generation_id": str(generation.get("generation_id") or ""),
            "snapshot_sha256": str(generation.get("snapshot_sha256") or ""),
            "checkpoint_seq": int(generation.get("checkpoint_seq") or 0),
        }
        # full identity base for content addressing (rows + generation)
        identity_base = (
            generation_identity["generation_id"]
            + "|" + generation_identity["snapshot_sha256"]
            + "|" + str(generation_identity["checkpoint_seq"])
        )
        gen_tag = (
            (generation_identity["snapshot_sha256"] or generation_identity["generation_id"] or "unbound")[:8]
        )
        for lane, query in EVIDENCE_LANE_TABLES.items():
            table = query.split(" FROM ", 1)[1].split(" ", 1)[0].strip()
            if table not in tables:
                lanes[lane] = {"status": "MISSING", "reason": f"{table} not present on the source bus"}
                continue
            rows = [dict(r) for r in con.execute(query)]
            # Once a source generation exists (or its schema is malformed), the
            # complete generation_check is content-addressed too.  Otherwise a
            # BOUND -> GENERATION_MISMATCH transition with identical rows would
            # overwrite the prior lane under the same digest.  The absent-table
            # UNBOUND case retains the legacy identity+rows digest for additive
            # backwards compatibility; there is no source identity to bind yet.
            digest_material = identity_base + "|"
            if generation_check["status"] != "UNBOUND":
                digest_material += _evidence_canonical_json(generation_check) + "|"
            digest_material += _evidence_canonical_json(rows)
            digest = hashlib.sha256(digest_material.encode("utf-8")).hexdigest()
            payload = {
                "lane": lane,
                "generation": dict(generation_identity),
                "generation_check": dict(generation_check),
                "row_count": len(rows),
                "digest": digest,
                "rows": rows,
            }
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
            evidence_lanes = export_evidence_lanes(
                Path(args.evidence_bus), stage_dir, canonical_generation
            )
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
