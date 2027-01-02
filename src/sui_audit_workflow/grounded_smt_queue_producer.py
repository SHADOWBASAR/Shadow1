#!/usr/bin/env python3
"""PKG165-T5: BYTECODE_GROUNDED_SMT2 queue producer from REAL verifier outputs.

The Triple-SMT racer (scripts/real_dual_solver_smt_racer.py) races ONLY
'.smt2' files tagged ';; [BYTECODE_GROUNDED_SMT2]' from the private runtime
grounded_smt_queue and reported total_races=0 because no
producer existed. This module derives AT MOST ONE theorem from the REAL
sui-prover full-run output -- the Boogie counterexample of the 179-VC run on
the REAL move-stdlib spec package (uq32_32::from_quotient_spec,
numerator=2u64/denominator=14u64, abort EQuotientTooSmall) -- and encodes the
REAL source-level abort condition (move-stdlib macros.move:271) as QF_BV over
u64 operands with the prover's concrete counterexample model pinned.

Honesty rules:
- F-46: synthetic hypothesis templates never carry the grounding marker; this
  producer refuses to run without a REAL prover counterexample (fail-closed).
- The stale calibrated_ground_truth_matrix.json (checkpoint 340259494 != the
  current fork 341905794) is NEVER used as ground truth here; the only inputs
  are the prover report's own sha256-anchored fields and counterexample model.
- At most ONE candidate theorem is produced per prover report; Reward or
  Assignment effects are left to the real race outcome downstream.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .azure_paths import resolve_data_root

GROUNDED_MARKER = ";; [BYTECODE_GROUNDED_SMT2]"
REPO_ROOT = Path(__file__).resolve().parents[2]
BASE_DIR = resolve_data_root(REPO_ROOT)
_RUNTIME_DIR_OVERRIDE = os.environ.get("SHADOW_RUNTIME_DIR", "").strip()
_DATA_ROOT_OVERRIDE = (
    os.environ.get("SHADOW_DATA_ROOT") or os.environ.get("SHADOW_BASE_DIR") or ""
).strip()
RUNTIME_DIR = _RUNTIME_DIR_OVERRIDE or os.path.join(BASE_DIR, "runtime")
# The no-env queue is a deployment contract, never a checkout/site-packages path.
DEFAULT_QUEUE_DIR = os.environ.get("SHADOW_GROUNDED_SMT_QUEUE", "").strip() or (
    os.path.join(RUNTIME_DIR, "grounded_smt_queue")
    if _RUNTIME_DIR_OVERRIDE or _DATA_ROOT_OVERRIDE
    else "/srv/shadow/prod/runtime/grounded_smt_queue"
)

_SPEC_AT_RE = re.compile(r"at \./sources/([A-Za-z0-9_]+)\.move:\d+:\s*([A-Za-z0-9_]+)")
_MODEL_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(\d+)u64")
_ABORT_CODE_RE = re.compile(r"abort happened here with code (0x[0-9A-Fa-f]+)")


def _load_report_counterexample(prover_json_path) -> Dict[str, Any]:
    """Extract the REAL counterexample from a sui-prover full-run report."""
    path = Path(prover_json_path)
    if not path.is_file():
        raise ValueError(f"missing_prover_report:{path}")
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError("invalid_prover_report:not_an_object")
    reports = document.get("reports")
    if not isinstance(reports, list) or not reports:
        raise ValueError("invalid_prover_report:no_reports")
    for report in reports:
        if not isinstance(report, dict):
            continue
        if not bool(report.get("counterexample_detected")):
            continue
        if bool(report.get("compilation_failed")):
            continue
        stderr_tail = str(report.get("stderr_tail") or "")
        # The FIRST spec frame of the counterexample trace is the primary
        # counterexample of the run (the prover prints the aborting frame
        # first; later frames are secondary abort sites). AT MOST ONE
        # theorem is derived from it (coordinator directive).
        spec_frames = list(_SPEC_AT_RE.finditer(stderr_tail))
        if not spec_frames:
            raise ValueError("invalid_prover_report:counterexample_without_spec_context")
        # Select the FIRST counterexample frame whose model carries the
        # uq64 quotient operands (numerator AND denominator) -- the property
        # this producer encodes. Other abort frames (e.g. vector spec
        # artifacts) are skipped; without a matching frame the producer
        # fails closed instead of inventing a theorem.
        chosen = None
        for index, frame in enumerate(spec_frames):
            frame_end = spec_frames[index + 1].start() if index + 1 < len(spec_frames) else len(stderr_tail)
            segment = stderr_tail[frame.end():frame_end]
            frame_model = {name: int(value) for name, value in _MODEL_RE.findall(segment)}
            if "numerator" in frame_model and "denominator" in frame_model:
                chosen = (frame, frame_model)
                break
        if chosen is None:
            raise ValueError(
                "no_uq64_quotient_counterexample_frame_in_prover_report"
            )
        first_frame, model = chosen
        module_file = first_frame.group(1)
        spec_function = first_frame.group(2)
        abort_code = _ABORT_CODE_RE.search(stderr_tail[: first_frame.start()]) or _ABORT_CODE_RE.search(stderr_tail)
        return {
            "module_file": module_file,
            "spec_function": spec_function,
            "model": model,
            "abort_code": abort_code.group(1) if abort_code else None,
            "observed_verified_targets": int(report.get("observed_verified_targets") or 0),
            "boogie_vc_count": int(report.get("boogie_vc_count") or 0),
            "package_path": str(report.get("package_path") or ""),
            "package_source_sha256": str(report.get("package_source_sha256") or ""),
            "raw_output_sha256": str(report.get("raw_output_sha256") or ""),
            "duration_ms": int(report.get("duration_ms") or 0),
            "prover_report_path": str(path),
        }
    raise ValueError("no_real_counterexample_in_prover_report")


def _u64_hex(value: int) -> str:
    if isinstance(value, bool) or not isinstance(value, int) or not (0 <= value < 2**64):
        raise ValueError(f"bad_u64_model_value:{value!r}")
    return "#x" + f"{value:016x}"


def build_uq_quotient_too_small_theorem(counterexample: Dict[str, Any]) -> str:
    """Encode the REAL uq64 quotient-abort condition with the prover's model.

    Source semantics (REAL move-stdlib, prover-core-libs/specs/move-stdlib):
    macros.move:271  if (quotient == 0 && numerator != 0) abort EQuotientTooSmall
    uq32_32.move:57  abort EQuotientTooSmall inside from_quotient
    The theorem pins the prover's concrete Boogie counterexample model so the
    z3/cvc5 race re-verifies the counterexample against the u64 semantics.
    """
    model = counterexample.get("model") or {}
    numerator = model.get("numerator")
    denominator = model.get("denominator")
    if numerator is None or denominator is None:
        raise ValueError("counterexample_model_missing_numerator_or_denominator")
    module = str(counterexample.get("module_file") or "uq32_32")
    spec_function = str(counterexample.get("spec_function") or "from_quotient_spec")
    function = spec_function[:-5] if spec_function.endswith("_spec") else spec_function
    abort_code = str(counterexample.get("abort_code") or "unknown")
    target = f"move_stdlib_{module}"
    lines = [
        f"{GROUNDED_MARKER} target={target} module={module} function={function} archetype=UQ64_QUOTIENT_TOO_SMALL_ABORT",
        ";; Grounding: REAL sui-prover full-run Boogie counterexample",
        f";;   spec: {module}.move::{spec_function} (abort EQuotientTooSmall, code {abort_code})",
        f";;   model: numerator={numerator}u64 denominator={denominator}u64 (prover counterexample)",
        ";;   semantics: move-stdlib macros.move:271 quotient==0 && numerator!=0 -> abort",
        f";;   prover_report: {counterexample.get('prover_report_path')}",
        f";;   package_source_sha256={counterexample.get('package_source_sha256')}",
        f";;   raw_output_sha256={counterexample.get('raw_output_sha256')}",
        f";;   observed_verified_targets={counterexample.get('observed_verified_targets')} boogie_vc_count={counterexample.get('boogie_vc_count')}",
        ";; NOT a synthetic hypothesis template (F-46); derived ONLY from the prover output above.",
        "(set-logic QF_BV)",
        "(declare-const numerator (_ BitVec 64))",
        "(declare-const denominator (_ BitVec 64))",
        "(declare-const quotient (_ BitVec 64))",
        ";; real u64 truncating division of from_quotient",
        "(assert (= quotient (bvudiv numerator denominator)))",
        ";; the prover's concrete counterexample model (Boogie -> SMT cross-witness)",
        f"(assert (= numerator {_u64_hex(numerator)}))",
        f"(assert (= denominator {_u64_hex(denominator)}))",
        ";; real abort condition (macros.move:271): quotient == 0 && numerator != 0",
        "(assert (= quotient #x0000000000000000))",
        "(assert (bvugt numerator #x0000000000000000))",
        "(check-sat)",
        "(get-value (numerator denominator quotient))",
        "",
    ]
    return "\n".join(lines)


def publish_grounded_smt2(
    theorem: str,
    *,
    queue_dir=DEFAULT_QUEUE_DIR,
    filename_stem: Optional[str] = None,
) -> Dict[str, Any]:
    """Atomically publish the theorem into the racer's grounded queue (idempotent)."""
    if GROUNDED_MARKER not in theorem:
        raise ValueError("refusing_to_publish_ungrounded_theorem")
    marker_line = theorem.splitlines()[0]
    stem = filename_stem
    if stem is None:
        target = re.search(r"target=([A-Za-z0-9_\-\.]+)", marker_line)
        function = re.search(r"function=([A-Za-z0-9_\-]+)", marker_line)
        stem = sanitize_grounded_stem(
            (target.group(1) if target else "grounded") + "_" + (function.group(1) if function else "theorem")
        )
    queue = Path(queue_dir)
    queue.mkdir(mode=0o700, parents=True, exist_ok=True)
    target_path = queue / f"{stem}.smt2"
    payload = theorem.encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    if target_path.is_file():
        existing = target_path.read_bytes()
        if hashlib.sha256(existing).hexdigest() == digest:
            return {"status": "ALREADY_PRESENT", "path": str(target_path), "sha256": digest}
        # Never overwrite a DIFFERENT theorem under the same stem.
        raise ValueError(f"refusing_to_overwrite_different_theorem:{target_path}")
    fd, tmp_name = tempfile.mkstemp(prefix=f".{stem}.", suffix=".tmp", dir=str(queue))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(tmp_path), str(target_path))
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    return {"status": "PUBLISHED", "path": str(target_path), "sha256": digest, "bytes": len(payload)}


def sanitize_grounded_stem(raw: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_-]+", "_", raw.replace("::", "_"))
    return clean.strip("._-") or "grounded"


def produce_grounded_smt2_from_prover_report(
    prover_json_path,
    *,
    queue_dir=DEFAULT_QUEUE_DIR,
) -> Dict[str, Any]:
    """Full pipeline: REAL prover counterexample -> grounded theorem -> queue."""
    counterexample = _load_report_counterexample(prover_json_path)
    theorem = build_uq_quotient_too_small_theorem(counterexample)
    published = publish_grounded_smt2(theorem, queue_dir=queue_dir)
    return {"counterexample": counterexample, "published": published, "theorem_sha256": published["sha256"]}




def mark_candidate_false_positive(
    bus_path,
    *,
    job_id: str,
    reason_code: str = "FALSE_POSITIVE_NOT_REPRODUCIBLE_ON_MOVE_VM",
    provenance: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Status-based FALSE_POSITIVE marking of a validation-queue candidate.

    PKG168 decision support: when a semantic review refutes a candidate
    (e.g. the Boogie counterexample is an SMT over-approximation that does
    NOT reproduce on the real Move-VM), the queue row is marked FALSIFIED
    with the full decision provenance. The row is NEVER deleted (status-
    based marking only) and no reward is recorded anywhere.
    """
    import sqlite3
    import time as _time

    if not isinstance(job_id, str) or not job_id.strip():
        raise ValueError("bad_job_id")
    if not isinstance(reason_code, str) or not reason_code.strip():
        raise ValueError("bad_reason_code")
    bus = Path(bus_path)
    if not bus.is_file():
        raise ValueError(f"missing_validation_bus:{bus}")
    decision = {
        "decision": reason_code,
        "decided_at_utc": _time.strftime("%Y-%m-%dT%H:%M:%SZ", _time.gmtime()),
        "reward_recorded": False,
        "row_deleted": False,
        **(provenance or {}),
    }
    connection = sqlite3.connect(str(bus), timeout=20.0)
    try:
        connection.execute("PRAGMA busy_timeout=20000")
        columns = {
            str(row[1]) for row in connection.execute("PRAGMA table_info(ipc_validation_queue)").fetchall()
        }
        if "job_id" not in columns or "status" not in columns:
            raise ValueError("ipc_validation_queue lacks the marking contract")
        row = connection.execute(
            "SELECT status FROM ipc_validation_queue WHERE job_id = ?", (job_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"unknown_job_id:{job_id}")
        previous_status = str(row[0])
        now_ms = int(_time.time() * 1000)
        if "payload" in columns:
            existing = connection.execute(
                "SELECT payload FROM ipc_validation_queue WHERE job_id = ?", (job_id,)
            ).fetchone()[0]
            try:
                payload_obj = json.loads(existing) if existing else {}
            except (TypeError, json.JSONDecodeError):
                payload_obj = {}
            if not isinstance(payload_obj, dict):
                payload_obj = {"legacy_payload": payload_obj}
            payload_obj["false_positive_decision"] = decision
            connection.execute(
                "UPDATE ipc_validation_queue SET status = 'FALSIFIED', payload = ?"
                " WHERE job_id = ?",
                (json.dumps(payload_obj, sort_keys=True, allow_nan=False), job_id),
            )
        else:
            connection.execute(
                "UPDATE ipc_validation_queue SET status = 'FALSIFIED' WHERE job_id = ?",
                (job_id,),
            )
        if "updated_at_ms" in columns:
            connection.execute(
                "UPDATE ipc_validation_queue SET updated_at_ms = MAX(?, updated_at_ms + 1)"
                " WHERE job_id = ?",
                (now_ms, job_id),
            )
        connection.commit()
    finally:
        connection.close()
    return {
        "status": "MARKED_FALSIFIED",
        "job_id": job_id,
        "previous_status": previous_status,
        "decision": decision,
    }

def collect_grounded_eligibility(
    *,
    queue_dir=DEFAULT_QUEUE_DIR,
    prover_json_path=None,
) -> Dict[str, Any]:
    """Bridge eligibility: only targets with REAL grounded evidence.

    Sources: published BYTECODE_GROUNDED_SMT2 theorems (target/module/function
    headers) and the prover counterexample. Decompiler SURFACES without a
    grounded source are NOT eligible (bounded enqueue, no 250-surface flood).
    """
    eligible_modules: set = set()
    eligible_module_functions: set = set()
    sources: List[Dict[str, Any]] = []
    queue = Path(queue_dir)
    if queue.is_dir():
        for smt_file in sorted(queue.glob("*.smt2")):
            try:
                head = smt_file.read_text(encoding="utf-8", errors="ignore")[:4096]
            except OSError:
                continue
            if GROUNDED_MARKER not in head:
                continue
            module = re.search(r"module=([A-Za-z0-9_\-]+)", head)
            function = re.search(r"function=([A-Za-z0-9_\-]+)", head)
            target = re.search(r"target=([A-Za-z0-9_\-\.]+)", head)
            if module:
                eligible_modules.add(module.group(1))
                if function:
                    eligible_module_functions.add((module.group(1), function.group(1)))
            target_name = target.group(1) if target else None
            module_name = module.group(1) if module else None
            protocol = target_name or "move-stdlib"
            if target_name and module_name and target_name.endswith("_" + module_name):
                protocol = target_name[: -len(module_name) - 1]
            sources.append({
                "kind": "grounded_smt2_theorem",
                "path": str(smt_file),
                "target": target_name,
                "protocol": protocol,
                "module": module_name,
                "function": function.group(1) if function else None,
            })
    if prover_json_path is not None:
        try:
            counterexample = _load_report_counterexample(prover_json_path)
        except ValueError:
            counterexample = None
        if counterexample is not None:
            module = str(counterexample.get("module_file") or "")
            spec_function = str(counterexample.get("spec_function") or "")
            function = spec_function[:-5] if spec_function.endswith("_spec") else spec_function
            if module:
                eligible_modules.add(module)
                eligible_module_functions.add((module, function))
            sources.append({
                "kind": "prover_counterexample",
                "path": str(counterexample.get("prover_report_path")),
                "target": f"move_stdlib_{module}" if module else None,
                "protocol": "move-stdlib",
                "module": module,
                "function": function,
                "model": counterexample.get("model"),
            })
    return {
        "eligible_modules": sorted(eligible_modules),
        "eligible_module_functions": sorted(eligible_module_functions),
        "sources": sources,
    }
