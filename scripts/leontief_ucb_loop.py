#!/usr/bin/env python3
"""Canonical entrypoint for SHADOW Leontief, UCB1 & Multi-Graph Feedback Loop.

Delegates directly to 'scripts/ops/shadow_multi_graph_feedback_daemon.py'.
No dummy loops; writes real HelixDB, DuckPGQ, Graphnosis .gai, PUMA .metta,
and verified Apache Arrow IPC v2 priors.

PKG165-T5: this orchestrator entrypoint is now also the LIVE caller of the
cross-framework collaboration bridge ('XFW-*' jobs were previously produced
by tests only). One bridge sweep runs BEFORE the daemon loop starts and then
periodically (default every 900 s, 'SHADOW_XFW_BRIDGE_INTERVAL_SECS'; '0'
disables) in a guarded daemon thread. The sweep is lock-protected and
idempotent (INSERT OR IGNORE + job-id dedup) and fail-soft: a bridge error
is logged as JSON and NEVER kills the canonical feedback loop. It also feeds
the persistent 4D MAP-Elites archive / 10D Pareto front and runs the Petri
closure queue step. No synthetic rewards or pulls are ever produced here.

ERSIN5-LEONTIEF-LIVE-INPUTS: the one-shot cross-node canary
('SHADOW_CROSS_NODE_EFFECT_ONCE=1') provisions its REAL live inputs inside
the validated isolated staging dirs BEFORE the writer runs: canonical
174/99 dual-graph rehydration (strictly zero-overwrite), the PKG165-T5
measured-input artifact compiled from the staged real sources only, and a
generation/checkpoint/package identity inventory of every pkg148 writer
input. Missing inputs are reported with their EXACT identity - never as a
measured zero ('SHADOW_CROSS_NODE_AUTO_LIVE_INPUTS=0' keeps pure manual
staging). The canonical writer/reader contract is reused unchanged; no
parallel math pipeline is created here.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "scripts" / "ops"), str(REPO_ROOT / "edge_memory"), str(REPO_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from scripts.ops.shadow_multi_graph_feedback_daemon import (  # noqa: E402
    DEFAULT_IPC_DIR,
    DEFAULT_MEMORY_DIR,
    main as daemon_main,
)


def _validated_runtime_dir(raw, *, name: str, create: bool = True) -> Path:
    """Fail-closed runtime directory validation (PKG165 CodeRabbit major 1).

    Every directory used by this entrypoint's WRITE steps (bridge sweep,
    measured-inputs artifact, grounded SMT queue) is validated BEFORE any
    write: empty paths, existing non-directory entries (files, dangling
    symlinks) and paths that cannot be created raise ValueError -- never an
    unintended write location.
    """
    text = str(raw or "").strip()
    if not text:
        raise ValueError(f"empty_{name}_dir")
    candidate = Path(text).expanduser()
    if candidate.exists():
        if not candidate.is_dir():
            raise ValueError(f"{name}_dir_is_not_a_directory:{candidate}")
        try:
            return candidate.resolve()
        except OSError as exc:
            raise ValueError(f"{name}_dir_unresolvable:{exc}") from exc
    if not create:
        raise ValueError(f"missing_{name}_dir:{candidate}")
    try:
        candidate.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ValueError(f"cannot_create_{name}_dir:{candidate}:{exc}") from exc
    if not candidate.is_dir():
        raise ValueError(f"{name}_dir_creation_failed:{candidate}")
    return candidate


def _xfw_bridge_dirs() -> tuple:
    """Resolve + validate the bridge dirs exactly like the daemon defaults."""
    ipc_dir = _validated_runtime_dir(
        os.environ.get("SHADOW_IPC_DIR", str(DEFAULT_IPC_DIR)), name="ipc"
    )
    memory_dir = _validated_runtime_dir(
        os.environ.get("SHADOW_MEMORY_DIR", str(DEFAULT_MEMORY_DIR)), name="memory"
    )
    return ipc_dir, memory_dir


def _run_measured_inputs_step(*, ipc_dir: Path, memory_dir: Path) -> dict:
    """PKG165-T5: refresh the unified-math MEASURED input artifact + dual-graph.

    The daemon fails closed with 'missing_measured_input_file' when
    'unified_math_prob_inputs.json' is absent, which killed every VM cycle
    BEFORE the Leontief-UCB1 writer could run. This step compiles the
    artifact from the node's REAL measured sources (fail-closed inside the
    producer when the data is insufficient) and rehydrates the canonical
    174/99 DualGraph snapshot only when dual_graph_state.json is missing.
    """
    from research.quality_atlas.unified_math_measured_inputs import (
        publish_unified_math_measured_inputs,
        rehydrate_canonical_dual_graph_if_missing,
    )

    dual = rehydrate_canonical_dual_graph_if_missing(memory_dir)
    measured = publish_unified_math_measured_inputs(ipc_dir=ipc_dir, memory_dir=memory_dir)
    return {"dual_graph": dual, "measured_inputs": measured}


def _run_grounded_smt_step(*, ipc_dir: Path, memory_dir: Path) -> dict:
    """PKG165-T5/PKG167: REAL prover counterexample -> BYTECODE_GROUNDED_SMT2 queue.

    The Triple-SMT racer only races grounded theorems and had total_races=0
    because no producer existed. This step derives AT MOST ONE theorem from
    the node's REAL sui-prover full-run report (fail-closed without a real
    counterexample; F-46: never a synthetic template; the stale calibration
    matrix is never a ground truth).
    """
    from src.sui_audit_workflow.grounded_smt_queue_producer import (
        DEFAULT_QUEUE_DIR as GROUNDED_QUEUE_DEFAULT,
        produce_grounded_smt2_from_prover_report,
    )

    queue_dir = _validated_runtime_dir(
        os.environ.get("SHADOW_GROUNDED_SMT_QUEUE", GROUNDED_QUEUE_DEFAULT),
        name="grounded_smt_queue",
    )

    candidates = []
    env_paths = os.environ.get("SHADOW_PROVER_REPORT", "").strip()
    if env_paths:
        candidates.extend(Path(p) for p in env_paths.split(":") if p.strip())
    candidates.append(ipc_dir / "sui_prover_last_run.json")
    # The prover run dirs live under <prod-root>/runs (ipc_dir = <prod>/ipc).
    # Include the timestamped prover-full-*.json ARCHIVES: 'latest' can be
    # overwritten by a newer run whose counterexample set differs, while the
    # archive still carries the REAL primary counterexample.
    for runs_root in (ipc_dir.parent / "runs", memory_dir.parent.parent / "runs"):
        if runs_root.is_dir():
            try:
                candidates.extend(
                    sorted(
                        runs_root.glob("*/prover/prover-full-*.json"),
                        key=lambda p: p.stat().st_mtime,
                        reverse=True,
                    )[:4]
                )
            except OSError:
                pass
    for candidate in candidates:
        if not candidate.is_file():
            continue
        try:
            return produce_grounded_smt2_from_prover_report(candidate, queue_dir=queue_dir)
        except ValueError:
            continue
    return {
        "status": "NO_REAL_COUNTEREXAMPLE",
        "candidates_checked": [str(candidate) for candidate in candidates],
    }


def _run_xfw_bridge_sweep(*, node_id: str, ipc_dir: Path, memory_dir: Path, max_enqueue=None) -> dict:
    """One live cross-framework bridge sweep (XFW-* enqueue + Petri queue step).

    PKG167-audit: the enqueue is bounded by grounded eligibility -- only
    targets with REAL grounded evidence (grounded SMT2 theorems / prover
    counterexamples) may enter the validation queue; unbounded decompiler
    surfaces are reported as ineligible and never enqueued.
    """
    from scripts.ops.cross_framework_orchestration_bridge import run_cross_framework_bridge
    from src.sui_audit_workflow.grounded_smt_queue_producer import (
        DEFAULT_QUEUE_DIR as GROUNDED_QUEUE_DEFAULT,
        collect_grounded_eligibility,
    )

    queue_dir = _validated_runtime_dir(
        os.environ.get("SHADOW_GROUNDED_SMT_QUEUE", GROUNDED_QUEUE_DEFAULT),
        name="grounded_smt_queue",
    )
    eligibility = collect_grounded_eligibility(queue_dir=queue_dir)
    kwargs = {
        "node_id": node_id,
        "ipc_dir": ipc_dir,
        "memory_dir": memory_dir,
        "grounded_eligibility": eligibility,
    }
    if max_enqueue is not None:
        kwargs["max_enqueue"] = int(max_enqueue)
    return run_cross_framework_bridge(**kwargs)


def _run_cross_node_effect_step(*, ipc_dir: Path, memory_dir: Path) -> dict:
    """Execute one explicitly configured, isolated cross-node canary.

    This path is intentionally environment-gated.  It never starts/stops a
    service and never selects a production bus on its own: the caller must
    provide the canonical export, package binding and (for evidence import)
    the lane directory plus its independent evidence binding.
    """
    from scripts.ops.cross_framework_orchestration_bridge import run_cross_node_ucb_effect

    canonical_raw = (
        os.environ.get("SHADOW_CROSS_NODE_CANONICAL_EXPORT", "").strip()
        or os.environ.get("SHADOW_LEONTIEF_CANONICAL_EXPORT", "").strip()
    )
    if not canonical_raw:
        return {"status": "GENERATION_MISSING", "error": "SHADOW_CROSS_NODE_CANONICAL_EXPORT is required", "exit_code": 2, "E2": 0, "E3": 0}
    evidence_raw = os.environ.get("SHADOW_CROSS_NODE_EVIDENCE_DIR", "").strip()
    evidence_generation = None
    evidence_generation_raw = os.environ.get("SHADOW_CROSS_NODE_EVIDENCE_GENERATION", "").strip()
    if evidence_generation_raw:
        evidence_generation = json.loads(evidence_generation_raw)
    target_raw = os.environ.get("SHADOW_CROSS_NODE_TARGET_BUS", "").strip()
    steps_raw = os.environ.get("SHADOW_CROSS_NODE_STEPS", "").strip()
    from scripts.ops.sync_jetson_leontief_cross_node import validate_cross_node_steps
    try:
        steps = validate_cross_node_steps(steps_raw if steps_raw else None)
    except ValueError as exc:
        return {"status": "INVALID_STEPS", "error": str(exc), "exit_code": 2, "E2": 0, "E3": 0}
    return run_cross_node_ucb_effect(
        ipc_dir=ipc_dir,
        memory_dir=memory_dir,
        canonical_export=Path(canonical_raw),
        package_digest=os.environ.get("SHADOW_CROSS_NODE_PACKAGE_DIGEST", "").strip() or None,
        evidence_dir=Path(evidence_raw) if evidence_raw else None,
        evidence_generation=evidence_generation,
        evidence_package_digest=os.environ.get("SHADOW_CROSS_NODE_EVIDENCE_PACKAGE_DIGEST", "").strip() or None,
        target_bus=Path(target_raw) if target_raw else None,
        reader_id=os.environ.get("SHADOW_CROSS_NODE_READER_ID", "cross-node-reader"),
        steps=steps,
    )


def _reject_repo_checkout_canary_dirs(ipc_dir: Path, memory_dir: Path) -> None:
    """The repo checkout itself is never an isolated canary directory.

    ERSIN5-LEONTIEF-LIVE-INPUTS guard: the live-input provisioning below
    writes only into the validated isolated canary dirs, so those dirs must
    be strictly OUTSIDE the repo checkout (equal to, above or below
    REPO_ROOT would pollute the shared worktree).
    """
    root = REPO_ROOT.resolve()
    for directory in (ipc_dir.resolve(), memory_dir.resolve()):
        if directory == root or root in directory.parents or directory in root.parents:
            raise ValueError(
                "cross-node canary path must be outside the repo checkout:"
                f" {directory}"
            )


def _cross_node_priors_candidate_paths(ipc_dir: Path, memory_dir: Path) -> tuple:
    """Priors candidate paths in the pkg148 selection's exact order."""
    return (
        (memory_dir / "leontief_atlas_priors.json", "base_memory"),
        (ipc_dir / "leontief_atlas_priors.json", "base_ipc"),
        (ipc_dir / "jetson" / "leontief_atlas_priors.json", "jetson"),
    )


def _materialize_live_leontief_json_inputs(
    *, ipc_dir: Path, memory_dir: Path, mirror_held_base: bool = False
) -> dict:
    """Bind real Arrow snapshots to the JSON input consumed by the UCB writer.

    Base siblings are repaired independently.  During the daemon's held Jetson
    handoff window its resolver deliberately accepts only the held BASE memory
    envelope; in that case the exact same held base Arrow also supplies the
    memory compatibility JSON.  No Jetson result is relabelled as the base and
    no Arrow is copied or overwritten.  The receipt-bound Jetson lane keeps its
    own delivery contract and is never "receipt repaired" here.
    """
    from research.quality_atlas.release_learning import (
        materialize_canonical_leontief_json_from_arrow,
    )

    ipc_arrow = ipc_dir / "leontief_atlas_priors.arrow"
    memory_arrow = memory_dir / "leontief_atlas_priors.arrow"
    ipc_json = ipc_dir / "leontief_atlas_priors.json"
    memory_json = memory_dir / "leontief_atlas_priors.json"
    window: dict = {"status": "NOT_REQUESTED"}
    memory_source = memory_arrow
    memory_expected = None
    if mirror_held_base:
        try:
            from scripts.ops import shadow_multi_graph_feedback_daemon as daemon

            canonical_handoff = ipc_dir / "jetson" / "canonical_vm_leontief_atlas_priors.arrow"
            window = daemon._jetson_generation_window_state(
                memory_dir,
                ipc_dir,
                canonical_export_path=(
                    canonical_handoff if canonical_handoff.is_file() else None
                ),
            )
            if window.get("hold_base") is True:
                held_arrow = ipc_arrow if ipc_arrow.is_file() else memory_arrow
                memory_source = held_arrow
                memory_expected = {
                    "snapshot_sha256": window.get("base_snapshot_sha256"),
                    "generation_id": window.get("base_generation_id"),
                }
        except Exception as exc:  # noqa: BLE001 - report and keep fail-closed
            window = {"status": "ERROR", "error": f"{type(exc).__name__}: {exc}"}

    requests = [(ipc_arrow, ipc_json, "base_ipc", None)]
    requests.append((
        memory_source,
        memory_json,
        "held_base_memory" if memory_source != memory_arrow else "base_memory",
        memory_expected,
    ))
    documents = []
    seen = set()
    for source, target, source_kind, expected in requests:
        key = (str(source), str(target))
        if key in seen:
            continue
        seen.add(key)
        if not source.is_file():
            documents.append({
                "source": source_kind,
                "status": "MISSING_INPUT",
                "arrow_path": str(source),
                "json_path": str(target),
                "readback_verified": False,
            })
            continue
        try:
            result = materialize_canonical_leontief_json_from_arrow(
                source, json_path=target, expected_generation=expected
            )
            documents.append({"source": source_kind, **result})
        except Exception as exc:  # noqa: BLE001 - exact structured blocker
            documents.append({
                "source": source_kind,
                "status": "ERROR",
                "arrow_path": str(source),
                "json_path": str(target),
                "error": f"{type(exc).__name__}: {exc}",
                "readback_verified": False,
            })
    bound = [entry for entry in documents if entry.get("readback_verified") is True]
    errors = [entry for entry in documents if entry.get("status") == "ERROR"]
    return {
        "status": "ERROR" if errors else "COMPLETE" if bound else "MISSING_INPUT",
        "documents": documents,
        "bound_count": len(bound),
        "materialized_count": sum(entry.get("status") == "MATERIALIZED" for entry in documents),
        "jetson_generation_window": window,
        "arrow_files_overwritten": 0,
        "petri_signatures_synthesized": 0,
    }


def _inventory_priors_document(path: Path, source: str) -> dict:
    """Read-only generation/checkpoint/package identity of one priors candidate.

    ERSIN5-LEONTIEF-REVIEW-HARDENING (CodeRabbit a): a JSON root of []/null
    is a STRUCTURED inventory error, never an AttributeError.  The mapping
    is validated before any .get(); the candidate is reported as present
    but structurally unusable (valid_root=False + inventory_error), so the
    live-input report and the canary below keep running and main processes
    the exact identity (missing != measured_zero).
    """
    entry: dict = {"source": source, "path": str(path), "present": path.is_file()}
    if not entry["present"]:
        return entry
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        entry["readable"] = False
        entry["error"] = f"{type(exc).__name__}: {exc}"
        return entry
    if not isinstance(document, dict):
        entry.update(
            {
                "readable": True,
                "valid_root": False,
                "inventory_error": "priors_document_root_not_object",
                "root_type": type(document).__name__,
                "snapshot_sha256": None,
                "checkpoint_seq": None,
                "generation_id": None,
                "package_digest": None,
                "priors_rows": None,
                "arrow_sibling_present": (path.parent / "leontief_atlas_priors.arrow").is_file(),
            }
        )
    else:
        rows = document.get("priors")
        entry.update(
            {
                "readable": True,
                "valid_root": True,
                "snapshot_sha256": document.get("snapshot_sha256"),
                "checkpoint_seq": document.get("checkpoint_seq"),
                "generation_id": document.get("generation_id"),
                "package_digest": document.get("package_digest"),
                "priors_rows": len(rows) if isinstance(rows, list) else None,
                "arrow_sibling_present": (path.parent / "leontief_atlas_priors.arrow").is_file(),
            }
        )
    if source == "jetson":
        # ERSIN5-LEONTIEF-REVIEW-HARDENING (CodeRabbit b): the Jetson lane
        # is usable only with its bound delivery receipt; the read-only
        # binding status (with the exact structured reason) is part of the
        # candidate identity.  Fail-soft: an inventory problem never kills
        # the report or the canary.
        try:
            from research.quality_atlas.unified_math_measured_inputs import (
                bind_jetson_lane_delivery_receipt,
            )

            entry["delivery_receipt"] = bind_jetson_lane_delivery_receipt(path)
        except Exception as exc:  # noqa: BLE001 - inventory stays fail-soft
            entry["delivery_receipt"] = {
                "source": "jetson_lane",
                "priors_path": str(path),
                "bound": False,
                "error": f"{type(exc).__name__}: {exc}",
            }
    return entry


def _inventory_canonical_export() -> dict:
    """Read-only identity of the canonical Jetson Arrow export (no substitute)."""
    raw = (
        os.environ.get("SHADOW_CROSS_NODE_CANONICAL_EXPORT", "").strip()
        or os.environ.get("SHADOW_LEONTIEF_CANONICAL_EXPORT", "").strip()
    )
    if not raw:
        return {
            "status": "MISSING",
            "missing_input": "SHADOW_CROSS_NODE_CANONICAL_EXPORT",
        }
    path = Path(raw).expanduser()
    if not path.is_file():
        return {"status": "MISSING", "missing_input": "canonical_export_file", "path": str(path)}
    try:
        from scripts.ops.run_jetson_cuda_leontief_worker import (
            read_canonical_leontief_generation,
        )

        identity = read_canonical_leontief_generation(path)
    except Exception as exc:  # noqa: BLE001 - identity report, never a bypass
        return {
            "status": "INVALID",
            "missing_input": "canonical_export_identity",
            "path": str(path),
            "error": f"{type(exc).__name__}: {exc}",
        }
    return {"status": "PRESENT", **identity}


def _inventory_target_bus(ipc_dir: Path) -> dict:
    """Read-only identity of the explicit isolated target bus."""
    raw = os.environ.get("SHADOW_CROSS_NODE_TARGET_BUS", "").strip()
    if not raw:
        return {"status": "MISSING", "missing_input": "SHADOW_CROSS_NODE_TARGET_BUS"}
    path = Path(raw).expanduser()
    try:
        inside = path.parent.resolve() == Path(ipc_dir).resolve()
    except OSError:
        inside = False
    return {
        "status": "PRESENT" if path.is_file() else "ABSENT_WRITER_CREATES",
        "path": str(path),
        "inside_isolated_ipc_dir": inside,
    }


def _prepare_cross_node_live_inputs(*, ipc_dir: Path, memory_dir: Path) -> dict:
    """ERSIN5-LEONTIEF-LIVE-INPUTS: provision + inventory the canary live inputs.

    Exact traced chain (the canonical pkg148 contract is reused unchanged;
    no parallel math pipeline is created):
      this one-shot caller -> canonical Jetson Arrow export identity ->
      generation-bound priors candidate (base memory/ipc pair or the
      receipt-bound ipc/jetson/ lane) -> dual_graph_state.json ->
      measured input JSON (unified_math_prob_inputs.json) ->
      research.quality_atlas.release_learning.plan_next_audit_assignments
      (pkg148 Leontief-UCB1 writer, STRICT SQLite WAL bus) ->
      load_verified_leontief_ucb1_next_assignments_from_bus (fail-closed
      generation-bound reader) -> assignments.

    A fresh isolated staging dir previously ALWAYS failed as
    SKIPPED_LIVE_INPUTS_MISSING ("dual_graph_state.json is missing") before
    the writer could run, because the one-shot had no live-input
    provisioning. This step closes exactly that wiring gap:

    - dual_graph_state.json is rehydrated from the canonical 174/99 anchors
      STRICTLY zero-overwrite (an existing live snapshot is never touched;
      the rehydration provenance records the canonical origin, so it is
      never presented as a measurement).
    - unified_math_prob_inputs.json is compiled by the PKG165-T5 producer
      from the staged REAL sources only; a missing source is reported as
      MISSING with its exact identity - never as a measured zero, never
      fabricated (missing != measured_zero).
    - every writer input is inventoried with its generation/checkpoint/
      package identity, so a failed canary reports the EXACT remaining
      missing input instead of a generic skip.

    All writes stay inside the already-validated isolated canary dirs
    (production/default and repo-checkout paths were rejected before this
    step runs).
    """
    report: dict = {}
    # Close the real Arrow -> JSON compatibility gap BEFORE the measured
    # producer and generation-bound selector inspect their inputs.  Only the
    # two base lanes are materialized; a Jetson delivery still needs its own
    # authentic hash-bound receipt and is never reconstructed here.
    report["json_materialization"] = _materialize_live_leontief_json_inputs(
        ipc_dir=ipc_dir, memory_dir=memory_dir, mirror_held_base=False
    )
    try:
        from research.quality_atlas.unified_math_measured_inputs import (
            rehydrate_canonical_dual_graph_if_missing,
        )

        report["dual_graph"] = rehydrate_canonical_dual_graph_if_missing(memory_dir)
    except Exception as exc:  # noqa: BLE001 - provisioning stays fail-soft
        report["dual_graph"] = {"status": "ERROR", "error": f"{type(exc).__name__}: {exc}"}
    try:
        from research.quality_atlas.unified_math_measured_inputs import (
            publish_unified_math_measured_inputs,
        )

        report["measured_inputs"] = publish_unified_math_measured_inputs(
            ipc_dir=ipc_dir, memory_dir=memory_dir
        )
    except ValueError as exc:
        # Fail-closed producer contract: report the exact missing measured
        # source (missing != measured_zero); nothing is written.
        report["measured_inputs"] = {"status": "MISSING_MEASURED_INPUTS", "error": str(exc)}
    except Exception as exc:  # noqa: BLE001 - provisioning stays fail-soft
        report["measured_inputs"] = {"status": "ERROR", "error": f"{type(exc).__name__}: {exc}"}
    report["priors_candidates"] = [
        _inventory_priors_document(path, source)
        for path, source in _cross_node_priors_candidate_paths(ipc_dir, memory_dir)
    ]
    report["canonical_export"] = _inventory_canonical_export()
    report["target_bus"] = _inventory_target_bus(ipc_dir)
    missing: list = []
    if str((report.get("dual_graph") or {}).get("status")) not in (
        "ALREADY_PRESENT",
        "REHYDRATED",
    ):
        missing.append("dual_graph_state.json")
    if str((report.get("measured_inputs") or {}).get("status")) != "PUBLISHED":
        missing.append("unified_math_prob_inputs.json")
    if not any(
        candidate.get("present")
        and candidate.get("readable")
        and candidate.get("valid_root")
        for candidate in report["priors_candidates"]
    ):
        # The writer needs exactly ONE generation-bound priors source; the
        # selection validates which candidate binds. Only the total absence
        # of every STRUCTURALLY USABLE candidate is a missing input (exact
        # identity below): a present candidate whose JSON root is not an
        # object (CodeRabbit a) or that is unreadable is reported as its own
        # structured inventory error and counts as absent here -- never as a
        # measured zero. Generation/package/receipt binding stays the
        # writer's authoritative guard.
        missing.append("priors_candidates:none_of(base_memory,base_ipc,jetson)")
    if str((report.get("canonical_export") or {}).get("status")) != "PRESENT":
        missing.append("canonical_export")
    if str((report.get("target_bus") or {}).get("status")) == "MISSING":
        missing.append("target_bus")
    report["status"] = "COMPLETE" if not missing else "PARTIAL_MISSING_INPUTS"
    report["missing_inputs"] = missing
    return report


def _run_control_validation_once(*, ipc_dir: Path, memory_dir: Path) -> dict:
    """Run measured input -> WAL queue -> canonical verifier in isolation.

    The existing daemon reader/trigger/verifier and the canonical Petri writer
    are reused unchanged. Only an explicit isolated bus is accepted; no
    service is started and no production/default path can be selected.
    """
    from scripts.ops import shadow_multi_graph_feedback_daemon as daemon
    from scripts.ops.sync_jetson_leontief_cross_node import validate_cross_node_canary_layout
    from scripts.real_dual_solver_smt_racer import (
        publish_measured_input_validation_witnesses,
        resolve_measured_input_source,
    )
    from src.sui_audit_workflow.scheduler import evaluate_control_validation_decision

    ipc_dir, memory_dir, bus_path = validate_cross_node_canary_layout(
        ipc_dir=ipc_dir,
        memory_dir=memory_dir,
        target_bus=ipc_dir / "shadow_ipc_bus.sqlite3",
    )
    _reject_repo_checkout_canary_dirs(ipc_dir, memory_dir)
    if not bus_path.is_file():
        raise ValueError(f"missing_isolated_validation_bus:{bus_path}")
    measured_path = ipc_dir / "unified_math_prob_inputs.json"
    if not measured_path.is_file():
        raise ValueError(f"missing_measured_input_file:{measured_path}")

    # A retry must not depend on a fresh WAL row: a previous verifier error
    # may already have ACKed a structurally valid receipt.  Carry forward
    # only reports from a zero-exit verifier run; error reports are decisions
    # inputs for that failed run, never proof that its retry can be skipped.
    status_path = ipc_dir / "control_validation_status.json"
    previous_status: dict = {}
    if status_path.is_file():
        try:
            loaded_status = json.loads(status_path.read_text(encoding="utf-8"))
            if isinstance(loaded_status, dict):
                previous_status = loaded_status
        except (OSError, UnicodeError, ValueError):
            previous_status = {}
    raw_report_states = previous_status.get("control_job_reports")
    stored_report_states = {
        str(job_id): dict(state)
        for job_id, state in (raw_report_states or {}).items()
        if isinstance(state, dict)
    } if isinstance(raw_report_states, dict) else {}
    previous_verifier = previous_status.get("ptb_verifier")
    if isinstance(previous_verifier, dict) and previous_verifier.get("exit_code") == 0:
        previous_report_path = str(previous_verifier.get("report_path") or "")
        for raw_job_id in previous_status.get("confirmed_job_ids") or []:
            job_id = str(raw_job_id)
            if job_id and previous_report_path:
                stored_report_states.setdefault(job_id, {
                    "report_path": previous_report_path,
                    "exit_code": 0,
                    "status": str(previous_verifier.get("status") or ""),
                })

    cursor_state: dict = {}
    baseline = daemon._wait_for_validation_queue_change(
        bus_path, cursor_state, timeout_secs=0.0, poll_interval_secs=0.05
    )
    published = publish_measured_input_validation_witnesses(measured_path, bus_path)
    control_job_ids = list(dict.fromkeys(
        str(job_id)
        for job_id in (published.get("bound_job_ids") or published.get("new_job_ids") or [])
        if str(job_id)
    ))

    def report_receipt(report: dict, job_id: str) -> dict:
        receipts = report.get("receipts")
        if not isinstance(receipts, list):
            return {}
        return next((
            row for row in receipts
            if isinstance(row, dict) and job_id in {
                str(value) for value in (row.get("processed_job_ids") or [row.get("job_id")])
            }
        ), {})

    report_payloads: dict[str, dict] = {}
    completed_job_ids: set[str] = set()
    for job_id in control_job_ids:
        state = stored_report_states.get(job_id) or {}
        if state.get("exit_code") != 0:
            continue
        stored_path = Path(str(state.get("report_path") or ""))
        if not stored_path.is_file():
            continue
        try:
            stored_payload = json.loads(stored_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            continue
        processed = stored_payload.get("processed_job_ids") if isinstance(stored_payload, dict) else None
        if (
            not isinstance(stored_payload, dict)
            or stored_payload.get("schema_version") != daemon.PTB_VERIFIER_REPORT_SCHEMA
            or not isinstance(stored_payload.get("summary"), dict)
            or not isinstance(processed, list)
            or job_id not in processed
            or not report_receipt(stored_payload, job_id)
        ):
            continue
        report_payloads[job_id] = stored_payload
        completed_job_ids.add(job_id)

    petri_provenance: dict = {"status": "NOT_DECLARED_IN_MEASURED_INPUT"}
    petri_path = None
    try:
        resolved_petri = resolve_measured_input_source(
            measured_path, "petri_closure_signatures"
        )
        petri_path = Path(resolved_petri["source_path"])
        petri_provenance = {
            "status": "BOUND",
            "measured_input_sha256": resolved_petri["measured_input_sha256"],
            "source_sha256": resolved_petri["source_sha256"],
            "path": resolved_petri["source_path"],
        }
    except ValueError as exc:
        # An unbound source must never fall through to daemon default/env
        # resolution; no Petri functions/effects are synthesized from priors.
        petri_provenance = {"status": "MISSING_INPUT", "error": str(exc)}
    if petri_path is not None:
        petri = daemon._run_petri_closure_queue_step(ipc_dir, signature_path=petri_path)
    else:
        petri = {
            "status": "MISSING_INPUT",
            "enqueued": 0,
            "new_job_ids": [],
            "ptb_enqueue_count": 0,
            "error": petri_provenance.get("error"),
            "provenance": petri_provenance,
        }

    observed = daemon._wait_for_validation_queue_change(
        bus_path, cursor_state, timeout_secs=1.0, poll_interval_secs=0.05
    )
    # DEDUPED measured jobs are not fresh WAL entries.  Re-open only those
    # without a usable zero-exit report and feed their existing queue rows
    # through the canonical trigger; completed jobs stay report-only.
    observed["ptb_candidate_job_ids"] = [
        str(job_id) for job_id in (observed.get("ptb_candidate_job_ids") or [])
        if str(job_id) not in completed_job_ids
    ]
    open_job_ids = [job_id for job_id in control_job_ids if job_id not in completed_job_ids]
    if open_job_ids:
        import sqlite3

        connection = sqlite3.connect(str(bus_path))
        try:
            entries = list(observed.get("new_entries") or [])
            entry_ids = {
                str(entry.get("job_id") or "")
                for entry in entries if isinstance(entry, dict)
            }
            candidates = list(observed.get("ptb_candidate_job_ids") or [])
            for job_id in open_job_ids:
                queued = connection.execute(
                    "SELECT job_id, primary_tool FROM ipc_validation_queue WHERE job_id = ?",
                    (job_id,),
                ).fetchone()
                if queued is None:
                    continue
                if job_id not in entry_ids:
                    entries.append({
                        "job_id": job_id,
                        "primary_tool": str(queued[1] or ""),
                        "ptb_trigger": True,
                    })
                    entry_ids.add(job_id)
                if job_id not in candidates:
                    candidates.append(job_id)
            observed["new_entries"] = entries
            observed["ptb_candidate_job_ids"] = candidates
        finally:
            connection.close()
    retry_candidates: dict = {}
    trigger = daemon._prepare_ptb_verifier_trigger(observed, retry_candidates)
    verifier = None
    if int(trigger.get("ptb_enqueue_count", 0) or 0) > 0:
        verifier_script_raw = os.environ.get(
            "SHADOW_CONTROL_VALIDATION_VERIFIER_SCRIPT", ""
        ).strip()
        verifier = daemon._run_ptb_verifier_feedback(
            ipc_dir,
            trigger,
            timeout_secs=float(os.environ.get(
                "SHADOW_CONTROL_VALIDATION_VERIFIER_TIMEOUT_SECS", "900"
            )),
            verifier_script=Path(verifier_script_raw) if verifier_script_raw else None,
        )
        daemon._record_ptb_verifier_outcome(retry_candidates, trigger, verifier)

    confirmed = list((verifier or {}).get("confirmed_job_ids") or [])
    reported = list(observed.get("new_job_ids") or [])
    ack_confirmed = list(dict.fromkeys(
        confirmed + [job_id for job_id in control_job_ids if job_id in completed_job_ids]
    ))
    ack_ids = daemon._daemon_select_confirmed_ack_ids(
        reported,
        list(observed.get("ptb_candidate_job_ids") or []),
        cycle_status="CONTROL_ONLY",
        ptb_confirmed_job_ids=ack_confirmed,
    )
    ack_ids = daemon._daemon_inbox_ack_filter(bus_path, ack_ids)
    ack = {"status": "NOT_REQUIRED", "acked": 0}
    if ack_ids:
        complete = bool(reported) and set(reported) <= set(ack_ids)
        ack = daemon._daemon_inbox_ack_mark(
            bus_path,
            ack_ids,
            advance_cursor_rowid=(
                int(observed.get("cursor_rowid", 0) or 0) if complete else None
            ),
            bus_epoch=str(observed.get("bus_epoch") or "") or None,
        )

    # Reader decision: bind the actual verifier report back to the measured
    # binding and queue row. No decision below writes an evidence tier.
    report_payload: dict = {}
    report_path = Path(str((verifier or {}).get("report_path") or ""))
    if report_path.is_file():
        try:
            loaded = json.loads(report_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                report_payload = loaded
        except (OSError, ValueError):
            report_payload = {}
    processed_now = report_payload.get("processed_job_ids")
    processed_now = processed_now if isinstance(processed_now, list) else []
    for job_id in control_job_ids:
        if job_id not in processed_now or not report_receipt(report_payload, job_id):
            continue
        # Keep the current report visible to the reader even on verifier
        # error, but only a zero-exit confirmed report completes a retry.
        report_payloads[job_id] = report_payload
        if (verifier or {}).get("exit_code") == 0 and job_id in confirmed:
            completed_job_ids.add(job_id)
            stored_report_states[job_id] = {
                "report_path": str((verifier or {}).get("report_path") or ""),
                "exit_code": 0,
                "status": str((verifier or {}).get("status") or ""),
            }
    decisions = []
    import sqlite3

    connection = sqlite3.connect(str(bus_path))
    connection.row_factory = sqlite3.Row
    try:
        for job_id in control_job_ids:
            bound = connection.execute(
                "SELECT payload FROM ipc_control_validation_bindings WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            queued = connection.execute(
                "SELECT * FROM ipc_validation_queue WHERE job_id = ?", (job_id,)
            ).fetchone()
            if bound is None or queued is None:
                continue
            binding = json.loads(str(bound[0]))
            queue_row = dict(queued)
            job_report = report_payloads.get(job_id) or {}
            receipt = report_receipt(job_report, job_id)
            decisions.append(evaluate_control_validation_decision(
                binding=binding,
                queue_row=queue_row,
                verifier_report=job_report,
                verifier_receipt=receipt,
            ))
    finally:
        connection.close()

    petri_closed = (
        petri_provenance.get("status") == "BOUND"
        and str(petri.get("status")) in ("SOLUTIONS_READY", "NO_QUEUE_CANDIDATE")
    )
    verifier_ok = verifier is not None and bool(verifier.get("ok"))
    identity_reasons = {
        "job_id_missing", "run_id_missing", "checkpoint_missing",
        "package_digest_invalid", "formula_sha256_invalid",
        "source_sha256_invalid", "mv_sha256_invalid",
        "queue_job_id_mismatch", "queue_run_id_mismatch",
        "queue_target_protocol_mismatch", "queue_target_module_mismatch",
        "queue_target_function_mismatch", "queue_package_digest_mismatch",
        "queue_checkpoint_mismatch", "queue_formula_sha256_mismatch",
        "queue_source_sha256_mismatch", "queue_mv_sha256_mismatch",
        "verifier_job_id_mismatch", "verifier_target_mismatch",
        "verifier_package_digest_mismatch", "verifier_checkpoint_mismatch",
        "verifier_checkpoint_pair_mismatch", "verifier_processing_not_confirmed",
    }
    bindings_valid = len(decisions) == len(control_job_ids) and all(
        decision.get("processing_confirmed") is True
        and not any(
            str(reason) in identity_reasons
            for reason in (decision.get("reasons") or [])
        )
        for decision in decisions
    )
    all_bound_completed = bool(control_job_ids) and all(
        job_id in completed_job_ids for job_id in control_job_ids
    )
    closed = (
        petri_closed
        and all_bound_completed
        and (verifier is None or verifier_ok)
        and bindings_valid
    )
    result = {
        "schema_version": "pkg174-control-validation-v1",
        "status": "CONTROL_VALIDATION_OK" if closed else "CONTROL_VALIDATION_INCOMPLETE",
        "baseline_reason": baseline.get("reason"),
        "measured_writer": published,
        "petri_input_provenance": petri_provenance,
        "petri_closure_status": petri.get("status"),
        "petri_closure": petri,
        "validation_queue_new_job_ids": list(observed.get("new_job_ids") or []),
        "validation_queue_trigger": observed,
        "ptb_verifier_status": (verifier or {}).get("status"),
        "ptb_verifier_exit_code": (verifier or {}).get("exit_code"),
        "ptb_verifier": verifier,
        "confirmed_job_ids": confirmed,
        "ack": ack,
        "reader_decisions": decisions,
        "control_bindings_valid": bindings_valid,
        "control_job_reports": {
            job_id: stored_report_states[job_id]
            for job_id in control_job_ids
            if job_id in completed_job_ids and job_id in stored_report_states
        },
        "exit_code": 0 if closed else 2,
        "E2": 0,
        "E3": 0,
        "full_loop_accepted": False,
        "production_claim": False,
    }
    daemon._atomic_write_json(status_path, result)
    return result


def _xfw_sweep_log_line(result: dict, *, phase: str = "periodic") -> str:
    return json.dumps(
        {
            "event": "xfw_bridge_sweep",
            "phase": phase,
            "status": result.get("status"),
            "candidates_ranked": result.get("candidates_ranked"),
            "candidates_enqueued_pending": result.get("candidates_enqueued_pending"),
            "candidates_requeued_pending": result.get("candidates_requeued_pending"),
            "map_elites_status": (result.get("map_elites") or {}).get("status"),
            "petri_closure_status": (result.get("petri_closure") or {}).get("status"),
            "mainnet_tx_count": result.get("mainnet_tx_count", 0),
        },
    )


def _start_xfw_bridge_worker(node_id, ipc_dir, memory_dir, interval_secs, max_enqueue=None):
    """Guarded periodic bridge worker thread; fail-soft, never blocks the loop."""
    stop_event = threading.Event()

    def _worker() -> None:
        # The initial synchronous sweep already ran in main(); wait first.
        while not stop_event.wait(interval_secs):
            try:
                measured = _run_measured_inputs_step(ipc_dir=ipc_dir, memory_dir=memory_dir)
                print(
                    json.dumps({"event": "measured_inputs_refresh", **measured}, default=str),
                    flush=True,
                )
            except Exception as exc:  # noqa: BLE001 - fail-soft by contract
                print(
                    json.dumps(
                        {
                            "event": "measured_inputs_refresh",
                            "status": "ERROR",
                            "error": f"{type(exc).__name__}: {exc}",
                        }
                    ),
                    flush=True,
                )
            try:
                result = _run_xfw_bridge_sweep(
                    node_id=node_id, ipc_dir=ipc_dir, memory_dir=memory_dir, max_enqueue=max_enqueue,
                )
                print(_xfw_sweep_log_line(result), flush=True)
            except Exception as exc:  # noqa: BLE001 - fail-soft by contract
                print(
                    json.dumps(
                        {
                            "event": "xfw_bridge_sweep",
                            "phase": "periodic",
                            "status": "ERROR",
                            "error": f"{type(exc).__name__}: {exc}",
                            "mainnet_tx_count": 0,
                        }
                    ),
                    flush=True,
                )

    thread = threading.Thread(target=_worker, name="xfw-bridge-worker", daemon=True)
    return stop_event, thread


def main() -> int:
    interval_raw = os.environ.get("SHADOW_XFW_BRIDGE_INTERVAL_SECS", "900").strip()
    try:
        interval_secs = float(interval_raw)
    except ValueError:
        interval_secs = 900.0
    max_enqueue_raw = os.environ.get("SHADOW_XFW_BRIDGE_MAX_ENQUEUE", "").strip()
    max_enqueue = int(max_enqueue_raw) if max_enqueue_raw.isdigit() else None
    node_id = (
        os.environ.get("SHADOW_NODE_ID", "").strip()
        or f"leontief-ucb-loop-{socket.gethostname()}"
    )
    if os.environ.get("SHADOW_CONTROL_VALIDATION_ONCE", "").strip() == "1":
        try:
            ipc_raw = (
                os.environ.get("SHADOW_CONTROL_VALIDATION_IPC_DIR", "").strip()
                or os.environ.get("SHADOW_IPC_DIR", "").strip()
            )
            memory_raw = (
                os.environ.get("SHADOW_CONTROL_VALIDATION_MEMORY_DIR", "").strip()
                or os.environ.get("SHADOW_MEMORY_DIR", "").strip()
            )
            if not ipc_raw or not memory_raw:
                raise ValueError(
                    "explicit SHADOW_CONTROL_VALIDATION_IPC_DIR and "
                    "SHADOW_CONTROL_VALIDATION_MEMORY_DIR are required"
                )
            result = _run_control_validation_once(
                ipc_dir=_validated_runtime_dir(
                    ipc_raw, name="control_validation_ipc", create=False
                ),
                memory_dir=_validated_runtime_dir(
                    memory_raw, name="control_validation_memory", create=False
                ),
            )
        except Exception as exc:  # noqa: BLE001 - fail-closed CLI boundary
            result = {
                "schema_version": "pkg174-control-validation-v1",
                "status": "CONTROL_VALIDATION_ERROR",
                "error": f"{type(exc).__name__}: {exc}",
                "petri_closure_status": "MISSING_INPUT",
                "validation_queue_new_job_ids": [],
                "ptb_verifier_status": None,
                "exit_code": 2,
                "E2": 0,
                "E3": 0,
                "full_loop_accepted": False,
                "production_claim": False,
            }
        print(json.dumps({"event": "control_validation", **result}, default=str), flush=True)
        return int(result.get("exit_code", 2) or 0)

    # COGNITIVE-IPC-EFFECT-R1: bounded real receipt/Arrow -> canonical control
    # -> SQLite -> reader effect. This explicit one-shot leaves the native
    # daemon, rewards, priors and selector policy unchanged.
    if os.environ.get("SHADOW_COGNITIVE_IPC_EFFECT_ONCE", "").strip() == "1":
        from scripts.ops.cognitive_ipc_control_exporter import main_from_environment

        return main_from_environment()
    # Bounded native canary entrypoint.  It is deliberately separate from
    # daemon_main(): no running service is restarted or reconfigured, and a
    # failed generation/package/read-back check returns non-zero.
    if os.environ.get("SHADOW_CROSS_NODE_EFFECT_ONCE", "").strip() == "1":
        live_inputs = None
        try:
            ipc_raw = (
                os.environ.get("SHADOW_CROSS_NODE_IPC_DIR", "").strip()
                or os.environ.get("SHADOW_IPC_DIR", "").strip()
            )
            memory_raw = (
                os.environ.get("SHADOW_CROSS_NODE_MEMORY_DIR", "").strip()
                or os.environ.get("SHADOW_MEMORY_DIR", "").strip()
            )
            if not ipc_raw or not memory_raw:
                raise ValueError(
                    "explicit SHADOW_CROSS_NODE_IPC_DIR and "
                    "SHADOW_CROSS_NODE_MEMORY_DIR are required"
                )
            ipc_dir = _validated_runtime_dir(ipc_raw, name="cross_node_ipc", create=False)
            memory_dir = _validated_runtime_dir(memory_raw, name="cross_node_memory", create=False)
            # ERSIN5-LEONTIEF-LIVE-INPUTS: reject repo-checkout and
            # production/default canary paths BEFORE any provisioning write
            # (the effect step re-validates the isolated layout idempotently).
            _reject_repo_checkout_canary_dirs(ipc_dir, memory_dir)
            from scripts.ops.sync_jetson_leontief_cross_node import (
                validate_cross_node_canary_layout,
            )

            canonical_raw = (
                os.environ.get("SHADOW_CROSS_NODE_CANONICAL_EXPORT", "").strip()
                or os.environ.get("SHADOW_LEONTIEF_CANONICAL_EXPORT", "").strip()
            )
            target_raw = os.environ.get("SHADOW_CROSS_NODE_TARGET_BUS", "").strip()
            evidence_raw = os.environ.get("SHADOW_CROSS_NODE_EVIDENCE_DIR", "").strip()
            validate_cross_node_canary_layout(
                ipc_dir=ipc_dir,
                memory_dir=memory_dir,
                target_bus=Path(target_raw) if target_raw else None,
                canonical_export=Path(canonical_raw) if canonical_raw else None,
                evidence_dir=Path(evidence_raw) if evidence_raw else None,
            )
            if os.environ.get("SHADOW_CROSS_NODE_AUTO_LIVE_INPUTS", "1").strip() != "0":
                # ERSIN5-LEONTIEF-LIVE-INPUTS: provision + inventory the real
                # live inputs (canonical dual-graph rehydration, measured
                # input JSON, exact missing-input identities) BEFORE the
                # writer -> reader effect; '0' keeps pure manual staging.
                live_inputs = _prepare_cross_node_live_inputs(
                    ipc_dir=ipc_dir, memory_dir=memory_dir
                )
            result = _run_cross_node_effect_step(ipc_dir=ipc_dir, memory_dir=memory_dir)
        except ValueError as exc:
            message = str(exc)
            result = {
                "status": "CANARY_PATH_REJECTED" if any(token in message for token in ("path", "required", "isolated", "production", "default")) else "ERROR",
                "error": message,
                "exit_code": 2,
                "E2": 0,
                "E3": 0,
                "full_loop_accepted": False,
            }
        except Exception as exc:  # noqa: BLE001 - fail-closed CLI boundary
            result = {
                "status": "ERROR",
                "error": f"{type(exc).__name__}: {exc}",
                "exit_code": 2,
                "E2": 0,
                "E3": 0,
                "full_loop_accepted": False,
            }
        if live_inputs is not None:
            result["live_inputs"] = live_inputs
        print(json.dumps({"event": "cross_node_reader_effect", **result}, default=str), flush=True)
        return int(result.get("exit_code", 2) or 0)

    ipc_dir, memory_dir = _xfw_bridge_dirs()

    # Normal service entrypoint: activate the real Arrow -> JSON -> UCB-writer
    # chain before the first daemon cycle.  This runs only with the deployed
    # code; this change itself performs no production write or service action.
    try:
        activation = _materialize_live_leontief_json_inputs(
            ipc_dir=ipc_dir, memory_dir=memory_dir, mirror_held_base=True
        )
        print(
            json.dumps(
                {"event": "leontief_json_activation", **activation}, default=str
            ),
            flush=True,
        )
    except Exception as exc:  # noqa: BLE001 - daemon keeps its fail-closed writer
        print(
            json.dumps(
                {
                    "event": "leontief_json_activation",
                    "status": "ERROR",
                    "error": f"{type(exc).__name__}: {exc}",
                    "arrow_files_overwritten": 0,
                    "petri_signatures_synthesized": 0,
                }
            ),
            flush=True,
        )

    stop_event = None
    worker = None
    if interval_secs > 0:
        # PKG165-T5: initial synchronous measured-inputs refresh (removes the
        # 'missing_measured_input_file' cycle ERROR) + LIVE bridge sweep.
        try:
            measured = _run_measured_inputs_step(ipc_dir=ipc_dir, memory_dir=memory_dir)
            print(
                json.dumps({"event": "measured_inputs_refresh", "phase": "initial", **measured}, default=str),
                flush=True,
            )
        except Exception as exc:  # noqa: BLE001 - fail-soft by contract
            print(
                json.dumps(
                    {
                        "event": "measured_inputs_refresh",
                        "phase": "initial",
                        "status": "ERROR",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                ),
                flush=True,
            )
        try:
            grounded = _run_grounded_smt_step(ipc_dir=ipc_dir, memory_dir=memory_dir)
            print(
                json.dumps(
                    {"event": "grounded_smt_step", "phase": "initial", **grounded},
                    default=str,
                ),
                flush=True,
            )
        except Exception as exc:  # noqa: BLE001 - fail-soft by contract
            print(
                json.dumps(
                    {
                        "event": "grounded_smt_step",
                        "phase": "initial",
                        "status": "ERROR",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                ),
                flush=True,
            )
        try:
            result = _run_xfw_bridge_sweep(
                node_id=node_id, ipc_dir=ipc_dir, memory_dir=memory_dir, max_enqueue=max_enqueue,
            )
            print(_xfw_sweep_log_line(result, phase="initial"), flush=True)
        except Exception as exc:  # noqa: BLE001 - fail-soft by contract
            print(
                json.dumps(
                    {
                        "event": "xfw_bridge_sweep",
                        "phase": "initial",
                        "status": "ERROR",
                        "error": f"{type(exc).__name__}: {exc}",
                        "mainnet_tx_count": 0,
                    }
                ),
                flush=True,
            )
        stop_event, worker = _start_xfw_bridge_worker(
            node_id, ipc_dir, memory_dir, interval_secs, max_enqueue
        )
        worker.start()

    try:
        return daemon_main()
    finally:
        if stop_event is not None:
            stop_event.set()
            worker.join(timeout=5.0)
        time.sleep(0.0)


if __name__ == "__main__":
    raise SystemExit(main())
