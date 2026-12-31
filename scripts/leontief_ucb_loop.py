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
    # Bounded native canary entrypoint.  It is deliberately separate from
    # daemon_main(): no running service is restarted or reconfigured, and a
    # failed generation/package/read-back check returns non-zero.
    if os.environ.get("SHADOW_CROSS_NODE_EFFECT_ONCE", "").strip() == "1":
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
        print(json.dumps({"event": "cross_node_reader_effect", **result}, default=str), flush=True)
        return int(result.get("exit_code", 2) or 0)

    ipc_dir, memory_dir = _xfw_bridge_dirs()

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
