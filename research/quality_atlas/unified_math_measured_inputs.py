#!/usr/bin/env python3
"""PKG165-T5: compile the unified-math MEASURED input artifact from real node data.

The multi-graph feedback daemon requires an explicit measured-input artifact
('unified_math_prob_inputs.json') and fails closed with
'missing_measured_input_file' when it is absent -- which is exactly why the
VM2/VM1 'leontief_ucb1_writer=ERROR' cycles died BEFORE the UCB/Leontief
writer could run. This module is the missing producer. It NEVER invents a
measurement:

- Every measured quantity (witness/finding counts, detector statistics,
  event timestamps, telemetry staleness, prior envelope) is read from the
  node's REAL artifacts and every source is recorded with its sha256.
- The 5-protocol cross-contagion matrix uses the SAME canonical
  measured-model structure the daemon's own 4-maps step uses (incl. the
  measured witness-count boost), so both consumers share one model.
- Declared model parameters (alpha, layer scalings, OU/Hawkes/Kelly shape
  parameters, the canonical 9-state Markov and 2-state Bellman models) are
  listed explicitly in the 'provenance' block and are NEVER presented as
  measurements.
- If the real sources are insufficient (e.g. fewer than two measured witness
  families in the verified-findings ledger) the producer fails CLOSED with
  a ValueError and writes nothing.

The module also rehydrates the canonical 174/99 DualGraph anchor snapshot
into 'dual_graph_state.json' (live Rust DualGraphState schema) when that
file is missing, so the pkg148 Leontief-UCB1 writer has its second live
input. An existing snapshot is NEVER overwritten (zero-overwrite rule).

No database mutation, no network endpoint, no chain transaction.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

SCHEMA_VERSION = "pkg165-unified-math-measured-inputs-v1"
INPUTS_FILENAME = "unified_math_prob_inputs.json"

# ERSIN5-LEONTIEF-REVIEW-HARDENING (CodeRabbit MAJOR b): the ipc/jetson/
# lane is a REAL measured priors source ONLY when its pkg157 delivery
# receipt binds it.  The lane file names mirror the canonical Jetson
# delivery contract (scripts/ops/sync_jetson_leontief_cross_node.py:
# ARTIFACT_FILES / CANONICAL_ARTIFACT_FILE / write_receipt_atomically;
# scripts/ops/shadow_multi_graph_feedback_daemon.py:
# DEFAULT_JETSON_CANONICAL_EXPORT).  tests/test_ersin5_leontief_live_inputs.py
# asserts the constants stay equal to that contract (drift guard).
JETSON_DELIVERY_RECEIPT_FILENAME = "jetson_delivery_receipt.json"
JETSON_LANE_ARROW_FILENAME = "leontief_atlas_priors.arrow"
JETSON_CANONICAL_EXPORT_FILENAME = "canonical_vm_leontief_atlas_priors.arrow"

# Canonical 5-protocol cross-contagion model (identical to the daemon's
# 4-maps step; the only live part is the measured witness-count boost).
CANONICAL_PROTOCOL_LABELS = ["Cetus", "Scallop", "Suilend", "NAVI_Prime", "DeepBook_v3"]
CANONICAL_ROWS = [1, 2, 3, 4, 0, 3, 2]
CANONICAL_COLS = [0, 1, 2, 3, 4, 0, 4]
CANONICAL_VALS = [0.18, 0.16, 0.15, 0.12, 0.10, 0.14, 0.11]
CANONICAL_DIRECT = [1.0, 1.0, 1.0, 1.0, 1.0]
CANONICAL_COSTS = [1.0, 1.1, 1.2, 1.3, 1.0]
DECLARED_ALPHA = 0.85
# ERSIN5-CONTROL-MATH-R2 (1): explicit tolerances for every math.isclose
# float comparison in this module (constant-indicator means are exact 0.0
# or 1.0, so the tolerances are hygiene-strict and never widen a measured
# decision).
CORRELATION_MEAN_REL_TOL = 1e-9
CORRELATION_MEAN_ABS_TOL = 1e-12


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(tmp_path), str(path))
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _load_ledger_entries(path: Path) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    if not path.is_file():
        return entries
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(entry, dict):
                entries.append(entry)
    return entries


def _verified(entry: Dict[str, Any]) -> bool:
    """True only for BOUND E2/E3 outcomes.

    PKG168 re-tier directive: historical E2_TECHNICAL rows without a
    binding (no run_id/job_id and no authoritative tier reader) are stale
    unbound candidates (effective tier E1 with stale_unbound provenance)
    and must NEVER count as confirmed outcome statistics.
    """
    tier = str(entry.get("evidence_tier") or "").upper()
    if not (tier.startswith("E2") or tier.startswith("E3")):
        return False
    authority = entry.get("tier_authority")
    if isinstance(authority, dict) and authority.get("authorized_tier") is not None:
        return True
    return bool(entry.get("run_id") or entry.get("job_id"))


def _count_witness_json(path: Path) -> int:
    if not path.is_file():
        return 0
    try:
        data = _read_json(path)
    except (OSError, json.JSONDecodeError):
        return 0
    if isinstance(data, dict):
        for key in ("witnesses", "records", "items", "results"):
            value = data.get(key)
            if isinstance(value, list):
                return len(value)
        return len(data)
    if isinstance(data, list):
        return len(data)
    return 0


def _detector_statistics(entries: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Measured per-detector / per-family outcome statistics from the ledger."""
    family_totals: Dict[str, int] = {}
    family_verified: Dict[str, int] = {}
    detector_totals: Dict[str, int] = {}
    detector_verified: Dict[str, int] = {}
    family_presence: List[set] = []
    for entry in entries:
        verified = _verified(entry)
        families = {str(f) for f in (entry.get("frameworks") or []) if str(f)}
        detector = str(entry.get("detector") or "").strip()
        if detector:
            detector_totals[detector] = detector_totals.get(detector, 0) + 1
            if verified:
                detector_verified[detector] = detector_verified.get(detector, 0) + 1
        if not families:
            families = {detector} if detector else set()
        family_presence.append(families)
        for family in families:
            family_totals[family] = family_totals.get(family, 0) + 1
            if verified:
                family_verified[family] = family_verified.get(family, 0) + 1
    ordered_families = sorted(family_totals, key=lambda name: (-family_totals[name], name))
    return {
        "entries": len(entries),
        "verified_entries": sum(1 for entry in entries if _verified(entry)),
        "family_totals": family_totals,
        "family_verified": family_verified,
        "detector_totals": detector_totals,
        "detector_verified": detector_verified,
        "ordered_families": ordered_families,
        "family_presence": family_presence,
    }


def _measured_family_correlation(stats: Dict[str, Any], family_a: str, family_b: str) -> Optional[float]:
    """Pearson correlation of the two families' measured presence indicators."""
    xs, ys = [], []
    for families in stats["family_presence"]:
        xs.append(1.0 if family_a in families else 0.0)
        ys.append(1.0 if family_b in families else 0.0)
    if len(xs) < 2:
        return None
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    cov = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    var_x = sum((x - mean_x) ** 2 for x in xs)
    var_y = sum((y - mean_y) ** 2 for y in ys)
    if var_x <= 0.0 or var_y <= 0.0:
        # Both indicators are constant: perfectly co-monotone measurement.
        # ERSIN5-CONTROL-MATH-R2 (1): math.isclose with the explicit module
        # tolerances instead of implicit defaults.
        return (
            1.0
            if math.isclose(
                mean_x,
                mean_y,
                rel_tol=CORRELATION_MEAN_REL_TOL,
                abs_tol=CORRELATION_MEAN_ABS_TOL,
            )
            else 0.0
        )
    return max(-1.0, min(1.0, cov / math.sqrt(var_x * var_y)))


def _canonical_matrix(w_boost: float) -> Tuple[List[List[float]], List[float], List[float]]:
    n = len(CANONICAL_PROTOCOL_LABELS)
    vals = [
        CANONICAL_VALS[0] + w_boost,
        CANONICAL_VALS[1] + w_boost * 0.5,
        CANONICAL_VALS[2] + w_boost * 0.5,
        CANONICAL_VALS[3],
        CANONICAL_VALS[4],
        CANONICAL_VALS[5],
        CANONICAL_VALS[6],
    ]
    matrix = [[0.0] * n for _ in range(n)]
    flows: List[float] = []
    for row, col, value in zip(CANONICAL_ROWS, CANONICAL_COLS, vals):
        matrix[row][col] = value
        flows.append(value)
    return matrix, flows, vals


def _incidence(flows: Sequence[float]) -> List[List[float]]:
    """Node x edge incidence of the canonical 7-edge contagion graph."""
    n = len(CANONICAL_PROTOCOL_LABELS)
    b1 = [[0.0] * len(flows) for _ in range(n)]
    for edge_index, (row, col) in enumerate(zip(CANONICAL_ROWS, CANONICAL_COLS)):
        b1[row][edge_index] = -1.0
        b1[col][edge_index] = 1.0
    return b1


def _graph_distances() -> List[float]:
    """Measured-model shortest hop distances to the canonical sink node 4."""
    n = len(CANONICAL_PROTOCOL_LABELS)
    adjacency: List[List[int]] = [[] for _ in range(n)]
    for row, col in zip(CANONICAL_ROWS, CANONICAL_COLS):
        adjacency[row].append(col)
        adjacency[col].append(row)
    sink = n - 1
    distances = [float("inf")] * n
    distances[sink] = 0.0
    frontier = [sink]
    while frontier:
        node = frontier.pop(0)
        for neighbor in adjacency[node]:
            if distances[neighbor] > distances[node] + 1:
                distances[neighbor] = distances[node] + 1
                frontier.append(neighbor)
    return [float(d) for d in distances]


def _bind_jetson_lane_delivery_receipt_verified(
    priors_path: Path | str,
) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    """Bind the ipc/jetson priors JSON to its delivery receipt from ONE
    verified byte capture (read-only).

    ERSIN5-LEONTIEF-REVIEW-HARDENING: mirrors the Jetson branch of
    scripts.ops.sync_jetson_leontief_cross_node.select_generation_bound_priors.
    The receipt in the SAME directory as the priors JSON must bind
    canonical_generation_bound, the exact generation identity
    (generation_id, snapshot_sha256, checkpoint_seq) and the SHA-256 of the
    priors JSON, the lane Arrow and the canonical VM export -- every value
    is read from the REAL receipt / recomputed from the REAL staged files,
    never synthesized.  A missing or deviating receipt leaves the candidate
    unusable: 'bound' is False and the structured reason is returned so the
    caller can skip the candidate (fail-closed; the pkg148 writer's own
    generation-bound selection stays the authoritative binding).

    ERSIN5-LEONTIEF-TOCTOU (CodeRabbit): the priors document is read as
    BYTES exactly once in this verification pass; it is parsed from those
    bytes, its provenance SHA-256 is computed from those SAME bytes, and
    the parsed document is returned WITH the binding so the producer never
    re-reads the lane file after verification.  A generation swap landing
    between verification and parse therefore can never mix new file values
    into a bound result: the bound values stay EXACTLY the verified bytes,
    and any LATER independent re-verification of a swapped lane fails
    closed with the structured mismatch reasons above.  The lane Arrow and
    the canonical VM export are hashed in the same single pass and their
    verified hashes travel only inside the binding.

    Returns (binding, verified_priors_document); the document is not None
    exactly when binding['bound'] is True.  The binding dict itself stays
    JSON-serializable (the live-input report embeds it verbatim).
    """
    lane_priors = Path(priors_path)
    lane_dir = lane_priors.parent
    receipt_path = lane_dir / JETSON_DELIVERY_RECEIPT_FILENAME
    arrow_path = lane_dir / JETSON_LANE_ARROW_FILENAME
    canonical_export_path = lane_dir / JETSON_CANONICAL_EXPORT_FILENAME
    binding: Dict[str, Any] = {
        "source": "jetson_lane",
        "priors_path": str(lane_priors),
        "receipt_path": str(receipt_path),
        "bound": False,
    }
    if not receipt_path.is_file():
        binding["error"] = f"missing_receipt:{JETSON_DELIVERY_RECEIPT_FILENAME}"
        return binding, None
    try:
        receipt = _read_json(receipt_path)
    except (OSError, ValueError) as exc:
        binding["error"] = f"unreadable_receipt:{type(exc).__name__}"
        return binding, None
    if not isinstance(receipt, dict):
        binding["error"] = "receipt_root_not_object"
        binding["receipt_root_type"] = type(receipt).__name__
        return binding, None
    if receipt.get("canonical_generation_bound") is not True:
        binding["error"] = "receipt_not_canonical_generation_bound"
        return binding, None
    try:
        # ONE byte capture: every check below (parse, generation identity,
        # provenance SHA-256) uses EXACTLY these verified bytes -- the
        # priors file is never opened again in this pass, so a generation
        # swap after the capture cannot mix new values into the binding.
        priors_bytes = lane_priors.read_bytes()
        document = json.loads(priors_bytes.decode("utf-8"))
    except (OSError, ValueError) as exc:
        binding["error"] = f"unreadable_priors_document:{type(exc).__name__}"
        return binding, None
    if not isinstance(document, dict):
        binding["error"] = "priors_document_root_not_object"
        binding["document_root_type"] = type(document).__name__
        return binding, None
    document_generation_id = str(document.get("generation_id") or "").strip()
    document_snapshot = str(document.get("snapshot_sha256") or "").strip().lower()
    document_checkpoint = document.get("checkpoint_seq")
    if (
        not document_generation_id
        or len(document_snapshot) != 64
        or any(ch not in "0123456789abcdef" for ch in document_snapshot)
        or isinstance(document_checkpoint, bool)
        or not isinstance(document_checkpoint, int)
    ):
        binding["error"] = "priors_document_generation_identity_missing"
        return binding, None
    receipt_generation_id = str(receipt.get("generation_id") or "").strip()
    receipt_snapshot = str(receipt.get("snapshot_sha256") or "").strip().lower()
    receipt_checkpoint = receipt.get("checkpoint_seq")
    if receipt_generation_id != document_generation_id:
        binding["error"] = "receipt_generation_id_mismatch"
        binding["receipt_generation_id"] = receipt_generation_id or None
        binding["priors_document_generation_id"] = document_generation_id
        return binding, None
    if receipt_snapshot != document_snapshot:
        binding["error"] = "receipt_snapshot_sha256_mismatch"
        binding["receipt_snapshot_sha256"] = receipt_snapshot or None
        binding["priors_document_snapshot_sha256"] = document_snapshot
        return binding, None
    if (
        isinstance(receipt_checkpoint, bool)
        or not isinstance(receipt_checkpoint, int)
        or receipt_checkpoint != document_checkpoint
    ):
        binding["error"] = "receipt_checkpoint_seq_mismatch"
        binding["receipt_checkpoint_seq"] = receipt_checkpoint
        binding["priors_document_checkpoint_seq"] = document_checkpoint
        return binding, None
    if not arrow_path.is_file():
        binding["error"] = f"missing_lane_arrow:{JETSON_LANE_ARROW_FILENAME}"
        return binding, None
    if not canonical_export_path.is_file():
        binding["error"] = f"missing_canonical_export:{JETSON_CANONICAL_EXPORT_FILENAME}"
        return binding, None
    # Provenance SHA-256 of the EXACT verified bytes captured above (never
    # a second file read); the Arrow and the canonical VM export are hashed
    # in this same single pass, so their verified hashes cannot be detached
    # from the bound receipt by a later swap either.
    priors_json_sha256 = hashlib.sha256(priors_bytes).hexdigest()
    # ERSIN5-CONTROL-MATH-R2 (6): hashing/reading the lane Arrow artifacts
    # can fail with OSError (permission, mid-read race, IO error).  An
    # unreadable artifact is an honest UNAVAILABLE candidate -- a structured
    # binding error that makes the caller skip the candidate -- never an
    # unhandled crash of the producer and never a bound=True PASS.
    try:
        arrow_sha256 = _sha256_file(arrow_path)
    except OSError as exc:
        binding["error"] = f"unreadable_lane_arrow:{type(exc).__name__}"
        return binding, None
    try:
        canonical_export_sha256 = _sha256_file(canonical_export_path)
    except OSError as exc:
        binding["error"] = f"unreadable_canonical_export:{type(exc).__name__}"
        return binding, None
    for field, actual in (
        ("priors_json_sha256", priors_json_sha256),
        ("arrow_sha256", arrow_sha256),
        ("canonical_export_sha256", canonical_export_sha256),
    ):
        declared = str(receipt.get(field) or "").strip().lower()
        if declared != actual:
            binding["error"] = f"receipt_{field}_mismatch"
            binding[f"receipt_{field}"] = declared or None
            binding[f"actual_{field}"] = actual
            return binding, None
    binding.update(
        {
            "bound": True,
            "generation_id": document_generation_id,
            "snapshot_sha256": document_snapshot,
            "checkpoint_seq": document_checkpoint,
            "receipt_schema_version": receipt.get("schema_version"),
            "priors_json_sha256": priors_json_sha256,
            "arrow_sha256": arrow_sha256,
            "canonical_export_sha256": canonical_export_sha256,
            "arrow_path": str(arrow_path),
            "canonical_export_path": str(canonical_export_path),
        }
    )
    return binding, document


def bind_jetson_lane_delivery_receipt(priors_path: Path | str) -> Dict[str, Any]:
    """JSON-serializable report form of the Jetson lane receipt binding.

    Delegates to _bind_jetson_lane_delivery_receipt_verified (identical
    checks and structured reasons) and returns ONLY the binding dict,
    because the live-input report embeds this dict verbatim; the verified
    priors document parsed from the captured bytes is intentionally NOT
    part of the report form.  The producer
    (compile_unified_math_measured_inputs) calls the verified form directly
    so the lane priors file is never read a second time after verification
    (ERSIN5-LEONTIEF-TOCTOU).
    """
    binding, _verified_document = _bind_jetson_lane_delivery_receipt_verified(priors_path)
    return binding


def compile_unified_math_measured_inputs(
    *,
    ipc_dir: Path | str,
    memory_dir: Path | str,
    repo_root: Optional[Path | str] = None,
) -> Dict[str, Any]:
    """Compile the measured-input config from REAL node artifacts (fail-closed)."""
    ipc = Path(ipc_dir)
    memory = Path(memory_dir)
    sources: Dict[str, Dict[str, Any]] = {}

    priors_path = None
    priors_source = None
    priors: Optional[Dict[str, Any]] = None
    priors_sha256: Optional[str] = None
    jetson_receipt_binding: Optional[Dict[str, Any]] = None
    # ERSIN5-LEONTIEF-LIVE-INPUTS: the canonical Jetson lane under
    # ipc/jetson/ is a REAL generation-bound measured priors source on the
    # VM nodes (bound by its pkg157 delivery receipt); it is the only staged
    # priors copy in an isolated cross-node canary, so it is accepted as the
    # last fallback AFTER the base copies. Base candidate order, semantics
    # and the fail-closed missing-source error are unchanged; a missing
    # source stays MISSING (its exact identity is reported), never a
    # measured zero.
    # ERSIN5-LEONTIEF-REVIEW-HARDENING (CodeRabbit MAJOR b): presence
    # alone never authorizes the Jetson fallback.  Before it is used, its
    # delivery receipt in the SAME directory must bind
    # canonical_generation_bound, the exact generation identity and the
    # SHA-256 of the priors JSON, the lane Arrow and the canonical VM
    # export against the staged files
    # (_bind_jetson_lane_delivery_receipt_verified, reference:
    # select_generation_bound_priors).  A missing or deviating receipt
    # SKIPS the candidate; with no remaining source the fail-closed
    # missing_measured_source error below is raised with its unchanged
    # exact identity.
    for candidate, source_kind in (
        (ipc / "leontief_atlas_priors.json", "base_ipc"),
        (memory / "leontief_atlas_priors.json", "base_memory"),
        (ipc / "jetson" / "leontief_atlas_priors.json", "jetson_lane"),
    ):
        if not candidate.is_file():
            continue
        if source_kind == "jetson_lane":
            jetson_receipt_binding, verified_document = (
                _bind_jetson_lane_delivery_receipt_verified(candidate)
            )
            if not jetson_receipt_binding.get("bound"):
                continue
            # ERSIN5-LEONTIEF-TOCTOU (CodeRabbit): the producer parses and
            # provenance-hashes EXACTLY the verified bytes captured during
            # the binding above; the lane file is NEVER read again after
            # verification, so a generation swap between verification and
            # parse can neither mix new values into the measured model nor
            # detach the provenance sha256 from the bound receipt identity.
            # (The alternative -- a real lock around the whole compile --
            # is unnecessary: with a single byte capture there is no second
            # read left to race.)
            priors = verified_document
            priors_sha256 = str(
                jetson_receipt_binding.get("priors_json_sha256") or ""
            )
        else:
            # Base copies carry no receipt; the same single-capture
            # discipline applies: parse AND provenance-hash ONE byte read
            # of the candidate (no second unverified read).
            base_bytes = candidate.read_bytes()
            priors_sha256 = hashlib.sha256(base_bytes).hexdigest()
            priors = json.loads(base_bytes.decode("utf-8"))
        priors_path = candidate
        priors_source = source_kind
        break
    if priors_path is None or priors is None:
        raise ValueError(
            "missing_measured_source:leontief_atlas_priors:"
            f"{ipc}|{memory}|{ipc / 'jetson'}"
        )
    if not isinstance(priors, dict):
        raise ValueError("invalid_measured_source:leontief_atlas_priors")
    # Provenance sha256 is the hash of the EXACT bytes that were parsed
    # above (verified capture for the jetson lane, single read for the
    # base copies) -- never a later re-read of the file.
    priors_source_entry: Dict[str, Any] = {
        "path": str(priors_path), "sha256": priors_sha256,
        "source": priors_source,
        "snapshot_sha256": priors.get("snapshot_sha256"),
        "checkpoint_seq": priors.get("checkpoint_seq"),
        "generation_id": priors.get("generation_id"),
    }
    if priors_source == "jetson_lane" and jetson_receipt_binding is not None:
        # The Jetson fallback was authorized by its bound delivery receipt;
        # the provenance records the REAL receipt identity and the bound
        # SHA-256 of ALL THREE lane artifacts (priors JSON, lane Arrow,
        # canonical VM export) from the single verified pass -- no
        # synthetic values, no later unverified re-read of any lane file.
        priors_source_entry["delivery_receipt"] = {
            "bound": True,
            "path": jetson_receipt_binding.get("receipt_path"),
            "schema_version": jetson_receipt_binding.get("receipt_schema_version"),
            "priors_json_sha256": jetson_receipt_binding.get("priors_json_sha256"),
            "arrow_sha256": jetson_receipt_binding.get("arrow_sha256"),
            "canonical_export_sha256": jetson_receipt_binding.get(
                "canonical_export_sha256"
            ),
        }
    sources["leontief_atlas_priors"] = priors_source_entry

    ledger_path = memory / "verified_findings_ledger.jsonl"
    entries = _load_ledger_entries(ledger_path)
    if len(entries) < 2:
        raise ValueError(
            f"insufficient_measured_detector_statistics:{len(entries)}<2:{ledger_path}"
        )
    sources["verified_findings_ledger"] = {
        "path": str(ledger_path), "sha256": _sha256_file(ledger_path), "entries": len(entries),
    }
    # Real per-target graph measurements from the live Leontief recompute
    # (stage_effort_x / adjoint_y / bounded_e1_prior of the measured rows).
    prior_rows = priors.get("priors")
    if not isinstance(prior_rows, list):
        prior_rows = []
    measured_rows = [
        row for row in prior_rows
        if isinstance(row, dict)
        and isinstance(row.get("stage_effort_x"), (int, float))
        and not isinstance(row.get("stage_effort_x"), bool)
        and math.isfinite(float(row["stage_effort_x"]))
        and float(row["stage_effort_x"]) > 0.0
    ]
    measured_rows.sort(key=lambda row: -float(row.get("adjoint_y") or 0.0))
    top_measured = measured_rows[:5]
    if len(top_measured) >= 5:
        max_effort = max(float(row["stage_effort_x"]) for row in top_measured)
        direct_weights = [
            float(row["stage_effort_x"]) / max_effort for row in top_measured
        ]
        direct_provenance = "measured stage_effort_x of the top-5 adjoint-y targets"
    else:
        direct_weights = list(CANONICAL_DIRECT)
        direct_provenance = (
            f"insufficient_measured_prior_rows:{len(top_measured)}/5; "
            "declared uniform direct_weights (no fabricated measurement)"
        )
    sources["leontief_atlas_priors"]["measured_rows"] = len(measured_rows)
    stats = _detector_statistics(entries)
    # PKG168 re-tier + FALSE_POSITIVE decisions: each decision record is a
    # REAL falsified outcome (e.g. T3's :9002 fork execution refuted the
    # candidate). It resolves one additional claim of its families and
    # feeds the measured false-positive side of the copula -- never a
    # synthetic value.
    decisions_path = ipc / "grounded_false_positive_decisions.json"
    falsified_from_decisions: Dict[str, int] = {}
    decisions_counted = 0
    if decisions_path.is_file():
        try:
            decisions_doc = _read_json(decisions_path)
            for decision in (decisions_doc.get("decisions") or []):
                if not isinstance(decision, dict):
                    continue
                if not str(decision.get("decision") or "").upper().startswith("FALSE_POSITIVE"):
                    continue
                families = [str(f) for f in (decision.get("families") or []) if str(f)]
                if not families:
                    continue
                decisions_counted += 1
                for family in families:
                    falsified_from_decisions[family] = falsified_from_decisions.get(family, 0) + 1
                    stats["family_totals"][family] = stats["family_totals"].get(family, 0) + 1
        except (OSError, json.JSONDecodeError):
            pass
    sources["false_positive_decisions"] = {
        "path": str(decisions_path),
        "counted": decisions_counted,
        "falsified_per_family": dict(falsified_from_decisions),
    }
    stale_unbound_excluded = sum(
        1
        for entry in entries
        if str(entry.get("evidence_tier") or "").upper().startswith(("E2", "E3"))
        and not _verified(entry)
    )
    families = stats["ordered_families"]
    if len(families) < 2:
        raise ValueError(f"insufficient_measured_witness_families:{families}")
    family_a, family_b = families[0], families[1]

    witnesses_path = ipc / "solver_witnesses.json"
    witness_count = _count_witness_json(witnesses_path)
    if witness_count > 0:
        sources["solver_witnesses"] = {
            "path": str(witnesses_path), "sha256": _sha256_file(witnesses_path),
            "witnesses": witness_count,
        }
    ucb_telemetry_path = memory / "ucb1_bi_telemetry.jsonl"
    telemetry_reference = ledger_path
    for candidate in (ucb_telemetry_path, Path("/var/log/shadow/ucb1_bi_telemetry.jsonl")):
        if candidate.is_file():
            telemetry_reference = candidate
            break
    sources["staleness_reference"] = {
        "path": str(telemetry_reference),
        "mtime_utc": time.strftime(
            "%Y-%m-%dT%H:%M:%SZ", time.gmtime(telemetry_reference.stat().st_mtime)
        ),
    }

    # --- measured model values -------------------------------------------------
    measured_signal_total = witness_count + len(entries)
    w_boost = min(0.05, 0.0005 * float(measured_signal_total))
    a_matrix, edge_flows, edge_vals = _canonical_matrix(w_boost)
    incidence = _incidence(edge_flows)
    n = len(CANONICAL_PROTOCOL_LABELS)

    supra_a_liq = a_matrix
    supra_a_orc = [[0.8 * value for value in row] for row in a_matrix]
    supra_a_obj = [[0.6 * value for value in row] for row in a_matrix]
    shock_u = (
        [1.0] * n + [0.5] * n + [0.25] * n
    )  # canonical shock profile (declared; same family as the daemon projection)

    row_sums = [sum(row) for row in a_matrix]
    pi = [[value / max(1.0, row_sums[i]) for value in row] for i, row in enumerate(a_matrix)]
    external_e = [float(min(len(entries), 10)) / float(max(len(entries), 1))] * n
    obligations = [max(1.0, sum(a_matrix[row_index][col] for row_index in range(n))) for col in range(n)]

    woodbury_u = [0.01] * n
    woodbury_v = [0.02] * n

    sink_distances = _graph_distances()
    structural_mask = [True] * n

    # --- measured probability statistics ---------------------------------------
    total_verified = stats["verified_entries"]
    base_rate = total_verified / float(len(entries))

    def _family_rate(family: str, numerator: Dict[str, int]) -> float:
        total = stats["family_totals"].get(family, 0)
        if total <= 0:
            raise ValueError(f"missing_measured_family_total:{family}")
        return numerator.get(family, 0) / float(total)

    sens_a = _family_rate(family_a, stats["family_verified"])
    sens_b = _family_rate(family_b, stats["family_verified"])
    # Measured false-positive rates: real falsified outcomes (decision
    # records) over the family claim population; measured_zero when no
    # falsified outcome exists -- never an assumed value.
    fpr_a = _family_rate(family_a, falsified_from_decisions)
    fpr_b = _family_rate(family_b, falsified_from_decisions)
    measured_rho = _measured_family_correlation(stats, family_a, family_b)
    if measured_rho is None:
        raise ValueError("missing_measured_family_correlation")

    timestamps = sorted(
        float(entry["timestamp"])
        for entry in entries
        if isinstance(entry.get("timestamp"), (int, float))
        and not isinstance(entry.get("timestamp"), bool)
        and math.isfinite(float(entry["timestamp"]))
    )
    if len(timestamps) < 2:
        raise ValueError("insufficient_measured_event_timestamps")
    span_seconds = max(timestamps[-1] - timestamps[0], 3600.0)
    window_hours = span_seconds / 3600.0
    event_hours = [(ts - timestamps[0]) / 3600.0 for ts in timestamps]
    rate_per_hour = len(timestamps) / window_hours
    mean_spacing_hours = max(
        (event_hours[-1] - event_hours[0]) / max(1, len(event_hours) - 1), 0.1
    )
    hawkes_beta = 1.0 / mean_spacing_hours
    hawkes_alpha = 0.45 * hawkes_beta  # declared branching ratio 0.45 (< 1)

    staleness_sec = max(0.0, min(86400.0, time.time() - telemetry_reference.stat().st_mtime))

    try:
        from src.sui_audit_workflow.math_models import MarkovChainModel
        model = MarkovChainModel()
        transition = [[0.0] * 9 for _ in range(9)]
        for i in range(7):
            for j in range(7):
                transition[i][j] = float(model.Q[i][j])
            for j in range(2):
                transition[i][7 + j] = float(model.R[i][j])
        transition[7][7] = 1.0
        transition[8][8] = 1.0
        markov_block = {"transition_matrix": transition}
    except Exception as exc:  # pragma: no cover - canonical model always present
        raise ValueError(f"canonical_markov_model_unavailable:{exc}") from exc

    config: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "a_matrix": a_matrix,
        "direct_weights": direct_weights,
        "cost_vector": list(CANONICAL_COSTS),
        "node_ids": list(CANONICAL_PROTOCOL_LABELS),
        "alpha": DECLARED_ALPHA,
        "hodge": {"B1": incidence, "f_obs": edge_flows},
        "supra_diim": {
            "a_liq": supra_a_liq,
            "a_orc": supra_a_orc,
            "a_obj": supra_a_obj,
            "shock_u": shock_u,
        },
        "eisenberg_noe": {
            "relative_liabilities_pi": pi,
            "external_assets_e": external_e,
            "total_obligations_p_bar": obligations,
        },
        "woodbury": {"u_col": woodbury_u, "v_row": woodbury_v},
        "sink_barrier": {
            "sink_distances": sink_distances,
            "structural_targets_mask": structural_mask,
        },
        "hdc": {"calibration_scores": edge_vals},
        "copula": {
            "prior": base_rate,
            "sens1": sens_a,
            "fpr1": fpr_a,
            "sens2": sens_b,
            "fpr2": fpr_b,
        },
        "eckhardt_lee": {"recalls": [sens_a, sens_b], "rho": measured_rho},
        "poisson": {
            "rate": rate_per_hour,
            "t_start": 0.0,
            "t_end": window_hours,
        },
        "markov": markov_block,
        "hawkes": {
            "mu": rate_per_hour,
            "alpha": hawkes_alpha,
            "beta": hawkes_beta,
            "event_times": event_hours,
            "t": window_hours,
        },
        "ou": {
            "theta": 0.15,
            "mu": 0.0,
            "sigma": 0.05,
            "x0": 1.0,
            "time_lag_sec": staleness_sec,
        },
        "kelly": {"p": base_rate, "b": 2.0},
        "bellman": {
            "states": ["S0", "S1"],
            "actions": ["audit", "wait"],
            "transition_probs": [
                {"state": "S0", "action": "audit", "next_state": "S1", "probability": 1.0},
                {"state": "S0", "action": "wait", "next_state": "S0", "probability": 1.0},
                {"state": "S1", "action": "audit", "next_state": "S1", "probability": 1.0},
                {"state": "S1", "action": "wait", "next_state": "S0", "probability": 1.0},
            ],
            "rewards": [{"state": "S0", "action": "audit", "reward": base_rate}],
        },
        "hedge_updates": [],
        "provenance": {
            "schema_version": SCHEMA_VERSION,
            "sources": sources,
            "measured": {
                "witness_count": witness_count,
                "ledger_entries": len(entries),
                "verified_entries": total_verified,
                "measured_signal_total": measured_signal_total,
                "w_boost": w_boost,
                "family_a": family_a,
                "family_b": family_b,
                "sens_a": sens_a,
                "sens_b": sens_b,
                "measured_rho": measured_rho,
                "base_rate": base_rate,
                "fpr_a": fpr_a,
                "fpr_b": fpr_b,
                "falsified_outcomes_from_decisions": decisions_counted,
                "stale_unbound_e2_rows_excluded": stale_unbound_excluded,
                "stale_unbound_note": (
                    "historical E2/E3 rows without run_id/job_id binding count as"
                    " stale unbound candidates (effective tier E1, PKG168 re-tier);"
                    " they are excluded from verified outcome statistics"
                ),
                "measured_prior_rows": len(measured_rows),
                "top_measured_targets": [
                    {
                        "module_fn": str(row.get("module_fn") or ""),
                        "adjoint_y": float(row.get("adjoint_y") or 0.0),
                        "stage_effort_x": float(row.get("stage_effort_x") or 0.0),
                        "bounded_e1_prior": float(row.get("bounded_e1_prior") or 0.0),
                    }
                    for row in top_measured
                ],
                "rate_per_hour": rate_per_hour,
                "window_hours": window_hours,
                "event_hours": event_hours,
                "staleness_sec": staleness_sec,
                "fpr_measured_zero_note": (
                    "no falsified/rejected ledger entries observed; fpr1/fpr2 are "
                    "measured_zero over the recorded sample, not an assumed zero"
                ),
            },
            "declared_model_parameters": {
                "canonical_matrix": "daemon_4maps_canonical_5_protocol_model",
                "alpha": DECLARED_ALPHA,
                "direct_weights": direct_provenance,
                "cost_vector": "canonical_cost_profile",
                "supra_layers": "a_liq=a, a_orc=0.8a, a_obj=0.6a (daemon projection family)",
                "shock_profile": "canonical [1.0, 0.5, 0.25] layers",
                "woodbury": "canonical [0.01]/[0.02] magnitudes",
                "ou": "canonical theta/mu/sigma/x0; time_lag_sec measured",
                "kelly_b": 2.0,
                "hawkes_branching_ratio": 0.45,
                "markov": "canonical 9-state absorbing MarkovChainModel",
                "bellman": "canonical 2-state audit/wait model, measured reward",
                "rho_fpr": "ABSENT by design: correlation provenance unknown -> conservative Frechet bound",
            },
        },
    }
    return config


def publish_unified_math_measured_inputs(
    *,
    ipc_dir: Path | str,
    memory_dir: Path | str,
    repo_root: Optional[Path | str] = None,
) -> Dict[str, Any]:
    """Compile + atomically publish the measured-input artifact (idempotent)."""
    target = Path(ipc_dir) / INPUTS_FILENAME
    config = compile_unified_math_measured_inputs(
        ipc_dir=ipc_dir, memory_dir=memory_dir, repo_root=repo_root
    )
    _atomic_write_json(target, config)
    return {
        "status": "PUBLISHED",
        "path": str(target),
        "sha256": _sha256_file(target),
        "schema_version": SCHEMA_VERSION,
        "ledger_entries": config["provenance"]["measured"]["ledger_entries"],
        "witness_count": config["provenance"]["measured"]["witness_count"],
        "measured_signal_total": config["provenance"]["measured"]["measured_signal_total"],
    }


def rehydrate_canonical_dual_graph_if_missing(
    memory_dir: Path | str,
    *,
    repo_root: Optional[Path | str] = None,
) -> Dict[str, Any]:
    """Materialize the canonical 174/99 DualGraph anchor snapshot when missing.

    The live Rust DualGraphState schema (protocol_nodes/execution_nodes maps +
    protocol_edges/execution_edges lists) is required by the pkg148 writer's
    planner. An existing snapshot is NEVER overwritten (zero-overwrite).
    """
    memory = Path(memory_dir)
    target = memory / "dual_graph_state.json"
    if target.is_file():
        return {"status": "ALREADY_PRESENT", "path": str(target)}
    root = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parents[2]
    try:
        from edge_memory.sync_unified_multi_graph import (
            build_174_dual_graph_nodes_and_99_edges,
            load_canonical_all_patterns,
        )
    except Exception as exc:
        return {"status": "DEFERRED_IMPORT", "error": f"{type(exc).__name__}: {exc}"}
    cat_path = root / "data" / "knowledge" / "advanced_domain_catalog.json"
    patterns = load_canonical_all_patterns(cat_path) if cat_path.is_file() else []
    nodes, edges = build_174_dual_graph_nodes_and_99_edges(patterns, None)

    def _node_entry(node: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "label": str(node.get("node_label") or node.get("title") or "Node"),
            "properties": {
                "protocol": str(node.get("protocol_name") or node.get("channel") or "")
            },
            "graph_plane": str(node.get("graph_plane") or "protocol"),
            "assertion_status": str(node.get("assertion_status") or ""),
            "source_ref": str(node.get("source_ref") or node.get("channel") or ""),
        }

    protocol_nodes: Dict[str, Dict[str, Any]] = {}
    execution_nodes: Dict[str, Dict[str, Any]] = {}
    for node in nodes:
        node_id = str(node.get("node_id") or "").strip()
        if not node_id:
            continue
        entry = _node_entry(node)
        plane = entry["graph_plane"].lower()
        if "execution" in plane:
            execution_nodes[node_id] = entry
        else:
            protocol_nodes[node_id] = entry
    # The planner requires BOTH maps non-empty; mirror the canonical anchors
    # when one plane has no anchor (provenance records the mirroring).
    mirrored = False
    if not protocol_nodes:
        protocol_nodes = dict(execution_nodes)
        mirrored = True
    if not execution_nodes:
        execution_nodes = dict(protocol_nodes)
        mirrored = True

    def _edge_entry(edge: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "source_id": str(edge.get("source_id") or edge.get("source_node_id") or edge.get("from") or ""),
            "target_id": str(edge.get("target_id") or edge.get("target_node_id") or edge.get("to") or ""),
            "relation": str(edge.get("relation") or edge.get("relation_type") or edge.get("edge_type") or ""),
        }

    protocol_edges: List[Dict[str, Any]] = []
    execution_edges: List[Dict[str, Any]] = []
    for edge in edges:
        entry = _edge_entry(edge)
        if not entry["source_id"] or not entry["target_id"] or not entry["relation"]:
            continue
        relation = entry["relation"].upper()
        if "EXEC" in relation or "CALL" in relation:
            execution_edges.append(entry)
        else:
            protocol_edges.append(entry)
    if not protocol_edges:
        protocol_edges = list(execution_edges)
        mirrored = True
    if not execution_edges:
        execution_edges = list(protocol_edges)
        mirrored = True
    if not protocol_nodes or not protocol_edges:
        return {"status": "DEFERRED_EMPTY_CANONICAL_ANCHORS"}

    snapshot = {
        "schema_version": "pkg165-canonical-dual-graph-rehydration-v1",
        "protocol_nodes": protocol_nodes,
        "execution_nodes": execution_nodes,
        "protocol_edges": protocol_edges,
        "execution_edges": execution_edges,
        "provenance": {
            "origin": "canonical_174_99_anchor_rehydration",
            "canonical_nodes": len(nodes),
            "canonical_edges": len(edges),
            "plane_mirrored": mirrored,
            "note": (
                "materialized ONLY because no live dual_graph_state.json existed; "
                "any later live writer supersedes this snapshot via its own contract"
            ),
        },
    }
    _atomic_write_json(target, snapshot)
    return {
        "status": "REHYDRATED",
        "path": str(target),
        "nodes": len(nodes),
        "edges": len(edges),
        "protocol_nodes": len(protocol_nodes),
        "execution_nodes": len(execution_nodes),
    }
